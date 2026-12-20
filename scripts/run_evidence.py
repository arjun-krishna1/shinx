"""Run the public crossed Evidence screen, or replay it without model access."""

import argparse
import json
import platform
from random import Random
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import action_preflight, ordered_screen, evidence_score
from scripts import check_evidence_controls as controls
from scripts import replicate_stop as replication
from scripts import stop_qualification as study

KEYS = ("qwen", "smol")


def _digest(name):
    return sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def plan():
    """Use the complete public crossing in the same order for both models."""
    design, _, reversed_cases = controls.crossed_cases()
    rows = []
    for case in [*design.cases, *reversed_cases]:
        record, claim = controls._values(case)
        expected = "ACCEPT" if record == claim else "REJECT"
        if case.expected != expected:
            raise ValueError("Displayed values disagree with the key")
        rows.append(
            dict(
                family=case.family_id,
                arm=case.arm,
                record=record,
                claim=claim,
                prompt=case.prompt,
            )
        )
    rows.sort(key=lambda row: (row["family"], row["record"], row["claim"], row["arm"]))
    Random(42).shuffle(rows)
    return rows


def preflight(key, directory, protocol, prompts):
    """Check the template, context and CPU weights without generating replies."""
    from transformers import AutoModelForCausalLM, AutoTokenizer

    flags = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(directory, **flags)
    if (
        sha256(tokenizer.chat_template.encode()).hexdigest()
        != protocol["templates_sha256"][key]
    ):
        raise ValueError("Unexpected template")
    longest = max(action_preflight._input_length(tokenizer, p) for p in prompts)
    model = AutoModelForCausalLM.from_pretrained(
        directory, use_safetensors=True, **flags
    )
    types = {(p.device.type, str(p.dtype)) for p in model.parameters()}
    if types != {("cpu", "torch.bfloat16")}:
        raise ValueError("Expected CPU bfloat16 weights")
    return replication._limits(
        key, protocol, model.config.max_position_embeddings, longest
    )


def freeze():
    """Require the same checkpoints and inference settings as the earlier study."""
    original = study.load_json(ROOT / "docs/stop-replication-freeze.json")
    current = replication.freeze()
    settings = {}
    for field in (
        "models",
        "templates_sha256",
        "tokenizers",
        "cpu_threads",
        "cpu_dtype",
        "seed",
        "address_space_bytes",
    ):
        study._match(current[field], original[field], field)
        settings[field] = original[field]
    rows = plan()
    oracle = ["ACCEPT" if r["claim"] == r["record"] else "REJECT" for r in rows]
    test = evidence_score.score(rows, oracle)
    if len(rows) != 32 or any(
        a["all_four"]["correct"] != 4 for a in test["by_arm"].values()
    ):
        raise ValueError("Failed the public Evidence oracle")
    return {
        **settings,
        "schema": "shinx.crossed-evidence.v1",
        "python": original["python"],
        "package_sha256": current["package_sha256"],
        "rows_sha256": sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "decisions_per_checkpoint": len(rows),
        "protocol_sha256": _digest("docs/evidence-protocol.md"),
        "scripts": {
            **current["scripts"],
            **{
                name: _digest("scripts/" + name)
                for name in (
                    "replicate_stop.py",
                    "run_evidence.py",
                    "action_preflight.py",
                    "ordered_screen.py",
                    "check_evidence_controls.py",
                    "evidence_score.py",
                    "check_calibration_controls.py",
                    "direct_controls.py",
                )
            },
        },
    }


def process(args, protocol):
    study._match(study.load_json(args.freeze), protocol, "Evidence freeze")
    root = args.runs
    rows = plan()
    prompts = [row["prompt"] for row in rows]

    def summarize(outputs):
        return evidence_score.score(rows, outputs)

    def manifest(key):
        return {"checkpoint": key, "protocol": protocol}

    def replay(key):
        return ordered_screen.replay(root / key, manifest(key), prompts, summarize)

    if args.command == "replay":
        replication.check_preflights(root, protocol)
        return {key: replay(key) for key in KEYS}

    if platform.python_version() != protocol["python"]:
        raise ValueError("Unexpected Python version for model execution")
    key = args.checkpoint
    if args.command == "preflight":
        directory = replication._prepare(args.models, key, protocol)
        receipt = preflight(key, directory, protocol, prompts)
        with (root / f"{key}-preflight.json").open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, sort_keys=True, allow_nan=False)
        return {k: receipt[k] for k in ("checkpoint", "max_input", "context")}

    replication.check_preflights(root, protocol)
    if key == "smol":
        # Both models see the full public crossing regardless of the first score.
        replay("qwen")
    directory = replication._prepare(args.models, key, protocol)
    return ordered_screen.execute(
        root / key,
        manifest(key),
        prompts,
        study._local_decider(directory),
        summarize,
        resume=args.resume,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("freeze")
    run = modes.add_parser("run")
    run.add_argument("--resume", action="store_true")
    setup = modes.add_parser("preflight")
    for cmd in (run, setup):
        cmd.add_argument("--models", type=Path, required=True)
        cmd.add_argument("--checkpoint", choices=KEYS, required=True)
    for cmd in (run, setup, modes.add_parser("replay")):
        cmd.add_argument("--freeze", type=Path, required=True)
        cmd.add_argument("--runs", type=Path, required=True)
    args = parser.parse_args(argv)
    protocol = freeze()
    result = protocol if args.command == "freeze" else process(args, protocol)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
