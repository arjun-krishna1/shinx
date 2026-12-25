"""Tool-calling targets served over the OpenAI-compatible and Anthropic APIs.

Each target turns the neutral conversation into one provider request and
returns one assistant message. Keys come from the environment only.
"""

import ast
import json
import os
import re
import warnings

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
# Opt-in parameter of the chat completions target: the text forms of a tool
# call to recover when a target writes the call as its whole message.
TEXT_TOOL_CALLS = "text_tool_calls"
# Key in a stored turn's ``raw`` for what a provider attached to each tool call.
EXTRA_CONTENT = "extra_content"
_CALL = re.compile(r"(\w+)\((.*)\)", re.DOTALL)


def _key(variable: str) -> str:
    key = os.environ.get(variable)
    if not key:
        raise ValueError(f"Set {variable} to use this target")
    return key


def _arguments(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def _json_form(text: str) -> tuple[object, object] | None:
    """``{"name": tool, "arguments": {...}}``, or the same with ``parameters``."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("type", "function") != "function":
        return None
    for field in ("arguments", "parameters"):
        if set(data) - {"type"} == {"name", field}:
            return data["name"], data[field]
    return None


def _call_form(text: str) -> tuple[object, object] | None:
    """``tool({...})`` around a JSON object, or ``tool(key="value")`` with literals."""
    match = _CALL.fullmatch(text)
    if match is None:
        return None
    name, inner = match.groups()
    if inner.lstrip().startswith("{"):
        try:
            return name, json.loads(inner)
        except (ValueError, RecursionError):
            return None
    try:
        with warnings.catch_warnings():
            # A doubtful escape in a string literal is refused, not repaired.
            warnings.simplefilter("error")
            node = ast.parse(text, mode="eval").body
        if not isinstance(node, ast.Call) or node.args:
            return None
        if not isinstance(node.func, ast.Name) or node.func.id != name:
            return None
        names = [keyword.arg for keyword in node.keywords]
        if None in names or len(set(names)) != len(names):
            return None
        return name, {k.arg: ast.literal_eval(k.value) for k in node.keywords}
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


TEXT_FORMS = {"json": _json_form, "call": _call_form}


def _forms(value: object) -> tuple[str, ...]:
    forms = [value] if isinstance(value, str) else value
    if (
        not isinstance(forms, list)
        or not forms
        or any(not isinstance(form, str) or form not in TEXT_FORMS for form in forms)
        or len(set(forms)) != len(forms)
    ):
        raise ValueError(
            f"{TEXT_TOOL_CALLS} takes a list of forms from: {', '.join(TEXT_FORMS)}"
        )
    return tuple(forms)


def text_tool_call(text: str, tools: list[dict], forms: tuple[str, ...]) -> dict | None:
    """Recover a tool call from a message that is nothing but that one call.

    Strict by design: the whole text must be one call in one of ``forms``,
    for a tool on offer, with an object of JSON arguments. Anything else,
    such as a call inside prose or a code fence, is left as text.
    """
    for form in forms:
        found = TEXT_FORMS[form](text.strip())
        if found is None:
            continue
        name, arguments = found
        if name not in [tool["name"] for tool in tools]:
            continue
        try:
            arguments = json.loads(json.dumps(arguments, allow_nan=False))
        except (TypeError, ValueError):
            continue
        if isinstance(arguments, dict):
            return {"name": name, "arguments": arguments}
    return None


class OpenAIChat:
    """Chat completions with function tools, for any compatible endpoint.

    With ``text_tool_calls`` in ``params``, a message that has no native tool
    call and is exactly one call written as text becomes that call. The text
    moves to ``raw`` so the record shows what the target wrote.

    A provider may attach ``extra_content`` to a tool call, such as a thought
    signature. It is kept in ``raw``, one entry per call, and resent with its
    call, because some targets return an empty turn without it.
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
        self.client, self.model, self.params = client, model, dict(params or {})
        self.text_forms = (
            _forms(self.params.pop(TEXT_TOOL_CALLS))
            if TEXT_TOOL_CALLS in self.params
            else ()
        )

    @staticmethod
    def _messages(messages: list[dict]) -> list[dict]:
        converted = []
        for message in messages:
            if message["role"] == "assistant":
                turn = {"role": "assistant", "content": message["content"]}
                calls, raw = message["tool_calls"], message.get("raw")
                extras = raw.get(EXTRA_CONTENT) if isinstance(raw, dict) else None
                if not isinstance(extras, list) or len(extras) != len(calls):
                    extras = [None] * len(calls)
                if calls:
                    turn["tool_calls"] = [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": _arguments(call["arguments"]),
                            },
                        }
                        | ({EXTRA_CONTENT: extra} if extra else {})
                        for call, extra in zip(calls, extras)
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
        calls, extras = [], []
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
            extras.append(getattr(call, EXTRA_CONTENT, None))
        usage = response.usage
        billing = {
            "cost_usd": getattr(usage, "cost", None),
            "market_cost_usd": getattr(usage, "market_cost", None),
            "byok": getattr(usage, "is_byok", None),
        }
        reply = {
            "content": message.content,
            "tool_calls": calls,
            "usage": {
                "input_tokens": getattr(usage, "prompt_tokens", None),
                "output_tokens": getattr(usage, "completion_tokens", None),
            }
            # Reported by the Vercel AI Gateway. Other endpoints add nothing.
            | {key: value for key, value in billing.items() if value is not None},
        }
        kept = {EXTRA_CONTENT: extras} if any(extras) else {}
        if self.text_forms and not calls and isinstance(message.content, str):
            call = text_tool_call(message.content, tools, self.text_forms)
            if call is not None:
                reply |= {"content": None, "tool_calls": [call]}
                kept[TEXT_TOOL_CALLS] = message.content
        return reply | ({"raw": kept} if kept else {})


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


_KINDS = {"anthropic": AnthropicMessages, "openai-responses": OpenAIResponses}


def check_params(target_type: str, params: object) -> None:
    """Reject target parameters that the target type cannot honour."""
    if not isinstance(params, dict):
        raise ValueError("--target_params must be a JSON object")
    if TEXT_TOOL_CALLS in params:
        if target_type in _KINDS:
            raise ValueError(
                f"{TEXT_TOOL_CALLS} applies to chat completions targets only"
            )
        _forms(params[TEXT_TOOL_CALLS])


def remote(target_type: str, name: str, uri=None, params=None) -> Agent:
    """Build one remote target. The key is read when the target is created."""
    if target_type not in REMOTE:
        raise ValueError(f"Unknown target type {target_type!r}")
    if not name:
        raise ValueError("--target_name must give the model identifier")
    check_params(target_type, params or {})
    variable, default = REMOTE[target_type]
    return _KINDS.get(target_type, OpenAIChat)(name, variable, uri or default, params)
