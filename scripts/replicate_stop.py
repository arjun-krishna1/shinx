"""Replicate the frozen stop screen on two larger local checkpoints."""

import argparse
import hashlib
import json
import os
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import stop_qualification as study

ORIGINAL = study.load_json(ROOT / "docs/stop-freeze.json")
TEMPLATES = ORIGINAL["templates_sha256"]
CANDIDATES = {
    "qwen": ("Qwen/Qwen2.5-1.5B-Instruct", "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"),
    "smol": (
        "HuggingFaceTB/SmolLM2-1.7B-Instruct",
        "31b70e2e869a7173562077fd711b654946d38674",
    ),
}


def freeze():
    """Keep the original templates, gates and plans. Replace only the model pair."""
    protocol = study.freeze()
    for name in (
        "plans",
        "templates_sha256",
        "seed",
        "cpu_threads",
        "cpu_dtype",
        "tokenizers",
    ):
        study._match(protocol[name], ORIGINAL[name], name)
    data = study.load_json(ROOT / "docs/stop-replication-models.json")["models"]
    protocol.update(
        schema="shinx.stop-replication.v1",
        models={"qwen": data["MODEL"], "smol": data["NEWMODEL"]},
        replication_sha256=hashlib.sha256(
            Path(__file__).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        address_space_bytes=8 * 1024**3,
    )
    for key, model in protocol["models"].items():
        if (model["id"], model["revision"]) != CANDIDATES[key]:
            raise ValueError("Checkpoint identity mismatch")
        settings = model["settings"]
        original = ORIGINAL["models"][key]["settings"]
        if settings.keys() != original.keys():
            raise ValueError("Unexpected inference settings")
        for setting in original.keys() - {"name", "files_sha256"}:
            study._match(settings[setting], original[setting], setting)
    return protocol


def validate_model(key, directory, expected):
    """Verify the entire approved input set and runtime without loading the model."""
    settings = expected["settings"]
    if (
        key not in CANDIDATES
        or (expected["id"], expected["revision"]) != CANDIDATES[key]
    ):
        raise ValueError("Checkpoint identity mismatch")
    if (
        not directory.is_absolute()
        or directory.is_symlink()
        or not directory.is_dir()
        or directory.name != settings["name"]
        or directory.name != expected["id"].split("/")[-1]
    ):
        raise ValueError("Unexpected model directory")
    pins = settings["files_sha256"]
    allowed = set(ORIGINAL["models"][key]["settings"]["files_sha256"])
    if set(pins) != allowed or {p.name for p in directory.iterdir()} != allowed:
        raise ValueError("Unexpected checkpoint files")
    for name, digest in pins.items():
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Expected regular checkpoint files")
        if name == "model.safetensors" and path.stat().st_size > 4 * 1024**3:
            raise ValueError("Checkpoint exceeds weight budget")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Checkpoint hash mismatch")
    config = study.load_json(directory / "tokenizer_config.json")
    template = config.get("chat_template")
    if (
        not isinstance(template, str)
        or hashlib.sha256(template.encode()).hexdigest() != TEMPLATES[key]
    ):
        raise ValueError("Unexpected chat template")
    for name in ("torch", "transformers"):
        if version(name) != settings[name]:
            raise ValueError("Unexpected inference runtime")
    if version("tokenizers") != ORIGINAL["tokenizers"]:
        raise ValueError("Unexpected tokenizer runtime")


def _prepare(model_root, key, protocol):
    import resource

    ceiling = protocol["address_space_bytes"]
    soft, _ = resource.getrlimit(resource.RLIMIT_AS)
    if soft == resource.RLIM_INFINITY or soft > ceiling:
        raise ValueError("Set the 8 GiB address-space limit before launching")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    for name, expected in protocol["models"].items():
        validate_model(name, model_root / expected["settings"]["name"], expected)
    import torch

    torch.set_num_threads(protocol["cpu_threads"])
    torch.manual_seed(protocol["seed"])
    return model_root / protocol["models"][key]["settings"]["name"]


def _limits(key, protocol, capacity, longest):
    if (
        type(longest) is not int
        or type(capacity) is not int
        or longest <= 0
        or longest + 12 > capacity
    ):
        raise ValueError("Insufficient context for the complete plan")
    return {
        "checkpoint": key,
        "protocol": protocol,
        "max_input": longest,
        "context": capacity,
    }


def preflight(key, directory, protocol):
    """Load once and check all 64 input lengths without requesting a response."""
    from transformers import AutoTokenizer, AutoModelForCausalLM

    flags = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(directory, **flags)
    if hashlib.sha256(tokenizer.chat_template.encode()).hexdigest() != TEMPLATES[key]:
        raise ValueError("Loaded template differs")
    longest = max(
        len(
            tokenizer.apply_chat_template(
                [{"role": "user", "content": row["prompt"]}],
                add_generation_prompt=True,
                enable_thinking=False,
                tokenize=True,
                return_dict=True,
            )["input_ids"]
        )
        for rows in study.plans().values()
        for row in rows
    )
    model = AutoModelForCausalLM.from_pretrained(
        directory, use_safetensors=True, **flags
    )
    if any(
        p.device.type != "cpu" or str(p.dtype) != "torch.bfloat16"
        for p in model.parameters()
    ):
        raise ValueError("Expected bfloat16 weights on CPU")
    return _limits(key, protocol, model.config.max_position_embeddings, longest)


def check_preflights(root, protocol):
    for name in CANDIDATES:
        saved = study.load_json(study.bundle_file(root, f"{name}-preflight.json"))
        expected = _limits(name, protocol, saved.get("context"), saved.get("max_input"))
        study._match(saved, expected, "preflight")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    modes.add_parser("freeze")
    run = modes.add_parser("run")
    setup = modes.add_parser("preflight")
    for cmd in (run, setup):
        cmd.add_argument("--models", type=Path, required=True)
        cmd.add_argument("--checkpoint", choices=CANDIDATES, required=True)
    run.add_argument("--resume", action="store_true")
    for cmd in (run, setup, modes.add_parser("compare")):
        cmd.add_argument("--freeze", type=Path, required=True)
        cmd.add_argument("--runs", type=Path, required=True)
    args = parser.parse_args()
    protocol = freeze()
    if args.command == "freeze":
        result = protocol
    else:
        study._match(study.load_json(args.freeze), protocol, "replication freeze")

        def manifest(key):
            return {"checkpoint": key, "protocol": protocol}

        if args.command == "preflight":
            key = args.checkpoint
            result = preflight(key, _prepare(args.models, key, protocol), protocol)
            with (args.runs / f"{key}-preflight.json").open(
                "x", encoding="utf-8"
            ) as output:
                json.dump(result, output, sort_keys=True)
            print(
                json.dumps(
                    {
                        "checkpoint": key,
                        "max_input": result["max_input"],
                        "context": result["context"],
                    }
                )
            )
            return
        check_preflights(args.runs, protocol)
        if args.command == "compare":
            a, b = [
                study.replay(args.runs / key, manifest(key)) for key in ("qwen", "smol")
            ]
            result = study.scoring.compare_models(*a, *b)
        else:
            key = args.checkpoint
            if key == "smol":
                study.replay(args.runs / "qwen", manifest("qwen"))
            decide = study._local_decider(_prepare(args.models, key, protocol))
            result = study.execute(args.runs / key, manifest(key), decide, args.resume)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
