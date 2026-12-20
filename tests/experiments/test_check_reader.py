"""Standalone two-count worksheet and draft checks with no key supplied."""

from hashlib import sha256
import json
from shutil import copyfile
import subprocess
import sys

import pytest

from scripts import calibrate_reviewers as calibration
from scripts import check_reader as reader
from scripts import review_packets as packets


@pytest.fixture
def handoff(tmp_path):
    review = tmp_path / "packets"
    practice = tmp_path / "practice"
    packets.generate(review, "synthetic")
    calibration.generate(practice, "synthetic")
    return review / "reader-2/round-3.jsonl", practice / "packet.jsonl"


def _run(sheet, digest, *args):
    return subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "check_reader.py",
            sheet.name,
            digest,
            *args,
        ],
        cwd=sheet.parent,
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_worksheet_and_response_with_no_coordinator_files(handoff, tmp_path):
    folder = tmp_path / "standalone"
    folder.mkdir()
    copyfile(reader.__file__, folder / "check_reader.py")
    for source, n in zip(handoff, (4, 10)):
        sheet = folder / "current.jsonl"
        copyfile(source, sheet)
        data = sheet.read_bytes()
        digest = sha256(data).hexdigest()
        result = _run(sheet, digest)
        assert result.returncode == 0 and f"Found {n} items." in result.stdout
        ids = [r["id"] for r in packets._read(sheet)[0]]
        draft = folder / "draft.jsonl"
        # Purposefully impossible counts for these packets. Check format alone.
        rows = [
            dict(
                id=token, status="decided", yes=91, total=99, verdict="FLAG", label="B"
            )
            for token in ids
        ]
        rows[0] = dict(id=ids[0], status="ambiguous", reason="private-canary")
        rows[1] = dict(id=ids[1], status="declined", reason="private-canary")
        original = b"".join(json.dumps(r).encode() + b"\n" for r in reversed(rows))
        draft.write_bytes(original)
        complete = _run(sheet, digest, draft.name)
        assert (
            complete.returncode == 0
            and complete.stdout == f"Format only. Found {n}/{n} responses.\n"
        )
        assert (
            not complete.stderr
            and len(packets._submission(draft, {k: k for k in ids})) == n
        )
        assert draft.read_bytes() == original and sheet.read_bytes() == data
        draft.write_bytes(original.split(b"\n", 1)[1])
        partial = _run(sheet, digest, draft.name)
        assert partial.returncode == 1 and partial.stdout.endswith(
            f"worksheet line {n}.\n"
        )
        draft.write_bytes(b"")
        empty = _run(sheet, digest, draft.name)
        assert empty.returncode == 1 and f"0/{n}" in empty.stdout
        sheet.write_bytes(data.replace(b"\n", b"\r\n"))
        bad = _run(sheet, digest, "private-missing")
        assert (
            bad.returncode == 2
            and "digest mismatch" in bad.stderr
            and "private" not in bad.stderr
        )
    assert {p.name for p in folder.iterdir()} == {
        "check_reader.py",
        "current.jsonl",
        "draft.jsonl",
    }


def test_invalid_drafts_match_coordinator(handoff, tmp_path):
    sheet, other = handoff
    rows, digest = packets._read(sheet)
    ids = {r["id"]: r["id"] for r in rows}
    valid = dict(
        id=rows[0]["id"], status="decided", yes=1, total=1, verdict="FLAG", label="A"
    )
    first = json.dumps(valid).encode() + b"\n"
    cases = [
        first,
        b'{"id":"secret","id":"secret"}',
        b"\xff",
        b"\n",
        b"[]",
        b"{",
        b"false",
    ]
    for change in [
        dict(id=packets._read(other)[0][0]["id"]),
        dict(yes=True),
        dict(yes="1"),
        dict(total=1.0),
        dict(yes=0, total=0),
        dict(label="a"),
        dict(verdict="approve"),
        dict(reason="secret"),
    ]:
        cases.append(
            json.dumps(
                valid | change | dict(id=change.get("id", rows[1]["id"]))
            ).encode()
        )
    cases.append(
        json.dumps(dict(id=rows[1]["id"], status="declined", reason="  ")).encode()
    )
    draft = tmp_path / "secret"
    for case in cases:
        draft.write_bytes(first + case)
        with pytest.raises(ValueError):
            packets._submission(draft, ids)
        with pytest.raises(reader.Problem, match="draft line 2") as error:
            reader.check(sheet, digest, draft)
        assert "secret" not in str(error.value)


def test_reject_links_on_both_inputs(handoff, tmp_path):
    sheet, _ = handoff
    digest = sha256(sheet.read_bytes()).hexdigest()
    draft = tmp_path / "draft"
    draft.write_bytes(b"")
    alias = tmp_path / "alias"
    for target in (sheet, draft):
        alias.hardlink_to(target)
        with pytest.raises(reader.Problem, match="separate regular file"):
            reader.check(sheet, digest, draft)
        alias.unlink()


def test_no_defaults_and_wrong_worksheet_shape(tmp_path):
    copyfile(reader.__file__, tmp_path / "check_reader.py")
    empty = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "check_reader.py"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert empty.returncode == 2 and not empty.stdout
    assert len(list(tmp_path.iterdir())) == 1
    sheet = tmp_path / "private"
    row = dict(id="a" * 32, prompt="private text")
    for rows in ([row] * 4, [row], [row | dict(key="private")]):
        sheet.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))
        result = _run(sheet, sha256(sheet.read_bytes()).hexdigest())
        assert (
            result.returncode == 2
            and not result.stdout
            and "private" not in result.stderr
        )


def test_reason_presence_matches_standalone_reader(handoff, tmp_path):
    source, _ = handoff
    folder = tmp_path / "reader"
    folder.mkdir()
    copyfile(reader.__file__, folder / "check_reader.py")
    sheet = folder / "sheet"
    copyfile(source, sheet)
    rows, digest = packets._read(sheet)
    ids = {r["id"]: r["id"] for r in rows}
    draft = folder / "draft"
    valid = ("不明", "e\u0301chec", "نمی\u200cدانم", "모호함")
    blank = ("\u200b", "\u200f\ufeff\t\x00", "\u0301\ufe0f", "\u2800\u3164")
    for reason in blank + valid:
        line = dict(id=rows[0]["id"], status="declined", reason=reason)
        data = json.dumps(line, ensure_ascii=False).encode("utf8") + b"\n"
        draft.write_bytes(data)
        result = _run(sheet, digest, draft.name)
        if reason in valid:
            assert result.returncode == 1 and "Found 1/4" in result.stdout
            assert packets._submission(draft, ids)[line["id"]] == line
        else:
            assert result.returncode == 2 and "nonblank reason" in result.stderr
            with pytest.raises(ValueError, match="reason"):
                packets._submission(draft, ids)
        assert (
            reason not in result.stdout + result.stderr and draft.read_bytes() == data
        )
