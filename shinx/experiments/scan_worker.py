"""Guard the scanner subprocess even if its coordinator is interrupted."""

import os
import sys
from pathlib import Path

from .journal import _lock
from .recovery import _source_digest


def main():
    root = Path(os.environ["SHINX_SCAN_JOURNAL_DIR"])
    with (root / ".scanner.lock").open("r+b") as stream:
        _lock(stream)
        # An older child can wake up after a replacement launch. It must
        # never write scanner attempts or generate answers for that launch.
        current = (root / "raw" / ".launch").read_text(encoding="ascii")
        if current != os.environ["SHINX_SCAN_LAUNCH"]:
            raise ValueError("Superseded scanner launch")
        if _source_digest() != os.environ["SHINX_SCAN_CODE"]:
            raise ValueError("Scanner sources differ from the parent")
        from shinx.__main__ import main as scan

        return scan()


if __name__ == "__main__":
    sys.exit(main())
