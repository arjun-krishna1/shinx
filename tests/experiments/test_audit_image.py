"""Exercise the transfer checker with tiny fictional bytes only."""

from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import unittest
from tempfile import TemporaryDirectory

from scripts import check_audit_image as audit


def encode(obj):
    return json.dumps(obj).encode()


def fixture(path, fault=""):
    files = [("oci-layout", encode({"imageLayoutVersion": "1.0.0"}))]

    def blob(kind, data):
        key = sha256(data).hexdigest()
        files.append(("blobs/sha256/" + key, data))
        return dict(
            mediaType="application/vnd.oci.image." + kind,
            size=len(data),
            digest="sha256:" + key,
        )

    def layer(name):
        return tarfile.TarInfo(name).tobuf(format=tarfile.USTAR_FORMAT) + bytes(1024)

    layers = [blob("layer.v1.tar", layer(n)) for n in ("one", "two")]
    platform = dict(os="linux", architecture="amd64")
    ids = [item["digest"] for item in layers]
    if fault == "order":
        ids.reverse()
    if fault == "repeat":
        layers.append(layers[0])
        ids.append(ids[0])
    if fault == "compressed":
        layers[1]["mediaType"] += "+gzip"
    config = blob(
        "config.v1+json",
        encode(dict(platform, rootfs=dict(type="layers", diff_ids=ids))),
    )
    if fault == "size":
        config["size"] += 1
    manifest = blob(
        "manifest.v1+json", encode(dict(schemaVersion=2, config=config, layers=layers))
    )
    if fault == "platform":
        platform["architecture"] = "arm64"
    manifest["platform"] = platform
    index = encode(
        dict(schemaVersion=2, manifests=[manifest] * (2 if fault == "multiple" else 1))
    )
    if fault == "duplicate_key":
        index = b'{"schemaVersion":2,' + index[1:]
    files.append(("index.json", index))
    if fault == "duplicate":
        files.append(files[-1])
    if fault == "extra":
        blob("layer.v1.tar", b"unused")
    if fault == "wrong_blob":
        files[1] = (files[1][0], layer("bad"))
    if fault == "unsafe":
        files.append(("../file", b"x"))
    with tarfile.open(path, "w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in files:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            if fault == "link" and name == "index.json":
                member.type = tarfile.SYMTYPE
            tar.addfile(member, io.BytesIO(data))
    if fault == "suffix":
        with path.open("ab") as stream:
            stream.write(b"X" * 512)
    return dict(
        archive_bytes=path.stat().st_size,
        archive_sha256=sha256(path.read_bytes()).hexdigest(),
        manifest_sha256=manifest["digest"][7:],
        config_sha256=config["digest"][7:],
    )


class Image(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private-image.tar"

    def test_transfer(self):
        pins = fixture(self.path)
        self.assertEqual(
            audit.verify(self.path, pins), dict(pins, platform="linux/amd64", layers=2)
        )
        for key in pins:
            changed = 1 if key == "archive_bytes" else "0" * 64
            with self.subTest(pin=key), self.assertRaises(ValueError):
                audit.verify(self.path, pins | {key: changed})
        # Same OCI documents, same length, different tar envelope.
        with self.path.open("r+b") as stream:
            first = tarfile.TarInfo.frombuf(stream.read(512), "ascii", "strict")
            first.mtime += 1
            stream.seek(0)
            stream.write(first.tobuf(format=tarfile.USTAR_FORMAT))
        with self.assertRaises(ValueError):
            audit.verify(self.path, pins)

    def test_bad_image_even_with_matching_pins(self):
        for fault in (
            "order",
            "repeat",
            "compressed",
            "size",
            "platform",
            "multiple",
            "duplicate_key",
            "duplicate",
            "extra",
            "wrong_blob",
            "unsafe",
            "link",
            "suffix",
        ):
            with self.subTest(fault=fault):
                pins = fixture(self.path, fault)
                with self.assertRaises(ValueError):
                    audit.verify(self.path, pins)

    def test_cli(self):
        pins = fixture(self.path)
        reference = self.path.with_suffix(".json")

        def run():
            return subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    audit.__file__,
                    self.path,
                    reference,
                ],
                cwd=self.path.parent,
                capture_output=True,
                timeout=10,
            )

        reference.write_bytes(encode(pins))
        result = run()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(result.stdout), dict(pins, platform="linux/amd64", layers=2)
        )
        self.assertFalse(result.stderr)
        reference.write_bytes(b'{"archive_bytes":0,' + encode(pins)[1:])
        result = run()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)
        self.assertNotIn(b"private", result.stderr)
        self.assertEqual(set(self.path.parent.iterdir()), {self.path, reference})
