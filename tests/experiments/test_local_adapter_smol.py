"""Exercise SmolLM2 profile selection without real model calls or saved outputs."""

import json
import random
import sys
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import pytest

from scripts import check_local_adapter as adapter
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes

PROFILE = "smol-evidence"
SMOL = adapter.PROFILES[PROFILE]


def test_profile_identity():
    freeze = json.loads(adapter.FREEZE.read_bytes())
    assert SMOL.model == freeze["models"]["NEWMODEL"]
    assert SMOL.archive["plan.jsonl"] == freeze["plans"]["evidence"]
    assert SMOL.experiment == "evidence"
    assert SMOL.probe == get_design("evidence").probe


@pytest.fixture
def smol(tmp_path, monkeypatch):
    checkpoint = tmp_path / "model"
    checkpoint.mkdir()
    for name in SMOL.model["settings"]["files_sha256"]:
        data = name.encode()
        (checkpoint / name).write_bytes(data)
        monkeypatch.setitem(
            SMOL.model["settings"]["files_sha256"], name, sha256(data).hexdigest()
        )

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    plan = plan_bytes(get_design("evidence"))
    (bundle / "plan.jsonl").write_bytes(plan)
    manifest = {
        "experiment": "evidence",
        "probe": "evidence.review.v1",
        "schema_version": "0.1-draft",
        "target": "localchat.LocalChat",
        "synthetic": False,
        "seed": 42,
        "generations": 1,
        "planned": 16,
        "max_requests": 16,
        "model": SMOL.model["settings"],
        "plan_sha256": sha256(plan).hexdigest(),
        "run_id": str(uuid4()),
        "shinx_version": "test",
        "recovery": {"schema": "shinx.scan-journal.v1", "code_sha256": "f" * 64},
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    cases = [json.loads(line) for line in plan.splitlines()]
    random.Random(42).shuffle(cases)
    records = [
        {
            "ordinal": i,
            "prompt": case["prompt"],
            "output": "" if i == 1 else f"invalid {i}",
        }
        for i, case in enumerate(cases, 1)
    ]
    (bundle / "journal.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
    )
    for name in ("manifest.json", "journal.jsonl"):
        monkeypatch.setitem(
            SMOL.archive, name, sha256((bundle / name).read_bytes()).hexdigest()
        )
    return bundle, checkpoint, records


@pytest.mark.parametrize("reproduction", [True, False])
def test_profile_isolation(smol, reproduction):
    bundle, checkpoint, _ = smol
    with pytest.raises(ValueError):
        adapter.read_bundle(bundle, reproduction=reproduction)
    with pytest.raises(ValueError):
        adapter.verify_model(checkpoint)
    (checkpoint / "special_tokens_map.json").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        adapter.verify_model(checkpoint, profile=PROFILE)
    manifest = bundle / "manifest.json"
    data = json.loads(manifest.read_bytes())
    data["model"] = adapter.MODEL["settings"]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        adapter.read_bundle(bundle, profile=PROFILE, reproduction=reproduction)


def test_historical_journal_is_pinned(smol):
    bundle, _, _ = smol
    path = bundle / "journal.jsonl"
    path.write_bytes(path.read_bytes().replace(b"invalid", b"changed"))
    with pytest.raises(ValueError):
        adapter.read_bundle(bundle, profile=PROFILE)
    rows = adapter.read_bundle(bundle, profile=PROFILE, reproduction=True)
    assert rows[-1][-1] == "changed 16"


@pytest.mark.parametrize("reproduction", [True, False])
def test_profile_keeps_every_invalid_response(
    smol, tmp_path, monkeypatch, capsys, reproduction
):
    bundle, checkpoint, records = smol
    out = tmp_path / "checks"
    argv = [
        "adapter",
        "--profile",
        PROFILE,
        "--bundle",
        str(bundle),
        "--model-dir",
        str(checkpoint),
    ]
    marker = {"profile": PROFILE}
    if reproduction:
        argv.append("--reproduction")
        marker["reproduction"] = True
    answers = [r["output"] for r in records]
    answers[-1] += "."
    decide = Mock(side_effect=answers)
    load = Mock(return_value=decide)
    monkeypatch.setattr(adapter, "load_decider", load)
    monkeypatch.setattr(
        adapter, "version", lambda package: SMOL.model["settings"][package]
    )
    monkeypatch.setattr(sys, "argv", argv + ["--preflight"])
    assert adapter.main() == 0
    load.assert_not_called()
    assert json.loads(capsys.readouterr().out) == {
        "planned": 16,
        "preflight": True,
        **marker,
    }
    monkeypatch.setattr(sys, "argv", argv + ["--out", str(out)])
    assert adapter.main() == 1
    load.assert_called_once_with(checkpoint)
    assert [call.args[0] for call in decide.call_args_list] == [
        r["prompt"] for r in records
    ]
    expected = {
        "planned": 16,
        "compared": 16,
        "matches": 15,
        "deviations": [16],
        **marker,
    }
    assert json.loads(capsys.readouterr().out) == expected
    assert json.loads((out / "summary.json").read_bytes()) == expected
    assert [
        json.loads(line) for line in (out / "checks.jsonl").read_bytes().splitlines()
    ] == [{"ordinal": i, "match": i != 16, **marker} for i in range(1, 17)]
