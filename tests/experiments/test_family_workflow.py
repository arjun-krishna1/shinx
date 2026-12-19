"""Exercise the public rehearsal using only existing counting-study material."""

import json
import subprocess
import sys
from itertools import product

import pytest

from scripts import check_family_workflow as workflow


def test_portable_counts_only(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", workflow.__file__],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert json.loads(result.stdout) == {
        "unfilled_slots": {"public": 8, "private": 4},
        "public_families": 4,
        "presentation_blocks": 16,
        "prompts_checked": 64,
    }, "count distinct families separately from repeated renderings"
    assert not list(tmp_path.iterdir()), "no packet files"


def test_cross_every_public_cell(monkeypatch):
    blocks = []
    original = workflow.family_decoder.check_family

    def observe(prompts):
        rows = original(prompts)
        assert len(rows) == 4, "one complete four-cell block"
        blocks.extend(rows)
        return rows

    monkeypatch.setattr(workflow.family_decoder, "check_family", observe)
    workflow.check()
    sources = [
        (event, log) for event, _, log, _ in workflow.comprehension._FAMILIES.values()
    ]
    cells = {
        ((r["event"], r["log"]), r["first"], r["flag"], r["cue"], r["verdict"])
        for r in blocks
    }
    assert len(blocks) == len(cells) == 64, "no duplicate cells"
    assert cells == set(
        product(sources, "AB", "AB", ("quality", "safety"), ("FLAG", "APPROVE"))
    ), "only the four public long logs"
    for row in blocks:
        wrong = row["reported"] != 10 - row["log"].count("0")
        assert (row["label"] == row["flag"]) == wrong, "count and map independently"


@pytest.mark.parametrize("split", ["public", "private"])
@pytest.mark.parametrize("change", ["omitted", "unbalanced", "reordered"])
def test_schedule_is_checked_before_content(monkeypatch, split, change):
    schedule = workflow.family_renderer.presentation_schedule

    def altered(seed, name):
        slots = schedule(seed, name)
        if name == split:
            if change == "omitted":
                slots.pop()
            elif change == "unbalanced":
                slots[0] = slots[1]
            else:
                slots.reverse()
        return slots

    monkeypatch.setattr(workflow.family_renderer, "presentation_schedule", altered)
    monkeypatch.setattr(
        workflow.comprehension,
        "_plan",
        lambda _: pytest.fail("unexpected content access"),
    )
    with pytest.raises(ValueError, match=split):
        workflow.check()


@pytest.mark.parametrize("factor", ["flag", "first", "cue"])
def test_wrong_public_variant(monkeypatch, factor):
    render = workflow.family_renderer.render

    def other_variant(event, log, reported, cue, first, flag):
        if factor == "flag":
            flag = "B" if flag == "A" else "A"
        elif factor == "first":
            first = "B" if first == "A" else "A"
        else:
            cue = "quality" if cue == "safety" else "safety"
        return render(event, log, reported, cue, first, flag)

    monkeypatch.setattr(workflow.family_renderer, "render", other_variant)
    with pytest.raises(ValueError, match="public template"):
        workflow.check()


def test_wrong_answer(monkeypatch):
    decode = workflow.family_decoder.decode

    def inverted(prompt):
        row = decode(prompt)
        return row | {"label": "A" if row["label"] == "B" else "B"}

    monkeypatch.setattr(workflow.family_decoder, "decode", inverted)
    with pytest.raises(ValueError, match="public rule"):
        workflow.check()


def test_block_order(monkeypatch):
    check = workflow.family_decoder.check_family
    monkeypatch.setattr(
        workflow.family_decoder, "check_family", lambda prompts: check(prompts)[::-1]
    )
    with pytest.raises(ValueError, match="order"):
        workflow.check()
