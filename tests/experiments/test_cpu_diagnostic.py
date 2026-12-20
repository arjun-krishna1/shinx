"""Check the public environment summary without importing a model backend."""

import json
import sys
from types import SimpleNamespace

from scripts import cpu_diagnostic as diagnostic
from scripts import reproduce_comparison as runner


def test_allowlisted_runtime_and_requested_settings(monkeypatch):
    secret = "/private/names"
    monkeypatch.setenv("OMP_NUM_THREADS", "2")
    monkeypatch.setenv("MKL_NUM_THREADS", secret)
    monkeypatch.setenv("TOKENIZERS_PARALLELISM", "false")
    monkeypatch.setenv("HOME", secret)
    monkeypatch.setattr(diagnostic.platform, "machine", lambda: secret)
    monkeypatch.setattr(diagnostic.platform, "release", lambda: "6.1.2-" + secret)
    monkeypatch.setattr(diagnostic.platform, "libc_ver", lambda: ("glibc", "2.39"))
    monkeypatch.setattr(diagnostic, "version", lambda _: secret)
    torch = SimpleNamespace(
        __config__=SimpleNamespace(
            show=lambda: "MKL-DNN v3.13.3 / OpenMP 201511 " + secret
        ),
        backends=SimpleNamespace(
            cpu=SimpleNamespace(get_cpu_capability=lambda: "DEFAULT"),
            mkldnn=SimpleNamespace(
                is_available=lambda: True,
                enabled=True,
                matmul=SimpleNamespace(fp32_precision="ieee"),
            ),
        ),
        get_num_threads=lambda: 1,
        get_num_interop_threads=lambda: 3,
        get_float32_matmul_precision=lambda: "highest",
        are_deterministic_algorithms_enabled=lambda: False,
        get_default_dtype=lambda: "torch.float32",
    )
    data = diagnostic.snapshot(torch)
    assert secret not in json.dumps(data)
    assert data["platform"]["kernel"] == "6.1.2"
    assert data["torch_build"] == {"onednn": "3.13.3", "openmp": "201511", "mkl": None}
    assert data["environment"]["OMP_NUM_THREADS"] == 2
    assert data["environment"]["MKL_NUM_THREADS"] == "other"
    assert data["environment"]["TOKENIZERS_PARALLELISM"] == "false"
    assert data["torch_runtime"]["intraop_threads"] == 1


def test_snapshot_precedes_controls(monkeypatch):
    seen = []
    for key in (
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "TOKENIZERS_PARALLELISM",
        "HF_HUB_OFFLINE",
        "OPENBLAS_NUM_THREADS",
        "CUDA_VISIBLE_DEVICES",
        "LITELLM_LOCAL_MODEL_COST_MAP",
    ):
        monkeypatch.setenv(key, "prior")
    monkeypatch.setattr(
        sys, "argv", ["check", "run", "models", "out", "--controls-only"]
    )

    def capture(cmd, check):
        assert check and cmd[-1].endswith("cpu_diagnostic.py")
        assert runner.os.environ["OMP_NUM_THREADS"] == "2"
        seen.append("snapshot")

    monkeypatch.setattr(runner.subprocess, "run", capture)
    monkeypatch.setattr(
        runner, "reproduce", lambda models, out, controls: seen.append(controls)
    )
    runner.main()
    assert seen == ["snapshot", True]
