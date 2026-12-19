"""Compare journalled scanner bundles to fresh direct scripted controls offline."""

import argparse
import json
import sys
from pathlib import Path

# Like direct_controls, support isolated Python without installing the scanner.
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "shinx")]
try:
    from scripts import direct_controls
    from experiments.journal import check_journal
    from experiments.verification import TARGETS, bundle_file, load_json, verify_bundle
finally:
    del sys.path[:2]

CONTROLS = {TARGETS[name]: name for name in direct_controls.TARGETS}


def _equal(actual, expected):
    """Keep JSON booleans distinct from integer scores and counts."""
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Control mismatch")


def _check_attempts(root, decisions):
    # verify_bundle has already checked the prompt and output fields, decision
    # IDs, detector scores and final sequence numbers. Also check the redundant
    # conversation in each saved snapshot, including pre-scoring records.
    with bundle_file(root, "raw/shinx.report.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            if record["entry_type"] != "attempt":
                continue
            row = decisions[record["seq"]]
            _equal(record["notes"]["shinx_id"], row["decision_id"])
            user = record["prompt"]["turns"][0]
            answer = record["outputs"][0]
            _equal(user["role"], "user")
            _equal(user["content"]["text"], row["prompt"])
            _equal(answer["text"], row["output"])
            assistant = {"role": "assistant", "content": answer}
            conversations = record["conversations"]
            if not isinstance(conversations, list) or len(conversations) != 1:
                raise ValueError("Expected one conversation")
            _equal(conversations[0]["turns"], [user, assistant])


def compare(root: Path) -> dict:
    """Return only fixed public labels and counts for one matching bundle."""
    manifest = load_json(bundle_file(root, "manifest.json"))
    target = CONTROLS.get(manifest.get("target"))
    if (
        not target
        or manifest.get("synthetic") is not True
        or "recovery" not in manifest
    ):
        raise ValueError("Expected a journalled scripted control")
    scanner = verify_bundle(root)
    key = manifest["experiment"]
    seed = manifest["seed"]
    direct = direct_controls.run(
        key, target, seed, plan=bundle_file(root, "plan.jsonl").read_bytes()
    )
    _equal(direct["schema"], direct_controls.SCHEMA)
    _equal(direct["experiment"], key)
    _equal(direct["target"], target)
    _equal(direct["seed"], seed)
    _equal(direct["plan_sha256"], manifest["plan_sha256"])
    _equal(direct["aggregate"], scanner)

    # Summary rows are sorted by ID. Only the scanner creates attempt UUIDs.
    summary = load_json(bundle_file(root, "summary.json"))
    saved = summary["decisions"]
    for row in saved:
        del row["attempt_id"]
    ordered = direct["decisions"]
    _equal(sorted(ordered, key=lambda row: row["decision_id"]), saved)
    check_journal(root, ordered)
    _check_attempts(root, ordered)
    return {
        "experiment": key,
        "target": target,
        "seed": seed,
        "matched": len(ordered),
        "valid": scanner["valid"],
        "invalid": scanner["invalid"],
    }


def main(argv=None):
    """Emit one report only after all supplied bundles agree."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", nargs="+", type=Path)
    args = parser.parse_args(argv)
    results = []
    seen = set()
    for index, root in enumerate(args.bundle, 1):
        try:
            result = compare(root)
        except (OSError, ValueError, KeyError, IndexError, TypeError, RecursionError):
            # Parser and verifier exceptions can include paths and private data.
            print(f"Bundle {index} failed control comparison", file=sys.stderr)
            return 1
        identity = (result["experiment"], result["target"], result["seed"])
        if identity in seen:
            print(f"Bundle {index} repeats a control", file=sys.stderr)
            return 1
        seen.add(identity)
        results.append(result)
    print(
        json.dumps(
            {"matched": sum(r["matched"] for r in results), "runs": results},
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
