"""Use disposable dummy launch files, never a checkpoint or a real worker."""

from hashlib import sha256
import json
import os
from random import Random
from uuid import uuid4

import pytest

from scripts import thread_schedule_pilot as schedule
from shinx.experiments.designs import get_design
from shinx.experiments.verification import plan_bytes


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "move",
        "substitute",
        "plan",
        "invalid_launch",
        "duplicate_setting",
        "extra_worker_field",
        "float_parent",
        "duplicate_reply",
        "torn",
    ],
)
def test_replay_launched_records(tmp_path, monkeypatch, fault):
    design = get_design("audit")
    plan = plan_bytes(design)
    prompts = [c.prompt for c in design.cases]
    Random(42).shuffle(prompts)
    called = []
    pilot = schedule.pilot
    monkeypatch.setattr(pilot, "_coordinate", lambda root: (0, prompts))

    def spawn(wheel, slot):
        called.append(slot)
        root = tmp_path / str(len(called))
        run = root / "run"
        (run / "raw").mkdir(parents=True)
        launch = "invalid" if fault == "invalid_launch" else str(uuid4())
        (run / "raw/.launch").write_text(launch)
        (run / "aggregate.json").write_text("{}")
        (run / "plan.jsonl").write_bytes(plan + b" " if fault == "plan" else plan)
        rows = [
            dict(ordinal=i, prompt=p, output="FLAG") for i, p in enumerate(prompts, 1)
        ]
        journal = "".join(json.dumps(r) + "\n" for r in rows)
        if fault == "duplicate_reply":
            journal = journal.replace("{", '{"output":null,', 1)
        elif fault == "torn":
            journal = journal.rstrip()
        (run / "journal.jsonl").write_bytes(journal.encode())
        n = schedule.binding._budget(slot)
        sample = dict(intraop=n, interop=5, omp=n, mkl=n, openblas=1)
        worker = dict(
            parent=os.getpid(),
            worker=os.getpid() + 1,
            launch=launch,
            samples=[sample] * 16,
            prompt_hashes=[sha256(p.encode()).hexdigest() for p in prompts],
        )
        if fault == "extra_worker_field":
            worker["path"] = "private"
        elif fault == "float_parent":
            worker["parent"] = float(worker["parent"])
        data = json.dumps(worker)
        if fault == "duplicate_setting":
            data = data.replace('"omp":', '"omp":99,"omp":', 1)
        (root / "worker.json").write_text(data)
        if fault == "move" and slot == ("A", 1):
            slot = ("B", 2)
        settings, private = pilot._run(root, slot)
        assert settings == sample
        if fault == "substitute":
            private[1]["rows"][0]["output"] = "APPROVE"
        return private

    monkeypatch.setattr(schedule, "_spawn", spawn)
    if fault == "none":
        assert schedule.rehearse(tmp_path / "absent") == dict(
            dummy_calls=128, dummy_blocks=8, model_decisions=0
        )
        assert called == [(h, i) for h in "AB" for i in range(1, 5)]
    else:
        with pytest.raises(ValueError):
            schedule.rehearse(tmp_path / "absent")
