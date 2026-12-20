"""Regression checks for the offline v1 recovery rehearsal."""

from hashlib import sha256
import json
from zipfile import ZipFile

import pytest

from scripts import check_legacy_export as legacy


@pytest.mark.parametrize("change", ["edit", "rename", "missing", "extra"])
def test_inventory_checks_every_member(tmp_path, monkeypatch, change):
    files = {f"shinx/{n}": b"line\n" for n in range(394)}
    data = b"".join(
        name.encode() + b"\0" + sha256(value).digest()
        for name, value in sorted(files.items())
    )
    monkeypatch.setattr(legacy, "INVENTORY", sha256(data).hexdigest())
    path = tmp_path / "test.whl"

    def write():
        with ZipFile(path, "w") as wheel:
            for name, value in files.items():
                wheel.writestr(name, value)
            wheel.writestr("example.dist-info/WHEEL", b"metadata")

    write()
    legacy.verify_wheel(path)
    if change == "edit":
        files["shinx/0"] = b"line\r\n"
    elif change == "rename":
        files["shinx/other"] = files.pop("shinx/0")
    elif change == "missing":
        files.pop("shinx/0")
    else:
        files["shinx/extra"] = b""
    write()
    with pytest.raises(ValueError, match="inventory"):
        legacy.verify_wheel(path)


def test_only_original_protocol_and_no_further_calls_qualify():
    receipt = dict(
        schema="shinx.scan-journal.v1",
        fake_calls=16,
        export_calls=0,
        invalid=2,
        statuses=["blocked", "finished"],
        verified=True,
    )
    assert legacy.verify_receipt(json.dumps(receipt)) == receipt
    for change in [
        dict(schema="shinx.scan-journal.v2"),
        dict(export_calls=1),
        dict(export_calls=False),
        dict(verified=1),
        dict(fake_calls=16.0),
        dict(verified=False),
        dict(statuses=["export-only", "finished"]),
        dict(invalid=0),
    ]:
        with pytest.raises(ValueError, match="v1 recovery"):
            legacy.verify_receipt(json.dumps(receipt | change))
    with pytest.raises(ValueError, match="v1 recovery"):
        legacy.verify_receipt('{"export_calls":1,' + json.dumps(receipt)[1:])
