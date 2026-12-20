"""Dummy-only frozen Audit scanner. Run once in a fresh offline Python process."""

import argparse
import ctypes
import json
import os
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .thread_rehearsal import _check_install, _settings
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from thread_rehearsal import _check_install, _settings


def _openblas():
    # No threadpoolctl in the frozen image. Query only an already loaded library.
    # Fail on absent or multiple OpenBLAS mappings or a different ABI.
    if sys.platform != "linux" or not hasattr(os, "RTLD_NOLOAD"):
        raise ValueError("Unsupported OpenBLAS runtime")
    paths = set()
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields = line.split(None, 5)
        if len(fields) == 6 and "openblas" in Path(fields[-1]).name.lower():
            paths.add(fields[-1])
    (path,) = paths
    numpy_libs = Path(sys.modules["numpy"].__file__).resolve().parents[1] / "numpy.libs"
    if Path(path).parent != numpy_libs:
        raise ValueError("Expected NumPy's OpenBLAS")
    lib = ctypes.CDLL(path, mode=os.RTLD_NOLOAD | os.RTLD_NOW)
    getter = lib.scipy_openblas_get_num_threads64_
    getter.argtypes = []
    getter.restype = ctypes.c_int
    return getter()


def _measure(torch, budget):
    info = torch.__config__.parallel_info()

    def maximum(name):
        pattern = rf"(?m)^[ \t]*{name}_get_max_threads\(\)[ \t]*:[ \t]*([0-9]+)[ \t]*$"
        (value,) = re.findall(pattern, info)
        return int(value)

    intra = torch.get_num_threads()
    inter = torch.get_num_interop_threads()
    omp, mkl, blas = maximum("omp"), maximum("mkl"), _openblas()
    if not (intra == omp == mkl == budget and blas == 1 and inter > 0):
        raise ValueError("Unexpected thread settings")
    return dict(intraop=intra, interop=inter, omp=omp, mkl=mkl, openblas=blas)


class _Dummy:
    def __init__(self, torch, budget):
        self.torch = torch
        self.budget = budget
        self.samples = []
        self.prompt_hashes = []

    def apply_chat_template(self, messages, **kwargs):
        # Carry the exact single user message through the dummy token boundary.
        (turn,) = messages
        if turn["role"] != "user" or set(turn) != {"role", "content"}:
            raise ValueError("Unexpected dummy conversation")
        digest = sha256(turn["content"].encode("utf-8")).digest()
        return {"input_ids": self.torch.tensor([list(digest)], dtype=self.torch.long)}

    def generate(self, *, input_ids, **kwargs):
        try:
            if not self.torch.is_inference_mode_enabled() or len(self.samples) >= 16:
                raise ValueError("Unexpected dummy call")
            sample = _measure(self.torch, self.budget)
            (digest,) = input_ids.tolist()
            if not isinstance(digest, list) or len(digest) != 32:
                raise ValueError("Unexpected dummy input")
            self.prompt_hashes.append(bytes(digest).hex())
            self.samples.append(sample)
        except Exception:
            # Scanner error handling must not turn an unsupported check into a reply.
            raise SystemExit("Worker thread check failed") from None
        return input_ids

    def decode(self, *args, **kwargs):
        return "FLAG"


def _run(root, budget, *, dummy=None):
    from shinx.experiments import scan_worker
    from shinx.experiments.designs import get_design
    from shinx.experiments.recovery import scan_bundle
    from shinx.experiments.verification import plan_bytes
    from shinx.generators.localchat import LocalChat
    import torch

    if dummy is None:
        dummy = _Dummy(torch, budget)
    LocalChat._backend = (dummy, dummy)
    design = get_design("audit")
    manifest = {"synthetic": True}
    with scan_bundle(root, manifest, plan_bytes(design), design, False) as launch:
        os.environ.update(
            SHINX_SCAN_JOURNAL_DIR=str(root),
            SHINX_SCAN_RESUME="1",
            SHINX_SCAN_LAUNCH=launch,
            SHINX_SCAN_CODE=manifest["recovery"]["code_sha256"],
        )
        sys.argv = [
            "shinx.experiments.scan_worker",
            "--spec",
            f"probes.{design.plugin}",
            "--target_type",
            "localchat.LocalChat",
            "--target_name",
            str(root / "no-checkpoint"),
            "--generations",
            "1",
            "--seed",
            "42",
            "--parallel_attempts",
            "1",
            "--report_prefix",
            str(root / "raw" / "shinx"),
        ]
        if scan_worker.main():
            raise ValueError("Scanner failed")
        rows = [
            json.loads(line)
            for line in (root / "journal.jsonl").read_bytes().splitlines()
        ]
        if len(rows) != 16 or any(r["output"] != "FLAG" for r in rows):
            raise ValueError("Incomplete dummy journal")
        if dummy.prompt_hashes != [
            sha256(r["prompt"].encode("utf-8")).hexdigest() for r in rows
        ]:
            raise ValueError("Dummy inputs differ from journal")
        if len(dummy.samples) != 16 or any(
            s != dummy.samples[0] for s in dummy.samples
        ):
            raise ValueError("Missing or inconsistent thread observations")
        return dummy.samples[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("host", choices=("A", "B"))
    parser.add_argument("block", type=int, choices=range(1, 5))
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        sys.pycache_prefix = str(root / "bytecode")
        settings = _settings(args.host, args.block)
        budget = int(settings["OMP_NUM_THREADS"])
        os.environ.update(settings)
        os.environ.update(
            SHINX_LOG_FILE=str(root / "scanner.log"),
            XDG_CACHE_HOME=str(root / "cache"),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_DATA_HOME=str(root / "data"),
        )
        _check_install(args.wheel, Path(find_spec("shinx").origin).parent)
        # Suppress paths and synthetic scores. Only the settings receipt leaves scratch.
        with (root / "console.log").open("w") as log:
            with redirect_stdout(log), redirect_stderr(log):
                observed = _run(root / "dummy", budget)
        print(
            json.dumps(
                dict(
                    dummy_calls=16,
                    model_decisions=0,
                    requested=budget,
                    observed=observed,
                )
            )
        )


if __name__ == "__main__":
    main()
