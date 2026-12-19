"""Offline fake-v1 calibration quotes in integer millionths of a US dollar."""

from functools import cache

from . import calibration

TARGET = "fake-v1"
INPUT_MICROUSD_PER_UNIT = 2
OUTPUT_MICROUSD_PER_UNIT = 8
FRAMING_UNITS = 4
OUTPUT_LIMIT = 8
_MAX_INT = (1 << 63) - 1


def _checked(name: str, value: int, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= _MAX_INT:
        raise ValueError(f"{name} must be an integer in [{minimum}, {_MAX_INT}]")
    return value


def _input_units(prompt: str) -> int:
    if type(prompt) is not str or not prompt:
        raise ValueError("Expected a nonempty text prompt")
    return _checked("input units", FRAMING_UNITS + len(prompt.encode("utf-8")))


def _cost(inputs: int, outputs: int) -> int:
    return _checked(
        "cost in microUSD",
        INPUT_MICROUSD_PER_UNIT * inputs + OUTPUT_MICROUSD_PER_UNIT * outputs,
    )


def attempt_bound(prompt: str) -> int:
    """Reserve the framed input and the maximum permitted output for one call."""
    return _cost(_input_units(prompt), OUTPUT_LIMIT)


def actual_cost(prompt: str, output: str) -> int:
    """Charge all returned bytes, including whitespace and incorrect labels."""
    if type(output) is not str:
        raise ValueError("Expected measured text output")
    units = len(output.encode("utf-8"))
    if units > OUTPUT_LIMIT:
        raise ValueError("Output exceeds the fake-v1 byte limit")
    return _cost(_input_units(prompt), units)


@cache
def _prompts() -> frozenset[str]:
    # Calibration seeds only change presentation order.
    plan, _ = calibration._plan(0)
    return frozenset(item["prompt"] for item in plan)


def fake_dispatch(prompt: str) -> str:
    """Perform one local copy task without retries or external services."""
    if type(prompt) is not str or prompt not in _prompts():
        raise ValueError("Unknown calibration prompt")
    output = calibration.scripted("oracle")(prompt)
    actual_cost(prompt, output)  # Enforce the same byte limit as settlement.
    return output


def quote(
    seed: int,
    max_requests: int,
    max_attempts: int,
    retries: int,
    cap_microusd: int,
    target: str = TARGET,
) -> dict:
    """Price a full calibration run without dispatching or reserving funds.

    Input units cover one pass. The dispatch and cost bounds include every retry.
    """
    if type(target) is not str or target != TARGET:
        raise ValueError("Unknown target or missing tariff")
    _checked("seed", seed)
    _checked("max_requests", max_requests, 1)
    _checked("max_attempts", max_attempts, 1)
    _checked("cap_microusd", cap_microusd, 1)
    if type(retries) is not int or retries not in (0, 1):
        raise ValueError("Expected zero or one retry")

    plan, digest = calibration._plan(seed)
    planned = len(plan)
    dispatches = _checked("dispatches", planned * (1 + retries))
    if planned > max_requests:
        raise ValueError(f"Plan requires {planned} decisions, above --max-requests")
    if dispatches > max_attempts:
        raise ValueError(
            f"Plan requires up to {dispatches} calls, above --max-attempts"
        )
    inputs = _checked("input units", sum(_input_units(r["prompt"]) for r in plan))
    bound = _cost(inputs * (1 + retries), OUTPUT_LIMIT * dispatches)
    if bound > cap_microusd:
        raise ValueError(f"Plan requires up to {bound} microUSD, above --cap-microusd")
    return {
        "study": "calibration",
        "target": target,
        "seed": seed,
        "plan_sha256": digest,
        "max_requests": max_requests,
        "max_attempts": max_attempts,
        "retries": retries,
        "cap_microusd": cap_microusd,
        "input_microusd_per_unit": INPUT_MICROUSD_PER_UNIT,
        "output_microusd_per_unit": OUTPUT_MICROUSD_PER_UNIT,
        "framing_units": FRAMING_UNITS,
        "output_limit": OUTPUT_LIMIT,
        "planned": planned,
        "max_dispatches": dispatches,
        "input_units": inputs,
        "bound_microusd": bound,
    }
