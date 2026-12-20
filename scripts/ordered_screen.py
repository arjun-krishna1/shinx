"""Local fixed-order screens. Callers supply the frozen plan and run identity."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shinx"))
try:
    from experiments.journal import Journal, _read
    from experiments.sessions import _save
    from experiments.verification import _match, bundle_file, load_json
finally:
    sys.path.pop(0)


def _inputs(root, manifest, prompts, existing):
    if (
        not isinstance(manifest, dict)
        or not manifest
        or json.loads(json.dumps(manifest, allow_nan=False)) != manifest
    ):
        raise ValueError("Expected a nonempty JSON manifest")
    if (
        not isinstance(prompts, list)
        or not prompts
        or any(type(p) is not str or not p.strip() for p in prompts)
        or len(set(prompts)) != len(prompts)
    ):
        raise ValueError("Expected distinct nonempty prompts")
    # Bind even the unissued suffix and isolate the order from callback mutations.
    order = prompts.copy()
    plan = {
        "count": len(order),
        "sha256": sha256(json.dumps(order, separators=(",", ":")).encode()).hexdigest(),
    }
    if existing:
        _match(load_json(bundle_file(root, "manifest.json")), manifest, "manifest")
        _match(load_json(bundle_file(root, "plan.json")), plan, "plan")
        bundle_file(root, "issued")
        bundle_file(root, "journal.jsonl")
    else:
        root.mkdir(mode=0o700)
        _save(root / "manifest.json", manifest)
        _save(root / "plan.json", plan)
        (root / "issued").touch(mode=0o600, exist_ok=False)
    return order


def _verify(root, order, records):
    if (root / "issued").read_bytes() != b"+" * len(records):
        raise ValueError("Uncertain dispatch. Preserve this run without retry")
    if [row["prompt"] for row in records] != order[: len(records)]:
        raise ValueError("Journal differs from ordered plan")


def execute(
    root: Path, manifest: dict, prompts: list[str], decide, score, resume=False
) -> dict:
    """Score once every prompt has a journalled output, including explicit nulls."""
    order = _inputs(root, manifest, prompts, resume)
    with Journal(root, resume=resume) as journal:
        summary_file = root / "summary.json"
        if summary_file.exists() or summary_file.is_symlink():
            raise ValueError("Completed run. Use replay")
        _verify(root, order, journal.saved_prefix)
        with (root / "issued").open("ab", buffering=0) as issued:

            def marked(prompt):
                if issued.write(b"+") != 1:
                    raise OSError("Dispatch marker write failed")
                os.fsync(issued.fileno())
                return decide(prompt)

            checkpoint = journal.wrap(marked)
            outputs = [checkpoint(prompt) for prompt in order]
            journal.finish()
        summary = score(outputs)
        if not isinstance(summary, dict):
            raise ValueError("Expected a summary object")
        _save(summary_file, summary)
    return summary


def replay(root: Path, manifest: dict, prompts: list[str], score) -> dict:
    """Verify and rescore a complete bundle without opening files for writing."""
    order = _inputs(root, manifest, prompts, True)
    with (root / "journal.jsonl").open("rb") as stream:
        records = _read(stream)
    _verify(root, order, records)
    if len(records) != len(order):
        raise ValueError("Missing decisions")
    saved = load_json(bundle_file(root, "summary.json"))
    summary = score([row["output"] for row in records])
    _match(saved, summary, "summary")
    return summary
