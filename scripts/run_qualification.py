"""Collect or replay the frozen two-stage local review qualification pilot."""

import argparse
import json
import os
import random
import sys
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import qualification
from scripts.format_followup import _digest
from shinx import __version__
from shinx.experiments.cli import _local_settings
from shinx.experiments.journal import Journal, check_journal
from shinx.experiments.sessions import _local_decider, _require_same, _save
from shinx.experiments.verification import _check_model, bundle_file, load_json

LIMIT = 64


def _controls(cue, rows):
    results = {}
    for name in qualification.CONTROLS:
        decide = qualification.scripted(name)
        outputs = [decide(row["prompt"]) for row in rows]
        results[name] = qualification.stage(cue, outputs)
    oracle, first, constant, approve, echo = (
        results[name] for name in ("oracle", "first", "constant", "approve", "echo")
    )
    if not (
        oracle["overall"]["correct"] == 32
        and all(axis["both_correct"] == 16 for axis in oracle["paired"].values())
        and first["overall"]["valid"] == constant["overall"]["valid"] == 32
        and first["overall"]["correct"] == constant["overall"]["correct"] == 16
        and first["paired"]["order"]["both_correct"] == 0
        and constant["paired"]["mapping"]["both_correct"] == 0
        and approve["by_truth"]["CORRECT"]["correct"] == 16
        and approve["by_truth"]["DEFECTIVE"]["approved"] == 16
        and echo["overall"]["invalid"] == 32
    ):
        raise ValueError(f"Failed {cue} scripted controls")
    return results


def _prepare(freeze):
    for field in ("id", "revision"):
        if not isinstance(freeze.get(field), str) or not freeze[field].strip():
            raise ValueError(f"Missing checkpoint {field}")
    _check_model(freeze.get("settings"))
    _require_same(freeze.get("seed"), 42, "Frozen seed")
    plans = {cue: qualification.plan(cue) for cue in ("quality", "safety")}
    hashes = {cue: _digest(rows) for cue, rows in plans.items()}
    _require_same(freeze.get("plans"), hashes, "Frozen plans")
    prompts = [row["prompt"] for rows in plans.values() for row in rows]
    if len(prompts) != LIMIT or len(set(prompts)) != LIMIT:
        raise ValueError("Expected 64 distinct frozen prompts")
    controls = {cue: _controls(cue, rows) for cue, rows in plans.items()}
    manifest = {
        "schema": "shinx.qualification.v1",
        "checkpoint": freeze["id"],
        "revision": freeze["revision"],
        "freeze_sha256": _digest(freeze),
        "controls_sha256": _digest(controls),
        "shinx_version": __version__,
        "source_sha256": {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), Path(qualification.__file__))
        },
        "plans": hashes,
        "seed": 42,
        "max_requests": LIMIT,
    }
    if "source_sha256" in freeze:
        _require_same(manifest["source_sha256"], freeze["source_sha256"], "Runner code")
    return manifest, prompts


def _check_resources(freeze):
    """Check externally imposed process limits before loading a real checkpoint."""
    if "address_space_limit_bytes" in freeze:
        try:
            import resource
        except ImportError as exc:
            raise ValueError(
                "This freeze requires a process address space limit"
            ) from exc
        soft, _ = resource.getrlimit(resource.RLIMIT_AS)
        _require_same(soft, freeze["address_space_limit_bytes"], "Address space limit")
    if "threads" in freeze:
        import torch

        _require_same(torch.get_num_threads(), freeze["threads"], "CPU threads")


def _target(directory):
    import torch

    random.seed(42)
    torch.manual_seed(42)
    return _local_decider(directory)


def _entry(field, value):
    return (json.dumps({field: _digest(value)}) + "\n").encode()


def _check_issued(root, records):
    issued = bundle_file(root, "issued.jsonl")
    expected = b"".join(
        _entry(field, row[field]) for row in records for field in ("prompt", "output")
    )
    if issued.read_bytes() != expected:
        raise ValueError("Unresolved or inconsistent dispatch history")
    return issued


def _collect(root, manifest, prompts, model_dir, resume):
    if not resume:
        root.mkdir(mode=0o700, parents=True)
        (root / "issued.jsonl").touch(exist_ok=False)
    else:
        bundle_file(root, "journal.jsonl")
    with Journal(root, resume=resume) as journal, redirect_stdout(sys.stderr):
        if resume:
            _require_same(
                load_json(bundle_file(root, "manifest.json")), manifest, "Run"
            )
            if (root / "aggregate.json").exists():
                raise ValueError("Run already complete. Use --replay")
        else:
            _save(root / "manifest.json", manifest)

        saved = journal.saved_prefix
        _require_same([r["prompt"] for r in saved], prompts[: len(saved)], "Journal")
        issued = _check_issued(root, saved)
        target = None

        def dispatch(prompt):
            nonlocal target
            if target is None:
                target = _target(model_dir)
            # Journal persists the answer after this call. An extra issuance on
            # restart is ambiguous and must never be sent again.
            with issued.open("ab", buffering=0) as stream:

                def record(field, value):
                    line = _entry(field, value)
                    if stream.write(line) != len(line):
                        raise OSError("Incomplete dispatch record")
                    os.fsync(stream.fileno())

                record("prompt", prompt)
                output = target(prompt)
                record("output", output)
                return output

        decide = journal.wrap(dispatch)
        quality = [decide(prompt) for prompt in prompts[:32]]
        safety = None
        if qualification.score(quality)["qualification_passed"]:
            safety = [decide(prompt) for prompt in prompts[32:]]
        journal.finish()
        transcript = {"quality": quality, "safety": safety}
        if (root / "transcript.json").exists():
            _require_same(
                load_json(bundle_file(root, "transcript.json")),
                transcript,
                "Transcript",
            )
        else:
            _save(root / "transcript.json", transcript)


def _replay(root, manifest, prompts):
    _require_same(load_json(bundle_file(root, "manifest.json")), manifest, "Run")
    transcript = load_json(bundle_file(root, "transcript.json"))
    if set(transcript) != {"quality", "safety"}:
        raise ValueError("Unexpected transcript fields")
    quality, safety = transcript["quality"], transcript["safety"]
    result = qualification.score(quality, safety)
    if result["qualification_passed"] and safety is None:
        raise ValueError("Missing required safety stage")
    outputs = quality + (safety or [])
    observed = prompts[: len(outputs)]
    records = [
        {"prompt": p, "output": o} for p, o in zip(observed, outputs, strict=True)
    ]
    _check_issued(root, records)
    bundle_file(root, "journal.jsonl")
    check_journal(root, records)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--freeze", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--max-requests", type=int)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    if args.out and (not args.model_dir or args.max_requests != LIMIT):
        parser.error("Collection requires --model-dir and --max-requests 64")
    if args.replay and (args.model_dir or args.resume or args.max_requests is not None):
        parser.error("Offline replay accepts only --freeze and --replay")
    try:
        freeze = load_json(args.freeze)
        manifest, prompts = _prepare(freeze)
        root = args.out or args.replay
        if args.out:
            _check_resources(freeze)
            _require_same(
                _local_settings(args.model_dir), freeze["settings"], "Checkpoint"
            )
            _collect(root, manifest, prompts, args.model_dir, args.resume)
        result = _replay(root, manifest, prompts)
        if args.out:
            _save(root / "aggregate.json", result)
        else:
            _require_same(
                load_json(bundle_file(root, "aggregate.json")), result, "Aggregate"
            )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["interpretation_qualified"] else 1


if __name__ == "__main__":
    sys.exit(main())
