"""Guard one early LocalChat initialization in the frozen scanner subprocess."""

import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

STOP = 79


def intercept(root, parent, launch, budget, guard):
    from shinx import _plugins
    from shinx.generators.localchat import LocalChat

    def forbid(*args, **kwargs):
        raise SystemExit(80)

    LocalChat.generate = LocalChat._call_model = forbid
    original = _plugins.load_plugin

    def load(path, *args, **kwargs):
        instance = original(path, *args, **kwargs)
        if path != "generators.localchat.LocalChat":
            return instance
        from thread_load_pilot import _run

        run = root / "run"
        target = root / "dummy-no-checkpoint"
        if (
            target.exists()
            or (run / "journal.jsonl").read_bytes()
            or (run / "raw/shinx.report.jsonl").exists()
        ):
            raise SystemExit(81)
        if instance.name != str(target):
            raise SystemExit(82)
        wheel, model = map(Path, json.loads((root / "inputs.json").read_bytes()))
        observed = _run(wheel, model, budget, instance=instance, guard=guard)
        if instance.name != str(target) or "_backend" in vars(instance):
            raise SystemExit(83)
        with (root / "init.json").open("x") as stream:
            json.dump(
                dict(
                    parent=parent, worker=os.getpid(), launch=launch, observed=observed
                ),
                stream,
            )
        raise SystemExit(STOP)

    _plugins.load_plugin = load


def validate(root, budget, exits):
    run = root / "run"
    if len(exits) != 1 or exits[0][1] != STOP:
        raise ValueError(
            "Worker did not reach the expected stop. Check the guard, frozen inputs, "
            "5 GiB of unused cgroup memory and thread settings."
        )
    record = json.loads((root / "init.json").read_bytes())
    if (
        type(record["worker"]) is not int
        or type(record["parent"]) is not int
        or record["worker"] != exits[0][0]
        or record["parent"] != os.getpid()
        or record["launch"] != (run / "raw/.launch").read_text()
        or (run / "journal.jsonl").read_bytes()
        or any(
            (run / name).exists()
            for name in (
                "dispatch.jsonl",
                "raw/shinx.report.jsonl",
                "summary.json",
                "aggregate.json",
                "report.html",
            )
        )
    ):
        raise ValueError("Unexpected worker or scanner activity")
    if __package__:
        from .thread_launch_pilot import _limits
    else:
        from thread_launch_pilot import _limits

    return _limits([record["observed"]], budget)


def rehearse(root, budget, coordinate):
    exits = []

    class Observe(subprocess.Popen):
        def __exit__(self, *args):
            super().__exit__(*args)
            if self.args[1:3] == ["-m", "shinx.experiments.scan_worker"]:
                exits.append((self.pid, self.returncode))

    with patch.object(subprocess, "Popen", Observe):
        try:
            coordinate(root)
        except SystemExit as exc:
            if exc.code != 2:
                raise
        else:
            raise ValueError("Scanner should have stopped early")
    return validate(root, budget, exits)
