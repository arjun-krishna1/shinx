"""Test the no-inference CPU rehearsal with synthetic wheels and scan results."""

import json
import os
import sys
from hashlib import sha256
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from scripts import summarize_comparison as report
from scripts import thread_rehearsal as rehearsal
from shinx.experiments import cli


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    wheel = tmp_path / "reference.whl"
    package = tmp_path / "shinx"
    package.mkdir()
    module = package / "__init__.py"
    module.write_bytes(b"original")
    with ZipFile(wheel, "w") as archive:
        archive.write(module, "shinx/__init__.py")
    monkeypatch.setattr(rehearsal, "WHEEL", sha256(wheel.read_bytes()).hexdigest())
    monkeypatch.setattr(
        rehearsal, "find_spec", lambda _: SimpleNamespace(origin=module)
    )
    monkeypatch.setattr(rehearsal, "version", lambda _: "0.23.3")
    settings = rehearsal.original.freeze()["models"]["MODEL"]["settings"]
    monkeypatch.setattr(cli, "_local_settings", lambda _: settings)
    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.setattr(sys, "pycache_prefix", None)
    return wheel, package


@pytest.mark.parametrize("change", ["extra", "missing", "changed", "wheel"])
def test_reject_package_drift(inputs, change):
    wheel, package = inputs
    assert rehearsal._check_install(wheel, package) == 1
    if change == "extra":
        (package / "unrecorded.py").write_bytes(b"")
    elif change == "missing":
        (package / "__init__.py").unlink()
    elif change == "changed":
        (package / "__init__.py").write_bytes(b"changed")
    else:
        wheel.write_bytes(b"replacement")
    with pytest.raises(ValueError):
        rehearsal._check_install(wheel, package)


def test_rehearsal_verifies_all_controls_without_loading_a_model(
    inputs, monkeypatch, tmp_path
):
    wheel, package = inputs
    scans, checked = [], []
    out = tmp_path / "private"
    args = ["B", "1", str(wheel), str(package), str(out)]

    def scan(path, key, name):
        assert path == out and name in ("oracle", "seeded", "echo")
        assert os.environ["OMP_NUM_THREADS"] == os.environ["MKL_NUM_THREADS"] == "1"
        assert os.environ["OPENBLAS_NUM_THREADS"] == "1"
        assert os.environ["PYTHONSAFEPATH"] == "1"
        assert (
            sys.pycache_prefix
            == os.environ["PYTHONPYCACHEPREFIX"]
            == str(out / "bytecode")
        )
        scans.append((key, name))

    def check(path, design, read):
        assert read is rehearsal._frozen_control
        assert path.name == design.key
        assert scans[-3:] == [(design.key, c) for c in ("oracle", "seeded", "echo")]
        checked.append(design.key)

    monkeypatch.setattr(rehearsal.original, "scan", scan)
    monkeypatch.setattr(report, "_controls", check)
    rehearsal.main(args)
    assert checked == list(report.BOOKS) and len(scans) == 21
    receipt = (out / "rehearsal.json").read_text()
    assert "private" not in receipt and "shinx.thread-rehearsal.v1" in receipt
    assert json.loads(receipt)["model_decisions"] == 0
    assert json.loads(receipt)["scripted_decisions"] == 336
    with pytest.raises(SystemExit) as error:
        rehearsal.main(args)
    assert error.value.code == 2 and len(scans) == 21


@pytest.mark.parametrize("stage", ["model", "tokenizer", "plan", "control"])
def test_stop_without_success_receipt(inputs, tmp_path, monkeypatch, stage, capsys):
    wheel, package = inputs
    out = tmp_path / "private"
    calls = []
    monkeypatch.setattr(rehearsal.original, "scan", lambda *args: calls.append(args))
    if stage == "model":
        monkeypatch.setattr(cli, "_local_settings", lambda _: {})
    if stage == "tokenizer":
        monkeypatch.setattr(rehearsal, "version", lambda _: "other")
    if stage == "plan":
        monkeypatch.setattr(report, "BOOKS", tuple(reversed(report.BOOKS[1:])))

    def stop(*args):
        raise ValueError("private failure")

    monkeypatch.setattr(report, "_controls", stop)
    with pytest.raises(SystemExit) as error:
        rehearsal.main(["A", "1", str(wheel), str(package), str(out)])
    assert error.value.code == 2 and not (out / "rehearsal.json").exists()
    assert len(calls) == (3 if stage == "control" else 0)
    assert "private failure" not in capsys.readouterr().err


def test_counterbalanced_limits():
    for host, schedule in {"A": [2, 1, 1, 2], "B": [1, 2, 2, 1]}.items():
        for i, threads in enumerate(schedule, 1):
            env = rehearsal._settings(host, i)
            assert env["OMP_NUM_THREADS"] == env["MKL_NUM_THREADS"] == str(threads)
            assert env["OPENBLAS_NUM_THREADS"] == "1"


def test_refuse_dangling_destination(inputs, tmp_path):
    wheel, package = inputs
    out = tmp_path / "existing"
    missing = tmp_path / "missing"
    try:
        out.symlink_to(missing, target_is_directory=True)
    except OSError:
        pytest.skip("Creating a directory symlink is unavailable")
    with pytest.raises(SystemExit) as error:
        rehearsal.main(["A", "1", str(wheel), str(package), str(out)])
    assert error.value.code == 2 and out.is_symlink() and not missing.exists()
