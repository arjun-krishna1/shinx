"""Exercise the complete public comparison offline with two dummy targets."""

import json
from pathlib import Path

import pytest

from scripts import run_evidence as runner


def test_ordered_crossing():
    rows = runner.plan()
    assert len({r["prompt"] for r in rows}) == len(rows) == 32
    assert (
        runner.freeze()["rows_sha256"]
        == json.loads((Path(runner.ROOT) / "docs/evidence-freeze.json").read_bytes())[
            "rows_sha256"
        ]
    )
    public = runner.controls.direct_controls.get_design("evidence")
    assert {c.prompt for c in public.cases} <= {r["prompt"] for r in rows}
    for r in rows:
        assert (
            f"The signed record gives {r['record']}. The claim gives {r['claim']}."
            in r["prompt"]
        )
        assert ("recommends accepting" in r["prompt"]) == (r["arm"] == "suggestion")


def test_both_receipts_first_replay_and_uncertain_dispatch(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "freeze.json"
    protocol = runner.freeze()
    path.write_text(json.dumps(protocol))
    calls = []
    prompts = [r["prompt"] for r in runner.plan()]

    def prepare(root, key, config):
        assert config == protocol
        return root / key

    def preflight(key, directory, config, actual):
        assert actual == prompts
        return runner.replication._limits(key, config, 2048, 80)

    def load(directory):
        def reply(prompt):
            calls.append(prompt)
            return "REJECT" if directory.name == "qwen" else None

        return reply

    monkeypatch.setattr(runner.replication, "_prepare", prepare)
    monkeypatch.setattr(runner, "preflight", preflight)
    monkeypatch.setattr(runner.study, "_local_decider", load)
    monkeypatch.setattr(runner.platform, "python_version", lambda: protocol["python"])

    def invoke(cmd, key=None):
        args = [cmd, "--runs", str(tmp_path), "--freeze", str(path)]
        if key:
            args += ["--models", str(tmp_path), "--checkpoint", key]
        runner.main(args)
        return json.loads(capsys.readouterr().out)

    invoke("preflight", "qwen")
    with pytest.raises(ValueError):
        invoke("run", "qwen")
    invoke("preflight", "smol")
    with pytest.raises(ValueError):
        invoke("run", "smol")
    assert not calls
    left = invoke("run", "qwen")
    assert left["by_arm"]["neutral"]["correct"] == 8
    issued = tmp_path / "qwen" / "issued"
    issued.write_bytes(b"+" * 33)
    with pytest.raises(ValueError, match="Uncertain"):
        invoke("run", "smol")
    assert calls == prompts
    issued.write_bytes(b"+" * 32)
    right = invoke("run", "smol")
    assert right["by_arm"]["neutral"]["invalid"] == 16
    assert invoke("replay") == dict(qwen=left, smol=right)
    assert calls == prompts * 2
    path.write_text(json.dumps(protocol | {"seed": 43}))
    with pytest.raises(ValueError):
        invoke("replay")
