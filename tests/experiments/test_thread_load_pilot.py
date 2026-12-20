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
