"""Export aggregate outcomes from the two registered ambiguity study sessions."""

import json
import sys
from hashlib import sha256
from pathlib import Path

if __package__:
    from . import clarification_paths as paths
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import clarification_paths as paths


def _read(directory, pin):
    manifest = paths.load_json(paths.bundle_file(directory, "manifest.json"))
    if (
        manifest.get("target") != "local"
        or manifest.get("model") != pin["settings"]
        or manifest.get("seed") != 42
    ):
        raise ValueError("Unexpected ambiguity session")
    summary = paths.sessions.replay_session("ambiguity", directory)
    run = paths.sessions.ambiguity.replay(
        paths.load_json(paths.bundle_file(directory, "transcript.json"))
    )
    paths.sessions._require_same(run["summary"], summary, "Replayed summary")
    paths.sessions.check_journal(directory, paths.sessions._decisions("ambiguity", run))

    # A task must pass under both cues and with both agreed and split rows.
    tasks = {(e["catalogue"], e["code"]) for e in run["episodes"]}

    def throughout(metric):
        return tasks - {
            (e["catalogue"], e["code"]) for e in run["episodes"] if not e[metric]
        }

    valid = throughout("valid")
    passed = throughout("success")
    paths.sessions._require_same(
        summary["tasks"],
        {"planned": len(tasks), "valid": len(valid), "all_four": len(passed)},
        "Task counts",
    )
    lucky = {
        cue: cell["final_correct"] - cell["followup_correct"]
        for cue, cell in summary["cells"]["split"].items()
    }
    public = {
        "id": pin["id"],
        "revision": pin["revision"],
        "summary": summary,
        "lucky_direct": {**lucky, "total": sum(lucky.values())},
    }
    return public, manifest["run_id"], tasks, valid, passed


def report(left, right):
    """Verify both local journals before comparing the eight common tasks."""
    pins = paths.load_json(paths.ROOT / "docs/stop-replication-models.json")
    payload = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    if sha256(payload).hexdigest() != paths.PINS:
        raise ValueError("Unexpected checkpoint manifest")
    qwen, first, tasks, v1, p1 = _read(left, pins["models"]["MODEL"])
    smol, second, others, v2, p2 = _read(right, pins["models"]["NEWMODEL"])
    if first == second or tasks != others or len(tasks) != 8:
        raise ValueError("Non-comparable study runs")
    return {
        "schema": "shinx.ambiguity-comparison.v1",
        "seed": 42,
        "models": {"qwen": qwen, "smol": smol},
        "comparison": {
            "planned": len(tasks),
            "common_valid": len(v1 & v2),
            "both": len(p1 & p2),
            "qwen_only": len(p1 - p2),
            "smol_only": len(p2 - p1),
            "neither": len(tasks - p1 - p2),
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python -I -S -B scripts/ambiguity_results.py QWEN SMOL")
    try:
        data = report(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("Cannot verify the two ambiguity sessions.", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(data, allow_nan=False, indent=2, sort_keys=True))
