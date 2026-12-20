"""No model or native libraries needed for dummy scanner boundary tests."""

from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts import thread_worker_pilot as pilot


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setattr(pilot, "_openblas", lambda: 1)
    return SimpleNamespace(
        __config__=SimpleNamespace(
            parallel_info=lambda: "\tomp_get_max_threads() : 2\n\tmkl_get_max_threads() : 2\n"
        ),
        get_num_threads=lambda: 2,
        get_num_interop_threads=lambda: 5,
        is_inference_mode_enabled=lambda: True,
        long=int,
        tensor=lambda rows, dtype: SimpleNamespace(tolist=lambda: rows),
    )


def test_every_call_checks_current_limits(runtime):
    worker = pilot._Dummy(runtime, 2)
    token = worker.apply_chat_template([{"role": "user", "content": "x"}])["input_ids"]
    assert worker.generate(input_ids=token) is token
    assert worker.prompt_hashes == [sha256(b"x").hexdigest()]
    assert worker.samples == [dict(intraop=2, interop=5, omp=2, mkl=2, openblas=1)]
    runtime.get_num_threads = lambda: 1
    with pytest.raises(SystemExit):
        worker.generate(input_ids=token)
    assert len(worker.samples) == 1


def test_identity_comes_from_generate_input(runtime):
    worker = pilot._Dummy(runtime, 2)
    first, second = [
        worker.apply_chat_template([{"role": "user", "content": text}])
        for text in ("α", "α ")
    ]
    worker.generate(**second)
    worker.generate(**first)
    assert worker.prompt_hashes == [
        sha256(text.encode()).hexdigest() for text in ("α ", "α")
    ]


@pytest.mark.parametrize(
    "issue", ["missing", "duplicate", "omp", "mkl", "blas", "unsupported"]
)
def test_reject_missing_ambiguous_or_unexpected_limits(runtime, issue, monkeypatch):
    info = runtime.__config__.parallel_info()
    if issue == "missing":
        info = "OMP_NUM_THREADS=2\nMKL_NUM_THREADS=2"
    elif issue == "duplicate":
        info *= 2
    elif issue in ("omp", "mkl"):
        info = info.replace(
            issue + "_get_max_threads() : 2", issue + "_get_max_threads() : 1"
        )
    elif issue == "blas":
        monkeypatch.setattr(pilot, "_openblas", lambda: 2)
    else:

        def unsupported():
            raise OSError("unsupported")

        monkeypatch.setattr(pilot, "_openblas", unsupported)
    runtime.__config__.parallel_info = lambda: info
    worker = pilot._Dummy(runtime, 2)
    with pytest.raises(SystemExit):
        worker.generate(input_ids=None)
    assert worker.samples == []


@pytest.mark.parametrize("mappings", [0, 1, 2])
def test_only_query_one_already_loaded_numpy_library(monkeypatch, mappings):
    monkeypatch.setattr(pilot.sys, "platform", "linux")
    monkeypatch.setattr(pilot.os, "RTLD_NOLOAD", 4, raising=False)
    monkeypatch.setattr(pilot.os, "RTLD_NOW", 2, raising=False)
    numpy = SimpleNamespace(__file__="/lib/python/numpy/__init__.py")
    monkeypatch.setitem(pilot.sys.modules, "numpy", numpy)
    directory = pilot.Path(numpy.__file__).resolve().parents[1] / "numpy.libs"
    paths = (directory / f"openblas{i}.so" for i in range(mappings))
    maps = "".join(f"a b c d e {path}\n" for path in paths)
    monkeypatch.setattr(pilot.Path, "read_text", lambda _: maps)

    def loaded(path, mode):
        assert path == str(directory / "openblas0.so")
        assert mode == 6
        return SimpleNamespace(scipy_openblas_get_num_threads64_=lambda: 1)

    monkeypatch.setattr(pilot.ctypes, "CDLL", loaded)
    if mappings == 1:
        assert pilot._openblas() == 1
    else:
        with pytest.raises(ValueError):
            pilot._openblas()
