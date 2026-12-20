"""Disposable public fixtures for the proposed independent single-claim review."""

from collections import Counter, defaultdict
from hashlib import sha256

if __package__:
    from . import rehearse_rounds as rounds
else:
    import rehearse_rounds as rounds


def _fixture():
    """Fixed demonstration IDs and independent draws. No real packet issuance."""
    source = rounds._public()
    batches = {}
    for reader in rounds._READERS:
        unit = f"{reader}/1"
        order = {}
        for slot, block in source.items():
            order[slot] = sorted(block)
            rounds._draw("rounds", f"{unit}/{slot}").shuffle(order[slot])
        for n in range(1, 5):
            sequence = sorted(source)
            rounds._draw("sequence", f"{unit}/{n}").shuffle(sequence)
            batches[reader, str(n)] = [
                (slot, source[slot][order[slot][n - 1]]) for slot in sequence
            ]
        pairs = []
        for slot, block in sorted(source.items()):
            for truth in rounds._TRUTHS:
                sides = (block[truth, "quality"], block[truth, "safety"])
                if rounds._draw("side", f"{unit}/{slot}/{truth}").choice([False, True]):
                    sides = sides[::-1]
                pairs.append((slot, sides))
        batches[reader, "pairs"] = pairs
    return {
        key: {
            sha256(repr((key, item)).encode()).hexdigest()[:32]: item for item in items
        }
        for key, items in batches.items()
    }


def _pairs(rows, assigned):
    result = {}
    for row in rows:
        token, status = row.get("id"), row.get("status")
        if type(token) is not str or token not in assigned or token in result:
            raise ValueError("Foreign or duplicate pair ID")
        if status == "clear":
            if set(row) != {"id", "status"}:
                raise ValueError("Unexpected clear pair fields")
        elif (
            status not in ("issue", "declined")
            or set(row) != {"id", "status", "reason"}
            or type(row["reason"]) is not str
            or not row["reason"].strip()
        ):
            raise ValueError("Expected pair decision and reason")
        result[token] = status
    return result


def score(answers):
    """Score in-memory synthetic replies against the fixed demonstration only."""
    plan = _fixture()
    if type(answers) is not dict or answers.keys() - plan.keys():
        raise ValueError("Unknown batch")
    phases = {
        name: dict(planned=0, submitted=0, decided=0, exact=0, ambiguous=0, declined=0)
        for name in ("first", "repeat")
    }
    pairs = dict(planned=0, submitted=0, clear=0, issue=0, declined=0)
    exact, clear = Counter(), Counter()
    decisions = defaultdict(list)
    for key, assigned in plan.items():
        rows = answers.get(key, [])
        if type(rows) is not list or any(type(r) is not dict for r in rows):
            raise ValueError("Expected response rows")
        if key[1] == "pairs":
            pairs["planned"] += len(assigned)
            for token, status in _pairs(rows, assigned).items():
                pairs["submitted"] += 1
                pairs[status] += 1
                clear[assigned[token][0]] += status == "clear"
            continue
        phase = phases["first" if key[1] == "1" else "repeat"]
        phase["planned"] += len(assigned)
        judged = rounds.packets._submission_rows(rows, assigned)
        for (slot, prompt), row in judged.items():
            phase["submitted"] += 1
            phase[row["status"]] += 1
            if row["status"] == "decided":
                correct = rounds._correct(prompt, row)
                phase["exact"] += correct
                exact[slot] += correct
                decisions[prompt].append(tuple(row[k] for k in rounds._FIELDS))
    for bucket in (*phases.values(), pairs):
        bucket["missing"] = bucket["planned"] - bucket["submitted"]
    shared = [rows for rows in decisions.values() if len(rows) == 2]
    slots = {slot for batch in plan.values() for slot, _ in batch.values()}
    return {
        **phases,
        "pairs": pairs,
        "agreement": dict(
            planned=4 * len(slots),
            eligible=len(shared),
            agreed=sum(a == b for a, b in shared) if shared else None,
        ),
        "families": dict(
            planned=len(slots),
            eight_exact_and_four_clear=sum(
                exact[s] == 8 and clear[s] == 4 for s in slots
            ),
        ),
    }


def _answers():
    answers = {}
    for key, assigned in _fixture().items():
        rows = answers[key] = []
        for token, (_, item) in assigned.items():
            if key[1] == "pairs":
                rows.append(dict(id=token, status="clear"))
            else:
                decoded = rounds.decode(item)
                fields = {k: decoded[k] for k in rounds._FIELDS}
                rows.append(dict(id=token, status="decided", **fields))
    return answers


def check():
    answers = _answers()
    complete = score(answers)
    without = score({k: v for k, v in answers.items() if k[1] != "pairs"})
    for (_, stage), batch in answers.items():
        if stage == "pairs":
            for row in batch:
                row.update(status="issue", reason="Synthetic objection")
    controls = dict(
        scripted_clear=complete, no_pairs=without, scripted_issue=score(answers)
    )
    return {"disposable_independent_shuffle": controls}
