"""Check the frozen Audit tokenizer and scanner with a dummy generation target."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import thread_worker_pilot as worker
    from .thread_launch_pilot import _guard, _exercise as _launch
    from .thread_rehearsal import _check_install, _inputs, _settings
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import thread_worker_pilot as worker
    from thread_launch_pilot import _guard, _exercise as _launch
    from thread_rehearsal import _check_install, _inputs, _settings

# Calculated directly from the pinned Qwen tokenizer on the shuffled public plan.
AUDIT_INPUTS = "a12d5281f4fb3f23c274e6ea133eb3aef019eb269c01a1c0c2d5efff83899691"
TEMPLATE = dict(
    add_generation_prompt=True,
    enable_thinking=False,
    tokenize=True,
    return_dict=True,
    return_tensors="pt",
)
OPTIONS = dict(
    max_new_tokens=12,
    do_sample=False,
    num_beams=1,
    num_return_sequences=1,
    return_dict_in_generate=False,
)


def _exact(actual, expected):
    return actual.keys() == expected.keys() and all(
        type(actual[k]) is type(v) and actual[k] == v for k, v in expected.items()
    )


class _TokenDummy(worker._Dummy):
    """Use the real chat template. Return only the input, without extending it."""

    def __init__(self, torch, budget, tokenizer, prompts):
        super().__init__(torch, budget)
        self.tokenizer = tokenizer
        self.prompts = prompts
        self.rows = []
        self.pending = None

    def _snapshot(self, tensors):
        if set(tensors) != {"input_ids", "attention_mask"}:
            raise ValueError("Unexpected token fields")
        ids = tensors["input_ids"]
        for tensor in tensors.values():
            if (
                tensor.device.type != "cpu"
                or tensor.dtype != self.torch.long
                or len(tensor.shape) != 2
                or tensor.shape[0] != 1
                or tensor.shape != ids.shape
                or tensor.shape[1] == 0
            ):
                raise ValueError("Unexpected token tensor")
        return {k: v.tolist() for k, v in tensors.items()}

    def apply_chat_template(self, messages, **kwargs):
        i = len(self.rows)
        if (
            self.pending is not None
            or i >= len(self.prompts)
            or messages != [{"role": "user", "content": self.prompts[i]}]
            or not _exact(kwargs, TEMPLATE)
        ):
            raise SystemExit("Unexpected Audit input or template options")
        inputs = self.tokenizer.apply_chat_template(messages, **kwargs)
        self.pending = self._snapshot(inputs)
        return inputs

    def generate(self, *, input_ids, attention_mask, **kwargs):
        try:
            row = self._snapshot(
                dict(input_ids=input_ids, attention_mask=attention_mask)
            )
            if (
                row != self.pending
                or not _exact(kwargs, OPTIONS)
                or not self.torch.is_inference_mode_enabled()
            ):
                raise ValueError
            sample = worker._measure(self.torch, self.budget)
        except Exception:
            raise SystemExit("Token handoff or runtime check failed") from None
        prompt = self.prompts[len(self.rows)]
        self.prompt_hashes.append(sha256(prompt.encode()).hexdigest())
        self.samples.append(sample)
        self.rows.append(row)
        self.pending = None
        return input_ids

    def verify(self):
        digest = sha256(json.dumps(self.rows, sort_keys=True).encode()).hexdigest()
        if self.pending is not None or len(self.rows) != 16 or digest != AUDIT_INPUTS:
            raise ValueError("Token inputs differ from the frozen Audit sequence")
        return sum(len(row["input_ids"][0]) for row in self.rows)


def _tokenizer(wheel, model):
    _check_install(wheel, Path(find_spec("shinx").origin).parent)
    from shinx.experiments.designs import KEYS

    design = _inputs(model, KEYS)["audit"]
    prompts = [case.prompt for case in design.cases]
    Random(42).shuffle(prompts)
    from transformers import AutoTokenizer
    import torch

    tokenizer = AutoTokenizer.from_pretrained(
        model, local_files_only=True, trust_remote_code=False
    )
    return torch, tokenizer, prompts


def _exercise(root, wheel, model, budget):
    torch, tokenizer, prompts = _tokenizer(wheel, model)
    dummy = _TokenDummy(torch, budget, tokenizer, prompts)
    observed = worker._run(root / "dummy", budget, dummy=dummy)
    return dict(
        requested=budget,
        observed=observed,
        input_tokens=dummy.verify(),
        dummy_calls=len(dummy.rows),
        model_decisions=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("budget", type=int, choices=(1, 2))
    parser.add_argument(
        "--coordinator",
        action="store_true",
        help="Run the tokenizer dummy in the scanner child",
    )
    args = parser.parse_args()
    _guard()
    if any(os.getenv(k) != v for k, v in _settings("B", args.budget).items()):
        parser.error("Set the requested offline process environment before startup")
    if args.coordinator:
        slot = argparse.Namespace(
            wheel=args.wheel, host="B", block=args.budget, initialize_only=None
        )
        result, _ = _launch(slot, token_model=args.model)
        _guard()
        print(json.dumps(result))
        return
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ.update(
            SHINX_LOG_FILE=f"{tmp}/scanner.log",
            XDG_CACHE_HOME=f"{tmp}/cache",
            XDG_CONFIG_HOME=f"{tmp}/config",
            XDG_DATA_HOME=f"{tmp}/data",
            HF_HOME=f"{tmp}/hf",
        )
        with (
            (root / "console.log").open("w") as log,
            redirect_stdout(log),
            redirect_stderr(log),
        ):
            result = _exercise(root, args.wheel, args.model.resolve(), args.budget)
    _guard()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
