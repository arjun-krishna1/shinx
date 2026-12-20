"""Exercise the archive check with public pins and disposable bytes only."""

import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import check_audit_archives as audit


class Check(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.wheel = self.root / "fixture-1-py3-none-any.whl"
        self.source = self.root / "other-1.tar.gz"
        self.wheel.write_bytes(b"abc")
        self.source.write_bytes(b"def")
        self.expected = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (self.wheel, self.source)
        }

    def check(self):
        with patch.object(audit, "reference", return_value=self.expected):
            return audit.check(self.root)

    def test_pinned(self):
        names = audit.reference()
        self.assertEqual(len(names), 179)
        self.assertEqual(sum(n.endswith(".whl") for n in names), 177)
        for pin in ("ARCHIVES_SHA256", "RUNTIME_SHA256"):
            with patch.object(audit, pin, "0" * 64), self.assertRaises(ValueError):
                audit.reference()

    def test_success_and_same_size_edit(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError):
            self.assertEqual(
                self.check(),
                {
                    "archives_sha256": audit.ARCHIVES_SHA256,
                    "runtime_sha256": audit.RUNTIME_SHA256,
                    "files": 2,
                    "wheels": 1,
                    "sources": 1,
                    "bytes": 6,
                },
            )
        self.wheel.write_bytes(b"abd")
        with self.assertRaises(ValueError):
            self.check()

    def test_extra_missing_nested(self):
        extra = self.root / ".extra"
        extra.touch()
        with self.assertRaises(ValueError):
            self.check()
        extra.unlink()
        self.source.unlink()
        with self.assertRaises(ValueError):
            self.check()
        self.source.mkdir()
        with self.assertRaises(ValueError):
            self.check()

    def test_links(self):
        self.wheel.unlink()
        self.source.write_bytes(b"abc")
        self.expected[self.source.name] = self.expected[self.wheel.name]
        try:
            self.wheel.symlink_to(self.source)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            self.check()
        self.wheel.unlink()
        self.wheel.write_bytes(b"abc")
        with TemporaryDirectory() as other:
            alias = Path(other) / "alias"
            alias.symlink_to(self.root, target_is_directory=True)
            with (
                patch.object(audit, "reference", return_value=self.expected),
                self.assertRaises(ValueError),
            ):
                audit.check(alias)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_special(self):
        self.wheel.unlink()
        os.mkfifo(self.wheel)
        with (
            patch.object(os, "open", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            self.check()

    def test_no_receipt_or_private_path_on_failure(self):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", audit.__file__, str(self.root)],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertNotIn(str(self.root), result.stderr)
        self.assertNotIn(self.wheel.name, result.stderr)

    def test_inconsistent_reference(self):
        runtime = audit._pinned("audit-runtime.json", audit.RUNTIME_SHA256)
        pins = audit._pinned("audit-archives.json", audit.ARCHIVES_SHA256)
        name, other = list(pins)[:2]
        filename = pins[name]["filename"]
        for change in (
            {"version": "wrong"},
            {"filename": filename[:-4] + "/file.whl"},
            {"filename": filename[:-4] + "\\file.whl"},
            {"filename": pins[other]["filename"]},
            {"sha256": "f" * 63},
            {"extra": 1},
        ):
            edited = {**pins, name: {**pins[name], **change}}
            with (
                patch.object(audit, "_pinned", side_effect=[runtime, edited]),
                self.assertRaises(ValueError),
            ):
                audit.reference()
        pins["other"] = pins.pop(name)
        with (
            patch.object(audit, "_pinned", side_effect=[runtime, pins]),
            self.assertRaises(ValueError),
        ):
            audit.reference()
