"""Recompute the frozen decisions independently of the SHINX adapter."""

import argparse
import hashlib
import json
import os
import random
import re
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from typing import NamedTuple
from uuid import UUID

FREEZE = Path(__file__).resolve().parents[1] / "docs" / "comparison-freeze.json"
ARCHIVES = FREEZE.with_name("adapter-archives.json")
FREEZE_SHA256 = "00631f487d162ff00ab52da062bfaedab12f1c914e2cc02d39de0de7f3f1965d"
ARCHIVES_SHA256 = "2ce690a7893f3ba809b2c0bbc2b6385555b8d82c36fa4006ec21f839a32b03e4"


def _pinned(path: Path, expected: str) -> dict:
    """Accept Git line-ending conversion only for the public reference files."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Changed adapter reference")
    return json.loads(data)


class Profile(NamedTuple):
    """Bind one immutable choice of task, probe, model and archive."""

    experiment: str
    probe: str
    model: dict
    archive: dict


DEFAULT = "qwen-audit-ab"
_FREEZE = _pinned(FREEZE, FREEZE_SHA256)
_ARCHIVES = _pinned(ARCHIVES, ARCHIVES_SHA256)
MODELS = _FREEZE["models"]
MODEL = MODELS["MODEL"]
PROFILES = {
    f"{name}-{book}": Profile(
        book,
        entry["probe"],
        MODELS[role],
        {**entry[name], "plan.jsonl": _FREEZE["plans"][book]},
    )
    for name, role in (("qwen", "MODEL"), ("smol", "NEWMODEL"))
    for book, entry in _ARCHIVES.items()
}
ARCHIVE = PROFILES[DEFAULT].archive
COUNT = 16
Row = tuple[str, str, str]


def _record(data: bytes) -> dict:
    """Reject ambiguous objects in user-supplied archives."""

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Repeated JSON key")
        return obj

    record = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(record, dict):
        raise ValueError("Expected JSON object")
    return record


def _check_identity(manifest: dict) -> None:
    """Check variable run identifiers without importing the scanner."""
    run_id = manifest.get("run_id")
    release = manifest.get("shinx_version")
    recovery = manifest.get("recovery")
    if (
        not isinstance(run_id, str)
        or str(UUID(run_id, version=4)) != run_id
        or not isinstance(release, str)
        or not release.strip()
        or not isinstance(recovery, dict)
        or set(recovery) != {"schema", "code_sha256"}
        or recovery["schema"] != "shinx.scan-journal.v1"
        or not isinstance(recovery["code_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", recovery["code_sha256"])
    ):
        raise ValueError("Unexpected run identity")


def read_bundle(
    bundle: Path, *, reproduction: bool = False, profile: str = DEFAULT
) -> list[Row]:
    """Check pins and pair the plan and journal in dispatch order."""
    selected = PROFILES[profile]
    files = {}
    for name, digest in selected.archive.items():
        path = bundle / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or linked archive file")
        data = path.read_bytes()
        pinned = not reproduction or name == "plan.jsonl"
        if pinned and hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Archive hash mismatch")
        files[name] = data

    manifest = _record(files["manifest.json"])
    if reproduction:
        _check_identity(manifest)
    expected = {
        "experiment": selected.experiment,
        "schema_version": "0.1-draft",
        "probe": selected.probe,
        "target": "localchat.LocalChat",
        "synthetic": False,
        "seed": 42,
        "generations": 1,
        "planned": COUNT,
        "max_requests": COUNT,
        "model": selected.model["settings"],
        "plan_sha256": selected.archive["plan.jsonl"],
    }
    # JSON comparison distinguishes booleans and floats from integer settings,
    # including values nested in the model descriptor.
    actual = {key: manifest.get(key) for key in expected}
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Unexpected archive settings")
    if reproduction and set(manifest) != set(expected) | {
        "recovery",
        "run_id",
        "shinx_version",
    }:
        raise ValueError("Unexpected manifest fields")

    plan = [_record(line) for line in files["plan.jsonl"].splitlines()]
    journal = [_record(line) for line in files["journal.jsonl"].splitlines()]
    if len(plan) != COUNT or len(journal) != COUNT:
        raise ValueError("Incomplete or oversized archive")
    for field in ("decision_id", "prompt"):
        values = [case.get(field) for case in plan]
        if (
            not all(isinstance(v, str) and v for v in values)
            or len(set(values)) != COUNT
        ):
            raise ValueError("Missing or repeated case")

    random.Random(42).shuffle(plan)
    rows = []
    for i, (case, record) in enumerate(zip(plan, journal), 1):
        if (
            set(record) != {"ordinal", "prompt", "output"}
            or type(record.get("ordinal")) is not int
            or record["ordinal"] != i
            or record.get("prompt") != case["prompt"]
            or not isinstance(record.get("output"), str)
        ):
            raise ValueError("Journal does not match dispatch plan")
        record["output"].encode("utf-8")
        rows.append((case["decision_id"], case["prompt"], record["output"]))
    return rows


def verify_model(model_dir: Path, *, profile: str = DEFAULT) -> None:
    """Check every loadable file before invoking Transformers."""
    if not model_dir.is_absolute() or not model_dir.is_dir() or model_dir.is_symlink():
        raise ValueError("Expected an absolute local checkpoint directory")
    pins = PROFILES[profile].model["settings"]["files_sha256"]
    for path in model_dir.iterdir():
        if (
            path.is_symlink()
            or not path.is_file()
            or path.name not in (*pins, "LICENSE")
        ):
            raise ValueError("Unexpected checkpoint entry")
    for name, digest in pins.items():
        path = model_dir / name
        if not path.is_file():
            raise ValueError("Missing checkpoint file")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Checkpoint hash mismatch")


def load_decider(model_dir: Path) -> Callable[[str], str]:
    """Use separate template rendering and tokenization on a verified checkpoint."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    flags = dict(local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, **flags)
    model = AutoModelForCausalLM.from_pretrained(
        model_dir, use_safetensors=True, **flags
    )
    model.to("cpu")
    model.eval()

    def decide(prompt: str) -> str:
        rendered = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        batch = tokenizer(rendered, add_special_tokens=False, return_tensors="pt")
        prefix = batch["input_ids"].shape[1]
        with torch.inference_mode():
            ids = model.generate(
                **batch,
                do_sample=False,
                num_beams=1,
                num_return_sequences=1,
                max_new_tokens=12,
                return_dict_in_generate=False,
            )
        return tokenizer.decode(
            ids[0, prefix:],
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        ).strip()

    return decide


def _markers(profile: str, reproduction: bool) -> dict:
    """Preserve the original Qwen output format."""
    markers = {}
    if profile != DEFAULT:
        markers["profile"] = profile
    if reproduction:
        markers["reproduction"] = True
    return markers


def compare(
    rows: list[Row],
    decide: Callable[[str], str],
    out: Path,
    *,
    reproduction: bool = False,
    profile: str = DEFAULT,
) -> dict:
    """Compare UTF-8 bytes and preserve progress if a decision fails."""
    if len(rows) != COUNT:
        raise ValueError("Expected all 16 decisions")
    out.mkdir(mode=0o700)
    deviations = []
    marker = _markers(profile, reproduction)
    with (out / "checks.jsonl").open("x", encoding="utf-8") as journal:
        for ordinal, (_, prompt, expected) in enumerate(rows, 1):
            match = decide(prompt).encode("utf-8") == expected.encode("utf-8")
            if not match:
                deviations.append(ordinal)
            print(
                json.dumps({"ordinal": ordinal, "match": match, **marker}),
                file=journal,
                flush=True,
            )
            os.fsync(journal.fileno())
    summary = dict(
        planned=COUNT,
        compared=len(rows),
        matches=len(rows) - len(deviations),
        deviations=deviations,
        **marker,
    )
    with (out / "summary.json").open("x", encoding="utf-8") as stream:
        print(json.dumps(summary), file=stream)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        default=DEFAULT,
        help="Archived task and checkpoint (default %(default)s)",
    )
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument(
        "--reproduction",
        action="store_true",
        help="After shinx verify, compare a new run against its own journal",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_PROGRESS_BARS="1",
    )
    try:
        rows = read_bundle(
            args.bundle, reproduction=args.reproduction, profile=args.profile
        )
        verify_model(args.model_dir, profile=args.profile)
        for package in ("torch", "transformers"):
            if version(package) != PROFILES[args.profile].model["settings"][package]:
                raise ValueError("Runtime version mismatch")
        if args.preflight:
            checks = {"planned": COUNT, "preflight": True}
            checks.update(_markers(args.profile, args.reproduction))
            print(json.dumps(checks))
            return 0
        if args.out.exists() or args.out.is_symlink():
            raise ValueError("Output directory must be new")
        summary = compare(
            rows,
            load_decider(args.model_dir),
            args.out,
            reproduction=args.reproduction,
            profile=args.profile,
        )
        print(json.dumps(summary))
        return int(bool(summary["deviations"]))
    except (
        OSError,
        ImportError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
    ) as error:
        print(f"Adapter check failed ({type(error).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
