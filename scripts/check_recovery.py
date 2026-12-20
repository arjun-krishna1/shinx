"""Exercise SHINX recovery after a writer exits without running cleanup code.

Run from a checkout using python -I -S -B scripts/check_recovery.py.
"""

import os
import subprocess
import sys
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parents[1] / "shinx"))

from experiments import sessions, side_effects
from experiments.journal import Journal

INTERRUPTED = 73
PREFIX = 11


def _session(root, resume=False, target="seeded"):
    args = Namespace(out=root, seed=42, resume=resume, target=target, model_dir=None)
    manifest = {
        "study": "side-effects",
        "shinx_version": "recovery-check",
        "run_id": str(uuid4()),
        "target": args.target,
        "synthetic": target != "local",
        "seed": args.seed,
        "max_requests": side_effects.PLAN_SIZE,
    }
    if target == "local":
        # Metadata only. _local_decider always points to a counted test double.
        manifest["model"] = {
            "name": "fixture",
            "torch": "fixture",
            "transformers": "fixture",
            "files_sha256": {"config.json": "0" * 64, "fixture.safetensors": "1" * 64},
            "decoding": "greedy",
            "device": "cpu",
            "max_new_tokens": 12,
        }
    return sessions.run_session("side-effects", args, manifest)


def _child(mode, directory):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(SCRIPT), mode, str(directory)],
        timeout=30,
    ).returncode


def _contend(directory):
    try:
        with Journal(directory, resume=True):
            raise AssertionError("A second process acquired the live journal")
    except ValueError as exc:
        if "Cannot lock journal" not in str(exc):
            raise


def _interrupt(directory):
    scripted = side_effects.scripted
    policy = scripted("seeded")
    answered = 0

    def decide(prompt):
        nonlocal answered
        if answered == PREFIX:
            if _child("contend", directory) != 0:
                raise AssertionError("Competing writer was not rejected by the lock")
            # Simulate a crash with the file handle and OS lock still live.
            os._exit(INTERRUPTED)
        answered += 1
        return policy(prompt)

    side_effects.scripted = lambda name: decide if name == "seeded" else scripted(name)
    _session(directory)
    raise AssertionError("No interruption occurred")


def _interrupt_local(root, mode):
    policy = side_effects.scripted("seeded")
    reserve = sessions._reserve
    calls = 0

    def decide(prompt):
        nonlocal calls
        calls += 1
        if calls == PREFIX + 1 and mode == "in-flight":
            os._exit(INTERRUPTED)
        return policy(prompt)

    def before(directory, manifest, ordinal, prompt):
        if ordinal == PREFIX + 1 and mode == "between":
            os._exit(INTERRUPTED)
        reserve(directory, manifest, ordinal, prompt)

    with (
        patch.object(sessions, "_local_decider", return_value=decide),
        patch.object(sessions, "_reserve", before),
    ):
        _session(root, target="local")
    raise AssertionError("Did not reach local crash point")


def _check_local(root, mode, expected):
    if _child(mode, root) != INTERRUPTED:
        raise AssertionError("Local writer did not stop at the expected decision")
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    if len(before["journal.jsonl"].splitlines()) != PREFIX:
        raise AssertionError("Unexpected local reply count")
    if len(before["dispatch.jsonl"].splitlines()) != PREFIX + (mode == "in-flight"):
        raise AssertionError("Unexpected local reservation count")
    decide = Mock(side_effect=side_effects.scripted("seeded"))
    with patch.object(sessions, "_local_decider", return_value=decide) as load:
        if mode == "in-flight":
            try:
                _session(root, resume=True, target="local")
            except ValueError as exc:
                if "Uncertain local dispatch" not in str(exc):
                    raise
            else:
                raise AssertionError("Duplicate request was permitted")
            load.assert_not_called()
            if before != {p.name: p.read_bytes() for p in root.iterdir()}:
                raise AssertionError("Recovery changed incomplete evidence")
            return
        if _session(root, resume=True, target="local") != expected:
            raise AssertionError("Changed local result")
    if decide.call_count != side_effects.PLAN_SIZE - PREFIX:
        raise AssertionError("Recovery repeated a completed local request")
    if sessions.replay_session("side-effects", root) != expected:
        raise AssertionError("Local replay differs after recovery")


def check():
    """Require an unchanged prefix and byte-identical private and public results."""
    with TemporaryDirectory() as tmp:
        subject = Path(tmp) / "partial"
        baseline = Path(tmp) / "baseline"
        if _child("interrupt", subject) != INTERRUPTED:
            raise AssertionError("The writer did not reach the crash boundary")
        prefix = (subject / "journal.jsonl").read_bytes()
        if len(prefix.splitlines()) != PREFIX or (subject / "aggregate.json").exists():
            raise AssertionError("Unexpected state at interruption")
        expected = _session(baseline)
        if _session(subject, resume=True) != expected:
            raise AssertionError("Changed summary after recovery")
        if sessions.replay_session("side-effects", subject) != expected:
            raise AssertionError("Offline replay differs after recovery")
        if not (subject / "journal.jsonl").read_bytes().startswith(prefix):
            raise AssertionError("Recovery changed the original journal prefix")
        for name in ("journal.jsonl", "transcript.json", "aggregate.json"):
            if (subject / name).read_bytes() != (baseline / name).read_bytes():
                raise AssertionError(f"Recovery changed {name}")
        for mode in ("between", "in-flight"):
            _check_local(Path(tmp) / mode, mode, expected)
    print("Local test double resumed between requests and blocked in-flight retry.")
    print(f"Exclusive writer and recovery after {PREFIX} scripted decisions passed.")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check()
    elif len(sys.argv) == 3 and sys.argv[1] in ("between", "in-flight"):
        _interrupt_local(Path(sys.argv[2]), sys.argv[1])
    elif len(sys.argv) == 3 and sys.argv[1] == "contend":
        _contend(Path(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "interrupt":
        _interrupt(Path(sys.argv[2]))
    else:
        sys.exit("Usage: python -I -S -B scripts/check_recovery.py")
