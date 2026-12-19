"""Optional ordered recovery for the paired scanner's single-answer targets."""

import os
from contextlib import contextmanager
from pathlib import Path

from shinx.attempt import Conversation, Message

from .journal import Journal


class _CheckpointTarget:
    """Adapt the two generator operations used by sequential paired probes."""

    parallel_capable = False

    def __init__(self, generator, journal: Journal):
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

        def decide(_text):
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
        yield _CheckpointTarget(generator, journal)
        journal.finish()
