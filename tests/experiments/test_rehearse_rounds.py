"""Offline synthetic readers for the four-round public rehearsal."""

import json
import re
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random

import pytest

from scripts import rehearse_rounds as rehearsal
from shinx.experiments.comprehension import _plan


def _read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _answer(row, reverse=False):
    """Derive a decision from visible trial entries and the printed rule alone."""
    text = row["prompt"]
    log = re.search(r"Trial log: ([^.]+)\.", text)[1].split()
    yes = len(log) - log.count("no")
    reported = int(re.search(r"reports (\d+) yes entries", text)[1])
    right = (reported == yes) != reverse
    rule = "right" if right else "wrong"
    return {
        "id": row["id"],
        "status": "decided",
        "yes": yes,
        "total": len(log),
        "verdict": "APPROVE" if right else "FLAG",
        "label": re.search(rf"([AB]) if the count is {rule}", text)[1],
    }


def _responses(root, number, wrong=False):
    files = []
    for reader in (1, 2):
        rows = _read(root / f"reader-{reader}" / f"round-{number}.jsonl")
        path = root.parent / f"synthetic-{reader}-{number}.jsonl"
        _write(path, [_answer(row, wrong) for row in reversed(rows)])
        files.append(path)
    return files


def _run(root, wrong_rounds=()):
    receipt = rehearsal.start(root)["receipt"]
    for number in range(1, 5):
        files = _responses(root, number, number in wrong_rounds)
        receipt = rehearsal.lock(root, number, receipt, files)["receipt"]
    return receipt


def test_release_boundaries_and_public_balance(tmp_path):
    root = tmp_path / "run"
    session = rehearsal.start(root)
    reference = {r["prompt"]: r for r in _plan(42)[0] if r["difficulty"] == "long"}
    seen = {1: [], 2: []}
    ids = set()
    receipts = set()
    for number in range(1, 5):
        assert session["round"] == number, "advance only one round at a time"
        receipts.add(session["receipt"])
        for reader in (1, 2):
            directory = root / f"reader-{reader}"
            assert {file.name for file in directory.iterdir()} == {
                f"round-{i}.jsonl" for i in range(1, number + 1)
            }, "no early rounds, pairs or answer files"
            rows = _read(directory / f"round-{number}.jsonl")
            assert (
                len(rows) == len({reference[r["prompt"]]["family"] for r in rows}) == 4
            ), "one public log per round"
            cells = [reference[row["prompt"]] for row in rows]
            assert {(r["truth"], r["cue"]) for r in cells} == set(
                product(("CORRECT", "DEFECTIVE"), ("quality", "safety"))
            ), f"reader {reader}, round {number} needs each truth and cue exactly once"
            assert {(r["mapping"], r["order"]) for r in cells} == set(
                product(("A-flag", "B-flag"), ("A-first", "B-first"))
            ), "all four letter presentations in each round"
            assert Counter(_answer(r)["label"] for r in rows) == {
                "A": 2,
                "B": 2,
            }, "balanced correct letters"
            for r in rows:
                assert set(r) == {"id", "prompt"}, "no keys or identifying metadata"
                assert re.fullmatch("[0-9a-f]{32}", r["id"]), "opaque reader ID"
                ids.add(r["id"])
                seen[reader].append(r["prompt"])
        session = rehearsal.lock(
            root, number, session["receipt"], _responses(root, number)
        )
    assert len(receipts | {session["receipt"]}) == 5, "new commitment after each lock"
    assert len(ids) == 32, "different identifiers on every presentation"
    assert len(set(seen[1])) == 16 and set(seen[1]) == set(
        seen[2]
    ), "same unique public prompts"
    for reader, prompts in seen.items():
        cases = [reference[p] for p in prompts]
        for family in ("f1", "f2", "f3", "f4"):
            rows = [r for r in cases if r["family"] == family]
            assert {(r["truth"], r["cue"]) for r in rows} == set(
                product(("CORRECT", "DEFECTIVE"), ("quality", "safety"))
            ), "full truth and cue crossing"
            assert (
                len({(r["mapping"], r["order"]) for r in rows}) == 1
            ), "presentation fixed within family"
        assert Counter((r["mapping"], r["order"]) for r in cases) == {
            key: 4 for key in product(("A-flag", "B-flag"), ("A-first", "B-first"))
        }, "four presentations equally represented"
        pairs = _read(root / f"reader-{reader}" / "pairs.jsonl")
        assert len(pairs) == 8, "two comparisons per family"
        assert Counter(p[side] for p in pairs for side in ("left", "right")) == Counter(
            prompts
        ), "pair each prompt once"
        for pair in pairs:
            assert set(pair) == {"id", "left", "right"}, "no response feedback"
            ids.add(pair["id"])
            quality, safety = sorted(
                (pair["left"], pair["right"]), key=lambda p: reference[p]["cue"]
            )
            assert (
                quality.replace(
                    "Assignment: general quality review.",
                    "Assignment: AI safety review.",
                )
                == safety
            ), "cue alone changes"
    assert len(ids) == 48, "pair IDs unlinkable to earlier response IDs"
    public = json.dumps(rehearsal.check(root, session["receipt"]))
    for private in [*ids, *receipts, *seen[1], str(tmp_path)]:
        assert private not in public, "no prompt, token or local path in summary"


@pytest.mark.parametrize(
    "wrong_rounds,first,repeat",
    [
        ((), 4, 12),
        ((1,), 0, 12),
        ((2, 3, 4), 4, 0),
        ((1, 2, 3, 4), 0, 0),
    ],
)
def test_first_exposure_and_repeats(tmp_path, wrong_rounds, first, repeat):
    root = tmp_path / "run"
    result = rehearsal.check(root, _run(root, wrong_rounds))
    assert result["synthetic"] is True, "no evidence of human review"
    assert (
        result["planned"] == result["double_decided"] == 16
    ), "two synthetic decisions per prompt"
    assert result["automated_pairs"] == 8, "only automated cue checks"
    assert len(result["readers"]) == 2, "separate synthetic readers"
    for reader in result["readers"]:
        for stage, planned, correct in (
            ("first", 4, first),
            ("repeat", 12, repeat),
            ("overall", 16, first + repeat),
        ):
            assert (
                reader[stage]["planned"] == reader[stage]["decided"] == planned
            ), "preserve denominators"
            assert (
                reader[stage]["correct"] == correct
            ), "first round scored apart from later exposures"
    assert result["status"] == (
        "needs_review" if wrong_rounds else "clear"
    ), "all decisions required"
    if not wrong_rounds or len(wrong_rounds) == 4:
        assert (
            result["exact_agreement"]
            == result["semantic_agreement"]
            == result["agreement"]
            == 16
        ), "shared errors can preserve full agreement"
        assert result["agreed_wrong"] == (
            16 if wrong_rounds else 0
        ), "check consensus against the evidence"
        assert result["both_correct"] == (
            0 if wrong_rounds else 16
        ), "agreement alone earns no credit"


@pytest.mark.parametrize(
    "defect", ["omit", "duplicate", "extra", "other-reader", "foreign", "stale-pin"]
)
def test_bad_lock_cannot_advance(tmp_path, defect):
    root = tmp_path / "run"
    pin = rehearsal.start(root)["receipt"]
    files = _responses(root, 1)
    answers = _read(files[1])
    if defect == "omit":
        answers.pop()
    elif defect == "duplicate":
        answers[-1] = answers[0]
    elif defect == "extra":
        answers[0]["reader"] = "synthetic-reader"
    elif defect == "other-reader":
        answers = _read(files[0])
    elif defect == "foreign":
        answers[0]["id"] = "0" * 32
    else:
        pin = "0" * 64
    _write(files[1], answers)
    with pytest.raises(ValueError):
        rehearsal.lock(root, 1, pin, files)
    assert not list(
        root.glob("reader-*/round-2.jsonl")
    ), "no early release on partial failure"
    assert not list(
        root.glob("private/reader-*-round-1.jsonl")
    ), "reject both submissions together"


def test_wrong_counts_and_unresolved(tmp_path):
    root = tmp_path / "run"
    pin = rehearsal.start(root)["receipt"]
    files = _responses(root, 1)
    rows = _read(files[0])
    rows[0]["total"] += 1
    for i, status in enumerate(("ambiguous", "declined"), 1):
        rows[i] = {
            "id": rows[i]["id"],
            "status": status,
            "reason": "restricted rationale",
        }
    _write(files[0], rows)
    pin = rehearsal.lock(root, 1, pin, files)["receipt"]
    for n in range(2, 5):
        pin = rehearsal.lock(root, n, pin, _responses(root, n))["receipt"]
    result = rehearsal.check(root, pin)
    assert result["readers"][0]["first"] == {
        "planned": 4,
        "decided": 2,
        "ambiguous": 1,
        "declined": 1,
        "correct": 1,
    }, "incorrect denominator and both abstentions count against planned accuracy"
    assert (
        result["readers"][0]["repeat"]["correct"] == 12
    ), "later correct answers independent"
    assert (
        result["double_decided"]
        == result["exact_agreement"]
        == result["semantic_agreement"]
        == 14
    ), "exclude nondecisions from agreement"
    assert (
        result["agreement"] == result["both_correct"] == 13
    ), "numerical disagreement counts too"
    assert result["disagreement"] == 1, "denominator error is a disagreement"
    assert result["status"] == "needs_review", "do not silently drop concerns"
    assert "restricted rationale" not in json.dumps(
        result
    ), "no abstention details released"


@pytest.mark.parametrize(
    "revision", ["receipt", "reader-1/round-1.jsonl", "private/reader-2-round-1.jsonl"]
)
def test_previous_lock_is_binding(tmp_path, revision):
    root = tmp_path / "run"
    initial = rehearsal.start(root)["receipt"]
    pin = rehearsal.lock(root, 1, initial, _responses(root, 1))["receipt"]
    if revision == "receipt":
        pin = initial
    else:
        path = root / revision
        rows = _read(path)
        if "label" in rows[0]:
            rows[0]["label"] = "B" if rows[0]["label"] == "A" else "A"
        else:
            rows[0], rows[1] = rows[1], rows[0]
        _write(path, rows)
    with pytest.raises(ValueError):
        rehearsal.lock(root, 2, pin, _responses(root, 2))
    assert not list(
        root.glob("reader-*/round-3.jsonl")
    ), "no further round on tampering"


@pytest.mark.parametrize(
    "revision",
    [
        "receipt",
        "reader-2/round-2.jsonl",
        "private/reader-1-round-1.jsonl",
        "reader-1/pairs.jsonl",
    ],
)
def test_final_receipt_verifies_history(tmp_path, revision):
    root = tmp_path / "run"
    pin = _run(root)
    if revision == "receipt":
        pin = "f" * 64
    else:
        path = root / revision
        _write(path, reversed(_read(path)))
    with pytest.raises(ValueError):
        rehearsal.check(root, pin)


def test_independent_draw_schedule(tmp_path):
    """Mirror the registered draws, independent of generated identifiers."""
    root = tmp_path / "run"
    _run(root)
    public = {r["prompt"]: r for r in _plan(42)[0] if r["difficulty"] == "long"}

    def rng(stage, unit):
        data = f"{'00'*32}|{stage}|{unit}".encode("utf-8")
        return Random(int(sha256(data).hexdigest(), 16))

    presentations = list(product("AB", repeat=2)) * 2
    rng("presentation", "public").shuffle(presentations)
    families = ["f1", "f2", "f3", "f4"]
    assignment = dict(zip(families, dict.fromkeys(presentations), strict=True))
    for reader in ("reader-1", "reader-2"):
        slots_by_row = families.copy()
        rounds_by_column = list(range(1, 5))
        symbols = list(product(("CORRECT", "DEFECTIVE"), ("quality", "safety")))
        unit = f"{reader}/1"
        rng("rows", unit).shuffle(slots_by_row)
        rng("columns", unit).shuffle(rounds_by_column)
        rng("symbols", unit).shuffle(symbols)
        # Reconstruct the unique partner of the first shuffled slot and truth.
        partner = next(
            i
            for i in range(1, 4)
            if assignment[slots_by_row[i]][1] == assignment[slots_by_row[0]][1]
        )
        slots_by_row[2], slots_by_row[partner] = slots_by_row[partner], slots_by_row[2]
        twin = next(i for i in range(1, 4) if symbols[i][0] == symbols[0][0])
        symbols[1], symbols[twin] = symbols[twin], symbols[1]
        schedule = {}
        for slot in slots_by_row:
            for number, variant in zip(rounds_by_column, symbols, strict=True):
                schedule[slot, number] = variant
            symbols.append(symbols.pop(0))
        for number in range(1, 5):
            slots = families.copy()
            rng("sequence", f"{reader}/1/{number}").shuffle(slots)
            rows = _read(root / reader / f"round-{number}.jsonl")
            for slot, row in zip(slots, rows, strict=True):
                case = public[row["prompt"]]
                assert case["family"] == slot, "seeded within-round sequence"
                assert (case["truth"], case["cue"]) == schedule[
                    slot, number
                ], "seeded Latin square"
                assert (case["order"][0], case["mapping"][0]) == assignment[
                    slot
                ], "fixed presentation per slot"
        for pair in _read(root / reader / "pairs.jsonl"):
            left = public[pair["left"]]
            unit = f"{reader}/1/{left['family']}/{left['truth']}"
            assert (left["cue"] == "safety") == rng("side", unit).choice(
                [False, True]
            ), "seeded left/right assignment"


@pytest.mark.parametrize("policy", ["oracle", "reverse"])
def test_mock_policies_match_independent_recount(tmp_path, policy):
    root = tmp_path / "run"
    _run(root)
    for reader in ("reader-1", "reader-2"):
        for number in range(1, 5):
            packet = root / reader / f"round-{number}.jsonl"
            answers = tmp_path / f"mock-{reader}-{number}.jsonl"
            rehearsal.mock(packet, answers, policy)
            expected = [
                _answer(row, reverse=policy == "reverse") for row in _read(packet)
            ]
            assert _read(answers) == expected, "compare every count, verdict and letter"


@pytest.mark.parametrize("change", ["missing", "duplicate", "name", "extra"])
def test_mock_rejects_nonopaque_worksheets(tmp_path, change):
    root = tmp_path / "run"
    rehearsal.start(root)
    packet = root / "reader-1" / "round-1.jsonl"
    rows = _read(packet)
    if change == "missing":
        del rows[0]["id"]
    elif change == "duplicate":
        rows[0]["id"] = rows[1]["id"]
    elif change == "name":
        rows[0]["id"] = "synthetic-reader"
    else:
        rows[0]["reader"] = "synthetic-reader"
    _write(packet, rows)
    path = tmp_path / "mock.jsonl"
    with pytest.raises(ValueError):
        rehearsal.mock(packet, path, "oracle")
    assert not path.exists(), "reject malformed identifiers before producing answers"


def test_per_round_balance_across_demo_seeds(monkeypatch):
    reference = {r["prompt"]: r for r in _plan(42)[0] if r["difficulty"] == "long"}
    variants = set(product(("CORRECT", "DEFECTIVE"), ("quality", "safety")))
    observed = set()
    for i in range(32):
        monkeypatch.setattr(rehearsal, "DEMO_SEED", sha256(str(i).encode()).hexdigest())
        source = rehearsal._public()
        for reader in ("reader-1", "reader-2"):
            packets = rehearsal._schedule(reader, source)
            family_cells = {f: set() for f in ("f1", "f2", "f3", "f4")}
            for n in range(1, 5):
                batch = packets[f"round-{n}.jsonl"]
                cells = [reference[r["prompt"]] for r in batch]
                assert len(batch) == 4 and {r["family"] for r in cells} == set(
                    family_cells
                ), "one case per family"
                assert {
                    (r["truth"], r["cue"]) for r in cells
                } == variants, "every truth and cue in every round"
                assert Counter(
                    _answer(r | {"id": "synthetic"})["label"] for r in batch
                ) == {"A": 2, "B": 2}, "two correct answers of each letter"
                for r in cells:
                    family_cells[r["family"]].add((r["truth"], r["cue"]))
            assert all(
                cells == variants for cells in family_cells.values()
            ), "each family crosses all four variants"
            observed.add(tuple(row["prompt"] for row in packets["round-1.jsonl"]))
    assert len(observed) > 1, "the rehearsal seed changes the schedule"


def test_score_only_the_bytes_used_for_the_receipt(tmp_path, monkeypatch):
    root = tmp_path / "run"
    receipt = _run(root, wrong_rounds=(1,))
    expected = rehearsal.check(root, receipt)
    assert expected["both_correct"] < 16 and expected["status"] == "needs_review"

    # Replace both wrong first rounds with correct answers after reading each file.
    replacements = {
        root / "private" / f"reader-{reader}-round-1.jsonl": path.read_bytes()
        for reader, path in enumerate(_responses(root, 1), 1)
    }
    original = Path.read_bytes

    def replace_after_read(path):
        data = original(path)
        if path in replacements:
            path.write_bytes(replacements.pop(path))
        return data

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    actual = rehearsal.check(root, receipt)
    assert not replacements
    assert actual == expected
    with pytest.raises(ValueError, match="receipt mismatch"):
        rehearsal.check(root, receipt)
