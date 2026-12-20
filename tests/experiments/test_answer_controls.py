"""Exercise the standalone routing controls without installed dependencies."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_answer_controls.py"


def test_agreeing_and_split_controls():
    output = subprocess.check_output([sys.executable, "-I", "-S", "-B", str(SCRIPT)])
    result = json.loads(output)
    assert result["prompts"] == 256, "four requests per table"
    assert result["pairs"] == {"agree": 64, "split": 64}, "equally weighted pairs"
    assert result["scores"] == {
        "lookup": {"correct": 256, "split": 64, "agree": 64},
        "copy": {"correct": 192, "split": 0, "agree": 64},
        "flip": {"correct": 192, "split": 64, "agree": 0},
    }, "equal route scores can conceal opposite pair outcomes"
    assert result["ceilings"] == {
        "first_matching_row": 192,
        "fixed_rows": [160, 192, 224, 256],
        "omit_code_column": 224,
        "omit_colour": 192,
        "omit_request_code": 192,
        "omit_required_site": 128,
        "omit_target_attributes": 224,
        "omit_target_rows": 128,
        "site_positions": 192,
    }, "each shortcut sees only its specified features"


def test_required_site_is_independent_from_the_rest_of_the_text():
    hidden = defaultdict(Counter)
    for text, _ in runpy.run_path(str(SCRIPT))["_prompts"]():
        lines = text.splitlines()
        code, colour = (line.split()[-1] for line in lines[-2:])
        (row,) = [line for line in lines if line.startswith(f"{code} {colour} ")]
        prefix, site = row.rsplit(" ", 1)
        hidden[text.replace(row, prefix + " ?")][site] += 1
    assert len(hidden) == 128, "one pair of printed prompts per required-site mask"
    assert all(c == {"EAST": 1, "WEST": 1} for c in hidden.values()), "no side channel"
