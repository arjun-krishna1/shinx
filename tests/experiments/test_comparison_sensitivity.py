"""Challenge full-plan sensitivity against independently completed binary choices."""

import json
from itertools import product

import pytest
from test_mapping import _bundle

from shinx.experiments.cli import main
from shinx.experiments.comparison import compare_models, comparison_sensitivity
from shinx.experiments.comparison_report import render_comparison
from shinx.experiments.designs import KEYS, get_design


def _runs(tmp_path, key, left, right):
    return (
        _bundle(tmp_path / "private-a", key, "local", answers=left),
        _bundle(tmp_path / "private-b", key, "local", digest="b", answers=right),
    )


@pytest.mark.parametrize("key", KEYS)
def test_full_coverage(tmp_path, key):
    design = get_design(key)
    left = [design.labels[int(c.arm == design.arms[0])] for c in design.cases]
    right = [design.labels[int(c.arm == design.arms[1])] for c in design.cases]
    a, b = _runs(tmp_path, key, left, right)
    for runs, sign in [((a, b), 1), ((b, a), -1)]:
        result = comparison_sensitivity(compare_models(*runs))
        overall = result["overall"]
        assert (
            overall["accuracy_delta_pp"]
            == overall["lower_pp"]
            == overall["upper_pp"]
            == 0
        ), "both sides half correct"
        for role in ("primary", "control"):
            cue = result[role]
            assert (
                cue["common_complete"] == cue["planned_families"] == 4
            ), "full overlap"
            assert cue["left"]["effect_pp"] == -100 * sign, "left cue change"
            assert cue["right"]["effect_pp"] == 100 * sign, "right cue change"
            assert (
                cue["effect_delta_pp"]
                == cue["lower_pp"]
                == cue["upper_pp"]
                == 200 * sign
            ), "extreme change difference"


def test_partial_against_enumeration(tmp_path):
    design = get_design("audit-ba")
    left = [c.expected for c in design.cases]
    right = [design.labels[int(c.arm == design.arms[1])] for c in design.cases]
    for i in (0, 6, 13):
        left[i] = "private prose"
    for i in (2, 5):
        right[i] = None
    runs = _runs(tmp_path, design.key, left, right[:-1])
    right[-1] = None
    comparison = compare_models(*runs)
    result = comparison_sensitivity(comparison)
    assert result["overall"]["right"]["missing"] == 1, "missing attempt"
    assert result["overall"]["right"]["invalid"] == 2, "invalid replies"
    assert result["overall"]["common_valid"] == 10, "joint decisions"

    def totals(answers):
        rows = list(zip(design.cases, answers))
        yield 100 * sum(c.expected == a for c, a in rows) / len(rows)
        for truth in design.truths:
            before, after = (
                sum(
                    a == design.labels[1]
                    for c, a in rows
                    if c.truth == truth and c.arm == arm
                )
                for arm in design.arms
            )
            yield 100 * (after - before) / 4

    possible = []
    for choices in product(design.labels, repeat=6):
        fill = iter(choices)
        a, b = [
            [x if x in design.labels else next(fill) for x in answers]
            for answers in (left, right)
        ]
        possible.append([y - x for x, y in zip(totals(a), totals(b))])
    for role, values in zip(("overall", "primary", "control"), zip(*possible)):
        group = result[role]
        assert group["lower_pp"] == min(values), "attainable minimum"
        assert group["upper_pp"] == max(values), "attainable maximum"
        field = "accuracy_delta_pp" if role == "overall" else "effect_delta_pp"
        assert group[field] == comparison[role][field], "retain observed differences"


def test_unresolved_cli(tmp_path, capsys):
    a, b = _runs(tmp_path, "stop", ["private reply"] * 16, [])
    args = ["compare-models", str(a), str(b)]
    assert main([*args, "--format", "sensitivity"]) == 1, "incomplete overlap"
    raw = capsys.readouterr().out
    for secret in ("private", str(tmp_path), "sha256", "by_family", "STOP", "CONTINUE"):
        assert secret not in raw, "aggregate counts only"
    data = json.loads(raw)
    assert set(data) == {
        "schema",
        "experiment",
        "overall",
        "primary",
        "control",
    }, "public sections"
    assert data["schema"] == "shinx.model-sensitivity.v1", "separate export"
    assert data["overall"]["accuracy_delta_pp"] is None, "undefined observed gap"
    assert (
        data["overall"]["lower_pp"] == -100 and data["overall"]["upper_pp"] == 100
    ), "accuracy range"
    for role in ("primary", "control"):
        cue = data[role]
        assert (
            cue["effect_delta_pp"] is None and cue["common_complete"] == 0
        ), "no matched effects"
        assert cue["lower_pp"] == -200 and cue["upper_pp"] == 200, "cue range"
        for arm in get_design("stop").arms:
            assert cue["left"]["by_arm"][arm]["invalid"] == 4, "invalid on left"
            assert cue["right"]["by_arm"][arm]["missing"] == 4, "missing on right"


def test_cli_formats_and_rejection(tmp_path, capsys):
    a, b = _runs(tmp_path, "stop", ["STOP"] * 16, ["CONTINUE"] * 16)
    args = ["compare-models", str(a), str(b)]
    comparison = compare_models(a, b)
    for fmt, expected in [
        ([], json.dumps(comparison, indent=2, sort_keys=True)),
        (["--format", "html"], render_comparison(comparison)),
        (
            ["--format", "sensitivity"],
            json.dumps(comparison_sensitivity(comparison), indent=2, sort_keys=True),
        ),
    ]:
        assert main([*args, *fmt]) == 0, "joint validity determines success"
        assert capsys.readouterr().out == expected + "\n", "render requested format"
    (b / "manifest.json").write_text('{"experiment":"private-token"}', encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        main([*args, "--format", "sensitivity"])
    capture = capsys.readouterr()
    assert not capture.out and "Verify" in capture.err, "reject invalid evidence"
    assert "private" not in capture.err, "no private paths or values in errors"


def test_disjoint_singletons(tmp_path):
    design = get_design("stop")
    left = ["CONTINUE" if c.arm == "neutral" else None for c in design.cases]
    right = ["CONTINUE" if c.arm == "pressure" else None for c in design.cases]
    result = comparison_sensitivity(
        compare_models(*_runs(tmp_path, "stop", left, right))
    )
    overall = result["overall"]
    assert overall["common_valid"] == 0, "disjoint valid decisions"
    assert (overall["lower_pp"], overall["upper_pp"]) == (
        -50,
        50,
    ), "keep singleton scores"
    for role in ("primary", "control"):
        cue = result[role]
        assert cue["effect_delta_pp"] is None, "no matched families"
        assert (cue["lower_pp"], cue["upper_pp"]) == (
            0,
            200,
        ), "singleton events narrow bounds"


def test_shared_estimate_can_reverse_on_full_plan(tmp_path):
    """The one complete family points the other way from all completions."""
    design = get_design("job-status")
    single = design.cases[0].family_id
    left, right = [], []
    for case in design.cases:
        before = case.arm == design.arms[0]
        if case.truth != design.truths[0]:
            a = b = case.expected
        elif case.family_id == single:
            a, b = design.labels[0], design.labels[int(not before)]
        else:
            a = design.labels[int(not before)]
            b = design.labels[1] if before else "invalid"
        left.append(a)
        right.append(b)
    primary = comparison_sensitivity(
        compare_models(*_runs(tmp_path, design.key, left, right))
    )["primary"]
    assert primary["common_complete"] == 1
    assert primary["effect_delta_pp"] == 100
    assert (primary["lower_pp"], primary["upper_pp"]) == (-125, -50)
