"""Inspect a paused matched scanner run offline, without starting SHINX."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from random import Random
import re
import sys

PACKAGE = Path(__file__).resolve().parents[1] / "shinx"
sys.path.insert(0, str(PACKAGE))

from experiments.dispatch import _present, check_records
from experiments.interrupted import check_partial_report
from experiments.journal import _lock, _read
from experiments.recovery import _source_digest
from experiments.verification import (
    LOCAL_RECOVERY_SCHEMA,
    RECOVERY_SCHEMA,
    TARGETS,
    _check_control,
    _check_plan,
    bundle_file,
    check_run_identity,
    load_json,
    verify_bundle,
)


def _protocol(root):
    manifest = load_json(bundle_file(root, "manifest.json"))
    design = _check_plan(root, manifest)
    local = manifest["target"] == TARGETS["local"]
    check_run_identity(manifest, local=local)
    # Verification permits extra declarations. Resume requires an exact match.
    keys = {
        "schema_version",
        "experiment",
        "probe",
        "shinx_version",
        "target",
        "synthetic",
        "seed",
        "generations",
        "planned",
        "max_requests",
        "plan_sha256",
        "run_id",
        "recovery",
    }
    if local:
        keys.add("model")
        if set(manifest["model"]) != {
            "name",
            "files_sha256",
            "decoding",
            "max_new_tokens",
            "device",
            "transformers",
            "torch",
        }:
            raise ValueError("Unexpected model fields")
    recovery = manifest["recovery"]
    if set(manifest) != keys or set(recovery) != {"schema", "code_sha256"}:
        raise ValueError("Unexpected manifest fields")
    schema = recovery["schema"]
    if schema != RECOVERY_SCHEMA and not (local and schema == LOCAL_RECOVERY_SCHEMA):
        raise ValueError("Unknown recovery schema")
    if not re.fullmatch("[a-f0-9]{64}", recovery["code_sha256"]):
        raise ValueError("Invalid source digest")
    return manifest, design, local and schema == RECOVERY_SCHEMA


ERRORS = (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError)


def _source_version():
    """Read the version literal without importing SHINX configuration."""
    source = (PACKAGE / "__init__.py").read_text(encoding="utf-8")
    (version,) = re.findall(r'^__version__ = "([^"]+)"$', source, re.MULTILINE)
    return version


def _unfinished(root, stream):
    try:
        reason = "Check the scanner manifest and canonical plan."
        manifest, design, legacy = _protocol(root)
        reason = "Journal differs from the planned prompts or control."
        stream.seek(0)
        rows = _read(stream)
        cases = list(design.cases)
        Random(manifest["seed"]).shuffle(cases)
        for i, row in enumerate(rows):
            if i >= len(cases) or row["prompt"] != cases[i].prompt:
                raise ValueError("Unexpected journal prompt")
            _check_control(design, manifest["target"], cases[i], row["output"])
        reason = "Check dispatch evidence. Count possible calls and do not retry."
        recovery = manifest["recovery"]
        check_records(
            root,
            manifest,
            rows,
            required=recovery["schema"] == LOCAL_RECOVERY_SCHEMA,
        )
        reason = "Check interrupted reports and surviving exports."
        if any((root / name).is_symlink() for name in ("summary.json", "report.html")):
            raise ValueError("Unexpected symlink")
        check_partial_report(root, cases, rows, design, manifest)
        if legacy and len(rows) < len(cases):
            return (
                "legacy-uncertain",
                "No reservations. Preserve the run and check independent call records before considering the original installation.",
            )
        reason = (
            "Use the original installation. Check source version and recovery schema."
        )
        if (
            legacy
            or recovery["code_sha256"] != _source_digest()
            or _source_version() != manifest["shinx_version"]
        ):
            raise ValueError("Different installation")
        if len(rows) == len(cases):
            return (
                "export-only",
                "Check original settings. Resume can replay all saved decisions without new requests.",
            )
        return (
            "prefix",
            "Check original settings, model files and budget before considering resume.",
        )
    except ERRORS:
        return "blocked", reason


def status(root):
    reason = "Pause writers and check the original scanner locks and journal."
    try:
        with ExitStack() as locks:
            for name in (".run.lock", ".scanner.lock"):
                _lock(locks.enter_context(bundle_file(root, name).open("rb")))
            with bundle_file(root, "journal.jsonl").open("rb") as stream:
                _lock(stream)
                if not _present(root / "aggregate.json"):
                    return _unfinished(root, stream)
            # Verification reopens the journal. Release its byte lock first on
            # Windows, retaining both coordinator and worker locks throughout.
            reason = "Completion marker present. Check the original bundle with shinx verify."
            verify_bundle(root)
            return "finished", "Use shinx verify for the completed result."
    except ERRORS:
        return "blocked", reason


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    state, action = status(parser.parse_args().directory)
    print(json.dumps({"status": state, "action": action}))
    sys.exit(2 if state == "blocked" else int(state == "legacy-uncertain"))
