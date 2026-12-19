"""Exact power planning for one paired binary outcome per independent family."""

import argparse
import json
from collections import deque
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from math import lcm


def _fraction(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, Fraction)):
        raise ValueError(f"Expected a finite number for {name}")
    try:
        return Fraction(str(value))
    except ValueError as exc:
        raise ValueError(f"Expected a finite number for {name}") from exc


def _powers(limit, effect, discordance, alpha):
    """Yield exact power numerators and denominators in ascending family count."""
    if type(limit) is not int or limit < 1:
        raise ValueError("Expected a positive integer number of families")
    effect = abs(_fraction(effect, "effect"))
    discordance = _fraction(discordance, "discordance")
    alpha = _fraction(alpha, "alpha")
    if not effect <= discordance <= 1:
        raise ValueError("Require abs(effect) <= discordance <= 1")
    if not 0 < alpha < 1:
        raise ValueError("Require 0 < alpha < 1")

    # Integer weights avoid rounding at discrete test and power thresholds.
    gain = (discordance + effect) / 2
    loss = (discordance - effect) / 2
    scale = lcm(gain.denominator, loss.denominator)
    up, down = int(gain * scale), int(loss * scale)
    tie = scale - up - down
    denominator = 1
    null = [1]
    alternative = [1]
    rejected = [0]

    for n in range(1, limit + 1):
        denominator *= scale
        # First consider n discordant families. Under the null all sign
        # sequences are equally likely. Under the alternative weight each
        # sequence by its gains and losses, leaving ties for the next step.
        null = [a + b for a, b in zip([0] + null, null + [0])]
        alternative = [
            up * a + down * b for a, b in zip([0] + alternative, alternative + [0])
        ]
        tail = 0
        mass = 0
        critical = alpha.numerator * (1 << n)
        for j in range((n + 1) // 2):
            tail += null[j]
            if 2 * tail * alpha.denominator > critical:
                break
            mass += alternative[j] + alternative[n - j]

        # Entry j fixes j discordances and allows the remaining n-j families
        # to tie or disagree. A new family either ties (old entry times tie)
        # or contributes one more discordance (updated entry to the right).
        rejected.append(mass)
        for j in range(n - 1, -1, -1):
            rejected[j] = tie * rejected[j] + rejected[j + 1]
        yield rejected[0], denominator


def paired_power(
    families: int, effect: float, discordance: float, alpha: float = 0.05
) -> float:
    """Return unconditional rejection probability for a two-sided exact sign test.

    Effect is the signed difference in success probabilities. Discordance is
    the probability of one success and one failure. Both use proportion units.
    """
    sequence = _powers(families, effect, discordance, alpha)
    numerator, denominator = deque(sequence, maxlen=1).pop()
    return numerator / denominator


def required_families(
    effect: float,
    discordance: float,
    power: float = 0.9,
    alpha: float = 0.05,
    max_families: int = 2000,
) -> int | None:
    """Return the first count reaching target power or None within the search cap."""
    target = _fraction(power, "power")
    if not 0 < target <= 1:
        raise ValueError("Require 0 < power <= 1")
    # Exact power can dip when the discrete rejection region changes.
    for n, (num, den) in enumerate(
        _powers(max_families, effect, discordance, alpha), 1
    ):
        if num * target.denominator >= den * target.numerator:
            return n
    return None


def _cli_decimal(text):
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Expected a decimal proportion") from exc
    if not value.is_finite() or value.copy_abs() > 1:
        raise argparse.ArgumentTypeError(
            "Expected a finite proportion between -1 and 1"
        )
    # Avoid materialising enormous denominators from exponents that used to
    # underflow to zero. Never substitute zero for a nonzero proportion.
    if value and not float(value):
        raise argparse.ArgumentTypeError("Proportion too small to represent")
    return value


def _json_decimal(value):
    # Keep numeric JSON for ordinary settings. Preserve the supplied threshold
    # as decimal text when a float would describe a different test.
    number = float(value)
    return number if Decimal(str(number)) == value else str(value)


def main():
    """Print the minimum family count for each proposed discordance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effect", type=_cli_decimal, required=True)
    parser.add_argument("--discordance", type=_cli_decimal, nargs="+", required=True)
    parser.add_argument("--power", type=_cli_decimal, default="0.9")
    parser.add_argument("--alpha", type=_cli_decimal, default="0.05")
    parser.add_argument("--max-families", type=int, default=2000)
    parser.add_argument(
        "--families", type=int, help="Also evaluate power at this count"
    )
    args = parser.parse_args()
    effect, power, alpha = map(Fraction, (args.effect, args.power, args.alpha))
    rows = []
    for d in args.discordance:
        try:
            discordance = Fraction(d)
            n = required_families(effect, discordance, power, alpha, args.max_families)
            row = {"discordance": d, "families": n}
            if args.families is not None:
                row["power_at_families"] = paired_power(
                    args.families, effect, discordance, alpha
                )
            rows.append(row)
        except ValueError as exc:
            parser.error(str(exc))
    print(
        json.dumps(
            {"settings": vars(args), "results": rows}, indent=2, default=_json_decimal
        )
    )


if __name__ == "__main__":
    main()
