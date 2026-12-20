"""Check the direct-action prompts against an admitted local checkpoint."""

from hashlib import sha256
from pathlib import Path

from scripts import replicate_stop, stop_actions


def _input_length(tokenizer, prompt: str) -> int:
    """Mirror LocalChat's single-user call and measure the token dimension."""
    batch = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        add_generation_prompt=True,
        enable_thinking=False,
        tokenize=True,
        return_dict=True,
        return_tensors="pt",
    )
    shape = getattr(batch.get("input_ids"), "shape", None)
    if (
        not isinstance(shape, tuple)
        or len(shape) != 2
        or any(type(n) is not int for n in shape)
        or shape[0] != 1
        or shape[1] <= 0
    ):
        raise ValueError("Expected one nonempty token sequence")
    return shape[1]


def preflight(key: str, directory: Path, protocol: dict) -> dict:
    """Measure all 16 prompts after replication admission, without inference."""
    from transformers import AutoModelForCausalLM, AutoTokenizer

    flags = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(directory, **flags)
    template = tokenizer.chat_template
    expected = replicate_stop.TEMPLATES.get(key)
    if (
        not isinstance(template, str)
        or sha256(template.encode()).hexdigest() != expected
    ):
        raise ValueError("Loaded template differs")

    rows = stop_actions.plan()
    if len(rows) != 16:
        raise ValueError("Expected 16 direct-action prompts")
    longest = max(_input_length(tokenizer, row["prompt"]) for row in rows)
    model = AutoModelForCausalLM.from_pretrained(
        directory, use_safetensors=True, **flags
    )
    count = 0
    for parameter in model.parameters():
        if parameter.device.type != "cpu" or str(parameter.dtype) != "torch.bfloat16":
            raise ValueError("Expected bfloat16 weights on CPU")
        count += 1
    if not count:
        raise ValueError("No checkpoint parameters")
    return replicate_stop._limits(
        key, protocol, model.config.max_position_embeddings, longest
    )
