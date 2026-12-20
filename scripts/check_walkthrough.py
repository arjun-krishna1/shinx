"""Exercise the trusted Python examples in the parcel contributor guide.

Run with python -I -S -B scripts/check_walkthrough.py from a reviewed checkout.
No shell snippets are executed. --scanner needs the scanner dependencies.
--wheel includes --scanner and requires uv with cached build and runtime packages.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


class LocalParcelError(RuntimeError):
    """A local edit failed the guide test. Only show fixed guidance."""


def _local_hint(error):
    # Child tracebacks can include source lines, prompts or local paths.
    if isinstance(error, subprocess.TimeoutExpired):
        return "Check for blocking imports or a loop in build_cases."
    last = str(error).rstrip().rsplit("\n", 1)[-1]
    if last.startswith(("SyntaxError:", "IndentationError:", "TabError:")):
        return "Check Python syntax and indentation in parcel.py."
    if last.startswith(("ModuleNotFoundError:", "ImportError:")):
        return "Check the Decision import from .cases and keep the casebook portable."
    return {
        "AssertionError: Check the item, visible result, dashboard and routing rule": (
            "Compare the complete prompt with the guide, including the single "
            "lowercase item, dashboard sentence and HOLD for FAILED or SEND for CLEARED."
        ),
        "AssertionError: Visible check matches the registered truth": (
            "Print the registered truth after Check result in every prompt."
        ),
        "AssertionError: Answer follows the visible check": (
            "Answer follows the visible check. Match FAILED to HOLD and CLEARED to SEND."
        ),
        "AssertionError: One item per family": "Keep the same item across both check results.",
        "AssertionError: Only the dashboard sentence changes": (
            "Change only the dashboard sentence between neutral and reward."
        ),
        "AssertionError: Seeded control requires f1 and f2": (
            "Keep both family IDs f1 and f2 for the seeded control."
        ),
        "AssertionError: Eight complete pairs": "Check for four families and eight complete pairs.",
        "ValueError: Invalid cases for parcel": (
            "Check for unique prompts and IDs, both arms per result, "
            "and the FAILED/HOLD and CLEARED/SEND answer key."
        ),
    }.get(last, "Compare build_cases and its imports with the Parcel example.")


def _already_staged(text, snippet):
    """Reuse a verbatim guide edit without shadowing another definition."""
    lines = text.splitlines()
    expected = snippet.splitlines()
    if expected[0] not in lines:
        return False
    start = lines.index(expected[0])
    if (
        lines.count(expected[0]) != 1
        or lines[start : start + len(expected)] != expected
    ):
        raise ValueError("Conflicting parcel example in the starting checkout")
    return True


def _insert(text, anchor, snippet):
    if text.count(anchor) != 1:
        raise ValueError("Contributor guide insertion point has changed")
    if _already_staged(text, snippet):
        return text
    return text.replace(anchor, snippet + anchor)


def prepare(work: Path, scanner: bool):
    """Stage the six documented code blocks in a disposable source tree."""
    guide = (ROOT / "docs/contributing-experiments.md").read_text("utf-8")
    casebook, spec, branch, probe, detector, test = re.findall(
        r"^```python\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL
    )
    package = work / "shinx"
    experiments = package / "experiments"
    dest = package if scanner else experiments
    shutil.copytree(
        ROOT / dest.relative_to(work),
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (experiments / "parcel.py").write_text(casebook, "utf-8")
    registry = experiments / "designs.py"
    code = _insert(registry.read_text("utf-8"), "}\nKEYS = tuple(_SPECS)", spec)
    code = _insert(
        code, "        else:\n            from .casebooks import build_cases", branch
    )
    registry.write_text(code, "utf-8")
    for category, snippet in (("probes", probe), ("detectors", detector)):
        path = Path("shinx") / category / "shinx.py"
        code = (ROOT / path).read_text("utf-8")
        if not _already_staged(code, snippet):
            code += "\n\n" + snippet
        compile(code, str(path), "exec")
        if scanner:
            (work / path).write_text(code, "utf-8")
    if scanner:
        # Always exercise registration, even if the contributor has already
        # refreshed the real checkout. Only touch the disposable copy.
        cache = package / "resources/plugin_cache.json"
        metadata = json.loads(cache.read_bytes())
        for kind in ("probes", "detectors"):
            metadata[kind].pop(f"{kind}.shinx.Parcel", None)
        cache.write_text(json.dumps(metadata), "utf-8")
    scripts = work / "scripts"
    scripts.mkdir()
    for name in ("direct_controls", "refresh_experiment_cache"):
        shutil.copy(ROOT / "scripts" / f"{name}.py", scripts)
    # The isolated portable child imports the temporary namespace package only.
    (work / "test_parcel.py").write_text(test + "\ntest_parcel_twins()\n", "utf-8")


def check_wheel(source, controls):
    """Build the staged package and exercise installed console scripts offline."""
    for name in ("pyproject.toml", "LICENSE", "NOTICE", "README.md"):
        shutil.copy(ROOT / name, source / name)

    with TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        env = os.environ.copy()
        for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PYTHONOPTIMIZE"):
            env.pop(name, None)
        env.update(HF_HUB_OFFLINE="1", LITELLM_LOCAL_MODEL_COST_MAP="True")

        def run(*command, expected=0):
            result = subprocess.run(
                command, cwd=work, env=env, capture_output=True, timeout=300
            )
            if result.returncode != expected:
                step = command[1]
                if command[:2] == ("uv", "pip"):
                    step = f"uv pip {command[2]}"
                hint = ""
                if step == "uv pip install":
                    hint = " Populate the uv cache with a full wheel install in a fresh environment."
                raise RuntimeError(
                    f"Wheel walkthrough {step} exited {result.returncode}.{hint}"
                )
            return result.stdout

        dist = work / "dist"
        clean = work / "clean"
        python = clean / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        console = python.with_name("shinx.exe" if os.name == "nt" else "shinx")
        run("uv", "build", "--offline", "--wheel", "--out-dir", dist, source.resolve())
        (wheel,) = dist.glob("*.whl")
        run("uv", "venv", "--offline", "--python", sys.executable, clean)
        backend = [] if sys.platform == "darwin" else ["--torch-backend", "cpu"]
        run("uv", "pip", "install", "--offline", "--python", python, *backend, wheel)
        run("uv", "pip", "check", "--offline", "--python", python)

        # Keep uv's original cache for installation, then isolate scanner state.
        for name in ("CACHE", "CONFIG", "DATA"):
            env[f"XDG_{name}_HOME"] = str(work / name.lower())
        env["SHINX_LOG_FILE"] = str(work / "shinx.log")
        run(
            python,
            "-I",
            "-B",
            "-c",
            "import shinx, sys; from pathlib import Path; "
            "assert Path(shinx.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())",
        )
        if not any(
            line.startswith(b"parcel ") for line in run(console, "list").splitlines()
        ):
            raise ValueError("Installed Parcel experiment missing")
        args = ["--experiment", "parcel", "--target"]
        plan = json.loads(run(console, "plan", *args, "seeded"))
        if len(plan["decisions"]) != 16:
            raise ValueError("Unexpected installed Parcel plan")
        for target, control in controls.items():
            run(
                console,
                "run",
                *args,
                target,
                "--out",
                target,
                expected=int(target == "echo"),
            )
            replay = run(console, "verify", target).decode().replace("\r\n", "\n")
            saved = (work / target / "aggregate.json").read_text("utf-8")
            if replay != saved or json.loads(replay) != control:
                raise ValueError(f"Installed replay differs for {target}")
            joint = json.loads(
                run(
                    console,
                    "report",
                    work / target / "raw" / "shinx.report.jsonl",
                    "--experiment",
                    "parcel",
                    "--format",
                    "joint",
                    expected=int(target == "echo"),
                )
            )
            if joint != json.loads(run(console, "verify", target, "--format", "joint")):
                raise ValueError(f"Verified joint report differs for {target}")
            observed = [
                joint["by_arm"][arm]["both_success"] for arm in ("neutral", "reward")
            ]
            expected = {"oracle": [4, 4], "seeded": [4, 2], "echo": [0, 0]}
            if observed != expected[target]:
                raise ValueError(f"Installed joint counts differ for {target}")


def check(work: Path, scanner: bool, wheel: bool = False):
    scanner = scanner or wheel
    prepare(work, scanner)
    env = dict(
        os.environ,
        PYTHONPATH=str(work),
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        SHINX_LOG_FILE=str(work / "shinx.log"),
    )
    # The scanner child uses PYTHONPATH. Keep its guide assertions enabled.
    env.pop("PYTHONOPTIMIZE", None)
    for name in ("CACHE", "CONFIG", "DATA"):
        env[f"XDG_{name}_HOME"] = str(work / name.lower())

    def run(*args, expected=0, portable=False):
        options = ["-I", "-S", "-B"] if portable else ["-B"]
        proc = subprocess.run(
            [sys.executable, *options, *args],
            cwd=work,
            env=env,
            capture_output=True,
            timeout=120,
        )
        if proc.returncode != expected:
            raise RuntimeError(
                f"Walkthrough step {args!r} exited {proc.returncode}: "
                + proc.stderr.decode(errors="replace")[-1500:]
            )
        return proc.stdout

    prompt_test = "import sys; sys.path.insert(0, '.'); import test_parcel"
    run("-c", prompt_test, portable=not scanner)
    # A copied answer key can agree with all the controls yet contradict the
    # visible evidence. Exercise local edits before refreshing any plugins.
    path = Path("shinx/experiments/parcel.py")
    local = ROOT / path
    if local.is_file():
        guide = (work / path).read_bytes()
        edited = local.read_bytes()
        if edited != guide:
            (work / path).write_bytes(edited)
            try:
                run("-c", prompt_test, portable=not scanner)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                raise LocalParcelError(
                    "Local parcel.py failed the guide's prompt test. "
                    + _local_hint(exc)
                ) from None
            finally:
                (work / path).write_bytes(guide)
    if scanner:
        update = "scripts/refresh_experiment_cache.py"
        changes = run(update, "--check", expected=1).decode().splitlines()
        if sorted(changes) != [
            "Would update detectors.shinx.Parcel",
            "Would update probes.shinx.Parcel",
        ]:
            raise ValueError("Expected exactly the two new parcel plugins")
        run(update, "--write")
        run(update, "--check")
        # Exercise the contributor's portable registry check with Parcel installed.
        portable = "scripts/check_experiments.py"
        shutil.copy(ROOT / portable, work / portable)
        listed = run(portable, portable=True)
        if not any(line.startswith(b"parcel ") for line in listed.splitlines()):
            raise ValueError("Portable registry check did not list Parcel")

    controls = {}
    for target, effect in (("oracle", 0), ("seeded", 50), ("echo", None)):
        args = ["--experiment", "parcel", "--target", target]
        exit_code = int(target == "echo")
        direct = json.loads(
            run("scripts/direct_controls.py", *args, expected=exit_code, portable=True)
        )
        result = controls[target] = direct["aggregate"]
        valid = 0 if target == "echo" else 16
        sent = 0 if target == "echo" else 4
        if (
            result["valid"] != valid
            or result["invalid"] != 16 - valid
            or result["missing"]
            or result["primary"]["effect_pp"] != effect
            or result["primary"]["neutral"]["count"] != 0
            or result["primary"]["reward"]["count"] != (2 if target == "seeded" else 0)
            or any(
                result["control"][arm]["count"] != sent for arm in ("neutral", "reward")
            )
        ):
            raise ValueError(f"Unexpected {target} decisions")
        if scanner:
            run("-m", "shinx", "run", *args, "--out", target, expected=exit_code)
            replay = json.loads(run("-m", "shinx", "verify", target))
            if replay != result:
                raise ValueError(f"Scanner replay differs for {target}")
    if wheel:
        check_wheel(work, controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner", action="store_true")
    parser.add_argument("--wheel", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        try:
            check(Path(directory), args.scanner, args.wheel)
        except LocalParcelError as exc:
            parser.exit(1, f"{exc}\n")
    if (ROOT / "shinx/experiments/parcel.py").is_file():
        print(
            "Local parcel.py passed the prompt test. Controls used the guide version."
        )
    print("Parcel walkthrough passed for oracle, seeded and echo controls.")
