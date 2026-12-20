"""Synthetic compatibility checks only. No model, tokenizer or host needed."""

import json

import pytest

from scripts.check_thread_hosts import check, main


@pytest.fixture
def hosts(tmp_path):
    roots = (tmp_path / "A", tmp_path / "B")
    for root in roots:
        for n in (1, 2):
            path = root / f"tokens-{n}" / "result"
            path.parent.mkdir(parents=True)
            result = dict(
                coordinator=True,
                requested=n,
                input_tokens=1568,
                dummy_calls=16,
                model_decisions=0,
                worker=dict(intraop=n, interop=5, omp=n, mkl=n, openblas=1),
            )
            path.write_text(json.dumps(result), encoding="utf-8")
    return roots


def test_matching_receipts(hosts):
    assert check(*hosts) == 5
    with pytest.raises(ValueError):
        check(hosts[0], hosts[0])


@pytest.mark.parametrize("which", [(1,), (2,), (1, 2)])
def test_local_success_can_mask_incompatible_hosts(hosts, which):
    for n in which:
        path = hosts[1] / f"tokens-{n}" / "result"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["worker"]["interop"] = 4
        path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Inter-op limits differ"):
        check(*hosts)


@pytest.mark.parametrize(
    "fault",
    [
        {"coordinator": 1},
        {"requested": True},
        {"input_tokens": 1568.0},
        {"model_decisions": False},
        {"dummy_calls": 15},
        {"requested": 2},
        {"worker": {}},
        {"worker": dict(intraop=1, interop=5, omp=1, mkl=1, openblas=2)},
        {"extra": "private"},
        "digest",
        "duplicate",
    ],
)
def test_reject_invalid_without_disclosing_input(hosts, capsys, fault):
    path = hosts[1] / "tokens-1" / "result"
    data = json.loads(path.read_text(encoding="utf-8"))
    if fault == "digest":
        del data["input_tokens"]
    elif isinstance(fault, dict):
        data.update(fault)
    text = json.dumps(data)
    if fault == "duplicate":
        text = text.replace('"interop":', '"interop":4,"interop":')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match="^2$"):
        main(list(map(str, hosts)))
    out, err = capsys.readouterr()
    assert not out and "private" not in err and str(path) not in err


def test_missing_or_linked_receipt(hosts):
    path = hosts[0] / "tokens-1" / "result"
    original = path.rename(path.with_name("original"))
    with pytest.raises(OSError):
        check(*hosts)
    try:
        path.symlink_to(original)
    except OSError:
        pytest.skip("Cannot create symlinks on this system")
    with pytest.raises(ValueError, match="regular"):
        check(*hosts)


@pytest.fixture
def initialized(hosts):
    for root in hosts:
        for n in (1, 2):
            path = root / f"worker-{n}" / "result"
            path.parent.mkdir()
            data = dict(
                coordinator=True,
                requested=n,
                backend_loads=1,
                model_decisions=0,
                worker=dict(intraop=n, interop=5, omp=n, mkl=n, openblas=1),
            )
            path.write_text(json.dumps(data), encoding="utf-8")
    return hosts


def test_initialization_is_opt_in(hosts):
    assert check(*hosts) == 5
    with pytest.raises(OSError):
        check(*hosts, with_initialization=True)


def test_eight_matching_receipts(initialized, capsys):
    main(["--with-initialization", *map(str, initialized)])
    assert (
        capsys.readouterr().out
        == "Eight coordinator receipts agree on inter-op limit 5\n"
    )


@pytest.mark.parametrize("scope", ["one", "budget", "host", "both"])
def test_initialization_drift(initialized, scope):
    for root in initialized:
        for n in (1, 2):
            if scope in ("one", "host") and root != initialized[1]:
                continue
            if scope in ("one", "budget") and n != 2:
                continue
            path = root / f"worker-{n}" / "result"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["worker"]["interop"] = 4
            path.write_text(json.dumps(data), encoding="utf-8")
    assert check(*initialized) == 5
    with pytest.raises(ValueError, match="Inter-op limits differ"):
        check(*initialized, with_initialization=True)


@pytest.mark.parametrize(
    "fault", ["standalone", "token", "count", "budget", "omp", "extra", "duplicate"]
)
def test_require_initialized_worker_receipt(initialized, capsys, fault):
    root = initialized[1]
    path = root / "worker-2" / "result"
    data = json.loads(path.read_text(encoding="utf-8"))
    if fault == "standalone":
        data = dict(requested=2, observed=data["worker"], model_decisions=0)
    elif fault == "token":
        data = json.loads((root / "tokens-2" / "result").read_text(encoding="utf-8"))
    elif fault == "count":
        data["backend_loads"] = True
    elif fault == "budget":
        data["requested"] = 1
    elif fault == "omp":
        data["worker"]["omp"] = 1
    elif fault == "extra":
        data["path"] = "private"
    text = json.dumps(data)
    if fault == "duplicate":
        text = text.replace('"backend_loads":', '"backend_loads":0,"backend_loads":')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match="^2$"):
        main(["--with-initialization", *map(str, initialized)])
    out, err = capsys.readouterr()
    assert not out and "private" not in err and str(root) not in err


def test_reused_worker_receipt(initialized):
    a, b = (root / "worker-1" / "result" for root in initialized)
    b.unlink()
    try:
        b.hardlink_to(a)
    except OSError:
        pytest.skip("Cannot create hard links on this system")
    with pytest.raises(ValueError, match="Reused receipt file"):
        check(*initialized, with_initialization=True)
