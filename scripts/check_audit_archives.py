"""Check a flat directory of candidate Audit archives without unpacking them."""

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
ARCHIVES_SHA256 = "2a26de0dc946592866423307ccb91119bcdf682c32ee11ffcf8ed3762ffd7079"
RUNTIME_SHA256 = "cd3897a90c45f7c52c2eaccfa1725f0a5b4a7c2dfbed424d6a1b2bf3758cb0a3"


def require(ok):
    if not ok:
        raise ValueError("Unexpected archive inventory")


def _pinned(name, digest):
    raw = (DOCS / name).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == digest)
    return json.loads(raw)


def reference():
    """Bind the candidate file list to the installed dependency set."""
    packages = _pinned("audit-runtime.json", RUNTIME_SHA256)["packages"]
    archives = _pinned("audit-archives.json", ARCHIVES_SHA256)
    require(len(archives) == 179 and packages.keys() == archives.keys() | {"shinx"})
    require("shinx" not in archives)
    expected = {}
    for name, row in archives.items():
        require(row.keys() == {"filename", "version", "sha256"})
        require(row["version"] == packages[name]["version"])
        require(re.fullmatch("[0-9a-f]{64}", row["sha256"]))
        filename = row["filename"]
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", filename))
        stem = name.replace("-", "_") + "-" + row["version"]
        require(
            filename == stem + ".tar.gz"
            or (filename.lower().startswith(stem + "-") and filename.endswith(".whl"))
        )
        expected[filename] = row["sha256"]
    require(len({name.casefold() for name in expected}) == len(archives))
    return expected


def check(directory):
    """Stream regular files only. Use a static directory on trusted storage."""
    expected = reference()
    require(stat.S_ISDIR(directory.lstat().st_mode))
    require({p.name for p in directory.iterdir()} == expected.keys())
    size = 0
    for name, digest in expected.items():
        path = directory / name
        before = path.lstat()
        require(stat.S_ISREG(before.st_mode))
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            require(os.path.samestat(before, os.fstat(stream.fileno())))
            require(hashlib.file_digest(stream, "sha256").hexdigest() == digest)
        size += before.st_size
    wheels = sum(name.endswith(".whl") for name in expected)
    return {
        "archives_sha256": ARCHIVES_SHA256,
        "runtime_sha256": RUNTIME_SHA256,
        "files": len(expected),
        "wheels": wheels,
        "sources": len(expected) - wheels,
        "bytes": size,
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2)
        result = check(Path(sys.argv[1]))
    except Exception:
        sys.exit(
            "Cannot verify the Audit archives. Check both references and the directory."
        )
    print(json.dumps(result, sort_keys=True))
