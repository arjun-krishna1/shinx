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


@pytest.mark.parametrize("flags", [[], ["--closure"]])
def test_isolated_summary_has_only_synthetic_counts(tmp_path, flags):
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", pairs.__file__, *flags],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert not run.stderr and not list(tmp_path.iterdir())
    complete = dict(planned=16, submitted=16, clear=16, issue=0, missing=0, declined=0)
    if flags:
        assert json.loads(run.stdout) == dict(
            synthetic=True,
            initial=complete | dict(submitted=14, clear=14, missing=2),
            late_pairs=1,
            missing_returns=1,
        )
        return
    assert json.loads(run.stdout) == dict(
        synthetic=True,
        scripted_clear=complete,
        no_pairs=complete | dict(submitted=0, clear=0, missing=16),
        scripted_issue=complete | dict(clear=15, issue=1),
    )


END = 14 * 86400


@pytest.fixture
def returned(locked):
    sheets, digest = pairs.issue(locked, issued_at=240)
    entries = {
        r: [[END - 1, dict(id=row["id"], status="clear")] for row in rows]
        for r, rows in sheets.items()
    }
    return locked, sheets, digest, entries, END + 1, 240


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_partial_ordered_returns(returned, offset):
    rows = returned[3]["reader-1"]
    rows.pop(2)
    rows[0][0] = END + offset
    rows[1][1].update(status="declined", reason="synthetic decline")
    retained = pairs.close(*returned)
    late = int(offset >= 0)
    assert pairs.replay(*returned, retained) == dict(
        late_pairs=late,
        missing_returns=1,
        initial=dict(
            planned=16,
            submitted=15 - late,
            declined=1,
            clear=14 - late,
            issue=0,
            missing=1 + late,
        ),
    )


def test_empty_record_and_missing_receipt(returned):
    *args, entries, _, issued = returned
    del entries["reader-2"]
    with pytest.raises(ValueError):
        pairs.close(*returned)
    entries["reader-2"] = []
    with pytest.raises(ValueError):
        pairs.close(*args, entries, END - 1, issued)
    at_cutoff = (*args, entries, END, issued)
    retained = pairs.close(*at_cutoff)
    for name in ("reader-1", "reader-2", "closure"):
        partial = {k: v for k, v in retained.items() if k != name}
        with pytest.raises(ValueError):
            pairs.replay(*at_cutoff, partial)
    assert pairs.replay(*at_cutoff, retained)["initial"]["missing"] == 8


@pytest.mark.parametrize("bad", [True, -1, 239, float(END), END + 2])
def test_invalid_arrival(returned, bad):
    returned[3]["reader-1"][0][0] = bad
    with pytest.raises(ValueError):
        pairs.close(*returned)


def test_replay_after_restart(returned):
    # Retain the original receipts outside both worker processes.
    restart = history.custody._restart
    rows = returned[3]["reader-1"]
    rows[0][0] = END
    rows[0][1].update(status="issue", reason="synthetic objection")
    retained = restart(*returned, stage=pairs.close)
    original = restart(*returned, retained, stage=pairs.replay)
    assert original["late_pairs"] == 1 and original["initial"]["clear"] == 15
    rows[0][1]["reason"] = "revised after closure"
    with pytest.raises(ValueError):
        restart(*returned, retained, stage=pairs.replay)
    replacement = pairs.close(*returned)
    assert pairs.replay(*returned, replacement) == original
    with pytest.raises(ValueError):
        pairs.replay(*returned, retained | {"reader-1": replacement["reader-1"]})


def test_different_valid_history(locked, tmp_path):
    # Empty returns remove any incidental difference from the response IDs.
    entries = {reader: [] for reader in pairs.READERS}
    first = locked, *pairs.issue(locked, issued_at=240), entries, END, 240
    retained = pairs.close(*first)
    pairs._prepare(tmp_path)
    other = tmp_path, *pairs.issue(tmp_path, issued_at=240), entries, END, 240
    assert pairs.replay(*other, pairs.close(*other)) == pairs.replay(*first, retained)
    with pytest.raises(ValueError):
        pairs.replay(*other, retained)


@pytest.mark.parametrize("change", ["observed", "arrival", "status", "omit"])
def test_changes_after_close(returned, change):
    retained = pairs.close(*returned)
    *args, entries, observed, issued = returned
    rows = entries["reader-1"]
    if change == "arrival":
        rows[0][0] = issued
    elif change == "status":
        rows[0][1].update(status="declined", reason="synthetic decline")
    elif change == "omit":
        rows.pop()
    altered = (*args, entries, observed + int(change == "observed"), issued)
    pairs.close(*altered)
    with pytest.raises(ValueError):
        pairs.replay(*altered, retained)


def test_late_rows_still_require_valid_reasons(returned):
    rows = returned[3]["reader-1"]
    rows[0][0] = END
    rows[0][1].update(status="declined")
    with pytest.raises(ValueError):
        pairs.close(*returned)


def test_issue_time_bound_at_release(locked):
    entries = {reader: [] for reader in pairs.READERS}
    with pytest.raises(ValueError):
        pairs.close(locked, *pairs.issue(locked), entries, END, 240)
    timed = pairs.issue(locked, issued_at=239)
    with pytest.raises(ValueError):
        pairs.close(locked, *timed, entries, END, 240)
    with pytest.raises(ValueError):
        pairs.score(locked, *timed, entries)


def test_conflicting_copies_need_the_original_closure(returned):
    # Same issue, different reader at the cutoff. Each copy verifies on its own.
    restart = history.custody._restart
    first, second = pairs.READERS
    copies, summaries = {}, {}
    for reader in (first, second):
        row = returned[3][reader][0]
        row[0] = END
        saved = pairs.close(*returned)
        summary = restart(*returned, saved, stage=pairs.replay)
        assert summary["initial"]["clear"] == 15 and summary["late_pairs"] == 1
        copies[reader], summaries[reader] = saved, summary
        row[0] = END - 1

    # The all-timely hybrid matches both chosen reader receipts, but no closure.
    assert summaries[first] == summaries[second]
    mixed = {first: copies[second][first], second: copies[first][second]}
    # Intentionally demonstrate why a new closure cannot replace retained evidence.
    invented = pairs.close(*returned)
    assert all(invented[k] == v for k, v in mixed.items())
    assert pairs.replay(*returned, invented)["initial"]["clear"] == 16
    for saved in copies.values():
        with pytest.raises(ValueError, match="receipt"):
            restart(
                *returned, mixed | {"closure": saved["closure"]}, stage=pairs.replay
            )

    # A delayed receipt validates the original snapshot only at the original time.
    returned[3][first][0][0] = END
    retained = copies[first]
    delayed = {k: v for k, v in retained.items() if k != first}
    with pytest.raises(ValueError, match="receipt"):
        pairs.replay(*returned, delayed)
    delayed[first] = retained[first]
    with pytest.raises(ValueError, match="receipt"):
        pairs.replay(*returned[:4], END + 2, returned[-1], delayed)
    assert restart(*returned, delayed, stage=pairs.replay) == summaries[first]
