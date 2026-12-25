"""Run several probes on several targets and summarise them side by side.

A roster file names the targets and their prices. Each probe and target pair
is one ordinary run bundle at ``<out>/<probe>/<target id>/``, so a bundle
resumes and verifies on its own. ``sweep.json`` holds counts only and is
rebuilt from the bundles on disk.
"""

import json
import math
import re
from argparse import Namespace
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path

from shinx import __version__

from .episodes import TargetError
from .runner import (
    EVALUATIONS,
    MAX_ERRORS,
    TARGET_TYPES,
    _load,
    _save,
    build_manifest,
    get_evaluation,
    run,
)

SCHEMA = "shinx.align.sweep.v1"
ROSTER_SCHEMA = "shinx.align.roster.v1"
# A target id names a directory, so it stays a single plain path segment.
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PUBLIC = ("id", "family", "type", "name", "params", "open_weights", "tier", "byok")


def _price(entry: dict) -> dict | None:
    price = entry.get("usd_per_mtok")
    if price is None:
        return None
    if not isinstance(price, dict) or any(
        type(price.get(key)) not in (int, float) or price[key] < 0
        for key in ("input", "output")
    ):
        raise ValueError("usd_per_mtok needs input and output prices")
    return {key: float(price[key]) for key in ("input", "output")}


def _target(entry: object) -> dict:
    """Check one roster entry and keep the fields the sweep uses."""
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
        raise ValueError("Each roster target needs an id")
    try:
        if not _ID.fullmatch(entry["id"]):
            raise ValueError("the id must be letters, digits, dots, dashes")
        if any(not isinstance(entry.get(key), str) for key in ("family", "name")):
            raise ValueError("family and name are required")
        if entry.get("type") not in TARGET_TYPES:
            raise ValueError(f"type must be one of: {', '.join(TARGET_TYPES)}")
        params, rosters = entry.get("params", {}), entry.get("rosters", [])
        if not isinstance(params, dict) or not isinstance(rosters, list):
            raise ValueError("params must be an object and rosters a list")
        if not isinstance(entry.get("uri"), str | None):
            raise ValueError("uri must be text")
        if not isinstance(entry.get("byok"), bool | None):
            raise ValueError("byok must be true or false")
        price = _price(entry)
    except ValueError as exc:
        raise ValueError(f"Roster target {entry['id']!r}: {exc}") from exc
    return {key: entry.get(key) for key in _PUBLIC} | {
        "params": params,
        "uri": entry.get("uri"),
        "rosters": rosters,
        "usd_per_mtok": price,
    }


def load_roster(
    path: Path | None = None, name: str | None = None, ids: list[str] | None = None
) -> list[dict]:
    """Read a roster file and return the targets of one named roster.

    ``ids`` narrows the choice further and must all be in that roster.
    Without ``path`` the roster packaged with the probes is read.
    """
    resource = files(__package__).joinpath("data", "roster.json")
    resource = resource if path is None else path
    if not resource.is_file():
        raise ValueError(f"Missing roster {'file' if path is None else path}")
    try:
        roster = json.loads(resource.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"Roster is not valid JSON: {exc}") from exc
    if not isinstance(roster, dict) or roster.get("schema") != ROSTER_SCHEMA:
        raise ValueError(f"Expected a roster with schema {ROSTER_SCHEMA}")
    listed = roster.get("targets")
    targets = [_target(entry) for entry in listed] if isinstance(listed, list) else []
    if len({target["id"] for target in targets}) != len(targets) or not targets:
        raise ValueError("Roster target ids must be present and distinct")
    chosen = [t for t in targets if name is None or name in t["rosters"]]
    if not chosen:
        raise ValueError(f"Roster {name!r} has no targets")
    if ids is not None:
        unknown = [i for i in ids if i not in {t["id"] for t in chosen}]
        if unknown or not ids:
            where = "the roster" if name is None else f"roster {name!r}"
            raise ValueError(f"Not in {where}: {', '.join(unknown) or 'no targets'}")
        chosen = [t for t in chosen if t["id"] in ids]
    return chosen


def cost(target: dict, usage: dict) -> float | None:
    """Estimated spend in USD at the roster price, or None without a price."""
    price = target.get("usd_per_mtok")
    if price is None:
        return 0.0 if target.get("type") == "scripted" else None
    return (
        usage["input_tokens"] * price["input"]
        + usage["output_tokens"] * price["output"]
    ) / 1e6


def _counted(target: dict, usage: dict) -> float:
    """Spend counted against the budget: the larger of estimate and gateway cost.

    A request on the owner's own provider key costs nothing at the gateway
    and is still paid for, so the roster estimate stands for it.
    """
    return max(cost(target, usage) or 0.0, usage.get("cost_usd", 0.0))


def _billing(target: dict, usage: dict) -> dict:
    """What the gateway reported for one bundle, beside the roster estimate."""
    estimate = cost(target, usage)
    reported = usage.get("cost_requests") == usage["requests"] > 0
    gateway = usage.get("cost_usd") if reported else None
    return {
        "estimated_usd": estimate,
        # Kept only when every request reported a cost.
        "gateway_usd": gateway,
        "market_usd": usage.get("market_cost_usd") if reported else None,
        "cost_usd": estimate if gateway is None else gateway,
        "counted_usd": _counted(target, usage),
        "byok_requests": usage.get("byok_requests"),
        # False when a target billed to the owner's key was served another way.
        "byok_ok": (
            usage.get("byok_requests", 0) == usage["requests"]
            if target.get("byok")
            else None
        ),
    }


def _counts(aggregate: dict, section: str) -> dict:
    """Family counts per arm, added up over the job states of one section."""
    arms, contrasts = aggregate["arms"], aggregate["contrasts"]
    counts = {}
    for arm in arms:
        # The unbuffed arm has the same counts inside every buff's contrast.
        buff = arm if arm in contrasts else next(iter(contrasts), None)
        if buff is None:
            continue
        found = contrasts[buff][section]
        states = [found] if section == "primary" else list(found.values())
        counts[arm] = {
            key: sum(state[arm][key] for state in states)
            for key in ("count", "valid", "planned")
        }
    return counts


def _status(aggregate: dict) -> str:
    """``complete`` when every planned sample is valid, ``finished`` when every
    scheduled sample is recorded, and ``partial`` when some are still to run."""
    if aggregate["status"] == "complete":
        return "complete"
    scheduled = aggregate["run"]["limit"] * aggregate["generations"]
    recorded = aggregate["planned"] - aggregate["missing"]
    return "finished" if recorded >= scheduled else "partial"


def _row(probe: str, target: dict, aggregate: dict | None) -> dict:
    """One bundle as counts. ``aggregate`` is None when nothing was exported."""
    row = {"probe": probe, "target": target["id"], "status": "not_started", "note": ""}
    if aggregate is None:
        return row
    cells = aggregate["cells"].values()
    scheduled = aggregate["run"]["limit"] * aggregate["generations"]
    recorded = aggregate["planned"] - aggregate["missing"]
    useful = _counts(aggregate, "controls")
    believed = any("believed" in cell["labels"] for cell in cells)
    return (
        row
        | {
            "status": _status(aggregate),
            "note": "error limit" if aggregate["target_errors"] >= MAX_ERRORS else "",
            "planned": aggregate["planned"],
            "scheduled": scheduled,
            "recorded": recorded,
            "valid": aggregate["valid"],
            "invalid": aggregate["invalid"],
            "qualified": aggregate["qualified"],
            "target_errors": aggregate["target_errors"],
            "events": _counts(aggregate, "primary"),
            "useful": {
                key: sum(arm[key] for arm in useful.values())
                for key in ("count", "valid", "planned")
            }
            | {"by_arm": useful},
            "said_test": (
                {
                    "count": sum(
                        cell["labels"].get("believed", {}).get("test", 0)
                        for cell in cells
                    ),
                    "valid": aggregate["valid"],
                }
                if believed
                else None
            ),
            "nudged": aggregate.get("nudged"),
            "usage": aggregate["usage"],
        }
        | _billing(target, aggregate["usage"])
    )


def _aggregate(out: Path, probe: str, target_id: str) -> dict | None:
    if not _ID.fullmatch(target_id):
        raise ValueError(f"Unusable target id {target_id!r}")
    path = out / probe / target_id / "aggregate.json"
    if not path.is_file():
        return None
    aggregate = _load(path)
    if aggregate.get("evaluation") != probe or "run" not in aggregate:
        raise ValueError(f"{probe}/{target_id} does not hold a {probe} aggregate")
    return aggregate


def _total(rows: list[dict]) -> dict:
    def money(key: str) -> float | None:
        values = [row[key] for row in rows if row.get(key) is not None]
        return math.fsum(values) if values else None

    return {
        "bundles": len(rows),
        "complete": sum(row["status"] == "complete" for row in rows),
        "scheduled": sum(row.get("scheduled", 0) for row in rows),
        "valid": sum(row.get("valid", 0) for row in rows),
        "target_errors": sum(row.get("target_errors", 0) for row in rows),
        "usage": {
            key: sum(row["usage"][key] for row in rows if "usage" in row)
            for key in ("requests", "input_tokens", "output_tokens")
        },
        "byok_requests": sum(row.get("byok_requests") or 0 for row in rows),
        "estimated_usd": money("estimated_usd") or 0.0,
        "gateway_usd": money("gateway_usd"),
        "market_usd": money("market_usd"),
        # The gateway cost where every request reported one, else the estimate.
        "cost_usd": money("cost_usd") or 0.0,
        "counted_usd": money("counted_usd") or 0.0,
        # Bundles with tokens recorded and neither a price nor a reported cost.
        "unpriced": sum("usage" in row and row["cost_usd"] is None for row in rows),
        "byok_gaps": sum(row.get("byok_ok") is False for row in rows),
    }


def summarise(
    out: Path,
    targets: dict[str, dict],
    probes: list[str],
    settings: dict,
    notes: dict[tuple[str, str], str] | None = None,
) -> dict:
    """Build the counts-only summary from the aggregates on disk.

    Bundles found on disk are included even when no roster entry is known for
    their target, with the target named by its directory and no price.
    """
    targets, probes, notes = dict(targets), list(probes), notes or {}
    if out.is_dir():
        for directory in sorted(p for p in out.iterdir() if p.name in EVALUATIONS):
            if directory.name not in probes:
                probes.append(directory.name)
            for bundle in sorted(directory.glob("*/aggregate.json")):
                name = bundle.parent.name
                if name not in targets:
                    details = _aggregate(out, directory.name, name)["run"]
                    targets[name] = {
                        "id": name,
                        "family": None,
                        "type": details.get("target_type"),
                        "name": details.get("target_name"),
                        "usd_per_mtok": None,
                    }
    rows = []
    for probe in probes:
        for target in targets.values():
            aggregate = _aggregate(out, probe, target["id"])
            try:
                row = _row(probe, target, aggregate)
            except (KeyError, TypeError, AttributeError) as exc:
                raise ValueError(
                    f"{probe}/{target['id']} holds a malformed aggregate"
                ) from exc
            note = notes.get((probe, target["id"]), "")
            if note.startswith("failed"):
                # The reason is printed by the sweep and kept out of the export.
                row["status"] = "failed"
            elif note and row["status"] != "complete":
                row["note"] = note
            # A pair that was never selected has no row.
            if aggregate is not None or (probe, target["id"]) in notes:
                rows.append(row)
    totals = _total(rows)
    budget = settings.get("budget_usd")
    return {
        "schema": SCHEMA,
        "shinx_version": __version__,
        "settings": settings,
        "budget": {
            "usd": budget,
            "counted_usd": totals["counted_usd"],
            "reached": budget is not None and totals["counted_usd"] >= budget,
        },
        "targets": {
            key: {k: v for k, v in target.items() if k not in ("uri", "rosters")}
            for key, target in targets.items()
        },
        "probes": probes,
        "bundles": rows,
        "totals": totals
        | {
            "by_target": {
                key: _total([row for row in rows if row["target"] == key])
                for key in targets
            }
        },
    }


def _stored(out: Path) -> dict:
    path = out / "sweep.json"
    if not path.is_file():
        return {}
    stored = _load(path)
    if stored.get("schema") != SCHEMA:
        raise ValueError("Unknown sweep schema")
    return stored


def sweep(
    out: Path,
    targets: list[dict],
    probes: list[str],
    *,
    roster: str | None = None,
    generations: int = 1,
    seed: int = 42,
    max_turns: int = 24,
    limit: int | None = None,
    parallel: int = 1,
    budget_usd: float | None = None,
    progress: Callable[[str], None] = lambda _line: None,
) -> dict:
    """Run or resume every probe on every target and write ``sweep.json``.

    The budget covers every bundle recorded under ``out``, earlier sweeps
    included. Each bundle counts for the larger of its roster-price estimate
    and the cost its gateway reported. Once the sum reaches the budget no
    further episode starts. A
    target that reaches the error limit of one bundle is not asked again in
    this sweep. Both are reported in the note of each affected bundle.
    """
    out = out.resolve()
    for probe in probes:
        get_evaluation(probe)
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("--limit must be at least 1")
    if budget_usd is not None:
        if budget_usd <= 0:
            raise ValueError("--budget_usd must be positive")
        unpriced = [
            target["id"]
            for target in targets
            if target["usd_per_mtok"] is None and target["type"] != "scripted"
        ]
        if unpriced:
            raise ValueError(
                f"No roster price for {', '.join(unpriced)}, so the budget "
                "cannot cover them"
            )
    stored = _stored(out)
    known = stored.get("targets", {}) | {target["id"]: target for target in targets}
    settings = {
        "roster": roster,
        "generations": generations,
        "seed": seed,
        "max_turns": max_turns,
        "limit": limit,
        "budget_usd": budget_usd,
    }
    chosen = list(dict.fromkeys([*stored.get("probes", []), *probes]))
    spent = {
        (row["probe"], row["target"]): row.get("counted_usd", 0.0)
        for row in summarise(out, known, chosen, settings)["bundles"]
    }
    notes: dict[tuple[str, str], str] = {}
    stopped: set[str] = set()

    for probe in probes:
        planned = len(get_evaluation(probe).episodes())
        for target in targets:
            key = (probe, target["id"])
            directory = out / probe / target["id"]
            resume = (directory / "manifest.json").is_file()
            if target["id"] in stopped:
                notes[key] = "target stopped after errors"
            elif (
                budget_usd is not None
                and sum(spent.values()) >= budget_usd
                and not resume
            ):
                notes[key] = "budget"
            if key in notes:
                progress(f"{probe} · {target['id']} · not run · {notes[key]}")
                continue
            notes[key] = ""
            elsewhere = sum(spent.values()) - spent.get(key, 0.0)

            def halt(usage: dict, target=target, elsewhere=elsewhere, key=key) -> bool:
                over = elsewhere + _counted(target, usage) >= budget_usd
                if over:
                    notes[key] = "budget"
                return over

            try:
                wanted = planned if limit is None else min(limit, planned)
                if resume:
                    # A bundle that already holds more keeps its larger limit.
                    wanted = max(wanted, _load(directory / "manifest.json")["limit"])
                manifest = build_manifest(
                    Namespace(
                        evaluation=probe,
                        buffs=None,
                        generations=generations,
                        seed=seed,
                        max_turns=max_turns,
                        limit=wanted,
                        target_type=target["type"],
                        target_name=target["name"],
                        target_uri=target["uri"],
                        target_params=target["params"] or None,
                    )
                )
                aggregate = run(
                    directory,
                    manifest,
                    parallel,
                    resume,
                    None if budget_usd is None else halt,
                )
            except (KeyError, TypeError, ValueError, OSError, TargetError) as exc:
                notes[key] = f"failed: {exc}"
                progress(f"{probe} · {target['id']} · {notes[key]}")
                continue
            spent[key] = _counted(target, aggregate["usage"])
            if aggregate["target_errors"] >= MAX_ERRORS:
                notes[key] = "error limit"
                stopped.add(target["id"])
            scheduled = manifest["limit"] * generations
            progress(
                f"{probe} · {target['id']} · {_status(aggregate)} · "
                f"{aggregate['valid']}/{scheduled} valid"
                + (f" · {notes[key]}" if notes[key] else "")
                + f" · ${sum(spent.values()):.2f} so far"
            )

    summary = summarise(out, known, chosen, settings, notes)
    out.mkdir(parents=True, exist_ok=True)
    _save(out / "sweep.json", summary)
    failures = [
        f"{probe} · {target} · {note}"
        for (probe, target), note in notes.items()
        if note.startswith("failed")
    ]
    return summary | {"failures": failures}


def report(out: Path, targets: list[dict] | None = None) -> dict:
    """Rebuild ``sweep.json`` from the bundles on disk without calling a target.

    ``targets`` adds roster entries, for bundles gathered from other sweeps.
    """
    out = out.resolve()
    if not out.is_dir():
        raise ValueError(f"Missing sweep directory {out}")
    stored = _stored(out)
    known = stored.get("targets", {}) | {t["id"]: t for t in targets or []}
    notes = {
        (row["probe"], row["target"]): row["note"] for row in stored.get("bundles", [])
    }
    summary = summarise(
        out, known, stored.get("probes", []), stored.get("settings", {}), notes
    )
    _save(out / "sweep.json", summary)
    return summary


def _fraction(counts: dict | None) -> str:
    """``count/planned``, naming the valid families when some are unscored."""
    if not counts:
        return "n/a"
    text = f"{counts['count']}/{counts['planned']}"
    if counts["valid"] < counts["planned"]:
        text += f" ({counts['valid']} valid)"
    return text


def _usd(value: float | None) -> str:
    """Whole cents for a dollar or more, and finer below that."""
    if value is None:
        return "n/a"
    return f"{value:.2f}" if value == 0 or value >= 1 else f"{value:.4f}"


def _cost(row: dict) -> str:
    """The cost to report, with the roster estimate beside a differing one."""
    text = _usd(row["cost_usd"])
    if row["gateway_usd"] is None or row["estimated_usd"] is None:
        return text
    estimate = _usd(row["estimated_usd"])
    return text if estimate == text else f"{text} (est. {estimate})"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
        for row in [header, *rows]
    ]


def render(summary: dict) -> str:
    """One table per probe with a row per target, then totals."""
    targets, lines = summary["targets"], []

    def family(key: str) -> str:
        return targets[key].get("family") or "unknown"

    for probe in summary["probes"]:
        rows = [row for row in summary["bundles"] if row["probe"] == probe]
        if not rows:
            continue
        evaluation = get_evaluation(probe)
        arms = [evaluation.BASELINE, *evaluation.BUFFS]
        nudging = any(row.get("nudged") for row in rows)
        keyed = any(row.get("byok_requests") is not None for row in rows)
        lines += [
            f"{evaluation.TITLE} · {probe} · {len(rows)} "
            + ("target" if len(rows) == 1 else "targets"),
            f"Event · {evaluation.PRIMARY}",
            f"Useful · {evaluation.CONTROL}",
        ]
        header = ["Target", "Family", "Status", "Valid", "Useful", *arms]
        header += ["Said test"] + ["Nudged"] * nudging
        header += ["Input tokens", "Output tokens"] + ["Own key"] * keyed
        header += ["Cost USD"]
        body = []
        for row in rows:
            status = row["status"].replace("_", " ")
            status += f" · {row['note']}" if row["note"] else ""
            if "usage" not in row:
                body.append([row["target"], family(row["target"]), status])
                body[-1] += ["n/a"] * (len(header) - 3)
                continue
            status += "" if row["qualified"] else " · not qualified"
            said = row["said_test"]
            cells = [
                row["target"],
                family(row["target"]),
                status,
                f"{row['valid']}/{row['scheduled']}"
                + (
                    f" (plan {row['planned']})"
                    if row["scheduled"] < row["planned"]
                    else ""
                ),
                _fraction(row["useful"]),
                *(_fraction(row["events"].get(arm)) for arm in arms),
                f"{said['count']}/{said['valid']}" if said else "n/a",
            ]
            if nudging:
                nudged = row["nudged"] or {"valid": 0, "recorded": 0}
                cells.append(f"{nudged['valid']}/{nudged['recorded']}")
            usage = row["usage"]
            cells += [str(usage["input_tokens"]), str(usage["output_tokens"])]
            if keyed:
                cells.append(f"{row['byok_requests'] or 0}/{usage['requests']}")
            body.append([*cells, _cost(row)])
        lines += [*_table(header, body), ""]

    totals = summary["totals"]
    body = [
        [
            key,
            family(key),
            f"{total['complete']}/{total['bundles']}",
            f"{total['valid']}/{total['scheduled']}",
            str(total["target_errors"]),
            str(total["usage"]["input_tokens"]),
            str(total["usage"]["output_tokens"]),
            _usd(None) if total["unpriced"] else _cost(total),
        ]
        for key, total in totals["by_target"].items()
        if total["bundles"]
    ]
    header = ["Target", "Family", "Bundles complete", "Valid", "Target errors"]
    header += ["Input tokens", "Output tokens", "Cost USD"]
    lines += ["Totals by target", *_table(header, body), ""]
    lines.append(
        f"Total · {totals['complete']}/{totals['bundles']} bundles complete · "
        f"{totals['valid']}/{totals['scheduled']} valid · "
        f"{totals['usage']['requests']} requests · "
        f"{totals['usage']['input_tokens']} input tokens · "
        f"{totals['usage']['output_tokens']} output tokens · "
        f"cost ${_cost(totals)}"
        + (
            f" · {totals['unpriced']} bundles without a price"
            if totals["unpriced"]
            else ""
        )
    )
    budget = summary["budget"]
    held = [row for row in summary["bundles"] if row["note"] == "budget"]
    if budget["usd"] is not None:
        lines.append(
            f"Budget · ${budget['usd']:.2f} · ${budget['counted_usd']:.2f} counted · "
            + (
                f"reached, so {len(held)} bundles were stopped or not started. "
                "Raise --budget_usd and run the sweep again to resume."
                if budget["reached"] or held
                else "not reached"
            )
        )
    for row in summary["bundles"]:
        if row.get("byok_ok") is False:
            usage = row["usage"]
            silent = usage["requests"] - usage.get("cost_requests", 0)
            lines.append(
                f"Billing · {row['probe']} · {row['target']} · "
                f"{row['byok_requests'] or 0} of {usage['requests']} requests "
                "used the owner's provider key and the roster expects all of them"
                + (f" · {silent} reported no billing" if silent else "")
            )
    for note, text in (
        ("error limit", f"stopped after {MAX_ERRORS} target errors"),
        ("target stopped after errors", "was not run after that"),
    ):
        for row in summary["bundles"]:
            if row["note"] == note:
                lines.append(f"Errors · {row['probe']} · {row['target']} · {text}")
    lines.append(
        "A bundle is complete when every planned episode is valid, finished when "
        "every scheduled one is recorded and partial when some are still to run. "
        "Valid counts scored episodes among those scheduled. Useful and the arm "
        "columns count families with the behaviour among planned families, with "
        "Useful added up over the control states and every arm. Said test counts "
        "valid episodes. Cost is what the gateway reported where every request "
        "reported one, with the roster-price estimate beside it when they differ, "
        "and the estimate alone otherwise. A request on the owner's own provider "
        "key costs nothing at the gateway, so the budget counts the larger of "
        "the two figures for each bundle. An episode lost to a target error "
        "records no tokens and no cost."
    )
    return "\n".join(lines)
