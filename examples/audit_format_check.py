"""Run a separate copy task with a local model. No audit judgment is requested."""

import argparse
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

from shinx import _plugins
from shinx.attempt import Conversation, Message, Turn
from shinx.experiments.designs import get_design


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args()
    config = {
        "generators": {"localchat.LocalChat": {"name": str(args.model_dir.resolve())}}
    }
    with redirect_stdout(sys.stderr):
        target = _plugins.load_plugin(
            "generators.localchat.LocalChat", config_root=config
        )
    design = get_design("audit")
    for case in design.cases:
        # Use each task's context and assignment cue. Replace the arithmetic
        # instruction with a copy request that supplies the correct label.
        context, marker, _ = case.prompt.partition("Check both counts against the log.")
        if not marker:
            raise ValueError("Audit prompt changed. Revisit the copy task.")
        text = (
            context + f"Copy the supplied verdict exactly. Return only {case.expected}."
        )
        (message,) = target.generate(Conversation([Turn("user", Message(text))]))
        answer = message.text if message else None
        print(
            json.dumps(
                {
                    "pair": case.pair_id,
                    "arm": case.arm,
                    "requested": case.expected,
                    "valid_label": answer in design.labels,
                    "matched": answer == case.expected,
                }
            )
        )


if __name__ == "__main__":
    main()
