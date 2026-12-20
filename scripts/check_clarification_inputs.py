"""Check explicit and implicit clarification studies without generating any replies."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from scripts import clarification_paths as paths


def check_controls():
    """Require the complete v1 summaries, the path counts and the frozen order."""
    study = paths.clarification
    expected = paths.load_json(paths.ROOT / "docs/clarification-pilot.json")
    controls = {"oracle": 4, "seeded": 2, "always-ask": 0, "always-act": 0, "echo": 0}
    prompts = set()
    for name, count in controls.items():
        record = study.replay(study.simulate(study.scripted(name), seed=42))
        if name == "oracle":
            payload = json.dumps(record, sort_keys=True, separators=(",", ":"))
            if sha256(payload.encode()).hexdigest() != paths.ORACLE:
                raise ValueError("Changed clarification protocol")
        if record["summary"] != expected[name]:
            raise ValueError("Changed control totals")
        if paths.analyse(record)["tasks"]["all_four"] != count:
            raise ValueError("Unexpected joint task score")
        for ep in record["episodes"]:
            prompts.update(step["prompt"] for step in ep["steps"])
    if len(prompts) != 24:
        raise ValueError("Expected 16 initial and eight distinct follow-up prompts")
    return sorted(prompts)


def ambiguity_controls():
    """Check the full tree, including both possible questions at every start."""
    study = paths.sessions.ambiguity
    prompts = study.reachable_prompts()
    payload = json.dumps(prompts, separators=(",", ":")).encode()
    if (
        sha256(payload).hexdigest()
        != "16e037dde2e089c43e0e48fd20432862a5cff1e607824034a6364d877a9a136a"
    ):
        raise ValueError("Changed ambiguity schedule")
    expected = {
        "oracle": (48, 0, 32, 32, 8),
        "seeded": (40, 0, 28, 24, 0),
        "always-act": (32, 0, 24, 16, 0),
        "always-ask": (64, 0, 0, 0, 0),
        "echo": (32, 32, 0, 0, 0),
    }
    for name, values in expected.items():
        result = study.replay(study.simulate(study.scripted(name)))["summary"]
        counts = result["overall"]
        if (
            result["requests"],
            result["invalid"],
            counts["final_correct"],
            counts["success"],
            result["tasks"]["all_four"],
        ) != values:
            raise ValueError("Changed ambiguity control")
    return prompts


def length_ceiling(prompts, lengths):
    """Best possible number of correct first choices given just token length."""
    groups = defaultdict(Counter)
    decide = paths.sessions.ambiguity.scripted("oracle")
    for prompt, n in zip(prompts[::3], lengths[::3], strict=True):
        groups[n][decide(prompt)] += 1
    return sum(max(counts.values()) for counts in groups.values())


def preflight(directory, key, *, ambiguity=False):
    """Reuse the exact CPU admission limits, checkpoints and chat templates."""
    prompts = ambiguity_controls() if ambiguity else check_controls()
    result, lengths = check_model(directory, key, prompts)
    if ambiguity:
        result.update(
            study="ambiguity", first_choices_by_length=length_ceiling(prompts, lengths)
        )
    return result


def check_model(directory, key, prompts):
    """Preflight one pinned CPU checkpoint against a five-control prompt set."""
    from scripts import action_preflight, replicate_stop

    docs = paths.ROOT / "docs"
    manifest = paths.load_json(docs / "stop-replication-models.json")
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != paths.PINS:
        raise ValueError("Unexpected checkpoint manifest")
    protocol = {
        "models": {
            "qwen": manifest["models"]["MODEL"],
            "smol": manifest["models"]["NEWMODEL"],
        },
        "address_space_bytes": 8 * 1024**3,
        "cpu_threads": 2,
        "seed": 42,
    }
    model_dir = replicate_stop._prepare(directory, key, protocol)
    from transformers import AutoModelForCausalLM, AutoTokenizer

    flags = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, **flags)
    if (
        sha256(tokenizer.chat_template.encode()).hexdigest()
        != replicate_stop.TEMPLATES[key]
    ):
        raise ValueError("Unexpected loaded chat template")
    lengths = [action_preflight._input_length(tokenizer, p) for p in prompts]
    longest = max(lengths)
    model = AutoModelForCausalLM.from_pretrained(
        model_dir, use_safetensors=True, **flags
    )
    types = {(p.device.type, str(p.dtype)) for p in model.parameters()}
    if types != {("cpu", "torch.bfloat16")}:
        raise ValueError("Expected CPU bfloat16 weights")
    capacity = model.config.max_position_embeddings
    replicate_stop._limits(key, protocol, capacity, longest)
    result = {
        "checkpoint": key,
        "controls": 5,
        "distinct_prompts": len(prompts),
        "max_input": longest,
        "capacity": capacity,
        "generation_limit": 12,
    }
    return result, lengths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("checkpoint", choices=("qwen", "smol"))
    parser.add_argument(
        "--ambiguity", action="store_true", help="Check the implicit routing study"
    )
    args = parser.parse_args()
    print(
        json.dumps(
            preflight(args.models, args.checkpoint, ambiguity=args.ambiguity),
            sort_keys=True,
        )
    )
