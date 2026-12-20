"""The seeded wheel rehearsal must retain both interrupted attempts."""

import pytest

from scripts.check_wheel_recovery import check_archive, snapshot


@pytest.mark.parametrize("fault", ["none", "drop", "edit", "reuse", "summary"])
def test_preserve_seeded_archives(tmp_path, fault):
    run = tmp_path
    raw = run / "raw"
    raw.mkdir()
    (raw / "log").write_bytes(b"private")
    prefix = snapshot(run)
    first = run / "interrupted" / "first"
    first.mkdir(parents=True)
    raw.rename(first / "raw")
    raw.mkdir()
    (raw / "log").write_bytes(b"second")
    (run / "summary.json").write_bytes(b"summary")
    (run / "report.html").write_bytes(b"report")
    exported = snapshot(run)
    check_archive(prefix, exported)

    second = first.with_name("second")
    second.mkdir()
    for name in ("raw", "summary.json", "report.html"):
        (run / name).rename(second / name)
    if fault == "none":
        check_archive(exported, snapshot(run))
        return
    if fault == "drop":
        (first / "raw/log").unlink()
    elif fault == "edit":
        (first / "raw/log").write_bytes(b"changed")
    elif fault == "reuse":
        first.rename(run / "replaced")
        second.rename(first)
    else:
        (second / "summary.json").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="archive") as error:
        check_archive(exported, snapshot(run))
    assert "private" not in str(error.value)
