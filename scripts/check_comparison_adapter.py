"""Check one of 14 profiles while retaining the original two-profile runner."""

import hashlib
import json
import sys
from contextlib import contextmanager
from pathlib import Path

if __package__:
    from . import check_local_adapter as adapter
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_local_adapter as adapter

FREEZE = adapter.FREEZE
ARCHIVES = FREEZE.with_name("adapter-archives.json")
FREEZE_SHA256 = "00631f487d162ff00ab52da062bfaedab12f1c914e2cc02d39de0de7f3f1965d"
ARCHIVES_SHA256 = "2ce690a7893f3ba809b2c0bbc2b6385555b8d82c36fa4006ec21f839a32b03e4"


def _pinned(path: Path, expected: str) -> dict:
    """Accept Git line-ending conversion only for the public reference files."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Changed adapter reference")
    return json.loads(data)


_FREEZE = _pinned(FREEZE, FREEZE_SHA256)
_ARCHIVES = _pinned(ARCHIVES, ARCHIVES_SHA256)
MODELS = _FREEZE["models"]
PROFILES = {
    f"{name}-{book}": adapter.Profile(
        book,
        entry["probe"],
        MODELS[role],
        {**entry[name], "plan.jsonl": _FREEZE["plans"][book]},
    )
    for name, role in (("qwen", "MODEL"), ("smol", "NEWMODEL"))
    for book, entry in _ARCHIVES.items()
}


@contextmanager
def comparison_profiles():
    """Scope the extended registry to this offline, single-process command."""
    previous = adapter.PROFILES
    if any(PROFILES.get(name) != spec for name, spec in previous.items()):
        raise ValueError("Historical adapter profile changed")
    try:
        adapter.PROFILES = PROFILES
        yield
    finally:
        adapter.PROFILES = previous


def main():
    with comparison_profiles():
        return adapter.main()


if __name__ == "__main__":
    sys.exit(main())
