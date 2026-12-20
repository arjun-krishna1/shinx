"""Check an independently pinned, single Linux amd64 OCI transfer. Never import it."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile

OCI = "application/vnd.oci.image."
BLOBS = "blobs/sha256/"
HEX = r"[0-9a-f]{64}"
LIMIT = 8 << 20


def require(ok):
    if not ok:
        raise ValueError("Invalid image transfer")


def _json(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs))
        return obj

    doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    require(type(doc) is dict)
    json.dumps(doc, allow_nan=False)
    return doc


def _open(path):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode))
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    stream = os.fdopen(os.open(path, flags), "rb")
    if not os.path.samestat(before, os.fstat(stream.fileno())):
        stream.close()
        raise ValueError("Changed file")
    return stream


def _inventory(stream, pins):
    """Read each byte once. Reject extensions before any tar name resolution."""
    digest = sha256()
    size = pins["archive_bytes"]
    require(size == os.fstat(stream.fileno()).st_size and size % 512 == 0)

    def read(n):
        data = stream.read(n)
        require(len(data) == n)
        digest.update(data)
        return data

    documents = dict.fromkeys(
        (
            "oci-layout",
            "index.json",
            BLOBS + pins["manifest_sha256"],
            BLOBS + pins["config_sha256"],
        )
    )
    blobs = {}
    while any(header := read(512)):
        require(header[257:265] == tarfile.POSIX_MAGIC and header[156:157] == b"0")
        require(re.fullmatch(rb"[0-7]{11}[ \x00]", header[124:136]))
        member = tarfile.TarInfo.frombuf(header, "ascii", "strict")
        name, length = member.name, member.size
        require(header[:100] == name.encode().ljust(100, b"\0"))
        require(not any(header[157:257] + header[345:]))
        require(0 < length <= size - stream.tell())
        if name in documents:
            require(documents[name] is None and length <= LIMIT)
            documents[name] = read(length)
            value = sha256(documents[name])
        else:
            require(re.fullmatch(BLOBS + HEX, name))
            value = sha256()
            remaining = length
            while remaining:
                chunk = read(min(remaining, 1 << 20))
                value.update(chunk)
                remaining -= len(chunk)
        if name.startswith(BLOBS):
            key = value.hexdigest()
            require(name == BLOBS + key and key not in blobs and len(blobs) < 1024)
            blobs[key] = length
        require(not any(read(-length % 512)))
    require(not any(read(512)))
    while stream.tell() < size:
        require(not any(read(min(size - stream.tell(), 1 << 20))))
    require(not stream.read(1) and digest.hexdigest() == pins["archive_sha256"])
    require(all(documents.values()))
    return {name: _json(raw) for name, raw in documents.items()}, blobs


def _fields(obj, keys):
    require(type(obj) is dict and obj.keys() <= keys | {"annotations"})
    annotations = obj.get("annotations", {})
    require(
        type(annotations) is dict and all(type(x) is str for x in annotations.values())
    )


def _check(path, pins):
    require(
        type(pins) is dict
        and pins.keys()
        == {"archive_bytes", "archive_sha256", "manifest_sha256", "config_sha256"}
    )
    require(type(pins["archive_bytes"]) is int)
    for key in ("archive_sha256", "manifest_sha256", "config_sha256"):
        require(re.fullmatch(HEX, pins[key]))
    with _open(path) as stream:
        docs, blobs = _inventory(stream, pins)

    def descriptor(item, kind, platform=False):
        keys = {"mediaType", "size", "digest"}
        if platform:
            keys.add("platform")
            require(item["platform"] == {"os": "linux", "architecture": "amd64"})
        _fields(item, keys)
        require(item["mediaType"] == OCI + kind)
        require(re.fullmatch("sha256:" + HEX, item["digest"]))
        key = item["digest"][7:]
        require(type(item["size"]) is int and item["size"] == blobs.pop(key))
        return key

    require(docs["oci-layout"] == {"imageLayoutVersion": "1.0.0"})
    index = docs["index.json"]
    manifest = docs[BLOBS + pins["manifest_sha256"]]
    for obj, kind, fields in (
        (index, "index.v1+json", {"manifests"}),
        (manifest, "manifest.v1+json", {"config", "layers"}),
    ):
        _fields(obj, fields | {"schemaVersion", "mediaType"})
        require(type(obj["schemaVersion"]) is int and obj["schemaVersion"] == 2)
        require(obj.get("mediaType", OCI + kind) == OCI + kind)
    require(type(index["manifests"]) is list)
    (entry,) = index["manifests"]
    require(descriptor(entry, "manifest.v1+json", True) == pins["manifest_sha256"])
    require(descriptor(manifest["config"], "config.v1+json") == pins["config_sha256"])
    config = docs[BLOBS + pins["config_sha256"]]
    require(
        config.keys()
        <= {"architecture", "os", "rootfs", "history", "created", "author", "config"}
    )
    require(config["os"] == "linux" and config["architecture"] == "amd64")
    layers = manifest["layers"]
    require(type(layers) is list and layers)
    ids = ["sha256:" + descriptor(layer, "layer.v1.tar") for layer in layers]
    require(not blobs and config["rootfs"] == {"type": "layers", "diff_ids": ids})
    return {**pins, "layers": len(ids), "platform": "linux/amd64"}


def verify(archive: Path, pins: dict) -> dict:
    """Use static trusted storage. Checks bytes and linkage, not host identity."""
    try:
        return _check(archive, pins)
    except Exception:
        raise ValueError("Cannot verify pinned Audit image") from None


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 3)
        with _open(Path(sys.argv[2])) as stream:
            raw = stream.read(4097)
            require(len(raw) <= 4096)
        result = verify(Path(sys.argv[1]), _json(raw))
    except Exception:
        sys.exit(
            "Cannot verify the Audit image transfer. Check the archive and trusted pins."
        )
    print(json.dumps(result, sort_keys=True))
