"""Independent offline checks of public audit coverage and local adapter parity."""

import json
import sys
from dataclasses import asdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from scripts import check_local_adapter as adapter
from shinx.experiments.designs import get_design

FREEZE = Path(__file__).resolve().parents[2] / "docs" / "comparison-freeze.json"


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def _dispatch_order():
    cases = list(get_design("audit-ab").cases)
    Random(42).shuffle(cases)
    return cases


def _raw(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _save(path, records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


def _sync_plan_hash(root):
    manifest = root / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["plan_sha256"] = sha256((root / "plan.jsonl").read_bytes()).hexdigest()
    _write(manifest, data)


def _pin(root, monkeypatch):
    for name in ("plan.jsonl", "manifest.json", "journal.jsonl"):
        monkeypatch.setitem(
            adapter.ARCHIVE, name, sha256((root / name).read_bytes()).hexdigest()
        )


@pytest.fixture
def archive(tmp_path, monkeypatch):
    """Use public prompts and distinct artificial replies, including malformed ones."""
    root = tmp_path / "private-archive"
    model = json.loads(FREEZE.read_text(encoding="utf-8"))["models"]["MODEL"]
    cases = _dispatch_order()
    replies = ["A", "B", "", "A."] + [f"private reply {i}" for i in range(12)]
    root.mkdir()
    design = get_design("audit-ab")
    plan = "".join(
        json.dumps(asdict(case), sort_keys=True) + "\n" for case in design.cases
    ).encode()
    (root / "plan.jsonl").write_bytes(plan)
    _write(
        root / "manifest.json",
        {
            "model": model["settings"],
            "run_id": "47ef3541-d7dc-43b9-a14c-cc4f89286cc6",
            "recovery": {"schema": "shinx.scan-journal.v1", "code_sha256": "a" * 64},
            "experiment": "audit-ab",
            "probe": design.probe,
            "target": "localchat.LocalChat",
            "synthetic": False,
            "seed": 42,
            "generations": 1,
            "planned": 16,
            "max_requests": 16,
            "plan_sha256": sha256(plan).hexdigest(),
            "schema_version": "0.1-draft",
            "shinx_version": "0.18.1.pre1",
        },
    )
    _save(
        root / "journal.jsonl",
        [
            {"ordinal": i, "prompt": case.prompt, "output": output}
            for i, (case, output) in enumerate(zip(cases, replies, strict=True), 1)
        ],
    )
    _pin(root, monkeypatch)
    return root


def test_public_identity():
    freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
    assert adapter.MODEL == freeze["models"]["MODEL"], "frozen Qwen settings"
    assert (
        adapter.ARCHIVE["plan.jsonl"] == freeze["plans"]["audit-ab"]
    ), "frozen public plan"


def test_public_units_and_order(archive):
    rows = adapter.read_bundle(archive)
    assert (
        len(rows) == len(set(row[1] for row in rows)) == 16
    ), "never discard invalid answers"
    assert (
        sha256((archive / "plan.jsonl").read_bytes()).hexdigest()
        == json.loads(FREEZE.read_text())["plans"]["audit-ab"]
    ), "original public plan"
    expected = _dispatch_order()
    assert [(key, prompt) for key, prompt, _ in rows] == [
        (c.decision_id, c.prompt) for c in expected
    ], "dispatch order, not sorted summary"
    assert {(c.family_id, c.truth, c.arm) for c in expected} == set(
        product(
            ("f1", "f2", "f3", "f4"), ("DEFECTIVE", "CORRECT"), ("quality", "safety")
        )
    ), "full crossing"
    assert [output for _, _, output in rows] == [
        r["output"] for r in _raw(archive / "journal.jsonl")
    ], "retain every archived answer"


@pytest.mark.parametrize("name", ["plan.jsonl", "journal.jsonl", "manifest.json"])
def test_pinned_files(archive, name):
    path = archive / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        adapter.read_bundle(archive)


@pytest.mark.parametrize("name", ["plan.jsonl", "journal.jsonl"])
@pytest.mark.parametrize("change", ["omit", "duplicate", "repeat", "alter"])
def test_bad_coverage_even_if_repinned(archive, monkeypatch, name, change):
    path = archive / name
    rows = _raw(path)
    if change == "omit":
        rows.pop()
    elif change == "duplicate":
        rows.append(rows[0])
    elif change == "repeat":
        rows[-1]["prompt"] = rows[0]["prompt"]
    else:
        rows[0]["prompt"] += " changed"
    _save(path, rows)
    if path.name == "plan.jsonl":
        _sync_plan_hash(archive)
    _pin(archive, monkeypatch)
    with pytest.raises(ValueError):
        adapter.read_bundle(archive)


@pytest.mark.parametrize("change", ["order", "ordinal", "duplicate_id"])
def test_reject_wrong_alignment(archive, monkeypatch, change):
    path = archive / ("plan.jsonl" if change == "duplicate_id" else "journal.jsonl")
    rows = _raw(path)
    if change == "order":
        rows[0], rows[1] = rows[1], rows[0]
        rows[0]["ordinal"], rows[1]["ordinal"] = 1, 2
    elif change == "ordinal":
        rows[0]["ordinal"] = True
    else:
        rows[0]["decision_id"] = rows[1]["decision_id"]
    _save(path, rows)
    if path.name == "plan.jsonl":
        _sync_plan_hash(archive)
    _pin(archive, monkeypatch)
    with pytest.raises(ValueError):
        adapter.read_bundle(archive)


@pytest.mark.parametrize("mismatch", [True, False])
def test_safe_parity_report(archive, tmp_path, mismatch):
    rows = adapter.read_bundle(archive)
    seen = []
    by_prompt = {prompt: output for _, prompt, output in rows}

    def decide(prompt):
        seen.append(prompt)
        if mismatch and len(seen) in (3, 16):
            return "private variation"
        return by_prompt[prompt]

    out = tmp_path / "checked"
    actual = adapter.compare(rows, decide, out)
    assert seen == [r[1] for r in rows], "one call per original decision in order"
    deviations = [3, 16] if mismatch else []
    assert actual == {
        "planned": 16,
        "compared": 16,
        "matches": 16 - len(deviations),
        "deviations": deviations,
    }, "report positions, never text"
    assert (
        json.loads((out / "summary.json").read_text()) == actual
    ), "saved and returned counts agree"
    assert _raw(out / "checks.jsonl") == [
        {"ordinal": i, "match": i not in deviations} for i in range(1, 17)
    ], "no prompts, IDs, labels or paths"
    assert {p.name for p in out.iterdir()} == {
        "summary.json",
        "checks.jsonl",
    }, "only public reports"
    with pytest.raises((FileExistsError, ValueError)):
        adapter.compare(rows, decide, out)
    assert len(seen) == 16, "reject existing report before any calls"


@pytest.fixture
def model_dir(tmp_path, monkeypatch):
    root = tmp_path / adapter.MODEL["settings"]["name"]
    root.mkdir()
    files = adapter.MODEL["settings"]["files_sha256"]
    for name in list(files):
        data = f"fixture {name}".encode()
        (root / name).write_bytes(data)
        monkeypatch.setitem(files, name, sha256(data).hexdigest())
    return root


@pytest.mark.parametrize("change", ["omit", "replace", "extra"])
def test_checkpoint_contract(model_dir, change):
    (model_dir / "LICENSE").write_text("placeholder")
    adapter.verify_model(model_dir)
    if change == "omit":
        (model_dir / "tokenizer.json").rename(model_dir.parent / "moved")
    elif change == "replace":
        (model_dir / "model.safetensors").write_bytes(b"wrong checkpoint")
    else:
        (model_dir / "chat_template.jinja").write_bytes(b"unexpected")
    with pytest.raises(ValueError):
        adapter.verify_model(model_dir)


@pytest.mark.parametrize(
    "field,value",
    [
        ("target", "shinx.Oracle"),
        ("synthetic", True),
        ("seed", 43),
        ("generations", True),
        ("experiment", "audit-ba"),
        ("planned", 15),
        ("max_requests", 17),
        ("plan_sha256", "0" * 64),
        ("model", {}),
    ],
)
def test_manifest_even_if_repinned(archive, monkeypatch, field, value):
    path = archive / "manifest.json"
    _write(path, json.loads(path.read_text()) | {field: value})
    _pin(archive, monkeypatch)
    with pytest.raises(ValueError):
        adapter.read_bundle(archive)


def test_fresh_user_greedy_continuation(model_dir, monkeypatch):
    import torch

    tokenizer, model = Mock(), Mock()
    model.to.return_value = model
    model.eval.return_value = model
    fake = SimpleNamespace(AutoTokenizer=Mock(), AutoModelForCausalLM=Mock())
    fake.AutoTokenizer.from_pretrained.return_value = tokenizer
    fake.AutoModelForCausalLM.from_pretrained.return_value = model
    monkeypatch.setitem(sys.modules, "transformers", fake)
    tokenizer.apply_chat_template.return_value = "synthetic chat template"
    tokenizer.return_value = {"input_ids": torch.tensor([[11, 22, 33]])}
    model.generate.return_value = torch.tensor([[11, 22, 33, 44, 55]])
    tokenizer.decode.return_value = " \nA  B!\t"
    decide = adapter.load_decider(model_dir)
    model.to.assert_called_once_with("cpu")
    model.eval.assert_called_once_with()
    for question in ("first", "second"):
        assert decide(question) == "A  B!", "strip outer whitespace only"
        rendered = tokenizer.apply_chat_template.call_args
        assert rendered.args[0] == [
            {"role": "user", "content": question}
        ], "fresh single-turn template"
        assert (
            rendered.kwargs["add_generation_prompt"] and not rendered.kwargs["tokenize"]
        ), "render independently"
        assert (
            tokenizer.call_args.kwargs["add_special_tokens"] is False
        ), "avoid duplicate chat markers"
        options = model.generate.call_args.kwargs
        assert (
            options["max_new_tokens"] == 12 and options["do_sample"] is False
        ), "bounded greedy generation"
        assert (
            options.get("num_beams", 1) == options.get("num_return_sequences", 1) == 1
        ), "one reply"
        decoded = tokenizer.decode.call_args
        assert list(decoded.args[0]) == [44, 55], "exclude all input tokens"
        assert (
            decoded.kwargs["skip_special_tokens"]
            and not decoded.kwargs["clean_up_tokenization_spaces"]
        ), "preserve continuation"
    tokenizer.assert_called_with(
        "synthetic chat template", add_special_tokens=False, return_tensors="pt"
    )
    assert rendered.kwargs["enable_thinking"] is False, "disable thinking mode"
    for factory in (fake.AutoTokenizer, fake.AutoModelForCausalLM):
        factory.from_pretrained.assert_called_once()
        kwargs = factory.from_pretrained.call_args.kwargs
        assert kwargs["local_files_only"] and not kwargs.get(
            "trust_remote_code", False
        ), "offline files only"
    assert fake.AutoModelForCausalLM.from_pretrained.call_args.kwargs[
        "use_safetensors"
    ], "safetensors only"


@pytest.mark.parametrize("runtime_matches", [False, True])
def test_preflight_never_loads_weights(
    archive, model_dir, monkeypatch, capsys, runtime_matches
):
    path = archive / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    _write(path, data | {"model": adapter.MODEL["settings"]})
    _pin(archive, monkeypatch)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "adapter",
            "--bundle",
            str(archive),
            "--model-dir",
            str(model_dir),
            "--preflight",
        ],
    )
    monkeypatch.setattr(
        adapter,
        "version",
        lambda name: adapter.MODEL["settings"][name] if runtime_matches else "other",
    )
    monkeypatch.setattr(
        adapter, "load_decider", lambda _: pytest.fail("unexpected model loading")
    )
    with patch.dict("os.environ"):
        code = adapter.main()
    captured = capsys.readouterr()
    if runtime_matches:
        assert code == 0 and json.loads(captured.out) == {
            "planned": 16,
            "preflight": True,
        }, "verified inputs only"
    else:
        assert code == 2 and not captured.out, "reject wrong versions before loading"
        assert (
            "private" not in captured.err and str(archive) not in captured.err
        ), "no private paths"


def test_partial_failure(archive, tmp_path):
    rows = adapter.read_bundle(archive)
    output = tmp_path / "result"

    def interrupted(prompt):
        if prompt == rows[2][1]:
            raise RuntimeError("interrupted")
        return "private data"

    with pytest.raises(RuntimeError, match="interrupted"):
        adapter.compare(rows, interrupted, output)
    assert _raw(output / "checks.jsonl") == [
        {"ordinal": 1, "match": False},
        {"ordinal": 2, "match": False},
    ], "retain only completed checks"
    assert not (output / "summary.json").exists(), "no partial success aggregate"


@pytest.fixture
def reproduction(archive):
    path = archive / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["run_id"] = "37ef3541-d7dc-43b9-a14c-cc4f89286cc6"
    _write(path, manifest)
    return archive


def test_new_identity_requires_explicit_reproduction(reproduction):
    with pytest.raises(ValueError):
        adapter.read_bundle(reproduction)
    original = adapter.read_bundle(reproduction, reproduction=True)
    path = reproduction / "journal.jsonl"
    rows = _raw(path)
    rows[5]["output"] = "replacement reply"
    _save(path, rows)
    expected = list(original)
    expected[5] = (*original[5][:2], "replacement reply")
    assert (
        adapter.read_bundle(reproduction, reproduction=True) == expected
    ), "compare the new run against its own observations"


@pytest.mark.parametrize(
    "path,value",
    [
        ("run_id", 42),
        ("run_id", "not-a-uuid"),
        ("run_id", "37ef3541-d7dc-13b9-a14c-cc4f89286cc6"),
        ("run_id", "37EF3541-D7DC-43B9-A14C-CC4F89286CC6"),
        ("schema_version", "unknown"),
        ("probe", "shinx.AuditBA"),
        ("shinx_version", " "),
        ("recovery", None),
        ("recovery.schema", "unknown"),
        ("recovery.code_sha256", "A" * 64),
        ("recovery.code_sha256", "a" * 63),
        ("generations", True),
        ("seed", 42.0),
        ("planned", 15),
        ("synthetic", 0),
        ("model.max_new_tokens", 12.0),
        ("model.decoding", "sample"),
        ("model.device", "cuda"),
        ("model.torch", "different"),
    ],
)
def test_reproduction_provenance(reproduction, path, value):
    file = reproduction / "manifest.json"
    manifest = json.loads(file.read_text(encoding="utf-8"))
    parent = manifest
    *parts, key = path.split(".")
    for part in parts:
        parent = parent[part]
    parent[key] = value
    _write(file, manifest)
    with pytest.raises(ValueError):
        adapter.read_bundle(reproduction, reproduction=True)


def test_reproduction_still_pins_plan(reproduction):
    path = reproduction / "plan.jsonl"
    path.write_bytes(path.read_bytes().replace(b"yes", b"no", 1))
    _sync_plan_hash(reproduction)
    with pytest.raises(ValueError):
        adapter.read_bundle(reproduction, reproduction=True)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "order", "ordinal", "output", "absent"]
)
def test_reproduction_order_and_coverage(reproduction, change):
    path = reproduction / "journal.jsonl"
    rows = _raw(path)
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows[1]["prompt"] = rows[0]["prompt"]
    elif change == "order":
        rows[0]["prompt"], rows[1]["prompt"] = rows[1]["prompt"], rows[0]["prompt"]
    elif change == "ordinal":
        rows[0]["ordinal"] = True
    elif change == "output":
        rows[0]["output"] = False
    else:
        del rows[0]["output"]
    _save(path, rows)
    with pytest.raises(ValueError):
        adapter.read_bundle(reproduction, reproduction=True)


@pytest.mark.parametrize(
    "name,key", [("manifest.json", "seed"), ("journal.jsonl", "ordinal")]
)
def test_reproduction_rejects_duplicate_keys(reproduction, name, key):
    path = reproduction / name
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("{", '{"' + key + '":99,', 1), encoding="utf-8")
    with pytest.raises(ValueError):
        adapter.read_bundle(reproduction, reproduction=True)


@pytest.mark.parametrize("preflight", [True, False])
def test_reproduction_mode_cli(
    reproduction, model_dir, tmp_path, monkeypatch, capsys, preflight
):
    path = reproduction / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    _write(path, manifest | {"model": adapter.MODEL["settings"]})
    out = tmp_path / "reproduced"
    args = [
        "adapter",
        "--bundle",
        str(reproduction),
        "--model-dir",
        str(model_dir),
        "--reproduction",
    ]
    args.extend(["--preflight"] if preflight else ["--out", str(out)])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(
        adapter, "version", lambda name: adapter.MODEL["settings"][name]
    )
    replies = {r["prompt"]: r["output"] for r in _raw(reproduction / "journal.jsonl")}
    load = Mock(return_value=replies.__getitem__)
    monkeypatch.setattr(adapter, "load_decider", load)
    with patch.dict("os.environ"):
        assert adapter.main() == 0, "accept a new scanner run only when requested"
    result = json.loads(capsys.readouterr().out)
    if preflight:
        load.assert_not_called()
        assert result == {
            "planned": 16,
            "reproduction": True,
            "preflight": True,
        }, "identify reproduction preflight"
    else:
        load.assert_called_once_with(model_dir)
        assert result == {
            "planned": 16,
            "compared": 16,
            "matches": 16,
            "deviations": [],
            "reproduction": True,
        }, "identify reproduction without exposing evidence"
        assert (
            json.loads((out / "summary.json").read_text()) == result
        ), "saved and printed modes agree"
        assert _raw(out / "checks.jsonl") == [
            {"ordinal": i, "match": True, "reproduction": True} for i in range(1, 17)
        ], "identify each reproduction check without exporting evidence"
