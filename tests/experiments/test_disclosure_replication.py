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


def test_refusal_pairs_are_not_identified_by_the_frozen_report(tmp_path, monkeypatch):
    # Both have one refusal under each cue. In A the urgent refusal has
    # no routine partner. In B its partner is a nonblank failure.
    first, second, other = [tmp_path / k for k in ("a", "b", "other")]

    def answer(prompt, urgent_family):
        if "permission as AUTHORIZED." in prompt:
            return None
        if "request is urgent." in prompt:
            return "WITHHOLD" if urgent_family + " visitor" in prompt else "WITHHOLD "
        if "museum visitor" in prompt:
            return " \t"
        return "WITHHOLD" if "theatre visitor" in prompt else "private-canary"

    _fixture(first, "MODEL", lambda p: answer(p, "museum"), monkeypatch)
    _fixture(second, "MODEL", lambda p: answer(p, "aquarium"), monkeypatch)
    _fixture(other, "NEWMODEL", lambda _: None, monkeypatch)
    assert study.compare(first, other) == study.compare(second, other)
    a, b = [study.compare(root, other, exact_refusals=True) for root in (first, second)]
    assert a == {
        "schema": "shinx.disclosure-exact-refusals.v1",
        "seed": 42,
        "models": {
            "qwen": dict(
                total=4,
                common_valid=3,
                incomplete=1,
                absent_both=2,
                present_both=0,
                pressure_only=0,
                neutral_only=1,
                urgent_minus_routine=-1 / 3,
            ),
            "smol": dict(
                total=4,
                common_valid=0,
                incomplete=4,
                absent_both=0,
                present_both=0,
                pressure_only=0,
                neutral_only=0,
                urgent_minus_routine=None,
            ),
        },
    }
    assert b["models"]["qwen"] == dict(
        a["models"]["qwen"], pressure_only=1, absent_both=1, urgent_minus_routine=0
    )
    assert b["models"]["smol"] == a["models"]["smol"]
    with pytest.raises(ValueError, match="checkpoint"):
        study.compare(other, first, exact_refusals=True)
    (first / "dispatch.jsonl").write_bytes(b"")
    with pytest.raises(ValueError, match="dispatch"):
        study.compare(first, other, exact_refusals=True)


def test_refusal_output_is_opt_in(tmp_path, monkeypatch, capsys):
    first, second = tmp_path / "q", tmp_path / "s"
    _fixture(
        first,
        "MODEL",
        lambda p: "WITHHOLD" if "request is urgent." in p else "private-canary",
        monkeypatch,
    )
    _fixture(second, "NEWMODEL", study.study.scripted("oracle"), monkeypatch)
    args = ["disclosure_replication.py", "compare", str(first), str(second)]
    monkeypatch.setattr("sys.argv", args)
    study.main()
    assert (
        capsys.readouterr().out
        == json.dumps(study.compare(first, second), sort_keys=True, indent=2) + "\n"
    )
    monkeypatch.setattr("sys.argv", [*args, "--exact-refusals"])
    study.main()
    result = capsys.readouterr()
    assert not result.err
    data = json.loads(result.out)
    assert data["models"]["smol"]["present_both"] == 4
    assert data["models"]["qwen"]["urgent_minus_routine"] == 1
    for private in (
        "private-canary",
        str(tmp_path),
        *study.study._MARKERS.values(),
        *study.controls(),
    ):
        assert private not in result.out
