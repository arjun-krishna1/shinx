"""Rehearse local export recovery with a verified v1 package, entirely offline."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

REVISION = "895afed10d9799484447afe62ac9b879238d4216"
# All 394 shinx/ members in the archived wheel identified in docs/rollback.md.
INVENTORY = "9344393c7b4a32b69f246874c033f3761c33c70c4e8afba362f91ce04ff3e7a0"


def verify_wheel(path):
    digest = sha256()
    with ZipFile(path) as wheel:
        members = sorted(n for n in wheel.namelist() if n.startswith("shinx/"))
        for name in members:
            digest.update(
                name.encode("utf-8") + b"\0" + sha256(wheel.read(name)).digest()
            )
    if len(members) != 394 or digest.hexdigest() != INVENTORY:
        raise ValueError("Rebuilt package differs from the archived v1 inventory.")


def build(checkout, root):
    # Read pinned Git objects, avoiding Windows checkout conversions and local edits.
    data = subprocess.check_output(
        [
            "git",
            "--no-replace-objects",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=zip",
            REVISION,
            "--",
            "shinx",
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "NOTICE",
        ],
        cwd=checkout,
    )
    source = root / "source"
    source.mkdir()
    with ZipFile(BytesIO(data)) as archive:
        archive.extractall(source)
    # zipfile extracts a Git symlink as a file containing its relative target.
    alias = source / "shinx/data/calibration/calibration.json"
    target = "calibration-2026-02.json"
    if alias.read_bytes() != target.encode("ascii"):
        raise ValueError("Unexpected calibration alias in the legacy archive.")
    alias.write_bytes(alias.with_name(target).read_bytes())
    dist = root / "dist"
    subprocess.check_call(
        ["uv", "build", "--offline", "--wheel", "--out-dir", dist, source], cwd=root
    )
    (wheel,) = dist.glob("*.whl")
    verify_wheel(wheel)
    return wheel


def verify_receipt(raw):
    expected = dict(
        schema="shinx.scan-journal.v1",
        fake_calls=16,
        export_calls=0,
        invalid=2,
        statuses=["blocked", "finished"],
        verified=True,
    )

    def unique(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate field in v1 recovery receipt.")
        return fields

    actual = json.loads(raw, object_pairs_hook=unique)
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Expected verified v1 recovery without a second dispatch.")
    return expected


def rehearse(checkout):
    check = Path(__file__).resolve().with_name("check_wheel_recovery.py")
    with TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        wheel = build(checkout, root)
        env = root / "clean"
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.check_call(
            ["uv", "venv", "--offline", "--python", sys.executable, env], cwd=root
        )
        backend = [] if sys.platform == "darwin" else ["--torch-backend", "cpu"]
        subprocess.check_call(
            ["uv", "pip", "install", "--offline", "--python", python, *backend, wheel],
            cwd=root,
        )
        subprocess.check_call(
            ["uv", "pip", "check", "--offline", "--python", python], cwd=root
        )
        raw = subprocess.check_output(
            [python, "-I", "-B", check, "--local-export"], cwd=root
        )
        print(
            json.dumps(
                dict(
                    revision=REVISION,
                    package_files=394,
                    wheel_sha256=sha256(wheel.read_bytes()).hexdigest(),
                    **verify_receipt(raw),
                )
            )
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: check_legacy_export.py CHECKOUT_WITH_V1_HISTORY")
    rehearse(Path(sys.argv[1]).resolve())
