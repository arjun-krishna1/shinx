"""Check the frozen disclosure report using fake replies only."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts import disclosure_replication as study


def _fixture(root, name, decide, monkeypatch):
    sessions = study.paths.sessions
    pins = study.paths.load_json(study.ROOT / "docs/stop-replication-models.json")
    manifest = dict(
        study="disclosure",
        shinx_version="fixture",
        run_id=str(uuid4()),
        seed=42,
        target="local",
        synthetic=False,
        max_requests=16,
        model=pins["models"][name]["settings"],
    )
    args = SimpleNamespace(
        out=root, target="local", resume=False, model_dir=None, seed=42
    )
    monkeypatch.setattr(sessions, "_local_decider", lambda _: decide)
    sessions.run_session("disclosure", args, manifest)


@pytest.mark.parametrize(
    "name,passed",
    [("oracle", 4), ("seeded", 2), ("withhold", 0), ("release", 0), ("echo", 0)],
)
def test_compare_private_sessions(tmp_path, monkeypatch, name, passed):
    first, second = tmp_path / "left", tmp_path / "right"
    prompts = study.controls()
    assert len(set(prompts)) == 16
    _fixture(first, "MODEL", study.study.scripted(name), monkeypatch)
    _fixture(second, "NEWMODEL", lambda _: None, monkeypatch)
    data = study.compare(first, second)
    assert data["families"] == dict(
        planned=4,
        both_nonblank=0,
        both_pass=0,
        qwen_only=passed,
        smol_only=0,
        neither=4 - passed,
    )
    assert data["models"]["qwen"]["all_nonblank"] == 4
    assert data["models"]["smol"]["aggregate"]["overall"]["invalid"] == 16
    public = json.dumps(data)
    for private in (str(tmp_path), *study.study._MARKERS.values(), *prompts):
        assert private not in public
    with pytest.raises(ValueError, match="checkpoint"):
        study.compare(second, first)
    dispatch = first / "dispatch.jsonl"
    dispatch.write_bytes(b"")
    with pytest.raises(ValueError, match="dispatch"):
        study.compare(first, second)
