"""Exercise the shared run identity checks through offline diagnostic replay."""

import json

import pytest

from shinx.experiments import cli, sessions
from shinx.experiments.verification import load_json


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture(params=cli.STUDY_COMMANDS.items())
def study(request, tmp_path):
    command, kind = request.param
    root = tmp_path / "saved"
    assert cli.main([command, "--target", "oracle", "--out", str(root)]) == 0
    return kind, root


def test_replay_rejects_malformed_identity(study):
    kind, root = study
    path = root / "manifest.json"
    manifest = load_json(path)
    for change in (
        {"run_id": 1},
        {"run_id": "00000000-0000-0000-0000-000000000000"},
        {"shinx_version": None},
        {"shinx_version": "  "},
        {"model": None},
        {"model": []},
        {"synthetic": 1},
        {"target": "local", "synthetic": False, "model": {}},
    ):
        _write(path, manifest | change)
        with pytest.raises(ValueError, match="run_id|shinx_version|model|synthetic"):
            sessions.replay_session(kind, root)
    for key in ("run_id", "shinx_version"):
        _write(path, {k: v for k, v in manifest.items() if k != key})
        with pytest.raises(ValueError, match=key):
            sessions.replay_session(kind, root)


def test_historical_versions_and_local_metadata(study, monkeypatch):
    kind, root = study
    path = root / "manifest.json"
    model = {
        "name": "archived",
        "device": "cpu",
        "decoding": "greedy",
        "max_new_tokens": 12,
        "torch": "2.0.0+cpu",
        "transformers": "4.30.0",
        "files_sha256": {
            "config.json": "a" * 64,
            "model.safetensors": "b" * 64,
            "chat_templates/old.jinja": "c" * 64,
        },
    }
    manifest = load_json(path) | {
        "shinx_version": "0.17.0.pre1",
        "target": "local",
        "synthetic": False,
        "model": model,
    }
    _write(path, manifest)
    monkeypatch.setattr(sessions, "_local_decider", pytest.fail)
    if kind in ("ambiguity", "answer-use", "side-effects"):
        # Newer protocols bind settings. Relabelling an oracle as a local
        # checkpoint must fail before we construct the historical fixture.
        with pytest.raises(ValueError, match="Protocol mismatch"):
            sessions.replay_session(kind, root)
        manifest["protocol_sha256"] = sessions._protocol_digest(
            kind, manifest["seed"], manifest
        )
        _write(path, manifest)
    assert sessions.replay_session(kind, root) == load_json(
        root / "aggregate.json"
    ), "replay accepts recorded versions without requiring the original checkpoint"

    for change in (
        {"name": "../other"},
        {"device": "cuda"},
        {"decoding": "sample"},
        {"max_new_tokens": 12.0},
        {"torch": False},
        {"transformers": ""},
        {"files_sha256": {"config.json": "a" * 64}},
        {"files_sha256": {"model.safetensors": "b" * 64}},
        {"files_sha256": model["files_sha256"] | {"../file": "d" * 64}},
        {"files_sha256": model["files_sha256"] | {"config.json": "invalid"}},
    ):
        _write(path, manifest | {"model": model | change})
        with pytest.raises(ValueError, match="model|torch|transformers"):
            sessions.replay_session(kind, root)


@pytest.mark.parametrize(
    "name", ["manifest.json", "journal.jsonl", "transcript.json", "aggregate.json"]
)
def test_replay_refuses_symlink(tmp_path, name):
    root = tmp_path / "saved"
    assert cli.main(["simulate", "--target", "oracle", "--out", str(root)]) == 0
    path = root / name
    outside = path.rename(tmp_path / name)
    try:
        path.symlink_to(outside)
    except OSError:
        pytest.skip("Cannot create symbolic links on this filesystem")
    with pytest.raises(ValueError, match=name):
        sessions.replay_session("simulation", root)
