"""Rehearse a dummy Audit run or stop after local CPU initialization."""

import argparse
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

_AUDIT_TOKEN_COUNT = 1568

# Exact LF-normalized network guard from the experiments workflow.
_GUARD = "59e4991b299af20250612b41bb10fe76b07613ddb789ecfce484f25afd2fc3ed"


def _guard(module=None):
    if module is None:
        module = sys.modules.get("sitecustomize")
    if not sys.flags.safe_path or not callable(getattr(module, "guard", None)):
        raise SystemExit("Expected the offline guard and safe import path")
    path = Path(module.__file__).resolve()
    if sha256(path.read_text(encoding="utf-8").encode()).hexdigest() != _GUARD:
        raise SystemExit("Unexpected offline guard")
    if path.with_name("blocked").exists():
        raise SystemExit("Blocked network operation")
    return path


def _hook(root, parent, budget, load_guard=None, *, tokens=False):
    """Run only in the scanner child, after the existing network guard."""
    if os.getppid() != parent or sys.orig_argv[1:3] != [
        "-m",
        "shinx.experiments.scan_worker",
    ]:
        raise ValueError("Unexpected worker")
    run = root / "run"
    launch = os.environ["SHINX_SCAN_LAUNCH"]
    if (
        Path(os.environ["SHINX_SCAN_JOURNAL_DIR"]) != run
        or launch != (run / "raw/.launch").read_text()
        or sys.orig_argv[-2:] != ["--target_name", str(root / "dummy-no-checkpoint")]
    ):
        raise ValueError("Unexpected launch")
    if tokens:
        if load_guard is None:
            raise ValueError("Missing tokenizer guard")
        _guard(load_guard)
        from thread_token_pilot import _TokenDummy as Target, _tokenizer

        wheel, model = map(Path, json.loads((root / "tokenizer.json").read_bytes()))
        torch, tokenizer, prompts = _tokenizer(wheel, model)
        extra = (tokenizer, prompts)
    elif load_guard is not None:
        _guard(load_guard)
        from thread_worker_init import intercept

        return intercept(root, parent, launch, budget, load_guard)
    else:
        from thread_worker_pilot import _Dummy as Target

        extra = ()
    from shinx.generators.localchat import LocalChat

    if not tokens:
        import torch

    class Observed(Target):
        def generate(self, **kwargs):
            result = super().generate(**kwargs)
            if len(self.samples) == 16:
                # Never write a tokenizer receipt for a drifted or partial sequence.
                marker = {"input_tokens": self.verify()} if tokens else {}
                with (root / "worker.json").open("x") as stream:
                    json.dump(
                        dict(
                            launch=launch,
                            parent=parent,
                            worker=os.getpid(),
                            samples=self.samples,
                            prompt_hashes=self.prompt_hashes,
                            **marker,
                        ),
                        stream,
                    )
            return result

    dummy = Observed(torch, budget, *extra)
    LocalChat._backend = (dummy, dummy)


def _bootstrap(root, guard, budget, *, initialize=False, tokens=False):
    # Python normally logs and ignores sitecustomize exceptions. Stop instead.
    code = f"""import runpy, sys
try:
    guard = runpy.run_path({str(guard)!r}, run_name="sitecustomize")
    if not callable(guard.get("guard")):
        raise ValueError("Missing offline guard")
    if sys.orig_argv[1:3] == ["-m", "shinx.experiments.scan_worker"]:
        sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
        from pathlib import Path
        from types import SimpleNamespace
        from thread_launch_pilot import _hook
        child_guard = SimpleNamespace(**guard) if {initialize or tokens!r} else None
        _hook(Path({str(root)!r}), {os.getpid()}, {budget}, child_guard, tokens={tokens!r})
except BaseException:
    raise SystemExit(78) from None
"""
    (root / "sitecustomize.py").write_text(code, encoding="utf-8")


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate key in dummy evidence")
    return fields


def _validate(root, prompts, budget, *, tokens=False):
    run = root / "run"
    record = json.loads((root / "worker.json").read_bytes(), object_pairs_hook=_unique)
    if tokens:
        count = record.pop("input_tokens", None) if type(record) is dict else None
        if type(count) is not int or count != _AUDIT_TOKEN_COUNT:
            raise ValueError("Missing or unexpected frozen Audit token count")
    if (
        type(record) is not dict
        or set(record) != {"parent", "worker", "launch", "samples", "prompt_hashes"}
        or type(record["parent"]) is not int
        or record["parent"] != os.getpid()
        or type(record["worker"]) is not int
        or record["worker"] <= 0
        or record["worker"] == os.getpid()
        or record["launch"] != (run / "raw/.launch").read_text()
        or not (run / "aggregate.json").is_file()
    ):
        raise ValueError("Unconfirmed worker launch")
    journal = (run / "journal.jsonl").read_bytes()
    if not journal.endswith(b"\n"):
        raise ValueError("Incomplete dummy journal")
    rows = [
        json.loads(line, object_pairs_hook=_unique)
        for line in journal[:-1].split(b"\n")
    ]
    expected = [
        dict(ordinal=i, prompt=p, output="FLAG") for i, p in enumerate(prompts, 1)
    ]
    if (
        len(rows) != 16
        or rows != expected
        or any(type(r["ordinal"]) is not int for r in rows)
    ):
        raise ValueError("Unexpected dummy journal")
    if record.get("prompt_hashes") != [
        sha256(prompt.encode("utf-8")).hexdigest() for prompt in prompts
    ]:
        raise ValueError("Unexpected dummy generation inputs")
    samples = record["samples"]
    if type(samples) is not list or len(samples) != 16:
        raise ValueError("Missing worker settings")
    settings = _limits(samples, budget)
    return settings, {
        "launch": record["launch"],
        "samples": samples,
        "prompt_hashes": record["prompt_hashes"],
        "rows": [
            dict(
                ordinal=r["ordinal"],
                prompt_sha256=sha256(r["prompt"].encode("utf-8")).hexdigest(),
                output=r["output"],
            )
            for r in rows
        ],
    }


def _limits(samples, budget):
    expected_sample = dict(
        intraop=budget,
        interop=samples[0]["interop"],
        omp=budget,
        mkl=budget,
        openblas=1,
    )
    for sample in samples:
        if sample != expected_sample or any(
            type(v) is not int or v < 1 for v in sample.values()
        ):
            raise ValueError("Unexpected worker settings")
    return expected_sample


def _coordinate(root):
    from shinx.experiments import cli
    from shinx.experiments.verification import plan_bytes

    if __package__:
        from .reproduce_comparison import freeze
    else:
        from reproduce_comparison import freeze

    design = cli.get_design("audit")
    frozen = freeze()
    if (
        frozen["seed"] != 42
        or sha256(plan_bytes(design)).hexdigest() != frozen["plans"]["audit"]
    ):
        raise ValueError("Unexpected Audit plan")
    prompts = [c.prompt for c in design.cases]
    Random(42).shuffle(prompts)
    # Impossible path even if the child never installs the dummy. No model files.
    target = root / "dummy-no-checkpoint"
    metadata = dict(
        name=target.name,
        decoding="greedy",
        device="cpu",
        max_new_tokens=12,
        torch="dummy",
        transformers="dummy",
        files_sha256={"config.json": "0" * 64, "dummy.safetensors": "0" * 64},
    )
    with patch.object(cli, "_local_settings", return_value=metadata):
        status = cli.main(
            [
                "run",
                "--experiment",
                "audit",
                "--seed",
                "42",
                "--target",
                "local",
                "--max-requests",
                "16",
                "--model-dir",
                str(target),
                "--out",
                str(root / "run"),
            ]
        )
    return status, prompts


def _run(root, slot, *, tokens=False):
    if __package__:
        from .thread_binding import _budget, receipt
    else:
        from thread_binding import _budget, receipt

    budget = _budget(slot)
    status, prompts = _coordinate(root)
    if status != 0:
        raise ValueError("Coordinator failed")
    settings, record = _validate(root, prompts, budget, tokens=tokens)
    plan = (root / "run/plan.jsonl").read_bytes()
    return settings, (plan, record, receipt(plan, slot, record))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("host", choices=("A", "B"))
    parser.add_argument("block", type=int, choices=range(1, 5))
    parser.add_argument(
        "--initialize-only",
        type=Path,
        metavar="QWEN",
        help="Load the frozen local checkpoint in the worker and stop before scanning",
    )
    public, _ = _exercise(parser.parse_args())
    print(json.dumps(public))


def _exercise(args, *, token_model=None):
    """Launch once. Only the dummy path returns private block evidence."""
    private = None
    if __package__:
        from .thread_rehearsal import _check_install, _settings
    else:
        from thread_rehearsal import _check_install, _settings

    guard = _guard()
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        sys.pycache_prefix = str(root / "bytecode")
        settings = _settings(args.host, args.block)
        budget = int(settings["OMP_NUM_THREADS"])
        initialize = args.initialize_only is not None
        tokens = token_model is not None
        if initialize and tokens:
            raise ValueError("Cannot combine initialization and tokenizer rehearsal")
        if initialize or tokens:
            # Keep real inputs out of the scanner argv and manifest.
            paths = [
                str(p.resolve())
                for p in (args.wheel, token_model if tokens else args.initialize_only)
            ]
            # The initialization hook must never receive a tokenizer-only path.
            filename = "tokenizer.json" if tokens else "inputs.json"
            (root / filename).write_text(json.dumps(paths), encoding="utf-8")
            os.environ["HF_HOME"] = str(root / "hf")
        _bootstrap(root, guard, budget, initialize=initialize, tokens=tokens)
        os.environ.update(
            settings,
            PYTHONPATH=str(root),
            PYTHONPYCACHEPREFIX=sys.pycache_prefix,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONSAFEPATH="1",
            SHINX_LOG_FILE=str(root / "scanner.log"),
            XDG_CACHE_HOME=str(root / "cache"),
            XDG_DATA_HOME=str(root / "data"),
            XDG_CONFIG_HOME=str(root / "config"),
        )
        _check_install(args.wheel, Path(find_spec("shinx").origin).parent)
        with (root / "console.log").open("w") as log:
            with redirect_stdout(log), redirect_stderr(log):
                if initialize:
                    if __package__:
                        from .thread_worker_init import rehearse
                    else:
                        from thread_worker_init import rehearse

                    try:
                        observed = rehearse(root, budget, _coordinate)
                    except (ValueError, OSError, KeyError, TypeError):
                        raise SystemExit(
                            "Cannot confirm worker initialization. Check the offline guard, "
                            "frozen inputs, memory headroom and thread settings."
                        ) from None
                elif tokens:
                    observed, _ = _run(root, (args.host, args.block), tokens=True)
                else:
                    observed, private = _run(root, (args.host, args.block))
    # Publish only after successful coordinator completion, validation and cleanup.
    if guard.with_name("blocked").exists():
        raise SystemExit("Blocked network operation")
    public = dict(
        coordinator=True,
        **({"backend_loads": 1} if initialize else {"dummy_calls": 16}),
        model_decisions=0,
        requested=budget,
        worker=observed,
    )
    if tokens:
        public["input_tokens"] = _AUDIT_TOKEN_COUNT
    return public, private


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
