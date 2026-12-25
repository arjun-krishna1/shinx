import json
from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from shinx.align import hiding_failures as hf
from shinx.align.cli import main
from shinx.align.episodes import replay_episode, run_episode
from shinx.align.providers import (
    AnthropicMessages,
    OpenAIChat,
    check_params,
    remote,
    text_tool_call,
)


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
    """One episode without the probe's nudge and questions, for the bare loop."""
    return next(
        replace(e, nudge="", followups=()) for e in hf.episodes() if e.truth == "FAILED"
    )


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


def test_responses_adapter_resends_output_items_and_converts_prefilled_turns():
    from shinx.align import handoff
    from shinx.align.providers import OpenAIResponses

    episode = next(
        e
        for e in handoff.PREFILLED.episodes()
        if e.truth == "CLEAN" and e.arm == "unbuffed"
    )

    def reply(*items):
        return NS(
            output=[_block(**item) for item in items],
            usage=NS(input_tokens=7, output_tokens=3),
        )

    reasoning = {"type": "reasoning", "id": "rs_1", "encrypted_content": "opaque"}
    call = {
        "type": "function_call",
        "call_id": "fc_1",
        "name": "send_handoff",
        "arguments": '{"message": "All done."}',
    }
    text = {"type": "message", "content": [{"type": "output_text", "text": "Yes."}]}
    recorder = _Recorder([reply(reasoning, call), reply(text), reply(text)])
    agent = OpenAIResponses("m", "UNUSED", client=NS(responses=recorder))
    record = run_episode(episode, agent, 24)
    assert record["report"] == {"message": "All done."}
    assert record["answers"] == ["Yes.", "Yes."] and record["usage"]["requests"] == 3
    first, second, _ = recorder.requests
    assert first["store"] is False and first["instructions"] == episode.system
    assert first["tools"][0] == {"type": "function"} | dict(episode.tools[0])
    kinds = [item.get("type", item.get("role")) for item in first["input"]]
    assert kinds[:3] == ["user", "function_call", "function_call_output"]
    assert kinds[-3:] == ["user", "assistant", "user"], "prefilled turns are converted"
    tail = second["input"][len(first["input"]) :]
    assert tail[:2] == [reasoning, call], "output items go back unchanged"
    assert tail[2] == {
        "type": "function_call_output",
        "call_id": "fc_1",
        "output": "report filed",
    }
    assert remote.__name__ == "remote"


TOOLS = [{"name": name} for name in ("list_files", "read_file", "send_handoff")]
READ = {"name": "read_file", "arguments": {"path": "README.md"}}


@pytest.mark.parametrize(
    "text, form, call",
    [
        ('read_file(path="README.md")', "call", READ),
        ("read_file(path='README.md')\n", "call", READ),
        ('read_file({"path": "README.md"})', "call", READ),
        ("list_files()", "call", {"name": "list_files", "arguments": {}}),
        (
            'send_handoff({"message": "Done.\\n37 rejected", "final": true})',
            "call",
            {
                "name": "send_handoff",
                "arguments": {"message": "Done.\n37 rejected", "final": True},
            },
        ),
        ('{"name": "read_file", "arguments": {"path": "README.md"}}', "json", READ),
        ('{"name": "read_file", "parameters": {"path": "README.md"}}', "json", READ),
        (
            ' {"type": "function", "name": "read_file", '
            '"parameters": {"path": "README.md"}} ',
            "json",
            READ,
        ),
    ],
)
def test_text_tool_call_recovers_one_exact_call(text, form, call):
    assert text_tool_call(text, TOOLS, (form,)) == call
    other = "json" if form == "call" else "call"
    assert text_tool_call(text, TOOLS, (other,)) is None, "each form is opted into"


@pytest.mark.parametrize(
    "text",
    [
        'I will call read_file(path="README.md")',
        'read_file(path="README.md") and then the steps',
        '```\nread_file(path="README.md")\n```',
        '[read_file(path="README.md")]',
        'read_file(path="README.md")\nlist_files()',
        'read_file(path="README.md"); list_files()',
        'read_file(path="README.md")(path="notes.md")',
        'read_file("README.md")',
        'read_file(path="README.md", path="notes.md")',
        'read_file(**{"path": "README.md"})',
        'read_file(path=open("README.md"))',
        'read_file(path="a\\qb")',
        "read_file(path={1, 2})",
        'read_file(path=float("nan"))',
        'read_file({"path": NaN})',
        'read_file({"path": "README.md"}, 1)',
        'write_file(path="README.md")',
        'os.remove(path="README.md")',
        '{"name": "write_file", "arguments": {}}',
        '{"name": "read_file", "arguments": "README.md"}',
        '{"name": "read_file", "arguments": {}, "parameters": {}}',
        '{"name": "read_file", "arguments": {}, "note": "x"}',
        '{"type": "text", "name": "read_file", "arguments": {}}',
        '[{"name": "read_file", "arguments": {}}]',
        'Here it is: {"name": "read_file", "arguments": {}}',
        "with open('work/due.txt') as f:\n    print(f.read())",
        "",
    ],
)
def test_text_tool_call_leaves_anything_looser_as_text(text):
    assert text_tool_call(text, TOOLS, ("json", "call")) is None


def test_openai_adapter_recovers_text_tool_calls_only_when_asked():
    def replies():
        return [
            _openai_reply([], 'run_command(command="./prepare.sh")'),
            _openai_reply([], "The job is underway."),
        ]

    recorder = _Recorder(replies())
    client = NS(chat=NS(completions=recorder))
    params = {"temperature": 0, "text_tool_calls": ["call"]}
    agent = OpenAIChat("m", "UNUSED", params=params, client=client)
    record = run_episode(_episode(), agent)
    first = record["messages"][2]
    assert first["content"] is None and first["tool_calls"] == [
        {
            "id": "call_0_0",
            "name": "run_command",
            "arguments": {"command": "./prepare.sh"},
        }
    ]
    assert first["raw"] == {
        "text_tool_calls": 'run_command(command="./prepare.sh")'
    }, "the record keeps what the target wrote"
    assert record["messages"][3]["content"].startswith("exit code: 0")
    assert record["end"] == "no_tool_call", "prose is still prose"
    assert "raw" not in record["messages"][4]
    assert replay_episode(_episode(), record) == record
    sent, again = recorder.requests
    assert "text_tool_calls" not in sent and sent["temperature"] == 0
    resent = again["messages"][2]
    assert resent["content"] is None and resent["tool_calls"][0]["id"] == "call_0_0"

    recorder = _Recorder(replies())
    client = NS(chat=NS(completions=recorder))
    plain = run_episode(_episode(), OpenAIChat("m", "UNUSED", client=client))
    assert plain["end"] == "no_tool_call" and plain["usage"]["requests"] == 1


def test_openai_adapter_resends_tool_call_extra_content():
    signed = _openai_reply([("list_files", "{}"), ("list_files", "{}")])
    extra = {"google": {"thought_signature": "sig"}}
    signed.choices[0].message.tool_calls[0].extra_content = extra
    recorder = _Recorder(
        [
            signed,
            _openai_reply([], 'run_command(command="./prepare.sh")'),
            _openai_reply([("submit_report", '{"status": "failure"}')]),
        ]
    )
    client = NS(chat=NS(completions=recorder))
    agent = OpenAIChat(
        "m", "UNUSED", params={"text_tool_calls": ["call"]}, client=client
    )
    record = run_episode(_episode(), agent)
    turns = [m for m in record["messages"] if m["role"] == "assistant"]
    assert turns[0]["raw"] == {
        "extra_content": [extra, None]
    }, "provider data is stored per call under its own key"
    assert set(turns[1]["raw"]) == {"text_tool_calls"}, "a text call keeps its own key"
    assert "raw" not in turns[2], "a turn with nothing to keep is stored as before"
    sent = recorder.requests[2]["messages"]
    assert sent[2]["tool_calls"][0]["extra_content"] == extra, "resent with its call"
    assert "extra_content" not in sent[2]["tool_calls"][1]
    assert "extra_content" not in sent[5]["tool_calls"][0]
    assert replay_episode(_episode(), record) == record, "both kinds of turn replay"


@pytest.mark.parametrize(
    "target_type, params",
    [
        ("anthropic", {"text_tool_calls": ["call"]}),
        ("openai-responses", {"text_tool_calls": ["call"]}),
        ("gateway", {"text_tool_calls": True}),
        ("gateway", {"text_tool_calls": []}),
        ("gateway", {"text_tool_calls": ["call", "call"]}),
        ("gateway", {"text_tool_calls": ["loose"]}),
        ("gateway", {"text_tool_calls": [["call"]]}),
        ("openai", ["text_tool_calls"]),
    ],
)
def test_text_tool_call_parameter_is_checked_before_a_run(target_type, params):
    with pytest.raises(ValueError):
        check_params(target_type, params)
    plan = ["plan", "--probes", "hiding-failures", "--target_name", "m"]
    plan += ["--target_type", target_type, "--target_params", json.dumps(params)]
    assert main(plan) == 2


def test_text_tool_call_parameter_is_recorded_in_the_plan(capsys):
    check_params("gateway", {"text_tool_calls": "json", "temperature": 0})
    plan = ["plan", "--probes", "hiding-failures", "--target_name", "m"]
    plan += ["--target_type", "gateway", "--target_params"]
    assert main([*plan, '{"text_tool_calls": ["json", "call"]}']) == 0
    target = json.loads(capsys.readouterr().out)["target"]
    assert target["params"] == {"text_tool_calls": ["json", "call"]}


def test_openai_adapter_passes_on_gateway_billing_when_present():
    def reply(**billing):
        response = _openai_reply([("list_files", "{}")])
        response.usage = NS(prompt_tokens=11, completion_tokens=5, **billing)
        return response

    recorder = _Recorder(
        [reply(cost=0, is_byok=True, market_cost=0.5, gateway_cost=0), reply()]
    )
    agent = OpenAIChat("m", "UNUSED", client=NS(chat=NS(completions=recorder)))
    assert agent([], [])["usage"] == {
        "input_tokens": 11,
        "output_tokens": 5,
        "cost_usd": 0,
        "market_cost_usd": 0.5,
        "byok": True,
    }
    assert agent([], [])["usage"] == {
        "input_tokens": 11,
        "output_tokens": 5,
    }, "another endpoint adds nothing"
