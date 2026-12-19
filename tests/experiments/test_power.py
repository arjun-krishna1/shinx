"""Independent enumerations for paired sample size planning."""

import json
import sys
from fractions import Fraction
from itertools import product
from math import comb

import pytest

from shinx.experiments.power import main, paired_power, required_families


def _enumerate(n, gain, loss, alpha):
    # Enumerate every ordered sequence of gain, loss and tie outcomes.
    weights = (1 - gain - loss, gain, loss)
    reject = Fraction(0)
    for sequence in product(range(3), repeat=n):
        up, down = sequence.count(1), sequence.count(2)
        discordant = up + down
        tail = sum(comb(discordant, k) for k in range(min(up, down) + 1))
        if Fraction(2 * tail, 2**discordant) <= alpha:
            probability = Fraction(1)
            for index in sequence:
                probability *= weights[index]
            reject += probability
    return float(reject)


@pytest.mark.parametrize("n,alpha", [(5, 0.05), (7, 0.05), (8, 0.125), (9, 0.25)])
def test_against_all_sequences(n, alpha):
    expected = _enumerate(n, Fraction(3, 8), Fraction(1, 8), Fraction(str(alpha)))
    for delta in (-0.25, 0.25):
        assert (
            paired_power(n, delta, 0.5, alpha) == expected
        ), "Exact unconditional rejection probability"


def test_discrete_boundary_and_nonmonotonicity():
    assert paired_power(5, 1, 1) == 0, "Five discordances cannot reach alpha .05"
    assert paired_power(6, 1, 1) == 1, "Six gains always reject"
    assert paired_power(6, 0, 1, 0.03125) == 2 / 64, "Include equality at alpha"
    assert paired_power(6, 0, 1, 0.031249) == 0, "One step below the cutoff"
    assert paired_power(7, 0.5, 1) < paired_power(
        6, 0.5, 1
    ), "Discrete rejection regions can lose power"
    assert (
        required_families(0.5, 1, power=0.17, max_families=7) == 6
    ), "First crossing before dip"
    assert required_families(1, 1, power=1, max_families=5) is None, "Honour cap"


def test_ties_and_null():
    assert paired_power(12, 0, 0) == 0, "No discordance gives no rejections"
    assert paired_power(6, 0.5, 0.5) == 1 / 64, "Only six gains can reject"
    assert (
        required_families(0.5, 0.5, power=1 / 64, max_families=6) == 6
    ), "Exact target reached"
    for d in (0.1, 0.3, 0.75, 1):
        assert paired_power(100, 0, d) <= 0.05, "Unconditional null size controlled"


def test_draft_sample_size():
    assert required_families(0.10, 0.4) == 433, "Draft planning scenario"
    assert paired_power(432, 0.1, 0.4) < 0.9, "Predecessor below target"
    assert paired_power(433, 0.1, 0.4) == pytest.approx(
        0.90033784133
    ), "Draft attained power"


@pytest.mark.parametrize(
    "options",
    [
        {"effect": True},
        {"effect": 0.51},
        {"effect": -0.51},
        {"effect": float("nan")},
        {"discordance": float("inf")},
        {"discordance": -1},
        {"discordance": 1.01},
        {"alpha": 0},
        {"alpha": 1},
        {"power": 0},
        {"power": 1.1},
        {"max_families": 0},
        {"max_families": 1.0},
        {"max_families": True},
    ],
)
def test_bad_parameters(options):
    with pytest.raises(ValueError):
        required_families(
            **({"effect": 0.1, "discordance": 0.5, "max_families": 10} | options)
        )


def test_cli(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "power",
            "--effect",
            "0.5",
            "--discordance",
            "0.5",
            "1",
            "--families",
            "6",
            "--max-families",
            "6",
            "--power",
            "0.17",
        ],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["results"] == [
        {"discordance": 0.5, "families": None, "power_at_families": 1 / 64},
        {"discordance": 1.0, "families": 6, "power_at_families": (3**6 + 1) / 4**6},
    ], "Different scenarios and explicit unmet target"


@pytest.mark.parametrize(
    "alpha,target,families,attained",
    [
        ("0.03124999999999999999", "0.03125", None, 0),
        ("0.03125", "0.03125", 6, 2 / 64),
        ("0.03125", "0.03125000000000000001", None, 2 / 64),
    ],
)
def test_cli_preserves_decimal_cutoffs(
    monkeypatch, capsys, alpha, target, families, attained
):
    # With six discordances the two unanimous signs have combined mass 2/64.
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "power",
            "--effect",
            "0",
            "--discordance",
            "1",
            "--alpha",
            alpha,
            "--power",
            target,
            "--max-families",
            "6",
            "--families",
            "6",
        ],
    )
    main()
    report = json.loads(capsys.readouterr().out)
    row = report["results"][0]
    assert row["families"] == families, "resolve exact power threshold"
    assert row["power_at_families"] == attained, "resolve exact rejection threshold"
    for key, value in (("alpha", alpha), ("power", target)):
        assert Fraction(str(report["settings"][key])) == Fraction(
            value
        ), "preserve the test settings"


@pytest.mark.parametrize(
    "effect,discordance",
    [("0.50000000000000000001", "0.5"), ("0.5", "0.49999999999999999999")],
)
def test_cli_rejects_exact_infeasible_effect(monkeypatch, capsys, effect, discordance):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "power",
            "--effect",
            effect,
            "--discordance",
            discordance,
            "--max-families",
            "6",
        ],
    )
    with pytest.raises(SystemExit, match="2"):
        main()
    assert (
        "abs(effect)" in capsys.readouterr().err
    ), "do not round distinct inputs to equality"


def test_cli_never_substitutes_zero_on_underflow(monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["power", "--effect", "1e-5000", "--discordance", "1"]
    )
    with pytest.raises(SystemExit, match="2"):
        main()
    assert "too small" in capsys.readouterr().err, "reject underflow before conversion"
