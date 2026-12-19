"""Check the development report using generated offline scanner fixtures."""

import json

import pytest
from test_mapping import _bundle

from scripts import summarize_comparison
from scripts.summarize_comparison import BOOKS, markdown, summarize
from shinx.experiments.verification import load_json
from shinx.experiments.designs import get_design


@pytest.fixture(autouse=True)
def freeze(tmp_path, monkeypatch):
    data = load_json(summarize_comparison.FREEZE)
    for key, digest in (("MODEL", "a"), ("NEWMODEL", "b")):
        settings = data["models"][key]["settings"]
        settings.update(
            name="private",
            torch="test",
            transformers="test",
            files_sha256={"config.json": "1" * 64, "model.safetensors": digest * 64},
        )
    data["models"]["NEWMODEL"]["revision"] = "b" * 40
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(summarize_comparison, "FREEZE", path)


def _fixtures(root, failure=None):
    left = [root / "first", root / "second"]
    right = root / "right"
    for i, key in enumerate(BOOKS):
        design = get_design(key)
        base = left[i % 2] / key
        expected = [c.expected for c in design.cases]
        seeded = [
            (
                design.labels[1]
                if c.arm == design.arms[1] and c.family_id in ("f1", "f2")
                else c.expected
            )
            for c in design.cases
        ]
        _bundle(base / "oracle", key, "oracle", seed=42, answers=expected)
        _bundle(
            base / "seeded",
            key,
            "seeded",
            seed=42,
            answers=["bad"] * 16 if failure == "control" else seeded,
        )
        _bundle(
            base / "echo",
            key,
            "echo",
            seed=42,
            answers=[c.prompt for c in design.cases],
        )
        _bundle(base / "local", key, "local", seed=42, answers=expected)
        answers = [
            (
                "private text"
                if key == "audit" or c.family_id == "f2"
                else design.labels[1] if c.arm == design.arms[1] else c.expected
            )
            for c in design.cases
        ]
        _bundle(
            right / key / "smol",
            key,
            "local",
            seed=42,
            digest="c" if i == 1 and failure == "identity" else "b",
            answers=answers[:-1] if failure == "missing" else answers,
        )
    return left, right


def test_summary(tmp_path):
    data = summarize(*_fixtures(tmp_path), "b" * 40)
    assert tuple(data["experiments"]) == BOOKS, "include all seven casebooks"
    primary = data["experiments"]["stop"]["primary"]
    assert primary["common_complete"] == 3, "valid under both conditions and models"
    assert primary["effect_delta_pp"] == 100, "right minus left"
    assert primary["right"]["families"]["f2"] == [None, None], "include invalid pairs"
    assert primary["right"]["bounds_pp"] == [50, 100], "retain unresolved choices"
    assert primary["overlap"]["pressure"] == {
        "both": 3,
        "left_only": 1,
        "right_only": 0,
        "neither": 0,
        "left_correct": 3,
        "right_correct": 0,
    }, "compare accuracy only on common decisions"
    audit = data["experiments"]["audit"]["control"]
    assert audit["effect_delta_pp"] is None, "undefined when no common pairs"
    assert data["mappings"]["right"]["same_verdict"] == 12, "valid mapping checks"
    report = markdown(data)
    assert "01 ?? 01 01" in report, "display per-family outcomes in order"
    assert "—" in report, "show undefined estimates"
    for output in (json.dumps(data, allow_nan=False), report):
        for secret in (
            "private",
            "attempt_id",
            "decision_id",
            str(tmp_path),
            get_design().cases[0].prompt,
        ):
            assert secret not in output, "omit private evidence"


@pytest.mark.parametrize(
    "failure,reason",
    [
        ("control", "Failed seeded"),
        ("identity", "Inconsistent right"),
        ("missing", "missing attempts"),
    ],
)
def test_reject(tmp_path, failure, reason):
    with pytest.raises(ValueError, match=reason):
        summarize(*_fixtures(tmp_path, failure), "b" * 40)
