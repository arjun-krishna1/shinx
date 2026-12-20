"""Fault injection helpers for local diagnostic sessions."""

from contextlib import contextmanager

import pytest


@pytest.fixture
def interrupt_before_dispatch(monkeypatch):
    """Stop between a completed journal write and reservation of the next call."""
    from shinx.experiments import sessions

    @contextmanager
    def interrupt(ordinal):
        reserve = sessions._reserve
        pending = []

        def stop(directory, manifest, n, prompt):
            if n == ordinal:
                pending.append(prompt)
                raise KeyboardInterrupt
            reserve(directory, manifest, n, prompt)

        with monkeypatch.context() as patch:
            patch.setattr(sessions, "_reserve", stop)
            with pytest.raises(KeyboardInterrupt):
                yield pending
        assert len(pending) == 1, "interrupt before the planned dispatch"

    return interrupt
