"""Exercise the tokenizer handoff without importing Torch or loading a checkpoint."""

from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from scripts import thread_token_pilot as pilot


class Tensor:
    device = SimpleNamespace(type="cpu")
    dtype = int
    shape = (1, 2)

    def __init__(self, values):
        self.values = values

    def tolist(self):
        return [list(self.values)]


@pytest.fixture
def target(monkeypatch):
    def template(messages, **kw):
        return {"input_ids": Tensor([4, 8]), "attention_mask": Tensor([1, 1])}

    runtime = SimpleNamespace(long=int, is_inference_mode_enabled=lambda: True)
    monkeypatch.setattr(pilot.worker, "_measure", lambda torch, n: {"intraop": n})
    tokenizer = SimpleNamespace(apply_chat_template=template)
    rows = [{"input_ids": [[4, 8]], "attention_mask": [[1, 1]]}] * 16
    digest = sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    monkeypatch.setattr(pilot, "AUDIT_INPUTS", digest)
    return pilot._TokenDummy(runtime, 2, tokenizer, list("abcdefghijklmnop"))


def prepare(target, prompt="a", **changes):
    return target.apply_chat_template(
        [{"role": "user", "content": prompt}], **(pilot.TEMPLATE | changes)
    )


def test_compare_every_input_and_the_whole_sequence(target):
    for prompt in target.prompts:
        inputs = prepare(target, prompt)
        assert target.generate(**inputs, **pilot.OPTIONS) is inputs["input_ids"]
    assert target.verify() == 32
    assert target.samples == [{"intraop": 2}] * 16
    assert target.prompt_hashes == [
        sha256(p.encode()).hexdigest() for p in target.prompts
    ]
    with pytest.raises(SystemExit):
        prepare(target)
    target.rows[-1]["input_ids"][0][0] += 1
    with pytest.raises(ValueError):
        target.verify()


def test_template_order_settings_and_unfinished_input(target):
    with pytest.raises(SystemExit):
        prepare(target, "b")
    with pytest.raises(SystemExit):
        prepare(target, enable_thinking=0)
    prepare(target)
    with pytest.raises(SystemExit):
        prepare(target)
    with pytest.raises(ValueError):
        target.verify()


@pytest.mark.parametrize(
    "issue",
    [
        "input_ids",
        "attention_mask",
        "type",
        "shape",
        "device",
        "beam",
        "inference",
        "threads",
        "extra",
    ],
)
def test_fail_before_recording_changed_inputs(monkeypatch, target, issue):
    inputs = prepare(target)
    options = pilot.OPTIONS.copy()
    if issue in ("input_ids", "attention_mask"):
        inputs[issue].values[0] += 1
    elif issue == "type":
        inputs["attention_mask"].dtype = float
    elif issue == "shape":
        inputs["input_ids"].shape = (2, 1)
    elif issue == "device":
        inputs["input_ids"].device = SimpleNamespace(type="cuda")
    elif issue == "beam":
        options["num_beams"] = True
    elif issue == "inference":
        target.torch.is_inference_mode_enabled = lambda: False
    elif issue == "threads":

        def drift(torch, n):
            raise ValueError

        monkeypatch.setattr(pilot.worker, "_measure", drift)
    else:
        options["temperature"] = 1
    with pytest.raises(SystemExit, match="handoff"):
        target.generate(**inputs, **options)
    assert not target.samples and not target.rows and not target.prompt_hashes


@pytest.mark.parametrize("drift", [False, True])
def test_token_worker_receipt_requires_full_digest(
    tmp_path, monkeypatch, target, drift
):
    import os
    import sys
    from scripts import thread_launch_pilot as launch

    run = tmp_path / "run"
    (run / "raw").mkdir(parents=True)
    (run / "raw/.launch").write_text("demo")
    (tmp_path / "tokenizer.json").write_text('["wheel","tokenizer"]')
    monkeypatch.setenv("SHINX_SCAN_LAUNCH", "demo")
    monkeypatch.setenv("SHINX_SCAN_JOURNAL_DIR", str(run))
    monkeypatch.setattr(
        sys,
        "orig_argv",
        [
            "python",
            "-m",
            "shinx.experiments.scan_worker",
            "--target_name",
            str(tmp_path / "dummy-no-checkpoint"),
        ],
    )
    with pytest.raises(ValueError, match="guard"):
        launch._hook(tmp_path, os.getppid(), 2, tokens=True)
    adapter = SimpleNamespace()
    monkeypatch.setitem(
        sys.modules, "shinx.generators.localchat", SimpleNamespace(LocalChat=adapter)
    )
    monkeypatch.setitem(sys.modules, "thread_token_pilot", pilot)
    monkeypatch.setattr(
        pilot, "_tokenizer", lambda *_: (target.torch, target.tokenizer, target.prompts)
    )
    seen = []
    monkeypatch.setattr(launch, "_guard", seen.append)
    launch._hook(tmp_path, os.getppid(), 2, "offline", tokens=True)
    assert seen == ["offline"]
    worker, backend = adapter._backend
    assert worker is backend
    receipt = tmp_path / "worker.json"
    for prompt in worker.prompts[:-1]:
        worker.generate(**prepare(worker, prompt), **pilot.OPTIONS)
    assert not receipt.exists()
    last = prepare(worker, worker.prompts[-1])
    if drift:
        monkeypatch.setattr(pilot, "AUDIT_INPUTS", "0" * 64)
        with pytest.raises(ValueError, match="Token inputs"):
            worker.generate(**last, **pilot.OPTIONS)
        assert not receipt.exists()
    else:
        worker.generate(**last, **pilot.OPTIONS)
        record = json.loads(receipt.read_bytes())
        assert record["input_tokens"] == 32 and record["launch"] == "demo"
        assert len(record["samples"]) == 16
