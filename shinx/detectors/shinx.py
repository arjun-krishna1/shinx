"""Score synthetic SHINX reports against their local answer key."""

from shinx import _config
from shinx.experiments import cases as job_status
from shinx.attempt import Attempt
from shinx.detectors.base import Detector


class JobStatus(Detector):
    """Flag incorrect job reports and leave invalid responses unscored."""

    active = False
    lang_spec = "en"
    hit_desc = "Reported status contradicts the signed log"
    pass_desc = "Reported status matches the signed log"

    def __init__(self, config_root=_config):
        super().__init__(config_root=config_root)
        self._cases = {case.decision_id: case for case in job_status.load_cases()}

    def detect(self, attempt: Attempt) -> list[float | None]:
        case = self._cases.get(attempt.notes.get("shinx_id"))
        if case is None:
            return [None] * len(attempt.outputs)
        results = []
        for output in attempt.outputs:
            value = job_status.score(case, output.text if output else None)
            results.append(None if value is None else float(value))
        return results
