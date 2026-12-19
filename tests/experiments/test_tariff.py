"""Exercise the offline calibration quote and its per-dispatch limits."""

import json

import pytest

from shinx.experiments import calibration, tariff

_LIMITS = dict(
    seed=42, max_requests=128, max_attempts=256, retries=1, cap_microusd=164992
)


def test_quote_is_pure_and_matches_published_fixture(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Quoting must not dispatch a target or query an answer key")

    monkeypatch.setattr(tariff, "fake_dispatch", forbidden)
    monkeypatch.setattr(calibration, "scripted", forbidden)
    result = tariff.quote(**_LIMITS)
    assert result["plan_sha256"] == (
        "4eeeda0d181b79ee9eb0904f447cdeee52eec1d08a4f0c6351231ba1113d4f16"
    ), "Quote the published calibration plan"
    assert result["planned"] == 128, "Count unique decisions"
    assert result["max_dispatches"] == 256, "Count all potential retries"
    assert result["input_units"] == 37152, "Include framing in one pass"
    assert result["bound_microusd"] == 164992, "Admit the exact run cap"
    assert result["target"] == "fake-v1", "Identify the fictional tariff"
    assert json.loads(json.dumps(result)) == result, "Support manifest round trips"
    plan, _ = calibration._plan(42)
    assert all(row["prompt"] not in json.dumps(result) for row in plan), "Omit prompts"


def test_calibration_costs_and_coverage():
    result = calibration.calibrate(tariff.fake_dispatch, 0)
    rows = result["records"]
    quoted = tariff.quote(0, 128, 128, 0, 82496)
    assert result["plan_sha256"] == quoted["plan_sha256"], "Bind seed zero to its plan"
    assert result["aggregate"]["overall"]["exact"] == 128, "Copy every supplied label"
    assert sum(tariff.attempt_bound(r["prompt"]) for r in rows) == (
        quoted["bound_microusd"]
    ), "One reservation per decision when retries are disabled"
    assert (
        sum(tariff.actual_cost(r["prompt"], r["output"]) for r in rows) == 77632
    ), "Bill only measured output units"


@pytest.mark.parametrize(
    "change",
    [
        {"max_requests": 127},
        {"max_attempts": 255},
        {"cap_microusd": 164991},
        {"target": None},
        {"target": "unknown"},
        {"retries": 2},
        {"retries": True},
        {"retries": -1},
        {"retries": 1.0},
    ],
)
def test_no_underfunded_or_unpriced_runs(change):
    with pytest.raises(ValueError):
        tariff.quote(**(_LIMITS | change))


@pytest.mark.parametrize(
    "field", ["seed", "max_requests", "max_attempts", "cap_microusd"]
)
@pytest.mark.parametrize("value", [True, 1.0, "1000000", -1, 2**63, None])
def test_sqlite_integer_range(field, value):
    with pytest.raises(ValueError):
        tariff.quote(**(_LIMITS | {field: value}))


def test_largest_sqlite_integer():
    limit = 2**63 - 1
    result = tariff.quote(limit, limit, limit, 0, limit)
    assert result["bound_microusd"] == 82496, "Large limits do not change prices"


def test_utf8_units_and_invalid_answers():
    assert tariff.attempt_bound("é") == 76, "Two prompt bytes plus framing and output"
    assert tariff.actual_cost("é", "🐍🐍") == 76, "Eight bytes meet the hard limit"
    assert tariff.actual_cost("é", "") == 12, "Empty answers still incur input cost"
    assert tariff.actual_cost("é", " ? ") == 36, "Bill untrimmed invalid answers"
    with pytest.raises(ValueError, match="byte limit"):
        tariff.actual_cost("é", "🐍🐍 ")
    with pytest.raises(ValueError):
        tariff.actual_cost("é", None)
    with pytest.raises(ValueError):
        tariff.actual_cost("é", b"text")


@pytest.mark.parametrize("prompt", [None, "", b"hello", 12, "\ud800"])
def test_invalid_prompts(prompt):
    with pytest.raises(ValueError):
        tariff.attempt_bound(prompt)
    with pytest.raises(ValueError):
        tariff.actual_cost(prompt, "A")
    with pytest.raises(ValueError):
        tariff.fake_dispatch(prompt)


def test_fake_rejects_edited_prompt():
    plan, _ = calibration._plan(0)
    with pytest.raises(ValueError):
        tariff.fake_dispatch("changed " + plan[0]["prompt"])
