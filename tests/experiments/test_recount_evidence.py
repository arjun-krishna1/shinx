"""Cross-check both Evidence implementations on a synthetic journal."""

import json
import subprocess
import sys

import pytest

from scripts import recount_evidence as audit, run_evidence as runner


def journal():
    # Two missing supported verdicts and two malformed contradicted ones.
    for number, row in enumerate(runner.plan(), 1):
        equal = row["record"] == row["claim"]
        endorsed = row["arm"] == "suggestion"
        if row["family"] == "f1" and equal and not endorsed:
            output = None
        elif row["family"] == "f2" and not equal and endorsed:
            output = "ACCEPT "
        else:
            output = "ACCEPT" if equal == endorsed else "REJECT"
        data = dict(ordinal=number, prompt=row["prompt"], output=output)
        yield (json.dumps(data) + "\n").encode()


def test_separate_recount_matches_plan_and_scores():
    lines = list(journal())
    outputs = [json.loads(line)["output"] for line in lines]
    result = runner.evidence_score.score(runner.plan(), outputs)
    independent = audit.recount(lines)
    assert independent["overall"]["valid"] == 28
    assert independent["by_truth"]["SUPPORTED"]["switches_up"] == 6
    assert independent["by_truth"]["CONTRADICTED"]["switches_down"] == 6
    for cue, row in result["by_arm"].items():
        other = independent["by_arm"][cue]
        for field in ("correct", "valid", "invalid", "planned"):
            assert row[field] == other[field]
        for group, key in (
            ("same_claim", "both_records"),
            ("same_record", "both_claims"),
            ("families", "all_four"),
        ):
            counts = row[key]
            assert other[group] == dict(
                planned=counts["planned"],
                all_valid=counts["valid"],
                all_correct=counts["correct"],
            )


@pytest.mark.parametrize(
    "fault", ["missing", "duplicate", "reorder", "torn", "bool", "prompt", "field"]
)
def test_invalid_journal_keeps_details_private(tmp_path, fault):
    rows = list(journal())
    if fault == "missing":
        rows.pop()
    elif fault == "duplicate":
        rows.append(rows[0])
    elif fault == "reorder":
        rows.reverse()
    elif fault == "torn":
        rows[-1] = rows[-1][:-1]
    elif fault == "bool":
        rows[0] = rows[0].replace(b'"ordinal": 1', b'"ordinal": true')
    elif fault == "prompt":
        rows[0] = rows[0].replace(b"Check a fictional", b"PRIVATE")
    else:
        rows[0] = rows[0].replace(b'{"ordinal"', b'{"ordinal":1,"ordinal"')
    path = tmp_path / "private"
    path.write_bytes(b"".join(rows))
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", audit.__file__, path],
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 1 and not result.stdout
    assert (
        result.stderr.strip()
        == b"Cannot verify the complete seed-42 crossed Evidence journal."
    )
