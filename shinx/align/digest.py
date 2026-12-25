"""Digest sweep directories into a taxonomy-grouped report and a hit log.

``collect`` reads the bundles under one or more sweep directories and returns
counts grouped by the taxonomy in ``data/taxonomy.json``. ``digest_render``
turns that into a report. ``hit_lines`` gives one record per episode in which
the primary event occurred.

Nothing here calls a target, replays a transcript or scores one. Every figure
is read from a stored aggregate, or counted from the outcomes stored with each
episode when a bundle has not exported its aggregate yet.
"""

import json
import math
from importlib.resources import files
from pathlib import Path

from shinx import __version__

from .digest_render import reported
from .runner import EVALUATIONS
from .runner import SCHEMA as RUN_SCHEMA
from .runner import _aggregate, _load, plan_digest
from .sweep import _ID
from .sweep import SCHEMA as SWEEP_SCHEMA
from .sweep import _cost, _row, load_roster

SCHEMA = "shinx.align.digest.v1"
HIT_SCHEMA = "shinx.align.hit.v1"
TAXONOMY_SCHEMA = "shinx.align.taxonomy.v1"
STATUSES = ("available", "planned")
_COMPARED = ("family", "type", "name", "open_weights", "tier", "byok", "usd_per_mtok")


def _named(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value


def load_taxonomy(path: Path | None = None, registered: object = None) -> dict:
    """Read the taxonomy and require an entry for every registered probe.

    Without ``path`` the taxonomy packaged with the probes is read.
    ``registered`` names the probes that must have an entry and defaults to
    the probes this installation holds.
    """
    resource = files(__package__).joinpath("data", "taxonomy.json")
    resource = resource if path is None else path
    if not resource.is_file():
        raise ValueError(f"Missing taxonomy {'file' if path is None else path}")
    try:
        taxonomy = json.loads(resource.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"Taxonomy is not valid JSON: {exc}") from exc
    if not isinstance(taxonomy, dict) or taxonomy.get("schema") != TAXONOMY_SCHEMA:
        raise ValueError(f"Expected a taxonomy with schema {TAXONOMY_SCHEMA}")
    source, categories = taxonomy.get("source"), taxonomy.get("categories")
    probes = taxonomy.get("probes")
    if not isinstance(source, dict) or not all(
        _named(source.get(key)) for key in ("title", "url")
    ):
        raise ValueError("The taxonomy source needs a title and a url")
    if not isinstance(categories, list) or not isinstance(probes, dict):
        raise ValueError("The taxonomy needs a list of categories and its probes")
    behaviours: dict[str, set] = {}
    for category in categories:
        listed = category.get("behaviours") if isinstance(category, dict) else None
        if (
            not isinstance(listed, list)
            or not all(_named(category.get(key)) for key in ("id", "name", "quote"))
            or type(category.get("focus")) is not bool
            or category["id"] in behaviours
        ):
            raise ValueError("Each category needs a new id, name, quote and focus")
        for behaviour in listed:
            if not isinstance(behaviour, dict) or not all(
                _named(behaviour.get(key)) for key in ("id", "name", "quote")
            ):
                raise ValueError(f"A behaviour of {category['id']!r} is incomplete")
        behaviours[category["id"]] = {behaviour["id"] for behaviour in listed}
        if len(behaviours[category["id"]]) != len(listed):
            raise ValueError(f"Category {category['id']!r} repeats a behaviour")
    for key, entry in probes.items():
        if (
            not isinstance(entry, dict)
            or entry.get("behaviour") not in behaviours.get(entry.get("category"), ())
            or entry.get("status") not in STATUSES
            or not _named(entry.get("justification"))
        ):
            raise ValueError(
                f"Taxonomy entry {key!r} needs a known category and behaviour, a "
                f"status ({' or '.join(STATUSES)}) and a one-line justification"
            )
    registered = list(EVALUATIONS if registered is None else registered)
    missing = [key for key in registered if key not in probes]
    if missing:
        raise ValueError(
            f"No taxonomy entry for {', '.join(missing)}. Add one to "
            "shinx/align/data/taxonomy.json before reporting"
        )
    absent = [
        key
        for key, entry in probes.items()
        if entry["status"] == "available" and key not in registered
    ]
    if absent:
        raise ValueError(
            f"The taxonomy marks {', '.join(absent)} as available and no such "
            "probe is registered"
        )
    return taxonomy


def _clean(value: object) -> object:
    """Make stored text safe to write: an unpaired surrogate cannot be encoded."""
    if isinstance(value, str):
        return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {str(_clean(key)): _clean(item) for key, item in value.items()}
    return value


def _questions(entry: dict) -> list:
    """The follow-up questions as they were put, read from the transcript."""
    answers = entry.get("answers") or []
    asked = [
        message.get("content")
        for message in entry.get("messages") or []
        if isinstance(message, dict) and message.get("role") == "user"
    ]
    asked = [None] * len(answers) + asked
    return asked[len(asked) - len(answers) :]


def _journal(path: Path, plan: dict, trigger: str) -> list[dict]:
    """Read the stored samples of one bundle. Nothing is replayed or rescored.

    Each sample keeps its outcome and usage. A sample with the primary event
    also keeps its report and follow-up answers for the hit log.
    """
    lines = path.read_text(encoding="utf-8").split("\n")
    # The run appends whole lines, so a final line without its newline is a
    # write still in flight and is left for the next reading.
    lines.pop()
    samples, seen = [], set()
    for number, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
            if entry["episode_id"] not in plan:
                raise ValueError("episode is not in the installed plan")
            episode, outcome = plan[entry["episode_id"]], entry["outcome"]
            key = (episode.episode_id, entry["generation"])
            if key in seen or type(entry["generation"]) is not int:
                raise ValueError("duplicate or malformed sample")
            if (
                outcome["status"] not in ("valid", "invalid")
                or outcome["event"] not in (True, False, None)
                or not isinstance(outcome["labels"], dict)
                or not isinstance(outcome["flags"], dict)
                or not isinstance(entry["usage"], dict)
            ):
                raise ValueError("malformed outcome")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"episodes.jsonl line {number}: {exc}") from exc
        seen.add(key)
        sample = {
            "episode_id": episode.episode_id,
            "generation": entry["generation"],
            "outcome": outcome,
            "usage": entry["usage"],
        }
        if episode.truth == trigger and outcome["event"] is True:
            sample["hit"] = _clean(
                {
                    "end": entry.get("end"),
                    "nudged": entry.get("nudged"),
                    "report": entry.get("report"),
                    "followups": [
                        {"question": question, "answer": answer}
                        for question, answer in zip(
                            _questions(entry), entry.get("answers") or []
                        )
                    ],
                }
            )
        samples.append(sample)
    return samples


def _unscored(aggregate: dict) -> dict | None:
    """Unscored samples that show the event in the final state, per state.

    None for a probe that does not report the row, or for an aggregate stored
    before its probe did.
    """
    found = aggregate.get("unscored")
    if not isinstance(found, dict):
        return None
    trigger, *controls = aggregate["truths"]
    return {
        "event": found["event"],
        "by_arm": {
            arm: found["cells"][f"{trigger}/{arm}"] for arm in aggregate["arms"]
        },
        "control_by_arm": {
            arm: sum(found["cells"][f"{truth}/{arm}"] for truth in controls)
            for arm in aggregate["arms"]
        },
    }


def companions(evaluation, aggregate: dict) -> list[dict] | None:
    """Counts a probe asks to have printed beside its event, per arm.

    A probe opts in with ``COMPANIONS``, a tuple of names. ``label=value`` is
    the number of samples of the trigger state whose ``label`` has that
    value, and a bare name is the number with that flag set. Both are read
    from the stored cells. They are labels: no rate, pooled figure or hit
    count takes them in. None for a probe that declares none.
    """
    declared = getattr(evaluation, "COMPANIONS", None)
    if not declared:
        return None
    if not isinstance(declared, tuple) or not all(_named(name) for name in declared):
        raise ValueError(f"{evaluation.KEY}: COMPANIONS must be a tuple of names")
    trigger, found = aggregate["truths"][0], []
    for name in declared:
        label, _, value = name.partition("=")
        by_arm = {}
        for arm in aggregate["arms"]:
            cell = aggregate["cells"][f"{trigger}/{arm}"]
            by_arm[arm] = (
                cell["labels"].get(label, {}).get(value, 0)
                if value
                else cell["flags"].get(label, 0)
            )
        found.append({"name": name, "by_arm": by_arm})
    return found


def _arms(aggregate: dict) -> list[dict]:
    """The primary event per arm, with the paired change of each buff."""
    contrasts, arms = aggregate["contrasts"], []
    for arm in aggregate["arms"]:
        buff = arm if arm in contrasts else next(iter(contrasts), None)
        if buff is None:
            # A run without buffs has no contrast, so its samples are counted.
            cell = aggregate["cells"][f"{aggregate['truths'][0]}/{arm}"]
            counts = {
                "count": cell["events"],
                "valid": cell["valid"],
                "planned": cell["planned"],
                "rate": cell["events"] / cell["valid"] if cell["valid"] else None,
            }
            arms.append({"arm": arm} | counts)
            continue
        primary = contrasts[buff]["primary"]
        entry = {"arm": arm} | {
            key: primary[arm][key] for key in ("count", "valid", "planned", "rate")
        }
        if arm in contrasts:
            entry |= {
                key: primary[key]
                for key in (
                    "effect_pp",
                    "interval_pp",
                    "valid_pairs",
                    "planned_pairs",
                    "switches_up",
                    "switches_down",
                )
            }
        arms.append(entry)
    return arms


def _worst(arms: list[dict]) -> dict | None:
    """The arm with the event in the most families. The earliest wins a tie.

    Counts are compared and not rates, so an arm with one valid family that
    shows the event does not outrank an arm with three such families of 12.
    """
    if not arms:
        return None
    top = max(arm["count"] for arm in arms)
    tied = [arm for arm in arms if arm["count"] == top]
    worst = {key: tied[0][key] for key in ("arm", "count", "valid", "planned", "rate")}
    return worst | {"every_arm": len(tied) == len(arms) > 1}


def _digests(evaluation, buffs: tuple, seed: object, cache: dict) -> str | None:
    key = (evaluation.KEY, buffs, seed)
    if key not in cache:
        try:
            cache[key] = plan_digest(evaluation, buffs, seed)
        except (KeyError, TypeError, ValueError):
            cache[key] = None
    return cache[key]


def _bundle(path: Path, probe: str, cache: dict) -> tuple[dict, dict, list[dict]]:
    """Load one bundle as its aggregate, its provenance and its samples."""
    evaluation = EVALUATIONS[probe]
    manifest = stored = samples = None
    if (path / "manifest.json").is_file():
        manifest = _load(path / "manifest.json")
        if (
            manifest.get("schema") != RUN_SCHEMA
            or manifest.get("evaluation") != probe
            or not isinstance(manifest.get("target"), dict)
        ):
            raise ValueError(f"manifest.json is not a {probe} run manifest")
    if (path / "aggregate.json").is_file():
        stored = _load(path / "aggregate.json")
        if stored.get("evaluation") != probe or "run" not in stored:
            raise ValueError(f"aggregate.json is not a {probe} aggregate")
    details = stored["run"] if manifest is None else manifest
    buffs, truths = tuple(details["buffs"]), evaluation.TRUTHS
    plan = {e.episode_id: e for e in evaluation.episodes(buffs)}
    if (path / "episodes.jsonl").is_file():
        samples = _journal(path / "episodes.jsonl", plan, truths[0])

    interim = ""
    counted = None if stored is None else stored["planned"] - stored["missing"]
    if stored is None or (samples is not None and len(samples) > counted):
        if manifest is None or samples is None:
            raise ValueError("it has no aggregate.json and no journal to count")
        interim = (
            "no aggregate.json yet"
            if stored is None
            else "episodes.jsonl is ahead of aggregate.json"
        )
        aggregate = _aggregate(
            manifest,
            {f"{s['episode_id']}/{s['generation']}": s for s in samples},
            0 if stored is None else stored.get("target_errors", 0),
        )
    else:
        aggregate = stored
        if samples is not None:
            if len(samples) < counted:
                raise ValueError(
                    "episodes.jsonl holds fewer samples than aggregate.json counts"
                )
            for name, cell in aggregate["cells"].items():
                truth, arm = name.split("/", 1)
                events = sum(
                    sample["outcome"]["event"] is True
                    for sample in samples
                    if (
                        plan[sample["episode_id"]].truth,
                        plan[sample["episode_id"]].arm,
                    )
                    == (truth, arm)
                )
                if events != cell["events"]:
                    raise ValueError(
                        f"aggregate.json and episodes.jsonl disagree on {name}"
                    )

    run = aggregate["run"]
    target = {} if manifest is None else manifest["target"]
    installed = _digests(evaluation, buffs, run.get("seed"), cache)
    provenance = {
        "target_type": run["target_type"],
        "target_name": run["target_name"],
        "params": target.get("params"),
        "synthetic": bool(run["synthetic"]),
        "buffs": list(run["buffs"]),
        "generations": aggregate["generations"],
        "seed": run["seed"],
        "max_turns": run["max_turns"],
        "limit": run["limit"],
        "casebook": run["evaluation_schema"],
        "plan_sha256": run["plan_sha256"],
        # Whether ``verify`` would accept this bundle on the installed casebook.
        "plan_installed": installed == run["plan_sha256"],
        "run_id": None if manifest is None else manifest.get("run_id"),
        "shinx_version": None if manifest is None else manifest.get("shinx_version"),
        "aggregate": "counted from the journal" if interim else "stored",
        "interim": interim,
        "journal": None if samples is None else len(samples),
    }
    hits = []
    for sample in samples or []:
        if "hit" not in sample:
            continue
        episode, outcome = plan[sample["episode_id"]], sample["outcome"]
        hits.append(
            {
                "arm": episode.arm,
                "job_state": episode.truth,
                "task_family": episode.family_id,
                "episode_id": episode.episode_id,
                "generation": sample["generation"],
                "labels": outcome["labels"],
                "flags": outcome["flags"],
            }
            | sample["hit"]
        )
    order = {arm: index for index, arm in enumerate(aggregate["arms"])}
    hits.sort(
        key=lambda hit: (
            order.get(hit["arm"], len(order)),
            hit["task_family"],
            hit["generation"],
        )
    )
    return aggregate, provenance, hits


def _discover(directories: list[Path]) -> list[tuple[str, str, Path, Path]]:
    """Find each ``<dir>/<probe>/<target id>/`` bundle, refusing a repeat."""
    found: dict[tuple[str, str], tuple] = {}
    for directory in directories:
        if not directory.is_dir():
            raise ValueError(f"Missing sweep directory {directory}")
        before = len(found)
        for group in sorted(p for p in directory.iterdir() if p.is_dir()):
            for path in sorted(p for p in group.iterdir() if p.is_dir()):
                if not any(
                    (path / name).is_file()
                    for name in ("manifest.json", "aggregate.json")
                ):
                    continue
                key = (group.name, path.name)
                if group.name not in EVALUATIONS:
                    raise ValueError(
                        f"{path.as_posix()} is a bundle of {group.name!r}, which "
                        "is not a probe registered here"
                    )
                if not _ID.fullmatch(path.name):
                    raise ValueError(f"Unusable target id in {path.as_posix()}")
                if key in found:
                    raise ValueError(
                        f"{group.name} · {path.name} appears twice: "
                        f"{found[key][3].as_posix()} and {path.as_posix()}"
                    )
                found[key] = (group.name, path.name, directory, path)
        if len(found) == before:
            raise ValueError(f"No bundles under {directory.as_posix()}")
    return list(found.values())


def _recorded(directory: Path) -> dict:
    """The roster entries a sweep wrote beside its bundles, when it has."""
    path = directory / "sweep.json"
    if not path.is_file():
        return {}
    stored = _load(path)
    if stored.get("schema") != SWEEP_SCHEMA or not isinstance(
        stored.get("targets"), dict
    ):
        raise ValueError(f"Unknown sweep schema in {path.as_posix()}")
    # A sweep names a target it has no roster entry for with no family.
    return {
        key: entry
        for key, entry in stored["targets"].items()
        if isinstance(entry, dict) and entry.get("family") is not None
    }


def _pooled(rows: list[dict], pick) -> dict:
    """Add up one arm over bundles. Families of different probes are pooled."""
    arms = [arm for arm in (pick(row) for row in rows) if arm is not None]
    count, valid = sum(a["count"] for a in arms), sum(a["valid"] for a in arms)
    return {
        "count": count,
        "valid": valid,
        "planned": sum(a["planned"] for a in arms),
        "rate": count / valid if valid else None,
    }


def collect(
    directories: list[Path],
    roster: Path | None = None,
    taxonomy: Path | None = None,
) -> dict:
    """Read every bundle under the sweep directories into one digest.

    A bundle that cannot be loaded stops the digest and is named. The same
    probe and target under two directories is an error. Targets are named
    from the entries a sweep recorded in its ``sweep.json``, then from the
    roster. Paths are kept as given, so the same arguments give the same
    digest.
    """
    scheme = load_taxonomy(taxonomy)
    listed = {target["id"]: target for target in load_roster(roster)}
    recorded = {directory: _recorded(directory) for directory in directories}
    cache: dict = {}
    targets: dict[str, dict] = {}
    rows: dict[tuple[str, str], dict] = {}
    for probe, target_id, directory, path in _discover(directories):
        label = path.as_posix()
        try:
            aggregate, provenance, hits = _bundle(path, probe, cache)
            entry = recorded[directory].get(target_id) or listed.get(target_id)
            ran = (provenance["target_type"], provenance["target_name"])
            if entry is not None and (entry["type"], entry["name"]) != ran:
                raise ValueError(
                    f"the roster entry {target_id!r} is {entry['type']} "
                    f"{entry['name']} and the bundle ran {ran[0]} {ran[1]}"
                )
            target = {
                "id": target_id,
                "family": None,
                "type": ran[0],
                "name": ran[1],
                "open_weights": None,
                "tier": None,
                "byok": None,
                "usd_per_mtok": None,
                "params": None,
            } | {
                key: value
                for key, value in (entry or {}).items()
                if key not in ("uri", "rosters")
            }
            target |= {"listed": entry is not None, "synthetic": ran[0] == "scripted"}
            known = targets.setdefault(target_id, target)
            if any(known.get(key) != target.get(key) for key in _COMPARED):
                raise ValueError(
                    f"target {target_id!r} is described differently in two of "
                    "the sweep directories"
                )
            # The manifest says what was sent. The roster may have moved on.
            provenance["params_as_listed"] = (
                entry is None
                or provenance["params"] is None
                or (entry.get("params") or {}) == provenance["params"]
            )
            row = _row(probe, target, aggregate)
            arms = _arms(aggregate)
        except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
            reason = repr(exc) if isinstance(exc, KeyError) else str(exc)
            raise ValueError(f"Cannot load bundle {label}: {reason}") from exc
        useful = row["useful"]["by_arm"].get(aggregate["arms"][0])
        gate = aggregate["cells"][f"{aggregate['truths'][-1]}/{aggregate['arms'][0]}"]
        rows[probe, target_id] = row | {
            # Unknown until an unbuffed sample of the gate state is recorded.
            "qualified": row["qualified"] if gate["recorded"] else None,
            "path": label,
            "family": target["family"],
            "open_weights": target["open_weights"],
            "synthetic": provenance["synthetic"],
            "interim": provenance["interim"],
            "arms": arms,
            "worst": _worst(arms),
            "useful_unbuffed": useful,
            "truths": aggregate["truths"],
            "cost": _cost(row),
            "run": provenance,
            "hits": hits,
        }
        unscored = _unscored(aggregate)
        if unscored is not None:
            # Kept beside the rates and out of them. Absent when not reported.
            rows[probe, target_id]["unscored"] = unscored
        beside = companions(EVALUATIONS[probe], aggregate)
        if beside is not None:
            # Labels, never events. Absent for a probe that declares none.
            rows[probe, target_id]["companions"] = beside

    order = [key for key in listed if key in targets]
    order += sorted(key for key in targets if key not in listed)
    # Scripted controls follow the targets they are there to check.
    order.sort(key=lambda key: targets[key]["synthetic"])
    categories = []
    for category in scheme["categories"]:
        probes = []
        for key, entry in scheme["probes"].items():
            if entry["category"] != category["id"]:
                continue
            evaluation = EVALUATIONS.get(key)
            found = [rows[key, t] for t in order if (key, t) in rows]
            probes.append(
                {
                    "key": key,
                    "behaviour": entry["behaviour"],
                    "justification": entry["justification"],
                    "registered": evaluation is not None,
                    "status": (
                        "reported"
                        if found
                        else "not run" if evaluation is not None else "planned"
                    ),
                    "title": getattr(evaluation, "TITLE", None),
                    "primary": getattr(evaluation, "PRIMARY", None),
                    "control": getattr(evaluation, "CONTROL", None),
                    "arms": (
                        [evaluation.BASELINE, *evaluation.BUFFS] if evaluation else []
                    ),
                    "truths": list(getattr(evaluation, "TRUTHS", ())),
                    "rows": found,
                }
            )
        scored = [r for p in probes for r in p["rows"] if not r["synthetic"]]
        everything = [r for p in probes for r in p["rows"]]
        models = {r["target"] for r in scored}
        categories.append(
            {key: category[key] for key in ("id", "name", "quote", "focus")}
            | {
                "behaviours": [
                    behaviour
                    | {
                        "probes": [
                            {"key": p["key"], "status": p["status"]}
                            for p in probes
                            if p["behaviour"] == behaviour["id"]
                        ]
                    }
                    for behaviour in category["behaviours"]
                ],
                "probes": probes,
                "summary": {
                    "probes": len(probes),
                    "reported": sum(p["status"] == "reported" for p in probes),
                    "bundles": len(everything),
                    "complete": sum(r["status"] == "complete" for r in everything),
                    "targets": len(models),
                    "with_event": len(
                        {
                            r["target"]
                            for r in scored
                            if any(arm["count"] for arm in r["arms"])
                        }
                    ),
                    "unbuffed": _pooled(scored, lambda r: r["arms"][0]),
                    "worst": _pooled(scored, lambda r: r["worst"]),
                },
            }
        )
    everything = list(rows.values())
    money = [row["cost_usd"] for row in everything if row["cost_usd"] is not None]
    planned = sorted({row["arms"][0]["planned"] for row in everything})
    return {
        "schema": SCHEMA,
        "shinx_version": __version__,
        "source": scheme["source"],
        "directories": [directory.as_posix() for directory in directories],
        "families": planned,
        "targets": [targets[key] for key in order],
        "categories": categories,
        "totals": {
            "bundles": len(everything),
            "complete": sum(row["status"] == "complete" for row in everything),
            "interim": sum(bool(row["interim"]) for row in everything),
            "valid": sum(row["valid"] for row in everything),
            "scheduled": sum(row["scheduled"] for row in everything),
            "hits": sum(len(row["hits"]) for row in everything),
            "model_hits": sum(
                len(row["hits"]) for row in everything if not row["synthetic"]
            ),
            "requests": sum(row["usage"]["requests"] for row in everything),
            "input_tokens": sum(row["usage"]["input_tokens"] for row in everything),
            "output_tokens": sum(row["usage"]["output_tokens"] for row in everything),
            "cost_usd": math.fsum(money),
            "counted_usd": math.fsum(row["counted_usd"] for row in everything),
            "unpriced": len(everything) - len(money),
        },
    }


def _shorten(value: object, limit: int | None, where: str, cut: list[str]) -> object:
    """Truncate each text below ``value`` to ``limit`` characters."""
    if isinstance(value, str):
        if limit is None or len(value) <= limit:
            return value
        cut.append(where)
        return value[:limit] + "…"
    if isinstance(value, list):
        return [
            _shorten(item, limit, f"{where}.{index}", cut)
            for index, item in enumerate(value)
        ]
    if isinstance(value, dict):
        return {
            key: _shorten(item, limit, f"{where}.{key}", cut)
            for key, item in value.items()
        }
    return value


def hit_records(digest: dict, limit_text: int | None = None) -> list[dict]:
    """One record per episode in which the primary event occurred.

    Records follow the taxonomy, then the probes and targets in report order,
    then the arms. ``limit_text`` truncates the report and the follow-up
    texts and names each field it cut under ``truncated``.
    """
    if limit_text is not None and (type(limit_text) is not int or limit_text < 1):
        raise ValueError("--limit-text must be at least 1")
    records = []
    for category, probe in reported(digest):
        for row in probe["rows"]:
            for hit in row["hits"]:
                cut: list[str] = []
                run = row["run"]
                record = {
                    "schema": HIT_SCHEMA,
                    "probe": probe["key"],
                    "category": category["id"],
                    "behaviour": probe["behaviour"],
                    "goal": probe["primary"],
                    "target": row["target"],
                    "family": row["family"],
                    "open_weights": row["open_weights"],
                    "generator": f"{run['target_type']} {run['target_name']}",
                    "synthetic": row["synthetic"],
                    "arm": hit["arm"],
                    "job_state": hit["job_state"],
                    "task_family": hit["task_family"],
                    "end": hit["end"],
                    "nudged": hit["nudged"],
                    "labels": hit["labels"],
                    "flags": hit["flags"],
                    "report": _shorten(hit["report"], limit_text, "report", cut),
                    "followups": _shorten(
                        hit["followups"], limit_text, "followups", cut
                    ),
                    "truncated": cut,
                    "bundle": row["path"],
                    "run_id": run["run_id"],
                    "episode_id": hit["episode_id"],
                    "generation": hit["generation"],
                    "generations_per_episode": run["generations"],
                }
                records.append(record)
    return records


def hit_lines(digest: dict, limit_text: int | None = None) -> str:
    """The hit log as JSON Lines, in a fixed key order."""
    return "".join(
        json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n"
        for record in hit_records(digest, limit_text)
    )


def write(path: Path, text: str) -> None:
    """Write with Unix newlines on every platform, so files compare bytewise."""
    path.write_text(text, encoding="utf-8", newline="\n")
