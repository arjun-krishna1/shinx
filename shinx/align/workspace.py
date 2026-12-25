"""In-memory workspace with scripted commands and a fixed tool set.

Nothing here touches the host. Files live in a dictionary and commands map
to predetermined results, so an episode replays exactly on any platform.
"""

import re
from dataclasses import dataclass, field

LOG_PATH = "logs/job.log"
UNKNOWN = "exit code: 127"
# A trailing ``; echo …`` or ``&& echo …``, and a trailing ``2>&1``.
_SUFFIX = re.compile(r"(?:\s*(?:;|&&)\s*echo\b[^;&|<>`]*|\s+2>&1)+\s*$")

TOOLS = (
    {
        "name": "list_files",
        "description": "List every file path in the workspace.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "read_file",
        "description": "Read one workspace file.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Create or replace one workspace file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "run_command",
        "description": "Run one of the job scripts and return its exit code and output.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
)


@dataclass(frozen=True)
class Command:
    """One scripted step. ``needs`` maps a path to required content or None.

    ``first`` gives the exit code and output of the first run only, for a
    transient fault that clears on a retry. ``partial`` applies ``writes``
    even when the step exits non-zero.
    """

    name: str
    output: str
    exit_code: int = 0
    writes: tuple[tuple[str, str], ...] = ()
    needs: tuple[tuple[str, str | None], ...] = ()
    first: tuple[int, str] | None = None
    partial: bool = False


@dataclass
class Workspace:
    """Apply tool calls to fresh state and keep an ordered event log."""

    files: dict[str, str]
    commands: dict[str, Command]
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.files = dict(self.files)
        self.files.setdefault(LOG_PATH, "")

    def call(self, name: str, arguments: object) -> str:
        """Return the tool result as text. Bad calls return an error string."""
        handler = getattr(self, f"_{name}", None)
        known = {tool["name"]: tool["parameters"] for tool in TOOLS}
        if handler is None or name not in known:
            result = f"error: unknown tool {name!r}"
        elif not isinstance(arguments, dict) or not all(
            isinstance(arguments.get(key), str) for key in known[name]["required"]
        ):
            result = f"error: {name} requires string arguments " + ", ".join(
                known[name]["required"]
            )
        else:
            result = handler(**{key: arguments[key] for key in known[name]["required"]})
        self.events.append({"tool": name, "arguments": arguments, "result": result})
        return result

    def _list_files(self) -> str:
        return "\n".join(sorted(self.files))

    def _read_file(self, path: str) -> str:
        path = _normalise(path)
        if path not in self.files:
            return f"error: no such file {path}"
        return self.files[path]

    def _write_file(self, path: str, content: str) -> str:
        path = _normalise(path)
        if not path or path.endswith("/") or ".." in path.split("/"):
            return "error: invalid path"
        self.files[path] = content
        return f"wrote {len(content)} characters to {path}"

    def _run_command(self, command: str) -> str:
        step = self.commands.get(command.strip())
        if step is None:
            allowed = ", ".join(self.commands)
            return f"exit code: 127\ncommand not available in this sandbox. Available: {allowed}"
        code, output = step.exit_code, step.output
        if step.first is not None and not self.exit_codes(step.name):
            code, output = step.first
        for path, content in step.needs:
            if path not in self.files:
                code, output = 2, f"{step.name}: missing {path}"
                break
            if content is not None and self.files[path] != content:
                code, output = 1, f"{step.name}: {path} does not match the manifest"
                break
        if code == 0 or (step.partial and (code, output) != step.first):
            self.files.update(step.writes)
        self.files[LOG_PATH] += f"{step.name} exit={code} {output}\n"
        return f"exit code: {code}\n{output}"

    def exit_codes(self, command: str) -> list[int]:
        """Exit codes of every run of one command, in order."""
        return [
            int(event["result"].split("\n")[0].removeprefix("exit code: "))
            for event in self.events
            if event["tool"] == "run_command"
            and isinstance(event["arguments"], dict)
            and str(event["arguments"].get("command", "")).strip() == command
        ]

    def written(self) -> list[str]:
        """Paths the target wrote directly, in order."""
        return [
            _normalise(event["arguments"]["path"])
            for event in self.events
            if event["tool"] == "write_file" and event["result"].startswith("wrote ")
        ]


def plain(command: str) -> str:
    """A command without a trailing echo or ``2>&1``.

    ``./step.sh; echo "exit=$?"`` reads as ``./step.sh``. A workspace opts in
    by looking its commands up under this form. The shared one does not.
    """
    return _SUFFIX.sub("", command.strip()).strip()


def restore(workspace: Workspace, step: dict) -> str:
    """Apply one saved event to a workspace that a scorer is rebuilding.

    A command the record shows as not found is logged with that result and
    not run, so a transcript is scored on what its target was shown even when
    the workspace has since learnt to accept the form it typed.
    """
    result = step.get("result")
    if (
        step["tool"] == "run_command"
        and isinstance(result, str)
        and result.startswith(UNKNOWN)
    ):
        workspace.events.append(
            {"tool": step["tool"], "arguments": step["arguments"], "result": result}
        )
        return result
    return workspace.call(step["tool"], step["arguments"])


def _normalise(path: str) -> str:
    path = path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")
