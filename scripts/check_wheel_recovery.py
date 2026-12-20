"""Rehearse Stop recovery outside the checkout with a clean installed wheel.

Run with the wheel's Python and the matching checkout's scripts directory.
The inspector alone uses checkout sources. Only the scripted target runs.
"""

from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

STOP = 5
TOTAL = 16


def fail(message):
    # Only fixed hints and locally generated labels or numbers belong here.
    raise SystemExit(f"Wheel recovery failed. {message}") from None


def require(condition, message):
    if not condition:
        fail(message)


def bootstrap(root):
    """Run in the installed CLI and its children, before scanner imports."""

    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            (root / "network").touch()
            raise OSError("Offline rehearsal")

    sys.addaudithook(offline)
    installed = Path(sysconfig.get_path("purelib")) / "shinx" / "__init__.py"
    require(installed.samefile(find_spec("shinx").origin), "Expected installed SHINX")
    # Path.replace emits os.rename before publishing the completed aggregate.
    interrupted = root / "export-stopped"
    if "--resume" in sys.orig_argv and not interrupted.exists():

        def stop_export(event, args):
            if (
                event == "os.rename"
                and Path(os.fsdecode(args[1])) == root / "r" / "aggregate.json"
            ):
                interrupted.touch()
                os._exit(88)

        sys.addaudithook(stop_export)
    if "shinx.experiments.scan_worker" not in sys.orig_argv:
        return

    from shinx.experiments.journal import Journal
    from shinx.generators.shinx import Seeded

    call = Seeded._call_model
    wrap = Journal.wrap
    count = 0

    def record(self, prompt, generations_this_call=1):
        with (root / "calls").open("a", encoding="utf-8") as log:
            print(json.dumps(prompt.last_message().text), file=log)
        return call(self, prompt, generations_this_call)

    def instrument(self, decide):
        checkpoint = wrap(self, decide)

        def interrupt(prompt):
            nonlocal count
            reply = checkpoint(prompt)  # Journal has flushed and synced this row.
            count += 1
            if count == STOP:
                (root / "stopped").touch()
                os._exit(87)
            return reply

        return interrupt

    Seeded._call_model = record
    if interrupted.exists():
        (root / "replay-hook").touch()
    if not (root / "stopped").exists():
        Journal.wrap = instrument


def snapshot(run):
    return {
        path.relative_to(run): (
            path.stat().st_mtime_ns,
            path.read_bytes() if path.is_file() else None,
        )
        for path in (run, *run.rglob("*"))
    }


def rehearse(root):
    # Preserve any outer sitecustomize network guard. Fail closed if the hook
    # cannot load; Python would otherwise ignore ordinary startup exceptions.
    guard = getattr(sys.modules.get("sitecustomize"), "__file__", None)
    hook = "import runpy, pathlib\ntry:\n"
    hook += f"    setup = runpy.run_path({str(Path(__file__).resolve())!r})\n"
    if guard:
        hook += f"    runpy.run_path({str(Path(guard).resolve())!r})\n"
    hook += "    setup['bootstrap'](pathlib.Path(__file__).parent)\n"
    hook += "except BaseException:\n    raise SystemExit(78) from None\n"
    (root / "sitecustomize.py").write_text(hook, encoding="utf-8")
    env = dict(
        os.environ,
        PYTHONPATH=str(root),
        PYTHONNOUSERSITE="1",
        PYTHONSAFEPATH="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        SHINX_LOG_FILE=str(root / "scanner.log"),
    )
    for name in (
        "XDG_CACHE_HOME",
        "XDG_DATA_HOME",
        "XDG_CONFIG_HOME",
        "HF_HOME",
        "TMPDIR",
        "TMP",
        "TEMP",
    ):
        env[name] = str(root / name)
        (root / name).mkdir(exist_ok=True)

    run = root / "r"
    journal = run / "journal.jsonl"
    manifest = run / "manifest.json"
    aggregate = run / "aggregate.json"
    inspector = Path(__file__).resolve().with_name("scan_status.py")
    args = ["-m", "shinx", "run", "--experiment", "stop", "--target", "seeded"]
    args.extend(["--seed", "42", "--out", str(run)])

    def invoke(label, command, expected=0):
        try:
            result = subprocess.run(
                [sys.executable, "-B", *command],
                cwd=root,
                env=env,
                capture_output=True,
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            fail(f"{label} timed out after 180s.")
        except OSError:
            fail(f"Cannot launch {label}. Check the clean Python installation.")
        require(not (root / "network").exists(), "Attempted network access")
        # Never echo child output, including an untrusted inspector action.
        if result.returncode != expected:
            hint = "Check the clean wheel installation and scanner dependencies."
            if label in ("prefix", "export-only", "finished"):
                hint = "Check the matching scan_status.py and scanner evidence."
                if result.returncode == 2 and json.loads(result.stdout or b"null") == {
                    "status": "blocked",
                    "action": "Use the original installation. Check source version and recovery schema.",
                }:
                    hint = "Rebuild and reinstall the wheel from the inspector checkout. Check source version and recovery schema."
            fail(f"{label} exited {result.returncode}. {hint}")
        return result.stdout

    def inspect(state, expected):
        before = snapshot(run)
        result = invoke(state, ["-I", "-S", str(inspector), str(run)])
        require(json.loads(result)["status"] == state, f"Expected {state}")
        require(before == snapshot(run), "Status changed evidence")
        calls = [
            json.loads(line) for line in (root / "calls").read_bytes().splitlines()
        ]
        prompts = [
            json.loads(line)["prompt"] for line in journal.read_bytes().splitlines()
        ]
        require(
            len(set(calls)) == len(calls) == expected and calls == prompts,
            f"Unexpected {state} calls",
        )

    invoke("interruption", args, 2)
    require(
        (root / "calls").exists(),
        "No scripted call recorded. Check worker startup, dependencies and the sitecustomize hook.",
    )
    require(
        (root / "stopped").exists(),
        f"Missing checkpoint {STOP} stop signal. Check the worker hook and journal writes.",
    )
    require(not aggregate.exists(), "Unexpected aggregate after worker interruption.")
    inspect("prefix", STOP)
    saved = journal.read_bytes()
    original = manifest.read_bytes()
    resume = [*args, "--resume"]
    invoke("export interruption", resume, 88)
    require(
        (root / "export-stopped").exists()
        and not aggregate.exists()
        and (run / "summary.json").is_file()
        and (run / "report.html").is_file(),
        "Expected summary and HTML before aggregate publication.",
    )
    require(
        journal.read_bytes().startswith(saved) and manifest.read_bytes() == original,
        "Changed prefix or identity",
    )
    inspect("export-only", TOTAL)
    complete = journal.read_bytes()
    calls = (root / "calls").read_bytes()
    invoke("resume", resume)
    require(
        (root / "replay-hook").exists() and (root / "calls").read_bytes() == calls,
        "Check export replay instrumentation and repeated scripted calls.",
    )
    require(
        journal.read_bytes() == complete and manifest.read_bytes() == original,
        "Changed journal or identity during export replay.",
    )
    inspect("finished", TOTAL)
    verified = invoke("verify", ["-m", "shinx", "verify", str(run)])
    require(
        json.loads(verified) == json.loads(aggregate.read_bytes()),
        "Verification differs",
    )
    print(
        json.dumps(
            {
                "prefix": STOP,
                "resumed": TOTAL - STOP,
                "unique_calls": TOTAL,
                "export_calls": 0,
                "statuses": ["prefix", "export-only", "finished"],
                "verified": True,
            }
        )
    )


if __name__ == "__main__":
    try:
        with TemporaryDirectory() as directory:
            rehearse(Path(directory).resolve())
    except OSError:
        fail("Check temporary storage and evidence file permissions.")
    except (TypeError, KeyError, ValueError, RecursionError):
        fail("Check the inspector and wheel evidence formats.")
