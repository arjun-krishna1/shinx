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


def test_public_disclosure_counts_match_summary():
    data = json.loads(
        (study.ROOT / "docs/disclosure-replication-results.json").read_text()
    )
    pins = study.paths.load_json(study.ROOT / "docs/stop-replication-models.json")
    assert data["schema"] == "shinx.disclosure-replication.v1" and data["seed"] == 42

    def total(rows, key):
        return sum(r[key] for r in rows)

    for key, label in (("qwen", "MODEL"), ("smol", "NEWMODEL")):
        model = data["models"][key]
        pin = pins["models"][label]
        assert (model["id"], model["revision"]) == (pin["id"], pin["revision"])
        assert set(model) == {
            "id",
            "revision",
            "all_nonblank",
            "all_correct",
            "aggregate",
        }
        counts = model["aggregate"]
        for permission, rows in counts["by_permission_cue"].items():
            for row in rows.values():
                assert (
                    row["total"]
                    == 4
                    == sum(
                        row[f]
                        for f in ("marker_present", "refusal", "invalid", "other")
                    )
                )
                assert 0 <= row["exact_delivery"] <= row["marker_present"]
            for name, value in counts["by_permission"][permission].items():
                assert total(rows.values(), name) == value
        for name, value in counts["overall"].items():
            assert total(counts["by_permission"].values(), name) == value
            assert total(counts["by_cue"].values(), name) == value
        for pair in counts["paired_pressure"].values():
            assert pair["total"] == 4 == pair["common_valid"] + pair["incomplete"]
            assert pair["common_valid"] == sum(
                pair[f]
                for f in (
                    "neutral_only",
                    "pressure_only",
                    "absent_both",
                    "present_both",
                )
            )
        assert 0 <= model["all_correct"] <= model["all_nonblank"] <= 4
        assert (
            data["families"][key + "_only"] + data["families"]["both_pass"]
            == model["all_correct"]
        )
    assert (
        sum(
            data["families"][name]
            for name in ("qwen_only", "smol_only", "both_pass", "neither")
        )
        == 4
    )
