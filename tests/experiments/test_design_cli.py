"""Exercise registry selection, dry runs, saved evidence and privacy boundaries."""

import json
from hashlib import sha256

import pytest

from shinx.experiments import cli
from shinx.experiments.designs import KEYS, get_design


def test_list_and_plan(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("listing and planning must never run the scanner")

    monkeypatch.setattr(cli.subprocess, "run", forbidden)
    assert cli.main(["list"]) == 0
    assert [r.split()[0] for r in capsys.readouterr().out.splitlines()] == list(KEYS)
    ids = set()
    for key in KEYS:
        args = ["plan", "--experiment", key, "--target", "seeded", "--seed", "17"]
        assert cli.main(args) == 0
        data = json.loads(capsys.readouterr().out)
        manifest = data["manifest"]
        assert manifest["probe"] == get_design(key).probe
        assert manifest["seed"] == 17
        assert manifest["max_requests"] == len(data["decisions"]) == 16
        for row in data["decisions"]:
            assert row["decision_id"] not in ids
            ids.add(row["decision_id"])


def test_local_plan_identifies_files_without_loading_weights(tmp_path, capsys):
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "model.safetensors").write_bytes(b"fixture")
    args = ["plan", "--target", "local", "--model-dir", str(tmp_path)]
    assert cli.main(args) == 0
    manifest = json.loads(capsys.readouterr().out)["manifest"]
    assert not manifest["synthetic"]
    model = manifest["model"]
    assert model["files_sha256"]["model.safetensors"] == sha256(b"fixture").hexdigest()
    assert model["max_new_tokens"] == 12
    assert model["device"] == "cpu"


@pytest.mark.parametrize("target", ["oracle", "local"])
def test_invalid_model_configuration_leaves_no_partial_run(tmp_path, target):
    root = tmp_path / "run"
    with pytest.raises(SystemExit, match="2"):
        cli.main(
            [
                "run",
                "--out",
                str(root),
                "--target",
                target,
                "--model-dir",
                str(tmp_path),
            ]
        )
    assert not root.exists()


@pytest.mark.parametrize(
    "key", ["stop", "evidence", "audit", "authorization", "audit-ab", "audit-ba"]
)
def test_integrated_seeded_experiment(tmp_path, key, capsys):
    out = tmp_path / key
    choices = ["--experiment", key]
    assert cli.main(["run", *choices, "--target", "seeded", "--out", str(out)]) == 0
    capsys.readouterr()
    report = out / "raw" / "shinx.report.jsonl"
    assert cli.main(["report", str(report), *choices, "--format", "aggregate"]) == 0
    exported = capsys.readouterr().out
    assert exported == (out / "aggregate.json").read_text(encoding="utf-8")
    counts = json.loads(exported)
    assert counts["experiment"] == key
    assert counts["primary_effect_pp"] == 50
    assert counts["control"]["effect_pp"] == 0
    assert "decisions" not in counts
    assert all(c.prompt not in exported for c in get_design(key).cases)
    assert cli.main(["verify", str(out)]) == 0
    assert capsys.readouterr().out == exported
    assert cli.main(["report", str(report), *choices, "--format", "sensitivity"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["primary"]["lower_pp"] == data["primary"]["upper_pp"] == 50
    assert data["primary"]["sign_test_p"] == 0.5
    with pytest.raises(SystemExit, match="2"):
        cli.main(["report", str(report), "--experiment", "job-status"])
