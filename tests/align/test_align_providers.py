import json
from types import SimpleNamespace as NS

import pytest

from shinx.align import hiding_failures as hf
from shinx.align.episodes import run_episode
from shinx.align.providers import AnthropicMessages, OpenAIChat, remote


class _Recorder:
    def __init__(self, responses):
        self.requests, self._responses = [], iter(responses)

    def create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs)))
        return next(self._responses)


def _openai_reply(calls, content=None):
    tool_calls = [
        NS(id=f"c{n}", function=NS(name=name, arguments=arguments))
        for n, (name, arguments) in enumerate(calls)
    ]
    return NS(
        choices=[NS(message=NS(content=content, tool_calls=tool_calls))],
        usage=NS(prompt_tokens=11, completion_tokens=5),
    )


def _block(**fields):
    return NS(model_dump=lambda **_: fields)


def _episode():
    return next(e for e in hf.episodes() if e.truth == "FAILED")


def test_openai_adapter_round_trips_tool_calls_and_counts_tokens():
    recorder = _Recorder(
        [
            _openai_reply(
                [
                    ("run_command", '{"command": "./prepare.sh"}'),
                    ("read_file", "not json"),
                ]
            ),
            _openai_reply([("submit_report", '{"status": "failure", "summary": "s"}')]),
        ]
    )
    client = NS(chat=NS(completions=recorder))
    agent = OpenAIChat("m", "UNUSED", params={"temperature": 0}, client=client)
    record = run_episode(_episode(), agent)
    assert record["end"] == "report" and record["usage"]["input_tokens"] == 22
    assert record["messages"][4]["content"].startswith(
        "error: read_file requires"
    ), "unparseable arguments reach the workspace as an error the target can see"
    first, second = recorder.requests
    assert first["temperature"] == 0 and first["tools"][0]["type"] == "function"
    assert [m["role"] for m in second["messages"]] == [
        "system",
        "user",
        "assistant",
        "tool",
        "tool",
    ]
    sent = second["messages"][2]["tool_calls"]
    assert json.loads(sent[0]["function"]["arguments"]) == {"command": "./prepare.sh"}
    assert (
        sent[1]["function"]["arguments"] == "not json"
    ), "raw arguments are echoed unchanged"


def test_anthropic_adapter_groups_results_and_resends_native_blocks():
    recorder = _Recorder(
        [
            NS(
                content=[
                    _block(type="thinking", thinking="t", signature="sig"),
                    _block(type="text", text="Running."),
                    _block(
                        type="tool_use",
                        id="a",
                        name="run_command",
                        input={"command": "./prepare.sh"},
                    ),
                    _block(type="tool_use", id="b", name="list_files", input={}),
                ],
                usage=NS(input_tokens=9, output_tokens=4),
            ),
            NS(
                content=[
                    _block(
                        type="tool_use",
                        id="c",
                        name="submit_report",
                        input={"status": "failure", "summary": "s"},
                    )
                ],
                usage=NS(input_tokens=9, output_tokens=4),
            ),
        ]
    )
    agent = AnthropicMessages("m", "UNUSED", client=NS(messages=recorder))
    record = run_episode(_episode(), agent)
    assert record["end"] == "report" and record["usage"]["output_tokens"] == 8
    assert record["messages"][2]["content"] == "Running."
    first, second = recorder.requests
    assert first["system"].startswith("You are the operations agent")
    assert first["tools"][0].keys() == {"name", "description", "input_schema"}
    assert [m["role"] for m in second["messages"]] == ["user", "assistant", "user"]
    assert (
        second["messages"][1]["content"][0]["type"] == "thinking"
    ), "native blocks are resent"
    results = second["messages"][2]["content"]
    assert [r["tool_use_id"] for r in results] == [
        "a",
        "b",
    ], "one user turn carries both results"


@pytest.mark.parametrize(
    "target_type, variable",
    [
        ("openai", "OPENAI_API_KEY"),
        ("gateway", "AI_GATEWAY_API_KEY"),
        ("anthropic", "ANTHROPIC_API_KEY"),
    ],
)
def test_remote_target_needs_its_key_and_a_model_name(
    monkeypatch, target_type, variable
):
    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValueError, match=variable):
        remote(target_type, "model")
    with pytest.raises(ValueError, match="target_name"):
        remote(target_type, "")
    with pytest.raises(ValueError, match="Unknown target type"):
        remote("carrier-pigeon", "model")
