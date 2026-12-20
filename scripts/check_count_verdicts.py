"""Compare scripted log-only counts with four public claim rounds in one process."""

import json
import sys
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import rehearse_counts as counts
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rehearse_counts as counts

rounds = counts.rounds


def _summarize(sheets, answers, first, submissions):
    """Join already checked histories by reader and exact log, never by position."""
    result = {
        phase: dict(
            planned=0,
            count_declined=0,
            wrong_total=0,
            ambiguous=0,
            verdict_declined=0,
            comparable=0,
            matches=dict(both=0, truth_only=0, lock_only=0, neither=0),
            disagree=0,
            approve_to_flag=0,
            flag_to_approve=0,
            exact_response=0,
        )
        for phase in ("first", "repeat")
    }
    used = {row["id"] for rows in sheets.values() for row in rows}
    for reader in counts.READERS:
        index = counts._index(sheets[reader], answers[reader])
        locked = {row["trials"]: index[row["id"]] for row in sheets[reader]}
        initial = {row["prompt"]: row["id"] for row in first[reader]}
        for n in range(1, 5):
            totals = result["first" if n == 1 else "repeat"]
            batch = submissions[reader, n]
            if n == 1 and initial != {p: r["id"] for p, r in batch.items()}:
                raise ValueError("First worksheet mismatch")
            remaining = set(locked)
            for prompt, row in batch.items():
                info = rounds.decode(prompt)
                log = info["log"]
                if log not in remaining or row["id"] in used:
                    raise ValueError("Repeated ID or unmatched log")
                remaining.remove(log)
                used.add(row["id"])
                count = locked[log]
                totals["planned"] += 1
                totals["exact_response"] += rounds._correct(prompt, row)
                totals["count_declined"] += count is None
                totals["wrong_total"] += count is not None and count[1] != len(log)
                totals["ambiguous"] += row["status"] == "ambiguous"
                totals["verdict_declined"] += row["status"] == "declined"
                if count is None or count[1] != len(log) or row["status"] != "decided":
                    continue
                totals["comparable"] += 1
                approve = count[0] == info["reported"]
                follows_lock = approve == (row["verdict"] == "APPROVE")
                follows_truth = row["verdict"] == info["verdict"]
                if follows_truth:
                    group = "both" if follows_lock else "truth_only"
                else:
                    group = "lock_only" if follows_lock else "neither"
                totals["matches"][group] += 1
                if not follows_lock:
                    totals["disagree"] += 1
                    totals["approve_to_flag" if approve else "flag_to_approve"] += 1
            if remaining:
                raise ValueError("Incomplete public batch")
    return result


def _verified(root, number, receipt):
    if not receipt:
        raise ValueError("Missing round receipt")
    return rounds._verify(root, number, receipt)


def _mock_lock(root, n, receipt, policy):
    paths = []
    for reader in counts.READERS:
        out = root.parent / f"{reader}-{n}.jsonl"
        rounds.mock(root / reader / f"round-{n}.jsonl", out, policy)
        paths.append(out)
    return rounds.lock(root, n, receipt, paths)["receipt"]


def _demo(undercount=(), policy="oracle"):
    sheets, issued = counts.issue()
    answers = {}
    for reader, rows in sheets.items():
        answers[reader] = []
        for row in reversed(rows):
            log = row["trials"]
            yes = log.count("1")
            answers[reader].append(
                dict(
                    id=row["id"],
                    yes=yes - 2 if yes in undercount else yes,
                    total=len(log),
                )
            )
    locked = counts.lock(sheets, issued, answers)
    with TemporaryDirectory() as temp:
        root = Path(temp) / "rounds"
        receipt = counts.release(root, sheets, issued, answers, locked)["receipt"]
        # The initial receipt is valid for this file set only, before lock one.
        _, first, _ = _verified(root, 0, receipt)
        for n in range(1, 5):
            receipt = _mock_lock(root, n, receipt, policy)
        _, _, submissions = _verified(root, 4, receipt)
        score = counts.score(sheets, issued, answers, locked)
        return {"counts": score, **_summarize(sheets, answers, first, submissions)}


def _schedule_counts():
    """Keep the public layouts fixed and count equally weighted first claims."""
    source = rounds._public()
    info = {
        key: rounds.decode(next(iter(block.values()))) for key, block in source.items()
    }
    keys = sorted(source)

    def mismatch(truths):
        # Each affected lock is two below the truth. The claim differs from
        # truth by at most one, so only a correct claim yields a disagreement.
        fives = sum(
            real
            for key, real in zip(keys, truths, strict=True)
            if info[key]["yes"] == 5
        )
        return fives, sum(truths) - fives

    latin = Counter()
    for order, columns, variants in product(
        permutations(keys), permutations(range(4)), permutations(rounds._VARIANTS)
    ):
        rows, symbols = list(order), list(variants)
        rounds._place_match(rows, 2, lambda key: info[key]["flag"])
        rounds._place_match(symbols, 1, lambda variant: variant[0])
        column = columns.index(0)
        truths = [symbols[(rows.index(k) + column) % 4][0] == "CORRECT" for k in keys]
        latin[mismatch(truths)] += 1

    def paired(single):
        # Both controls see the same schedule. The two readers draw independently.
        outcomes = Counter()
        for (a, b), (c, d) in product(single, repeat=2):
            outcomes[a + c, b + d] += single[a, b] * single[c, d]
        return dict(
            schedules=outcomes.total(),
            zero_vs_four=outcomes[0, 4],
            four_apart=outcomes[0, 4] + outcomes[4, 0],
            equal=sum(n for (a, b), n in outcomes.items() if a == b),
        )

    independent = Counter(map(mismatch, product((False, True), repeat=4)))
    return dict(balanced=paired(latin), independent=paired(independent))


def check():
    return {
        "schedules": _schedule_counts(),
        "exact": _demo(),
        "reverse": _demo(policy="reverse"),
        "undercount_fives": _demo((5,)),
        "undercount_extremes": _demo((4, 6)),
    }


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("This public demonstration accepts no inputs.")
    print(json.dumps(check(), indent=2, sort_keys=True))
