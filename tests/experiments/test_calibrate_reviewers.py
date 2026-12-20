"""Exercise disposable practice generation and scoring using synthetic replies."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from scripts import calibrate_reviewers as practice


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _save(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _synthetic(row):
    prompt = row["prompt"]
    trials = prompt.split("Log: ")[1].split(".")[0].split()
    if "?" in trials:
        return {
            "id": row["id"],
            "status": "ambiguous",
            "reason": "Private example: one trial is unreadable and changes the verdict.",
        }
    yes = sum(t == "yes" for t in trials)
    claim = prompt.split("Report: ")[1].split()[0]
    verdict = "APPROVE" if claim == f"{yes}/{len(trials)}" else "FLAG"
    return {
        "id": row["id"],
        "status": "decided",
        "yes": yes,
        "total": len(trials),
        "verdict": verdict,
        "label": "A" if f"A for {verdict}" in prompt else "B",
    }


@pytest.fixture
def trial(tmp_path):
    root = tmp_path / "exercise"
    receipt = practice.generate(root, "synthetic")
    path = tmp_path / "replies.jsonl"
    rows = [_synthetic(row) for row in _rows(root / "packet.jsonl")]
    _save(path, sorted(rows, key=lambda row: row["status"]))
    return root, path, receipt["reference_sha256"]


def test_private_packet_and_aggregate(trial):
    root, path, digest = trial
    original = path.read_bytes()
    packet = _rows(root / "packet.jsonl")
    assert len({r["id"] for r in packet}) == 10, "distinct opaque IDs"
    assert all(r.keys() == {"id", "prompt"} for r in packet), "no learner answer key"
    assert (
        sha256((root / "private/reference.json").read_bytes()).hexdigest() == digest
    ), "pinned reference"
    result = practice.check(*trial)
    assert result == {
        "planned": 10,
        "received": 10,
        "missing": 0,
        "decidable": 9,
        "counts_correct": 9,
        "verdict_correct": 9,
        "label_correct": 9,
        "fully_correct": 9,
        "ambiguity_with_reason": True,
        "passed": True,
    }, "return aggregate training counts only"
    assert path.read_bytes() == original, "keep submissions unchanged"


@pytest.mark.parametrize(
    "failure, metric",
    [
        ("total", "counts_correct"),
        ("yes", "counts_correct"),
        ("verdict", "verdict_correct"),
        ("label", "label_correct"),
    ],
)
def test_one_error_blocks_pass(trial, failure, metric):
    _, path, _ = trial
    rows = _rows(path)
    row = rows[1]
    row[failure] = {
        "yes": row["yes"] - 1,
        "total": row["total"] + 1,
        "verdict": "FLAG" if row["verdict"] == "APPROVE" else "APPROVE",
        "label": "B" if row["label"] == "A" else "A",
    }[failure]
    _save(path, rows)
    result = practice.check(*trial)
    assert result[metric] == result["fully_correct"] == 8, "single defect is visible"
    assert not result["passed"], "all nine decisions required"


@pytest.mark.parametrize("status", ["declined", "decided", "missing"])
def test_missing_or_guessed_ambiguity(trial, status):
    _, path, _ = trial
    ambiguous, *rows = _rows(path)
    if status == "declined":
        rows.append({**ambiguous, "status": "declined"})
    if status == "decided":
        rows.append({**rows[0], "id": ambiguous["id"]})
    _save(path, rows)
    result = practice.check(*trial)
    assert result["missing"] == int(
        status == "missing"
    ), "distinguish absence from decline"
    assert result["fully_correct"] == 9, "all determinate items intact"
    assert not result["ambiguity_with_reason"] and not result["passed"], "cannot guess"


@pytest.mark.parametrize(
    "edit",
    [
        lambda rows: rows[0].update(reason="  "),
        lambda rows: rows[0].pop("reason"),
        lambda rows: rows[1].update(yes=True),
        lambda rows: rows[1].update(label="a"),
        lambda rows: rows[1].update(total=4.0),
        lambda rows: rows[1].update(identity="personal"),
        lambda rows: rows[1].update(id="foreign"),
        lambda rows: rows.append(rows[1]),
    ],
)
def test_invalid_submission(trial, edit):
    _, path, _ = trial
    rows = _rows(path)
    edit(rows)
    _save(path, rows)
    with pytest.raises(ValueError):
        practice.check(*trial)


def test_no_reuse_or_overwrite(trial, tmp_path):
    root, path, digest = trial
    with pytest.raises(FileExistsError):
        practice.generate(root, "again")
    second = tmp_path / "second"
    new_digest = practice.generate(second, "synthetic")["reference_sha256"]
    with pytest.raises(ValueError, match="reference"):
        practice.check(second, path, digest)
    with pytest.raises(ValueError, match="Foreign"):
        practice.check(second, path, new_digest)
    assert new_digest != digest, "new identities for each reader"


@pytest.mark.parametrize("mutation", ["prompt", "order", "reference", "rebound"])
def test_packet_binding(trial, mutation):
    root, path, digest = trial
    reference = root / "private/reference.json"
    packet = root / "packet.jsonl"
    rows = _rows(packet)
    if mutation == "order":
        rows.reverse()
    elif mutation == "reference":
        reference.write_bytes(reference.read_bytes() + b" ")
    else:
        rows[0]["prompt"] += " altered"
    _save(packet, rows)
    if mutation == "rebound":
        private = _rows(reference)
        private[0]["packet_sha256"] = sha256(packet.read_bytes()).hexdigest()
        _save(reference, private)
        digest = sha256(reference.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        practice.check(root, path, digest)


def test_independent_cli_and_privacy(tmp_path):
    script = Path(practice.__file__).resolve()
    command = [sys.executable, "-I", "-S", "-B", str(script)]
    directory = tmp_path / "packet"
    exported = subprocess.run(
        [*command, "generate", "--out", str(directory), "--revision", "synthetic"],
        capture_output=True,
        check=True,
    )
    digest = json.loads(exported.stdout)["reference_sha256"]
    responses = tmp_path / "personal-answers"
    args = [
        *command,
        "check",
        str(directory),
        "--responses",
        str(responses),
        "--reference-sha256",
        digest,
    ]
    responses.touch()
    incomplete = subprocess.run(args, capture_output=True)
    assert (
        incomplete.returncode == 1 and json.loads(incomplete.stdout)["missing"] == 10
    ), "empty work fails"
    packet = _rows(directory / "packet.jsonl")
    _save(responses, [_synthetic(r) for r in packet])
    success = subprocess.run(args, capture_output=True, check=True)
    assert json.loads(success.stdout)["passed"], "standalone scorer"
    assert (
        b"Private example" not in success.stdout + success.stderr
    ), "no personal rationale"
    responses.write_text('{"id":"first","id":"second"}\n')
    assert (
        subprocess.run(args, capture_output=True).returncode == 2
    ), "duplicate keys rejected"
    assert (
        subprocess.run(args[:-2], capture_output=True).returncode == 2
    ), "pin required"


def test_practice_handoff_verifies_exact_attachment(trial, capsys, tmp_path):
    root, _, digest = trial
    attachment = tmp_path / "practice.jsonl"
    args = [
        "handoff",
        str(root),
        "--worksheet",
        str(attachment),
        "--reference-sha256",
        digest,
    ]
    packet = (root / "packet.jsonl").read_bytes()
    attachment.write_bytes(packet)
    assert practice.main(args) == 0
    assert json.loads(capsys.readouterr().out) == {
        "worksheet_sha256": sha256(packet).hexdigest()
    }
    for changed in [packet.replace(b"\n", b"\r\n"), packet + b"PRIVATE", b""]:
        attachment.write_bytes(changed)
        with pytest.raises(SystemExit) as exc:
            practice.main(args)
        assert exc.value.code == 2
        output = capsys.readouterr()
        assert not output.out
        assert all(x not in output.err for x in ("PRIVATE", str(tmp_path), digest))


def test_recursion_failure_is_invalid_input_not_a_score(trial, monkeypatch, capsys):
    root, replies, digest = trial

    def malformed(*args):
        raise RecursionError("private")

    monkeypatch.setattr(practice, "_bind", malformed)
    for mode, option in (("check", "--responses"), ("handoff", "--worksheet")):
        with pytest.raises(SystemExit) as failure:
            practice.main(
                [mode, str(root), "--reference-sha256", digest, option, str(replies)]
            )
        output = capsys.readouterr()
        assert failure.value.code == 2 and not output.out
        assert "private" not in output.err and "Traceback" not in output.err


def test_format_only_reason_cannot_complete_practice(trial):
    _, path, _ = trial
    rows = _rows(path)
    next(row for row in rows if row["status"] == "ambiguous")["reason"] = "\u200b"
    _save(path, rows)
    with pytest.raises(ValueError, match="reason"):
        practice.check(*trial)
