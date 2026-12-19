"""Offline dispatch, durable accounting boundaries and private evidence replay."""

import json
from unittest.mock import Mock

import pytest

from shinx.experiments import calibration, metered, tariff
from shinx.experiments.ledger import Ledger
from shinx.experiments.verification import load_json


@pytest.fixture
def config(tmp_path):
    return (
        tmp_path / "private",
        Ledger.create(tmp_path / "team.sqlite", 164992),
        tariff.quote(42, 128, 256, 1, 164992),
    )


def test_exact_cap_and_offline_replay(config, monkeypatch):
    root, ledger, settings = config
    dispatch = Mock(wraps=tariff.fake_dispatch)
    public = metered.run(*config, dispatch=dispatch)
    assert dispatch.call_count == 128, "One physical call per prompt"
    assert public["calibration"]["overall"]["exact"] == 128, "Original copy scores"
    assert public["metering"] == {
        "decisions": 128,
        "attempts": 128,
        "retries": 0,
        "input_units": 37152,
        "output_units": 416,
        "settled_microusd": 77632,
        "held_microusd": 0,
        "outstanding_microusd": 0,
    }, "Actual cost replaces the full hold"
    manifest = load_json(root / "manifest.json")
    first = load_json(root / "receipts" / "1.json")
    for secret in (
        str(root),
        manifest["run_id"],
        ledger.ledger_id,
        first["decision_id"],
        "prompt",
        "receipt_sha256",
    ):
        assert secret not in json.dumps(public), "Public counts omit private evidence"
    ledger.path.rename(root.parent / "disconnected.sqlite")
    monkeypatch.setattr(tariff, "fake_dispatch", lambda _: pytest.fail("dispatched"))
    assert metered.replay(root) == public, "No ledger or fake needed for replay"
    for name in (
        "manifest.json",
        "settlements.json",
        "aggregate.json",
        "receipts/1.json",
    ):
        path = root / name
        saved = path.read_bytes()
        path.write_text("{}", encoding="utf-8")
        with pytest.raises(ValueError):
            metered.replay(root)
        path.write_bytes(saved)
    path = root / "receipts/1.json"
    path.write_bytes((root / "receipts/2.json").read_bytes())
    with pytest.raises(ValueError):
        metered.replay(root)


@pytest.mark.parametrize(
    "change",
    [
        {"target": "other"},
        {"max_attempts": 255},
        {"cap_microusd": 164991},
        {"input_microusd_per_unit": None},
        {"bound_microusd": 1},
        {"retries": True},
    ],
)
def test_repeat_preflight(config, change):
    root, ledger, settings = config
    dispatch = Mock()
    with pytest.raises(ValueError):
        metered.run(root, ledger, settings | change, dispatch=dispatch)
    dispatch.assert_not_called()
    assert ledger.summary()["held_microusd"] == 0, "No admission for invalid quote"
    assert not root.exists(), "No evidence path for invalid quote"


def test_shared_allowance_too_small(config):
    root, _, settings = config
    small = Ledger.create(root.parent / "small.sqlite", 164991)
    dispatch = Mock()
    with pytest.raises(ValueError):
        metered.run(root, small, settings, dispatch=dispatch)
    dispatch.assert_not_called()
    assert small.summary()["held_microusd"] == 0, "No partial hold"


def test_only_free_rejection_retries_and_invalid_is_charged(config):
    root, ledger, _ = config
    prompts = []

    def dispatch(prompt):
        prompts.append(prompt)
        if len(prompts) == 1:
            raise metered.ZeroCostTransient()
        if len(prompts) == 2:
            return "é."
        return tariff.fake_dispatch(prompt)

    result = metered.run(*config, dispatch=dispatch)
    assert (
        prompts[0] == prompts[1] and len(set(prompts)) == 128
    ), "Retry the same item once"
    assert result["metering"]["attempts"] == 129, "Each physical dispatch counted"
    assert result["metering"]["retries"] == 1, "No retry for invalid text"
    assert (
        result["calibration"]["overall"]["invalid"] == 1
    ), "Do not parse malformed answers"
    assert ledger.summary()["settled_microusd"] == sum(
        tariff.actual_cost(p, "é." if i == 0 else tariff.fake_dispatch(p))
        for i, p in enumerate(prompts[1:])
    ), "Charge measured bytes including invalid answers"
    rejection = load_json(root / "receipts/1.json")
    assert (
        rejection["cost_microusd"] == 0 and rejection["outcome"] == "transient"
    ), "Keep free receipt"
    assert metered.replay(root) == result, "Reconstruct retries and scores"


@pytest.mark.parametrize(
    "failure,n", [(metered.ZeroCostTransient, 2), (metered.ZeroCostPermanent, 1)]
)
def test_no_retry_after_final_rejection(config, failure, n):
    dispatch = Mock(side_effect=failure)
    for resume in (False, True):
        with pytest.raises(ValueError, match="final"):
            metered.run(*config, resume=resume, dispatch=dispatch)
    assert dispatch.call_count == n, "No extra dispatch after terminal rejection"
    amounts = config[1].summary()
    assert (
        amounts["held_microusd"] == amounts["outstanding_microusd"] == 0
    ), "Release once"


@pytest.mark.parametrize("outcome", [TimeoutError("secret"), None, "x" * 9])
def test_ambiguous_attempt_stays_reserved(config, outcome):
    _, ledger, _ = config
    dispatch = Mock(side_effect=[outcome])
    for resume in (False, True):
        with pytest.raises(ValueError) as exc:
            metered.run(*config, resume=resume, dispatch=dispatch)
        assert "secret" not in str(exc.value), "Suppress private dispatch errors"
    assert dispatch.call_count == 1, "No reissue of an uncertain call"
    amount = ledger.summary()
    assert amount["outstanding_microusd"] == tariff.attempt_bound(
        dispatch.call_args.args[0]
    ), "Keep full bound"
    assert amount["frozen"] == (
        type(outcome) is str
    ), "Freeze allowance on excess bytes"


def test_kill_before_settlement(config, monkeypatch):
    root, ledger, _ = config
    dispatch = Mock(wraps=tariff.fake_dispatch)

    def stop(*args):
        assert (root / "receipts/1.json").is_file(), "Durable receipt before settlement"
        raise KeyboardInterrupt()

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "settle", stop)
        with pytest.raises(KeyboardInterrupt):
            metered.run(*config, dispatch=dispatch)
    with pytest.raises(ValueError, match="reconciliation"):
        metered.run(*config, resume=True, dispatch=dispatch)
    assert dispatch.call_count == 1, "Receipt alone cannot resolve missing settlement"


@pytest.mark.parametrize("transient", [True, False])
def test_kill_after_settlement(config, monkeypatch, transient):
    root, ledger, settings = config
    original = ledger.settle

    def stop(*args):
        original(*args)
        raise KeyboardInterrupt()

    first = Mock(
        side_effect=metered.ZeroCostTransient if transient else None,
        return_value="oops",
    )
    with monkeypatch.context() as patch:
        patch.setattr(ledger, "settle", stop)
        with pytest.raises(KeyboardInterrupt):
            metered.run(*config, dispatch=first)
    assert (
        root / "journal.jsonl"
    ).read_bytes() == b"", "No journal append before settlement returns"
    dispatch = Mock(wraps=tariff.fake_dispatch)
    other = Ledger.create(root.parent / "other.sqlite", 164992)
    with pytest.raises(ValueError, match="configuration"):
        metered.run(root, other, settings, resume=True, dispatch=dispatch)
    with pytest.raises(ValueError, match="configuration"):
        metered.run(
            root,
            ledger,
            tariff.quote(43, 128, 256, 1, 164992),
            resume=True,
            dispatch=dispatch,
        )
    receipt = root / "receipts/1.json"
    saved = receipt.read_bytes()
    receipt.write_bytes(saved + b" ")
    with pytest.raises(ValueError, match="receipt"):
        metered.run(*config, resume=True, dispatch=dispatch)
    receipt.write_bytes(saved)
    log = root / "journal.jsonl"
    log.write_text(
        json.dumps(
            {"ordinal": 1, "prompt": first.call_args.args[0], "output": "forged"}
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Journal"):
        metered.run(*config, resume=True, dispatch=dispatch)
    dispatch.assert_not_called()
    log.write_bytes(b"")
    result = metered.run(*config, resume=True, dispatch=dispatch)
    assert dispatch.call_count == 127 + int(
        transient
    ), "Recover only confirmed free or unissued calls"
    assert result["metering"]["attempts"] == 128 + int(transient), "No double charge"
    assert result["calibration"]["overall"]["invalid"] == int(
        not transient
    ), "Restore exact prior output"
    assert metered.replay(root) == result, "Recovery remains replayable"
