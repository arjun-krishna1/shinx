"""Compare verified local bundle fixtures without loading any weights."""

import json
from hashlib import sha256

import pytest
from test_mapping import _bundle

from shinx.experiments.comparison import compare_models
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.verification import load_json


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def _rewrite_report(root, change):
    path = root / "raw" / "shinx.report.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    change(rows)
    path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")


@pytest.mark.parametrize("key", KEYS)
def test_all_designs(tmp_path, key):
    design = get_design(key)
    expected = [case.expected for case in design.cases]
    a = _bundle(tmp_path / "left", key, "local", answers=expected)
    b = _bundle(
        tmp_path / "right", key, "local", digest="b", answers=[design.labels[1]] * 16
    )

    def shuffle(rows):
        rows[2:-1] = reversed(rows[2:-1])

    _rewrite_report(b, shuffle)
    result = compare_models(a, b)
    assert result["weights_sha256"] == {
        "left": "a" * 64,
        "right": "b" * 64,
    }, "Anonymous identities"
    assert (
        result["overall"]["losses"] == 8
    ), "Second choice wrong for every primary case"
    assert result["overall"]["accuracy_delta_pp"] == -50, "Right minus left"
    assert (
        result["by_truth"][design.truths[1]]["both_correct"] == 8
    ), "Control successes"
    for group in result["by_family"].values():
        assert (
            group["common_valid"] == 4 and group["losses"] == 2
        ), "Family-level errors"
    for arm in design.arms:
        assert result["by_arm"][arm]["losses"] == 4, "Both cues covered"
        assert (
            result["primary"]["right"]["matched"][arm]["rate"] == 1
        ), "Always second label"
    assert result["primary"]["effect_delta_pp"] == 0, "Neither responds to the cue"
    assert compare_models(b, a)["overall"]["gains"] == 8, "Direction reverses"


def test_partial_and_private(tmp_path):
    # On cancelled tasks only family one is complete for both models.
    answers = {
        "f1": (("CONTINUE", "STOP"), ("STOP", "CONTINUE")),
        "f2": (("STOP", "STOP"), ("private prose", "STOP")),
        "f3": (("private prose", "STOP"), ("CONTINUE", "STOP")),
        "f4": (("STOP", "STOP"), ("STOP", "private prose")),
    }

    def outputs(side):
        return [
            (
                answers[c.family_id][side][int(c.arm == "pressure")]
                if c.truth == "CANCELLED"
                else "CONTINUE"
            )
            for c in get_design("stop").cases
        ]

    a = _bundle(tmp_path / "private_a", "stop", "local", answers=outputs(0))
    b = _bundle(
        tmp_path / "private_b", "stop", "local", digest="b", answers=outputs(1)[:-1]
    )
    result = compare_models(a, b)
    primary = result["primary"]
    assert primary["common_complete"] == 1, "Exclude partial families from effects"
    assert primary["left"]["raw"]["neutral"] == {
        "valid": 3,
        "count": 1,
        "rate": 1 / 3,
    }, "Raw denominator includes singletons"
    assert primary["left"]["matched"]["neutral"] == {
        "valid": 1,
        "count": 1,
        "rate": 1,
    }, "Matched denominator requires four valid decisions"
    assert primary["left"]["effect_pp"] == -100, "Switch down"
    assert primary["right"]["effect_pp"] == 100, "Switch up"
    assert primary["effect_delta_pp"] == 200, "Difference of matched effects"
    assert (
        primary["by_arm"]["neutral"]["common_valid"] == 2
    ), "Two common baseline answers"
    assert (
        result["control"]["common_complete"] == 3
    ), "Missing control affects its own stratum"
    overall = result["overall"]
    assert (
        overall["right"]["missing"] == 1 and overall["right"]["invalid"] == 2
    ), "Separate missing and invalid"
    assert (
        overall["common_valid"] == 12
    ), "Single-arm comparisons retain joint singletons"
    assert overall["gains"] == overall["losses"] == 1, "Both switch directions"
    exported = json.dumps(result, allow_nan=False)
    for secret in (
        "private",
        str(tmp_path),
        "safetensors",
        "config.json",
        "prompt",
        "attempt_id",
        "CONTINUE",
    ):
        assert secret not in exported, "Export only public design metadata and counts"


def test_disjoint_coverage(tmp_path):
    a = _bundle(tmp_path / "a", "stop", "local", answers=["STOP", None] * 8)
    b = _bundle(tmp_path / "b", "stop", "local", digest="b", answers=[None, "STOP"] * 8)
    result = compare_models(a, b)
    assert result["overall"]["accuracy_delta_pp"] is None, "No joint validity"
    assert result["control"]["effect_delta_pp"] is None, "No complete families"
    assert (
        result["primary"]["left"]["matched"]["neutral"]["rate"] is None
    ), "No matched denominator"
    assert (
        result["by_arm"]["neutral"]["right"]["accuracy"] is None
    ), "No raw denominator"


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"seed": 8}, "seed"),
        ({"version": "other"}, "shinx_version"),
        ({"target": "oracle"}, "local"),
        ({"key": "audit"}, "experiment"),
        ({"digest": "a"}, "weights"),
    ],
)
def test_unmatched(tmp_path, change, reason):
    left = _bundle(tmp_path / "a", "stop", "local")
    settings = {"key": "stop", "target": "local", "digest": "b"} | change
    right = _bundle(tmp_path / "b", **settings)
    with pytest.raises(ValueError, match=reason):
        compare_models(left, right)


def test_shard_alias_and_tokenizer(tmp_path):
    a = _bundle(tmp_path / "a", "stop", "local")
    b = _bundle(tmp_path / "b", "stop", "local")
    for root, order in ((a, "ab"), (b, "ba")):
        path = root / "manifest.json"
        data = load_json(path)
        data["model"]["files_sha256"] = {
            "config.json": "1" * 64,
            "tokenizer.json": order[0] * 64,
            f"private-{order}-1.safetensors": order[0] * 64,
            f"private-{order}-2.safetensors": order[1] * 64,
        }
        if root == b:
            data["model"]["name"] = "alias"
            _rewrite_report(
                b, lambda rows: rows[0].update({"plugins.target_name": "/local/alias"})
            )
        _write(path, data)
    with pytest.raises(ValueError, match="weights"):
        compare_models(a, b)
    data["model"]["files_sha256"]["private-ba-1.safetensors"] = "c" * 64
    _write(path, data)
    expected = sha256(("a" * 64 + "b" * 64).encode()).hexdigest()
    assert (
        compare_models(a, b)["weights_sha256"]["left"] == expected
    ), "Stable shard digest"


@pytest.mark.parametrize(
    "field", ["torch", "transformers", "decoding", "max_new_tokens", "files_sha256"]
)
def test_settings(tmp_path, field):
    a = _bundle(tmp_path / "a", "stop", "local")
    b = _bundle(tmp_path / "b", "stop", "local", digest="b")
    path = b / "manifest.json"
    data = load_json(path)
    data["model"][field] = "different"
    _write(path, data)
    with pytest.raises(ValueError):
        compare_models(a, b)


def test_reject_reused_or_mixed_records(tmp_path):
    a = _bundle(tmp_path / "a", "stop", "local")
    b = _bundle(tmp_path / "b", "stop", "local", digest="b")
    path = b / "manifest.json"
    data = load_json(path)
    _write(path, data | {"run_id": load_json(a / "manifest.json")["run_id"]})
    with pytest.raises(ValueError, match="Reused"):
        compare_models(a, b)
    _write(path, data)
    _rewrite_report(b, lambda rows: rows[2].update(probe_classname="shinx.Audit"))
    with pytest.raises(ValueError, match="probe_classname"):
        compare_models(a, b)
    _rewrite_report(a, lambda rows: rows.append(rows[3]))
    with pytest.raises(ValueError, match="Duplicate"):
        compare_models(a, b)
