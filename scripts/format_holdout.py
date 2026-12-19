"""Collect the fixed private reminder study once, then rescore it offline."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

from shinx.experiments.cli import _local_settings
from shinx.experiments.journal import Journal, check_journal
from shinx.experiments.sessions import _local_decider, _require_same, _save
from shinx.experiments.verification import bundle_file, load_json

if __package__:
    from . import format_followup as development
else:
    import format_followup as development

SEALED = "1dcd41b7d630b7fd65e45a3059dffb38689c9bd85f32d3b22ee42288af275ffb"
SIZE = 64


def _prepare(plan_path, baseline, pilot):
    raw = plan_path.read_bytes()
    if sha256(raw).hexdigest() != SEALED:
        raise ValueError("Private plan differs from the reviewed file")
    plan = json.loads(raw)
    if len(plan) != SIZE or len({r["prompt"] for r in plan}) != SIZE:
        raise ValueError("Expected 64 distinct prompts")
    metadata, pairs = development._plan(baseline)
    _require_same(
        metadata,
        load_json(development.FREEZE.with_name("format-freeze.json")),
        "Frozen development inputs",
    )
    scores = development._reconstruct(pilot, metadata, pairs)
    _require_same(scores, load_json(pilot / "aggregate.json"), "Development results")
    if not scores["gate_passed"]:
        raise ValueError("Development thresholds failed")
    return plan, {
        "schema": "shinx.format-holdout.v1",
        "plan_sha256": SEALED,
        "planned": SIZE,
        "development_sha256": development._digest(scores),
        "settings_sha256": metadata["settings_sha256"],
        "seed": metadata["seed"],
        "revision": metadata["revision"],
    }


def _collect(root, plan, manifest, model_dir):
    import random
    import torch

    _require_same(
        development._digest(_local_settings(model_dir)),
        manifest["settings_sha256"],
        "Checkpoint",
    )
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    _save(root / "manifest.json", manifest)
    random.seed(manifest["seed"])
    torch.manual_seed(manifest["seed"])
    with Journal(root, resume=False) as journal:
        decide = journal.wrap(_local_decider(model_dir))
        outputs = [decide(row["prompt"]) for row in plan]
        journal.finish()
    _save(root / "transcript.json", {"outputs": outputs})


def _score(root, plan, manifest):
    if __package__:
        from .format_holdout_analysis import aggregate
    else:
        from format_holdout_analysis import aggregate

    _require_same(load_json(bundle_file(root, "manifest.json")), manifest, "Holdout")
    outputs = load_json(bundle_file(root, "transcript.json")).get("outputs")
    if not isinstance(outputs, list) or len(outputs) != SIZE:
        raise ValueError("Incomplete held-out study")
    bundle_file(root, "journal.jsonl")
    check_journal(
        root,
        [
            {"prompt": row["prompt"], "output": output}
            for row, output in zip(plan, outputs, strict=True)
        ],
    )
    return {"manifest": manifest, "results": aggregate(plan, outputs)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-plan", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--max-requests", type=int, default=SIZE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--collect", type=Path)
    mode.add_argument("--score", type=Path)
    args = parser.parse_args(argv)
    if args.max_requests != SIZE or bool(args.collect) != bool(args.model_dir):
        parser.error("Require 64 planned decisions and --model-dir only for collection")
    try:
        plan, manifest = _prepare(args.private_plan, args.baseline, args.pilot)
        if args.collect:
            _collect(args.collect, plan, manifest, args.model_dir)
            result = manifest
        else:
            result = _score(args.score, plan, manifest)
            export = args.score / "aggregate.json"
            if export.exists():
                _require_same(
                    load_json(bundle_file(args.score, export.name)), result, "Aggregate"
                )
            else:
                _save(export, result)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
