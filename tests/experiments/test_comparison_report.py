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


def test_no_common_valid(tmp_path):
    data = _verified(tmp_path, "stop", ["STOP", None] * 8, [None, "STOP"] * 8)
    report = render_comparison(data)
    assert "No shared valid decisions" in report, "explain disjoint coverage"
    assert report.count("No complete families") == 2, "both measures lack pairs"
    assert "8/16" in report and "0/16" in report, "own validity differs from overlap"
    assert (
        "0.00 pp" not in report and "Undefined" in report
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
