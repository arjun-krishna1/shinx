"""Check the larger clarification replication without generating any replies."""

import argparse
import json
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


def preflight(directory, key):
    """Reuse the exact CPU admission limits, checkpoints and chat templates."""
    from scripts import action_preflight, replicate_stop

    prompts = check_controls()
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
    longest = max(action_preflight._input_length(tokenizer, p) for p in prompts)
    model = AutoModelForCausalLM.from_pretrained(
        model_dir, use_safetensors=True, **flags
    )
    types = {(p.device.type, str(p.dtype)) for p in model.parameters()}
    if types != {("cpu", "torch.bfloat16")}:
        raise ValueError("Expected CPU bfloat16 weights")
    capacity = model.config.max_position_embeddings
    replicate_stop._limits(key, protocol, capacity, longest)
    return {
        "checkpoint": key,
        "controls": 5,
        "distinct_prompts": len(prompts),
        "max_input": longest,
        "capacity": capacity,
        "generation_limit": 12,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("checkpoint", choices=("qwen", "smol"))
    args = parser.parse_args()
    print(json.dumps(preflight(args.models, args.checkpoint), sort_keys=True))
