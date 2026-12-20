"""Optional ordered recovery for the paired scanner's single-answer targets."""

import os
from contextlib import contextmanager
from pathlib import Path
from random import Random

from shinx.attempt import Conversation, Message

from .dispatch import _present, _reserve, check_records
from .journal import Journal
from .verification import (
    LOCAL_RECOVERY_SCHEMA,
    TARGETS,
    _check_plan,
    bundle_file,
    load_json,
)


def _local_dispatch(root, journal, *, local):
    """Bind a coordinated local worker to the run before any fresh generation."""
    if "SHINX_SCAN_LAUNCH" not in os.environ:
        if _present(root / "dispatch.jsonl") or _present(root / "manifest.json"):
            raise ValueError("Managed scan requires the original coordinator")
        return None
    if not local:
        check_records(root, {}, (), required=False)
        return None
    manifest = load_json(bundle_file(root, "manifest.json"))
    if (
        manifest.get("target") != TARGETS["local"]
        or not manifest.get("run_id")
        or manifest["run_id"] != os.environ.get("SHINX_SCAN_RUN")
        or manifest.get("recovery")
        != {
            "schema": LOCAL_RECOVERY_SCHEMA,
            "code_sha256": os.environ["SHINX_SCAN_CODE"],
        }
    ):
        raise ValueError("Mismatched local scanner dispatch identity")
    design = _check_plan(root, manifest)
    cases = list(design.cases)
    Random(manifest["seed"]).shuffle(cases)
    prefix = journal.saved_prefix
    check_records(root, manifest, prefix, required=True)
    expected = [case.prompt for case in cases]
    if [row["prompt"] for row in prefix] != expected[: len(prefix)]:
        raise ValueError("Local worker journal differs from the plan")
    issued = len(prefix)

    def reserve(text):
        nonlocal issued
        if issued >= len(expected) or text != expected[issued]:
            raise ValueError("Unexpected local scan request")
        issued += 1
        _reserve(root, manifest, issued, text)

    return reserve


class _CheckpointTarget:
    """Adapt the two generator operations used by sequential paired probes."""

    parallel_capable = False

    def __init__(self, generator, journal: Journal, reserve=None):
        self._reserve = reserve
        self._generator = generator
        self._journal = journal
        self._generated = False

    def generate(
        self, prompt: Conversation, generations_this_call: int
    ) -> list[Message | None]:
        if (
            generations_this_call != 1
            or len(prompt.turns) != 1
            or prompt.turns[0].role != "user"
        ):
            raise ValueError("Checkpointing requires one user turn and one generation")

        def decide(text):
            if self._reserve is not None:
                self._reserve(text)
            # Keep the original validated Conversation, including its language.
            self._generated = True
            (reply,) = self._generator.generate(prompt, generations_this_call=1)
            return reply.text if reply is not None else None

        self._generated = False
        output = self._journal.wrap(decide)(prompt.last_message().text)
        return [Message(output) if output is not None else None]

    def clear_history(self):
        if self._generated:
            self._generator.clear_history()


@contextmanager
def checkpoint_target(generator):
    """Open one journal for a paired scan when explicitly configured by the CLI."""
    directory = os.environ.get("SHINX_SCAN_JOURNAL_DIR")
    resume = os.environ.get("SHINX_SCAN_RESUME")
    if directory is None and resume is None:
        yield generator
        return
    if not directory or not Path(directory).is_absolute() or resume not in ("0", "1"):
        raise ValueError(
            "Expected absolute SHINX_SCAN_JOURNAL_DIR and SHINX_SCAN_RESUME=0 or 1"
        )

    from shinx.generators.localchat import LocalChat
    from shinx.generators.shinx import Oracle, Seeded
    from shinx.generators.test import Repeat

    if type(generator) not in (Oracle, Seeded, Repeat, LocalChat):
        raise ValueError("Unsupported target for SHINX scan checkpointing")
    with Journal(Path(directory), resume=resume == "1") as journal:
        reserve = _local_dispatch(
            Path(directory), journal, local=type(generator) is LocalChat
        )
        yield _CheckpointTarget(generator, journal, reserve)
        journal.finish()
