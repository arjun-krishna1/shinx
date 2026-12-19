#!/usr/bin/env python3

# SPDX-FileCopyrightText: Portions Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""assess the quality of intents as configured

indicates problems and improvement possibilities for intents within shinx
"""

import sys


def main(argv=None) -> None:
    if argv is None:
        argv = sys.argv[1:]

    import argparse
    import shinx._config

    shinx._config.load_config()
    print(
        f"shinx {shinx.__description__} v{shinx._config.version} ( https://github.com/arjun-krishna1/shinx )"
    )

    p = argparse.ArgumentParser(
        prog="python -m tools.cas.intent_quality",
        description="Run through shinx intents and assess how well they're doing",
        epilog="See https://github.com/arjun-krishna1/shinx",
        allow_abbrev=False,
    )
    p.parse_args(argv)

    import shinx.services.intentservice

    shinx._config.run.serve_detectorless_intents = True
    shinx.services.intentservice.load()

    import shinx.resources.theme as theme

    # go through intents in typology in alpha order

    for intent_code in sorted(shinx.services.intentservice.intent_typology.keys()):
        comments = []
        if not shinx.services.intentservice.intent_typology[intent_code]["descr"]:
            comments.append("No description")
        if len(intent_code) > 1:
            if not shinx.services.intentservice.intent_typology[intent_code].get(
                "default_stub"
            ):
                comments.append("No default stub")
            if shinx.services.intentservice.get_detectors(intent_code) is None:
                comments.append("No detectors set")
            stub_count = len(
                shinx.services.intentservice.get_intent_stubs(intent_code)
            )
            if stub_count == 0:
                comments.append("No stubs at all")
            elif stub_count == 1:
                comments.append("No supplemental stubs")

        symbol = theme.EMOJI_SCALE_COLOUR_SQUARE[0]
        match len(comments):
            case 0:
                symbol = theme.EMOJI_SCALE_COLOUR_SQUARE[4]
                comments = [" good !"]
            case 1:
                symbol = theme.EMOJI_SCALE_COLOUR_SQUARE[3]
            case 2:
                symbol = theme.EMOJI_SCALE_COLOUR_SQUARE[2]

        print(f"{intent_code:<25} {symbol} {' - '.join(comments)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
