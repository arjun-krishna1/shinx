"""Inspect the four default local paths before migration or rollback. Never import shinx."""

import json
import stat
import sys
from pathlib import Path

NAMES = ("book_cloze.tsv", "guardian_cloze.tsv", "nyt_cloze.tsv", "potter_cloze.tsv")


def _inspect(path, *, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError
    return info


def check(root):
    """Require the existing physical SHINX data directory. Only children may be absent."""
    if not root.is_absolute() or ".." in root.parts or root.name != "shinx":
        raise ValueError
    for parent in (*reversed(root.parents), root):
        if _inspect(parent, directory=True) is None:
            raise ValueError
    seen = set()
    counts = {}
    for name in ("data", "leakreplay"):
        folder = root / name
        info = _inspect(folder, directory=True)
        counts[name] = 0
        if info is None:
            continue
        identity = (info.st_dev, info.st_ino)
        if identity in seen:
            raise ValueError
        seen.add(identity)
        for filename in NAMES:
            if _inspect(folder / filename) is not None:
                counts[name] += 1
    return counts


def main(args):
    try:
        (root,) = args
        counts = check(Path(root))
    except (OSError, ValueError):
        print(json.dumps({"status": "unverified"}))
        return 2
    blocked = counts["data"] > 0
    print(
        json.dumps(
            dict(status="legacy_present" if blocked else "legacy_absent", **counts)
        )
    )
    return int(blocked)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
