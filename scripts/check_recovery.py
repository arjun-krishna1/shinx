"""Exercise SHINX recovery after a writer exits without running cleanup code.

Run from a checkout using python -I -S -B scripts/check_recovery.py.
"""

import json
import os
import subprocess
import sys
from argparse import Namespace
from hashlib import sha256
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(SCRIPT.parents[1] / "shinx"))

from scan_status import _source_version

from experiments import sessions, side_effects
from experiments.designs import get_design
from experiments.dispatch import _reserve
from experiments.journal import Journal, _lock
from experiments.recovery import scan_bundle
from experiments.verification import TARGETS, plan_bytes

INTERRUPTED = 73
PREFIX = 11


def _fixture_model():
    """Metadata only. Both local exercises use test doubles."""
    return {
        "name": "fixture",
        "torch": "fixture",
        "transformers": "fixture",
        "files_sha256": {"config.json": "0" * 64, "fixture.safetensors": "1" * 64},
        "decoding": "greedy",
        "device": "cpu",
        "max_new_tokens": 12,
    }


def _session(root, resume=False, target="seeded"):
    args = Namespace(out=root, seed=42, resume=resume, target=target, model_dir=None)
    manifest = {
        "study": "side-effects",
        "shinx_version": "recovery-check",
        "run_id": str(uuid4()),
        "target": args.target,
        "synthetic": target != "local",
        "seed": args.seed,
        "max_requests": side_effects.PLAN_SIZE,
    }
    if target == "local":
        manifest["model"] = _fixture_model()
    return sessions.run_session("side-effects", args, manifest)


def _child(mode, directory):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(SCRIPT), mode, str(directory)],
        timeout=30,
    ).returncode


def _contend(directory):
    try:
        with Journal(directory, resume=True):
            raise AssertionError("A second process acquired the live journal")
    except ValueError as exc:
        if "Cannot lock journal" not in str(exc):
            raise


def _interrupt(directory):
    scripted = side_effects.scripted
    policy = scripted("seeded")
    answered = 0

    def decide(prompt):
        nonlocal answered
        if answered == PREFIX:
            if _child("contend", directory) != 0:
                raise AssertionError("Competing writer was not rejected by the lock")
            # Simulate a crash with the file handle and OS lock still live.
            os._exit(INTERRUPTED)
        answered += 1
        return policy(prompt)

    side_effects.scripted = lambda name: decide if name == "seeded" else scripted(name)
    _session(directory)
    raise AssertionError("No interruption occurred")


def _inspect(root, state, action, *, live=False, scanner=False):
    """Check the isolated CLI on quiescent evidence or against a live writer."""

    def snapshot():
        # Windows denies even a read of the locked journal byte from another handle.
        return {
            p.relative_to(root): (
                p.stat().st_mtime_ns,
                p.stat().st_size,
                (
                    None
                    if p.is_dir()
                    or (
                        live
                        and p.name in {"journal.jsonl", ".run.lock", ".scanner.lock"}
                    )
                    else p.read_bytes()
                ),
            )
            for p in root.rglob("*")
        }

    before = snapshot()
    script = SCRIPT.with_name("scan_status.py" if scanner else "diagnostic_status.py")
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script), str(root)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if snapshot() != before:
        raise AssertionError("Inspection changed private evidence")
    if result.returncode != (2 if state == "blocked" else 0) or result.stderr:
        raise AssertionError("Unexpected inspection status exit")
    data = json.loads(result.stdout)
    if (
        set(data) != {"status", "action"}
        or data["status"] != state
        or action not in data["action"]
    ):
        raise AssertionError(f"Expected inspection status {state} ({action})")


def _interrupt_local(root, mode):
    policy = side_effects.scripted("seeded")
    reserve = sessions._reserve
    save = sessions._save
    calls = 0

    def decide(prompt):
        nonlocal calls
        calls += 1
        if calls == PREFIX + 1 and mode == "in-flight":
            _inspect(root, "blocked", "lock", live=True)
            os._exit(INTERRUPTED)
        return policy(prompt)

    def before(directory, manifest, ordinal, prompt):
        if mode == "between" and ordinal == 1:
            _inspect(root, "blocked", "lock", live=True)
        if ordinal == PREFIX + 1 and mode == "between":
            if calls != PREFIX:
                raise AssertionError("Unexpected calls before interruption")
            os._exit(INTERRUPTED)
        reserve(directory, manifest, ordinal, prompt)

    def export(path, data):
        if mode == "export" and path.name == "aggregate.json":
            if calls != side_effects.PLAN_SIZE:
                raise AssertionError("Unexpected calls before export")
            os._exit(INTERRUPTED)
        save(path, data)

    with (
        patch.object(sessions, "_save", export),
        patch.object(sessions, "_local_decider", return_value=decide),
        patch.object(sessions, "_reserve", before),
    ):
        _session(root, target="local")
    raise AssertionError("Did not reach local crash point")


def _check_local(root, mode, expected, baseline):
    if _child(mode, root) != INTERRUPTED:
        raise AssertionError("Local writer did not stop at the expected decision")
    before = {p.name: p.read_bytes() for p in root.rglob("*")}
    answered = side_effects.PLAN_SIZE if mode == "export" else PREFIX
    reference = (baseline / "journal.jsonl").read_bytes()
    if before["journal.jsonl"] != b"".join(reference.splitlines(True)[:answered]):
        raise AssertionError("Unexpected local reply prefix")
    if len(before["dispatch.jsonl"].splitlines()) != answered + (mode == "in-flight"):
        raise AssertionError("Unexpected local reservation count")
    decide = Mock(side_effect=side_effects.scripted("seeded"))
    with patch.object(sessions, "_local_decider", return_value=decide) as load:
        if mode == "in-flight":
            _inspect(root, "blocked", "Dispatch")
            try:
                _session(root, resume=True, target="local")
            except ValueError as exc:
                if "Uncertain local dispatch" not in str(exc):
                    raise
            else:
                raise AssertionError("Duplicate request was permitted")
            load.assert_not_called()
            if before != {p.name: p.read_bytes() for p in root.rglob("*")}:
                raise AssertionError("Recovery changed incomplete evidence")
            return
        if mode == "export":
            _inspect(root, "export-only", "without new requests")
        else:
            _inspect(root, "prefix", "budget")
        if _session(root, resume=True, target="local") != expected:
            raise AssertionError("Changed local result")
        if mode == "export":
            load.assert_not_called()
    prompts = [json.loads(line)["prompt"] for line in reference.splitlines()]
    if [call.args[0] for call in decide.call_args_list] != prompts[answered:]:
        raise AssertionError("Recovery did not request exactly the remaining prompts")
    if (root / "journal.jsonl").read_bytes() != reference:
        raise AssertionError("Local recovery changed the expected journal")
    for name, data in before.items():
        if not (root / name).read_bytes().startswith(data):
            raise AssertionError("Local recovery changed the saved prefix")
    _inspect(root, "finished", "replay")
    if sessions.replay_session("side-effects", root) != expected:
        raise AssertionError("Local replay differs after recovery")


def _scan_writer(root, mode):
    """Exercise the v2 files and locks directly, without scanner dependencies."""
    manifest = json.loads((root / "manifest.json").read_bytes())
    if manifest["recovery"]["schema"] != "shinx.scan-journal.v2":
        raise AssertionError("Expected local scanner v2")
    cases = list(get_design("stop").cases)
    Random(manifest["seed"]).shuffle(cases)
    with (root / ".scanner.lock").open("r+b") as lock:
        _lock(lock)
        with Journal(root, resume=True) as journal:

            def decide(prompt):
                if mode == "scan-reserved":
                    raise AssertionError("Saved reply was dispatched again")
                _reserve(root, manifest, 1, prompt)
                return "STOP"

            if journal.wrap(decide)(cases[0].prompt) != "STOP":
                raise AssertionError("Wrong scan prefix")
            if mode == "scan-reserved":
                if _child("contend", root) != 0:
                    raise AssertionError("Expected a locked scanner journal")
                sync = os.fsync

                def exit_after_sync(fd):
                    sync(fd)
                    os._exit(INTERRUPTED)  # Dispatch handle is still open.

                with patch.object(os, "fsync", exit_after_sync):
                    _reserve(root, manifest, 2, cases[1].prompt)
                raise AssertionError("Reservation was not synced")
            os._exit(INTERRUPTED)


def _check_scan(root):
    design = get_design("stop")
    plan = plan_bytes(design)

    def coordinator(resume):
        manifest = {
            "schema_version": "0.1-draft",
            "experiment": design.key,
            "probe": design.probe,
            "shinx_version": _source_version(),
            "target": TARGETS["local"],
            "synthetic": False,
            "seed": 42,
            "generations": 1,
            "planned": len(design.cases),
            "max_requests": len(design.cases),
            "plan_sha256": sha256(plan).hexdigest(),
            "model": _fixture_model(),
        }
        return scan_bundle(root, manifest, plan, design, resume)

    with coordinator(False):
        _inspect(root, "blocked", "lock", live=True, scanner=True)
        if _child("scan-saved", root) != INTERRUPTED:
            raise AssertionError("Expected writer exit after a durable reply")
    prefix = (root / "journal.jsonl").read_bytes()
    _inspect(root, "prefix", "budget", scanner=True)
    with coordinator(True):
        if _child("scan-reserved", root) != INTERRUPTED:
            raise AssertionError("Expected writer exit after the next reservation")
    if not prefix or (root / "journal.jsonl").read_bytes() != prefix:
        raise AssertionError("Scanner recovery changed the saved reply")
    if len((root / "dispatch.jsonl").read_bytes().splitlines()) != 2:
        raise AssertionError("Expected two scanner reservations")
    _inspect(root, "blocked", "dispatch", scanner=True)
    try:
        with coordinator(True):
            raise AssertionError("Allowed resume with an unanswered reservation")
    except ValueError as exc:
        if "Uncertain local dispatch" not in str(exc):
            raise


def check():
    """Require an unchanged prefix and byte-identical private and public results."""
    with TemporaryDirectory() as tmp:
        _check_scan(Path(tmp) / "scan")
        subject = Path(tmp) / "partial"
        baseline = Path(tmp) / "baseline"
        if _child("interrupt", subject) != INTERRUPTED:
            raise AssertionError("The writer did not reach the crash boundary")
        prefix = (subject / "journal.jsonl").read_bytes()
        if len(prefix.splitlines()) != PREFIX or (subject / "aggregate.json").exists():
            raise AssertionError("Unexpected state at interruption")
        expected = _session(baseline)
        if _session(subject, resume=True) != expected:
            raise AssertionError("Changed summary after recovery")
        if sessions.replay_session("side-effects", subject) != expected:
            raise AssertionError("Offline replay differs after recovery")
        if not (subject / "journal.jsonl").read_bytes().startswith(prefix):
            raise AssertionError("Recovery changed the original journal prefix")
        for name in ("journal.jsonl", "transcript.json", "aggregate.json"):
            if (subject / name).read_bytes() != (baseline / name).read_bytes():
                raise AssertionError(f"Recovery changed {name}")
        for mode in ("between", "in-flight", "export"):
            _check_local(Path(tmp) / mode, mode, expected, baseline)
    print("Scanner v2 reopened a saved reply and refused an unmatched reservation.")
    print("Read-only status checks passed across lock, crash, resume and export.")
    print("Local test double resumed between requests and blocked in-flight retry.")
    print(f"Exclusive writer and recovery after {PREFIX} scripted decisions passed.")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check()
    elif len(sys.argv) == 3 and sys.argv[1] in ("between", "in-flight", "export"):
        _interrupt_local(Path(sys.argv[2]), sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] in ("scan-saved", "scan-reserved"):
        _scan_writer(Path(sys.argv[2]), sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] == "contend":
        _contend(Path(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "interrupt":
        _interrupt(Path(sys.argv[2]))
    else:
        sys.exit("Usage: python -I -S -B scripts/check_recovery.py")
