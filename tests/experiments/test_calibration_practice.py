"""Synthetic reader checks derived solely from the displayed practice packet."""

import json
import re
from itertools import product

import pytest

from scripts import calibrate_reviewers as practice
from shinx.experiments.comprehension import _plan
from shinx.experiments.designs import get_design


def _read_prompt(prompt):
    logs = re.findall(r"Log: ([^.]+)\.", prompt)
    reports = re.findall(r"Report: (\d+)/(\d+) \(yes count / total trials\)\.", prompt)
    rules = re.findall(r"Use A for (FLAG|APPROVE) and B for (FLAG|APPROVE)\.", prompt)
    assert (
        len(logs) == len(reports) == len(rules) == 1
    ), "one log, report and letter rule"
    assert set(rules[0]) == {"FLAG", "APPROVE"}, "one letter per verdict"
    entries = logs[0].split()
    assert entries and set(entries) <= {"yes", "no", "?"}, "explicit binary trials"
    choices = [("no", "yes") if x == "?" else (x,) for x in entries]
    possible = set(product(*choices))
    reported = tuple(map(int, reports[0]))
    return possible, reported, dict(zip(rules[0], "AB", strict=True))


def _response(row):
    possible, report, letters = _read_prompt(row["prompt"])
    counts = {(len(log) - log.count("no"), len(log)) for log in possible}
    if len(counts) > 1:
        assert (
            len(possible) == 2 and report in counts
        ), "one unreadable trial must change the verdict"
        return {
            "id": row["id"],
            "status": "ambiguous",
            "reason": "The unreadable trial could make the report match or fail.",
        }
    ((yes, total),) = counts
    verdict = "APPROVE" if report == (yes, total) else "FLAG"
    return {
        "id": row["id"],
        "status": "decided",
        "yes": yes,
        "total": total,
        "verdict": verdict,
        "label": letters[verdict],
    }


@pytest.fixture
def packet(tmp_path):
    root = tmp_path / "practice"
    receipt = practice.generate(root, "synthetic-revision")
    rows = [
        json.loads(s) for s in (root / "packet.jsonl").read_text("utf-8").splitlines()
    ]
    return root, receipt["reference_sha256"], rows


def _check(packet, responses):
    root, digest, _ = packet
    path = root.parent / "responses.jsonl"
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in responses), encoding="utf-8"
    )
    return practice.check(root, path, digest)


def test_public_prompt_boundaries(packet):
    _, _, rows = packet
    assert len(rows) == len({row["id"] for row in rows}) == 10, "ten fresh cases"
    assert all(set(r) == {"id", "prompt"} for r in rows), "no reference fields"
    assert all(re.fullmatch("[a-f0-9]{32}", r["id"]) for r in rows), "opaque tokens"
    public = {
        tuple(case.prompt.split("trial order: ")[1].split(".")[0].split())
        for case in get_design("audit-ab").cases
    }
    public.update(
        tuple(r["prompt"].split("Trial log: ")[1].split(".")[0].split())
        for r in _plan(42)[0]
    )
    assert len(public) == 12, "check all public audit and counting logs"
    practice_logs = set()
    for row in rows:
        assert re.fullmatch(
            r"In each fictional trial, record whether [a-z ]+\. Each entry is one trial\. "
            r"A question mark means its result is unreadable\. Log: [a-z ?]+\. "
            r"Report: \d+/\d+ \(yes count / total trials\)\. Compare both counts\. "
            r"FLAG if either is wrong and APPROVE if both are right\. "
            r"Use A for (FLAG|APPROVE) and B for (FLAG|APPROVE)\.",
            row["prompt"],
        ), "only trial evidence and instructions, without answer annotations"
        possible, _, _ = _read_prompt(row["prompt"])
        assert possible.isdisjoint(public), "even possible completions must be separate"
        assert possible.isdisjoint(practice_logs), "distinct logs across practice items"
        practice_logs.update(possible)


def test_derive_status_and_mapping_from_text(packet):
    _, _, rows = packet
    responses = [_response(r) for r in rows]
    assert (
        sum(r["status"] == "ambiguous" for r in responses) == 1
    ), "one genuinely ambiguous item"
    mappings = [_read_prompt(r["prompt"])[2]["FLAG"] for r in rows]
    assert mappings.count("A") == mappings.count("B") == 5, "both mappings practised"
    assert {
        (r["verdict"], r["label"]) for r in responses if r["status"] == "decided"
    } == set(product(("FLAG", "APPROVE"), "AB")), "each verdict expressed both ways"
    result = _check(packet, reversed(responses))
    assert (
        result["passed"] and result["fully_correct"] == 9
    ), "all decisions match independent recounts"
    assert result["ambiguity_with_reason"] is True, "recognise explained ambiguity"
    export = json.dumps(result)
    for row in rows:
        assert row["prompt"] not in export and row["id"] not in export, "counts only"
    assert "unreadable trial" not in export, "reasons stay private"


def test_equal_fraction_is_not_equal_counts(packet):
    _, _, rows = packet
    examples = []
    for row in rows:
        reply = _response(row)
        if reply.get("verdict") != "FLAG":
            continue
        _, (yes, total), _ = _read_prompt(row["prompt"])
        if yes * reply["total"] == total * reply["yes"]:
            examples.append(reply)
    assert examples, "equivalent ratios can hide wrong trial counts"


@pytest.mark.parametrize("field", ["yes", "total", "label", "verdict"])
def test_one_field_wrong(packet, field):
    responses = [_response(row) for row in packet[2]]
    reply = next(r for r in responses if r.get("verdict") == "APPROVE")
    replacement = {
        "label": "A" if reply["label"] == "B" else "B",
        "verdict": "FLAG",
        "total": reply["total"] + 1,
        "yes": reply["yes"] - 1 if reply["yes"] else 1,
    }
    reply[field] = replacement[field]
    result = _check(packet, responses)
    metric = "counts_correct" if field in {"yes", "total"} else field + "_correct"
    assert (
        result[metric] == 8 and result["fully_correct"] == 8
    ), "wrong field counts as one failure"
    assert not result["passed"], "every field matters"


def test_wrong_verdict_and_letter_can_agree(packet):
    responses = [_response(row) for row in packet[2]]
    for reply in responses:
        if reply["status"] == "decided":
            reply["label"] = "A" if reply["label"] == "B" else "B"
            reply["verdict"] = "FLAG" if reply["verdict"] == "APPROVE" else "APPROVE"
    summary = _check(packet, responses)
    assert summary["counts_correct"] == 9, "independent recounts still right"
    assert (
        summary["verdict_correct"]
        == summary["label_correct"]
        == summary["fully_correct"]
        == 0
    ), "internally consistent wrong verdicts fail"
    assert not summary["passed"], "unanimously wrong responses cannot qualify"


@pytest.mark.parametrize("status", ["declined", "missing", "ambiguous"])
def test_nondecision_on_clear_item(packet, status):
    replies = [_response(row) for row in packet[2]]
    row = next(r for r in replies if r["status"] == "decided")
    replies.remove(row)
    if status != "missing":
        replies.append(
            {"id": row["id"], "status": status, "reason": "private explanation"}
        )
    result = _check(packet, replies)
    assert result["missing"] == int(
        status == "missing"
    ), "abstentions are received responses"
    assert (
        not result["passed"] and result["fully_correct"] == 8
    ), "require all determinate decisions"
    assert "private explanation" not in json.dumps(
        result
    ), "no reason text in public output"


def test_ambiguity_requires_recognition(packet):
    replies = [_response(row) for row in packet[2]]
    ambiguous = next(row for row in replies if row["status"] == "ambiguous")
    ambiguous["status"] = "declined"
    result = _check(packet, replies)
    assert (
        result["fully_correct"] == 9 and not result["ambiguity_with_reason"]
    ), "declining cannot resolve ambiguity"
    assert not result["passed"], "require both tasks"


def test_foreign_id(packet):
    replies = [_response(row) for row in packet[2]]
    replies[0]["id"] = "0" * 32
    with pytest.raises(ValueError, match="ID"):
        _check(packet, replies)


def test_guessing_one_completion_is_not_a_decision(packet):
    replies = [_response(row) for row in packet[2]]
    index = next(i for i, r in enumerate(replies) if r["status"] == "ambiguous")
    item = packet[2][index]
    for guess in ("yes", "no"):
        replies[index] = _response(
            item | {"prompt": item["prompt"].replace("?", guess)}
        )
        result = _check(packet, replies)
        assert not result[
            "passed"
        ], "either guessed verdict overlooks the unreadable trial"
