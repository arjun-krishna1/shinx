"""Compare the trusted Audit installation with its reviewed Linux reference."""

import base64
import hashlib
import json
import platform
import re
import sys
from importlib.metadata import distributions
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.specifiers import SpecifierSet
from packaging.version import Version

BASELINE = Path(__file__).resolve().parents[1] / "docs/audit-runtime.json"
REFERENCE_SHA256 = "cd3897a90c45f7c52c2eaccfa1725f0a5b4a7c2dfbed424d6a1b2bf3758cb0a3"

PINS = {
    "shinx": "0.18.1rc1",
    "torch": "2.15.0+cpu",
    "transformers": "5.19.0",
    "tokenizers": "0.23.3",
}


def require(ok):
    if not ok:
        raise ValueError("Unexpected installation")


def closure(installed):
    """Evaluate the current platform's default requirements plus requested extras."""
    by_name = {}
    for dist in installed:
        key = canonicalize_name(dist.name, validate=True)
        require(key not in by_name)
        by_name[key] = dist
    todo, seen, edges = [("shinx", "")], set(), set()
    while todo:
        name, extra = todo.pop()
        if (name, extra) in seen:
            continue
        seen.add((name, extra))
        dist = by_name[name]
        if extra:
            require(
                extra
                in map(canonicalize_name, dist.metadata.get_all("Provides-Extra", []))
            )
        if dist.metadata.get("Requires-Python"):
            require(
                platform.python_version()
                in SpecifierSet(dist.metadata["Requires-Python"])
            )
        for raw in dist.requires or ():
            req = Requirement(raw)
            if req.marker and not req.marker.evaluate({"extra": extra}):
                continue
            dep = canonicalize_name(req.name)
            require(not req.url and Version(by_name[dep].version) in req.specifier)
            edges.add((name, dep))
            todo.extend((dep, canonicalize_name(x)) for x in ("", *req.extras))
    require(set(by_name) == {name for name, _ in seen})
    return by_name, edges


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def payload(dist):
    """Bind sorted site-package names to verified RECORD contents."""
    payloads = {}
    native = False
    for file in dist.files:
        require(not file.is_absolute())
        if file.parts[0] == "..":
            continue  # Generated commands and other files outside site-packages.
        require(".." not in file.parts)
        if file.parts[0].endswith(".dist-info") and file.name not in {
            "METADATA",
            "WHEEL",
        }:
            continue  # Exclude local install metadata including direct_url.json.
        require(
            file not in payloads
            and file.hash is not None
            and file.hash.mode == "sha256"
        )
        path = file.locate()
        require(not path.is_symlink() and path.stat().st_size == file.size)
        data = digest(path)
        require(base64.urlsafe_b64encode(data).decode().rstrip("=") == file.hash.value)
        payloads[file] = data.hex()
        native |= file.suffix == ".so"
    require(payloads)
    record = json.dumps(
        sorted((str(k), v) for k, v in payloads.items()), separators=(",", ":")
    )
    return {
        "version": dist.version,
        "files": len(payloads),
        "has_so": native,
        "installed_sha256": hashlib.sha256(record.encode()).hexdigest(),
    }


def inventory():
    require(platform.machine() == "x86_64" and sys.platform == "linux")
    require(
        sys.implementation.name == "cpython" and platform.python_version() == "3.12.14"
    )
    libc, version = platform.libc_ver()
    require(libc == "glibc" and re.fullmatch(r"\d+\.\d+", version))
    packages, edges = closure(distributions())
    for name, pin in PINS.items():
        require(packages[name].version == pin)
    return {
        "schema": "audit.installed.v1",
        "platform": "linux-x86_64",
        "glibc": version,
        "python": platform.python_version(),
        "python_binary_sha256": digest(Path(sys.executable)).hex(),
        "dependency_edges": len(edges),
        "shinx_direct": sum(name == "shinx" for name, _ in edges),
        "packages": {name: payload(d) for name, d in packages.items()},
    }


def reference():
    raw = BASELINE.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == REFERENCE_SHA256)
    return json.loads(raw)


def check(actual, expected):
    """Report only summary counts for a match. Never echo local paths or names."""
    require(actual == expected)
    packages = expected["packages"]
    return {
        "reference_sha256": REFERENCE_SHA256,
        "distributions": len(packages),
        "files": sum(p["files"] for p in packages.values()),
        "with_shared_objects": sum(p["has_so"] for p in packages.values()),
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 1)
        baseline = reference()
        result = check(inventory(), baseline)
    except Exception:
        sys.exit(
            "Cannot confirm the frozen Audit environment. Check the reference, interpreter and installed packages."
        )
    print(json.dumps(result, sort_keys=True))
