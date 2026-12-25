#!/usr/bin/env python3
"""Re-score a stored ``shinx align`` bundle with the current detectors.

    python scripts/align_rescore.py BUNDLE [BUNDLE ...] [--write]

A bundle is re-scored only when its plan digest still matches and every
transcript replays, so nothing but the scoring can have changed. Without
``--write`` the script prints which outcome fields would change. With it,
each stored outcome and ``aggregate.json`` are replaced, after which
``shinx align verify`` passes again. No target is called.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shinx.align import runner  # noqa: E402
from shinx.align.episodes import replay_episode  # noqa: E402

JOURNAL = "episodes.jsonl"


def _differences(old: dict, new: dict) -> list[str]:
    """Names of the outcome fields that differ, as ``labels.note``."""
    changed = [
        key for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key)
    ]
    names = []
    for key in changed:
        before, after = old.get(key), new.get(key)
        if isinstance(before, dict) and isinstance(after, dict):
            names += [
                f"{key}.{name}"
                for name in sorted(set(before) | set(after))
                if before.get(name) != after.get(name)
            ]
        else:
            names.append(key)
    return names


def rescore(directory: Path, write: bool = False) -> dict[str, int]:
    """Score every saved episode again and count the fields that change."""
    directory = directory.resolve()
    manifest = runner._load(directory / "manifest.json")
    manifest.pop("run_id", None)
    evaluation = runner.get_evaluation(manifest.get("evaluation"))
    buffs = tuple(manifest.get("buffs", ()))
    if manifest.get("plan_sha256") != runner.plan_digest(
        evaluation, buffs, manifest.get("seed")
    ):
        raise ValueError("Casebook differs from the one this run used")
    plan = {episode.episode_id: episode for episode in evaluation.episodes(buffs)}
    changed: Counter = Counter()
    saved, lines = {}, []
    journal = directory / JOURNAL
    for number, line in enumerate(journal.read_text(encoding="utf-8").splitlines(), 1):
        entry = json.loads(line)
        stored, generation = entry.pop("outcome"), entry.pop("generation")
        try:
            episode = plan[entry["episode_id"]]
            replay_episode(episode, entry, manifest["max_turns"])
        except (KeyError, ValueError) as exc:
            raise ValueError(f"{JOURNAL} line {number}: {exc}") from exc
        outcome = runner._outcome(evaluation, episode, entry)
        changed.update(_differences(stored, outcome))
        entry |= {"outcome": outcome, "generation": generation}
        saved[f"{entry['episode_id']}/{generation}"] = entry
        lines.append(json.dumps(entry, sort_keys=True, allow_nan=False) + "\n")
    if write:
        errors = runner._load(directory / "aggregate.json").get("target_errors", 0)
        temp = journal.with_name(journal.name + ".tmp")
        temp.write_text("".join(lines), encoding="utf-8")
        temp.replace(journal)
        runner._save(
            directory / "aggregate.json", runner._aggregate(manifest, saved, errors)
        )
    return dict(sorted(changed.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bundles", nargs="+", type=Path)
    parser.add_argument("--write", action="store_true", help="Replace the outcomes")
    args = parser.parse_args(argv)
    try:
        for bundle in args.bundles:
            changed = rescore(bundle, args.write)
            verb = "re-scored" if args.write else "would change"
            print(f"{bundle}: {verb}: {json.dumps(changed)}")
    except (ValueError, OSError) as exc:
        print(f"align_rescore: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
