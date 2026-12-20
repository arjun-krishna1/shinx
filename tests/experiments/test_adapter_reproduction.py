"""Exercise the reproduction reader with public plans and in-memory fake replies."""

import json
import random
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts import check_adapter_reproduction as check
from shinx.experiments.designs import get_design
from shinx.experiments.dispatch import _reservation
from shinx.experiments.verification import plan_bytes


class Bundle(dict):
    def is_symlink(self):
        return False

    def __truediv__(self, name):
        def stat():
            if name not in self:
                raise FileNotFoundError

        return SimpleNamespace(
            is_symlink=lambda: False,
            is_file=lambda: name in self,
            read_bytes=lambda: self[name],
            lstat=stat,
        )


def _fixture(key, schema):
    selected = check.registry.PROFILES[key]
    design = get_design(selected.experiment)
    manifest = dict(
        run_id=str(uuid4()),
        shinx_version="test",
        recovery=dict(schema=schema, code_sha256="a" * 64),
        experiment=design.key,
        schema_version="0.1-draft",
        probe=design.probe,
        target="localchat.LocalChat",
        synthetic=False,
        seed=42,
        generations=1,
        planned=16,
        max_requests=16,
        model=selected.model["settings"],
        plan_sha256=selected.archive["plan.jsonl"],
    )
    cases = list(design.cases)
    random.Random(42).shuffle(cases)
    journal = [
        dict(ordinal=i, prompt=c.prompt, output="" if i == 1 else f"private {i}")
        for i, c in enumerate(cases, 1)
    ]
    files = Bundle(
        {
            "manifest.json": json.dumps(manifest).encode(),
            "plan.jsonl": plan_bytes(design),
            "journal.jsonl": b"".join(
                (json.dumps(row) + "\n").encode() for row in journal
            ),
        }
    )
    if schema == check.V2:
        files["dispatch.jsonl"] = b"".join(
            _reservation(manifest, i, c.prompt) for i, c in enumerate(cases, 1)
        )
    return files


@pytest.mark.parametrize("profile", check.registry.PROFILES)
def test_reproduction_does_not_change_original_archive_modes(profile):
    v1 = _fixture(profile, check.V1)
    v2 = _fixture(profile, check.V2)
    original = check.adapter.PROFILES
    with check.registry.comparison_profiles():
        expected = check.adapter.read_bundle(v1, profile=profile, reproduction=True)
        with pytest.raises(ValueError, match="Unexpected run identity"):
            check.adapter.read_bundle(v2, profile=profile, reproduction=True)
        with pytest.raises(ValueError, match="Archive hash"):
            check.adapter.read_bundle(v2, profile=profile)
    assert len(expected) == 16 and expected[0][-1] == ""
    assert (
        check.read_bundle(v1, profile=profile)
        == check.read_bundle(v2, profile=profile)
        == expected
    )
    assert check.adapter.PROFILES is original


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "torn",
        "short",
        "extra",
        "ordinal",
        "order",
        "run_id",
        "hash",
        "downgrade",
        "future",
        "settings",
        "journal",
        "plan",
    ],
)
def test_damaged_reproduction(damage):
    bundle = _fixture(check.adapter.DEFAULT, check.V2)
    dispatch = bundle["dispatch.jsonl"]
    rows = dispatch.splitlines(keepends=True)
    if damage == "missing":
        del bundle["dispatch.jsonl"]
    elif damage == "torn":
        bundle["dispatch.jsonl"] = dispatch[:-1]
    elif damage == "short":
        bundle["dispatch.jsonl"] = b"".join(rows[:-1])
    elif damage == "extra":
        bundle["dispatch.jsonl"] += rows[-1]
    elif damage == "order":
        bundle["dispatch.jsonl"] = b"".join(reversed(rows))
    elif damage in ("ordinal", "run_id", "hash"):
        first = json.loads(rows[0])
        first.update(
            {
                "ordinal": dict(ordinal=True),
                "run_id": dict(run_id=str(uuid4())),
                "hash": dict(prompt_sha256="0" * 64),
            }[damage]
        )
        bundle["dispatch.jsonl"] = (
            json.dumps(first, sort_keys=True) + "\n"
        ).encode() + b"".join(rows[1:])
    elif damage == "plan":
        bundle["plan.jsonl"] += b" "
    elif damage == "journal":
        bundle["journal.jsonl"] = bundle["journal.jsonl"][:-1]
    else:
        manifest = json.loads(bundle["manifest.json"])
        if damage == "settings":
            manifest["generations"] = True
        else:
            manifest["recovery"]["schema"] = (
                check.V1 if damage == "downgrade" else "future"
            )
        bundle["manifest.json"] = json.dumps(manifest).encode()
    with pytest.raises(ValueError):
        check.read_bundle(bundle)


def test_preflight(monkeypatch, capsys):
    bundle = _fixture(check.adapter.DEFAULT, check.V2)
    monkeypatch.setattr(check, "Path", lambda _: bundle)
    monkeypatch.setattr(check.adapter, "load_decider", pytest.fail)
    monkeypatch.setattr(check.adapter, "verify_model", lambda *args, **kwargs: None)
    monkeypatch.setattr(check, "version", check.adapter.MODEL["settings"].__getitem__)
    monkeypatch.setattr(check.os, "environ", {})
    args = [
        "--bundle",
        "private",
        "--model-dir",
        "private",
        "--preflight",
        "--reproduction",
    ]
    assert check.main(args) == 0
    assert json.loads(capsys.readouterr().out) == dict(
        planned=16, preflight=True, reproduction=True
    )
    del bundle["dispatch.jsonl"]
    assert check.main(args) == 2
    captured = capsys.readouterr()
    assert not captured.out and "private" not in captured.err
