"""Check local diagnostic evidence without loading SHINX configuration or a model."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shinx"))

from experiments import sessions
from experiments.journal import _lock, _read
from experiments.verification import bundle_file, load_json


class _NeedReply(Exception):
    """The protocol would have to issue another request."""


def _reconstruct(run, seed, rows):
    saved = iter(rows)

    def decide(prompt):
        row = next(saved, None)
        if row is None:
            raise _NeedReply
        if row["prompt"] != prompt:
            raise ValueError("unexpected prompt")
        return row["output"]

    try:
        result = run(decide, seed)
    except _NeedReply:
        return None
    if next(saved, None) is not None:
        raise ValueError("trailing records")
    return result


def _protocol(root):
    manifest = load_json(bundle_file(root, "manifest.json"))
    if manifest.get("target") != "local":
        raise ValueError("local diagnostics only")
    kind, seed = manifest["study"], manifest["seed"]
    module, run, maximum = sessions.STUDIES[kind]
    if type(seed) is not int:
        raise ValueError("invalid seed")
    # Compare with the diagnostic's actual resume schema, using declared metadata.
    expected = {
        "study": kind,
        "seed": seed,
        "target": "local",
        "synthetic": False,
        "shinx_version": manifest["shinx_version"],
        "model": manifest["model"],
        "max_requests": maximum,
    }
    return sessions._check_manifest(root, expected), module, run, maximum


def _present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def status(root):
    reason = "Check for a regular journal.jsonl. Preserve incomplete evidence."
    try:
        with bundle_file(root, "journal.jsonl").open("rb") as stream:
            reason = (
                "Could not lock the journal. Pause writers and check local locking."
            )
            _lock(stream)
            stream.seek(0)
            reason = (
                "Check the local diagnostic manifest and original protocol version."
            )
            manifest, module, run, maximum = _protocol(root)
            reason = "Journal damaged or exceeds the request limit. Preserve it."
            rows = _read(stream)
            if len(rows) > maximum:
                raise ValueError("too many requests")
            reason = "Dispatch evidence missing or inconsistent. Count possible calls and do not retry."
            sessions._check_reservations(root, manifest, rows)
            reason = "Journal differs from the protocol. Keep the original evidence."
            result = _reconstruct(run, manifest["seed"], rows)
            reason = "Incomplete or inconsistent exports. Preserve the directory."
            transcript = _present(root / "transcript.json")
            aggregate = _present(root / "aggregate.json")
            if aggregate and not transcript:
                raise ValueError("missing transcript")
            if transcript:
                sessions._require_same(
                    load_json(bundle_file(root, "transcript.json")),
                    result,
                    "Transcript",
                )
            if result is None:
                if len(rows) == maximum:
                    raise ValueError("request cap")
                if "dispatch_schema" not in manifest:
                    return (
                        "legacy-uncertain",
                        "No dispatch history. Check independent call records before considering resume.",
                    )
                return (
                    "prefix",
                    "Verify the original settings and budget before resuming.",
                )
            public = sessions._aggregate(module.replay(result))
            if aggregate:
                sessions._require_same(
                    load_json(bundle_file(root, "aggregate.json")), public, "Aggregate"
                )
                return "finished", "Use the corresponding replay command."
            return (
                "export-only",
                "Resume with the original settings to finish export without new requests.",
            )
    except (ValueError, OSError, KeyError, TypeError, RecursionError, OverflowError):
        return "blocked", reason


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    state, action = status(parser.parse_args().directory)
    print(json.dumps({"status": state, "action": action}))
    sys.exit(2 if state == "blocked" else int(state == "legacy-uncertain"))
