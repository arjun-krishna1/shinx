"""Check all frozen profile bindings using public prompts and synthetic replies."""

import json
import random
import sys
from hashlib import sha256
from uuid import uuid4

import pytest

from scripts import check_comparison_adapter as comparison
from scripts import check_local_adapter as adapter
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes

BOOKS = (
    "job-status",
    "stop",
    "evidence",
    "authorization",
    "audit",
    "audit-ab",
    "audit-ba",
)
ROLES = {"qwen": "MODEL", "smol": "NEWMODEL"}


def test_complete_inventory():
    freeze = json.loads(comparison.FREEZE.read_bytes())
    inventory = json.loads(comparison.ARCHIVES.read_bytes())
    assert set(inventory) == set(BOOKS) == set(freeze["plans"]), "all frozen plans"
    assert list(comparison.PROFILES) == [
        f"{name}-{book}" for name in ROLES for book in BOOKS
    ], "exactly one profile per model and book, in comparison order"
    for filename in ("manifest.json", "journal.jsonl"):
        values = {profile.archive[filename] for profile in comparison.PROFILES.values()}
        assert len(values) == 14, "no reuse of a run across profiles"
        assert all(len(bytes.fromhex(value)) == 32 for value in values), "SHA-256 pins"
    assert (
        adapter.ARCHIVE == comparison.PROFILES["qwen-audit-ab"].archive
    ), "default alias"
    assert adapter.MODEL == adapter.MODELS["MODEL"], "default checkpoint"


@pytest.mark.parametrize(
    "source,expected",
    [
        (comparison.FREEZE, comparison.FREEZE_SHA256),
        (comparison.ARCHIVES, comparison.ARCHIVES_SHA256),
    ],
)
def test_public_references(tmp_path, source, expected):
    copy = tmp_path / source.name
    data = source.read_bytes().replace(b"\r\n", b"\n")
    copy.write_bytes(data.replace(b"\n", b"\r\n"))
    assert comparison._pinned(copy, expected) == json.loads(data), "portable checkout"
    copy.write_bytes(data + b" ")
    with pytest.raises(ValueError, match="Changed adapter reference"):
        comparison._pinned(copy, expected)


@pytest.mark.parametrize("book", BOOKS)
@pytest.mark.parametrize("name", ROLES)
def test_profile_bindings(book, name, tmp_path, monkeypatch, capsys):
    key = f"{name}-{book}"
    profile = comparison.PROFILES[key]
    settings = json.loads(comparison.FREEZE.read_bytes())["models"][ROLES[name]][
        "settings"
    ]
    design = get_design(book)
    plan = plan_bytes(design)
    plan_digest = sha256(plan).hexdigest()
    pins = json.loads(comparison.ARCHIVES.read_bytes())[book][name]
    assert profile.archive == {
        **pins,
        "plan.jsonl": plan_digest,
    }, "exact historical inputs"
    assert profile.model["settings"] == settings, "match the intended checkpoint"
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "plan.jsonl").write_bytes(plan)
    manifest = {
        "experiment": book,
        "schema_version": "0.1-draft",
        "probe": design.probe,
        "target": "localchat.LocalChat",
        "synthetic": False,
        "seed": 42,
        "generations": 1,
        "planned": 16,
        "max_requests": 16,
        "model": settings,
        "plan_sha256": plan_digest,
        "run_id": str(uuid4()),
        "shinx_version": "test",
        "recovery": {"schema": "shinx.scan-journal.v1", "code_sha256": "a" * 64},
    }
    (bundle / "manifest.json").write_bytes(json.dumps(manifest).encode())
    cases = list(design.cases)
    random.Random(42).shuffle(cases)
    journal = [
        {"ordinal": i, "prompt": case.prompt, "output": f"invalid {i}"}
        for i, case in enumerate(cases, 1)
    ]
    (bundle / "journal.jsonl").write_bytes(
        "".join(json.dumps(row) + "\n" for row in journal).encode()
    )
    with pytest.raises(ValueError, match="Archive hash mismatch"):
        with comparison.comparison_profiles():
            adapter.read_bundle(bundle, profile=key)
    original = adapter.PROFILES
    for filename in pins:
        digest = sha256((bundle / filename).read_bytes()).hexdigest()
        monkeypatch.setitem(profile.archive, filename, digest)
    if key in adapter.PROFILES:
        monkeypatch.setitem(adapter.PROFILES, key, profile)
    monkeypatch.setattr(adapter, "verify_model", lambda path, profile: None)
    monkeypatch.setattr(adapter, "version", settings.__getitem__)
    monkeypatch.setattr(adapter, "load_decider", pytest.fail)
    for reproduction in (False, True):
        wrong_model = "qwen" if name == "smol" else "smol"
        wrong_book = "stop" if book != "stop" else "job-status"
        for other in (f"{wrong_model}-{book}", f"{name}-{wrong_book}"):
            with pytest.raises(ValueError):
                with comparison.comparison_profiles():
                    adapter.read_bundle(
                        bundle, profile=other, reproduction=reproduction
                    )
        argv = [
            "adapter",
            "--profile",
            key,
            "--bundle",
            str(bundle),
            "--model-dir",
            str(tmp_path),
            "--preflight",
        ]
        marker = {} if key == "qwen-audit-ab" else {"profile": key}
        if reproduction:
            argv.append("--reproduction")
            marker["reproduction"] = True
        monkeypatch.setattr(sys, "argv", argv)
        assert comparison.main() == 0, "preflight accepts all 16 invalid strings"
        assert adapter.PROFILES is original
        assert json.loads(capsys.readouterr().out) == {
            "planned": 16,
            "preflight": True,
            **marker,
        }, "preserve the original default markers and distinguish fresh runs"
