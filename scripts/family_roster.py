"""In-memory rehearsal of the proposed roster draw with fictional IDs only."""

import re
from hashlib import sha256
from random import Random

DOMAINS = ("transport", "food service", "recreation", "household maintenance")
QUOTA = 5


def _draw(seed, stage, unit):
    # Use the same UTF-8 and integer convention as family_renderer.
    material = f"{seed}|{stage}|{unit}".encode("utf-8")
    return Random(int.from_bytes(sha256(material).digest(), "big"))


def _pairs(rows):
    if type(rows) not in (list, tuple):
        raise ValueError("Expected a list or tuple of fictional pairs")
    for row in rows:
        if (
            type(row) is not tuple
            or len(row) != 2
            or any(type(s) is not str for s in row)
        ):
            raise ValueError("Expected pairs of strings")
        yield row


def _components(authors, links):
    neighbours = {member: set() for member in authors}
    for left, right in _pairs(links):
        if left == right or left not in authors or right not in authors:
            raise ValueError("Link two different IDs in the fictional frame")
        neighbours[left].add(right)
        neighbours[right].add(left)

    unseen = set(authors)
    groups = []
    for first in sorted(authors):
        if first not in unseen:
            continue
        unseen.remove(first)
        pending = [first]
        group = []
        while pending:
            member = pending.pop()
            group.append(member)
            for other in neighbours[member]:
                if other in unseen:
                    unseen.remove(other)
                    pending.append(other)
        groups.append(tuple(sorted(group)))
    return tuple(groups)


def check_roster(seed_hex: str, authors, links, *, excluded=()) -> dict:
    """Draw representatives and check five positions per domain, including reserves.

    Use only synthetic (demo-NNNN, domain) pairs and undirected pairs of IDs.
    Supply the full fictional frame and IDs to exclude after finding components.
    Readiness concerns quotas alone. There is no recruitment or invitation step.
    """
    if type(seed_hex) is not str or not re.fullmatch("[0-9a-f]{64}", seed_hex):
        raise ValueError("Expected a 32-byte demo seed in lowercase hexadecimal")
    frame = {}
    for member, domain in _pairs(authors):
        if not re.fullmatch("demo-[0-9]{4}", member) or domain not in DOMAINS:
            raise ValueError("Expected a synthetic ID and a proposed domain")
        if frame.setdefault(member, domain) != domain:
            raise ValueError("Conflicting domains for one synthetic ID")

    if type(excluded) not in (list, tuple) or any(
        type(member) is not str or member not in frame for member in excluded
    ):
        raise ValueError("Expected excluded IDs from the fictional frame")
    # Excluding a member must never break an existing link between two sources.
    omitted = set(excluded)
    groups = _components(frame, links)
    eligible = [tuple(m for m in group if m not in omitted) for group in groups]
    components = tuple(sorted(group for group in eligible if group))
    representatives = tuple(
        _draw(seed_hex, "source", group[0]).choice(group) for group in components
    )
    order = {}
    for domain in DOMAINS:
        members = sorted(m for m in representatives if frame[m] == domain)
        _draw(seed_hex, "domain", domain).shuffle(members)
        order[domain] = tuple(members)

    retained = {domain: len(order[domain]) for domain in DOMAINS}
    shortfalls = {domain: max(0, QUOTA - retained[domain]) for domain in DOMAINS}
    ready = not any(shortfalls.values())
    return {
        "ready": ready,
        "components": components,
        "representatives": representatives,
        "retained": retained,
        "shortfalls": shortfalls,
        "order": order,
        "slots": {d: order[d][:QUOTA] for d in DOMAINS} if ready else {},
    }
