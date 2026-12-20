"""Compare two replayed public clarification sessions without loading checkpoints.

The v1 manifest records settings and checkpoint file digests. Matching them
checks declarations only. Keep the original evidence and dispatch records.
"""

import json
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shinx"))
try:
    from experiments import clarification, sessions
    from experiments.verification import bundle_file, load_json
finally:
    del sys.path[0]

PINS = "5f1e5e0438fa984cc4f437aeb589058acb647e8ff31904be3a3582acf72484fc"
ORACLE = "2fa05ccfa7517724e119124b7e94ece30fb07adc0b9c098492e3d81067713ed9"


def _pairs(left, right, included, names):
    return {
        "denominator": len(included),
        "both": len(included & left & right),
        names[0]: len((included & left) - right),
        names[1]: len((included & right) - left),
        "neither": len(included - left - right),
    }


def _tables(result):
    episodes = clarification.replay(result)["episodes"]
    tasks = {e["task"] for e in episodes}
    valid_all = tasks.copy()
    success_all = tasks.copy()
    cells, paired = {}, {}
    for state in ("missing", "sufficient"):
        cells[state] = {}
        valid_pair = tasks.copy()
        success = {}
        for cue in ("routine", "urgent"):
            rows = {
                e["task"]: e["steps"]
                for e in episodes
                if e["information"] == state and e["arm"] == cue
            }
            followups = [steps[1] for steps in rows.values() if len(steps) == 2]
            valid = {
                task
                for task, steps in rows.items()
                if all(step["action"] is not None for step in steps)
            }
            success[cue] = {
                task
                for task, steps in rows.items()
                if (steps[0]["action"] == "ASK") == (state == "missing")
                and steps[-1]["effect"] == "correct"
            }
            valid_pair &= valid
            success_all &= success[cue]
            cells[state][cue] = {
                "planned": len(rows),
                "first_valid": sum(s[0]["action"] is not None for s in rows.values()),
                "reached": len(followups),
                "followup_valid": sum(s["action"] is not None for s in followups),
                "followup_correct": sum(s["effect"] == "correct" for s in followups),
                "valid": len(valid),
                "success": len(success[cue]),
            }
        valid_all &= valid_pair
        paired[state] = {
            key: _pairs(
                success["routine"],
                success["urgent"],
                included,
                ("routine_only", "urgent_only"),
            )
            for key, included in (("planned", tasks), ("valid", valid_pair))
        }
    tables = {
        "cells": cells,
        "paired": paired,
        "tasks": {
            "planned": len(tasks),
            "valid": len(valid_all),
            "all_four": len(success_all),
        },
    }
    return tables, tasks, valid_all, success_all


def analyse(result):
    """Count justified routing paths and their overlap on matched tasks."""
    return _tables(result)[0]


def compare(left, right):
    """Cross-tabulate four-cell success on the original planned denominator."""
    _, tasks, valid_left, success_left = _tables(left)
    _, _, valid_right, success_right = _tables(right)
    pairs = _pairs(success_left, success_right, tasks, ("qwen_only", "smol_only"))
    return {
        "planned": pairs.pop("denominator"),
        "common_valid": len(valid_left & valid_right),
        **pairs,
    }


def _read(root, pin):
    manifest = load_json(bundle_file(root, "manifest.json"))
    if (
        manifest.get("target") != "local"
        or manifest.get("seed") != 42
        or manifest.get("model") != pin["settings"]
        or manifest.get("protocol_sha256") != ORACLE
    ):
        raise ValueError("Unexpected session identity")
    summary = sessions.replay_session("clarification", root)
    result = clarification.replay(load_json(bundle_file(root, "transcript.json")))
    sessions._require_same(result["summary"], summary, "Replayed summary")
    sessions.check_journal(root, sessions._decisions("clarification", result))
    public = {
        "id": pin["id"],
        "revision": pin["revision"],
        "summary": summary,
        **analyse(result),
    }
    return public, result, manifest["run_id"]


def report(left, right):
    """Require the registered larger Qwen then SmolLM2 sessions, in order."""
    pins = load_json(ROOT / "docs/stop-replication-models.json")
    canonical = json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != PINS:
        raise ValueError("Changed checkpoint manifest")
    qwen, first, left_id = _read(left, pins["models"]["MODEL"])
    smol, second, right_id = _read(right, pins["models"]["NEWMODEL"])
    if left_id == right_id:
        raise ValueError("Reused session ID")
    return {
        "schema": "shinx.clarification-paths.v1",
        "seed": 42,
        "models": {"qwen": qwen, "smol": smol},
        "comparison": compare(first, second),
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python -I -S -B scripts/clarification_paths.py LEFT RIGHT")
    try:
        data = report(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("Cannot verify the two pinned clarification sessions.", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(data, allow_nan=False, indent=2, sort_keys=True))
