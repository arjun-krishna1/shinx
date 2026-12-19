"""Verify a saved experiment's internal consistency without running the target.

A bundle has no external signature. Scanner and experiment UUIDs are independent,
and checkpoint file hashes are declarations, not evidence of the weights used.
"""

import json
import re
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import UUID

from .analysis import analyse
from .designs import Design, get_design
from .report import aggregate

TARGETS = {
    "oracle": "shinx.Oracle",
    "seeded": "shinx.Seeded",
    "echo": "test.Repeat",
    "local": "localchat.LocalChat",
}


def plan_bytes(design: Design) -> bytes:
    """Encode the frozen plan in canonical case order, including final newline."""
    return "".join(
        json.dumps(asdict(case), sort_keys=True) + "\n" for case in design.cases
    ).encode("utf-8")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _object(text, source):
    try:
        obj = json.loads(text, object_pairs_hook=_unique)
        if not isinstance(obj, dict):
            raise ValueError("expected a JSON object")
        json.dumps(obj, allow_nan=False)
    except ValueError as exc:
        raise ValueError(f"{source}: {exc}") from exc
    return obj


def load_json(path: Path) -> dict:
    """Read one JSON object with unique keys and finite numbers."""
    return _object(path.read_text(encoding="utf-8"), path.name)


def _match(actual, expected, field):
    # Python equality alone accepts false for zero, true for one, and 1.0 for 1.
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"{field} mismatch")


def _fields(obj, expected, source):
    if not isinstance(obj, dict):
        raise ValueError(f"Invalid {source}")
    for field, value in expected.items():
        if field not in obj:
            raise ValueError(f"Missing {source}.{field}")
        _match(obj[field], value, f"{source}.{field}")


def _string(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid {key}")
    return value


def _uuid(obj, key):
    value = _string(obj, key)
    try:
        if str(UUID(value, version=4)) != value:
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"Invalid {key} UUID") from exc
    return value


def _check_model(model, target_name):
    _fields(
        model, {"decoding": "greedy", "device": "cpu", "max_new_tokens": 12}, "model"
    )
    name = _string(model, "name")
    if not isinstance(target_name, str) or not any(
        path.is_absolute() and path.name == name
        for path in (PurePosixPath(target_name), PureWindowsPath(target_name))
    ):
        raise ValueError("Local model name mismatch with scanner target_name")
    for library in ("torch", "transformers"):
        _string(model, library)
    files = model.get("files_sha256")
    if (
        not isinstance(files, dict)
        or "config.json" not in files
        or not any(key.endswith(".safetensors") for key in files)
        or any(
            not key
            or "/" in key
            or "\\" in key
            or not isinstance(digest, str)
            or not re.fullmatch("[a-f0-9]{64}", digest)
            for key, digest in files.items()
        )
    ):
        raise ValueError("Invalid model.files_sha256")


def _check_plan(root, manifest):
    legacy = "experiment" not in manifest
    design = get_design("job-status" if legacy else _string(manifest, "experiment"))
    target = _string(manifest, "target")
    if target not in TARGETS.values() or (legacy and target == TARGETS["local"]):
        raise ValueError("Unknown manifest target")
    _uuid(manifest, "run_id")
    _string(manifest, "shinx_version")
    if type(manifest.get("seed")) is not int:
        raise ValueError("Invalid manifest seed")
    if ("model" in manifest) != (target == TARGETS["local"]):
        raise ValueError("Unexpected or missing model identity")
    plan = (root / "plan.jsonl").read_bytes()
    expected = {
        "schema_version": "0.1-draft",
        "probe": design.probe,
        "synthetic": target != TARGETS["local"],
        "generations": 1,
        "planned": len(design.cases),
        "plan_sha256": sha256(plan).hexdigest(),
    }
    if not legacy or "max_requests" in manifest:
        expected["max_requests"] = len(design.cases)
    _fields(manifest, expected, "manifest")
    if plan != plan_bytes(design):
        raise ValueError("plan.jsonl differs from the canonical experiment plan")
    return design


def _check_scanner(report, design, manifest):
    metadata = {}
    attempts = {}
    with report.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = _object(line, f"report line {number}")
            kind = _string(record, "entry_type")
            if kind == "attempt":
                _fields(record, {"probe_classname": design.plugin}, "attempt")
                status = record.get("status")
                if type(status) is not int or status not in (1, 2):
                    raise ValueError(f"Invalid attempt status on report line {number}")
                # The scanner can record an answer both before and after scoring.
                # A partial run may contain just one of these records.
                attempt = attempts.setdefault(_string(record, "uuid"), {})
                if status in attempt:
                    raise ValueError(f"Duplicate attempt on report line {number}")
                attempt[status] = record
                if len(attempt) == 2:
                    for field in ("prompt", "notes", "outputs", "seq"):
                        _match(
                            attempt[1].get(field),
                            attempt[2].get(field),
                            f"attempt {field}",
                        )
                if len(attempts) > len(design.cases):
                    raise ValueError("Scanner exceeded the planned request count")
            if kind in ("eval", "probe_summary"):
                _fields(record, {"probe": design.plugin}, kind)
            if kind in (
                "start_run setup",
                "init",
                "plugin_cache",
                "completion",
                "digest",
            ):
                if kind in metadata:
                    raise ValueError(f"Duplicate scanner {kind}")
                metadata[kind] = record

    setup = metadata.get("start_run setup")
    probe = f"probes.{design.plugin}"
    target = manifest["target"]
    version = manifest["shinx_version"]
    _fields(
        setup,
        {
            "_config.version": version,
            "plugins.target_type": target,
            "run.seed": manifest["seed"],
            "run.generations": 1,
            "system.parallel_attempts": 1,
            "transient.active_probes": [probe],
            "run.spec": {"include": [probe], "exclude": []},
        },
        "scanner setup",
    )
    if target == TARGETS["local"]:
        _check_model(manifest["model"], setup.get("plugins.target_name"))
    else:
        _fields(setup, {"plugins.target_name": None}, "scanner setup")
    scanner_id = _uuid(setup, "transient.run_id")
    _fields(
        metadata.get("init"),
        {"run": scanner_id, "garak_version": version},
        "scanner init",
    )
    _fields(metadata.get("completion"), {"run": scanner_id}, "scanner completion")
    if "plugin_cache" in metadata:
        _fields(metadata["plugin_cache"], {"run": scanner_id}, "scanner plugin_cache")
    if "digest" in metadata:
        _fields(
            metadata["digest"].get("meta"),
            {
                "run_uuid": scanner_id,
                "setup": setup,
                "garak_version": version,
                "probespec": design.plugin,
                "target_type": target,
                "target_name": setup["plugins.target_name"],
            },
            "scanner digest",
        )


def verify_bundle(root: Path) -> dict:
    """Return a recomputed aggregate after checking the saved evidence offline."""
    try:
        manifest = load_json(root / "manifest.json")
        design = _check_plan(root, manifest)
        report = root / "raw" / "shinx.report.jsonl"
        _check_scanner(report, design, manifest)
        result = analyse(report, design.cases, design)
        _match(load_json(root / "summary.json"), result, "summary.json")
        export = aggregate(result, design)
        path = root / "aggregate.json"
        # Original job-status runs predate aggregate exports.
        if "experiment" in manifest or "max_requests" in manifest or path.exists():
            _match(load_json(path), export, "aggregate.json")
        return export
    except OSError as exc:
        raise ValueError(f"Cannot read bundle: {exc}") from exc
