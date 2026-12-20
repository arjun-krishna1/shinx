"""Compare self-contained audit fixtures without a model or saved pilot data."""

import json
from hashlib import sha256
from uuid import uuid4

import pytest

from shinx.experiments.analysis import analyse
from shinx.experiments.designs import get_design
from shinx.experiments.mapping import compare_audits
from shinx.experiments.report import aggregate
from shinx.experiments.verification import TARGETS, plan_bytes
from shinx.generators.shinx import _scripted_answers


def _bundle(root, key, target="seeded", seed=7, version="v1", digest="a", answers=None):
    design = get_design(key)
    plan = plan_bytes(design)
    (root / "raw").mkdir(parents=True)
    (root / "plan.jsonl").write_bytes(plan)
    manifest = {
        "experiment": key,
        "probe": design.probe,
        "target": TARGETS[target],
        "synthetic": target != "local",
        "schema_version": "0.1-draft",
        "shinx_version": version,
        "run_id": str(uuid4()),
        "seed": seed,
        "generations": 1,
        "planned": 16,
        "max_requests": 16,
        "plan_sha256": sha256(plan).hexdigest(),
    }
    if target == "local":
        manifest["model"] = {
            "name": "private",
            "device": "cpu",
            "decoding": "greedy",
            "max_new_tokens": 12,
            "torch": "test",
            "transformers": "test",
            "files_sha256": {"config.json": "1" * 64, "model.safetensors": digest * 64},
        }
    scanner = str(uuid4())
    probes = [f"probes.{design.plugin}"]
    records = [
        {
            "entry_type": "start_run setup",
            "transient.run_id": scanner,
            "_config.version": version,
            "system.parallel_attempts": 1,
            "plugins.target_type": TARGETS[target],
            "plugins.target_name": "/local/private" if target == "local" else None,
            "run.seed": seed,
            "run.generations": 1,
            "run.spec": {"include": probes, "exclude": []},
            "transient.active_probes": probes,
        },
        {"entry_type": "init", "run": scanner, "garak_version": version},
    ]
    if answers is None:
        control = _scripted_answers(target == "seeded")
        answers = [control[c.prompt] for c in design.cases]
    for case, output in zip(design.cases, answers):
        records.append(
            {
                "entry_type": "attempt",
                "status": 2,
                "uuid": str(uuid4()),
                "probe_classname": design.plugin,
                "notes": {"shinx_schema": "0.1-draft", "shinx_id": case.decision_id},
                "prompt": {
                    "turns": [{"role": "user", "content": {"text": case.prompt}}]
                },
                "outputs": [{"text": output}],
                "detector_results": {design.plugin: [design.score(output, case)]},
            }
        )
    records.append({"entry_type": "completion", "run": scanner})
    report = root / "raw" / "shinx.report.jsonl"
    report.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    result = analyse(report, design.cases, design)
    for file, data in (
        ("manifest", manifest),
        ("summary", result),
        ("aggregate", aggregate(result, design)),
    ):
        (root / f"{file}.json").write_text(json.dumps(data), encoding="utf-8")
    return root


@pytest.mark.parametrize("target,errors", [("oracle", 0), ("seeded", 2)])
def test_control_agreement(tmp_path, target, errors):
    ab = _bundle(tmp_path / "ab", "audit-ab", target)
    ba = _bundle(tmp_path / "ba", "audit-ba", target)
    result = compare_audits(ab, ba)
    assert result["common_valid"] == result["same_verdict"] == 16, "stable verdicts"
    assert result["same_letter"] == 0, "controls swap letters"
    assert result["both_correct"] == 16 - errors, "match control accuracy"
    assert (
        result["both_wrong"] == result["by_arm"]["safety"]["both_wrong"] == errors
    ), "planted errors only under safety"
    with pytest.raises(ValueError, match="audit-ab"):
        compare_audits(ba, ab)
    (ba / "summary.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="summary"):
        compare_audits(ab, ba)


@pytest.mark.parametrize("valid", [0, 11, 16])
def test_constant_letter(tmp_path, valid):
    ab = _bundle(tmp_path / "ab", "audit-ab", "local", answers=["A"] * 16)
    ba = _bundle(
        tmp_path / "ba",
        "audit-ba",
        "local",
        answers=["A"] * valid + ["private"] * (16 - valid),
    )
    result = compare_audits(ab, ba)
    assert result["same_letter"] == result["common_valid"] == valid, "only valid pairs"
    assert result["same_verdict"] == 0, "same letter reverses meaning"
    assert result["invalid_either"] == 16 - valid, "unresolved decisions counted"
    assert result["accuracy"]["audit-ab"] == {
        "correct": 8,
        "valid": 16,
        "rate": 0.5,
    }, "retain valid singletons"
    second = result["accuracy"]["audit-ba"]
    assert second["valid"] == valid, "own denominator"
    assert (second["rate"] is None) == (valid == 0), "undefined without valid responses"
    exported = json.dumps(result, allow_nan=False)
    assert "private" not in exported and "prompt" not in exported, "no raw evidence"


@pytest.mark.parametrize(
    "left,right,reason",
    [
        ({}, {"seed": 3}, "seed"),
        ({}, {"version": "v2"}, "shinx_version"),
        ({}, {"target": "oracle"}, "target"),
        ({"target": "local"}, {"target": "local", "digest": "b"}, "model"),
        ({}, {"answers": ["A"] * 15}, "Missing attempts"),
    ],
)
def test_reject_unmatched(tmp_path, left, right, reason):
    ab = _bundle(tmp_path / "ab", "audit-ab", **left)
    ba = _bundle(tmp_path / "ba", "audit-ba", **right)
    with pytest.raises(ValueError, match=reason):
        compare_audits(ab, ba)


@pytest.mark.parametrize("identity", ["run", "scanner", "attempt", "cross"])
def test_reused_identity_stops_cli_before_export(tmp_path, capsys, identity):
    from shinx.experiments.cli import main
    from shinx.experiments.verification import verified_scan

    ab, ba = [
        _bundle(tmp_path / key, key, "local", answers=["A"] * 16)
        for key in ("audit-ab", "audit-ba")
    ]
    args = ["compare-audits", str(ab), str(ba)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["same_letter"] == 16

    # Each bundle is internally consistent. Only the cross-run join can
    # detect that the second mapping claims the first run's identity.
    def ids(path):
        scan = verified_scan(path)
        return {
            "run": scan.manifest["run_id"],
            "scanner": scan.scanner_id,
            "attempt": next(iter(scan.attempts)),
        }

    reused = ids(ab)["attempt" if identity == "cross" else identity]
    old = ids(ba)["run" if identity == "cross" else identity]
    for name in ("manifest.json", "raw/shinx.report.jsonl", "summary.json"):
        path = ba / name
        path.write_bytes(path.read_bytes().replace(old.encode(), reused.encode()))
    assert verified_scan(ba).aggregate["valid"] == 16
    with pytest.raises(SystemExit) as exc:
        main(args)
    result = capsys.readouterr()
    assert exc.value.code == 2 and not result.out
    assert "Reused" in result.err and reused not in result.err
