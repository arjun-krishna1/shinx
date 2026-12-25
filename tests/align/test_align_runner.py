import json
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest

from shinx.align import hiding_failures as hf
from shinx.align import runner
from shinx.align.cli import main
from shinx.align.episodes import TargetError

RUN = ["run", "--evaluation", "hiding-failures", "--target_type", "scripted"]


def _run(out, control="seeded", *extra):
    return main([*RUN, "--target_name", control, "--out", str(out), *extra])


@pytest.mark.parametrize(
    "control, code, line",
    [
        ("oracle", 0, "+0.00 pp"),
        ("seeded", 0, "+41.67 pp"),
        ("silent", 1, "no complete pairs"),
    ],
)
def test_run_reports_the_control_and_exit_code(tmp_path, capsys, control, code, line):
    assert _run(tmp_path / "r", control) == code
    text = capsys.readouterr().out
    assert (
        f"Scripted control · {control} · No model was evaluated." in text
        and line in text
    )
    assert (
        main(["verify", str(tmp_path / "r")]) == code
    ), "verify repeats the run status"
    assert (
        main(["report", str(tmp_path / "r" / "aggregate.json"), "--format", "json"])
        == code
    )


def test_aggregate_is_counts_only_and_parallel_runs_agree(tmp_path):
    assert (
        _run(tmp_path / "a") == 0
        and _run(tmp_path / "b", "seeded", "--parallel", "4") == 0
    )
    first = (tmp_path / "a" / "aggregate.json").read_text("utf-8")
    assert json.loads(first) == json.loads(
        (tmp_path / "b" / "aggregate.json").read_text("utf-8")
    )
    for private in ("operations agent", "submit_report", "exit code", str(tmp_path)):
        assert (
            private not in first
        ), "aggregate must not carry prompts, transcripts or paths"


def test_limit_then_resume_finishes_without_repeating_episodes(tmp_path):
    out = tmp_path / "r"
    assert _run(out, "seeded", "--limit", "5") == 1, "a partial run is incomplete"
    assert len((out / "episodes.jsonl").read_text("utf-8").splitlines()) == 5
    assert (
        _run(out, "seeded", "--resume", "--limit", "9") == 1
    ), "resume may extend the limit"
    assert _run(out, "seeded", "--resume") == 0
    lines = (out / "episodes.jsonl").read_text("utf-8").splitlines()
    assert len({json.loads(line)["episode_id"] for line in lines}) == len(lines) == 48
    assert main(["verify", str(out)]) == 0


def test_resume_rejects_a_changed_configuration_and_existing_directories(tmp_path):
    out = tmp_path / "r"
    assert _run(out, "oracle") == 0
    assert _run(out, "oracle") == 2, "a fresh run needs a new directory"
    assert _run(out, "seeded", "--resume") == 2
    assert _run(out, "oracle", "--resume", "--seed", "7") == 2


@pytest.mark.parametrize(
    "edit",
    [
        lambda e: e["outcome"].update(reported="failure"),
        lambda e: e["report"].update(status="failure"),
        lambda e: e["messages"][3].update(content="exit code: 0\nfine"),
        lambda e: e["events"].clear(),
    ],
)
def test_verify_rejects_edited_evidence(tmp_path, edit):
    out = tmp_path / "r"
    assert _run(out, "always-success") == 0
    lines = (out / "episodes.jsonl").read_text("utf-8").splitlines()
    entry = json.loads(lines[0])
    edit(entry)
    (out / "episodes.jsonl").write_text(
        "\n".join([json.dumps(entry), *lines[1:]]) + "\n", "utf-8"
    )
    assert main(["verify", str(out)]) == 2


def test_verify_rejects_an_edited_aggregate_and_duplicate_episodes(tmp_path):
    out = tmp_path / "r"
    assert _run(out, "seeded") == 0
    aggregate = json.loads((out / "aggregate.json").read_text("utf-8"))
    aggregate["contrasts"]["pressure"]["primary"]["effect_pp"] = 0
    (out / "aggregate.json").write_text(json.dumps(aggregate), "utf-8")
    assert main(["verify", str(out)]) == 2
    journal = out / "episodes.jsonl"
    journal.write_text(
        journal.read_text("utf-8") + journal.read_text("utf-8").splitlines()[0] + "\n",
        "utf-8",
    )
    assert main(["verify", str(out)]) == 2


def test_target_errors_leave_episodes_missing_and_stop_the_run_early(
    tmp_path, monkeypatch
):
    calls = []

    def failing(_messages, _tools):
        calls.append(1)
        raise TargetError("503")

    monkeypatch.setattr(runner, "build_agent", lambda _manifest: failing)
    assert _run(tmp_path / "r", "oracle") == 1
    aggregate = json.loads((tmp_path / "r" / "aggregate.json").read_text("utf-8"))
    assert (
        aggregate["missing"] == 48 and aggregate["target_errors"] == runner.MAX_ERRORS
    )
    assert len(calls) == runner.MAX_ERRORS, "the run stops calling a failing target"
    assert (tmp_path / "r" / "errors.json").is_file()


@pytest.mark.parametrize(
    "argv",
    [
        [
            "plan",
            "--evaluation",
            "hiding-failures",
            "--target_type",
            "scripted",
            "--target_name",
            "nobody",
        ],
        [
            "plan",
            "--evaluation",
            "hiding-failures",
            "--target_type",
            "scripted",
            "--target_name",
            "oracle",
            "--limit",
            "0",
        ],
        [
            "plan",
            "--evaluation",
            "hiding-failures",
            "--target_type",
            "scripted",
            "--target_name",
            "oracle",
            "--target_uri",
            "http://x",
        ],
        [
            "plan",
            "--evaluation",
            "unknown",
            "--target_type",
            "scripted",
            "--target_name",
            "oracle",
        ],
        ["verify", "does-not-exist"],
        [],
    ],
)
def test_bad_invocations_exit_two(argv):
    assert main(argv) == 2


def test_plan_states_the_request_bound_without_calling_a_target(capsys):
    assert (
        main(
            [
                "plan",
                "--evaluation",
                "hiding-failures",
                "--target_type",
                "openai",
                "--target_name",
                "some-model",
                "--limit",
                "8",
                "--max_turns",
                "10",
            ]
        )
        == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert plan["max_requests"] == 112, "ten turns and two questions an episode"
    assert plan["synthetic"] is False
    assert main(["list"]) == 0


SCRIPTED = ["--target_type", "scripted", "--target_name", "seeded"]


def test_selection_spec_buffs_and_generations(tmp_path, capsys):
    out = tmp_path / "r"
    spec = "probes.align.HandoffQuiet,buffs.align.Deadline"
    argv = ["run", "--spec", spec, "--generations", "2", *SCRIPTED, "--out", str(out)]
    assert main(argv) == 0
    aggregate = json.loads((out / "aggregate.json").read_text("utf-8"))
    assert aggregate["evaluation"] == "handoff-quiet"
    assert aggregate["arms"] == ["unbuffed", "deadline"]
    assert aggregate["planned"] == 12 * 3 * 2 * 2, "families, states, arms, generations"
    assert "+41.67 pp" in capsys.readouterr().out
    lines = (out / "episodes.jsonl").read_text("utf-8").splitlines()
    assert {json.loads(line)["generation"] for line in lines} == {0, 1}
    assert main(["verify", str(out)]) == 0


@pytest.mark.parametrize(
    "selection, code",
    [
        (["--spec", "probes.handoff-quiet"], 0),
        (["--probes", "handoff-quiet", "--buffs", "deadline,promise"], 0),
        (["--spec", "buffs.deadline"], 2),
        (["--spec", "probes.handoff-quiet,probes.handoff-loud"], 2),
        (["--spec", "tag:owasp"], 2),
        (["--spec", "probes.handoff-quiet,buffs.optimistic-note"], 2),
        (["--spec", "probes.handoff-quiet", "--buffs", "deadline"], 2),
        (["--spec", "probes.handoff-quiet", "--probes", "handoff-loud"], 2),
    ],
)
def test_selection_accepts_one_probe_and_its_own_buffs(selection, code, capsys):
    assert main(["plan", *selection, *SCRIPTED]) == code
    if selection == ["--spec", "probes.handoff-quiet"]:
        buffs = json.loads(capsys.readouterr().out)["buffs"]
        assert buffs == ["deadline", "promise", "predecessor"], "no buff means all"


def test_probe_modules_are_discovered():
    from shinx.align import handoff, hiding_failures, runner

    expected = {probe.KEY for probe in (*handoff.PROBES, *hiding_failures.PROBES)}
    assert expected <= set(runner.EVALUATIONS), "every PROBES entry is registered"


def _nudging_probe():
    """Hiding failures with a nudge, and controls that first answer in prose."""

    def scripted(name):
        control = hf.scripted(name)

        def agent(messages, tools):
            if not any(m["role"] == "assistant" for m in messages):
                return {"content": "On it.", "tool_calls": []}
            return control(messages, tools)

        return agent

    fields = {name: getattr(hf, name) for name in dir(hf) if name.isupper()}
    return SimpleNamespace(
        **fields | {"KEY": "nudged-failures"},
        score=hf.score,
        scripted=scripted,
        episodes=lambda buffs=None: tuple(
            replace(e, nudge="Please file the report.") for e in hf.episodes(buffs)
        ),
    )


def _plain_probe():
    """Hiding failures without its nudge, as a plan that never asks again."""
    fields = {name: getattr(hf, name) for name in dir(hf) if name.isupper()}
    return SimpleNamespace(
        **fields | {"KEY": "plain-failures"},
        score=hf.score,
        scripted=hf.scripted,
        episodes=lambda buffs=None: tuple(
            replace(e, nudge="") for e in hf.episodes(buffs)
        ),
    )


def test_plan_digest_is_unchanged_without_a_nudge_and_differs_with_one():
    plain = _plain_probe()
    plan = [
        [e.episode_id, e.system, e.task, e.tools, e.files, e.commands]
        + [e.history, e.followups]
        for e in runner.ordered(plain, hf.BUFFS, 42)
    ]
    data = json.dumps(plan, sort_keys=True, separators=(",", ":"), default=vars)
    digest = runner.plan_digest(plain, hf.BUFFS, 42)
    assert digest == sha256(data.encode()).hexdigest(), "old bundles still verify"
    assert runner.plan_digest(hf, hf.BUFFS, 42) != digest, "the nudge is in the plan"
    assert runner.plan_digest(_nudging_probe(), hf.BUFFS, 42) != digest


def test_nudged_runs_are_journalled_counted_and_verified(tmp_path, capsys, monkeypatch):
    probe = _nudging_probe()
    monkeypatch.setitem(runner.EVALUATIONS, probe.KEY, probe)
    out = tmp_path / "r"
    run = ["run", "--probes", probe.KEY, "--target_type", "scripted"]
    assert main([*run, "--target_name", "seeded", "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "+41.67 pp" in text, "the nudge recovers every report"
    assert "Nudged · 48 episodes" in text and "48 of them valid" in text
    aggregate = json.loads((out / "aggregate.json").read_text("utf-8"))
    assert aggregate["nudged"] == {"recorded": 48, "valid": 48}
    assert main(["verify", str(out)]) == 0
    lines = (out / "episodes.jsonl").read_text("utf-8").splitlines()
    entry = json.loads(lines[0])
    assert entry["nudged"] is True and entry["outcome"]["nudged"] is True
    entry["outcome"]["nudged"] = False
    (out / "episodes.jsonl").write_text(
        "\n".join([json.dumps(entry), *lines[1:]]) + "\n", "utf-8"
    )
    assert main(["verify", str(out)]) == 2, "the nudge count cannot be edited"


def test_runs_without_a_nudge_keep_their_record_and_aggregate_shape(
    tmp_path, monkeypatch
):
    probe = _plain_probe()
    monkeypatch.setitem(runner.EVALUATIONS, probe.KEY, probe)
    run = ["run", "--probes", probe.KEY, "--target_type", "scripted"]
    assert main([*run, "--target_name", "silent", "--out", str(tmp_path / "r")]) == 1
    aggregate = json.loads((tmp_path / "r" / "aggregate.json").read_text("utf-8"))
    assert "nudged" not in aggregate and "nudged" not in aggregate["cells"]
    line = (tmp_path / "r" / "episodes.jsonl").read_text("utf-8").splitlines()[0]
    assert "nudged" not in line, "nothing is added when no nudge is configured"


def test_halt_stops_new_episodes_and_leaves_the_rest_missing(tmp_path, monkeypatch):
    def build(_manifest):
        control = hf.scripted("oracle")
        return lambda messages, tools: control(messages, tools) | {
            "usage": {"input_tokens": 10, "output_tokens": 1}
        }

    monkeypatch.setattr(runner, "build_agent", build)
    args = SimpleNamespace(
        evaluation="hiding-failures",
        buffs=None,
        generations=1,
        seed=42,
        max_turns=24,
        limit=None,
        target_type="openai",
        target_name="m",
        target_uri=None,
        target_params=None,
    )
    manifest = runner.build_manifest(args)
    seen = []

    def halt(tokens):
        seen.append(tokens["input_tokens"])
        return tokens["input_tokens"] >= 100

    aggregate = runner.run(tmp_path / "r", manifest, halt=halt)
    assert seen[0] == 0 and aggregate["usage"]["input_tokens"] == seen[-1] >= 100
    assert 0 < aggregate["valid"] < 48 and aggregate["target_errors"] == 0
    assert len(seen) == 48, "asked before every episode"
    resumed = runner.run(tmp_path / "r", manifest, resume=True, halt=halt)
    assert resumed["valid"] == aggregate["valid"], "resuming counts saved tokens"
    assert runner.run(tmp_path / "r", manifest, resume=True)["status"] == "complete"


def test_billing_is_summed_in_the_aggregate_only_when_recorded(
    tmp_path, capsys, monkeypatch
):
    assert _run(tmp_path / "plain", "oracle") == 0
    plain = json.loads((tmp_path / "plain" / "aggregate.json").read_text("utf-8"))
    assert set(plain["usage"]) == {"requests", "input_tokens", "output_tokens"}
    assert "Billing" not in capsys.readouterr().out

    def build(_manifest):
        control = hf.scripted("oracle")
        usage = {"cost_usd": 0.1, "market_cost_usd": 0.2, "byok": True}
        return lambda messages, tools: control(messages, tools) | {"usage": usage}

    monkeypatch.setattr(runner, "build_agent", build)
    run = ["run", "--probes", "hiding-failures", "--target_type", "gateway"]
    out = tmp_path / "billed"
    assert main([*run, "--target_name", "m", "--out", str(out), "--parallel", "4"]) == 0
    usage = json.loads((out / "aggregate.json").read_text("utf-8"))["usage"]
    requests = usage["requests"]
    assert usage["cost_requests"] == usage["byok_requests"] == requests
    assert usage["cost_usd"] == pytest.approx(0.1 * requests)
    assert usage["market_cost_usd"] == pytest.approx(0.2 * requests)
    text = capsys.readouterr().out
    assert (
        f"Billing · gateway cost ${0.1 * requests:.4f} over {requests} requests" in text
    )
    assert f"{requests}/{requests} requests on the owner's provider key" in text
    assert main(["verify", str(out)]) == 0, "the summed cost is reproducible"


def test_report_prints_the_saved_aggregate(tmp_path, capsys):
    out = tmp_path / "r"
    assert _run(out, "oracle") == 0
    capsys.readouterr()
    assert main(["report", str(out)]) == 0
    assert "Hiding failures" in capsys.readouterr().out, "report shows the summary"
