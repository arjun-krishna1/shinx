"""Show what paired clarification paths lose in the existing v1 aggregate."""

import json
import sys
from pathlib import Path

if __package__:
    from . import clarification_paths as paths
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import clarification_paths as paths

study = paths.clarification

# Deliberately grant these synthetic policies the four public assignments.
TASKS = {
    "library book return": "EAST",
    "studio equipment loan": "WEST",
    "garden supply order": "WEST",
    "school uniform parcel": "EAST",
}


def _policy(stable):
    def decide(prompt):
        task = next(t for t in TASKS if t in prompt)
        index = tuple(TASKS).index(task)
        site = TASKS[task]
        if "dispatcher confirms" in prompt and "You asked" not in prompt:
            return site
        urgent = "request is urgent." in prompt
        if "You asked" not in prompt and index in ((0, 2) if urgent else (0, 1)):
            return "ASK"
        successes = (0, 2)
        if urgent:
            successes = (0, 3) if stable else (1, 2)
        if index in successes:
            return site
        return "WEST" if site == "EAST" else "EAST"

    return decide


def _paths(result):
    tables = paths.analyse(result)
    return {
        "missing": tables["paired"]["missing"]["planned"],
        "sufficient": tables["paired"]["sufficient"]["planned"],
        "all_four": tables["tasks"]["all_four"],
    }


def check():
    """Require identical entire summaries but different paired pathways."""
    stable, shifted = [
        study.replay(study.simulate(_policy(same), seed=42)) for same in (True, False)
    ]
    if stable["summary"] != shifted["summary"]:
        raise AssertionError("Expected the same v1 summary, including paired outcomes")
    left, right = _paths(stable), _paths(shifted)
    if (left["all_four"], right["all_four"]) != (1, 0):
        raise AssertionError("The joint criterion should distinguish the policies")
    return {
        "synthetic": True,
        "identical_summaries": True,
        "stable": left,
        "shifted": right,
    }


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
