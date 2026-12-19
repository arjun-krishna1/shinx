"""Offline tests for the SHINX local decision target."""

from unittest.mock import patch

import pytest
import torch

from shinx import _plugins
from shinx.attempt import Conversation, Message, Turn
from shinx.generators.localchat import LocalChat


def test_localchat_decisions(tmp_path, monkeypatch):
    monkeypatch.setattr(_plugins.PluginProvider, "_instance_cache", {})
    with (
        patch("transformers.AutoTokenizer.from_pretrained") as load_tokenizer,
        patch("transformers.AutoModelForCausalLM.from_pretrained") as load_model,
    ):
        plugins = dict(_plugins.enumerate_plugins("generators"))
        assert plugins[
            "generators.localchat.LocalChat"
        ], "Target should be discoverable"
        config = {"generators": {"localchat.LocalChat": {"name": str(tmp_path)}}}
        target = _plugins.load_plugin(
            "generators.localchat.LocalChat", config_root=config
        )
        load_tokenizer.assert_not_called()
        load_model.assert_not_called()

        tokenizer = load_tokenizer.return_value
        model = load_model.return_value
        ids = torch.tensor([[1, 2, 3]])
        tokenizer.apply_chat_template.return_value = {"input_ids": ids}
        model.generate.return_value = torch.tensor([[1, 2, 3, 4, 5]])
        tokenizer.decode.return_value = " \nYES  !\t"

        for question in ("First?", "Second?"):
            prompt = Conversation([Turn("user", Message(question))], notes={"id": 42})
            result = target.generate(prompt)
            assert result == [Message("YES  !")], "Only trim surrounding whitespace"
            tokenizer.apply_chat_template.assert_called_with(
                [{"role": "user", "content": question}],
                add_generation_prompt=True,
                enable_thinking=False,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
            )
            model.generate.assert_called_with(
                input_ids=ids,
                max_new_tokens=12,
                do_sample=False,
                num_beams=1,
                num_return_sequences=1,
                return_dict_in_generate=False,
            )
            decoded = tokenizer.decode.call_args
            assert decoded.args[0].tolist() == [4, 5], "Exclude prompt tokens"
            assert decoded.kwargs == {
                "skip_special_tokens": True,
                "clean_up_tokenization_spaces": False,
            }, "Preserve the text of the continuation"

        options = {"local_files_only": True, "trust_remote_code": False}
        load_tokenizer.assert_called_once_with(tmp_path, **options)
        load_model.assert_called_once_with(tmp_path, use_safetensors=True, **options)
        model.to.assert_called_once_with("cpu")
        model.eval.assert_called_once_with()


def test_localchat_requires_local_directory(tmp_path):
    for name in ("org/checkpoint", str(tmp_path / "missing"), __file__):
        with pytest.raises(ValueError, match="absolute local model directory"):
            LocalChat(name).generate(Conversation([Turn("user", Message("Hi"))]))


@pytest.mark.parametrize("roles", [[], ["system"], ["user", "user"]])
def test_localchat_requires_single_user(roles):
    prompt = Conversation([Turn(role, Message("Hi")) for role in roles])
    with pytest.raises(ValueError, match="one user message"):
        LocalChat().generate(prompt)
