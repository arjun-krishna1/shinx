"""Exercise only disposable metadata. Never inspect the operator's data home."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import os
import stat
import subprocess
import sys

from scripts import check_leakreplay_paths as audit


class RollbackPathsTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "redacted" / "shinx"
        self.root.mkdir(parents=True)
        self.old = self.root / "data"
        self.new = self.root / "leakreplay"

    def check_cli(self, path, expected, *extra):
        run = subprocess.run(
            [sys.executable, "-I", "-S", "-B", audit.__file__, str(path), *extra],
            capture_output=True,
            timeout=15,
            cwd=self.root.parent,
        )
        self.assertEqual(run.returncode, expected)
        self.assertEqual(run.stderr, b"")
        result = json.loads(run.stdout)
        if expected == 2:
            self.assertEqual(result, {"status": "unverified"})
        return result

    def test_migration_and_rollback(self):
        self.assertEqual(
            self.check_cli(self.root, 0),
            dict(status="legacy_absent", data=0, leakreplay=0),
        )
        self.assertFalse(list(self.root.iterdir()))
        self.old.mkdir()
        self.new.mkdir()
        for name in ("book", "guardian", "nyt", "potter"):
            (self.old / f"{name}_cloze.tsv").touch()
        self.assertEqual(
            self.check_cli(self.root, 1),
            dict(status="legacy_present", data=4, leakreplay=0),
        )
        for path in self.old.iterdir():
            (self.new / path.name).touch()
        self.assertEqual(
            self.check_cli(self.root, 1),
            dict(status="legacy_present", data=4, leakreplay=4),
        )
        self.old.rename(self.root / "outside-search")
        self.assertEqual(
            self.check_cli(self.root, 0),
            dict(status="legacy_absent", data=0, leakreplay=4),
        )

    def test_aliases(self):
        self.new.mkdir()
        data = self.new / "book_cloze.tsv"
        data.touch()
        for name in ("folder", "parent", "hard", "dangling"):
            with self.subTest(kind=name), TemporaryDirectory(dir=self.root) as work:
                root = Path(work) / "physical" / "shinx"
                root.mkdir(parents=True)
                old = root / "data"
                try:
                    if name == "folder":
                        old.symlink_to(self.new, target_is_directory=True)
                    elif name == "parent":
                        alias = Path(work) / "alias"
                        alias.symlink_to(root.parent, target_is_directory=True)
                        root = alias / "shinx"
                    elif name == "hard":
                        old.mkdir()
                        os.link(data, old / data.name)
                    else:
                        old.mkdir()
                        (old / "potter_cloze.tsv").symlink_to(self.new / "missing")
                except (OSError, NotImplementedError):
                    self.skipTest("filesystem link unavailable")
                self.check_cli(root, 2)

    def test_invalid_paths(self):
        self.check_cli(self.root / "shinx", 2)
        self.check_cli(self.root, 2, "redacted")
        self.check_cli(self.root.parent, 2)
        self.check_cli("shinx", 2)
        self.check_cli(self.root / ".." / "shinx", 2)
        self.old.touch()
        self.check_cli(self.root, 2)

    def test_windows_reparse_point(self):
        info = SimpleNamespace(
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT, st_mode=stat.S_IFDIR
        )
        with patch.object(Path, "lstat", return_value=info):
            with self.assertRaises(ValueError):
                audit.check(self.root)

    def test_permission_error_is_redacted(self):
        with (
            patch.object(Path, "lstat", side_effect=PermissionError("redacted")),
            patch("builtins.print") as output,
        ):
            self.assertEqual(audit.main([str(self.root)]), 2)
            output.assert_called_once_with(json.dumps(dict(status="unverified")))

    def test_same_directory_identity_without_link_marker(self):
        self.old.mkdir()
        self.new.mkdir()
        lstat = Path.lstat
        with patch.object(
            Path, "lstat", lambda p: lstat(self.old if p == self.new else p)
        ):
            with self.assertRaises(ValueError):
                audit.check(self.root)

    def test_metadata_only(self):
        self.old.mkdir()
        (self.old / "book_cloze.tsv").touch()
        code = """
import runpy, sys
from pathlib import Path
check = runpy.run_path(sys.argv[1])["check"]
def forbid(event, args):
    if event in {"open","os.listdir","os.scandir","os.mkdir","os.remove","os.rename","os.putenv","os.unsetenv"}:
        raise AssertionError(event)
sys.addaudithook(forbid)
assert check(Path(sys.argv[2])) == dict(data=1,leakreplay=0)
"""
        subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", code, audit.__file__, self.root],
            check=True,
            timeout=15,
        )
