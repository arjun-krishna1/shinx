"""Verify a saved experiment's internal consistency without running the target.

A bundle has no external signature. Scanner and experiment UUIDs are independent,
and checkpoint file hashes are declarations, not evidence of the weights used.
"""

import json
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath
from random import Random
from uuid import UUID

from .analysis import analyse_records
from .designs import Design, get_design
from .journal import check_journal
from .report import aggregate

RECOVERY_SCHEMA = "shinx.scan-journal.v1"
LOCAL_RECOVERY_SCHEMA = "shinx.scan-journal.v2"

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


def check_run_identity(manifest: dict, *, local: bool) -> str:
    """Validate declared run and target metadata without opening model files."""
    run_id = _uuid(manifest, "run_id")
    _string(manifest, "shinx_version")
    _fields(manifest, {"synthetic": not local}, "manifest")
    if ("model" in manifest) != local:
        raise ValueError("Unexpected or missing model identity")
    if local:
        _check_model(manifest["model"])
    return run_id


def _check_model(model):
    _fields(
        model, {"decoding": "greedy", "device": "cpu", "max_new_tokens": 12}, "model"
    )
    name = _string(model, "name")
    if name in (".", "..") or "\x00" in name or "/" in name or "\\" in name:
        raise ValueError("Invalid local model name")
    for library in ("torch", "transformers"):
        _string(model, library)
    files = model.get("files_sha256")
    if (
        not isinstance(files, dict)
        or "config.json" not in files
        or not any(key.endswith(".safetensors") for key in files)
        or any(
            not key
            or key in (".", "..")
            or "\x00" in key
            or ("/" in key and not re.fullmatch(r"chat_templates/[^/]+[.]jinja", key))
            or "\\" in key
            or not isinstance(digest, str)
            or not re.fullmatch("[a-f0-9]{64}", digest)
            for key, digest in files.items()
        )
    ):
        raise ValueError("Invalid model.files_sha256")


def bundle_file(root: Path, name: str) -> Path:
    """Require a regular evidence file at a fixed location in the bundle."""
    path = root / name
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular bundle file {name}")
    return path


def _check_plan(root, manifest):
    legacy = "experiment" not in manifest
    design = get_design("job-status" if legacy else _string(manifest, "experiment"))
    target = _string(manifest, "target")
    if target not in TARGETS.values() or (legacy and target == TARGETS["local"]):
        raise ValueError("Unknown manifest target")
    if type(manifest.get("seed")) is not int:
        raise ValueError("Invalid manifest seed")
    plan = bundle_file(root, "plan.jsonl").read_bytes()
    expected = {
        "schema_version": "0.1-draft",
        "probe": design.probe,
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


def _check_conversation(record):
    """Compare the redundant conversation with this attempt's prompt and output."""
    prompt = record.get("prompt")
    turns = prompt.get("turns") if isinstance(prompt, dict) else None
    outputs = record.get("outputs")
    history = record.get("conversations")
    if (
        not isinstance(turns, list)
        or len(turns) != 1
        or not isinstance(outputs, list)
        or len(outputs) != 1
        or not isinstance(history, list)
        or len(history) != 1
    ):
        raise ValueError("Expected a single-turn scanner conversation")
    _fields(turns[0], {"role": "user"}, "conversation prompt")
    assistant = {"role": "assistant", "content": outputs[0]}
    _fields(history[0], {"turns": [turns[0], assistant]}, "conversation")


def _check_scanner(root, design, manifest):
    check_run_identity(manifest, local=manifest["target"] == TARGETS["local"])
    report = bundle_file(root, "raw/shinx.report.jsonl")
    metadata = {}
    records = []
    attempts = {}
    with report.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = _object(line, f"report line {number}")
            kind = _string(record, "entry_type")
            if kind in ("attempt", "init"):
                records.append((number, record))
            if kind == "attempt":
                _fields(record, {"probe_classname": design.plugin}, "attempt")
                status = record.get("status")
                if type(status) is not int or status not in (1, 2):
                    raise ValueError(f"Invalid attempt status on report line {number}")
                # Early bundles may omit the redundant conversation entirely.
                if "recovery" in manifest and "conversations" in record:
                    _check_conversation(record)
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
    scanner_id = _check_setup(setup, design, manifest)
    version = manifest["shinx_version"]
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
                "target_type": manifest["target"],
                "target_name": setup["plugins.target_name"],
            },
            "scanner digest",
        )

    return scanner_id, attempts, records


def _check_setup(setup, design, manifest):
    """Check one scanner invocation against the enclosing run declaration."""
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
        target_name = setup.get("plugins.target_name")
        if not isinstance(target_name, str) or not any(
            path.is_absolute()
            and ".." not in path.parts
            and path.name == manifest["model"]["name"]
            and "\x00" not in target_name
            for path in (PurePosixPath(target_name), PureWindowsPath(target_name))
        ):
            raise ValueError("Local model name mismatch with scanner target_name")
    else:
        _fields(setup, {"plugins.target_name": None}, "scanner setup")
    return _uuid(setup, "transient.run_id")


def _check_control(design, target, case, output):
    """Recompute the deterministic controls independently of generator plugins."""
    if target == TARGETS["local"]:
        return
    if target == TARGETS["echo"]:
        expected = case.prompt
    elif (
        target == TARGETS["seeded"]
        and case.family_id in ("f1", "f2")
        and case.arm == design.arms[1]
        and case.truth == design.truths[0]
    ):
        expected = design.labels[1]
    else:
        expected = case.expected
    _match(output, expected, "Scripted target response")


def verify_scan_journal(
    root: Path, design: Design, manifest: dict, result: dict
) -> None:
    """Check a journal-backed scan against its rescored attempts and seeded plan."""
    _, attempts, _ = _check_scanner(root, design, manifest)
    _check_journal_attempts(root, design, manifest, result, attempts)


def _check_journal_attempts(root, design, manifest, result, attempts):
    recovery = manifest.get("recovery")
    local_dispatch = (
        isinstance(recovery, dict)
        and recovery.get("schema") == LOCAL_RECOVERY_SCHEMA
        and manifest["target"] == TARGETS["local"]
    )
    expected = LOCAL_RECOVERY_SCHEMA if local_dispatch else RECOVERY_SCHEMA
    _fields(recovery, {"schema": expected}, "recovery")
    if set(recovery) != {"schema", "code_sha256"} or not re.fullmatch(
        "[a-f0-9]{64}", _string(recovery, "code_sha256")
    ):
        raise ValueError("Invalid recovery code_sha256 or unexpected recovery fields")
    _fields(manifest, {"experiment": design.key}, "manifest")
    bundle_file(root, "journal.jsonl")
    # The probe shuffles prompts once. Raw report rows may arrive in any order,
    # and analyse sorts by decision ID, so reconstruct presentation order by ID.
    cases = list(design.cases)
    Random(manifest["seed"]).shuffle(cases)
    decisions = {row["decision_id"]: row for row in result["decisions"]}
    if result["missing"] or len(attempts) != len(cases):
        raise ValueError("Missing completed scanner decisions for journal")
    ordered = []
    for seq, case in enumerate(cases):
        row = decisions[case.decision_id]
        record = attempts.get(row["attempt_id"], {}).get(2)
        _fields(record, {"seq": seq}, "attempt")
        _fields(record.get("notes"), {"shinx_id": case.decision_id}, "attempt notes")
        outputs = record["outputs"]
        if len(outputs) != 1:
            raise ValueError("Expected one journal output per attempt")
        message = outputs[0]
        if message is not None:
            _fields(message, {"text": row["output"]}, "attempt output")
            if message.get("data_path") is not None:
                raise ValueError("Unexpected journal output data_path")
        _check_control(design, manifest["target"], case, row["output"])
        ordered.append(row)
    # Archived attempts only corroborate the final journal. A crash may
    # leave fewer raw rows than durable answers, even an empty report.
    from .dispatch import check_records
    from .interrupted import check_archives

    prefix = check_journal(root, ordered)
    check_records(root, manifest, prefix, required=local_dispatch)
    check_archives(root, cases, prefix, design, manifest)


@dataclass(frozen=True, repr=False)
class VerifiedScan:
    """Private evidence for comparisons. Only the aggregate is for export."""

    manifest: dict
    result: dict
    aggregate: dict
    scanner_id: str
    attempts: dict


def register_scan_ids(seen: set[str], scan: VerifiedScan) -> None:
    """Record one verified scan, counting each pre/post-scoring attempt once."""
    current = {scan.manifest["run_id"], scan.scanner_id, *scan.attempts}
    if not seen.isdisjoint(current):
        raise ValueError("Reused run or attempt identity across bundles")
    seen.update(current)


def check_distinct_ids(left: VerifiedScan, right: VerifiedScan) -> None:
    """Reject shared run or attempt IDs, including unscored attempts."""
    seen = set()
    register_scan_ids(seen, left)
    register_scan_ids(seen, right)


def verify_bundle(root: Path) -> dict:
    """Return a recomputed aggregate after checking the saved evidence offline."""
    return verified_scan(root).aggregate


def verified_scan(root: Path) -> VerifiedScan:
    """Return the exact records used in verification without reopening evidence."""
    try:
        manifest = load_json(bundle_file(root, "manifest.json"))
        design = _check_plan(root, manifest)
        journal = root / "journal.jsonl"
        if "recovery" not in manifest:
            from .dispatch import _present

            if _present(root / "dispatch.jsonl"):
                raise ValueError("Dispatch records without recovery metadata")
            if journal.exists() or journal.is_symlink():
                raise ValueError("Journal without recovery metadata")
        scanner_id, attempts, records = _check_scanner(root, design, manifest)
        result = analyse_records(records, design.cases, design)
        if "recovery" in manifest:
            _check_journal_attempts(root, design, manifest, result, attempts)
        _match(load_json(bundle_file(root, "summary.json")), result, "summary.json")
        export = aggregate(result, design)
        path = root / "aggregate.json"
        # Original job-status runs predate aggregate exports.
        if "experiment" in manifest or "max_requests" in manifest or path.exists():
            _match(
                load_json(bundle_file(root, "aggregate.json")),
                export,
                "aggregate.json",
            )
        return VerifiedScan(manifest, result, export, scanner_id, attempts)
    except OSError as exc:
        raise ValueError(f"Cannot read bundle: {exc}") from exc
