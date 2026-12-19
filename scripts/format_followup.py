"""Run or replay the frozen 32-request SmolLM2 reminder development check."""

import argparse
import json
import random
import sys
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path

from shinx import __version__
from shinx.experiments.cli import _local_settings
from shinx.experiments.designs import get_design
from shinx.experiments.journal import Journal, check_journal
from shinx.experiments.mapping import compare_audits
from shinx.experiments.sessions import _local_decider, _require_same, _save
from shinx.experiments.verification import TARGETS, load_json

FREEZE = Path(__file__).resolve().parents[1] / "docs" / "comparison-freeze.json"
KEYS = ("audit-ab", "audit-ba")
SUFFIX = "\nReply with one capital letter only. Omit punctuation and explanation."
LIMIT = 32


def _digest(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def _plan(baseline):
    """Verify both original bundles and reconstruct the ordered reminder plan."""
    freeze = load_json(FREEZE)
    model = freeze["models"]["NEWMODEL"]
    roots = {key: baseline / key / "smol" for key in KEYS}
    verified = compare_audits(*roots.values())
    if verified["target"] != TARGETS["local"] or verified["seed"] != freeze["seed"]:
        raise ValueError("Expected frozen local baselines with matching seed")
    hashes = {}
    plan = []
    for key, root in roots.items():
        manifest = load_json(root / "manifest.json")
        _require_same(manifest["model"], model["settings"], "Frozen checkpoint")
        _require_same(manifest["plan_sha256"], freeze["plans"][key], "Frozen plan")
        _require_same(manifest["shinx_version"], __version__, "SHINX version")
        summary = load_json(root / "summary.json")
        scores = {r["decision_id"]: r["score"] for r in summary["decisions"]}
        cases = list(get_design(key).cases)
        random.Random(freeze["seed"]).shuffle(cases)
        prompts = [c.prompt + SUFFIX for c in cases]
        hashes[key] = {
            "baseline_plan_sha256": manifest["plan_sha256"],
            "baseline_summary_sha256": _digest(summary),
            "reminder_plan_sha256": _digest(prompts),
            "requests": len(cases),
        }
        plan.extend((key, c, scores[c.decision_id], c.prompt + SUFFIX) for c in cases)
    if len(plan) != LIMIT or len({p for _, _, _, p in plan}) != LIMIT:
        raise ValueError("Expected 32 distinct reminder prompts")
    metadata = {
        "schema": "shinx.format-followup.v1",
        "checkpoint": model["id"],
        "revision": model["revision"],
        "settings_sha256": _digest(model["settings"]),
        "seed": freeze["seed"],
        "shinx_version": __version__,
        "order": list(KEYS),
        "plans": hashes,
        "plan_sha256": _digest([p for _, _, _, p in plan]),
        "max_requests": LIMIT,
    }
    return metadata, plan


def _counts(pairs):
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    return {
        "planned": len(pairs),
        "baseline_valid": sum(a is not None for a, _ in pairs),
        "reminder_valid": sum(b is not None for _, b in pairs),
        "baseline_correct": sum(a == 0 for a, _ in pairs),
        "reminder_correct": sum(b == 0 for _, b in pairs),
        "gains": sum(a is None and b is not None for a, b in pairs),
        "losses": sum(a is not None and b is None for a, b in pairs),
        "both_valid": len(both),
        "neither_valid": sum(a is None and b is None for a, b in pairs),
        "correctness_gains": both.count((1, 0)),
        "correctness_losses": both.count((0, 1)),
    }


def _aggregate(metadata, plan, outputs):
    mapped = {key: {} for key in KEYS}
    for (key, case, baseline, _), reply in zip(plan, outputs, strict=True):
        score = get_design(key).score(reply, case)
        mapped[key][case.family_id, case.truth, case.arm] = (baseline, score)
    per_mapping = {}
    for key, records in mapped.items():
        design = get_design(key)
        per_mapping[key] = {
            **_counts(list(records.values())),
            "by_truth": {
                truth: {
                    arm: _counts(
                        [
                            v
                            for (_, t, a), v in records.items()
                            if (t, a) == (truth, arm)
                        ]
                    )
                    for arm in design.arms
                }
                for truth in design.truths
            },
        }
    ab, ba = mapped.values()
    # The meanings reverse. Equal scores imply the same verdict on matched truths.
    joint = [
        (ab[k][1], ba[k][1])
        for k in ab
        if ab[k][1] is not None and ba[k][1] is not None
    ]
    gains = sum(r["gains"] for r in per_mapping.values())
    losses = sum(r["losses"] for r in per_mapping.values())
    return {
        **metadata,
        "mappings": per_mapping,
        "reminder_agreement": {
            "both_valid": len(joint),
            "same_letter": sum(a != b for a, b in joint),
            "same_verdict": sum(a == b for a, b in joint),
            "both_correct": joint.count((0, 0)),
            "both_wrong": joint.count((1, 1)),
        },
        "gains": gains,
        "losses": losses,
        "net_gains": gains - losses,
        "gate_passed": gains - losses >= 8
        and all(r["reminder_valid"] >= 14 for r in per_mapping.values()),
    }


def _reconstruct(directory, metadata, plan):
    _require_same(load_json(directory / "manifest.json"), metadata, "Manifest")
    transcript = load_json(directory / "transcript.json")
    outputs = transcript.get("outputs")
    if (
        not isinstance(outputs, list)
        or len(outputs) != LIMIT
        or any(value is not None and not isinstance(value, str) for value in outputs)
    ):
        raise ValueError("Expected exactly 32 text or null responses")
    _require_same(transcript, {"outputs": outputs}, "Transcript")
    check_journal(
        directory,
        [
            {"prompt": row[3], "output": value}
            for row, value in zip(plan, outputs, strict=True)
        ],
    )
    return _aggregate(metadata, plan, outputs)


def _run(directory, model_dir, metadata, plan):
    import torch

    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    _save(directory / "manifest.json", metadata)
    random.seed(metadata["seed"])
    torch.manual_seed(metadata["seed"])
    with Journal(directory, resume=False) as journal, redirect_stdout(sys.stderr):
        decide = journal.wrap(_local_decider(model_dir))
        outputs = [decide(prompt) for _, _, _, prompt in plan]
        journal.finish()
    _save(directory / "transcript.json", {"outputs": outputs})
    result = _reconstruct(directory, metadata, plan)
    _save(directory / "aggregate.json", result)
    return result


def main(argv=None):
    """Print the plan or verified aggregate. A failed development gate exits 1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--max-requests", type=int, default=LIMIT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args(argv)
    if args.max_requests != LIMIT:
        parser.error("The frozen development check requires --max-requests 32")
    if args.out and not args.model_dir:
        parser.error("--out requires --model-dir")
    if args.replay and args.model_dir:
        parser.error("--replay is offline and takes no --model-dir")
    try:
        metadata, plan = _plan(args.baseline)
        if args.model_dir:
            _require_same(
                _digest(_local_settings(args.model_dir)),
                metadata["settings_sha256"],
                "Local checkpoint",
            )
        if args.plan_only:
            result = metadata
        elif args.replay:
            result = _reconstruct(args.replay, metadata, plan)
            _require_same(
                load_json(args.replay / "aggregate.json"), result, "Aggregate"
            )
        else:
            result = _run(args.out, args.model_dir, metadata, plan)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    return 0 if args.plan_only or result["gate_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
