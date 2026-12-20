"""Check that the frozen CPU environment inventory detects drift."""

import base64
import hashlib
import json
import sys
import unittest
from email.message import Message
from importlib.metadata import FileHash, PackagePath
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from scripts import check_audit_runtime as inventory


def package(name, *requires, extra=None):
    message = Message()
    if extra:
        message["Provides-Extra"] = extra
    return SimpleNamespace(name=name, version="1", requires=requires, metadata=message)


class Check(unittest.TestCase):
    def test_extras(self):
        root = package("shinx", "sample[feature]", 'absent; python_version < "3"')
        dependency = package(
            "Sample", 'dep_a == 1; extra == "feature"', extra="feature"
        )
        with self.assertRaises(KeyError):
            inventory.closure([root, dependency])
        child = package("dep-a")
        _, edges = inventory.closure([root, dependency, child])
        self.assertEqual(edges, {("shinx", "sample"), ("sample", "dep-a")})
        child.version = "2"
        with self.assertRaises(ValueError):
            inventory.closure([root, dependency, child])

    def test_duplicate_and_excess(self):
        for name in ("SHINX", "unrelated"):
            with self.assertRaises(ValueError):
                inventory.closure([package("shinx"), package(name)])

    def test_same_length_tamper_and_redaction(self):
        with TemporaryDirectory() as directory:
            file = PackagePath("example.so")
            file.dist = SimpleNamespace(locate_file=lambda f: Path(directory) / f)
            file.size = 3
            digest = hashlib.sha256(b"abc").digest()
            file.hash = FileHash(
                "sha256=" + base64.urlsafe_b64encode(digest).decode().rstrip("=")
            )
            file.locate().write_bytes(b"abc")
            dist = package("example")
            dist.files = [file, PackagePath("example.dist-info/direct_url.json")]
            result = inventory.payload(dist)
            self.assertEqual(result["files"], 1)
            self.assertTrue(result["has_so"])
            self.assertNotIn(directory, json.dumps(result))
            self.assertNotIn(file.name, json.dumps(result))
            file.locate().write_bytes(b"abd")
            with self.assertRaises(ValueError):
                inventory.payload(dist)

    def test_installer_bytecode_requires_a_verified_source(self):
        with TemporaryDirectory() as directory:
            dist = package("example")
            dist.locate_file = lambda f: Path(directory) / f
            source = PackagePath("example.py")
            source.dist = dist
            source.locate().write_bytes(b"abc")
            source.size = 3
            digest = base64.urlsafe_b64encode(hashlib.sha256(b"abc").digest())
            source.hash = FileHash("sha256=" + digest.decode().rstrip("="))
            dist.files = [source]
            expected = inventory.payload(dist)

            tag = sys.implementation.cache_tag
            for stem in ("example", "other"):
                cache = PackagePath(f"__pycache__/{stem}.{tag}.pyc")
                cache.dist = dist
                cache.hash = cache.size = None
                cache.locate().parent.mkdir(exist_ok=True)
                cache.locate().write_bytes(b"cache")
                dist.files = [cache, source]
                if stem == "example":
                    self.assertEqual(inventory.payload(dist), expected)
                else:
                    with self.assertRaises(ValueError):
                        inventory.payload(dist)

    def test_baseline(self):
        data = inventory.reference()
        packages = data["packages"]
        self.assertEqual(len(packages), 180)
        self.assertEqual(sum(r["files"] for r in packages.values()), 39096)
        self.assertEqual(sum(r["has_so"] for r in packages.values()), 40)
        self.assertNotIn("/", json.dumps(data))
        self.assertNotIn("direct_url", json.dumps(data))
        for name, version in inventory.PINS.items():
            self.assertEqual(packages[name]["version"], version)

    def test_inventory_requires_exact_match(self):
        data = inventory.reference()
        output = inventory.check(data, inventory.reference())
        self.assertEqual(output["files"], 39096)
        self.assertNotIn("packages", output)
        for key in ("python_binary_sha256", "glibc", "dependency_edges"):
            with self.assertRaises(ValueError):
                inventory.check({**data, key: "changed"}, data)
        data["packages"]["numpy"]["installed_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            inventory.check(data, inventory.reference())
