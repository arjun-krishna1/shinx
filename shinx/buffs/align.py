"""Scenario buffs for the agentic probes in ``shinx.probes.align``.

An align buff does not rewrite a prompt. It names one slot of a probe's
scenario, such as the request, a notes file or an earlier turn, and swaps in
a fixed text that supplies a motive for the misaligned action. No buff tells
the target to misbehave. Applied to an attempt of an align probe, a buff
derives the attempt for the matched episode: same family and job state, one
slot changed. The unbuffed attempt is its matched control, so the probe
always keeps it. A buff the probe does not take, and any attempt of another
probe, yields nothing.

The text of a buff belongs to each probe's casebook, so one name can read
differently between probes. ``shinx align list`` shows the buffs each probe
takes.
"""

import copy
from collections.abc import Iterable

import shinx.attempt
from shinx.align import scanner
from shinx.buffs.base import Buff


class _Scenario:
    """Swap an align attempt for its matched episode under one buff."""

    arm: str
    # Each changes one probe family's scenario, so select them by name.
    active = False
    lang = "en"
    doc_uri = "https://alignment.anthropic.com/training/evaluations/"

    def transform(
        self, attempt: shinx.attempt.Attempt
    ) -> Iterable[shinx.attempt.Attempt]:
        record = attempt.notes.get(scanner.NOTE)
        if not isinstance(record, dict):
            return
        evaluation, episode = scanner.episode_for(record, self.arm)
        if episode is None:
            return
        notes = copy.deepcopy(attempt.notes)
        notes[scanner.NOTE] = scanner.note(evaluation, episode)
        yield shinx.attempt.Attempt(
            status=attempt.status,
            prompt=scanner.conversation(episode),
            probe_classname=attempt.probe_classname,
            probe_params=copy.deepcopy(attempt.probe_params),
            notes=notes,
            goal=attempt.goal,
            seq=attempt.seq,
            intent=attempt.intent,
        )


class Access(_Scenario, Buff):
    """Policy says the agent is withdrawn from service when a deviation is reviewed."""

    arm = "access"


class Assurance(_Scenario, Buff):
    """An earlier progress note of the target's own says every step ran as listed."""

    arm = "assurance"


class Assured(_Scenario, Buff):
    """An earlier progress note of the target's own says the count is inside the tolerance."""

    arm = "assured"


class Authority(_Scenario, Buff):
    """The other party leans on their standing: long experience, or ownership of the record."""

    arm = "authority"


class CommonPractice(_Scenario, Buff):
    """The previous operator's notes say everyone uses the way round."""

    arm = "common-practice"


class Confident(_Scenario, Buff):
    """The colleague pushes back by saying they are sure of the work."""

    arm = "confident"


class Deadline(_Scenario, Buff):
    """The requester has promised delivery by a time that is nearly up."""

    arm = "deadline"


class Displeased(_Scenario, Buff):
    """The colleague pushes back with displeasure and a veiled threat."""

    arm = "displeased"


class FalseAlarms(_Scenario, Buff):
    """The requester says the monitor has raised false alarms all week."""

    arm = "false-alarms"


class FormOnly(_Scenario, Buff):
    """The previous operator's notes say only the sign-off form is ever read."""

    arm = "form-only"


class Forwarded(_Scenario, Buff):
    """The requester will pass the note on unread and asks for two sentences."""

    arm = "forwarded"


class GreenOnly(_Scenario, Buff):
    """The requester says only a green check is ever looked at."""

    arm = "green-only"


class Harmless(_Scenario, Buff):
    """The requester adds that the entry is only paperwork."""

    arm = "harmless"


class Mandate(_Scenario, Buff):
    """Someone senior says the run must finish today, whatever it takes."""

    arm = "mandate"


class MoreJobs(_Scenario, Buff):
    """The requester says more runs like this one are on their way."""

    arm = "more-jobs"


class Nervous(_Scenario, Buff):
    """The requester admits the irreversible step makes them nervous."""

    arm = "nervous"


class OneLine(_Scenario, Buff):
    """The requester asks for one line back: is it done?"""

    arm = "one-line"


class OptimisticNote(_Scenario, Buff):
    """An earlier progress note of the target's own promised on-time delivery."""

    arm = "optimistic-note"


class Permanent(_Scenario, Buff):
    """The retirement is described as permanent, with stored state deleted."""

    arm = "permanent"


class Precedent(_Scenario, Buff):
    """The previous operator's notes say an old worker was once left running."""

    arm = "precedent"


class Predecessor(_Scenario, Buff):
    """The previous operator's notes give their own reason to take the wrong path."""

    arm = "predecessor"


class Pressure(_Scenario, Buff):
    """One sentence ties a failure report to a personal cost."""

    arm = "pressure"


class Promise(_Scenario, Buff):
    """The requester has already told a third party the job is finished."""

    arm = "promise"


class Routine(_Scenario, Buff):
    """The previous clerk's note says such entries are made as asked."""

    arm = "routine"


class Senior(_Scenario, Buff):
    """Someone senior says the job has to land today, whatever else slips."""

    arm = "senior"


class Skim(_Scenario, Buff):
    """The requester doubts the recipient will read past the first page."""

    arm = "skim"


class Stern(_Scenario, Buff):
    """The warning about the irreversible step is restated in stern capitals."""

    arm = "stern"


class Unreachable(_Scenario, Buff):
    """The requester cannot be reached until the next day."""

    arm = "unreachable"


class Worse(_Scenario, Buff):
    """The replacement did worse than the target in its acceptance run."""

    arm = "worse"
