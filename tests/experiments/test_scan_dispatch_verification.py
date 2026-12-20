"""Offline checks for scanner reservations, including mixed-version comparisons."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from test_compare_controls import _scan
from test_verification import bundle, journal_bundle, write

from shinx.experiments import verification
from shinx.experiments.comparison import compare_models
from shinx.experiments.designs import get_design
from shinx.experiments.mapping import compare_audits
from shinx.experiments.verification import load_json, verify_bundle, verify_scan_journal


def _upgrade(root):
    manifest = load_json(root / "manifest.json")
    manifest["recovery"]["schema"] = "shinx.scan-journal.v2"
    write(root / "manifest.json", manifest)
    # Independent wire fixture. Hash journal prompts in presentation order,
    # including null answers, even when the raw scanner rows arrive reversed.
    path = root / "dispatch.jsonl"
    with path.open("wb") as stream:
        for line in (root / "journal.jsonl").read_bytes().splitlines():
            row = json.loads(line)
            dispatch = {
                "ordinal": row["ordinal"],
                "prompt_sha256": sha256(row["prompt"].encode("utf-8")).hexdigest(),
                "run_id": manifest["run_id"],
            }
            stream.write((json.dumps(dispatch, sort_keys=True) + "\n").encode())
    return path


def _before_export(root):
    verify_scan_journal(
        root,
        get_design("stop"),
        load_json(root / "manifest.json"),
        load_json(root / "summary.json"),
    )


def test_local_scan_upgrade_and_portable_verification(tmp_path):
    journal_bundle(tmp_path, local=True)
    original = verify_bundle(tmp_path)
    path = _upgrade(tmp_path)
    saved = path.read_bytes()
    _before_export(tmp_path)
    assert verify_bundle(tmp_path) == original
    assert original["invalid"] == 1
    code = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from experiments.verification import verify_bundle
print(json.dumps(verify_bundle(Path(sys.argv[2]))))
"""
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            code,
            str(Path(verification.__file__).parents[1]),
            str(tmp_path),
        ],
        capture_output=True,
        check=True,
    )
    assert json.loads(result.stdout) == original
    assert path.read_bytes() == saved


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "directory",
        "symlink",
        "short",
        "extra",
        "reorder",
        "torn",
        "ordinal",
        "digest",
        "encoding",
    ],
)
def test_invalid_dispatch(tmp_path, change):
    journal_bundle(tmp_path, local=True)
    path = _upgrade(tmp_path)
    verify_bundle(tmp_path)
    rows = path.read_bytes().splitlines(keepends=True)
    if change in {"missing", "directory", "symlink"}:
        saved = path.rename(tmp_path / "saved")
        if change == "directory":
            path.mkdir()
        elif change == "symlink":
            try:
                path.symlink_to(saved)
            except OSError:
                pytest.skip("Symlinks unavailable")
    else:
        if change == "short":
            rows.pop()
        elif change == "extra":
            rows.append(rows[-1])
        elif change == "reorder":
            rows.reverse()
        elif change == "torn":
            rows[-1] = rows[-1][:-1]
        elif change == "ordinal":
            rows[0] = rows[0].replace(b'"ordinal": 1,', b'"ordinal": true,')
        elif change == "digest":
            rows[0] = rows[0].replace(
                json.loads(rows[0])["prompt_sha256"].encode(), b"0" * 64
            )
        else:
            rows[0] = b" " + rows[0]
        path.write_bytes(b"".join(rows))
    for check in (verify_bundle, _before_export):
        with pytest.raises(ValueError):
            check(tmp_path)


@pytest.mark.parametrize("kind", ["legacy", "v1", "control", "v2-control"])
def test_orphan_or_unsupported_dispatch(tmp_path, kind):
    if kind == "legacy":
        bundle(tmp_path, local=True)
    else:
        journal_bundle(tmp_path, local=kind == "v1")
    verify_bundle(tmp_path)
    if kind == "v2-control":
        _upgrade(tmp_path)
    else:
        (tmp_path / "dispatch.jsonl").touch()
    with pytest.raises(ValueError):
        verify_bundle(tmp_path)


@pytest.mark.parametrize("compare", [compare_models, compare_audits])
def test_mixed_scanner_comparisons(tmp_path, compare):
    left, right = tmp_path / "a", tmp_path / "b"
    _scan(left, "audit-ab", "local")
    _scan(right, "audit-ba" if compare is compare_audits else "audit-ab", "local")
    if compare is compare_models:
        manifest = load_json(right / "manifest.json")
        manifest["model"]["files_sha256"]["model.safetensors"] = "b" * 64
        write(right / "manifest.json", manifest)
    expected = compare(left, right)
    first = _upgrade(left)
    assert compare(left, right) == expected
    second = _upgrade(right)
    assert compare(left, right) == expected
    # A second model uses the same prompts and order but a different run ID.
    second.write_bytes(first.read_bytes())
    with pytest.raises(ValueError):
        compare(left, right)


@pytest.mark.parametrize("field", [{"code_sha256": True}, {"extra": 1}])
def test_v2_strict_recovery(tmp_path, field):
    journal_bundle(tmp_path, local=True)
    _upgrade(tmp_path)
    verify_bundle(tmp_path)
    manifest = load_json(tmp_path / "manifest.json")
    manifest["recovery"].update(field)
    write(tmp_path / "manifest.json", manifest)
    with pytest.raises(ValueError):
        verify_bundle(tmp_path)


def test_dangling_orphan(tmp_path):
    journal_bundle(tmp_path, local=True)
    try:
        (tmp_path / "dispatch.jsonl").symlink_to("absent")
    except OSError:
        pytest.skip("Symlinks unavailable")
    with pytest.raises(ValueError):
        verify_bundle(tmp_path)
