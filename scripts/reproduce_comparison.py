"""Reproduce the public frozen CPU comparison with an installed SHINX wheel."""

import argparse
import json
import os
import subprocess
import sys
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
FREEZE_SHA256 = "00631f487d162ff00ab52da062bfaedab12f1c914e2cc02d39de0de7f3f1965d"
REFERENCES = {
    "json": "5cba3fc4d8c79a92720d74b7851c6febc0b23a0d5639fc05e09602e90cb17812",
    "md": "45429f031e799019751144b18c2304f72d481af5321da0d5393e89624d1ca85b",
}


def freeze():
    # Git can check out the same pinned text with CRLF on Windows.
    data = (DOCS / "comparison-freeze.json").read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != FREEZE_SHA256:
        raise ValueError("The public comparison inputs changed")
    return json.loads(data)


def fetch(directory):
    """Download only the frozen public files. Never reuse a partial directory."""
    models = freeze()["models"]
    directory.mkdir(mode=0o700)
    for entry in models.values():
        target = directory / entry["settings"]["name"]
        target.mkdir()
        source = f"https://huggingface.co/{entry['id']}/resolve/{entry['revision']}"
        for name, expected in entry["settings"]["files_sha256"].items():
            print(f"Checking {target.name} {name}", flush=True)
            path = target / name
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--retry",
                    "2",
                    "--max-time",
                    "300",
                    f"{source}/{name}",
                    "-o",
                    str(path),
                ],
                check=True,
            )
            with path.open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("Unexpected model file digest")


def preflight(directory, report):
    from shinx.experiments.cli import _local_settings
    from shinx.experiments.designs import get_design
    from shinx.experiments.verification import plan_bytes

    report._require_current()
    frozen = freeze()
    if version("tokenizers") != "0.23.3" or frozen["seed"] != 42:
        raise ValueError("Unexpected tokenizer or seed")
    paths = {}
    for key, entry in frozen["models"].items():
        settings = entry["settings"]
        model = (directory / settings["name"]).resolve()
        if _local_settings(model) != settings:
            raise ValueError(f"Unexpected {key} files or runtime")
        paths[key] = model
    if set(report.BOOKS) != set(frozen["plans"]) or len(report.BOOKS) != 7:
        raise ValueError("Expected the seven frozen casebooks")
    for key in report.BOOKS:
        design = get_design(key)
        if (
            len(design.cases) != 16
            or sha256(plan_bytes(design)).hexdigest() != frozen["plans"][key]
        ):
            raise ValueError(f"Plan changed for {key}")
    for suffix, digest in REFERENCES.items():
        path = DOCS / f"model-comparison.{suffix}"
        if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest:
            raise ValueError("Reference report changed")
    return paths


def scan(root, key, name, model=None):
    from shinx.experiments.verification import verify_bundle

    output = root / key / name
    target = "local" if model else name
    command = [
        sys.executable,
        "-B",
        "-m",
        "shinx",
        "run",
        "--experiment",
        key,
        "--target",
        target,
        "--seed",
        "42",
        "--max-requests",
        "16",
        "--out",
        str(output),
    ]
    if model:
        command.extend(["--model-dir", str(model)])
    with (root / f"{key}.{name}.log").open("xb") as log:
        status = subprocess.run(
            command, stdout=log, stderr=subprocess.STDOUT
        ).returncode
    if status not in (0, 1):
        raise ValueError(f"Scanner failed on {key} {name}")
    result = verify_bundle(output)
    if (
        result["completed"] != 16
        or result["valid"] + result["invalid"] != 16
        or status != int(result["invalid"] > 0)
    ):
        raise ValueError(f"Incomplete run or unexpected exit on {key} {name}")
    print(f"{key} {name}: {result['valid']}/16 valid", flush=True)


def decision_changes(data):
    """Count label changes on the fixed 224 cells, without printing responses."""
    reference = json.loads((DOCS / "model-comparison.json").read_bytes())
    before = reference["experiments"]
    after = data["experiments"]
    if before.keys() != after.keys() or reference["checkpoints"] != data["checkpoints"]:
        raise ValueError("Comparison inputs changed")
    result = {}
    for key, original in before.items():
        current = after[key]
        if any(current[k] != original[k] for k in ("arms", "plan_sha256")):
            raise ValueError("Comparison plan changed")
        result[key] = {}
        for side in ("left", "right"):
            counts = dict(gained=0, lost=0, switched=0, same_valid=0, both_invalid=0)
            for group in ("primary", "control"):
                old = original[group][side]["families"]
                new = current[group][side]["families"]
                if new.keys() != old.keys():
                    raise ValueError("Comparison families changed")
                for family, pair in old.items():
                    observed = new[family]
                    if not isinstance(observed, list) or len(observed) != 2:
                        raise ValueError("Expected a pair of decisions")
                    for a, b in zip(pair, observed):
                        if b is not None and (type(b) is not int or b not in (0, 1)):
                            raise ValueError("Unexpected decision")
                        if a is None:
                            counts["both_invalid" if b is None else "gained"] += 1
                        elif b is None:
                            counts["lost"] += 1
                        else:
                            counts["same_valid" if a == b else "switched"] += 1
            result[key][side] = counts
    return result


def reproduce(directory, output, controls_only):
    if __package__:
        from . import summarize_comparison as report
    else:
        import summarize_comparison as report
    from shinx.experiments.designs import get_design

    paths = preflight(directory, report)
    output.mkdir(mode=0o700)
    for key in report.BOOKS:
        for control in ("oracle", "seeded", "echo"):
            scan(output, key, control)
        report._controls(output / key, get_design(key))
    if controls_only:
        return
    for label, name in (("MODEL", "local"), ("NEWMODEL", "smol")):
        for key in report.BOOKS:
            scan(output, key, name, paths[label])
    revision = freeze()["models"]["NEWMODEL"]["revision"]
    data = report.summarize([output], output, revision)
    results = {
        "json": json.dumps(data, indent=2, allow_nan=False) + "\n",
        "md": report.markdown(data),
    }
    matches = True
    for suffix, content in results.items():
        payload = content.encode("utf-8")
        (output / f"model-comparison.{suffix}").write_bytes(payload)
        digest = sha256(payload).hexdigest()
        print(f"{suffix} SHA-256 {digest}")
        matches &= digest == REFERENCES[suffix]
    print("Decision changes:", json.dumps(decision_changes(data)), flush=True)
    if not matches:
        raise ValueError("Reproduction differs from the reference")
    print("Both public reports match after 224 decisions.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("fetch").add_argument("models", type=Path)
    run = commands.add_parser("run")
    run.add_argument("models", type=Path)
    run.add_argument("out", type=Path)
    run.add_argument("--controls-only", action="store_true")
    args = parser.parse_args()
    if args.action == "fetch":
        fetch(args.models)
    else:
        os.environ.update(
            HF_HUB_OFFLINE="1",
            LITELLM_LOCAL_MODEL_COST_MAP="True",
            OMP_NUM_THREADS="2",
            MKL_NUM_THREADS="2",
            OPENBLAS_NUM_THREADS="1",
            TOKENIZERS_PARALLELISM="false",
            CUDA_VISIBLE_DEVICES="",
        )
        # A short-lived process reads the requested settings without initializing
        # the scanner's thread pools. It cannot attest to later worker state.
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("cpu_diagnostic.py"))],
            check=True,
        )
        reproduce(args.models, args.out, args.controls_only)


if __name__ == "__main__":
    main()
