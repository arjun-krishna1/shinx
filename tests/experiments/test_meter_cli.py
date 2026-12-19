"""Exercise the public offline metering commands and their input limits."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from shinx.experiments import cli, tariff


def _limits(**overrides):
    options = {
        "study": "calibration",
        "target": "fake-v1",
        "seed": 42,
        "max_requests": 128,
        "max_attempts": 256,
        "retries": 1,
        "cap_microusd": 164992,
    }
    return [
        token
        for key, value in (options | overrides).items()
        if value is not None
        for token in ("--" + key.replace("_", "-"), str(value))
    ]


def test_quote_is_offline_without_sqlite(tmp_path):
    source = Path(__file__).resolve().parents[2] / "shinx"
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            "import sys; sys.modules['sqlite3'] = None; "
            "sys.path.insert(0, sys.argv.pop(1)); "
            "from experiments.cli import main; sys.exit(main())",
            str(source),
            "meter",
            "quote",
            *_limits(),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == tariff.quote(
        42, 128, 256, 1, 164992
    ), "Print quote only"
    assert not list(tmp_path.iterdir()), "No files or reservations for a quote"


@pytest.mark.parametrize(
    "change",
    [
        {"study": None},
        {"study": "simulation"},
        {"target": None},
        {"target": "local"},
        {"max_requests": None},
        {"max_requests": 127},
        {"max_attempts": None},
        {"max_attempts": 255},
        {"retries": None},
        {"retries": 2},
        {"cap_microusd": None},
        {"cap_microusd": 164991},
        {"cap_microusd": "1.5"},
    ],
)
def test_run_rejects_missing_or_insufficient_limits(tmp_path, change, capsys):
    args = ["--out", str(tmp_path / "trial"), "--ledger", str(tmp_path / "team.db")]
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "run", *_limits(**change), *args])
    assert "error:" in capsys.readouterr().err, "Report the CLI error"
    assert not list(tmp_path.iterdir()), "Never start or create a ledger on bad input"


@pytest.mark.parametrize(
    "option", ["--endpoint", "--model-dir", "--api-key", "--tariff"]
)
def test_quote_rejects_provider_options(option):
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "quote", *_limits(), option, "unused"])


def test_create_once_and_run_requires_existing_ledger(tmp_path, capsys):
    ledger = tmp_path / "team.sqlite"
    args = ["--ledger", str(ledger)]
    with pytest.raises(SystemExit, match="2"):
        cli.main(["meter", "run", *_limits(), *args, "--out", str(tmp_path / "trial")])
    assert not list(tmp_path.iterdir()), "Require init before admission"
    init = ["meter", "init", *args, "--cap-microusd", "200000"]
    assert cli.main(init) == 0, "Create the shared allowance"
    created = json.loads(capsys.readouterr().out)
    assert (
        created["ledger_id"] and created["cap_microusd"] == 200000
    ), "Show ledger identity"
    with pytest.raises(SystemExit, match="2"):
        cli.main(init)


@pytest.mark.parametrize("invalid", [0, 1])
def test_resume_and_replay_forward_only_local_settings(
    tmp_path, capsys, monkeypatch, invalid
):
    from shinx.experiments import metered
    from shinx.experiments.ledger import Ledger

    path = tmp_path / "team.sqlite"
    trial = tmp_path / "trial"
    created = Ledger.create(path, 200000)
    aggregate = {"calibration": {"overall": {"invalid": invalid}}}
    run = Mock(return_value=aggregate)
    replay = Mock(return_value=aggregate)
    monkeypatch.setattr(metered, "run", run)
    monkeypatch.setattr(metered, "replay", replay)
    args = ["meter", "run", *_limits(), "--ledger", str(path), "--out", str(trial)]
    assert cli.main([*args, "--resume"]) == invalid, "Preserve coverage status"
    directory, ledger, settings = run.call_args.args
    assert (
        directory == trial and ledger.ledger_id == created.ledger_id
    ), "Reuse the ledger"
    assert settings == tariff.quote(
        42, 128, 256, 1, 164992
    ), "Repeat the full preflight"
    assert run.call_args.kwargs == {"resume": True}, "Use the built-in fake"
    assert json.loads(capsys.readouterr().out) == aggregate, "Print only the aggregate"
    assert (
        cli.main(["meter", "replay", str(trial)]) == invalid
    ), "Preserve replay status"
    replay.assert_called_once_with(trial)
    run.assert_called_once()
    assert (
        json.loads(capsys.readouterr().out) == aggregate
    ), "Replay prints the same data"


def test_offline_run_and_replay(tmp_path, capsys, monkeypatch):
    path = tmp_path / "team.sqlite"
    trial = tmp_path / "private trial"
    ledger = ["--ledger", str(path)]
    assert cli.main(["meter", "init", *ledger, "--cap-microusd", "164992"]) == 0, "Init"
    capsys.readouterr()
    args = ["meter", "run", *_limits(), *ledger, "--out", str(trial)]
    assert cli.main(args) == 0, "Run the local fake within the exact allowance"
    output = capsys.readouterr().out
    result = json.loads(output)
    assert result["metering"]["settled_microusd"] == 77632, "Charge measured usage"
    assert result["calibration"]["overall"]["exact"] == 128, "Preserve the copy scores"
    assert str(tmp_path) not in output and "prompt" not in output, "Keep evidence local"
    path.rename(tmp_path / "unavailable.sqlite")
    monkeypatch.setattr(tariff, "fake_dispatch", pytest.fail)
    assert cli.main(["meter", "replay", str(trial)]) == 0, "Replay without the ledger"
    assert capsys.readouterr().out == output, "Reconstruct the exact aggregate"
