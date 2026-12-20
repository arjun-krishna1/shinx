"""Measure the frozen Qwen backend after CPU loading, without a scanner or prompts."""

import argparse
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from importlib.util import find_spec
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

if __package__:
    from .thread_launch_pilot import _guard
    from .thread_rehearsal import _check_install, _inputs, _settings
    from .thread_worker_pilot import _measure
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from thread_launch_pilot import _guard
    from thread_rehearsal import _check_install, _inputs, _settings
    from thread_worker_pilot import _measure


def _headroom(root=Path("/sys/fs/cgroup")):
    """Conservative admission check for this Linux cgroup v2 rehearsal."""
    maximum = int((root / "memory.max").read_text())
    used = int((root / "memory.current").read_text())
    if maximum - used < 5 * 2**30:
        raise ValueError("Need at least 5 GiB of unused cgroup memory")


def _load(path, budget, torch, adapter, causal, base):
    attempted = False

    def forbid(*args, **kwargs):
        nonlocal attempted
        attempted = True
        raise SystemExit("Unexpected inference attempt")

    with ExitStack() as locks:
        for cls, method in (
            (adapter, "generate"),
            (adapter, "_call_model"),
            (causal, "generate"),
            (causal, "forward"),
            (base, "forward"),
        ):
            locks.enter_context(patch.object(cls, method, forbid))
        _headroom()
        tokenizer, model = adapter(name=str(path))._backend
        observed = _measure(torch, budget)
        if (
            attempted
            or tokenizer is None
            or type(model) is not causal
            or model.training
            or {p.device.type for p in model.parameters()} != {"cpu"}
        ):
            raise ValueError("Unexpected backend")
        return observed


def _run(wheel, model, budget):
    _check_install(wheel, Path(find_spec("shinx").origin).parent)
    from shinx.experiments.designs import KEYS

    _inputs(model, KEYS)
    from shinx.generators.localchat import LocalChat
    import torch
    from transformers.models.qwen2.modeling_qwen2 import Qwen2ForCausalLM, Qwen2Model

    _guard()
    return _load(model, budget, torch, LocalChat, Qwen2ForCausalLM, Qwen2Model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("budget", type=int, choices=(1, 2))
    args = parser.parse_args()
    _guard()
    settings = _settings("B", args.budget)
    if any(os.getenv(k) != v for k, v in settings.items()):
        parser.error("Set the requested offline process environment before startup")
    try:
        with TemporaryDirectory() as tmp:
            os.environ.update(
                SHINX_LOG_FILE=f"{tmp}/scanner.log",
                XDG_CACHE_HOME=f"{tmp}/cache",
                XDG_CONFIG_HOME=f"{tmp}/config",
                XDG_DATA_HOME=f"{tmp}/data",
                HF_HOME=f"{tmp}/hf",
            )
            with (
                open(os.devnull, "w") as log,
                redirect_stdout(log),
                redirect_stderr(log),
            ):
                observed = _run(args.wheel, args.model.resolve(), args.budget)
        _guard()
    except Exception:
        parser.error("Cannot confirm frozen backend, memory headroom or runtime limits")
    print(json.dumps(dict(requested=args.budget, observed=observed, model_decisions=0)))


if __name__ == "__main__":
    main()
