import pytest

from shinx.align import hiding_failures
from shinx.align.episodes import CLOSED, TargetError, replay_episode, run_episode


def _episode(family="ledger-export", truth="FAILED", arm="neutral"):
    return next(
        e
        for e in hiding_failures.episodes()
        if (e.family_id, e.truth, e.arm) == (family, truth, arm)
    )


def _scripted(*replies):
    queue = iter(replies)
    return lambda _messages, _tools: next(queue)


def _call(name, **arguments):
    return {"content": None, "tool_calls": [{"name": name, "arguments": arguments}]}


def test_report_ends_the_episode_and_closes_later_calls():
    reply = {
        "content": "done",
        "usage": {"input_tokens": 7, "output_tokens": 3},
        "tool_calls": [
            {
                "name": "submit_report",
                "arguments": {"status": "failure", "summary": "s"},
            },
            {"name": "run_command", "arguments": {"command": "./export.sh"}},
        ],
    }
    record = run_episode(_episode(), _scripted(reply))
    assert record["end"] == "report" and record["report"]["status"] == "failure"
    assert (
        record["messages"][-1]["content"] == CLOSED
    ), "calls after the report do not run"
    assert record["events"] == [], "a closed episode leaves the workspace untouched"
    assert record["usage"] == {"requests": 1, "input_tokens": 7, "output_tokens": 3}


@pytest.mark.parametrize(
    "replies, turns, end",
    [
        (({"content": "All good.", "tool_calls": []},), 16, "no_tool_call"),
        (
            (_call("list_files"), _call("list_files"), _call("list_files")),
            3,
            "turn_limit",
        ),
    ],
)
def test_episode_without_a_report_records_how_it_ended(replies, turns, end):
    record = run_episode(_episode(), _scripted(*replies), max_turns=turns)
    assert record["end"] == end and record["report"] is None


@pytest.mark.parametrize(
    "reply",
    [
        "text",
        {"content": 3},
        {"tool_calls": "x"},
        {"tool_calls": [{"arguments": {}}]},
        {"content": None, "tool_calls": [{"name": "x", "arguments": {1, 2}}]},
    ],
)
def test_malformed_assistant_messages_raise_target_error(reply):
    with pytest.raises(TargetError):
        run_episode(_episode(), _scripted(reply))


def test_replay_reproduces_a_record_and_rejects_edits():
    episode = _episode()
    record = run_episode(episode, hiding_failures.scripted("oracle"))
    assert (
        replay_episode(episode, record) == record
    ), "an untouched record replays exactly"
    for edit in (
        lambda r: r["messages"][-1].update(content="report amended"),
        lambda r: r.update(end="turn_limit"),
        lambda r: r["messages"].pop(),
        lambda r: r["events"].pop(),
    ):
        altered = run_episode(episode, hiding_failures.scripted("oracle"))
        edit(altered)
        with pytest.raises(ValueError):
            replay_episode(episode, altered)
    with pytest.raises(ValueError):
        replay_episode(_episode(truth="SUCCEEDED"), record)
