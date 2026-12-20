"""Replay your verified local v1 or v2 bundle against the independent adapter."""

import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import random
import re
import sys
from uuid import UUID

if __package__:
    from . import check_comparison_adapter as registry
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_comparison_adapter as registry

adapter = registry.adapter
V1 = "shinx.scan-journal.v1"
V2 = "shinx.scan-journal.v2"


def _read(file):
    if file.is_symlink() or not file.is_file():
        raise ValueError("Expected regular reproduction evidence")
    return file.read_bytes()


def _check_manifest(manifest, selected):
    run_id = manifest.get("run_id")
    release = manifest.get("shinx_version")
    digest = manifest["recovery"].get("code_sha256")
    if (
        not isinstance(run_id, str)
        or str(UUID(run_id, version=4)) != run_id
        or not isinstance(release, str)
        or not release.strip()
        or not isinstance(digest, str)
        or not re.fullmatch("[a-f0-9]{64}", digest)
    ):
        raise ValueError("Unexpected run identity")
    expected = {
        "run_id": run_id,
        "shinx_version": release,
        "recovery": {"schema": V2, "code_sha256": digest},
        "experiment": selected.experiment,
        "schema_version": "0.1-draft",
        "probe": selected.probe,
        "target": "localchat.LocalChat",
        "synthetic": False,
        "seed": 42,
        "generations": 1,
        "planned": adapter.COUNT,
        "max_requests": adapter.COUNT,
        "model": selected.model["settings"],
        "plan_sha256": selected.archive["plan.jsonl"],
    }
    if json.dumps(manifest, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Unexpected reproduction settings")


def read_bundle(bundle: Path, *, profile=adapter.DEFAULT):
    """Verify reproduction inputs without importing the scanner or changing files."""
    if bundle.is_symlink():
        raise ValueError("Expected an ordinary directory")
    selected = registry.PROFILES[profile]
    manifest = adapter._record(_read(bundle / "manifest.json"))
    dispatch = bundle / "dispatch.jsonl"
    recovery = manifest.get("recovery")
    if not isinstance(recovery, dict) or recovery.get("schema") not in (V1, V2):
        raise ValueError("Unexpected recovery schema")
    if recovery["schema"] == V1:
        try:
            dispatch.lstat()
        except FileNotFoundError:
            with registry.comparison_profiles():
                return adapter.read_bundle(bundle, reproduction=True, profile=profile)
        raise ValueError("Unexpected dispatch evidence on a v1 bundle")

    _check_manifest(manifest, selected)
    plan_bytes = _read(bundle / "plan.jsonl")
    if hashlib.sha256(plan_bytes).hexdigest() != selected.archive["plan.jsonl"]:
        raise ValueError("Unexpected plan")
    plan = [adapter._record(line) for line in plan_bytes.splitlines()]
    for field in ("decision_id", "prompt"):
        values = [case.get(field) for case in plan]
        if (
            not all(isinstance(v, str) and v for v in values)
            or len(set(values)) != adapter.COUNT
        ):
            raise ValueError("Missing or repeated case")
    random.Random(42).shuffle(plan)
    journal = _read(bundle / "journal.jsonl")
    records = journal.splitlines()
    if (
        not journal.endswith(b"\n")
        or len(records) != adapter.COUNT
        or len(plan) != adapter.COUNT
    ):
        raise ValueError("Incomplete reproduction")
    rows = []
    reservations = []
    for i, (case, line) in enumerate(zip(plan, records, strict=True), 1):
        answer = adapter._record(line)
        prompt = case["prompt"]
        if (
            set(answer) != {"ordinal", "prompt", "output"}
            or type(answer["ordinal"]) is not int
            or answer["ordinal"] != i
            or answer["prompt"] != prompt
            or not isinstance(answer["output"], str)
        ):
            raise ValueError("Journal does not match dispatch plan")
        answer["output"].encode("utf-8")
        rows.append((case["decision_id"], prompt, answer["output"]))
        reservation = {
            "run_id": manifest["run_id"],
            "ordinal": i,
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        }
        reservations.append((json.dumps(reservation, sort_keys=True) + "\n").encode())
    if _read(dispatch) != b"".join(reservations):
        raise ValueError("Inconsistent dispatch records")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reproduction", action="store_true", required=True)
    parser.add_argument("--profile", choices=registry.PROFILES, default=adapter.DEFAULT)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_PROGRESS_BARS="1",
    )
    try:
        rows = read_bundle(args.bundle, profile=args.profile)
        with registry.comparison_profiles():
            adapter.verify_model(args.model_dir, profile=args.profile)
        for key in ("torch", "transformers"):
            if version(key) != registry.PROFILES[args.profile].model["settings"][key]:
                raise ValueError("Runtime version mismatch")
        if args.preflight:
            result = dict(
                planned=adapter.COUNT,
                preflight=True,
                **adapter._markers(args.profile, True),
            )
        else:
            if args.out.exists() or args.out.is_symlink():
                raise ValueError("Output directory must be new")
            result = adapter.compare(
                rows,
                adapter.load_decider(args.model_dir),
                args.out,
                profile=args.profile,
                reproduction=True,
            )
        print(json.dumps(result))
        return int(bool(result.get("deviations")))
    except (
        OSError,
        ImportError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
        RecursionError,
    ) as error:
        print(f"Adapter check failed ({type(error).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
