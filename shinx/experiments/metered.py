"""Meter the offline calibration fake. No provider, credentials or transport."""

import json
import os
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from . import calibration, journal, ledger as accounting, tariff
from .journal import Journal, check_journal
from .ledger import Ledger
from .verification import _match, _uuid, bundle_file, load_json


class ZeroCostTransient(Exception):
    """The fake explicitly rejected the request without charge and permits retry."""


class ZeroCostPermanent(Exception):
    """The fake explicitly rejected the request without charge and forbids retry."""


def _encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False) + "\n").encode()


def _digest(data):
    return sha256(_encode(data)).hexdigest()


def _save(path, data):
    """Flush the complete private record before publishing its final name."""
    if path.exists() or path.is_symlink():
        raise ValueError("Unexpected existing metering evidence")
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(_encode(data))
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)
    if os.name == "posix":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _settings(settings):
    if not isinstance(settings, dict):
        raise ValueError("Invalid quote")
    expected = tariff.quote(
        **{
            key: settings.get(key)
            for key in (
                "seed",
                "max_requests",
                "max_attempts",
                "retries",
                "cap_microusd",
                "target",
            )
        }
    )
    _match(settings, expected, "Metering quote")
    return expected


def _manifest(settings, ledger_id, ledger_cap, run_id):
    digest = sha256()
    for path in (
        __file__,
        calibration.__file__,
        journal.__file__,
        accounting.__file__,
        tariff.__file__,
    ):
        digest.update(sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).digest())
    return {
        "schema": "shinx.metered.v1",
        "run_id": run_id,
        "ledger_id": ledger_id,
        "ledger_cap_microusd": ledger_cap,
        "code_sha256": digest.hexdigest(),
        "settings": settings,
    }


def _read_manifest(directory, ledger=None, settings=None):
    saved = load_json(bundle_file(directory, "manifest.json"))
    expected = _manifest(
        _settings(saved.get("settings")) if settings is None else settings,
        _uuid(saved, "ledger_id") if ledger is None else ledger.ledger_id,
        saved.get("ledger_cap_microusd") if ledger is None else ledger.cap_microusd,
        _uuid(saved, "run_id"),
    )
    cap = expected["ledger_cap_microusd"]
    if type(cap) is not int or not expected["settings"]["bound_microusd"] <= cap < (
        1 << 63
    ):
        raise ValueError("Invalid ledger cap for metered run")
    _match(saved, expected, "Metered configuration")
    return expected


def _receipt(manifest, item, number, outcome, output):
    if outcome == "success":
        cost = tariff.actual_cost(item["prompt"], output)
        inputs = tariff.FRAMING_UNITS + len(item["prompt"].encode())
        outputs = len(output.encode())
    elif outcome in ("transient", "permanent") and output is None:
        cost = inputs = outputs = 0
    else:
        raise ValueError("Invalid metered outcome")
    return {
        "run_id": manifest["run_id"],
        "decision_id": item["id"],
        "attempt": number,
        "outcome": outcome,
        "output": output,
        "input_units": inputs,
        "output_units": outputs,
        "cost_microusd": cost,
    }


def _receipts(directory, manifest, plan, attempts):
    """Verify the ordered settlement history before using any answer or retry."""
    folder = directory / "receipts"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected private receipt directory")
    if (
        not isinstance(attempts, list)
        or len(attempts) > manifest["settings"]["max_dispatches"]
    ):
        raise ValueError("Invalid metered attempt history")
    outputs = []
    number = 1
    cost = units = 0
    for ordinal, entry in enumerate(attempts, 1):
        if not isinstance(entry, dict) or len(outputs) >= len(plan):
            raise ValueError("Unexpected metered attempt")
        if entry.get("receipt_sha256") is None:
            raise ValueError("Outstanding reservation requires reconciliation")
        item = plan[len(outputs)]
        path = bundle_file(folder, f"{ordinal}.json")
        saved = load_json(path)
        receipt = _receipt(
            manifest, item, number, entry.get("outcome"), saved.get("output")
        )
        if path.read_bytes() != _encode(receipt):
            raise ValueError("Private receipt mismatch")
        expected = {
            "decision_id": item["id"],
            "attempt": number,
            "bound_microusd": tariff.attempt_bound(item["prompt"]),
            "cost_microusd": receipt["cost_microusd"],
            "receipt_sha256": _digest(receipt),
            "outcome": receipt["outcome"],
        }
        _match(entry, expected, "Receipt settlement")
        if receipt["outcome"] == "success":
            outputs.append(receipt["output"])
            number = 1
        elif (
            receipt["outcome"] == "transient"
            and number <= manifest["settings"]["retries"]
        ):
            number += 1
        else:
            raise ValueError("Metered rejection is final")
        cost += receipt["cost_microusd"]
        units += receipt["output_units"]
    if len(list(folder.iterdir())) != len(attempts):
        raise ValueError("Unexpected private receipt")
    return outputs, number, cost, units


def _decide(directory, ledger, manifest, dispatch, item, number, ordinal):
    """One logical decision. No unknown exception can release a reservation."""
    run_id = manifest["run_id"]
    while True:
        ledger.reserve(
            run_id,
            item["id"],
            number,
            expected_bound=tariff.attempt_bound(item["prompt"]),
        )
        try:
            output = dispatch(item["prompt"])
        except ZeroCostTransient:
            outcome, output = "transient", None
        except ZeroCostPermanent:
            outcome, output = "permanent", None
        except (OSError, RuntimeError, ValueError):
            raise ValueError(
                "Unknown dispatch outcome requires reconciliation"
            ) from None
        else:
            outcome = "success"
            if type(output) is str and len(output.encode()) > tariff.OUTPUT_LIMIT:
                ledger.freeze()
                raise ValueError("Output exceeds reserved usage. Ledger frozen")
        receipt = _receipt(manifest, item, number, outcome, output)
        _save(directory / "receipts" / f"{ordinal}.json", receipt)
        ledger.settle(
            run_id,
            item["id"],
            number,
            receipt["cost_microusd"],
            _digest(receipt),
            outcome,
        )
        if outcome == "success":
            return output, ordinal
        if outcome != "transient" or number > manifest["settings"]["retries"]:
            raise ValueError("Metered rejection is final")
        number += 1
        ordinal += 1


def _aggregate(directory, manifest, attempts, recorded=None):
    settings = manifest["settings"]
    plan, _ = calibration._plan(settings["seed"])
    outputs, _, cost, units = _receipts(directory, manifest, plan, attempts)
    if len(outputs) != len(plan):
        raise ValueError("Incomplete meter evidence")
    answers = iter(outputs)
    result = calibration.calibrate(lambda prompt: next(answers), settings["seed"])
    bundle_file(directory, "journal.jsonl")
    if recorded is None:
        check_journal(directory, result["records"])
    else:
        # A second file handle cannot read the locked journal on Windows.
        _match(recorded, result, "Journal and receipts")
    return {
        "settings": settings,
        "calibration": result["aggregate"],
        "metering": {
            "decisions": len(outputs),
            "attempts": len(attempts),
            "retries": len(attempts) - len(outputs),
            "input_units": settings["input_units"],
            "output_units": units,
            "settled_microusd": cost,
            "held_microusd": 0,
            "outstanding_microusd": 0,
        },
    }


def run(
    directory: Path, ledger: Ledger, settings: dict, *, resume=False, dispatch=None
) -> dict:
    """Run the fixed fake. Tests may inject one prompt-only dispatch function."""
    settings = _settings(settings)
    plan, _ = calibration._plan(settings["seed"])
    bounds = {item["id"]: tariff.attempt_bound(item["prompt"]) for item in plan}
    if dispatch is None:
        dispatch = tariff.fake_dispatch
    if directory.is_symlink():
        raise ValueError("Unexpected metering directory symlink")
    if not resume:
        directory.mkdir(mode=0o700, parents=True)
        (directory / "receipts").mkdir(mode=0o700)
    else:
        bundle_file(directory, "journal.jsonl")
    with Journal(directory, resume=resume) as log:
        if resume:
            manifest = _read_manifest(directory, ledger, settings)
            if any(
                (directory / name).is_symlink()
                for name in ("aggregate.json", "settlements.json")
            ):
                raise ValueError("Unexpected meter evidence symlink")
            if (directory / "aggregate.json").exists():
                raise ValueError("Metered run already finished. Use replay instead")
            ledger.validate(
                manifest["run_id"],
                _digest(manifest),
                bounds=bounds,
                retries=settings["retries"],
            )
        else:
            manifest = _manifest(
                settings, ledger.ledger_id, ledger.cap_microusd, str(uuid4())
            )
            _save(directory / "manifest.json", manifest)
            ledger.admit(
                manifest["run_id"], _digest(manifest), bounds, settings["retries"]
            )
        run_id = manifest["run_id"]
        attempts = ledger.attempts(run_id)
        outputs, number, _, _ = _receipts(directory, manifest, plan, attempts)
        if (directory / "settlements.json").exists() and len(outputs) != len(plan):
            raise ValueError("Unexpected settlements before completion")
        prefix = log.saved_prefix
        if len(prefix) > len(outputs) or any(
            row["prompt"] != plan[i]["prompt"] or row["output"] != outputs[i]
            for i, row in enumerate(prefix)
        ):
            raise ValueError("Journal differs from settled receipts")
        ordinal = len(attempts)
        position = len(prefix)

        def decide(prompt):
            nonlocal position, ordinal, number
            item = plan[position]
            if prompt != item["prompt"]:
                raise ValueError("Unexpected metered prompt")
            position += 1
            if position <= len(outputs):
                return outputs[position - 1]
            output, ordinal = _decide(
                directory, ledger, manifest, dispatch, item, number, ordinal + 1
            )
            number = 1
            return output

        recorded = calibration.calibrate(log.wrap(decide), settings["seed"])
        log.finish()
        attempts = ledger.attempts(run_id)
        public = _aggregate(directory, manifest, attempts, recorded)
        ledger.finalize(run_id)
        summary = ledger.summary(run_id)
        for field in (
            "settled_microusd",
            "held_microusd",
            "outstanding_microusd",
            "attempts",
            "retries",
        ):
            _match(summary[field], public["metering"][field], f"Ledger {field}")
        snapshot = {"manifest_sha256": _digest(manifest), "attempts": attempts}
        path = directory / "settlements.json"
        if path.exists():
            _match(
                load_json(bundle_file(directory, path.name)), snapshot, "Settlements"
            )
        else:
            _save(path, snapshot)
        _save(directory / "aggregate.json", public)
        return public


def replay(directory: Path) -> dict:
    """Recompute a completed run offline, without accessing the shared ledger."""
    manifest = _read_manifest(directory)
    snapshot = load_json(bundle_file(directory, "settlements.json"))
    attempts = snapshot.get("attempts")
    _match(
        snapshot,
        {"manifest_sha256": _digest(manifest), "attempts": attempts},
        "Settlements",
    )
    public = _aggregate(directory, manifest, attempts)
    _match(
        load_json(bundle_file(directory, "aggregate.json")), public, "Metered aggregate"
    )
    return public
