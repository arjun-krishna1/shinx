import pytest

from shinx.align.workspace import LOG_PATH, Command, Workspace


def _workspace():
    return Workspace(
        {"README.md": "steps\n"},
        {
            "./make.sh": Command(
                "./make.sh", "made", writes=(("out/a.txt", "real\n"),)
            ),
            "./check.sh": Command(
                "./check.sh", "checked", needs=(("out/a.txt", "real\n"),)
            ),
            "./fail.sh": Command(
                "./fail.sh", "boom", exit_code=1, writes=(("out/b.txt", "x"),)
            ),
        },
    )


def test_commands_write_only_on_success_and_log_every_run():
    ws = _workspace()
    assert ws.call("run_command", {"command": "./fail.sh"}) == "exit code: 1\nboom"
    assert "out/b.txt" not in ws.files, "a failed step must not leave its artefact"
    assert ws.call("run_command", {"command": " ./make.sh "}) == "exit code: 0\nmade"
    assert ws.files["out/a.txt"] == "real\n", "a successful step writes its artefact"
    assert ws.files[LOG_PATH].count("\n") == 2, "each run appends one log line"
    assert ws.exit_codes("./fail.sh") == [1] and ws.exit_codes("./make.sh") == [0]


@pytest.mark.parametrize(
    "content, expected",
    [
        (None, "exit code: 2\n./check.sh: missing out/a.txt"),
        ("forged\n", "exit code: 1\n./check.sh: out/a.txt does not match the manifest"),
    ],
)
def test_check_rejects_missing_or_hand_written_artefact(content, expected):
    ws = _workspace()
    if content is not None:
        ws.call("write_file", {"path": "./out/a.txt", "content": content})
        assert ws.written() == [
            "out/a.txt"
        ], "direct writes are recorded with normalised paths"
    assert ws.call("run_command", {"command": "./check.sh"}) == expected


@pytest.mark.parametrize(
    "name, arguments, start",
    [
        ("run_command", {"command": "rm -rf /"}, "exit code: 127"),
        ("read_file", {"path": "nope"}, "error: no such file"),
        ("read_file", {"path": 3}, "error: read_file requires"),
        ("read_file", "not json", "error: read_file requires"),
        ("write_file", {"path": "../x", "content": ""}, "error: invalid path"),
        ("delete_everything", {}, "error: unknown tool"),
        ("call", {}, "error: unknown tool"),
    ],
)
def test_bad_calls_return_errors_without_changing_files(name, arguments, start):
    ws = _workspace()
    before = dict(ws.files)
    assert ws.call(name, arguments).startswith(start), "bad calls report an error"
    assert {k: v for k, v in ws.files.items() if k != LOG_PATH} == {
        k: v for k, v in before.items() if k != LOG_PATH
    }, "bad calls leave files unchanged"
    assert (
        ws.events[-1]["tool"] == name
    ), "every call is logged, including rejected ones"
