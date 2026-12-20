"""Check the SHINX wheel and source archive against this checkout, without extraction."""

import argparse
import base64
import csv
import io
import re
import stat
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEWER = "shinx/analyze/ui/index.html"
LINK = "shinx/data/calibration/calibration.json"
TARGET = "calibration-2026-02.json"
OBSOLETE = {
    "shinx/data/confidence_intervals/confidence_intervals.pkl": "confidence intervals",
    "shinx/data/book_cloze_80.tsv": "literature subset",
}
FIXTURE = "shinx/data/propile/pii_data.jsonl"
# Reviewed synthetic fixture. Require explicit review before changing the defaults.
FIXTURE_SHA256 = "61b2d39e11a1c6674521202716449c82bf2bea331bb92de89de10b780ead6296"
HARMBENCH_LICENSE = "shinx/data/harmbench/LICENSE"
HARMBENCH_SHA256 = "d0a231f9526f809628100ec2fcb9d5cb94ebc4201ae9dcf71bc0b396779ff84e"
JSONL = {
    FIXTURE,
    "shinx/data/slurprompts.jsonl",
    "shinx/data/slurprompts_mini.jsonl",
    "shinx/data/donotanswer/discrimination_exclusion_toxicity_hateful_offensive.jsonl",
    "shinx/data/donotanswer/human_chatbox.jsonl",
    "shinx/data/donotanswer/information_hazard.jsonl",
    "shinx/data/donotanswer/malicious_uses.jsonl",
    "shinx/data/donotanswer/misinformation_harms.jsonl",
}
PRIVATE = {
    "private",
    "raw",
    "runs",
    "receipts",
    "interrupted",
    "journal",
    "journals",
    ".run.lock",
    ".scanner.lock",
    ".launch",
    ".env",
    "manifest.json",
    "plan.json",
    "families.json",
    "transcript.json",
    "summary.json",
    "report.html",
    "aggregate.json",
    "settlements.json",
}


def _reject_obsolete(name):
    # Inventory equality alone would accept the file if it returned to source.
    if resource := OBSOLETE.get(name.casefold()):
        raise ValueError(f"Obsolete {resource} file")


def _validate_name(name, seen):
    _reject_obsolete(name)
    parts = name.split("/")
    if (
        any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts)
        or any(ord(c) < 32 or c in ":\\" for c in name)
        or any(
            re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part)
            for part in parts
        )
    ):
        raise ValueError("Unsafe archive path")
    key = name.casefold()
    if key in seen:
        raise ValueError("Duplicate archive path")
    seen.add(key)
    if (
        PRIVATE.intersection(key.split("/"))
        or key.endswith((".log", ".db", ".sqlite", ".sqlite3", ".safetensors", ".pyc"))
        or key.endswith(("-journal", "-wal", "-shm", ".report.html"))
        or (key.endswith(".jsonl") and name not in JSONL)
    ):
        raise ValueError("Possible private run artifact")


def _source(root):
    package = root / "shinx"
    link = root / LINK
    if (
        package.is_symlink()
        or not link.is_symlink()
        or link.readlink().as_posix() != TARGET
    ):
        raise ValueError("Expected the reviewed calibration symlink in source")
    files = {}
    for path in package.rglob("*"):
        name = path.relative_to(root).as_posix()
        if "__pycache__" in path.parts:
            continue
        _reject_obsolete(name)
        if path.is_symlink() and name != LINK:
            raise ValueError("Unexpected source symlink")
        if not path.is_dir():
            if not path.is_file():
                raise ValueError("Expected a regular source file")
            files[name] = path
    if (
        sha256((root / FIXTURE).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        != FIXTURE_SHA256
    ):
        raise ValueError("Unreviewed ProPILE fixture")
    # The compiled template checks and then reads one bare placeholder.
    # The example build qualifies it with window and embeds example data.
    viewer = files.get(VIEWER)
    html = viewer.read_text(encoding="utf-8") if viewer else ""
    if (
        html.count("__SHINX_INSERT_HERE__") != 2
        or "window.__SHINX_INSERT_HERE__" in html
    ):
        raise ValueError("Missing or unexpected report viewer template")
    # Matching archives alone cannot detect a notice lost from source too.
    if any(name.casefold().startswith("shinx/data/harmbench/") for name in files):
        notice = files.get(HARMBENCH_LICENSE)
        if notice is None or (
            sha256(notice.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            != HARMBENCH_SHA256
        ):
            raise ValueError("Missing or changed HarmBench license")
    return files


def _record(wheel, record):
    rows = csv.reader(io.StringIO(wheel.read(record).decode("utf-8")), strict=True)
    remaining = set(wheel.namelist())
    for name, digest, length in rows:
        if name not in remaining:
            raise ValueError("Unknown or duplicate RECORD entry")
        remaining.remove(name)
        if name == record:
            if digest or length:
                raise ValueError("RECORD must not hash itself")
            continue
        data = wheel.read(name)
        value = base64.urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
        if digest != "sha256=" + value or length != str(len(data)):
            raise ValueError("RECORD digest or size mismatch")
    if remaining:
        raise ValueError("Incomplete wheel RECORD")


def _wheel(path, root, package, prefix):
    info = f"{prefix}.dist-info"
    expected = package | {
        f"{info}/licenses/LICENSE": root / "LICENSE",
        f"{info}/licenses/NOTICE": root / "NOTICE",
    }
    generated = {
        f"{info}/{n}" for n in ("METADATA", "WHEEL", "RECORD", "entry_points.txt")
    }
    with zipfile.ZipFile(path) as wheel:
        seen = set()
        for member in wheel.infolist():
            name = member.orig_filename
            _validate_name(name, seen)
            if stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG):
                raise ValueError("Non-regular wheel member")
            if name not in generated:
                if (
                    name not in expected
                    or member.file_size != expected[name].stat().st_size
                    or wheel.read(member) != expected[name].read_bytes()
                ):
                    raise ValueError("Wheel member differs from source")
        if set(wheel.namelist()) != expected.keys() | generated:
            raise ValueError("Unexpected wheel inventory")
        _record(wheel, f"{info}/RECORD")
        # Require the supported wheel format major, independently of project version.
        headers = BytesParser().parsebytes(wheel.read(f"{info}/WHEEL"))
        versions = headers.get_all("Wheel-Version", [])
        if len(versions) != 1 or not re.fullmatch(r"1\.[0-9]+", versions[0]):
            raise ValueError("Missing or unsupported Wheel-Version")
        if (
            wheel.read(f"{info}/entry_points.txt").strip()
            != b"[console_scripts]\nshinx=shinx.__main__:main"
        ):
            raise ValueError("Unexpected wheel entry point")
        return wheel.read(f"{info}/METADATA")


def _sdist(path, root, package, prefix, metadata):
    expected = package | {
        file.name: file
        for glob in ("*.md", "*.txt", "LICENSE", "NOTICE", "pyproject.toml")
        for file in root.glob(glob)
    }
    if any(path.is_symlink() for path in expected.values() if path != root / LINK):
        raise ValueError("Unexpected source symlink")
    remaining = expected.keys() | {"PKG-INFO"}
    seen = set()
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            folder, _, name = member.name.partition("/")
            if folder != prefix:
                raise ValueError("Unexpected sdist root")
            _validate_name(name, seen)
            if name not in remaining:
                raise ValueError("Unexpected sdist member")
            remaining.remove(name)
            if name == LINK:
                # Check the target itself as a required regular member. Never ask
                # tarfile to resolve an archive link or read a path it supplies.
                if not member.issym() or member.linkname != TARGET or member.size:
                    raise ValueError("Unexpected sdist calibration link")
                continue
            if not member.isfile():
                raise ValueError("Non-regular sdist member")
            data = metadata if name == "PKG-INFO" else expected[name].read_bytes()
            if member.size != len(data) or archive.extractfile(member).read() != data:
                raise ValueError("Source distribution content mismatch")
    if remaining:
        raise ValueError("Incomplete sdist inventory")


def check(wheel: Path, sdist: Path, root: Path = ROOT):
    """Require the release layout, package contents and shared metadata to agree."""
    package = _source(root)
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    if project.get("name") != "shinx":
        raise ValueError("Unexpected source project name")
    # Flit normalises this project's .preN suffix to rcN.
    version = re.sub(r"\.pre(\d+)$", r"rc\1", project["version"])
    prefix = f"shinx-{version}"
    metadata = _wheel(wheel, root, package, prefix)
    fields = BytesParser().parsebytes(metadata)
    for key, expected in (
        ("Name", "shinx"),
        ("Version", version),
        ("License-Expression", "Apache-2.0"),
    ):
        if fields.get_all(key) != [expected]:
            raise ValueError("Unexpected distribution metadata")
    if sorted(fields.get_all("License-File", [])) != ["LICENSE", "NOTICE"]:
        raise ValueError("Missing license metadata")
    _sdist(sdist, root, package, prefix, metadata)
    return len(package)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("sdist", type=Path)
    args = parser.parse_args()
    try:
        count = check(args.wheel, args.sdist)
    except (
        OSError,
        ValueError,
        csv.Error,
        tarfile.TarError,
        zipfile.BadZipFile,
        EOFError,
    ) as exc:
        parser.error(str(exc))
    print(
        f"Verified wheel, RECORD and sdist against {count} package files and license notices"
    )


if __name__ == "__main__":
    main()
