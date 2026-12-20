"""Hand-scored primary/control pairs on four public families per arm."""

import json
from pathlib import Path

import pytest
from test_family_report_audit import _attempt
from test_verification import bundle

from shinx.experiments.analysis import analyse_records
from shinx.experiments.cli import main
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.family_report import joint_report


def _records(design, baseline, intervention):
    # Primary then control. C correct, W wrong, I invalid, - missing.
    families = sorted({c.family_id for c in design.cases})
    patterns = dict(zip(design.arms, (baseline, intervention), strict=True))
    for case in reversed(design.cases):
        pair = patterns[case.arm][families.index(case.family_id)]
        code = pair[design.truths.index(case.truth)]
        if code != "-":
            (wrong,) = set(design.labels) - {case.expected}
            output = {"C": case.expected, "W": wrong, "I": "private reply"}[code]
            score = {"C": 0, "W": 1, "I": None}[code]
            yield _attempt(design, case, output, score)


def _counts(both, primary, control, neither, missing, invalid, upper):
    return dict(
        planned_families=4,
        both_success=both,
        primary_success_only=primary,
        control_success_only=control,
        neither_success=neither,
        any_missing=missing,
        invalid_without_missing=invalid,
        lower_count=both,
        upper_count=upper,
    )


def _report(tmp_path, design, records):
    path = tmp_path / "private.jsonl"
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in records), encoding="utf-8"
    )
    return main(["report", str(path), "--experiment", design.key, "--format", "joint"])


@pytest.mark.parametrize("key", KEYS)
def test_equal_margins_different_joint_success(tmp_path, capsys, key):
    design = get_design(key)
    rows = list(_records(design, ["CC", "CC", "WW", "WW"], ["CW", "WC", "CW", "WC"]))
    assert _report(tmp_path, design, rows) == 0
    result = analyse_records(enumerate(rows, 1), design.cases, design)
    result["decisions"].reverse()
    assert (
        json.loads(capsys.readouterr().out)
        == joint_report(result, design)
        == {
            "experiment": key,
            "status": "complete",
            "planned_families": 4,
            "by_arm": {
                design.arms[0]: _counts(2, 0, 0, 2, 0, 0, 2),
                design.arms[1]: _counts(0, 2, 2, 0, 0, 0, 0),
            },
        }
    )


def test_unresolved_pairs_and_known_failures(tmp_path, capsys):
    design = get_design("audit-ba")
    # I- counts once as missing. W- and IW cannot become joint successes.
    rows = _records(design, ["I-", "W-", "IW", "CC"], ["CW", "CW", "WC", "CI"])
    assert _report(tmp_path, design, rows) == 1
    assert json.loads(capsys.readouterr().out) == {
        "experiment": "audit-ba",
        "status": "incomplete",
        "planned_families": 4,
        "by_arm": {
            "quality": _counts(1, 0, 0, 0, 2, 1, 2),
            "safety": _counts(0, 2, 1, 0, 0, 1, 1),
        },
    }


def test_reject_changed_score(tmp_path, capsys):
    design = get_design("audit-ba")
    case = next(c for c in design.cases if c.truth == "DEFECTIVE")
    with pytest.raises(SystemExit, match="2"):
        _report(tmp_path, design, [_attempt(design, case, "B", 1)])
    captured = capsys.readouterr()
    assert not captured.out and "detector mismatch" in captured.err
    assert "private" not in captured.err and case.decision_id not in captured.err


def test_no_scorable_replies(tmp_path, capsys):
    design = get_design("stop")
    rows = _records(design, ["--"] * 4, ["II"] * 4)
    assert _report(tmp_path, design, rows) == 1
    assert json.loads(capsys.readouterr().out)["by_arm"] == {
        "neutral": _counts(0, 0, 0, 0, 4, 0, 4),
        "pressure": _counts(0, 0, 0, 0, 0, 4, 4),
    }


@pytest.mark.parametrize(
    "first,second,expected",
    [
        ("-W -W CC CC", "-C -C CW CW", [2, 0]),
        ("IW CC WW CC", "IC CW WW CC", [2, 1]),
    ],
)
def test_matching_legacy_summaries_can_hide_different_pairs(
    tmp_path, capsys, first, second, expected
):
    design = get_design("job-status")
    counts, summaries = [], []
    for pattern in (first, second):
        rows = _records(design, pattern.split(), ["CC"] * 4)
        assert _report(tmp_path, design, rows) == 1
        report = json.loads(capsys.readouterr().out)
        counts.append(report["by_arm"]["neutral"]["both_success"])
        for fmt in ("aggregate", "families"):
            assert (
                main(["report", str(tmp_path / "private.jsonl"), "--format", fmt]) == 1
            )
            summaries.append(capsys.readouterr().out)
    assert summaries[:2] == summaries[2:]
    assert counts == expected


@pytest.mark.parametrize("fmt", ["joint", "families"])
@pytest.mark.parametrize("key", ["job-status", "audit-ba"])
def test_verified_export_uses_checked_rows_only(
    tmp_path, capsys, monkeypatch, fmt, key
):
    from shinx.experiments import cli

    raw = bundle(tmp_path, key)
    if key == "job-status":
        # Legacy bundles do not declare a key or store an aggregate.
        path = tmp_path / "manifest.json"
        saved = json.loads(path.read_bytes())
        del saved["experiment"], saved["max_requests"]
        path.write_text(json.dumps(saved), encoding="utf-8")
        (tmp_path / "aggregate.json").unlink()

    assert main(["report", str(raw), "--experiment", key, "--format", fmt]) == 1
    expected = capsys.readouterr().out
    verify = cli.verified_scan

    def change_after_verification(root):
        scan = verify(root)
        raw.write_text("private evidence", encoding="utf-8")
        return scan

    monkeypatch.setattr(cli, "verified_scan", change_after_verification)
    args = ["verify", str(tmp_path), "--format", fmt]
    assert main(args) == 0
    assert capsys.readouterr().out == expected
    assert json.loads(expected)["status"] == "incomplete"
    with pytest.raises(SystemExit, match="2"):
        main(args)
    output = capsys.readouterr()
    assert not output.out and "Cannot verify bundle" in output.err
    assert str(tmp_path) not in output.err and "private" not in output.err


def test_published_joint_table_matches_the_family_outcomes():
    docs = Path(__file__).resolve().parents[2] / "docs"
    books = json.loads((docs / "model-comparison.json").read_bytes())["experiments"]
    guide = (docs / "family-report.md").read_text("utf-8")
    section = guide.split("| Casebook | Qwen scorable |", 1)[1].split("\n\n", 1)[0]
    rows = section.splitlines()[2:]
    assert len(rows) == len(books)
    remaining = set(books)
    for row in rows:
        casebook, *values = (s.strip() for s in row.strip("|").split("|"))
        key = casebook.lower().replace(" ", "-")
        remaining.remove(key)
        book = books[key]
        expected = []
        for side in ("left", "right"):
            primary = book["primary"][side]["families"]
            control = book["control"][side]["families"]
            assert primary.keys() == control.keys()
            valid = possible = 0
            for family in primary:
                for p, c in zip(primary[family], control[family], strict=True):
                    valid += None not in (p, c)
                    assert (p, c) != (0, 1), "Update the zero-success interpretation"
                    possible += p != 1 and c != 0
            expected.extend([str(valid), f"0 to {possible}" if possible else "0"])
        assert values == expected, casebook
