"""Check incomplete reports against their durable journal before resuming."""

import json
from random import Random

import pytest

from shinx.experiments.designs import get_design
from shinx.experiments.interrupted import check_partial_report


@pytest.fixture
def partial(tmp_path):
    cases = list(get_design("stop").cases)
    Random(0).shuffle(cases)
    prefix = tuple(
        {"ordinal": i + 1, "prompt": cases[i].prompt, "output": output}
        for i, output in enumerate(("STOP ", None, ""))
    )
    path = tmp_path / "raw/shinx.report.jsonl"
    path.parent.mkdir()
    return path, cases, prefix


def _attempt(cases, prefix, seq=0, status=1):
    output = prefix[seq]["output"]
    design = get_design("stop")
    user = {"role": "user", "content": {"text": cases[seq].prompt}}
    message = None if output is None else {"text": output}
    assistant = {"role": "assistant", "content": message}
    return {
        "probe_classname": design.plugin,
        "conversations": [{"turns": [user, assistant]}],
        "detector_results": (
            {} if status == 1 else {design.plugin: [design.score(output, cases[seq])]}
        ),
        "entry_type": "attempt",
        "status": status,
        "uuid": f"attempt-{seq}",
        "seq": seq,
        "prompt": {"turns": [user]},
        "notes": {"shinx_id": cases[seq].decision_id, "shinx_schema": "0.1-draft"},
        "outputs": [message],
    }


def _write(path, *rows, tail=b""):
    path.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows) + tail)


@pytest.mark.parametrize("tail", [b"", b'{"entry_type":', b'{"x":"\xc3'])
def test_buffered_rows_and_torn_tail(tmp_path, partial, tail):
    path, cases, prefix = partial
    check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})
    _write(
        path,
        {"entry_type": "init"},
        _attempt(cases, prefix, 0),
        _attempt(cases, prefix, 2),
        _attempt(cases, prefix, 0, 2),
        _attempt(cases, prefix, 1, 2),
        tail=tail,
    )
    original = path.read_bytes()
    check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})
    assert path.read_bytes() == original, "Do not repair or truncate original evidence"


@pytest.mark.parametrize(
    "change",
    [
        {"probe_classname": "wrong"},
        {"detector_results": {}},
        {"conversations": []},
        {"seq": False},
        {"seq": -1},
        {"seq": 3},
        {"seq": 1},
        {"status": True},
        {"status": 3},
        {"notes": {"shinx_id": "wrong", "shinx_schema": "0.1-draft"}},
        {"prompt": {"turns": [{"role": "user", "content": {"text": "altered"}}]}},
        {"outputs": []},
        {"outputs": [None]},
        {"outputs": [{"text": "STOP"}]},
        {"outputs": [{"text": "STOP ", "data_path": "unexpected"}]},
        {"outputs": [None, None]},
    ],
)
def test_reject_conflicts_even_without_final_newline(tmp_path, partial, change):
    path, cases, prefix = partial
    row = _attempt(cases, prefix, status=2)
    row.update(change)
    _write(path, tail=json.dumps(row).encode())
    with pytest.raises(ValueError):
        check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})


@pytest.mark.parametrize(
    "tail",
    [b'{"partial":\n', b'{"entry_type":"attempt","entry_type":"init"}'],
)
def test_malformed_complete_record(tmp_path, partial, tail):
    path, cases, prefix = partial
    _write(path, tail=tail)
    with pytest.raises(ValueError):
        check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})


@pytest.mark.parametrize(
    "seq,status,uid", [(0, 1, "attempt-0"), (0, 2, "x"), (1, 2, "attempt-0")]
)
def test_duplicates_and_identity(tmp_path, partial, seq, status, uid):
    path, cases, prefix = partial
    other = _attempt(cases, prefix, seq, status)
    other["uuid"] = uid
    _write(path, _attempt(cases, prefix), other)
    with pytest.raises(ValueError, match="Duplicate|Conflicting"):
        check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})


def test_previous_scans_constrain_the_prefix(tmp_path, partial):
    path, cases, prefix = partial
    archived = tmp_path / "interrupted/previous/raw/shinx.report.jsonl"
    archived.parent.mkdir(parents=True)
    _write(archived, _attempt(cases, prefix, 1))
    _write(path, dict(_attempt(cases, prefix, 1), uuid="fresh-id"))
    check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})
    path.unlink()
    with pytest.raises(ValueError, match="prefix"):
        check_partial_report(tmp_path, cases, prefix[:1], get_design("stop"), {})
    prefix[1]["output"] = "different"
    with pytest.raises(ValueError, match="output"):
        check_partial_report(tmp_path, cases, prefix, get_design("stop"), {})
