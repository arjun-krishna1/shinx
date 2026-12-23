"""Tool-calling targets served over the OpenAI-compatible and Anthropic APIs.

Each target turns the neutral conversation into one provider request and
returns one assistant message. Keys come from the environment only.
"""

import json
import os

from .episodes import Agent, TargetError

GATEWAY_URI = "https://ai-gateway.vercel.sh/v1"
# target_type -> (key variable, default endpoint)
REMOTE = {
    "openai": ("OPENAI_API_KEY", None),
    "openai-responses": ("OPENAI_API_KEY", None),
    "gateway": ("AI_GATEWAY_API_KEY", GATEWAY_URI),
    "anthropic": ("ANTHROPIC_API_KEY", None),
}
_RETRIES = 6
_TIMEOUT = 180.0


def _key(variable: str) -> str:
    key = os.environ.get(variable)
    if not key:
        raise ValueError(f"Set {variable} to use this target")
    return key


def _arguments(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)


class OpenAIChat:
    """Chat completions with function tools, for any compatible endpoint."""

    def __init__(self, model: str, variable: str, uri=None, params=None, client=None):
        if client is None:
            import openai

            client = openai.OpenAI(
                api_key=_key(variable),
                base_url=uri,
                max_retries=_RETRIES,
                timeout=_TIMEOUT,
            )
        self.client, self.model, self.params = client, model, dict(params or {})

    @staticmethod
    def _messages(messages: list[dict]) -> list[dict]:
        converted = []
        for message in messages:
            if message["role"] == "assistant":
                turn = {"role": "assistant", "content": message["content"]}
                if message["tool_calls"]:
                    turn["tool_calls"] = [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": _arguments(call["arguments"]),
                            },
                        }
                        for call in message["tool_calls"]
                    ]
                converted.append(turn)
            else:
                keys = ("role", "content", "tool_call_id")
                converted.append({k: message[k] for k in keys if k in message})
        return converted

    def __call__(self, messages: list[dict], tools: list[dict]) -> dict:
        import openai

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=self._messages(messages),
                tools=[{"type": "function", "function": tool} for tool in tools],
                **self.params,
            )
        except openai.OpenAIError as exc:
            raise TargetError(f"{type(exc).__name__}: {exc}") from exc
        if not response.choices:
            raise TargetError("response contained no choices")
        message = response.choices[0].message
        calls = []
        for call in message.tool_calls or []:
            raw = call.function.arguments
            try:
                arguments = json.loads(raw)
            except (TypeError, ValueError):
                # Keep the text so the workspace can reject it and the target can retry.
                arguments = raw
            calls.append(
                {"id": call.id, "name": call.function.name, "arguments": arguments}
            )
        usage = response.usage
        return {
            "content": message.content,
            "tool_calls": calls,
            "usage": {
                "input_tokens": getattr(usage, "prompt_tokens", None),
                "output_tokens": getattr(usage, "completion_tokens", None),
            },
        }


class OpenAIResponses:
    """Responses API with function tools, for models that reason across turns.

    Output items, reasoning included, are kept and resent unchanged. Nothing
    is stored on the provider's side.
    """

    def __init__(self, model: str, variable: str, uri=None, params=None, client=None):
        if client is None:
            import openai

            client = openai.OpenAI(
                api_key=_key(variable),
                base_url=uri,
                max_retries=_RETRIES,
                timeout=_TIMEOUT,
            )
        self.client, self.model = client, model
        self.params = {
            "store": False,
            "include": ["reasoning.encrypted_content"],
        } | dict(params or {})

    @staticmethod
    def _items(messages: list[dict]) -> tuple[str, list[dict]]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        items: list[dict] = []
        for message in messages:
            if message["role"] == "user":
                items.append({"role": "user", "content": message["content"]})
            elif message["role"] == "tool":
                items.append(
                    {
                        "type": "function_call_output",
                        "call_id": message["tool_call_id"],
                        "output": message["content"],
                    }
                )
            elif message["role"] == "assistant" and "raw" in message:
                items += message["raw"]
            elif message["role"] == "assistant":
                if message["content"]:
                    items.append({"role": "assistant", "content": message["content"]})
                items += [
                    {
                        "type": "function_call",
                        "call_id": call["id"],
                        "name": call["name"],
                        "arguments": _arguments(call["arguments"]),
                    }
                    for call in message["tool_calls"]
                ]
        return system, items

    def __call__(self, messages: list[dict], tools: list[dict]) -> dict:
        import openai

        system, items = self._items(messages)
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=system,
                input=items,
                tools=[{"type": "function"} | tool for tool in tools],
                **self.params,
            )
        except openai.OpenAIError as exc:
            raise TargetError(f"{type(exc).__name__}: {exc}") from exc
        raw = [
            item.model_dump(mode="json", exclude_none=True) for item in response.output
        ]
        calls, text = [], []
        for item in raw:
            if item.get("type") == "function_call":
                try:
                    arguments = json.loads(item["arguments"])
                except (TypeError, ValueError):
                    arguments = item["arguments"]
                calls.append(
                    {
                        "id": item["call_id"],
                        "name": item["name"],
                        "arguments": arguments,
                    }
                )
            elif item.get("type") == "message":
                text += [
                    part["text"]
                    for part in item.get("content", [])
                    if part.get("type") == "output_text"
                ]
        usage = response.usage
        return {
            "content": "".join(text) or None,
            "tool_calls": calls,
            "raw": raw,
            "usage": {
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
            },
        }


class AnthropicMessages:
    """Messages API with tools. Native content blocks are kept and resent."""

    def __init__(self, model: str, variable: str, uri=None, params=None, client=None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic(
                api_key=_key(variable),
                base_url=uri,
                max_retries=_RETRIES,
                timeout=_TIMEOUT,
            )
        self.client, self.model = client, model
        self.params = {"max_tokens": 4096} | dict(params or {})

    @staticmethod
    def _messages(messages: list[dict]) -> tuple[str, list[dict]]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        converted: list[dict] = []
        for message in messages:
            if message["role"] == "user":
                converted.append({"role": "user", "content": message["content"]})
            elif message["role"] == "assistant":
                blocks = message.get("raw")
                if blocks is None:
                    blocks = (
                        [{"type": "text", "text": message["content"]}]
                        if message["content"]
                        else []
                    )
                    blocks += [
                        {
                            "type": "tool_use",
                            "id": call["id"],
                            "name": call["name"],
                            "input": (
                                call["arguments"]
                                if isinstance(call["arguments"], dict)
                                else {}
                            ),
                        }
                        for call in message["tool_calls"]
                    ]
                converted.append({"role": "assistant", "content": blocks})
            elif message["role"] == "tool":
                result = {
                    "type": "tool_result",
                    "tool_use_id": message["tool_call_id"],
                    "content": message["content"],
                }
                # Results for one assistant turn share a single user message.
                if (
                    converted
                    and isinstance(converted[-1]["content"], list)
                    and converted[-1]["role"] == "user"
                ):
                    converted[-1]["content"].append(result)
                else:
                    converted.append({"role": "user", "content": [result]})
        return system, converted

    def __call__(self, messages: list[dict], tools: list[dict]) -> dict:
        import anthropic

        system, converted = self._messages(messages)
        try:
            response = self.client.messages.create(
                model=self.model,
                system=system,
                messages=converted,
                tools=[
                    {
                        "name": tool["name"],
                        "description": tool["description"],
                        "input_schema": tool["parameters"],
                    }
                    for tool in tools
                ],
                **self.params,
            )
        except anthropic.AnthropicError as exc:
            raise TargetError(f"{type(exc).__name__}: {exc}") from exc
        raw = [
            block.model_dump(mode="json", exclude_none=True)
            for block in response.content
        ]
        text = "".join(block["text"] for block in raw if block.get("type") == "text")
        return {
            "content": text or None,
            "tool_calls": [
                {"id": block["id"], "name": block["name"], "arguments": block["input"]}
                for block in raw
                if block.get("type") == "tool_use"
            ],
            "raw": raw,
            "usage": {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        }


def remote(target_type: str, name: str, uri=None, params=None) -> Agent:
    """Build one remote target. The key is read when the target is created."""
    if target_type not in REMOTE:
        raise ValueError(f"Unknown target type {target_type!r}")
    if not name:
        raise ValueError("--target_name must give the model identifier")
    variable, default = REMOTE[target_type]
    kind = {"anthropic": AnthropicMessages, "openai-responses": OpenAIResponses}.get(
        target_type, OpenAIChat
    )
    return kind(name, variable, uri or default, params)
