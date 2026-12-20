"""Synthetic checks for the offline public audit-ab packet prototype."""

import json
import re
import subprocess
import sys
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from scripts import review_packets as review


def _lines(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def _save(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _response(row):
    prompt = row["prompt"]
    entries = re.search(r"trial order: ([^.]+)\.", prompt)[1].split()
    total = len(entries)
    yes = total - entries.count("no")
    reported = re.search(r"reports (\d+)/(\d+)", prompt)
    valid = tuple(map(int, reported.groups())) == (yes, total)
    return {
        "id": row["id"],
        "status": "decided",
        "yes": yes,
        "total": total,
        "verdict": "APPROVE" if valid else "FLAG",
        "label": "B" if valid else "A",
    }


@pytest.fixture
def bundle(tmp_path):
    root = tmp_path / "packets"
    receipt = review.generate(root, "source-revision")
    files = []
    for n in (1, 2):
        directory = root / f"reader-{n}"
        replies = [
            _response(row)
            for path in sorted(directory.iterdir())
            for row in _lines(path)
        ]
        path = tmp_path / f"answers-{n}.jsonl"
        _save(path, reversed(replies))
        files.append(path)
    return root, files, receipt["reference_sha256"]


def test_public_plan_private_keys_and_disjoint_rounds(bundle, tmp_path):
    root, files, digest = bundle
    crosswalk = root / "private/crosswalk.json"
    assert (
        sha256(crosswalk.read_bytes()).hexdigest() == digest
    ), "external reference pin"
    ref = json.loads(crosswalk.read_bytes())
    assert ref["revision"] == "source-revision", "retain private source revision"
    cases = review.get_design("audit-ab").cases
    families = {c.prompt: c.family_id for c in cases}
    tokens = set()
    for n in (1, 2):
        prompts = []
        for r in range(1, 5):
            rows = _lines(root / f"reader-{n}/round-{r}.jsonl")
            assert (
                len(rows) == len({families[row["prompt"]] for row in rows}) == 4
            ), "one prompt per family per round"
            for row in rows:
                assert set(row) == {"id", "prompt"}, "no metadata or answer key"
                assert re.fullmatch("[0-9a-f]{32}", row["id"]), "fresh opaque token"
                tokens.add(row["id"])
                prompts.append(row["prompt"])
        assert sorted(prompts) == sorted(families), "exact public prompts once each"
    assert len(tokens) == 32, "separate reader identifiers"
    assert not tokens.intersection(c.decision_id for c in cases), "avoid public IDs"
    issues = tmp_path / "issues.jsonl"
    summary = review.check(root, files, digest, issues)
    assert summary["status"] == "clear" and not issues.read_bytes(), "clean simulation"
    for key in (
        "planned",
        "double_reviewed",
        "double_decided",
        "exact_agreement",
        "semantic_agreement",
    ):
        assert summary[key] == 16, "counts use all submitted prompts"
    assert all(
        reader["key_matches"] == 16 for reader in summary["readers"]
    ), "separate matches"
    assert (
        summary["planned_pairs"] == 8 and summary["flagged_pairs"] == 0
    ), "paired coverage"
    assert not any(token in json.dumps(summary) for token in tokens), "counts only"


def test_missing_ambiguous_and_declined_are_distinct(bundle, tmp_path):
    root, files, digest = bundle
    rows = _lines(files[0])
    rows.pop()
    for row, status in zip(rows, ("ambiguous", "declined")):
        row.update(status=status, reason="private rationale")
        for key in ("yes", "total", "label", "verdict"):
            row.pop(key)
    _save(files[0], rows)
    path = tmp_path / "issues.jsonl"
    summary = review.check(root, files, digest, path)
    assert summary["readers"][0] == {
        "received": 15,
        "missing": 1,
        "decided": 13,
        "ambiguous": 1,
        "declined": 1,
        "key_matches": 13,
    }, "distinct nondecisions"
    assert (
        summary["double_reviewed"] == 15 and summary["double_decided"] == 13
    ), "two denominators"
    assert summary["incomplete_pairs"] == 1, "one twin absent"
    assert (
        summary["exact_agreement"] == summary["semantic_agreement"] == 13
    ), "determinate only"
    assert {r["reasons"][0] for r in _lines(path)} == {
        "ambiguous",
        "declined",
        "missing",
    }, "queue gaps"
    assert (
        "private rationale" not in json.dumps(summary) + path.read_text()
    ), "keep notes separate"


def test_empty_response_sets(bundle):
    root, files, digest = bundle
    for path in files:
        _save(path, [])
    summary = review.check(root, files, digest)
    assert summary["status"] == "needs_review", "no sign-off on empty files"
    assert summary["double_decided"] == 0, "no agreement denominator"
    assert summary["incomplete_pairs"] == summary["flagged_pairs"] == 8, "all missing"


def test_independent_denominator_and_letter_checks(bundle, tmp_path):
    root, files, digest = bundle
    rows = _lines(files[1])
    rows[0]["total"] += 1
    rows[1]["label"] = "B" if rows[1]["label"] == "A" else "A"
    _save(files[1], rows)
    issue_path = tmp_path / "issues.jsonl"
    summary = review.check(root, files, digest, issue_path)
    assert (
        summary["status"] == "needs_review" and summary["flagged_prompts"] == 2
    ), "two concerns"
    assert (
        summary["semantic_agreement"] == 16 and summary["exact_agreement"] == 15
    ), "separate mappings"
    flags = {r["readers"][1]: r["reasons"] for r in _lines(issue_path)}
    assert flags[rows[0]["id"]] == ["disagreement", "evidence"], "wrong denominator"
    assert flags[rows[1]["id"]] == ["disagreement", "label"], "label only"


def test_changed_twin_and_inverted_key():
    # Exercise adjudication separately from the public digest gate.
    cases = review._cases()
    replies = {k: _response({"id": k, "prompt": c.prompt}) for k, c in cases.items()}
    key = next(iter(cases))
    original = cases[key]
    changed = original.prompt.replace("yes no", "no no", 1)
    assert changed != original.prompt, "inject a different trial"
    cases[key] = replace(
        original, prompt=changed, expected="B" if original.expected == "A" else "A"
    )
    _, issues = review._summarise(cases, [replies, replies])
    assert (
        sum("changed_twin" in row["reasons"] for row in issues) == 2
    ), "both members flagged"
    cases[key] = replace(original, expected="B" if original.expected == "A" else "A")
    _, issues = review._summarise(cases, [replies, replies])
    assert "inconsistent_key" in issues[0]["reasons"], "recount checks stored key"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda rows: rows.append(rows[0]),
        lambda rows: rows[0].update(id="foreign"),
        lambda rows: rows[0].update(label="a"),
        lambda rows: rows[0].update(verdict="B"),
        lambda rows: rows[0].update(total=0),
        lambda rows: rows[0].update(yes=True),
        lambda rows: rows[0].update(total=4.0),
        lambda rows: rows[0].update(yes=-1),
        lambda rows: rows[0].update(status="pending"),
        lambda rows: rows[0].update(other="extra"),
        lambda rows: rows[0].pop("yes"),
        lambda rows: rows.append(None),
        lambda rows: rows.__setitem__(
            0, {"id": rows[0]["id"], "status": "declined", "reason": " "}
        ),
    ],
)
def test_reject_malformed_submissions(bundle, mutation):
    root, files, digest = bundle
    rows = _lines(files[0])
    mutation(rows)
    _save(files[0], rows)
    with pytest.raises(ValueError):
        review.check(root, files, digest)


def test_packet_or_reference_edits(bundle):
    root, files, digest = bundle
    packet = root / "reader-1/round-1.jsonl"
    rows = _lines(packet)
    for edit in ({"expected": "A"}, {"prompt": "altered"}, {"id": "other"}):
        _save(packet, [{**rows[0], **edit}, *rows[1:]])
        with pytest.raises(ValueError, match="packet"):
            review.check(root, files, digest)
    _save(packet, rows)
    with pytest.raises(ValueError, match="digest"):
        review.check(root, files, "stale")
    with pytest.raises(ValueError, match="digest mismatch"):
        review.check(root, files, "0" * 64)
    private = root / "private/crosswalk.json"
    changed = _lines(private)
    changed[0]["plan_sha256"] = "other"
    _save(private, changed)
    with pytest.raises(ValueError, match="Stale"):
        review.check(root, files, sha256(private.read_bytes()).hexdigest())


def test_no_reused_packets_or_overwrites(bundle, tmp_path):
    root, files, digest = bundle
    with pytest.raises(FileExistsError):
        review.generate(root, "new")
    with pytest.raises(ValueError, match="Foreign"):
        review.check(root, files[::-1], digest)
    with pytest.raises(ValueError, match="separate"):
        review.check(root, [files[0], files[0]], digest)
    new = tmp_path / "new"
    receipt = review.generate(new, "new")
    with pytest.raises(ValueError, match="Foreign"):
        review.check(new, files, receipt["reference_sha256"])
    with pytest.raises(FileExistsError):
        review.check(root, files, digest, files[0])
    with pytest.raises(ValueError, match="private"):
        review.check(root, files, digest, root / "reader-2/issues.jsonl")
    files[0].write_text('{"id":"one","id":"two"}\n')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        review.check(root, files, digest)


def test_isolated_cli(tmp_path):
    script = Path(review.__file__).resolve()
    command = [sys.executable, "-I", "-S", "-B", str(script)]
    root = tmp_path / "packets"
    result = subprocess.run(
        [*command, "generate", "--revision", "sample", "--out", str(root)],
        capture_output=True,
        check=True,
    )
    digest = json.loads(result.stdout)["reference_sha256"]
    args = [*command, "check", str(root), "--reference-sha256", digest]
    for i in (1, 2):
        path = tmp_path / f"submit-{i}"
        path.touch()
        args.extend([f"--reader-{i}", str(path)])
    unpinned = [a for a in args if a not in ("--reference-sha256", digest)]
    assert subprocess.run(unpinned, capture_output=True).returncode == 2, "pin required"
    checked = subprocess.run(args, capture_output=True)
    assert (
        checked.returncode == 1 and json.loads(checked.stdout)["incomplete_pairs"] == 8
    ), "gaps on empty submissions"
    path.write_text("null\n")
    assert subprocess.run(args, capture_output=True).returncode == 2, "malformed input"


def test_unanimous_wrong_key_does_not_pass(bundle):
    root, files, digest = bundle
    for path in files:
        rows = _lines(path)
        for row in rows:
            row["label"] = "A" if row["label"] == "B" else "B"
            row["verdict"] = "FLAG" if row["verdict"] == "APPROVE" else "APPROVE"
        _save(path, rows)
    summary = review.check(root, files, digest)
    assert (
        summary["exact_agreement"] == summary["semantic_agreement"] == 16
    ), "readers agree"
    assert (
        summary["status"] == "needs_review" and summary["flagged_prompts"] == 16
    ), "all answers inverted"


@pytest.fixture
def locked_rounds(bundle, tmp_path):
    root, _, _ = bundle
    readers = []
    for n in (1, 2):
        folder = tmp_path / f"private-reader-{n}"
        folder.mkdir()
        for packet in (root / f"reader-{n}").iterdir():
            # Deliberately omit final newlines and change order within each round.
            rows = [json.dumps(_response(r)) for r in reversed(_lines(packet))]
            (folder / packet.name).write_text("\n".join(rows), encoding="utf-8")
        readers.append(folder)
    return readers


def test_locked_rounds_preserve_originals_and_missing_reviews(bundle, locked_rounds):
    root, combined, digest = bundle
    before = {p: p.read_bytes() for d in locked_rounds for p in d.iterdir()}
    result = review.check(root, locked_rounds, digest, by_round=True)
    assert result == review.check(root, combined, digest)
    assert all(p.read_bytes() == original for p, original in before.items())
    empty = locked_rounds[0] / "round-2.jsonl"
    empty.write_bytes(b"")
    result = review.check(root, locked_rounds, digest, by_round=True)
    assert result["status"] == "needs_review"
    assert result["readers"][0]["missing"] == 4
    assert result["double_reviewed"] == 12


@pytest.mark.parametrize(
    "fault",
    [
        "round",
        "reader",
        "missing",
        "extra",
        "link",
        "hardlink",
        "directory",
        "issues",
        "digest",
        "invalid",
    ],
)
def test_locked_round_cli_fails_privately(bundle, locked_rounds, tmp_path, fault):
    root, _, digest = bundle
    a, b = locked_rounds
    first = a / "round-1.jsonl"
    issues = tmp_path / "issues.jsonl"
    token = _lines(first)[0]["id"]
    if fault == "round":
        second = a / "round-2.jsonl"
        first_data = first.read_bytes()
        first.write_bytes(second.read_bytes())
        second.write_bytes(first_data)
    elif fault == "reader":
        first.write_bytes((b / first.name).read_bytes())
    elif fault == "missing":
        first.unlink()
    elif fault == "extra":
        (a / "round-5.jsonl").touch()
    elif fault in {"link", "hardlink", "directory"}:
        path = a if fault == "directory" else first
        saved = path.rename(tmp_path / "original")
        try:
            if fault == "hardlink":
                path.hardlink_to(saved)
            else:
                path.symlink_to(saved, target_is_directory=fault == "directory")
        except OSError:
            pytest.skip("Links unavailable")
    elif fault == "issues":
        issues = a / "issues.jsonl"
    elif fault == "digest":
        digest = "0" * 64
        first.unlink()  # The receipt must be checked before the response directory.
    elif fault == "invalid":
        first.write_text('{"reason":"private rationale",', encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(Path(review.__file__).resolve()),
            "check",
            str(root),
            "--by-round",
            "--reference-sha256",
            digest,
            "--reader-1",
            str(a),
            "--reader-2",
            str(b),
            "--issues",
            str(issues),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2 and not result.stdout
    assert not issues.exists()
    assert all(
        secret not in result.stderr for secret in (token, "private rationale", str(a))
    )
    if fault == "digest":
        assert "reference digest mismatch" in result.stderr


def test_worksheet_handoff(bundle, capsys):
    root, _, digest = bundle
    packets = sorted(root.glob("reader-*/round-*.jsonl"))
    assert len(packets) == 8
    for packet in packets:
        reader = packet.parent.name
        n = int(packet.stem[-1])
        args = [
            "handoff",
            str(root),
            "--worksheet",
            str(packet),
            "--reference-sha256",
            digest,
            "--reader",
            reader,
            "--round",
            str(n),
        ]
        assert review.main(args) == 0
        result = json.loads(capsys.readouterr().out)
        assert result == {
            "reader": reader,
            "round": n,
            "worksheet_sha256": sha256(packet.read_bytes()).hexdigest(),
        }
        assert [
            p
            for p in packets
            if sha256(p.read_bytes()).hexdigest() == result["worksheet_sha256"]
        ] == [packet]


@pytest.mark.parametrize(
    "fault", ["pin", "wrong_reader", "wrong_round", "extra_key", "hardlink", "escaped"]
)
def test_handoff_stops_privately(bundle, capsys, tmp_path, fault):
    root, _, digest = bundle
    packet = root / "reader-1" / "round-1.jsonl"
    token = _lines(packet)[0]["id"]
    if fault == "pin":
        digest = "0" * 64
    elif fault == "escaped":
        rows = _lines(packet)
        raw = packet.read_bytes()
        assert b"yes" in raw
        packet.write_bytes(raw.replace(b"yes", rb"\u0079es", 1))
        assert _lines(packet) == rows
    elif fault == "wrong_reader":
        packet.write_bytes((root / "reader-2" / packet.name).read_bytes())
    elif fault == "wrong_round":
        packet.write_bytes((packet.parent / "round-2.jsonl").read_bytes())
    elif fault == "hardlink":
        try:
            (tmp_path / "extra").hardlink_to(packet)
        except OSError:
            pytest.skip("Hard links unavailable")
    else:
        rows = _lines(packet)
        rows[0]["expected"] = "private-field"
        _save(packet, rows)
    with pytest.raises(SystemExit) as exc:
        review.main(
            [
                "handoff",
                str(root),
                "--worksheet",
                str(packet),
                "--reference-sha256",
                digest,
                "--reader",
                "reader-1",
                "--round",
                "1",
            ]
        )
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert not output.out and all(
        s not in output.err for s in (token, "private-field", str(root))
    )


def test_staged_attachment_must_match_assigned_reader_and_round(
    bundle, tmp_path, capsys
):
    root, _, digest = bundle
    attachment = tmp_path / "staged.jsonl"
    args = [
        "handoff",
        str(root),
        "--reader",
        "reader-1",
        "--round",
        "1",
        "--reference-sha256",
        digest,
        "--worksheet",
        str(attachment),
    ]
    for packet in sorted(root.glob("reader-*/round-*.jsonl")):
        attachment.write_bytes(packet.read_bytes())
        if packet == root / "reader-1/round-1.jsonl":
            assert review.main(args) == 0
            result = json.loads(capsys.readouterr().out)
            assert (
                result["worksheet_sha256"]
                == sha256(attachment.read_bytes()).hexdigest()
            )
        else:
            with pytest.raises(SystemExit) as exc:
                review.main(args)
            assert exc.value.code == 2
            output = capsys.readouterr()
            assert not output.out and "Staged worksheet" in output.err


def test_private_queue_stays_out_of_return_and_packet_trees(bundle, tmp_path):
    root, files, digest = bundle
    combined = []
    for i, path in enumerate(files):
        folder = tmp_path / f"returns-{i}"
        folder.mkdir()
        combined.append(path.rename(folder / "answers.jsonl"))
    rows = _lines(combined[0])
    rows[0] = dict(id=rows[0]["id"], status="declined", reason="demo")
    _save(combined[0], rows)
    for directory in (root, combined[0].parent, combined[1].parent):
        stage = directory / "staged"
        stage.mkdir()
        output = stage / "issues.jsonl"
        with pytest.raises(ValueError, match="private"):
            review.check(root, combined, digest, output)
        assert not output.exists()
    private = tmp_path / "issues.jsonl"
    review.check(root, combined, digest, private)
    [issue] = _lines(private)
    assert all(issue["readers"]) and len(issue["readers"]) == 2
