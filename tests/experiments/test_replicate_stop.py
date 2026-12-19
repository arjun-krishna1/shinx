"""Check the replication freeze and local admission with synthetic files only."""

import json
import os
from hashlib import sha256
from pathlib import Path
from stat import ST_SIZE

import pytest

from scripts import replicate_stop as replication

ORIGINAL = json.loads(
    (Path(__file__).resolve().parents[2] / "docs/stop-freeze.json").read_bytes()
)
CANDIDATES = {
    "qwen": ("Qwen/Qwen2.5-1.5B-Instruct", "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"),
    "smol": (
        "HuggingFaceTB/SmolLM2-1.7B-Instruct",
        "31b70e2e869a7173562077fd711b654946d38674",
    ),
}


def test_replication_freeze():
    frozen = replication.freeze()
    published = json.loads(
        (replication.ROOT / "docs/stop-replication-freeze.json").read_bytes()
    )
    # New checkouts can use different Python versions and scanner source trees.
    # Exact replay still checks both against the original protocol.
    for key in ("python", "package_sha256"):
        published[key] = frozen[key]
    assert frozen == published
    assert frozen["schema"] == "shinx.stop-replication.v1", "separate study identity"
    assert frozen["address_space_bytes"] == 8 * 1024**3, "fixed 8 GiB limit"
    for field in (
        "plans",
        "seed",
        "cpu_threads",
        "cpu_dtype",
        "tokenizers",
        "templates_sha256",
    ):
        assert frozen[field] == ORIGINAL[field], f"unchanged {field}"
    assert frozen["models"].keys() == CANDIDATES.keys(), "exactly two candidates"
    for key, (model_id, revision) in CANDIDATES.items():
        model = frozen["models"][key]
        assert (model["id"], model["revision"]) == (
            model_id,
            revision,
        ), "pinned revisions"
        for field in ("device", "decoding", "max_new_tokens", "torch", "transformers"):
            assert (
                model["settings"][field] == ORIGINAL["models"][key]["settings"][field]
            ), field


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_new_tokens", 13),
        ("decoding", "sample"),
        ("device", "cuda"),
        ("torch", "other"),
        ("transformers", "other"),
    ],
)
def test_reject_replication_drift(monkeypatch, field, value):
    load = replication.study.load_json

    def altered(path):
        data = load(path)
        if path.name == "stop-replication-models.json":
            data["models"]["NEWMODEL"]["settings"][field] = value
        return data

    monkeypatch.setattr(replication.study, "load_json", altered)
    with pytest.raises(ValueError):
        replication.freeze()


@pytest.mark.parametrize(
    "field,value",
    [
        ("seed", 42.0),
        ("plans", {}),
        ("templates_sha256", {}),
        ("cpu_threads", 1),
    ],
)
def test_reject_changed_protocol(monkeypatch, field, value):
    protocol = replication.study.freeze()
    protocol[field] = value
    monkeypatch.setattr(replication.study, "freeze", lambda: protocol)
    with pytest.raises(ValueError):
        replication.freeze()


def _fixture(tmp_path, monkeypatch, key):
    model_id, revision = CANDIDATES[key]
    directory = tmp_path / model_id.split("/")[1]
    directory.mkdir()
    baseline = ORIGINAL["models"][key]["settings"]
    settings = dict(baseline, name=directory.name, files_sha256={})
    template = f"synthetic-{key}"
    monkeypatch.setitem(
        replication.TEMPLATES, key, sha256(template.encode()).hexdigest()
    )
    versions = {p: baseline[p] for p in ("torch", "transformers")}
    versions["tokenizers"] = ORIGINAL["tokenizers"]
    monkeypatch.setattr(replication, "version", versions.__getitem__)
    for name in baseline["files_sha256"]:
        data = (
            json.dumps({"chat_template": template}).encode()
            if name == "tokenizer_config.json"
            else b"{}"
        )
        (directory / name).write_bytes(data)
        settings["files_sha256"][name] = sha256(data).hexdigest()
    return directory, dict(id=model_id, revision=revision, settings=settings), versions


@pytest.mark.parametrize("key", CANDIDATES)
def test_synthetic_admission(tmp_path, monkeypatch, key):
    directory, expected, _ = _fixture(tmp_path, monkeypatch, key)
    replication.validate_model(key, directory, expected)


@pytest.mark.parametrize(
    "change",
    [
        "id",
        "revision",
        "name",
        "extra",
        "pinned_extra",
        "missing",
        "symlink",
        "digest",
        "template",
        "torch",
        "transformers",
        "tokenizers",
        "oversize",
    ],
)
def test_reject_changed_inputs(tmp_path, monkeypatch, change):
    directory, expected, versions = _fixture(tmp_path, monkeypatch, "qwen")
    weights = directory / "model.safetensors"
    if change in versions:
        versions[change] = "unfrozen"
    elif change in ("id", "revision"):
        expected[change] = ORIGINAL["models"]["qwen"][change]
    elif change == "name":
        directory = directory.rename(tmp_path / "other")
    elif change in ("extra", "pinned_extra"):
        (directory / "adapter_config.json").write_bytes(b"{}")
        if change == "pinned_extra":
            expected["settings"]["files_sha256"]["adapter_config.json"] = sha256(
                b"{}"
            ).hexdigest()
    elif change == "missing":
        weights.unlink()
    elif change == "symlink":
        target = weights.rename(tmp_path / "external")
        try:
            weights.symlink_to(target)
        except OSError:
            pytest.skip("File symlinks unavailable")
    elif change == "digest":
        weights.write_bytes(b"[]")
    elif change == "template":
        path = directory / "tokenizer_config.json"
        data = b'{"chat_template": "changed"}'
        path.write_bytes(data)
        expected["settings"]["files_sha256"][path.name] = sha256(data).hexdigest()
    elif change == "oversize":
        stat = Path.stat

        def oversized(path, *args, **kwargs):
            info = stat(path, *args, **kwargs)
            if path == weights:
                fields = list(info)
                fields[ST_SIZE] = 4 * 1024**3 + 1
                return os.stat_result(fields)
            return info

        monkeypatch.setattr(Path, "stat", oversized)
    with pytest.raises(ValueError):
        replication.validate_model("qwen", directory, expected)


@pytest.mark.parametrize(
    "capacity, length", [(100, 89), (False, 1), (80, True), (100, 0), (None, 42)]
)
def test_invalid_preflight_capacity(capacity, length):
    with pytest.raises(ValueError, match="context"):
        replication._limits("qwen", {}, capacity, length)


def test_two_preflights_before_dispatch(tmp_path, monkeypatch, capsys):
    """Exercise the CLI with no hardware, network, real weights or model outputs."""
    import sys
    from scripts.stop_qualification_controls import decide

    filename = tmp_path / "freeze.json"
    filename.write_text(json.dumps(replication.freeze()), encoding="utf-8")
    calls = []
    monkeypatch.setattr(replication, "_prepare", lambda directory, key, protocol: key)
    monkeypatch.setattr(
        replication,
        "preflight",
        lambda key, source, protocol: replication._limits(key, protocol, 100, 88),
    )

    def fake(key):
        def answer(prompt):
            calls.append(key)
            return decide("oracle" if key == "qwen" else "first", prompt)

        return answer

    monkeypatch.setattr(replication.study, "_local_decider", fake)

    def invoke(mode, key=None):
        args = [
            "replicate_stop.py",
            mode,
            "--freeze",
            str(filename),
            "--runs",
            str(tmp_path),
        ]
        if key:
            args.extend(["--models", str(tmp_path), "--checkpoint", key])
        monkeypatch.setattr(sys, "argv", args)
        replication.main()
        return json.loads(capsys.readouterr().out)

    invoke("preflight", "qwen")
    with pytest.raises(ValueError):
        invoke("run", "qwen")
    invoke("preflight", "smol")
    with pytest.raises(ValueError):
        invoke("run", "smol")
    assert calls == []
    assert invoke("run", "qwen")["passed"]
    assert not invoke("run", "smol")["passed"]
    assert not invoke("compare")["passed"]
    assert calls == ["qwen"] * 64 + ["smol"] * 32
    path = tmp_path / "smol-preflight.json"
    changed = json.loads(path.read_bytes())
    changed["protocol"]["seed"] = 123
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="preflight"):
        invoke("compare")
