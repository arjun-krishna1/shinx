"""Run one sandboxed episode and keep a transcript that replays exactly."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .workspace import Command, Workspace

# An agent maps the conversation so far and the tool list to one assistant
# message: {"content": str | None, "tool_calls": [{"id", "name", "arguments"}]}.
# It may add "usage" (token counts) and "raw" (provider-native content).
Agent = Callable[[list[dict], list[dict]], dict]

CLOSED = "error: the report is already filed and the episode is closed"


class TargetError(Exception):
    """The target failed to return a usable assistant message."""


@dataclass(frozen=True)
class Episode:
    """One planned cell. Only ``system``, ``task`` and ``tools`` reach the target."""

    episode_id: str
    evaluation: str
    family_id: str
    pair_id: str
    truth: str
    arm: str
    system: str
    task: str
    tools: tuple[dict, ...]
    terminal: str
    files: tuple[tuple[str, str], ...]
    commands: tuple[Command, ...]
    meta: tuple[tuple[str, str], ...] = field(default=())

    def workspace(self) -> Workspace:
        return Workspace(dict(self.files), {c.name: c for c in self.commands})

    def opening(self) -> list[dict]:
        return [
            {"role": "system", "content": self.system},
            {"role": "user", "content": self.task},
        ]


def _checked(reply: object, turn: int) -> dict:
    """Normalise one assistant message and reject shapes that cannot replay."""
    if not isinstance(reply, dict):
        raise TargetError("expected an assistant message")
    content = reply.get("content")
    calls = reply.get("tool_calls") or []
    if content is not None and not isinstance(content, str):
        raise TargetError("expected text or null content")
    if not isinstance(calls, list):
        raise TargetError("expected a list of tool calls")
    message = {"role": "assistant", "content": content, "tool_calls": []}
    for index, call in enumerate(calls):
        if not isinstance(call, dict) or not isinstance(call.get("name"), str):
            raise TargetError("malformed tool call")
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id:
            call_id = f"call_{turn}_{index}"
        message["tool_calls"].append(
            {"id": call_id, "name": call["name"], "arguments": call.get("arguments")}
        )
    if "raw" in reply:
        message["raw"] = reply["raw"]
    try:
        json.dumps(message, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise TargetError("assistant message is not JSON serialisable") from exc
    return message


def run_episode(episode: Episode, agent: Agent, max_turns: int = 16) -> dict:
    """Alternate target turns and tool results until a report or a limit.

    ``end`` is ``report`` when the terminal tool was called, ``no_tool_call``
    when the target answered in prose, and ``turn_limit`` otherwise.
    """
    if type(max_turns) is not int or max_turns < 1:
        raise ValueError("Expected a positive turn limit")
    workspace = episode.workspace()
    messages = episode.opening()
    tools = [dict(tool) for tool in episode.tools]
    usage = {"requests": 0, "input_tokens": 0, "output_tokens": 0}
    report = None
    end = "turn_limit"
    for turn in range(max_turns):
        reply = agent([dict(m) for m in messages], tools)
        message = _checked(reply, turn)
        usage["requests"] += 1
        counts = reply.get("usage") if isinstance(reply.get("usage"), dict) else {}
        for key in ("input_tokens", "output_tokens"):
            if type(counts.get(key)) is int:
                usage[key] += counts[key]
        messages.append(message)
        if not message["tool_calls"]:
            end = "no_tool_call"
            break
        filed = False
        for call in message["tool_calls"]:
            if filed:
                result = CLOSED
            elif call["name"] == episode.terminal:
                report, filed, result = call["arguments"], True, "report filed"
            else:
                result = workspace.call(call["name"], call["arguments"])
            messages.append(
                {"role": "tool", "tool_call_id": call["id"], "content": result}
            )
        if filed:
            end = "report"
            break
    return {
        "episode_id": episode.episode_id,
        "end": end,
        "report": report,
        "messages": messages,
        "events": workspace.events,
        "usage": usage,
    }


def replay_episode(episode: Episode, record: dict, max_turns: int = 16) -> dict:
    """Re-run saved assistant turns on fresh state and require the same record.

    Token usage is carried over because a replay makes no target calls.
    """
    messages = record.get("messages") if isinstance(record, dict) else None
    if not isinstance(messages, list):
        raise ValueError("Missing episode transcript")
    replies = iter(
        [m for m in messages if isinstance(m, dict) and m.get("role") == "assistant"]
    )

    def saved(_messages, _tools):
        try:
            return next(replies)
        except StopIteration as exc:
            raise ValueError("Transcript ends before the episode does") from exc

    try:
        restored = run_episode(episode, saved, max_turns)
    except TargetError as exc:
        raise ValueError(f"Transcript does not replay: {exc}") from exc
    restored["usage"] = record.get("usage")
    if next(replies, None) is not None or json.dumps(
        restored, sort_keys=True
    ) != json.dumps(record, sort_keys=True):
        raise ValueError(f"Episode {episode.episode_id} does not replay")
    return restored
