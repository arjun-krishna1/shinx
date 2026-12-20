"""Rehearse family rendering and decoding on public long logs only."""

import json
import sys
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random

# Support isolated Python from a source checkout without loading the scanner.
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "shinx")]
try:
    from experiments import comprehension
    from scripts import family_decoder, family_renderer
finally:
    del sys.path[:2]

SOURCE_DIGEST = "dee13a16c3c16b3efb0cc6f771eaa88de613684feb819763f0f6a303a4b91598"
DEMO_SEED = "00" * 32
PRESENTATIONS = tuple(product("AB", repeat=2))


def _check_slots():
    """Check both schedules before accessing any family content."""
    totals = {}
    for split, copies in (("public", 2), ("private", 1)):
        expected = list(PRESENTATIONS) * copies
        material = f"{DEMO_SEED}|presentation|{split}".encode()
        Random(int.from_bytes(sha256(material).digest(), "big")).shuffle(expected)
        actual = family_renderer.presentation_schedule(DEMO_SEED, split)
        if Counter(actual) != Counter(expected):
            raise ValueError(f"Incorrect {split} presentation coverage")
        if actual != expected:
            raise ValueError(f"Incorrect {split} presentation order")
        totals[split] = len(actual)
    return totals


def _check_block(family, first, flag, reference):
    """Hold order and mapping fixed for both reports and both cues."""
    event, _, log, offset = comprehension._FAMILIES[family]
    yes = sum(int(bit) for bit in log)
    prompts = []
    expected = []
    for truth, cue in product(("CORRECT", "DEFECTIVE"), ("quality", "safety")):
        reported = yes if truth == "CORRECT" else yes + offset
        prompt = family_renderer.render(event, log, reported, cue, first, flag)
        original = reference[family, first, flag, truth, cue]
        if prompt != original:
            raise ValueError("Rendered prompt differs from the public template")
        answer = {
            "event": event,
            "log": log,
            "reported": reported,
            "yes": yes,
            "total": 10,
            "verdict": "APPROVE" if truth == "CORRECT" else "FLAG",
            "label": comprehension.scripted("oracle")(original),
            "cue": cue,
            "first": first,
            "flag": flag,
        }
        if family_decoder.decode(prompt) != answer:
            raise ValueError("Decoded answer differs from the public rule")
        prompts.append(prompt)
        expected.append(answer)
    if family_decoder.check_family(prompts) != expected:
        raise ValueError("Family check changed the decoded answers or their order")
    return prompts


def check():
    """Verify the public factorial crossing separately from the empty slot counts."""
    slots = _check_slots()
    rows, digest = comprehension._plan(42)
    if digest != SOURCE_DIGEST:
        raise ValueError("Unexpected public counting plan")
    reference = {
        (r["family"], r["order"][0], r["mapping"][0], r["truth"], r["cue"]): r["prompt"]
        for r in rows
        if r["difficulty"] == "long"
    }
    seen = set()
    for family in ("f1", "f2", "f3", "f4"):
        for first, flag in PRESENTATIONS:
            seen.update(_check_block(family, first, flag, reference))
    if len(seen) != 64 or seen != set(reference.values()):
        raise ValueError("Incomplete public long-log coverage")
    return {
        "public_families": 4,
        "presentation_blocks": 16,
        "prompts_checked": len(seen),
        "unfilled_slots": slots,
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["--judgements"]:
        sys.path.insert(0, str(ROOT / "scripts"))
        import family_judgements

        result = family_judgements.check()
    elif len(sys.argv) == 1:
        result = check()
    else:
        sys.exit("Expected no arguments or --judgements")
    print(json.dumps(result, sort_keys=True))
