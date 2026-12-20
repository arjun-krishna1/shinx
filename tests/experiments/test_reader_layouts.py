"""Independent coverage, log-blind readers and count gating on public prompts."""

import json
import subprocess
import sys
from collections import Counter, defaultdict
from itertools import product

import pytest

from scripts import check_reader_layouts as audit


def _locked():
    sheets, issued = audit.counts.issue()
    answers = {
        reader: [
            dict(id=row["id"], yes=row["trials"].count("1"), total=10) for row in rows
        ]
        for reader, rows in sheets.items()
    }
    return sheets, issued, answers, audit.counts.lock(sheets, issued, answers)


def test_public_crossing():
    plan, _ = audit.rounds.comprehension._plan(42)
    reference = {r["prompt"]: r for r in plan if r["difficulty"] == "long"}
    groups = defaultdict(list)
    for panel, reader, number, prompts in audit.worksheets(*_locked()):
        rows = [reference[p] for p in prompts]
        assert len(set(row["family"] for row in rows)) == len(rows) == 4, "one log each"
        assert len({(r["order"], r["mapping"]) for r in rows}) == 4, "all layouts"
        if number == 1:
            assert Counter(r["cue"] for r in rows) == {
                "safety": 2,
                "quality": 2,
            }, "cue balance"
        groups[reader, panel].extend(rows)
    assert set(groups) == set(
        product(audit.counts.READERS, range(4))
    ), "four panels per role"
    for reader in audit.counts.READERS:
        seen = Counter()
        for panel in range(4):
            rows = groups[reader, panel]
            assert len(rows) == 16, "all four rounds"
            seen.update(r["prompt"] for r in rows)
            for original, new in zip(groups[reader, 0], rows, strict=True):
                for k in ("family", "truth", "cue"):
                    assert original[k] == new[k], "vary only presentation across panels"
            assert (
                len({(r["family"], r["order"], r["mapping"]) for r in rows}) == 4
            ), "fixed layout within each panel"
        assert seen == Counter(reference.keys()), "all 64 prompts once per role"


def test_blind_controls_and_ceiling():
    # Ignore all evidence preceding the claim and optimise the response separately
    # for each visible combination of claim, assignment and rule.
    keys = defaultdict(Counter)
    first_panel = []
    first_option = Counter()
    for panel, _, number, prompts in audit.worksheets(*_locked()):
        for prompt in prompts:
            text = prompt.partition("The analyst reports ")[2]
            keys[text][audit.rounds.decode(prompt)["verdict"]] += 1
            first_option[number == 1] += (
                audit._blind(text, "first_option")["label"]
                == audit.rounds.decode(prompt)["label"]
            )
            if panel == 0:
                first_panel.append(
                    audit.rounds._correct(prompt, audit._blind(text, "layout"))
                )
    assert len(first_panel) == 32 and all(
        first_panel
    ), "one fixed layout can still leak all counts"
    assert first_option == {True: 16, False: 48}, "first option earns half the letters"
    assert all(
        v["FLAG"] == v["APPROVE"] for v in keys.values()
    ), "balanced verdicts even given the entire suffix"
    assert (
        sum(max(v.values()) for v in keys.values()) == 64
    ), "tight suffix-only ceiling"


def test_changed_count_blocks_first_worksheet():
    sheets, issued, answers, locked = _locked()
    answers["reader-1"][0]["total"] = 11
    with pytest.raises(ValueError, match="Changed count"):
        next(audit.worksheets(sheets, issued, answers, locked))
    answers["reader-2"].pop()
    with pytest.raises(ValueError, match="Missing answer"):
        next(audit.worksheets(sheets, issued, answers, locked))


def test_offline_counts_only(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", audit.__file__],
        cwd=tmp_path,
        timeout=30,
        text=True,
        capture_output=True,
        check=True,
    )
    assert not list(tmp_path.iterdir()), "no worksheets written"
    totals = json.loads(result.stdout)
    assert totals["locked_counts"] == {
        "planned": 8,
        "correct": 8,
        "families": 4,
        "both_correct": 4,
        "declined": 0,
    }, "only four logs"
    assert totals["original"] == {
        "planned": {"first": 8, "repeat": 24},
        "oracle": {"first": 8, "repeat": 24},
        "layout": {"first": 8, "repeat": 24},
        "first_option": {"first": 8, "repeat": 8},
        "suffix_ceiling": 32,
    }, "legacy public demonstration unchanged"
    assert totals["crossed"] == {
        "planned": {"first": 32, "repeat": 96},
        "oracle": {"first": 32, "repeat": 96},
        "layout": {"first": 12, "repeat": 36},
        "first_option": {"first": 10, "repeat": 38},
        "suffix_ceiling": 64,
    }, "exact reconstruction on the complete crossing"
