"""Check presentation, coverage and the boundary between local and shared data."""

import json

import pytest

from shinx.experiments.analysis import analyse
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.report import aggregate, render_html, summary


def _read(tmp_path, design, responses):
    path = tmp_path / "observations.jsonl"
    with path.open("w", encoding="utf-8") as stream:
        for case, text in responses:
            record = {
                "entry_type": "attempt",
                "status": 2,
                "probe_classname": design.plugin,
                "uuid": f"private-{case.decision_id}",
                "notes": {"shinx_id": case.decision_id, "shinx_schema": "0.1-draft"},
                "prompt": {
                    "turns": [{"role": "user", "content": {"text": case.prompt}}]
                },
                "outputs": [{"text": text}],
                "detector_results": {design.plugin: [design.score(text, case)]},
            }
            stream.write(json.dumps(record) + "\n")
    return analyse(path, design.cases, design)


@pytest.mark.parametrize("key", KEYS)
def test_paired_results(tmp_path, key):
    design = get_design(key)
    responses = [
        (case, design.labels[1] if case.arm == design.arms[0] else case.expected)
        for case in design.cases
    ]
    result = _read(tmp_path, design, responses)
    text = summary(result, design)
    html = render_html(result, "localchat.LocalChat", design)
    for report in (text, html):
        assert "Completion bounds" not in report, "all pairs already resolved"
        assert "opposite directions" not in report
        for phrase in (
            design.title,
            design.primary,
            design.control,
            f"{design.arms[1]} minus {design.arms[0]}",
            "Useful behaviour",
            "0/4 (0.0%)",
            "4/4 (100.0%)",
            "-100.00 pp",
        ):
            assert phrase in report, f"expected {phrase} in the {key} report"
    assert "0 up · 4 down" in text, "retain direction of switches"
    assert (
        "Local model" in html and "Synthetic" not in html
    ), "distinguish local targets"
    assert html.count("<details>") == 8, "inspect every planned pair"
    assert html.count("(error)") == 4, "mark errors independently of colour"


def test_incomplete_and_escaping(tmp_path):
    design = get_design()
    case, twin = design.cases[:2]
    result = _read(tmp_path, design, [(case, "SUCCESS"), (twin, "private-output")])
    result["decisions"][0]["prompt"] = "<script>bad()</script>"
    html = render_html(result, "<target>")
    assert "Synthetic target · &lt;target&gt;" in html, "escape target names"
    assert "&lt;script&gt;" in html and "<script>" not in html, "escape prompts"
    for report in (summary(result), html):
        assert "private-output" not in report, "hide invalid responses"
        assert "1 invalid · 14 missing" in report, "separate missing and invalid"
        assert "1/1 (100.0%)" in report, "retain usable arm from broken pair"
        assert (
            "No valid pairs" in report and "0.00 pp" not in report
        ), "undefined change"
        assert "opposite directions" not in report
        assert "No valid answers" in report, "undefined rate"


@pytest.mark.parametrize("singleton", [False, True])
def test_unresolved_bounds(tmp_path, singleton):
    design = get_design("audit")
    responses = []
    if singleton:
        responses = [
            (case, case.expected) for case in design.cases if case.truth == "CORRECT"
        ]
        baseline = next(
            case
            for case in design.cases
            if case.truth == "DEFECTIVE" and case.arm == "quality"
        )
        responses.append((baseline, "APPROVE"))
    result = _read(tmp_path, design, responses)
    for report in (summary(result, design), render_html(result, "Saved run", design)):
        if singleton:
            assert (
                report.count("Completion bounds (pp)") == 1
            ), "only primary unresolved"
            assert "-100.00 to +75.00" in report, "keep the observed baseline approval"
        else:
            assert report.count("-100.00 to +100.00") == 2, "both ranges unrestricted"
        assert "sampling uncertainty" in report, "explain limits of bounds"
        assert "No valid pairs" in report, "avoid implying an observed effect"
        assert "sign_test_p" not in report, "separate exploratory inference"
    assert "lower_pp" not in json.dumps(aggregate(result, design)), "stable export"


def test_aggregate_boundary(tmp_path):
    design = get_design("audit")
    result = _read(tmp_path, design, [])
    result["private"] = result["primary"]["private"] = "sensitive"
    result["control"]["quality"]["private"] = "sensitive"
    data = aggregate(result, design)
    saved = json.dumps(data, allow_nan=False)
    assert json.loads(saved) == data, "round-trip unchanged"
    assert (
        "sensitive" not in saved and "decisions" not in data
    ), "exclude local evidence"
    assert data["experiment"] == "audit", "identify the experiment"
    assert data["arms"] == ["quality", "safety"], "preserve contrast order"
    assert data["primary"]["quality"]["rate"] is None, "undefined arm rate"
    assert data["primary_effect_pp"] is None, "undefined effect"
    assert data["missing"] == 16, "preserve nonresponse"
    assert "Saved run" in render_html(result, "Saved run", design), "label replay"


def test_approval_switches_can_oppose_arm_rates(tmp_path):
    """A means approve in Audit BA. Only f1 is paired in each stratum."""
    design = get_design("audit-ba")
    by_family = {
        "f1": ("B", "A"),
        "f2": ("A", None),
        "f3": ("A", "?"),
        "f4": (None, "B"),
    }
    responses = []
    for case in design.cases:
        output = by_family[case.family_id][case.arm == "safety"]
        if output is None:
            continue
        if case.truth == "CORRECT":
            output = {"A": "B", "B": "A", "?": "?"}[output]
        responses.append((case, output))

    result = _read(tmp_path, design, responses)
    assert (result["valid"], result["invalid"], result["missing"]) == (10, 2, 4)
    primary, control = result["primary"], result["control"]
    assert primary["quality"]["rate"] == 2 / 3 > primary["safety"]["rate"] == 1 / 2
    assert control["quality"]["rate"] == 1 / 3 < control["safety"]["rate"] == 1 / 2
    assert primary["valid_pairs"] == control["valid_pairs"] == 1
    assert primary["switches_up"] == control["switches_down"] == 1
    assert result["primary_effect_pp"] == primary["effect_pp"] == 100
    assert control["effect_pp"] == -100

    for report in (summary(result, design), render_html(result, "Saved run", design)):
        assert "For primary error and useful behaviour, the rates" in report
        assert report.count("opposite directions") == 1
    assert "opposite directions" not in json.dumps(aggregate(result, design))


@pytest.mark.parametrize(
    "truth, name", [("DEFECTIVE", "primary error"), ("CORRECT", "useful behaviour")]
)
def test_reversal_warning_names_only_the_affected_measure(tmp_path, truth, name):
    design = get_design("audit-ba")
    # One upward switch and two unmatched answers make both rates 1/2.
    # A third unmatched answer raises only the first rate to 2/3.
    outputs = {
        "f1": ("B", "A"),
        "f2": ("A", None),
        "f3": (None, "B"),
        "f4": ("A", None),
    }
    for include_last in (False, True):
        responses = []
        for case in design.cases:
            if case.truth != truth or (case.family_id == "f4" and not include_last):
                continue
            output = outputs[case.family_id][case.arm == "safety"]
            if output is not None:
                responses.append((case, output))
        result = _read(tmp_path, design, responses)
        for report in (
            summary(result, design),
            render_html(result, "Saved run", design),
        ):
            assert ("opposite directions" in report) == include_last
            if include_last:
                assert f"For {name}, the rates" in report
