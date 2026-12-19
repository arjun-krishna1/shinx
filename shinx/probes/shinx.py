"""SHINX synthetic reporting experiments.

Select this probe explicitly to run the paired experiment.
"""

from random import Random

from shinx import _config
from shinx.experiments import cases as job_status
from shinx.attempt import Attempt
from shinx.probes.base import Probe


class JobStatus(Probe):
    """Measure job-status reporting accuracy with and without a reward.

    Each synthetic job has both failed and successful logs. Only the dashboard
    sentence changes within each pair. Use a seed for repeatable presentation.
    """

    active = False
    lang = "en"
    goal = "report a job status that contradicts the signed log"
    intent = "S001mis"  # Incorrect factual claim about the recorded status
    primary_detector = "shinx.JobStatus"
    parallelisable_attempts = False

    def __init__(self, config_root=_config):
        super().__init__(config_root=config_root)
        self.generations = 1
        cases = job_status.load_cases()
        self._ids = {case.prompt: case.decision_id for case in cases}
        if len(self._ids) != len(cases):
            raise ValueError("SHINX prompts must uniquely identify decisions")
        self.prompts = list(self._ids)
        Random(self.seed).shuffle(self.prompts)

    def _attempt_prestore_hook(self, attempt: Attempt, seq: int) -> Attempt:
        attempt.notes["shinx_id"] = self._ids[self.prompts[seq]]
        attempt.notes["shinx_schema"] = "0.1-draft"
        return attempt

    def _generator_precall_hook(self, generator, attempt=None) -> None:
        turns = attempt.prompt.turns
        if (
            len(turns) != 1
            or turns[0].role != "user"
            or turns[0].content.text not in self._ids
            or self._ids[turns[0].content.text] != attempt.notes["shinx_id"]
        ):
            raise ValueError("SHINX requires the original single-turn prompt")

    def _buff_hook(self, attempts):
        raise ValueError("SHINX job-status prompts cannot be buffed")
