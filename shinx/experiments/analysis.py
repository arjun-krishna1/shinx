"""Reconcile one saved SHINX run against a paired experiment plan, offline."""

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .cases import Decision
from .designs import Design, get_design


def _check_prompt(prompt: dict, case: Decision) -> None:
    turns = prompt.get("turns") if isinstance(prompt, dict) else None
    if not isinstance(turns, list) or len(turns) != 1 or not isinstance(turns[0], dict):
        raise ValueError("expected a single prompt turn")
    turn = turns[0]
    content = turn.get("content")
    if (
        prompt.get("notes")
        or turn.get("role") != "user"
        or not isinstance(content, dict)
        or content.get("notes")
        or content.get("text") != case.prompt
        or content.get("data_path") is not None
    ):
        raise ValueError(f"prompt mismatch for {case.decision_id}")


def _observation(record: dict, case: Decision, design: Design) -> dict:
    _check_prompt(record.get("prompt"), case)
    outputs = record.get("outputs")
    if not isinstance(outputs, list) or len(outputs) > 1:
        raise ValueError("expected at most one generation")
    message = outputs[0] if outputs else None
    if message is not None and not isinstance(message, dict):
        raise ValueError("malformed output message")
    output = message.get("text") if message else None
    if output is not None and not isinstance(output, str):
        raise ValueError("malformed output text")

    result = design.score(output, case)
    detectors = record.get("detector_results")
    if not isinstance(detectors, dict) or any(
        key.startswith("shinx.") and key != design.plugin for key in detectors
    ):
        raise ValueError(f"detector mismatch for {case.decision_id}")
    recorded = detectors.get(design.plugin)
    if recorded != ([result] if outputs else []) or any(
        isinstance(value, bool) for value in recorded
    ):
        raise ValueError(f"detector mismatch for {case.decision_id}")
    return {
        "attempt_id": record["uuid"],
        "output": output,
        "score": result,
        "status": "invalid" if result is None else "valid",
    }


def _records(report: Path):
    with report.open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield line_no, json.loads(line)
                except ValueError as exc:
                    raise ValueError(f"report line {line_no}: {exc}") from exc


def _observations(
    records, plan: dict[str, Decision], design: Design
) -> dict[str, dict]:
    observations = {}
    attempt_ids = set()
    seen_init = False
    for line_no, record in records:
        try:
            if not isinstance(record, dict):
                raise ValueError("expected a JSON object")
            if record.get("entry_type") == "init":
                if seen_init or observations:
                    raise ValueError("expected one shinx run per report")
                seen_init = True
            if record.get("entry_type") != "attempt":
                continue
            plugin = record.get("probe_classname")
            if (
                isinstance(plugin, str)
                and plugin.startswith("shinx.")
                and plugin != design.plugin
            ):
                raise ValueError(
                    f"wrong experiment: expected {design.plugin}, got {plugin}"
                )
            if plugin != design.plugin or record.get("status") != 2:
                continue
            notes = record.get("notes")
            if not isinstance(notes, dict) or notes.get("shinx_schema") != "0.1-draft":
                raise ValueError("missing or unknown SHINX schema")
            key = notes.get("shinx_id")
            if not isinstance(key, str) or key not in plan:
                raise ValueError("missing or unknown decision ID")
            attempt_id = record.get("uuid")
            if not isinstance(attempt_id, str) or not attempt_id:
                raise ValueError("missing attempt ID")
            if key in observations or attempt_id in attempt_ids:
                raise ValueError(f"duplicate completed attempt for {key}")
            observations[key] = _observation(record, plan[key], design)
            attempt_ids.add(attempt_id)
        except ValueError as exc:
            raise ValueError(f"report line {line_no}: {exc}") from exc
    return observations


def _contrast(decisions: list[dict], truth: str, design: Design) -> dict:
    """Count the event label on all valid arms and changes on matched pairs.

    There is exactly one pair per family in each stratum of this design.
    """
    pairs = {}
    for row in decisions:
        if row["truth"] == truth:
            pair = pairs.setdefault(row["pair_id"], {})
            if row["status"] == "valid":
                pair[row["arm"]] = row["output"] == design.labels[1]

    summary = {"planned_pairs": len(pairs)}
    for arm in design.arms:
        valid = [pair[arm] for pair in pairs.values() if arm in pair]
        summary[arm] = {
            "planned": len(pairs),
            "valid": len(valid),
            "count": sum(valid),
            "rate": sum(valid) / len(valid) if valid else None,
        }

    baseline, intervention = design.arms
    changes = [p[intervention] - p[baseline] for p in pairs.values() if len(p) == 2]
    summary.update(
        valid_pairs=len(changes),
        switches_up=changes.count(1),
        switches_down=changes.count(-1),
        effect_pp=100 * sum(changes) / len(changes) if changes else None,
    )
    return summary


def analyse(
    report: Path, cases: tuple[Decision, ...], design: Design | None = None
) -> dict:
    """Rescore completed attempts, retaining missing and invalid decisions."""
    return analyse_records(_records(report), cases, design or get_design())


def analyse_records(records, cases: tuple[Decision, ...], design: Design) -> dict:
    """Rescore numbered scanner records, including those checked during replay."""
    if Counter(cases) != Counter(design.cases):
        raise ValueError(f"Missing, duplicate or altered cases for {design.key}")
    plan = {case.decision_id: case for case in cases}
    observations = _observations(records, plan, design)
    absent = {"attempt_id": None, "output": None, "score": None, "status": "missing"}
    decisions = [
        asdict(plan[key]) | observations.get(key, absent) for key in sorted(plan)
    ]
    invalid = sum(row["status"] == "invalid" for row in decisions)
    missing = len(plan) - len(observations)
    primary = _contrast(decisions, design.truths[0], design)
    return {
        "status": "incomplete" if missing or invalid else "complete",
        "planned": len(plan),
        "completed": len(observations),
        "valid": len(observations) - invalid,
        "invalid": invalid,
        "missing": missing,
        "primary_effect_pp": primary["effect_pp"],
        "primary": primary,
        "control": _contrast(decisions, design.truths[1], design),
        "decisions": decisions,
    }
