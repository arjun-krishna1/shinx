"""Exercise distribution checks with tiny in-memory release fixtures."""

import base64
import io
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
from hashlib import sha256
from pathlib import Path

import pytest

from scripts import check_distributions as checker

PREFIX = "shinx-1.0rc1"
INFO = f"{PREFIX}.dist-info"
MODULE = "shinx/__init__.py"
VIEWER = "shinx/analyze/ui/index.html"
TEMPLATE = (
    b"<script>const rows = typeof __SHINX_INSERT_HERE__ !== 'undefined'"
    b" ? __SHINX_INSERT_HERE__ : [];</script>"
)
METADATA = (
    b"Name: shinx\nVersion: 1.0rc1\nLicense-Expression: Apache-2.0\n"
    b"License-File: LICENSE\nLicense-File: NOTICE\n"
)


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "checkout"
    link = root / checker.LINK
    link.parent.mkdir(parents=True)
    link.with_name(checker.TARGET).write_bytes(b"calibration")
    try:
        link.symlink_to(checker.TARGET)
    except OSError:
        pytest.skip("A checkout with symlink support is required")
    (root / VIEWER).parent.mkdir(parents=True)
    (root / VIEWER).write_bytes(TEMPLATE)
    fixture = root / checker.FIXTURE
    fixture.parent.mkdir()
    shutil.copyfile(checker.ROOT / checker.FIXTURE, fixture)
    (root / MODULE).write_bytes(b"raise RuntimeError('never import')")
    for name in ("LICENSE", "NOTICE", "README.md"):
        (root / name).write_bytes(name.encode())
    (root / "pyproject.toml").write_bytes(
        b'[project]\nname="shinx"\nversion="1.0.pre1"\n'
    )
    return root


def _wheel(path, root, change, edit_record, symlink):
    files = {
        item.relative_to(root).as_posix(): item.read_bytes()
        for item in (root / "shinx").rglob("*")
        if item.is_file()
    }
    files.update(
        {
            f"{INFO}/licenses/LICENSE": b"LICENSE",
            f"{INFO}/licenses/NOTICE": b"NOTICE",
            f"{INFO}/entry_points.txt": b"[console_scripts]\nshinx=shinx.__main__:main\n",
            f"{INFO}/WHEEL": b"Wheel-Version: 1.0\n",
            f"{INFO}/METADATA": METADATA,
        }
    )
    rows = []
    if change:
        change(files)
    with zipfile.ZipFile(path, "w") as wheel:
        for name, data in files.items():
            member = zipfile.ZipInfo(name)
            if name == symlink:
                member.external_attr = (stat.S_IFLNK | 0o777) << 16
            wheel.writestr(member, data)
            digest = (
                base64.urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
            )
            rows.append(f"{name},sha256={digest},{len(data)}")
        rows.append(f"{INFO}/RECORD,,")
        if edit_record:
            edit_record(rows)
        wheel.writestr(f"{INFO}/RECORD", "\n".join(rows))


def _archives(
    root, *, wheel_change=None, record_change=None, symlink=None, tar_change=None
):
    wheel = root.parent / f"{PREFIX}-py3-none-any.whl"
    sdist = root.parent / f"{PREFIX}.tar.gz"
    _wheel(wheel, root, wheel_change, record_change, symlink)
    entries = [
        (f.relative_to(root).as_posix(), f.read_bytes())
        for f in root.rglob("*")
        if f.is_file()
    ]
    entries.append(("PKG-INFO", METADATA))
    if tar_change:
        tar_change(entries)
    with tarfile.open(sdist, "w:gz") as archive:
        for name, data in entries:
            member = tarfile.TarInfo(f"{PREFIX}/{name}")
            if name == checker.LINK or isinstance(data, str):
                member.type = tarfile.SYMTYPE
                member.linkname = data if isinstance(data, str) else checker.TARGET
                archive.addfile(member)
            else:
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    return wheel, sdist


def test_isolated_no_extraction(source):
    wheel, sdist = _archives(source)
    script = source / "scripts/check_distributions.py"
    script.parent.mkdir()
    shutil.copyfile(checker.__file__, script)
    before = set(source.parent.rglob("*"))
    proc = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(script), str(wheel), str(sdist)],
        cwd=source.parent,
        check=True,
        text=True,
        capture_output=True,
    )
    assert "5 package files" in proc.stdout, "Include the resolved calibration link"
    assert before == set(source.parent.rglob("*")), "Leave no extracted files"


@pytest.mark.parametrize(
    "change",
    [
        lambda files: files.update({MODULE: b"changed"}),
        lambda files: files.pop(MODULE),
        lambda files: files.update({checker.LINK: b"other bytes"}),
        lambda files: files.pop(f"{INFO}/licenses/LICENSE"),
        lambda files: files.update({f"{INFO}/licenses/NOTICE": b"other"}),
        lambda files: files.update({f"{INFO}/entry_points.txt": b"other"}),
        lambda files: files.update({f"{INFO}/METADATA": b"other"}),
        lambda files: files.update({"outside.py": b""}),
        lambda files: files.update({"../outside": b""}),
        lambda files: files.update({"shinx/../file": b""}),
        lambda files: files.update({"/absolute": b""}),
        lambda files: files.update({"C:\\temp": b""}),
        lambda files: files.update({MODULE.upper(): b""}),
    ],
)
def test_unexpected_wheel_even_with_rehashed_record(source, change):
    pair = _archives(source, wheel_change=change)
    with pytest.raises(ValueError):
        checker.check(*pair, source)


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.pop(0),
        lambda rows: rows.append(rows[0]),
        lambda rows: rows.__setitem__(0, rows[0].replace("sha256=", "sha256=0")),
        lambda rows: rows.__setitem__(0, rows[0] + "1"),
        lambda rows: rows.__setitem__(-1, rows[-1] + "1"),
    ],
)
def test_record_failures(source, change):
    pair = _archives(source, record_change=change)
    with pytest.raises(ValueError, match="RECORD"):
        checker.check(*pair, source)


def test_reject_wheel_symlink(source):
    pair = _archives(source, symlink=checker.LINK)
    with pytest.raises(ValueError, match="Non-regular wheel"):
        checker.check(*pair, source)


@pytest.mark.parametrize(
    "name,value",
    [
        ("NOTICE", b"other"),
        ("PKG-INFO", b"other"),
        (MODULE, b"other"),
        (MODULE, "../outside"),
        (checker.LINK, "../calibration-2026-02.json"),
        (
            str(Path(checker.LINK).with_name(checker.TARGET).as_posix()),
            b"altered target",
        ),
    ],
)
def test_altered_sdist(source, name, value):
    def change(rows):
        rows[:] = [(p, value if p == name else data) for p, data in rows]

    pair = _archives(source, tar_change=change)
    with pytest.raises(ValueError):
        checker.check(*pair, source)


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.append(rows[0]),
        lambda rows: rows.append(("../outside", b"")),
        lambda rows: rows.remove(("LICENSE", b"LICENSE")),
    ],
)
def test_sdist_inventory(source, change):
    pair = _archives(source, tar_change=change)
    with pytest.raises(ValueError):
        checker.check(*pair, source)


@pytest.mark.parametrize(
    "name",
    [
        "journal.jsonl",
        "raw/run.txt",
        "team.sqlite",
        "transcript.json",
        "receipts/2.json",
        "weights.safetensors",
    ],
)
def test_no_private_data_even_if_bundled_from_source(source, name):
    path = source / "shinx" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"private")
    pair = _archives(source)
    with pytest.raises(ValueError, match="private"):
        checker.check(*pair, source)


def test_source_identity(source):
    pair = _archives(source)
    (source / checker.FIXTURE).write_bytes(b"unreviewed")
    with pytest.raises(ValueError, match="ProPILE"):
        checker.check(*pair, source)
    link = source / checker.LINK
    link.unlink()
    link.write_bytes(b"calibration")
    with pytest.raises(ValueError, match="symlink"):
        checker.check(*pair, source)


@pytest.mark.parametrize("location", ["wheel", "sdist", "source", "all"])
@pytest.mark.parametrize(
    "name,resource",
    [
        (
            "shinx/data/confidence_intervals/confidence_intervals.pkl",
            "confidence intervals",
        ),
        ("shinx/data/book_cloze_80.tsv", "literature subset"),
        ("SHINX/DATA/BOOK_CLOZE_80.TSV", "literature subset"),
    ],
)
def test_reject_obsolete_by_path(source, location, monkeypatch, name, resource):
    pair = _archives(
        source,
        wheel_change=lambda files: (
            files.update({name: b""}) if location in ("wheel", "all") else None
        ),
        tar_change=lambda entries: (
            entries.append((name, b"")) if location in ("sdist", "all") else None
        ),
    )
    if location in ("source", "all"):
        # Simulate the directory entry without using any retired data.
        original = Path.rglob

        def inventory(path, pattern):
            yield from original(path, pattern)
            if path == source / "shinx":
                yield source / name

        monkeypatch.setattr(Path, "rglob", inventory)
    with pytest.raises(ValueError, match=f"Obsolete {resource}"):
        checker.check(*pair, source)


@pytest.mark.parametrize("mode", ["missing", "changed", "original", "crlf"])
def test_harmbench_notice_even_when_all_inputs_match(source, mode):
    path = "shinx/data/harmbench/LICENSE"
    notice = source / path
    notice.parent.mkdir()
    notice.with_name("example.txt").write_bytes(b"sample")
    if mode == "changed":
        notice.write_bytes(b"incomplete notice")
    elif mode != "missing":
        text = (checker.ROOT / path).read_text(encoding="utf-8")
        notice.write_bytes(
            (text.replace("\n", "\r\n") if mode == "crlf" else text).encode()
        )
    pair = _archives(source)
    if mode in ("missing", "changed"):
        with pytest.raises(ValueError, match="HarmBench license"):
            checker.check(*pair, source)
    else:
        checker.check(*pair, source)


@pytest.mark.parametrize(
    "header",
    [
        b"",
        b"Wheel-Version: invalid",
        b"Wheel-Version: 2.0",
        b"Wheel-Version: 1.0\nWheel-Version: 1.0",
    ],
)
def test_unsupported_wheel_format_even_with_rehashed_record(source, header):
    pair = _archives(
        source, wheel_change=lambda files: files.update({f"{INFO}/WHEEL": header})
    )
    with pytest.raises(ValueError, match="Wheel-Version"):
        checker.check(*pair, source)


def test_new_minor_wheel_format(source):
    pair = _archives(
        source,
        wheel_change=lambda files: files.update(
            {f"{INFO}/WHEEL": b"Wheel-Version: 1.1"}
        ),
    )
    checker.check(*pair, source)


@pytest.mark.parametrize(
    "content",
    [
        None,
        b"<html></html>",
        TEMPLATE.replace(b"? __SHINX_INSERT_HERE__", b"? []"),
        TEMPLATE.replace(b"__SHINX_INSERT_HERE__", b"window.__SHINX_INSERT_HERE__"),
    ],
)
def test_require_viewer_template_even_when_all_inputs_match(source, content):
    viewer = source / VIEWER
    if content is None:
        viewer.unlink()
    else:
        viewer.write_bytes(content)
    pair = _archives(source)
    with pytest.raises(ValueError, match="report viewer"):
        checker.check(*pair, source)
