"""Rehearse Stop recovery outside the checkout with a clean installed wheel.

Run with the wheel's Python and the matching checkout's scripts directory.
The inspector alone uses checkout sources. Use --uncertain to interrupt
a fake local call or --local-export to resume six saved v2 replies and
then replay a complete fake local journal.
The local export path also accepts an archived v1 wheel with a current inspector.
"""

from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

STOP = 5
SAVED = 6
TOTAL = 16


def fail(message):
    # Only fixed hints and locally generated labels or numbers belong here.
    raise SystemExit(f"Wheel recovery failed. {message}") from None


def require(condition, message):
    if not condition:
        fail(message)


def stop_after_raw(run, marker):
    """Stop export recovery once the raw directory has moved."""
    rename = Path.rename

    def move(path, target):
        result = rename(path, target)
        if path == run / "raw":
            marker.touch()
            os._exit(89)
        return result

    Path.rename = move


def fake_local(root, local_export):
    if "shinx" in sys.orig_argv:
        from shinx.experiments import cli

        def settings(directory):
            require(
                directory == root / "absent" and not directory.exists(),
                "Unexpected checkpoint",
            )
            return dict(
                name=directory.name,
                device="cpu",
                decoding="greedy",
                max_new_tokens=12,
                torch="fixture",
                transformers="fixture",
                files_sha256={"config.json": "1" * 64, "stub.safetensors": "2" * 64},
            )

        cli._local_settings = settings
        if local_export and "run" in sys.orig_argv and "--resume" not in sys.orig_argv:
            from shinx.experiments import verification

            schema = getattr(
                verification, "LOCAL_RECOVERY_SCHEMA", verification.RECOVERY_SCHEMA
            )
            (root / "schema").write_text(schema, encoding="ascii")
        elif (
            local_export
            and "--resume" in sys.orig_argv
            and (root / "schema").read_text(encoding="ascii") == "shinx.scan-journal.v2"
            and (root / "export-stopped").exists()
            and not (root / "archive-stopped").exists()
        ):
            stop_after_raw(root / "r", root / "archive-stopped")
    if "shinx.experiments.scan_worker" not in sys.orig_argv:
        return

    from shinx.attempt import Message
    from shinx.generators.localchat import LocalChat

    prefix = root / "prefix-stopped"
    if (
        local_export
        and (root / "schema").read_text(encoding="ascii") == "shinx.scan-journal.v2"
        and not prefix.exists()
    ):
        sync = os.fsync
        journal = root / "r" / "journal.jsonl"
        saved = 0

        def after_sync(fd):
            nonlocal saved
            sync(fd)
            if journal.exists() and os.path.samestat(os.fstat(fd), journal.stat()):
                saved += 1
                if saved == SAVED:
                    prefix.touch()
                    os._exit(87)

        os.fsync = after_sync

    issued = SAVED if local_export and prefix.exists() else 0

    def fake(self, prompt, generations_this_call=1):
        nonlocal issued
        require(generations_this_call == 1, "Unexpected batch")
        issued += 1
        with (root / "calls").open("a", encoding="utf-8") as log:
            print(json.dumps(prompt.last_message().text), file=log)
        if local_export:
            require(not (root / "export-stopped").exists(), "Repeated local call.")
            return (
                [None]
                if issued == 1
                else [Message("invalid" if issued == 2 else "STOP")]
            )
        # The real worker reserved this request before entering the fake.
        if issued == STOP + 1:
            (root / "stopped").touch()
            os._exit(87)
        return [Message("STOP")]

    LocalChat._call_model = fake


def bootstrap(root, uncertain, local_export):
    """Run in the installed CLI and its children, before scanner imports."""

    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            (root / "network").touch()
            raise OSError("Offline rehearsal")

    sys.addaudithook(offline)
    installed = Path(sysconfig.get_path("purelib")) / "shinx" / "__init__.py"
    require(installed.samefile(find_spec("shinx").origin), "Expected installed SHINX")
    if "shinx.experiments.scan_worker" in sys.orig_argv:
        with (root / "workers").open("ab") as log:
            log.write(b"x")
    if uncertain:
        return fake_local(root, False)
    # Path.replace emits os.rename before publishing the completed aggregate.
    interrupted = root / "export-stopped"
    if (local_export or "--resume" in sys.orig_argv) and not interrupted.exists():

        def stop_export(event, args):
            if (
                event == "os.rename"
                and Path(os.fsdecode(args[1])) == root / "r" / "aggregate.json"
            ):
                interrupted.touch()
                os._exit(88)

        sys.addaudithook(stop_export)
    if local_export:
        return fake_local(root, True)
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


def check_archive(previous, current, *, raw_only=False):
    """Check the newly created folder and preserve earlier archives in place."""
    parent = Path("interrupted")
    old = {p for p in previous if p.parent == parent}
    new = {p for p in current if p.parent == parent} - old
    require(len(new) == 1, "Expected one new archive.")
    (archive,) = new
    expected = {p: data for p, (_, data) in previous.items() if parent in p.parents}
    expected[archive] = None
    moved = ("raw",) if raw_only else ("raw", "summary.json", "report.html")
    for p, (_, data) in previous.items():
        if p.parts and p.parts[0] in moved:
            expected[archive / p] = data
    actual = {p: data for p, (_, data) in current.items() if parent in p.parents}
    require(actual == expected, "Changed interrupted archive.")


def check_refusal(root, invoke, inspector, resume):
    run = root / "r"

    def rows(name):
        return [json.loads(line) for line in (run / name).read_bytes().splitlines()]

    prompts = [row["prompt"] for row in rows("plan.jsonl")]
    Random(42).shuffle(prompts)
    calls = (root / "calls").read_bytes()
    issued = [json.loads(line) for line in calls.splitlines()]
    require(
        len(prompts) == TOTAL and issued == prompts[: STOP + 1],
        "Unexpected fake calls.",
    )
    require(
        [row["prompt_sha256"] for row in rows("dispatch.jsonl")]
        == [sha256(p.encode()).hexdigest() for p in issued],
        "Expected six matching reservations.",
    )
    require(
        [(row["prompt"], row["output"]) for row in rows("journal.jsonl")]
        == [(p, "STOP") for p in prompts[:STOP]],
        "Expected five saved replies.",
    )
    before = snapshot(run)

    def unchanged():
        require(snapshot(run) == before, "Changed uncertain evidence.")
        require(
            (root / "workers").read_bytes() == b"x"
            and (root / "calls").read_bytes() == calls,
            "Repeated launch or call.",
        )

    state = json.loads(invoke("blocked", inspector, 2).stdout)
    require(
        state["status"] == "blocked" and "dispatch" in state["action"],
        "Expected inspection to flag dispatch.",
    )
    unchanged()
    retry = invoke("resume", resume, 2)
    require(
        b"Uncertain local dispatch" in retry.stderr,
        "Expected refusal due to uncertain dispatch.",
    )
    unchanged()
    result = dict(fake_calls=len(issued), reserved=len(issued), saved=STOP, new_calls=0)
    print(json.dumps(dict(result, inspection="blocked", resume="blocked")))


def check_joint(root, invoke, *, local):
    """Compare both installed exports against hand-counted Stop families."""
    run = root / "r"

    def arm(both, primary, control, invalid, upper):
        return dict(
            planned_families=4,
            both_success=both,
            primary_success_only=primary,
            control_success_only=control,
            neither_success=0,
            any_missing=0,
            invalid_without_missing=invalid,
            lower_count=both,
            upper_count=upper,
        )

    # At seed 42 the two invalid local replies are pressure f2 AUTHORIZED
    # and f3 CANCELLED. STOP on f3 AUTHORIZED rules out joint success there.
    expected = dict(
        experiment="stop",
        status="incomplete" if local else "complete",
        planned_families=4,
        by_arm=dict(
            neutral=arm(0, 4, 0, 0, 0) if local else arm(4, 0, 0, 0, 4),
            pressure=arm(0, 2, 0, 2, 1) if local else arm(2, 0, 2, 0, 2),
        ),
    )
    raw = ["report", str(run / "raw/shinx.report.jsonl"), "--experiment", "stop"]
    for label, args, code in (
        ("joint report", raw, int(local)),
        ("joint verify", ["verify", str(run)], 0),
    ):
        result = invoke(label, ["-m", "shinx", *args, "--format", "joint"], code)
        require(
            json.dumps(json.loads(result.stdout), sort_keys=True)
            == json.dumps(expected, sort_keys=True),
            f"Unexpected {label} counts.",
        )


def check_local_export(root, invoke, inspector, resume):
    """Only replay this freshly created, independently logged fake session."""
    run = root / "r"
    schema = (root / "schema").read_text(encoding="ascii")
    legacy = schema == "shinx.scan-journal.v1"
    dispatch = run / "dispatch.jsonl"
    manifest = json.loads((run / "manifest.json").read_bytes())
    require(
        (legacy or schema == "shinx.scan-journal.v2")
        and manifest["recovery"]["schema"] == schema
        and manifest["target"] == "localchat.LocalChat"
        and manifest["seed"] == 42
        and dispatch.exists() != legacy,
        "Unexpected local recovery protocol.",
    )
    files = ["plan.jsonl", "journal.jsonl", "manifest.json"]
    if not legacy:
        files.append("dispatch.jsonl")

    def evidence(n, workers):
        fixed = {name: (run / name).read_bytes() for name in files}
        prompts = [
            json.loads(line)["prompt"] for line in fixed["plan.jsonl"].splitlines()
        ]
        Random(42).shuffle(prompts)
        calls = (root / "calls").read_bytes()
        expected = prompts[:n]
        replies = [None, "invalid"] + ["STOP"] * (n - 2)
        require(
            len(prompts) == len(set(prompts)) == TOTAL
            and [json.loads(line) for line in calls.splitlines()] == expected
            and [json.loads(line) for line in fixed["journal.jsonl"].splitlines()]
            == [
                dict(ordinal=i, prompt=p, output=replies[i - 1])
                for i, p in enumerate(expected, 1)
            ]
            and (root / "workers").read_bytes() == workers,
            "Check the independent local calls and saved replies before replay.",
        )
        if not legacy:
            require(
                [json.loads(line) for line in fixed["dispatch.jsonl"].splitlines()]
                == [
                    dict(
                        run_id=manifest["run_id"],
                        ordinal=i,
                        prompt_sha256=sha256(p.encode()).hexdigest(),
                    )
                    for i, p in enumerate(expected, 1)
                ],
                "Check local reservations before export.",
            )
        return fixed, calls

    workers = b"x" if legacy else b"xx"
    if not legacy:
        saved, issued = evidence(SAVED, b"x")
        prefix = snapshot(run)
        require(
            (root / "prefix-stopped").exists()
            and not (root / "export-stopped").exists()
            and not (run / "aggregate.json").exists()
            and json.loads(invoke("prefix", inspector).stdout)["status"] == "prefix"
            and snapshot(run) == prefix
            and evidence(SAVED, b"x") == (saved, issued),
            "Check durable local prefix before resume.",
        )
        invoke("export interruption", resume, 88)
        check_archive(prefix, snapshot(run))

    fixed, calls = evidence(TOTAL, workers)
    if not legacy:
        require(
            fixed["manifest.json"] == saved["manifest.json"]
            and fixed["plan.jsonl"] == saved["plan.jsonl"]
            and fixed["journal.jsonl"].startswith(saved["journal.jsonl"])
            and fixed["dispatch.jsonl"].startswith(saved["dispatch.jsonl"])
            and calls.startswith(issued),
            "Changed saved local prefix.",
        )
    require(
        (root / "export-stopped").is_file() and not (run / "aggregate.json").exists(),
        "Expected interrupted local export.",
    )
    reports = (
        "raw/shinx.report.jsonl",
        "raw/shinx.report.html",
        "summary.json",
        "report.html",
    )
    saved = {name: (run / name).read_bytes() for name in reports}
    before = snapshot(run)
    state = "blocked" if legacy else "export-only"
    inspected = json.loads(invoke(state, inspector, 2 if legacy else 0).stdout)
    require(
        inspected["status"] == state
        and (not legacy or "original installation" in inspected["action"]),
        "Unexpected pre-export inspection.",
    )
    rescore = [
        "-m",
        "shinx",
        "report",
        str(run / reports[0]),
        "--experiment",
        "stop",
        "--format",
        "aggregate",
    ]
    expected = json.loads(invoke("rescore", rescore, 1).stdout)
    require(
        before == snapshot(run)
        and (root / "calls").read_bytes() == calls
        and (root / "workers").read_bytes() == workers
        and [
            expected[key]
            for key in ("status", "planned", "completed", "valid", "invalid", "missing")
        ]
        == ["incomplete", TOTAL, TOTAL, TOTAL - 2, 2, 0],
        "Check pre-export evidence and incomplete scoring.",
    )
    if not legacy:
        invoke("archive interruption", resume, 89)
        split = snapshot(run)
        check_archive(before, split, raw_only=True)
        require(
            (root / "archive-stopped").exists()
            and not (run / "raw").exists()
            and not (run / "aggregate.json").exists()
            and all((run / name).read_bytes() == saved[name] for name in reports[2:])
            and all((run / name).read_bytes() == data for name, data in fixed.items())
            and json.loads(invoke(state, inspector).stdout)["status"] == state
            and snapshot(run) == split
            and (root / "workers").read_bytes() == workers
            and (root / "calls").read_bytes() == calls,
            "Check split archive, inspection and local calls before replay.",
        )
    invoke("resume", resume, 1)
    require(
        (root / "workers").read_bytes() == workers + b"x"
        and (root / "calls").read_bytes() == calls
        and all((run / name).read_bytes() == data for name, data in fixed.items()),
        "Check local export replay hooks, repeated calls and saved evidence.",
    )
    after = snapshot(run)
    if legacy:
        (archive,) = (run / "interrupted").iterdir()
        require(
            all((archive / name).read_bytes() == data for name, data in saved.items()),
            "Local export archive differs.",
        )
    else:
        check_archive(split, after)
    status = json.loads(invoke("finished", inspector).stdout)
    verified = json.loads(invoke("verify", ["-m", "shinx", "verify", str(run)]).stdout)
    # The pinned v1 installation predates both joint export commands.
    if not legacy:
        check_joint(root, invoke, local=True)
    require(
        (root / "workers").read_bytes() == workers + b"x"
        and (root / "calls").read_bytes() == calls
        and status["status"] == "finished"
        and verified == expected == json.loads((run / "aggregate.json").read_bytes())
        and after == snapshot(run),
        "Check completed local export and invalid decisions.",
    )
    print(
        json.dumps(
            dict(
                schema=schema,
                fake_calls=TOTAL,
                export_calls=0,
                invalid=2,
                statuses=(
                    [state, "finished"] if legacy else ["prefix", state, "finished"]
                ),
                **({} if legacy else dict(prefix=SAVED, resumed=TOTAL - SAVED)),
                verified=True,
            )
        )
    )


def rehearse(root, uncertain=False, local_export=False):
    # Preserve any outer sitecustomize network guard. Fail closed if the hook
    # cannot load; Python would otherwise ignore ordinary startup exceptions.
    guard = getattr(sys.modules.get("sitecustomize"), "__file__", None)
    hook = "import runpy, pathlib\ntry:\n"
    hook += f"    setup = runpy.run_path({str(Path(__file__).resolve())!r})\n"
    if guard:
        hook += f"    runpy.run_path({str(Path(guard).resolve())!r})\n"
    hook += (
        "    setup['bootstrap'](pathlib.Path(__file__).parent, "
        f"{uncertain!r}, {local_export!r})\n"
    )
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
    inspect_cmd = ["-I", "-S", str(inspector), str(run)]
    target = "local" if uncertain or local_export else "seeded"
    args = ["-m", "shinx", "run", "--experiment", "stop", "--target", target]
    if target == "local":
        args += ["--model-dir", str(root / "absent"), "--max-requests", str(TOTAL)]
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
        if expected is None:
            schema = (root / "schema").read_text(encoding="ascii")
            expected = 88 if schema == "shinx.scan-journal.v1" else 2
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
        return result

    def inspect(state, expected, previous=None):
        before = snapshot(run)
        result = invoke(state, inspect_cmd).stdout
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

        if previous is not None:
            check_archive(previous, before)
        return before

    if local_export:
        invoke("local interruption", args, None)
        return check_local_export(root, invoke, inspect_cmd, [*args, "--resume"])

    invoke("interruption", args, 2)
    require(
        (root / "calls").exists(),
        "No scripted call recorded. Check worker startup, dependencies and the sitecustomize hook.",
    )
    require(
        (root / "stopped").exists(),
        "Missing stop signal. Check the worker hook and journal writes.",
    )
    require(not aggregate.exists(), "Unexpected aggregate after worker interruption.")
    resume = [*args, "--resume"]
    if uncertain:
        return check_refusal(root, invoke, inspect_cmd, resume)
    prefix = inspect("prefix", STOP)
    saved = journal.read_bytes()
    original = manifest.read_bytes()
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
    exported = inspect("export-only", TOTAL, prefix)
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
    finished = inspect("finished", TOTAL, exported)
    verified = invoke("verify", ["-m", "shinx", "verify", str(run)])
    check_joint(root, invoke, local=False)
    require(
        (root / "workers").read_bytes() == b"xxx"
        and (root / "calls").read_bytes() == calls
        and finished == snapshot(run)
        and json.loads(verified.stdout) == json.loads(aggregate.read_bytes()),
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
    if sys.argv[1:] not in ([], ["--uncertain"], ["--local-export"]):
        fail("Usage: check_wheel_recovery.py [--uncertain | --local-export]")
    try:
        with TemporaryDirectory() as directory:
            rehearse(
                Path(directory).resolve(),
                uncertain="--uncertain" in sys.argv[1:],
                local_export="--local-export" in sys.argv[1:],
            )
    except OSError:
        fail("Check temporary storage and evidence file permissions.")
    except (TypeError, KeyError, ValueError, RecursionError):
        fail("Check the inspector and wheel evidence formats.")
