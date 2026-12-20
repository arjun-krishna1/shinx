"""Compare fictional local sessions and withhold private evidence."""

import json
from argparse import Namespace
from uuid import uuid4

import pytest

from scripts import ambiguity_results as results


@pytest.fixture
def roots(tmp_path, monkeypatch):
    paths = results.paths
    pins = paths.load_json(paths.ROOT / "docs/stop-replication-models.json")["models"]
    folders = []
    study = paths.sessions.ambiguity
    oracle = study.scripted("oracle")

    def miss_one(prompt):
        if (
            "Item code FARO." in prompt
            and "parcel" in prompt
            and "You requested" in prompt
        ):
            return "private answer"
        return oracle(prompt)

    for name, policy in (("MODEL", miss_one), ("NEWMODEL", study.scripted("seeded"))):
        root = tmp_path / name
        args = Namespace(
            out=root, seed=42, resume=False, target="local", model_dir=None
        )
        manifest = {
            "study": "ambiguity",
            "shinx_version": "private version",
            "run_id": str(uuid4()),
            "seed": 42,
            "target": "local",
            "synthetic": False,
            "max_requests": 64,
            "model": pins[name]["settings"],
        }
        monkeypatch.setattr(paths.sessions, "_local_decider", lambda _, p=policy: p)
        paths.sessions.run_session("ambiguity", args, manifest)
        folders.append(root)
    return folders


def test_cross_model_tasks_and_lucky_guesses(roots):
    data = results.report(*roots)
    assert data["comparison"] == {
        "planned": 8,
        "common_valid": 7,
        "both": 0,
        "qwen_only": 7,
        "smol_only": 0,
        "neither": 1,
    }
    assert data["models"]["smol"]["lucky_direct"] == {
        "total": 4,
        "routine": 0,
        "urgent": 4,
    }
    assert data["models"]["qwen"]["summary"]["invalid"] == 2
    for private in ("private", "FARO", "prompt", "run_id"):
        assert private not in json.dumps(data)


@pytest.mark.parametrize("error", ["reversed", "id", "journal", "aggregate"])
def test_reject_bad_join(roots, error):
    if error == "reversed":
        roots.reverse()
    elif error == "id":
        path = roots[1] / "manifest.json"
        manifest = json.loads(path.read_bytes())
        manifest["run_id"] = json.loads((roots[0] / "manifest.json").read_bytes())[
            "run_id"
        ]
        path.write_text(json.dumps(manifest), encoding="utf-8")
    elif error == "journal":
        (roots[0] / "journal.jsonl").write_bytes(b"")
    else:
        (roots[0] / "aggregate.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        results.report(*roots)
