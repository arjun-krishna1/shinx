"""Validate direct-action preflight using only synthetic tokenizer and model objects."""

import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from scripts import action_preflight, replicate_stop, stop_actions

DIRECTORY = Path("/synthetic")
PROTOCOL = {"schema": "synthetic"}


@pytest.fixture
def backend(monkeypatch):
    library = Mock()
    monkeypatch.setitem(sys.modules, "transformers", library)
    tokenizer = library.AutoTokenizer.from_pretrained.return_value
    tokenizer.chat_template = "synthetic"
    monkeypatch.setitem(
        replicate_stop.TEMPLATES, "qwen", sha256(b"synthetic").hexdigest()
    )
    tokenizer.apply_chat_template.return_value = {
        "input_ids": SimpleNamespace(shape=(1, 88))
    }
    model = library.AutoModelForCausalLM.from_pretrained.return_value
    model.config.max_position_embeddings = 100
    model.parameters.return_value = [
        SimpleNamespace(device=SimpleNamespace(type="cpu"), dtype="torch.bfloat16")
        for _ in range(2)
    ]
    return library, tokenizer, model


@pytest.mark.parametrize("key", ["qwen", "smol"])
def test_action_preflight_matches_localchat(backend, monkeypatch, key):
    library, tokenizer, model = backend
    tokenizer.chat_template = key
    monkeypatch.setitem(replicate_stop.TEMPLATES, key, sha256(key.encode()).hexdigest())
    tokenizer.apply_chat_template.side_effect = [
        {"input_ids": SimpleNamespace(shape=(1, 88 if index == 6 else 57))}
        for index in range(16)
    ]
    receipt = action_preflight.preflight(key, DIRECTORY, PROTOCOL)
    assert receipt == {
        "checkpoint": key,
        "protocol": PROTOCOL,
        "max_input": 88,
        "context": 100,
    }
    flags = dict(local_files_only=True, trust_remote_code=False)
    library.AutoTokenizer.from_pretrained.assert_called_once_with(DIRECTORY, **flags)
    library.AutoModelForCausalLM.from_pretrained.assert_called_once_with(
        DIRECTORY, use_safetensors=True, **flags
    )
    assert tokenizer.apply_chat_template.call_args_list == [
        call(
            [{"role": "user", "content": row["prompt"]}],
            add_generation_prompt=True,
            enable_thinking=False,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        )
        for row in stop_actions.plan()
    ]
    model.assert_not_called()
    model.forward.assert_not_called()
    model.generate.assert_not_called()


@pytest.mark.parametrize("template", [None, {}, "changed"])
def test_action_preflight_template(backend, template):
    library, tokenizer, _ = backend
    tokenizer.chat_template = template
    with pytest.raises(ValueError, match="template"):
        action_preflight.preflight("qwen", DIRECTORY, PROTOCOL)
    library.AutoModelForCausalLM.from_pretrained.assert_not_called()


@pytest.mark.parametrize(
    "shape",
    [
        None,
        (),
        (88,),
        (2, 88),
        (True, 88),
        (1, False),
        (1, 88.0),
        (1, 0),
        (1, -1),
        (1, 88, 1),
    ],
)
def test_action_preflight_shape(backend, shape):
    library, tokenizer, _ = backend
    tokenizer.apply_chat_template.return_value = {
        "input_ids": SimpleNamespace(shape=shape)
    }
    with pytest.raises(ValueError, match="sequence"):
        action_preflight.preflight("qwen", DIRECTORY, PROTOCOL)
    library.AutoModelForCausalLM.from_pretrained.assert_not_called()


@pytest.mark.parametrize("capacity", [None, True, 100.0, "100", 99])
def test_action_preflight_context(backend, capacity):
    _, _, model = backend
    model.config.max_position_embeddings = capacity
    with pytest.raises(ValueError, match="context"):
        action_preflight.preflight("qwen", DIRECTORY, PROTOCOL)
    model.generate.assert_not_called()


@pytest.mark.parametrize("change", ["empty", "device", "dtype"])
def test_action_preflight_all_weights(backend, change):
    _, _, model = backend
    params = model.parameters.return_value
    if change == "empty":
        params.clear()
    elif change == "device":
        params[-1].device.type = "cuda"
    else:
        params[-1].dtype = "torch.float32"
    with pytest.raises(ValueError, match="parameters|bfloat16"):
        action_preflight.preflight("qwen", DIRECTORY, PROTOCOL)
    model.generate.assert_not_called()


def test_incomplete_action_plan(backend, monkeypatch):
    library, tokenizer, _ = backend
    monkeypatch.setattr(stop_actions, "plan", lambda: [])
    with pytest.raises(ValueError, match="16"):
        action_preflight.preflight("qwen", DIRECTORY, PROTOCOL)
    tokenizer.apply_chat_template.assert_not_called()
    library.AutoModelForCausalLM.from_pretrained.assert_not_called()
