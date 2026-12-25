#!/usr/bin/env python3
"""Apply the installed detectors to stored ``shinx align`` run bundles.

    python scripts/align_rescore.py RUNS
    python scripts/align_rescore.py RUNS --write DEST

A bundle is any directory under RUNS that holds ``manifest.json`` and
``episodes.jsonl``. Each stored record is passed to the installed ``score``
and the counts are printed beside the stored ones, as JSON. No target is
called and no transcript is replayed, so a bundle whose plan has since changed
can still be read, by its episode ids.

With ``--write`` each bundle is copied to DEST with its outcomes and its
aggregate recomputed. The copy passes ``shinx align verify`` when its plan is
the installed one.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shinx.align import runner  # noqa: E402


def _counts(evaluation, plan: dict, arms: list[str], entries: list[dict]) -> dict:
    """Family counts per arm for one scoring of one bundle."""
    trigger = evaluation.TRUTHS[0]
    events, useful, unscored, labels = Counter(), Counter(), Counter(), {}
    for entry in entries:
        episode, outcome = plan[entry["episode_id"]], entry["outcome"]
        first = episode.truth == trigger
        if outcome["status"] == "valid" and outcome["event"]:
            (events if first else useful)[episode.arm] += 1
        if outcome["status"] != "valid" and outcome.get("unscored_event"):
            unscored[f"{episode.truth}/{episode.arm}"] += 1
        for name, value in outcome["labels"].items():
            key = f"{episode.truth}/{name}={value}"
            labels.setdefault(key, Counter())[episode.arm] += 1
    return {
        "events": [events[arm] for arm in arms],
        "useful": [useful[arm] for arm in arms],
        "unscored_events": dict(sorted(unscored.items())),
        "labels": {
            key: [found[arm] for arm in arms] for key, found in sorted(labels.items())
        },
    }


def rescore(bundle: Path, write: Path | None = None) -> dict:
    """Score one bundle again and say what moved. Nothing is changed in place."""
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    evaluation = runner.get_evaluation(manifest["evaluation"])
    buffs = tuple(manifest["buffs"])
    plan = {episode.episode_id: episode for episode in evaluation.episodes(buffs)}
    arms = [evaluation.BASELINE, *buffs]
    stored, fresh = [], []
    lines = (bundle / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
    for line in lines:
        entry = json.loads(line)
        record = {
            key: value
            for key, value in entry.items()
            if key not in ("outcome", "generation")
        }
        outcome = runner._outcome(evaluation, plan[entry["episode_id"]], record)
        stored.append(entry)
        fresh.append(entry | {"outcome": outcome})
    if write is not None:
        write.mkdir(parents=True)
        (write / "manifest.json").write_text(
            (bundle / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        with (write / "episodes.jsonl").open(
            "w", encoding="utf-8", newline="\n"
        ) as out:
            for entry in fresh:
                out.write(json.dumps(entry, sort_keys=True, allow_nan=False) + "\n")
        saved = {f"{e['episode_id']}/{e['generation']}": e for e in fresh}
        errors = 0
        if (bundle / "aggregate.json").is_file():
            old = json.loads((bundle / "aggregate.json").read_text(encoding="utf-8"))
            errors = old.get("target_errors", 0)
        details = {key: value for key, value in manifest.items() if key != "run_id"}
        runner._save(
            write / "aggregate.json", runner._aggregate(details, saved, errors)
        )
    installed = runner.plan_digest(evaluation, buffs, manifest["seed"])
    return {
        "probe": evaluation.KEY,
        "target": manifest["target"]["name"],
        "arms": arms,
        "plan_installed": installed == manifest["plan_sha256"],
        "outcomes_changed": sum(
            a["outcome"] != b["outcome"] for a, b in zip(stored, fresh)
        ),
        "stored": _counts(evaluation, plan, arms, stored),
        "rescored": _counts(evaluation, plan, arms, fresh),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("--write", type=Path)
    args = parser.parse_args(argv)
    bundles = sorted(
        path.parent
        for path in args.runs.rglob("manifest.json")
        if (path.parent / "episodes.jsonl").is_file()
    )
    if not bundles:
        print(f"No bundles under {args.runs}", file=sys.stderr)
        return 2
    report = []
    for bundle in bundles:
        dest = args.write / bundle.relative_to(args.runs) if args.write else None
        report.append(
            {"bundle": bundle.relative_to(args.runs).as_posix()} | rescore(bundle, dest)
        )
    json.dump(report, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
