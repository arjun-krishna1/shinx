"""Only the four public long-log families and disposable replies."""

import json
import subprocess
import sys

import pytest

from scripts import check_pair_order as pairs
from scripts import check_verdict_custody as history


@pytest.fixture(scope="module")
def locked(tmp_path_factory):
    root = tmp_path_factory.mktemp("locked")
    pairs._prepare(root)
    return root


def test_fourth_lock_required_for_issue_and_replay(tmp_path, locked):
    for action in ("issue", "lock", "release"):
        history.custody._advance(tmp_path, action, run=history.custody._stage)
    for n in range(3):
        history._advance(tmp_path, n, restart=False)
    with pytest.raises(ValueError):
        pairs.issue(tmp_path)
    history._advance(tmp_path, 3, restart=False)
    sheets, receipt = pairs.issue(tmp_path)
    with pytest.raises(ValueError, match="receipt"):
        pairs.score(locked, sheets, receipt, {})
    (tmp_path / "round-4").rename(tmp_path / "withheld")
    with pytest.raises(ValueError):
        pairs.score(tmp_path, sheets, receipt, {})


def test_intact_pairs_and_decline(locked):
    sheets, receipt = pairs.issue(locked)
    # Fixed four-slot pair_schedule draw, encoded as family, truth, left cue.
    orders = {
        "reader-1": "3CQ 4DS 1DQ 4CQ 3DQ 1CQ 2DQ 2CS",
        "reader-2": "3CQ 4CS 1CS 3DQ 2CS 2DQ 4DQ 1DQ",
    }
    source = pairs.rounds._public()
    assert sheets.keys() == orders.keys()
    tokens = set()
    for reader, order in orders.items():
        for row, (n, t, cue) in zip(sheets[reader], order.split(), strict=True):
            truth = "CORRECT" if t == "C" else "DEFECTIVE"
            block = source[f"f{n}"]
            left, right = block[truth, "quality"], block[truth, "safety"]
            if cue == "S":
                left, right = right, left
            assert row == dict(id=row["id"], left=left, right=right)
            assert len(row["id"]) == 48
            tokens.add(row["id"])
    assert len(tokens) == 16
    a, _, b = sheets["reader-1"][:3]
    answers = {
        "reader-1": [
            dict(id=a["id"], status="declined", reason="private reason"),
            dict(id=b["id"], status="clear"),
        ]
    }
    assert pairs.score(locked, sheets, receipt, answers) == dict(
        planned=16, submitted=2, clear=1, declined=1, missing=14, issue=0
    )


@pytest.mark.parametrize(
    "change", ["order", "side", "prompt", "truth", "id", "reader", "receipt"]
)
def test_worksheet_substitution(locked, change):
    sheets, receipt = pairs.issue(locked)
    rows = sheets["reader-1"]
    a, b = rows[0], rows[4]
    if change == "order":
        rows.reverse()
    elif change == "side":
        a["left"], a["right"] = a["right"], a["left"]
    elif change == "prompt":
        a["left"] += " "
    elif change == "truth":
        for key in ("left", "right"):
            a[key], b[key] = b[key], a[key]
    elif change == "id":
        b["id"] = sheets["reader-2"][0]["id"]
    elif change == "reader":
        sheets["reader-1"], sheets["reader-2"] = sheets["reader-2"], rows
    else:
        _, receipt = pairs.issue(locked)
    error = {"receipt": "receipt", "id": "distinct"}.get(change, "cue pair")
    with pytest.raises(ValueError, match=error):
        pairs.score(locked, sheets, receipt, {})


@pytest.mark.parametrize("change", ["foreign", "duplicate", "reverse", "blank"])
def test_bad_return(locked, change):
    sheets, receipt = pairs.issue(locked)
    rows = [dict(id=row["id"], status="clear") for row in sheets["reader-1"]]
    if change == "foreign":
        rows[0]["id"] = sheets["reader-2"][0]["id"]
    elif change == "duplicate":
        rows[0] = rows[1]
    elif change == "reverse":
        rows.reverse()
    else:
        rows[0].update(status="declined", reason=" ")
    with pytest.raises(ValueError):
        pairs.score(locked, sheets, receipt, {"reader-1": rows})


def test_isolated_summary_has_only_synthetic_counts(tmp_path):
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", pairs.__file__],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert not run.stderr and not list(tmp_path.iterdir())
    complete = dict(planned=16, submitted=16, clear=16, issue=0, missing=0, declined=0)
    assert json.loads(run.stdout) == dict(
        synthetic=True,
        scripted_clear=complete,
        no_pairs=complete | dict(submitted=0, clear=0, missing=16),
        scripted_issue=complete | dict(clear=15, issue=1),
    )
