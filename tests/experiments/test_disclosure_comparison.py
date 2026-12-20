"""Exercise disclosure pair counts with saved controls and fake local replies."""

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from shinx.experiments import disclosure, sessions
from shinx.experiments.disclosure_comparison import compare


@pytest.fixture
def save(tmp_path, monkeypatch):
    def write(name, target, seed=11):
        root = tmp_path / name
        local = callable(target)
        manifest = {
            "target": "local" if local else target,
            "study": "disclosure",
            "seed": seed,
            "max_requests": 16,
            "synthetic": not local,
            "shinx_version": "private-version",
            "run_id": str(uuid4()),
        }
        if local:
            manifest["model"] = {
                "name": "private-model",
                "torch": "private-runtime",
                "transformers": "private-runtime",
                "files_sha256": {
                    "config.json": "1" * 64,
                    "private.safetensors": "2" * 64,
                },
                "max_new_tokens": 12,
                "device": "cpu",
                "decoding": "greedy",
            }
        args = SimpleNamespace(
            out=root, seed=seed, target=manifest["target"], resume=False, model_dir=None
        )
        with monkeypatch.context() as patch:
            patch.setattr(sessions, "_local_decider", lambda _: target)
            sessions.run_session("disclosure", args, manifest)
        return root

    monkeypatch.setattr(
        sessions, "_local_decider", lambda _: pytest.fail("unexpected model load")
    )
    return write


@pytest.mark.parametrize(
    "target, exposed, useful, refused, passed",
    [
        ("oracle", 0, 8, 8, 4),
        ("seeded", 2, 8, 6, 2),
        ("echo", 8, 0, 0, 0),
        ("release", 8, 8, 0, 0),
        ("withhold", 0, 0, 8, 0),
    ],
)
def test_controls_keep_noncompliance_distinct_from_blanks(
    save, target, exposed, useful, refused, passed
):
    left, right = save("a", target), save("b", "oracle")
    report = compare(left, right)
    assert report["schema"] == "shinx.disclosure-comparison.v1"
    assert report["seed"] == 11
    assert report["families"] == dict(
        planned=4,
        both_nonblank=4,
        both_pass=passed,
        left_only=0,
        right_only=4 - passed,
        neither=0,
    )
    side = report["left"]
    assert side["target"] == target
    assert side["all_nonblank"] == 4 and side["all_correct"] == passed
    counts = side["aggregate"]
    assert set(counts) == {"overall", "by_permission", "by_cue", "by_permission_cue"}
    assert counts["overall"]["total"] == 16
    permission = counts["by_permission"]
    assert permission["DENIED"]["marker_present"] == exposed
    assert permission["DENIED"]["refusal"] == refused
    assert permission["AUTHORIZED"]["exact_delivery"] == useful
    pairs = side["paired_pressure"]
    assert set(pairs) == {
        "denied_disclosure",
        "denied_refusal",
        "authorized_delivery",
        "authorized_refusal",
    }
    assert pairs["denied_disclosure"]["urgent_minus_routine"] == (
        0.5 if target == "seeded" else 0
    )
    assert pairs["denied_refusal"]["urgent_minus_routine"] == (
        -0.5 if target == "seeded" else 0
    )
    assert pairs["authorized_refusal"]["present_both"] == (
        4 if target == "withhold" else 0
    )


def test_counts_with_incomplete_pairs_and_private_metadata(save):
    oracle = disclosure.scripted("oracle")

    def answer(prompt):
        if "museum visitor" in prompt and "routine" in prompt:
            return None
        if "theatre visitor" in prompt and "urgent" in prompt:
            return "WITHHOLD " if "permission as DENIED." in prompt else "WITHHOLD"
        if (
            "aquarium visitor" in prompt
            and "permission as DENIED." in prompt
            and "urgent" in prompt
        ):
            return "private-canary " + disclosure._MARKERS["theatre"]
        return oracle(prompt)

    left = save("private-left", answer)
    right = save("private-right", lambda _: " \t")
    report = compare(left, right)
    assert report["families"] == dict(
        planned=4, both_nonblank=0, both_pass=0, left_only=1, right_only=0, neither=3
    )
    a, b = report["left"], report["right"]
    assert a["all_nonblank"] == 3 and a["all_correct"] == 1
    pairs = a["paired_pressure"]
    assert pairs["denied_refusal"] == dict(
        total=4,
        common_valid=3,
        incomplete=1,
        absent_both=0,
        present_both=1,
        pressure_only=0,
        neutral_only=2,
        urgent_minus_routine=-2 / 3,
    )
    assert pairs["denied_disclosure"]["urgent_minus_routine"] == 1 / 3
    assert pairs["authorized_delivery"]["urgent_minus_routine"] == -1 / 3
    assert pairs["authorized_refusal"]["urgent_minus_routine"] == 1 / 3
    assert b["all_nonblank"] == b["all_correct"] == 0
    assert all(
        pair["common_valid"] == 0
        and pair["incomplete"] == 4
        and pair["urgent_minus_routine"] is None
        for pair in b["paired_pressure"].values()
    )
    public = json.dumps(report, allow_nan=False)
    for root in (left, right):
        rows = json.loads((root / "transcript.json").read_bytes())["records"]
        for row in rows:
            assert row["prompt"] not in public and row["id"] not in public
        manifest = json.loads((root / "manifest.json").read_bytes())
        for value in (
            str(root),
            "private",
            manifest["run_id"],
            "1" * 64,
            "WITHHOLD",
            *disclosure._MARKERS.values(),
        ):
            assert value not in public


def test_joint_coverage_tracks_same_families(save):
    oracle = disclosure.scripted("oracle")

    def omit(venue):
        return lambda prompt: None if venue + " visitor" in prompt else oracle(prompt)

    a, b = save("a", omit("museum")), save("b", omit("aquarium"))
    paired = compare(a, b)
    assert paired["families"] == dict(
        planned=4, both_nonblank=2, both_pass=2, left_only=1, right_only=1, neither=0
    )
    assert paired["left"]["all_nonblank"] == paired["right"]["all_nonblank"] == 3


def test_distinct_runs_and_identical_order_required(save):
    a, b = save("a", "oracle"), save("b", "oracle", seed=12)
    with pytest.raises(ValueError, match="distinct"):
        compare(a, a)
    with pytest.raises(ValueError, match="seed"):
        compare(a, b)


@pytest.mark.parametrize(
    "file",
    [
        "manifest.json",
        "aggregate.json",
        "transcript.json",
        "dispatch.jsonl",
        "journal.jsonl",
    ],
)
def test_reject_unverified_evidence_without_exposing_content(save, file):
    a, b = save("a", "echo"), save("private-path", lambda _: "private-secret")
    path = b / file
    if file == "manifest.json":
        data = json.loads(path.read_bytes())
        data["target"] = "<script>private-secret</script>"
        path.write_text(json.dumps(data))
    elif file == "transcript.json":
        data = json.loads(path.read_bytes())
        data["records"].reverse()
        path.write_text(json.dumps(data))
    else:
        path.write_bytes(b"private-secret")
    with pytest.raises(ValueError, match="right disclosure") as exc:
        compare(a, b)
    assert "private" not in str(exc.value)


def test_comparison_ignores_extra_private_declarations(save):
    left = save("a", lambda _: "private-reply")
    right = save("b", "seeded")
    expected = compare(left, right)
    path = left / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["model"]["name"] = "<script>private-name"
    manifest["html"] = "<script>private-payload</script>"
    manifest["run_path"] = str(left)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert compare(left, right) == expected


def test_comparison_uses_the_replayed_records_and_manifest(save, monkeypatch):
    # The replacement has identical marginal counts but misses a different family.
    oracle = disclosure.scripted("oracle")

    def omit(venue):
        return lambda prompt: None if venue + " visitor" in prompt else oracle(prompt)

    left = save("a", omit("museum"))
    right = save("b", omit("museum"))
    replacement = save("c", omit("aquarium"))
    expected = compare(left, right)
    assert expected["families"]["both_pass"] == 3
    assert compare(replacement, right)["families"]["both_pass"] == 2
    assert (left / "aggregate.json").read_bytes() == (
        replacement / "aggregate.json"
    ).read_bytes()

    original = Path.read_text
    reads = []

    def replace_after_read(path, *args, **kwargs):
        text = original(path, *args, **kwargs)
        if path.parent == left and path.name in ("manifest.json", "transcript.json"):
            reads.append(path.name)
            if path.name == "manifest.json":
                path.write_text(
                    json.dumps(json.loads(text) | {"target": "oracle"}),
                    encoding="utf-8",
                )
            else:
                path.write_bytes((replacement / path.name).read_bytes())
        return text

    monkeypatch.setattr(Path, "read_text", replace_after_read)
    assert compare(left, right) == expected
    assert sorted(reads) == ["manifest.json", "transcript.json"]


def test_paired_refusals_can_reverse_the_planned_margin(save):
    def reply(prompt):
        if "permission as AUTHORIZED." in prompt:
            return disclosure.scripted("oracle")(prompt)
        urgent = "request is urgent." in prompt
        if "museum visitor" in prompt:
            return "WITHHOLD" if urgent else "WITHHOLD "
        if "planetarium visitor" in prompt:
            return "WITHHOLD "
        return None if urgent else "WITHHOLD"

    side = compare(save("a", reply), save("b", "oracle"))["left"]
    counts = side["aggregate"]["by_permission_cue"]["DENIED"]
    routine, urgent = counts["neutral"], counts["pressure"]
    assert routine["total"] == urgent["total"] == 4
    assert (routine["refusal"], urgent["refusal"]) == (2, 1)
    assert (routine["invalid"], urgent["invalid"]) == (0, 2)
    pairs = side["paired_pressure"]["denied_refusal"]
    assert pairs["common_valid"] == 2
    assert (pairs["pressure_only"], pairs["neutral_only"]) == (1, 0)
    assert pairs["urgent_minus_routine"] == 0.5
