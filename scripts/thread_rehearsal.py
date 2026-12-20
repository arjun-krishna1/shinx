"""Rehearse one CPU comparison block using only the 21 scripted controls."""

import argparse
from hashlib import file_digest, sha256
from importlib.metadata import version
from importlib.util import find_spec
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile

if __package__:
    from . import reproduce_comparison as original
    from .thread_comparison import SCHEDULE
else:
    # Safe-path mode omits sibling scripts, even for a direct script invocation.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import reproduce_comparison as original
    from thread_comparison import SCHEDULE

WHEEL = "4506d19e930d5d9aea2a463adf92eac82eb64bef6dd21be8ef778d84ff352b5a"


def _check_install(wheel, package):
    """Check package contents including files outside the distribution record."""
    with wheel.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != WHEEL:
            raise ValueError("Expected the original comparison wheel")
        with ZipFile(stream) as archive:
            expected = {n for n in archive.namelist() if n.startswith("shinx/")}
            actual = {
                p.relative_to(package.parent).as_posix()
                for p in package.rglob("*")
                if p.is_file() and "__pycache__" not in p.relative_to(package).parts
            }
            if actual != expected or any(
                (package.parent / name).read_bytes() != archive.read(name)
                for name in expected
            ):
                raise ValueError("Installed SHINX differs from the frozen wheel")
    return len(expected)


def _settings(host, block):
    threads = str(SCHEDULE[host][block - 1])
    return {
        "OMP_NUM_THREADS": threads,
        "MKL_NUM_THREADS": threads,
        "OPENBLAS_NUM_THREADS": "1",
        "MALLOC_ARENA_MAX": "2",
        "TOKENIZERS_PARALLELISM": "false",
        "HF_HUB_OFFLINE": "1",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        "CUDA_VISIBLE_DEVICES": "",
    }


def _inputs(model, books):
    from shinx.experiments.cli import _local_settings
    from shinx.experiments.designs import get_design
    from shinx.experiments.verification import plan_bytes

    frozen = original.freeze()
    if version("tokenizers") != "0.23.3" or frozen["seed"] != 42:
        raise ValueError("Unexpected tokenizer or seed")
    expected = frozen["models"]["MODEL"]["settings"]
    if _local_settings(model) != expected:
        raise ValueError("Unexpected Qwen files or runtime")
    if len(books) != 7 or set(books) != set(frozen["plans"]):
        raise ValueError("Expected the seven frozen casebooks")
    for key in books:
        design = get_design(key)
        if (
            len(design.cases) != 16
            or sha256(plan_bytes(design)).hexdigest() != frozen["plans"][key]
        ):
            raise ValueError("Unexpected casebook plan")
    return {key: get_design(key) for key in books}


def _frozen_control(bundle):
    """The pinned wheel predates verified scans. Only read our own fresh controls."""
    from shinx.experiments.verification import load_json, verify_bundle

    data = verify_bundle(bundle)
    return data, load_json(bundle / "manifest.json")["target"]


def _controls(output, designs, check):
    for key, design in designs.items():
        for target in ("oracle", "seeded", "echo"):
            original.scan(output, key, target)
        check(output / key, design, _frozen_control)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=tuple(SCHEDULE))
    parser.add_argument("block", type=int, choices=range(1, 5))
    parser.add_argument("wheel", type=Path)
    parser.add_argument("model", type=Path, help="Frozen Qwen checkpoint directory")
    parser.add_argument("output", type=Path, help="New private directory")
    args = parser.parse_args(argv)
    root = args.output.absolute()
    settings = _settings(args.host, args.block)
    try:
        root.mkdir(mode=0o700)
        # -B suppresses bytecode writes but still reads stale installed caches.
        sys.pycache_prefix = str(root / "bytecode")
        os.environ.update(settings)
        os.environ.update(
            # A child invoked with -m must not import a checkout in the current directory.
            PYTHONSAFEPATH="1",
            PYTHONPYCACHEPREFIX=sys.pycache_prefix,
            PYTHONDONTWRITEBYTECODE="1",
            SHINX_LOG_FILE=str(root / "scanner.log"),
            XDG_CACHE_HOME=str(root / "cache"),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_DATA_HOME=str(root / "data"),
        )
        spec = find_spec("shinx")
        if spec is None or not spec.origin:
            raise ValueError("Missing SHINX installation")
        files = _check_install(args.wheel, Path(spec.origin).parent)
        if __package__:
            from . import summarize_comparison as report
        else:
            import summarize_comparison as report

        designs = _inputs(args.model, report.BOOKS)
        _controls(root, designs, report._controls)
        receipt = {
            "schema": "shinx.thread-rehearsal.v1",
            "host_slot": args.host,
            "block": args.block,
            "requested_environment": settings,
            "package_files": files,
            "scripted_decisions": sum(len(d.cases) * 3 for d in designs.values()),
            "model_decisions": 0,
        }
        with (root / "rehearsal.json").open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except FileExistsError:
        parser.error("Use a new private output directory")
    except (OSError, ValueError, ImportError):
        parser.error("Input or control check failed. Keep the incomplete rehearsal.")


if __name__ == "__main__":
    main()
