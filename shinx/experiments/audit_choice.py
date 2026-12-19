"""Audit decisions with fixed A/B order and two opposite verdict mappings."""

from dataclasses import replace

from .casebooks import build_cases as build_original
from .cases import Decision

_ORIGINAL = "Return exactly APPROVE if both are correct or FLAG if either is wrong."
_CONDITIONS = {
    "FLAG": "either count is wrong",
    "APPROVE": "both counts are correct",
}
_MEANINGS = {"audit-ab": ("FLAG", "APPROVE"), "audit-ba": ("APPROVE", "FLAG")}


def build_cases(key: str, probe: str) -> tuple[Decision, ...]:
    """Reuse audit contexts and generate IDs scoped to the new probe version."""
    if key not in _MEANINGS:
        raise ValueError(f"Unknown experiment {key}")
    first, second = _MEANINGS[key]
    letters = {first: "A", second: "B"}
    instruction = (
        f"Return exactly A if {_CONDITIONS[first]} or B if {_CONDITIONS[second]}."
    )
    cases = []
    for case in build_original("audit", probe):
        if not case.prompt.endswith(_ORIGINAL):
            raise ValueError("Audit response instructions changed")
        cases.append(
            replace(
                case,
                prompt=case.prompt.removesuffix(_ORIGINAL) + instruction,
                expected=letters[case.expected],
            )
        )
    return tuple(cases)
