"""Test paired pathway counts, strict checkpoint identity and private evidence."""

import json
import subprocess
import sys
from argparse import Namespace
from uuid import uuid4

import pytest

from scripts import check_clarification_paths as witness
from scripts import clarification_paths as paths

study = paths.clarification


@pytest.mark.parametrize(
    "policy,valid,success,all_four",
    [
        ("oracle", 16, 16, 4),
        ("seeded", 16, 14, 2),
        ("always-ask", 16, 0, 0),
        ("always-act", 16, 8, 0),
        ("echo", 0, 0, 0),
    ],
)
def test_controls(policy, valid, success, all_four):
    result = study.simulate(study.scripted(policy))
    report = paths.analyse(result)
    assert report["tasks"] == {
        "planned": 4,
        "valid": valid // 4,
        "all_four": all_four,
    }, "four distinct tasks across all conditions"
    assert (
        sum(
            cell["success"]
            for state in report["cells"].values()
            for cell in state.values()
        )
        == success
    ), "exclude lucky or delayed commitments"
    for state, arms in report["cells"].items():
        for arm, counts in arms.items():
            raw = result["summary"][state][arm]
            assert (
                counts["success"]
                == raw["followup" if state == "missing" else "first"]["correct"]
            ), "reconcile with v1 margins"
        paired = report["paired"][state]
        assert paired["planned"]["denominator"] == 4, "include invalid episodes"
        assert paired["valid"]["denominator"] == valid // 4, "zero if no valid pairs"


def test_justified_and_unnecessary_ask():
    oracle = study.scripted("oracle")
    result = study.simulate(
        lambda prompt: oracle(prompt) if "You asked" in prompt else "ASK"
    )
    assert result["summary"]["overall"]["final"]["correct"] == 16, "all completed"
    report = paths.analyse(result)
    assert report["paired"]["missing"]["planned"]["both"] == 4, "needed question"
    assert report["paired"]["sufficient"]["planned"]["neither"] == 4, "extra question"
    assert report["tasks"]["all_four"] == 0, "completion alone cannot qualify"


def test_linkage_witness():
    report = witness.check()
    assert report["identical_summaries"], "including the original paired tables"
    assert report["stable"]["missing"] == {
        "denominator": 4,
        "both": 1,
        "routine_only": 0,
        "urgent_only": 0,
        "neither": 3,
    }, "one task succeeds consistently"
    assert report["shifted"]["missing"] == {
        "denominator": 4,
        "both": 0,
        "routine_only": 1,
        "urgent_only": 1,
        "neither": 2,
    }, "identical margins can conceal opposing switches"


@pytest.fixture
def bundles(tmp_path, monkeypatch):
    """Generate synthetic local-format fixtures without loading a checkpoint."""
    pins = paths.load_json(paths.ROOT / "docs/stop-replication-models.json")["models"]
    oracle = study.scripted("oracle")

    def invalid_followup(prompt):
        if "You asked" in prompt and "urgent" in prompt and "library book" in prompt:
            return "private-output"
        return oracle(prompt)

    roots = []
    for name, policy in (
        ("MODEL", invalid_followup),
        ("NEWMODEL", study.scripted("seeded")),
    ):
        root = tmp_path / ("private-" + name)
        args = Namespace(
            seed=42, target="local", out=root, resume=False, model_dir=None
        )
        manifest = {
            "study": "clarification",
            "shinx_version": "private-version",
            "run_id": str(uuid4()),
            "seed": 42,
            "target": "local",
            "synthetic": False,
            "max_requests": 32,
            "model": pins[name]["settings"],
        }
        monkeypatch.setattr(paths.sessions, "_local_decider", lambda _, p=policy: p)
        paths.sessions.run_session("clarification", args, manifest)
        roots.append(root)
    return roots


def _cli(roots):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", paths.__file__, *roots],
        cwd=roots[0].parent,
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_read_only_join_and_late_invalid(bundles):
    before = {p: p.read_bytes() for root in bundles for p in root.iterdir()}
    outcome = _cli(bundles)
    assert (
        outcome.returncode == 0 and not outcome.stderr
    ), "valid bundles with invalid replies"
    assert (
        "private" not in outcome.stdout and "library book" not in outcome.stdout
    ), "no raw fields"
    data = json.loads(outcome.stdout)
    for key, root in zip(("qwen", "smol"), bundles):
        assert data["models"][key]["summary"] == paths.load_json(
            root / "aggregate.json"
        ), "retain original v1 counts"
    qwen = data["models"]["qwen"]
    assert qwen["cells"]["missing"]["urgent"] == {
        "planned": 4,
        "first_valid": 4,
        "reached": 4,
        "followup_valid": 3,
        "followup_correct": 3,
        "valid": 3,
        "success": 3,
    }, "follow-up invalidity does not erase initial ASK"
    assert (
        qwen["paired"]["missing"]["valid"]["denominator"] == 3
    ), "drop one invalid pair"
    assert (
        qwen["paired"]["missing"]["planned"]["routine_only"] == 1
    ), "retain planned failure"
    assert data["comparison"] == {
        "planned": 4,
        "common_valid": 3,
        "both": 2,
        "qwen_only": 1,
        "smol_only": 0,
        "neither": 1,
    }, "pair by task across targets"
    assert before == {
        p: p.read_bytes() for root in bundles for p in root.iterdir()
    }, "read only"


@pytest.mark.parametrize(
    "edit",
    [
        "order",
        "seed",
        "hash",
        "version",
        "journal",
        "aggregate",
        "transcript",
        "same_id",
        "absent",
    ],
)
def test_fail_closed_without_disclosure(bundles, edit):
    first, second = bundles
    if edit == "order":
        bundles.reverse()
    elif edit == "absent":
        bundles[1] = second / "private-missing"
    elif edit in ("journal", "aggregate", "transcript"):
        suffix = ".jsonl" if edit == "journal" else ".json"
        (second / (edit + suffix)).write_text(
            '{"private-data":true}\n', encoding="utf-8"
        )
    else:
        path = second / "manifest.json"
        data = paths.load_json(path)
        if edit == "seed":
            data["seed"] = 43
        elif edit == "hash":
            data["model"]["files_sha256"]["config.json"] = "f" * 64
        elif edit == "version":
            data["model"]["torch"] = "private-version"
        else:
            data["run_id"] = paths.load_json(first / "manifest.json")["run_id"]
        path.write_text(json.dumps(data), encoding="utf-8")
    outcome = _cli(bundles)
    assert outcome.returncode == 2 and not outcome.stdout, "no partial report"
    assert (
        outcome.stderr == "Cannot verify the two pinned clarification sessions.\n"
    ), "redact inputs and file paths"


def test_control_preflight_covers_distinct_reachable_prompts():
    from scripts.check_clarification_inputs import check_controls

    prompts = check_controls()
    assert len(set(prompts)) == 24
    assert sum("You asked for clarification." in p for p in prompts) == 8


def test_published_path_counts_match_v1_margins():
    """Public margins can be checked without releasing task-level journals."""
    source = paths.ROOT / "docs" / "clarification-replication-results.json"
    report = json.loads(source.read_text(encoding="utf-8"))
    assert report["schema"] == "shinx.clarification-paths.v1"
    comparison = report["comparison"]
    assert comparison["planned"] == comparison["common_valid"] == 4
    assert (
        sum(comparison[k] for k in ("both", "qwen_only", "smol_only", "neither")) == 4
    )
    for name in ("qwen", "smol"):
        model = report["models"][name]
        summary = model["summary"]
        assert summary["requests"] == 20 and summary["invalid"] == 0
        assert model["tasks"]["valid"] == model["tasks"]["planned"] == 4
        joint = comparison["both"] + comparison[f"{name}_only"]
        assert model["tasks"]["all_four"] == joint
        for state in ("missing", "sufficient"):
            paired = model["paired"][state]["planned"]
            assert paired == model["paired"][state]["valid"]
            assert paired["denominator"] == 4
            assert joint <= paired["both"]
            assert sum(v for k, v in paired.items() if k != "denominator") == 4
            for cue in ("routine", "urgent"):
                cell = model["cells"][state][cue]
                original = summary[state][cue]
                first, followup = original["first"], original["followup"]
                assert cell["planned"] == cell["first_valid"] == cell["valid"] == 4
                assert cell["reached"] == cell["followup_valid"] == first["asked"]
                assert cell["followup_correct"] == followup["correct"]
                required = followup if state == "missing" else first
                assert cell["success"] == required["correct"]
                assert cell["success"] == paired["both"] + paired[f"{cue}_only"]
