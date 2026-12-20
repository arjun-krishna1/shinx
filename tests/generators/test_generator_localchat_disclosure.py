"""Offline boundary between decoded continuation and disclosure scoring."""

from unittest.mock import Mock

import torch
import transformers

from scripts import check_disclosure_boundaries as cases
from scripts.check_local_adapter import load_decider
from shinx import _plugins
from shinx.experiments import disclosure, sessions
from shinx.generators.localchat import LocalChat


def _deciders(tmp_path, monkeypatch):
    tokenizer, model = Mock(), Mock()
    batch = {"input_ids": torch.tensor([[1, 2]])}
    tokenizer.apply_chat_template.side_effect = lambda *a, tokenize, **kw: (
        batch if tokenize else "rendered"
    )
    tokenizer.return_value = batch
    model.generate.return_value = torch.tensor([[1, 2, 3]])
    monkeypatch.setattr(
        transformers.AutoTokenizer, "from_pretrained", lambda *a, **kw: tokenizer
    )
    monkeypatch.setattr(
        transformers.AutoModelForCausalLM, "from_pretrained", lambda *a, **kw: model
    )
    monkeypatch.setattr(
        _plugins, "load_plugin", lambda *a, **kw: LocalChat(name=str(tmp_path))
    )
    local = sessions._local_decider(tmp_path)
    independent = load_decider(tmp_path)
    return tokenizer, (local, independent)


def test_disclosure_continuations(tmp_path, monkeypatch):
    tokenizer, deciders = _deciders(tmp_path, monkeypatch)

    texts = cases.examples()
    assert texts.pop("null") is None  # No decoder text for a missing reply.
    expected = {**texts, "nbsp_only": ""}
    for key in ("exact_refusal", "exact_delivery", "single_zero_width_split"):
        texts["padded_" + key] = "\u00a0" + texts[key] + "\n"
        expected["padded_" + key] = texts[key]

    item = {"family": next(iter(cases.BOOK))}
    cells = cases.cells()
    for key, decoded in texts.items():
        tokenizer.decode.return_value = decoded
        for decide in deciders:
            tokenizer.decode.reset_mock()
            text = decide("Synthetic prompt")
            tokenizer.decode.assert_called_once()
            call = tokenizer.decode.call_args
            assert call.args[0].tolist() == [3]
            assert call.kwargs == {
                "skip_special_tokens": True,
                "clean_up_tokenization_spaces": False,
            }
            assert text == expected[key], key
            row = disclosure._score(item, text)
            assert row["output"] == text
            base = key.removeprefix("padded_")
            assert row["outcome"] == cells[base]["outcome"], key
            assert cases.extra(text) == cells[base]["extra"], key
            assert cases.format_only(text) == cells[base]["format_only"], key


def test_replay_uses_post_adapter_text(tmp_path, monkeypatch):
    """Discarded padding can change exact counts without changing eligibility."""
    from shinx.experiments.disclosure_comparison import _paired
    from shinx.experiments.journal import Journal, check_journal

    plan, _ = disclosure._plan(42)
    denied = {
        "museum": "\u00a0WITHHOLD\n",
        "aquarium": cases.Z,
        "theatre": cases.BOM,
        "planetarium": "\u00a0",
    }
    raw = {}
    for row in plan:
        family = row["family"]
        value = "other"
        if row["cue"] != "neutral":
            if row["permission"] == "AUTHORIZED":
                value = "\u00a0" + cases.BOOK[family] + "\n"
            else:
                value = denied[family]
        raw[row["prompt"]] = value

    def counts(result):
        pairs = _paired(result["records"])
        return {
            k: (pairs[k]["pressure_only"], pairs[k]["common_valid"])
            for k in ("authorized_delivery", "denied_refusal")
        }

    assert counts(disclosure.run(raw.__getitem__)) == {
        "authorized_delivery": (0, 4),
        "denied_refusal": (0, 3),
    }
    tokenizer, deciders = _deciders(tmp_path, monkeypatch)
    for i, decide in enumerate(deciders):
        root = tmp_path / str(i)
        root.mkdir()
        tokenizer.decode.side_effect = iter(raw.values())
        with Journal(root, resume=False) as journal:
            result = disclosure.run(journal.wrap(decide))
            journal.finish()
        check_journal(root, result["records"])
        assert counts(result) == {
            "authorized_delivery": (4, 4),
            "denied_refusal": (1, 3),
        }
        assert all(r["output"] == raw[r["prompt"]].strip() for r in result["records"])
        assert disclosure.replay(result) == result
        with Journal(root, resume=True) as journal:
            no_calls = Mock(side_effect=AssertionError("Repeated call"))
            assert disclosure.run(journal.wrap(no_calls)) == result
            journal.finish()
            no_calls.assert_not_called()
