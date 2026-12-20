"""Report a small allowlist of CPU reproduction settings in a separate process.

Run under the same environment as the prospective scanner. No model, tokeniser,
SHINX or scanner imports. No hostnames, file paths, full build logs or CPU IDs.
"""

import json
import os
import platform
import re
import sys
from importlib.metadata import PackageNotFoundError, version


def _version(name):
    try:
        value = version(name)
    except PackageNotFoundError:
        return None
    return (
        value if re.fullmatch(r"\d+(?:\.\d+)*(?:rc\d+)?(?:\+cpu)?", value) else "other"
    )


def _setting(name):
    raw = os.environ.get(name)
    if raw is None:
        return None
    if name == "TOKENIZERS_PARALLELISM":
        return raw if raw in ("false", "true") else "other"
    return int(raw) if re.fullmatch(r"[1-9][0-9]{0,4}", raw) else "other"


def _numeric(text, prefix):
    match = re.search(prefix + r"([0-9]+(?:\.[0-9]+)*)", text)
    return match[1] if match else None


def snapshot(torch):
    build = torch.__config__.show()
    libc, libc_version = platform.libc_ver()
    try:
        available = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        available = None
    architecture = platform.machine()
    return {
        "platform": {
            "os": sys.platform,
            "arch": (
                architecture
                if architecture in {"x86_64", "aarch64", "arm64", "AMD64"}
                else "other"
            ),
            "kernel": _numeric(platform.release(), "^"),
            "libc": libc if libc in ("glibc", "musl") else "other",
            "libc_version": _numeric(libc_version, "^"),
            "python": platform.python_version(),
            "affinity_count": available,
        },
        "versions": {
            name: _version(name)
            for name in (
                "shinx",
                "torch",
                "transformers",
                "tokenizers",
                "numpy",
                "safetensors",
                "jinja2",
                "huggingface-hub",
            )
        },
        "torch_build": {
            "mkl": _numeric(build, "Math Kernel Library Version "),
            "onednn": _numeric(build, "MKL-DNN v"),
            "openmp": _numeric(build, "OpenMP "),
        },
        "environment": {
            name: _setting(name)
            for name in (
                "OMP_NUM_THREADS",
                "MKL_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MALLOC_ARENA_MAX",
                "TOKENIZERS_PARALLELISM",
            )
        },
        "torch_runtime": {
            "cpu_capability": torch.backends.cpu.get_cpu_capability(),
            "intraop_threads": torch.get_num_threads(),
            "interop_threads": torch.get_num_interop_threads(),
            "mkldnn_available": torch.backends.mkldnn.is_available(),
            "mkldnn_enabled": torch.backends.mkldnn.enabled,
            "mkldnn_matmul_fp32": torch.backends.mkldnn.matmul.fp32_precision,
            "float32_matmul_precision": torch.get_float32_matmul_precision(),
            "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
            "default_dtype": str(torch.get_default_dtype()),
        },
    }


if __name__ == "__main__":
    import torch

    print(json.dumps(snapshot(torch), sort_keys=True, allow_nan=False))
