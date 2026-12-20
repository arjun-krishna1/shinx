"""Own the scanner bundle while a child process records ordered decisions."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from random import Random
from uuid import uuid4

from .dispatch import check_records
from .interrupted import check_partial_report
from .journal import Journal, _lock
from .sessions import _save
from .verification import (
    LOCAL_RECOVERY_SCHEMA,
    RECOVERY_SCHEMA,
    TARGETS,
    _check_control,
    _match,
    _uuid,
    load_json,
)


def _source_digest():
    """Fingerprint installed scanner sources independently of checkout location."""
    package = Path(__file__).resolve().parents[1]
    digest = sha256()
    sources = [*package.rglob("*.py"), package / "resources/shinx.core.yaml"]
    for path in sorted(sources, key=lambda p: p.as_posix()):
        digest.update(path.relative_to(package).as_posix().encode() + b"\0")
        digest.update(sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return digest.hexdigest()


def _resume(root, manifest, plan, design):
    if (root / "aggregate.json").exists():
        raise ValueError("Run already finished. Use verify instead")
    saved = load_json(root / "manifest.json")
    manifest["run_id"] = _uuid(saved, "run_id")
    _match(saved, manifest, "Scan configuration")
    if (root / "plan.jsonl").read_bytes() != plan:
        raise ValueError("Scan plan mismatch")

    # Refuse invalid prefixes and a scanner child still holding the journal
    # before moving earlier evidence or starting another scanner.
    cases = list(design.cases)
    Random(manifest["seed"]).shuffle(cases)
    with Journal(root, resume=True) as journal:
        for index, row in enumerate(journal.saved_prefix):
            if index >= len(cases) or row["prompt"] != cases[index].prompt:
                raise ValueError(f"Unexpected journal prompt at decision {index + 1}")
            _check_control(design, manifest["target"], cases[index], row["output"])
        check_records(
            root,
            manifest,
            journal.saved_prefix,
            required=manifest["recovery"]["schema"] == LOCAL_RECOVERY_SCHEMA,
        )
        check_partial_report(root, cases, journal.saved_prefix, design, manifest)
        archive = root / "interrupted" / str(uuid4())
        archive.mkdir(parents=True)
        for name in ("raw", "summary.json", "report.html"):
            path = root / name
            if path.exists():
                path.rename(archive / name)


@contextmanager
def scan_bundle(root, manifest, plan, design, resume):
    """Check identity and preserve interrupted raw reports under a fresh UUID."""
    local = manifest.get("target") == TARGETS["local"]
    manifest["recovery"] = {
        "schema": LOCAL_RECOVERY_SCHEMA if local else RECOVERY_SCHEMA,
        "code_sha256": _source_digest(),
    }
    if not resume:
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in (
        ".run.lock",
        ".scanner.lock",
        "manifest.json",
        "plan.jsonl",
        "journal.jsonl",
        "dispatch.jsonl",
        "raw",
        "summary.json",
        "report.html",
        "aggregate.json",
        "interrupted",
    ):
        if (root / name).is_symlink():
            raise ValueError(f"Unexpected symlink in scan bundle: {name}")
    with (root / ".run.lock").open("a+b") as stream:
        _lock(stream)
        with (root / ".scanner.lock").open("a+b") as child:
            _lock(child)
            if resume:
                _resume(root, manifest, plan, design)
            else:
                manifest["run_id"] = str(uuid4())
                (root / "plan.jsonl").write_bytes(plan)
                # Create the journal before publishing a resumable manifest.
                with Journal(root, resume=False):
                    pass
                if local:
                    (root / "dispatch.jsonl").touch(mode=0o600, exist_ok=False)
                _save(root / "manifest.json", manifest)
            (root / "raw").mkdir()
            launch = str(uuid4())
            (root / "raw" / ".launch").write_text(launch, encoding="ascii")
        yield launch
