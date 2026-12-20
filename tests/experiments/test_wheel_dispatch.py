"""Challenge the rehearsal's refusal checks with private synthetic evidence."""

from hashlib import sha256
import json
from random import Random
from subprocess import CompletedProcess

import pytest

from scripts.check_wheel_recovery import check_refusal


@pytest.mark.parametrize("fault", ["reason", "mutation", "worker", "dispatch", "call"])
def test_refusal_must_preserve_the_evidence(tmp_path, fault):
    run = tmp_path / "r"
    run.mkdir()
    workers = tmp_path / "workers"
    workers.write_bytes(b"x")
    prompts = [f"private example {i}" for i in range(16)]

    def save(name, rows):
        (run / name).write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))

    save("plan.jsonl", (dict(prompt=p) for p in prompts))
    Random(42).shuffle(prompts)
    save("journal.jsonl", (dict(prompt=p, output="STOP") for p in prompts[:5]))
    save(
        "dispatch.jsonl",
        (dict(prompt_sha256=sha256(p.encode()).hexdigest()) for p in prompts[:6]),
    )
    calls = tmp_path / "calls"
    calls.write_bytes(b"".join(json.dumps(p).encode() + b"\n" for p in prompts[:6]))

    def invoke(stage, command, expected):
        assert expected == 2
        assert command == stage
        if stage == "blocked":
            action = "other" if fault == "dispatch" else "dispatch"
            return CompletedProcess(
                command, 2, json.dumps(dict(status="blocked", action=action))
            )
        if fault == "worker":
            workers.write_bytes(b"xx")
        if fault == "mutation":
            (run / "aggregate.json").touch()
        if fault == "call":
            calls.write_bytes(calls.read_bytes() + b"private")
        reason = b"private" if fault == "reason" else b"Uncertain local dispatch"
        return CompletedProcess(command, 2, stderr=reason)

    with pytest.raises(SystemExit) as error:
        check_refusal(tmp_path, invoke, "blocked", "resume")
    message = str(error.value)
    assert "private" not in message and str(tmp_path) not in message
    assert {
        "reason": "Expected refusal",
        "dispatch": "Expected inspection",
        "mutation": "Changed uncertain evidence",
        "worker": "Repeated launch",
        "call": "Repeated launch",
    }[fault] in message
