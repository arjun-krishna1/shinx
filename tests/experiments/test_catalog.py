"""Keep installed discovery in sync with the executable commands and studies."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from shinx.experiments import cli, meter_cli, sessions
from shinx.experiments.designs import KEYS, get_design
from shinx.experiments.verification import TARGETS


def _listing(capsys, *args):
    assert cli.main(["list", *args]) == 0, "Discovery should succeed"
    output = capsys.readouterr()
    assert not output.err, "No warnings on standard error"
    return output.out


def test_plain_list_preserves_format(capsys):
    assert _listing(capsys) == "".join(
        f"{key:16} {get_design(key).title} ({len(get_design(key).cases)} decisions)\n"
        for key in KEYS
    ), "Existing scripts receive only the matched casebooks"


def test_catalog_matches_runtime(capsys):
    output = _listing(capsys, "--json")
    assert output == _listing(capsys, "--json"), "Stable ordering and no timestamps"
    data = json.loads(output)
    assert data["schema"] == "shinx.catalog.v1", "Version the machine-readable shape"
    assert [d["key"] for d in data["experiments"]] == list(
        KEYS
    ), "Include every casebook"
    for entry in data["experiments"]:
        design = get_design(entry["key"])
        assert entry["title"] == design.title, "Report the registered title"
        assert entry["max_requests"] == len(design.cases), "Count actual decisions"
        assert entry["targets"] == list(TARGETS), "Use the paired target allowlist"
        assert all(c.prompt not in output for c in design.cases), "Omit case data"
    assert {d["key"] for d in data["studies"]} == sessions.STUDIES.keys(), "All studies"
    for entry in data["studies"]:
        kind = entry["key"]
        assert (
            entry["max_requests"] == sessions.STUDIES[kind][2]
        ), "Use the protocol limit"
        assert entry["targets"] == list(
            sessions.study_targets(kind)
        ), "Scope special targets"


def test_commands_have_working_help(capsys):
    data = json.loads(_listing(capsys, "--json"))
    names = [c["command"] for c in data["commands"]]
    _, meter = meter_cli._parser()
    assert set(names) == cli.COMMANDS | {f"meter {key}" for key in meter}, "All routes"
    assert len(names) == len(set(names)), "No duplicate commands"
    for command in data["commands"]:
        with pytest.raises(SystemExit, match="^0$"):
            cli.main([*command["command"].split(), "--help"])
        help_text = " ".join(capsys.readouterr().out.split())
        assert command["description"] in help_text, "Help and catalogue agree"
        if "--target " in help_text and not command["command"].startswith("meter "):
            assert "All other targets are scripted controls" in help_text


def test_matched_questions_follow_scoring_designs(capsys):
    text = _listing(capsys, "--all")
    matched, studies = text.split("Diagnostic studies")
    assert "Primary error" not in studies
    for key in KEYS:
        design = get_design(key)
        before, after = design.arms
        block = matched.split(f"  {key}  ", 1)[1].split("Targets:", 1)[0]
        words = " ".join(block.split())
        assert f"How do the rates change from {before} to {after}?" in words
        assert f"Primary error {design.primary}" in words
        assert f"Useful behaviour {design.control}" in words
    for line in matched.splitlines():
        if not line.startswith("    shinx "):
            assert len(line) <= 80, line


def test_grouped_examples(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = json.loads(_listing(capsys, "--json"))
    text = _listing(capsys, "--all")
    assert "scripted oracle" in text and "without calling a model" in text
    assert "--target local --model-dir PATH" in text
    shared, meter = text.split("Offline metering")
    assert (
        "shinx verify" in shared and "shinx meter inspect" in meter
    ), "Group utilities"
    paths = set()
    for item in data["experiments"] + data["studies"]:
        assert item["run"] in text and item["replay"] in text, "Show both commands"
        args = shlex.split(item["run"])
        assert (
            args[0] == "shinx" and args[args.index("--target") + 1] == "oracle"
        ), "Offline control"
        directory = args[args.index("--out") + 1]
        assert directory not in paths, "Examples need separate output directories"
        paths.add(directory)
    assert not list(tmp_path.iterdir()), "Listing does not create run directories"


@pytest.mark.parametrize("mode", ["--all", "--json"])
def test_discovery_without_scanner_or_sqlite(tmp_path, mode):
    source = Path(__file__).resolve().parents[2] / "shinx"
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            "import sys; sys.modules['sqlite3'] = None; "
            "sys.path.insert(0, sys.argv[1]); from experiments.cli import main; "
            "sys.exit(main(['list', sys.argv[2]]))",
            str(source),
            mode,
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert "meter inspect" in result.stdout, "Include even commands requiring SQLite"
    assert not list(tmp_path.iterdir()), "Do not write files during discovery"
