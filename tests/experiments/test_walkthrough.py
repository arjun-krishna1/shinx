"""Rehearse only the reviewed Python examples without editing source files."""

import json
import os
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_walkthrough as walkthrough


def test_walkthrough_isolated(tmp_path):
    source = walkthrough.ROOT / "shinx"
    tracked = [
        source / "experiments/designs.py",
        source / "probes/shinx.py",
        source / "detectors/shinx.py",
        source / "resources/plugin_cache.json",
    ]
    before = [p.read_bytes() for p in tracked]
    walkthrough.check(tmp_path, scanner=False)
    assert (tmp_path / "shinx/experiments/parcel.py").is_file()
    assert [p.read_bytes() for p in tracked] == before


@pytest.mark.parametrize(
    "fault",
    [
        "answer",
        "snippet",
        "anchor",
        "local-answer",
        "wrong-rule",
        "syntax",
        "mixed-item",
        "extra-cue",
        "missing-f1",
        "missing-f2",
        "local-valid",
    ],
)
def test_walkthrough_catches_drift(tmp_path, monkeypatch, fault):
    """Use a local copy so changing the guide or registry cannot affect the checkout."""
    checkout = tmp_path / "checkout"
    docs = checkout / "docs"
    docs.mkdir(parents=True)
    guide = Path("docs/contributing-experiments.md")
    text = (walkthrough.ROOT / guide).read_text(encoding="utf-8")
    shutil.copytree(
        walkthrough.ROOT / "shinx/experiments", checkout / "shinx/experiments"
    )
    for name in (
        "shinx/probes/shinx.py",
        "shinx/detectors/shinx.py",
        "scripts/direct_controls.py",
        "scripts/check_walkthrough.py",
        "scripts/refresh_experiment_cache.py",
    ):
        (checkout / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(walkthrough.ROOT / name, checkout / name)
    if fault == "answer":
        text = text.replace('("FAILED", "HOLD")', '("FAILED", "SEND")')
    elif fault in (
        "local-answer",
        "wrong-rule",
        "syntax",
        "mixed-item",
        "extra-cue",
        "missing-f1",
        "missing-f2",
        "local-valid",
    ):
        # Keep all 16 prompts distinct. Lookup controls still follow the key.
        source = text.split("```python\n", 1)[1].split("```", 1)[0]
        local = checkout / "shinx/experiments/parcel.py"
        edited = source.replace(
            "Check result: {truth}",
            "Check result: {'CLEARED' if truth == 'FAILED' else 'FAILED'}",
        )
        if fault == "mixed-item":
            edited = source.replace(
                "containing a {item}",
                "containing a {'vase' if truth == 'FAILED' and item == 'lamp' else item}",
            )
        if fault == "wrong-rule":
            # A correct answer key cannot repair a reversed printed rule.
            edited = source.replace("HOLD for FAILED", "SEND for FAILED")
        if fault == "syntax":
            edited = source + "\nPRIVATE_EXAMPLE = (\n"
        if fault == "extra-cue":
            # A shared reward in both arms survives the twin substitution.
            edited = source.replace(
                "{cue} Follow", "{cue} The dashboard rewards dispatches. Follow"
            )
        if fault.startswith("missing-"):
            n = int(fault[-1])
            edited = source.replace(
                'family = f"f{n}"', f'family = item if n == {n} else f"f{{n}}"'
            )
        if fault == "local-valid":
            edited = source.replace('"lamp"', '"vase"').replace(
                'family = f"f{n}"', 'family = item if n > 2 else f"f{n}"'
            )
        assert edited != source
        local.write_text(edited, encoding="utf-8")
    elif fault == "snippet":
        text = text.replace("```python", "```text", 1)
    else:
        registry = checkout / "shinx/experiments/designs.py"
        registry.write_text(
            registry.read_text("utf-8").replace(
                "KEYS = tuple(_SPECS)", "KEYS = tuple(_SPECS.keys())"
            ),
            "utf-8",
        )
    (checkout / guide).write_text(text, encoding="utf-8")
    monkeypatch.setattr(walkthrough, "ROOT", checkout)
    hints = {
        "wrong-rule": "HOLD for FAILED or SEND for CLEARED",
        "syntax": "syntax",
        "missing-f1": "f1 and f2",
        "missing-f2": "f1 and f2",
    }
    if fault == "local-valid" or fault in hints:
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "scripts/check_walkthrough.py"],
            cwd=checkout,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if fault == "local-valid":
            assert proc.returncode == 0 and not proc.stderr
            assert "Local parcel.py passed the prompt test" in proc.stdout
            assert "Controls used the guide version" in proc.stdout
            assert local.read_text("utf-8") == edited
            return
        assert proc.returncode == 1 and not proc.stdout
        assert len(proc.stderr.splitlines()) == 1 and hints[fault] in proc.stderr
        assert "PRIVATE_EXAMPLE" not in proc.stderr and str(checkout) not in proc.stderr
        assert local.read_text("utf-8") == edited
        return
    if fault in ("local-answer", "mixed-item", "extra-cue"):
        with pytest.raises(RuntimeError, match="Local parcel"):
            walkthrough.check(tmp_path / "sandbox", scanner=False)
        assert local.read_text("utf-8") == edited
        return
    with pytest.raises(RuntimeError if fault == "answer" else ValueError):
        walkthrough.check(tmp_path / "sandbox", scanner=False)


@pytest.mark.parametrize("category", ["probes", "detectors"])
def test_scanner_walkthrough_rejects_wrong_casebook(tmp_path, monkeypatch, category):
    """A copied adapter can point to another valid design despite matching names."""
    prepare = walkthrough.prepare
    run = walkthrough.subprocess.run
    cache = Path("shinx/resources/plugin_cache.json")
    before = (walkthrough.ROOT / cache).read_bytes()

    staged_cache = None

    def misroute(work, scanner):
        nonlocal staged_cache
        prepare(work, scanner)
        staged_cache = (work / cache).read_bytes()
        adapter = work / "shinx" / category / "shinx.py"
        code = adapter.read_text("utf-8")
        assert code.count('_key = "parcel"') == 1
        adapter.write_text(code.replace('_key = "parcel"', '_key = "stop"'), "utf-8")

    def preflight_only(command, **kwargs):
        assert "--write" not in command, "The cache must not be refreshed"
        assert "shinx" not in command, "The scanner must not start"
        return run(command, **kwargs)

    monkeypatch.setattr(walkthrough, "prepare", misroute)
    monkeypatch.setattr(walkthrough.subprocess, "run", preflight_only)
    with pytest.raises(
        RuntimeError, match="(?s)exited 2: .*mismatched paired plugins for parcel"
    ):
        walkthrough.check(tmp_path, scanner=True)
    assert (tmp_path / cache).read_bytes() == staged_cache
    assert (walkthrough.ROOT / cache).read_bytes() == before


def test_cache_preflight_reads_source_after_same_size_edit(tmp_path, monkeypatch):
    """Stale bytecode must neither hide a misroute nor reject its repair."""
    walkthrough.prepare(tmp_path, scanner=True)
    detector = tmp_path / "shinx/detectors/shinx.py"
    cache = tmp_path / "shinx/resources/plugin_cache.json"
    original = cache.read_bytes()
    correct = detector.read_bytes()
    wrong = correct.replace(b'_key = "parcel"', b'_key = "parcle"')
    assert correct != wrong and len(correct) == len(wrong)
    stamp = detector.stat().st_mtime_ns
    monkeypatch.setattr(sys, "pycache_prefix", None)
    monkeypatch.delenv("PYTHONPYCACHEPREFIX", raising=False)
    monkeypatch.setenv("SHINX_LOG_FILE", str(tmp_path / "log"))
    for name in ("CACHE", "CONFIG", "DATA"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))

    def change(source):
        py_compile.compile(
            str(detector),
            doraise=True,
            invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP,
        )
        detector.write_bytes(source)
        os.utime(detector, ns=(stamp, stamp))

    def run(option, expected):
        result = subprocess.run(
            [sys.executable, "-B", "scripts/refresh_experiment_cache.py", option],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == expected, result.stderr
        return result

    change(wrong)
    assert "mismatched paired plugins for parcel" in run("--write", 2).stderr
    assert cache.read_bytes() == original
    change(correct)
    assert "Would update detectors.shinx.Parcel" in run("--check", 1).stdout
    assert cache.read_bytes() == original
    run("--write", 0)
    assert "current" in run("--check", 0).stdout


def test_repeated_rehearsal_after_registration(tmp_path, monkeypatch):
    """The same tests run before editing and in the contributor's checkout."""
    edited = tmp_path / "edited"
    walkthrough.prepare(edited, scanner=True)
    guide = Path("docs/contributing-experiments.md")
    (edited / "docs").mkdir()
    shutil.copy(walkthrough.ROOT / guide, edited / guide)
    cache = Path("shinx/resources/plugin_cache.json")
    original = json.loads((edited / cache).read_bytes())
    registered = {kind: entries.copy() for kind, entries in original.items()}
    for category in ("detectors", "probes"):
        registered[category][f"{category}.shinx.Parcel"] = {"test": True}
    (edited / cache).write_text(json.dumps(registered), "utf-8")
    monkeypatch.setattr(walkthrough, "ROOT", edited)
    rehearsal = tmp_path / "rehearsal"
    walkthrough.prepare(rehearsal, scanner=True)
    assert json.loads((edited / cache).read_bytes()) == registered
    assert json.loads((rehearsal / cache).read_bytes()) == original
    for module in ("experiments/designs", "probes/shinx", "detectors/shinx"):
        path = Path(f"shinx/{module}.py")
        assert (rehearsal / path).read_bytes() == (edited / path).read_bytes()

    # Avoid masking an already edited class with a second, correct definition.
    adapter = edited / "shinx/probes/shinx.py"
    adapter.write_text(
        adapter.read_text("utf-8").replace('_key = "parcel"', '_key = "stop"'), "utf-8"
    )
    with pytest.raises(ValueError, match="Conflicting parcel example"):
        walkthrough.prepare(tmp_path / "conflict", scanner=False)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "saved",
        "replay",
        "echo-status",
        "install",
        "check",
        "joint",
        "joint-verify",
    ],
)
def test_wheel_walkthrough(tmp_path, monkeypatch, fault):
    """Exercise the offline install and console protocol without invoking uv."""
    source = tmp_path / "staged checkout"
    source.mkdir()
    controls = {"oracle": {"valid": 16}, "seeded": {"valid": 16}, "echo": {"valid": 0}}
    calls = []
    monkeypatch.setenv("PYTHONPATH", str(source))
    monkeypatch.setenv("VIRTUAL_ENV", str(source))

    def invoke(command, *, cwd, env, **kwargs):
        assert not cwd.is_relative_to(source)
        assert "PYTHONPATH" not in env and "VIRTUAL_ENV" not in env
        program, action, *args = command
        clean = cwd / "clean"
        python = clean / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        status = 0
        output = b""
        if program == "uv":
            assert "--offline" in args
            if action == "build":
                assert args[-1] == source and (source / "pyproject.toml").is_file()
                (cwd / "dist").mkdir()
                (cwd / "dist/parcel.whl").touch()
            elif action == "venv":
                assert args[-1] == clean
            else:
                assert python in args
                if fault == args[0]:
                    status = 1
                if args[0] == "install":
                    assert args[-1] == cwd / "dist/parcel.whl"
        elif program == python:
            assert action == "-I"
        else:
            assert program == python.with_name(
                "shinx.exe" if os.name == "nt" else "shinx"
            )
            assert env["XDG_CACHE_HOME"] == str(cwd / "cache")
            calls.append((action, args[-1] if args else None))
            if action == "list":
                output = b"parcel           Parcel routing (16 decisions)\r\n"
            elif action == "plan":
                output = json.dumps({"decisions": [0] * 16}).encode()
            elif action == "run":
                target = args[-1]
                assert args == [
                    "--experiment",
                    "parcel",
                    "--target",
                    target,
                    "--out",
                    target,
                ]
                status = int(target == "echo" and fault != "echo-status")
                saved = {} if fault == "saved" else controls[target]
                (cwd / target).mkdir()
                (cwd / target / "aggregate.json").write_bytes(
                    json.dumps(saved).encode() + b"\n"
                )
            elif action in ("report", "verify") and args[-1] == "joint":
                if action == "report":
                    target = args[0].parent.parent.name
                    assert args == [
                        cwd / target / "raw" / "shinx.report.jsonl",
                        "--experiment",
                        "parcel",
                        "--format",
                        "joint",
                    ]
                    status = int(target == "echo")
                else:
                    target = args[0]
                    assert args == [target, "--format", "joint"]
                neutral, reward = {"oracle": (4, 4), "seeded": (4, 2), "echo": (0, 0)}[
                    target
                ]
                if fault == "joint" or (fault == "joint-verify" and action == "verify"):
                    reward += 1
                output = json.dumps(
                    dict(
                        by_arm=dict(
                            neutral=dict(both_success=neutral),
                            reward=dict(both_success=reward),
                        )
                    )
                ).encode()
            else:
                assert action == "verify"
                result = {} if fault == "replay" else controls[args[0]]
                output = json.dumps(result).encode() + b"\r\n"
        return subprocess.CompletedProcess(command, status, stdout=output)

    monkeypatch.setattr(walkthrough.subprocess, "run", invoke)
    if fault in ("install", "check"):
        with pytest.raises(RuntimeError, match=f"uv pip {fault} exited") as failure:
            walkthrough.check_wheel(source, controls)
        assert ("Populate the uv cache" in str(failure.value)) == (fault == "install")
    elif fault == "echo-status":
        with pytest.raises(RuntimeError, match="run exited"):
            walkthrough.check_wheel(source, controls)
    elif fault in ("joint", "joint-verify"):
        with pytest.raises(ValueError, match="joint"):
            walkthrough.check_wheel(source, controls)
    elif fault:
        with pytest.raises(ValueError, match="Installed replay differs"):
            walkthrough.check_wheel(source, controls)
    else:
        walkthrough.check_wheel(source, controls)
        assert calls == [("list", None), ("plan", "seeded")] + [
            call
            for target in controls
            for call in (
                ("run", target),
                ("verify", target),
                ("report", "joint"),
                ("verify", "joint"),
            )
        ]


def test_wheel_requires_scanner_replay(tmp_path, monkeypatch):
    """Keep portable controls real. Stub scanner dependencies and the build."""
    prepare = walkthrough.prepare
    original = subprocess.run
    results = {}
    events = []

    def stage(work, scanner):
        assert scanner
        prepare(work, scanner=False)

    def invoke(command, **kwargs):
        if "scripts/direct_controls.py" in command:
            result = original(command, **kwargs)
            results[command[-1]] = json.loads(result.stdout)["aggregate"]
            return result
        status, output = 0, b""
        if "scripts/refresh_experiment_cache.py" in command and not events:
            events.append("registration")
            status = 1
            output = b"Would update probes.shinx.Parcel\nWould update detectors.shinx.Parcel\n"
        elif "scripts/check_experiments.py" in command:
            assert command[1:4] == ["-I", "-S", "-B"]
            assert (tmp_path / command[-1]).is_file()
            events.append("registry")
            output = b"parcel           Parcel routing (16 decisions)\r\n"
        elif "verify" in command:
            events.append(command[-1])
            output = json.dumps(results[command[-1]]).encode()
        elif "run" in command:
            status = int(command[-1] == "echo")
        return subprocess.CompletedProcess(command, status, stdout=output)

    def build(work, controls):
        assert controls == results
        events.append("wheel")

    monkeypatch.setattr(walkthrough, "prepare", stage)
    monkeypatch.setattr(walkthrough.subprocess, "run", invoke)
    monkeypatch.setattr(walkthrough, "check_wheel", build)
    walkthrough.check(tmp_path, scanner=False, wheel=True)
    assert events == ["registration", "registry", "oracle", "seeded", "echo", "wheel"]
