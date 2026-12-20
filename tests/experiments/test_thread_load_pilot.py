"""Offline checks of the no-inference boundary. No Torch or checkpoint required."""

from types import SimpleNamespace

import pytest

from scripts import thread_load_pilot as pilot


class Fake:
    training = False

    def parameters(self):
        return [SimpleNamespace(device=SimpleNamespace(type="cpu"))]

    def forward(self):
        pytest.fail("Executed forward")

    def generate(self):
        pytest.fail("Executed generate")


class Adapter:
    def __init__(self, name):
        self.name = name

    generate = _call_model = Fake.generate

    @property
    def _backend(self):
        return object(), Fake()


def test_cgroup_headroom(tmp_path):
    (tmp_path / "memory.max").write_text(str(8 * 2**30))
    (tmp_path / "memory.current").write_text(str(3 * 2**30))
    pilot._headroom(tmp_path)
    (tmp_path / "memory.current").write_text(str(3 * 2**30 + 1))
    with pytest.raises(ValueError):
        pilot._headroom(tmp_path)


def test_measure_once_after_loading(monkeypatch):
    events = []

    class Loading(Adapter):
        @property
        def _backend(self):
            events.append("load")
            return super()._backend

    monkeypatch.setattr(pilot, "_headroom", lambda: events.append("memory"))
    monkeypatch.setattr(
        pilot, "_measure", lambda torch, budget: events.append("measure")
    )
    pilot._load("fake", 1, None, Loading, Fake, Fake)
    assert events == ["memory", "load", "measure"]


@pytest.mark.parametrize("method", ["generate", "forward", "_call_model"])
def test_forbid_even_if_loader_swallows_failure(monkeypatch, method):
    class Broken(Adapter):
        @property
        def _backend(self):
            target = self if method == "_call_model" else Fake()
            with pytest.raises(SystemExit, match="inference"):
                getattr(target, method)()
            return super()._backend

    monkeypatch.setattr(pilot, "_headroom", lambda: None)
    monkeypatch.setattr(pilot, "_measure", lambda *args: {})
    with pytest.raises(ValueError, match="backend"):
        pilot._load("fake", 1, None, Broken, Fake, Fake)


@pytest.mark.parametrize(
    "method", ["ok", "measure", "apply_chat_template", "__call__", "encode", "tokenize"]
)
def test_scanner_instance_restored_after_load(monkeypatch, method):
    from functools import cached_property

    events = []

    class Tokens:
        def reject(self):
            pytest.fail("Unexpected tokenization")

        apply_chat_template = __call__ = encode = tokenize = reject

    class Plugin(Adapter):
        @cached_property
        def _backend(self):
            events.append(self.name)
            if method not in ("ok", "measure"):
                getattr(Tokens(), method)()
            return Tokens(), Fake()

    def measure(*args):
        if method == "measure":
            raise ValueError("Failed measurement")
        return {}

    monkeypatch.setattr(pilot, "_headroom", lambda: None)
    monkeypatch.setattr(pilot, "_measure", measure)
    instance = Plugin("nonexistent")

    def load():
        return pilot._load(
            "private",
            1,
            None,
            Plugin,
            Fake,
            Fake,
            instance=instance,
            tokenizer_base=Tokens,
        )

    if method == "ok":
        assert load() == {}
    elif method == "measure":
        with pytest.raises(ValueError):
            load()
    else:
        with pytest.raises(SystemExit, match="inference"):
            load()
    assert events == ["private"]
    assert vars(instance) == {"name": "nonexistent"}
    instance._backend = object()
    with pytest.raises(ValueError, match="fresh"):
        load()
