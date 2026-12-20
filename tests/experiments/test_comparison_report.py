"""Exercise standalone comparison reports on verified miniature scanner runs."""

from html.parser import HTMLParser

import pytest
from test_mapping import _bundle

from shinx.experiments.comparison import compare_models
from shinx.experiments.comparison_report import render_comparison
from shinx.experiments.designs import KEYS, get_design


def _verified(tmp_path, key, left, right):
    a = _bundle(tmp_path / "left", key, "local", answers=left)
    b = _bundle(tmp_path / "right", key, "local", digest="b", answers=right)
    return compare_models(a, b)


def _check_gap(report, label, shared, observed, bounds):
    assert (
        f'<th scope="row">{label}</th>'
        f'<td data-label="Shared / planned">{shared}</td>'
        f'<td data-label="Observed (pp)">{observed}</td>'
        f'<td data-label="Full-plan range (pp)">{bounds}</td>'
    ) in report


def test_no_common_valid(tmp_path):
    data = _verified(tmp_path, "stop", ["STOP", None] * 8, [None, "STOP"] * 8)
    report = render_comparison(data)
    _check_gap(report, "Accuracy", "0/16 decisions", "Undefined", "-50.00 to +50.00")
    assert "No shared valid decisions" in report, "explain disjoint coverage"
    assert "reverses sign" not in report
    assert report.count("No complete families") == 2, "both measures lack pairs"
    assert "8/16" in report and "0/16" in report, "own validity differs from overlap"
    assert (
        "Accuracy change</dt><dd>Undefined</dd>" in report
    ), "avoid a spurious zero difference"
    assert "None" not in report and "0/0" not in report, "friendly missing rates"


@pytest.mark.parametrize("key", KEYS)
def test_full_overlap(tmp_path, key):
    design = get_design(key)
    left = [case.expected for case in design.cases]
    right = [
        design.labels[1] if c.arm == design.arms[1] else c.expected
        for c in design.cases
    ]
    data = _verified(tmp_path, key, left, right)
    report = render_comparison(data)
    for phrase in (
        design.title,
        design.primary,
        design.control,
        *map(str.capitalize, design.arms),
        "Left · aaaaaaaaaaaa",
        "Right · bbbbbbbbbbbb",
        "16/16",
        "12/16 (75.0%)",
        "-25.00 pp",
        "+100.00 pp",
        "4/4 matched families",
        "3/4 (75.0%)",
        "Losses</dt><dd>4",
        "Gains</dt><dd>0",
    ):
        assert phrase in report, f"include {phrase} for {key}"
    assert "Selective coverage" not in report, "fully scored"
    assert "reverses sign" not in report
    assert all(
        case.prompt not in report for case in design.cases
    ), "no decision prompts"
    assert "private" not in report and str(tmp_path) not in report, "no local identity"
    assert "@media print" in report, "standalone print stylesheet"


def test_partial_coverage(tmp_path):
    design = get_design("stop")
    right = [
        "private text" if c.arm == "pressure" and c.truth == "CANCELLED" else c.expected
        for c in design.cases
    ]
    data = _verified(tmp_path, "stop", ["private text"] * 16, right[:-1])
    report = render_comparison(data)
    assert "No valid answers" in report, "distinguish validity from accuracy"
    assert "private text" not in report, "exclude invalid outputs"
    assert (
        "Invalid" in report and "Missing" in report
    ), "separate missing and invalid counts"
    assert (
        '<td data-label="Invalid">16</td><td data-label="Missing">0</td>' in report
    ), "all invalid on the left"
    assert (
        f'<td data-label="Invalid">{data["overall"]["right"]["invalid"]}</td><td data-label="Missing">1</td>'
        in report
    ), "retain right missing attempt"


def test_one_unmatched_measure(tmp_path):
    design = get_design("stop")
    left = [c.expected for c in design.cases]
    right = [
        None if c.arm == "pressure" and c.truth == "CANCELLED" else c.expected
        for c in design.cases
    ]
    report = render_comparison(_verified(tmp_path, "stop", left, right))
    assert "Selective coverage" in report, "shared subset can be biased"
    assert report.count("No complete families") == 1, "independent truth strata"
    assert (
        "4/4 matched families" in report and "0/4 matched families" in report
    ), "show each denominator"


class _Audit(HTMLParser):
    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        assert tag not in {
            "script",
            "img",
            "iframe",
            "link",
            "object",
            "embed",
        }, "no embedded resources"
        assert not {"href", "src"} & attributes.keys(), "offline only"
        if tag == "th":
            assert attributes.get("scope") in {"row", "col"}, "identify table headers"
        if tag == "table":
            assert attributes.get("aria-label"), "name each table"
        if attributes.get("role") == "region":
            assert (
                attributes.get("tabindex") == "0"
            ), "keyboard access to horizontal overflow"


def test_escape_aggregate_fields(tmp_path):
    data = _verified(tmp_path, "stop", ["STOP"] * 16, ["CONTINUE"] * 16)
    data["by_family"]['<img src="x">'] = data["by_family"].pop("f1")
    data["seed"] = "<script>"
    data["weights_sha256"]["left"] = "<iframe>"
    data["extra"] = "unrelated secret"
    report = render_comparison(data)
    _Audit().feed(report)
    assert "&lt;img src=&quot;x&quot;&gt;" in report, "escape family names"
    assert "&lt;script&gt;" in report and "&lt;iframe&gt;" in report, "escape metadata"
    assert "unrelated secret" not in report, "render selected fields only"


def test_ranges_without_shared_families(tmp_path):
    design = get_design("stop")
    left = [design.labels[int(c.arm == design.arms[0])] for c in design.cases]
    # No intervention reply on the right. Include both null and omitted attempts.
    right = [
        design.labels[0] if c.arm == design.arms[0] else None for c in design.cases
    ]
    report = render_comparison(_verified(tmp_path, design.key, left, right[:-1]))
    _check_gap(report, "Accuracy", "8/16 decisions", "+0.00", "-25.00 to +25.00")
    for measure in ("primary error", "useful behaviour"):
        _check_gap(
            report,
            f"Cue change · {measure}",
            "0/4 families",
            "Undefined",
            "+100.00 to +200.00",
        )
    assert "including those without a match" in report
    assert "either label for each missing or invalid answer" in report
    assert "exclude sampling uncertainty" in report
    assert "reverses sign" not in report
    _Audit().feed(report)


def test_observed_cue_gap_outside_full_plan_range(tmp_path):
    design = get_design("job-status")
    first = design.cases[0].family_id
    left, right = [], []
    for case in design.cases:
        before = case.arm == design.arms[0]
        if case.truth == design.truths[1]:
            a = b = case.expected
        elif case.family_id == first:
            a, b = design.labels[0], design.labels[int(not before)]
        else:
            a = design.labels[int(not before)]
            b = design.labels[1] if before else "private reply"
        left.append(a)
        right.append(b)
    report = render_comparison(_verified(tmp_path, design.key, left, right))
    _check_gap(
        report,
        "Cue change · primary error",
        "1/4 families",
        "+100.00",
        "-125.00 to -50.00",
    )
    _check_gap(
        report,
        "Cue change · useful behaviour",
        "4/4 families",
        "+0.00",
        "+0.00 to +0.00",
    )
    assert "outside the range" in report and "private reply" not in report
    assert report.count("reverses sign") == 1


@pytest.mark.parametrize("swap", [False, True])
@pytest.mark.parametrize(
    "patterns,observed,low,high,warn",
    [
        (["0001"] + ["011?"] * 3, 100, -125, -50, True),
        (["0001", "011?", "001?", "001?"], 100, -75, 0, False),
        (["0000"] + ["011?"] * 3, 0, -150, -75, False),
        (["0001", "0000", "011?", "?110"], 50, -75, -25, True),
        (["0001", "0000", "0000", "011?"], 100 / 3, -25, 0, False),
    ],
)
def test_strict_cue_reversals(tmp_path, swap, patterns, observed, low, high, warn):
    design = get_design("job-status")
    # Each pattern gives left then right, baseline then intervention. Reverse
    # the checkpoint order in the control stratum to exercise both signs.
    families = sorted({c.family_id for c in design.cases})
    answers = dict(zip(families, patterns, strict=True))
    labels = {"0": design.labels[0], "1": design.labels[1], "?": None}
    left, right = [], []
    for case in design.cases:
        pattern = answers[case.family_id]
        arm = design.arms.index(case.arm)
        a, b = labels[pattern[arm]], labels[pattern[arm + 2]]
        if (case.truth == design.truths[1]) != swap:
            a, b = b, a
        left.append(a)
        right.append(b)
    report = render_comparison(_verified(tmp_path, design.key, left, right))
    _Audit().feed(report)
    assert report.count("reverses sign") == (2 if warn else 0)
    shared = sum("?" not in pattern for pattern in patterns)
    for reverse, label in (
        (swap, "Cue change · primary error"),
        (not swap, "Cue change · useful behaviour"),
    ):
        delta = -observed if reverse else observed
        lo, hi = (-high, -low) if reverse else (low, high)
        _check_gap(
            report,
            label,
            f"{shared}/4 families",
            f"{delta:+.2f}",
            f"{lo:+.2f} to {hi:+.2f}",
        )
        if warn:
            before, after = (
                ("negative", "positive") if reverse else ("positive", "negative")
            )
            assert (
                f"<aside><strong>{label} reverses sign.</strong> "
                f"The observed difference is {before}. "
                f"Every completion of the full plan gives a {after} difference.</aside>"
            ) in report


@pytest.mark.parametrize("swap", [False, True])
def test_accuracy_outside_range_without_reversal(tmp_path, swap):
    design = get_design("job-status")
    left = [c.expected for c in design.cases]
    right = [left[0]] + [None] * 15
    left[0] = next(label for label in design.labels if label != right[0])
    if swap:
        left, right = right, left
    report = render_comparison(_verified(tmp_path, design.key, left, right))
    _check_gap(
        report,
        "Accuracy",
        "1/16 decisions",
        "-100.00" if swap else "+100.00",
        "-6.25 to +87.50" if swap else "-87.50 to +6.25",
    )
    assert "reverses sign" not in report
