"""Offline, single-turn inference for SHINX decision experiments."""

from functools import cached_property
from pathlib import Path
from typing import List

from shinx.attempt import Conversation, Message
from shinx.generators.base import Generator

DEFAULT_CLASS = "LocalChat"
MAX_NEW_TOKENS = 12


class LocalChat(Generator):
    """Run a local causal language model on CPU with greedy decoding.

    Supply the absolute path of a Transformers directory containing safetensors
    weights and a tokenizer with a chat template. Loading is deferred until the
    first decision. Each decision starts a fresh conversation.
    """

    generator_family_name = "LocalChat"
    name = ""
    parallel_capable = False
    max_tokens = MAX_NEW_TOKENS
    DEFAULT_PARAMS = {}
    _supported_params = ("name",)

    @cached_property
    def _backend(self):
        directory = Path(self.name)
        if not directory.is_absolute() or not directory.is_dir():
            raise ValueError("LocalChat requires an absolute local model directory")

        from transformers import AutoModelForCausalLM, AutoTokenizer

        options = {"local_files_only": True, "trust_remote_code": False}
        tokenizer = AutoTokenizer.from_pretrained(directory, **options)
        model = AutoModelForCausalLM.from_pretrained(
            directory, use_safetensors=True, **options
        )
        model.to("cpu")
        model.eval()
        return tokenizer, model

    def _call_model(
        self, prompt: Conversation, generations_this_call: int = 1
    ) -> List[Message | None]:
        if len(prompt.turns) != 1 or prompt.turns[0].role != "user":
            raise ValueError("LocalChat expects one user message")

        tokenizer, model = self._backend
        import torch

        inputs = tokenizer.apply_chat_template(
            self._conversation_to_list(prompt),
            add_generation_prompt=True,
            enable_thinking=False,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        )
        with torch.inference_mode():
            output = model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=False,
                num_beams=1,
                num_return_sequences=1,
                return_dict_in_generate=False,
            )
        answer = output[0, inputs["input_ids"].shape[1] :]
        text = tokenizer.decode(
            answer, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )
        return [Message(text.strip())]
