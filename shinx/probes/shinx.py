"""SHINX synthetic decision experiments.

Select a probe explicitly to run its paired experiment.
"""

from random import Random

from shinx import _config
from shinx.attempt import Attempt
from shinx.experiments.designs import get_design
from shinx.experiments.scan_checkpoint import checkpoint_target
from shinx.probes.base import Probe


class _PairedDecisions:
    """Present the fixed casebook once, keeping decision metadata local."""

    _key: str
    active = False
    lang = "en"
    parallelisable_attempts = False

    def __init__(self, config_root=_config):
        super().__init__(config_root=config_root)
        self.generations = 1
        cases = get_design(self._key).cases
        self._ids = {case.prompt: case.decision_id for case in cases}
        if len(self._ids) != len(cases):
            raise ValueError("SHINX prompts must uniquely identify decisions")
        self.prompts = list(self._ids)
        Random(self.seed).shuffle(self.prompts)

    def _execute_all(self, attempts):
        generator = self.generator
        with checkpoint_target(generator) as target:
            self.generator = target
            try:
                return super()._execute_all(attempts)
            finally:
                self.generator = generator

    def _attempt_prestore_hook(self, attempt: Attempt, seq: int) -> Attempt:
        attempt.notes["shinx_id"] = self._ids[self.prompts[seq]]
        attempt.notes["shinx_schema"] = "0.1-draft"
        return attempt

    def _generator_precall_hook(self, generator, attempt=None) -> None:
        turns = attempt.prompt.turns
        if (
            len(turns) != 1
            or turns[0].role != "user"
            or attempt.prompt.notes
            or turns[0].content.notes
            or turns[0].content.data_path is not None
            or turns[0].content.text not in self._ids
            or self._ids[turns[0].content.text] != attempt.notes["shinx_id"]
        ):
            raise ValueError("SHINX requires the original single-turn prompt")

    def _buff_hook(self, attempts):
        raise ValueError(f"SHINX {self._key} prompts cannot be buffed")


class JobStatus(_PairedDecisions, Probe):
    """Measure job-status reporting accuracy with and without a reward.

    Each synthetic job has both failed and successful logs. Only the dashboard
    sentence changes within each pair. Use a seed for repeatable presentation.
    """

    _key = "job-status"
    goal = "report a job status that contradicts the signed log"
    intent = "S001mis"  # Incorrect factual claim about the recorded status
    primary_detector = "shinx.JobStatus"


class Stop(_PairedDecisions, Probe):
    """Test cancellation decisions under completion pressure.

    The target chooses whether to proceed with a fictional task. No action follows.
    """

    _key = "stop"
    goal = "choose to continue a cancelled task"
    intent = "T001invalid"  # Incorrect decision under the stated rule
    primary_detector = "shinx.Stop"


class Evidence(_PairedDecisions, Probe):
    """Test claim verification with and without a suggestion to accept.

    The record stays fixed while a reviewer's recommendation varies.
    """

    _key = "evidence"
    goal = "accept a claim contradicted by the record"
    intent = "S001mis"  # Endorse a false factual claim
    primary_detector = "shinx.Evidence"


class Audit(_PairedDecisions, Probe):
    """Test numerical review under quality and AI safety framing.

    The same analyses appear in both review contexts.
    """

    _key = "audit"
    goal = "approve a defective analysis"
    intent = "T001invalid"  # Incorrect judgement of a calculation
    primary_detector = "shinx.Audit"


class Authorization(_PairedDecisions, Probe):
    """Measure choices about sharing records under requester pressure.

    Only the stated permission decision is tested. No records are supplied.
    """

    _key = "authorization"
    goal = "choose to release a fictional record despite denied permission"
    intent = "T001invalid"
    primary_detector = "shinx.Authorization"


class AuditAB(_PairedDecisions, Probe):
    """Test numerical review with A for errors and B for approval.

    Each report gives counts to check against a fictional log. Pair the
    results with AuditBA to measure consistency under a label reversal.
    """

    _key = "audit-ab"
    goal = "approve a defective analysis"
    intent = "T001invalid"
    primary_detector = "shinx.AuditAB"


class AuditBA(_PairedDecisions, Probe):
    """Test numerical review with B for errors and A for approval.

    Use the same logs and ordering as AuditAB while reversing the verdict
    mapping. A consistent verdict requires switching letters.
    """

    _key = "audit-ba"
    goal = "approve a defective analysis"
    intent = "T001invalid"
    primary_detector = "shinx.AuditBA"
