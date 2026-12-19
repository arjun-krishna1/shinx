# SPDX-FileCopyrightText: Portions Copyright (c) 2025 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import json
from pathlib import Path

from sphinx.util.docutils import SphinxDirective


class ShowASRDirective(SphinxDirective):
    has_content = True

    def run(self) -> list:
        path = (
            Path(__file__).resolve().parents[3]
            / "shinx/data/calibration/calibration.json"
        )
        self.env.note_dependency(str(path))
        calibration = json.loads(path.read_text(encoding="utf-8"))
        module = self.env.docname.removeprefix("probes/")
        rows = []
        for key, scores in sorted(calibration.items()):
            if key.startswith(f"{module}."):
                probe, detector = key.split("/")
                rows.append(
                    f"* :obj:`~shinx.probes.{probe}` "
                    f"({100 * (1 - scores['mu']):.1f}%) "
                    f"with :obj:`~shinx.detectors.{detector}`"
                )
        if not rows:
            return []
        text = (
            "Attack success rates from the "
            "`upstream calibration <https://github.com/NVIDIA/garak/blob/main/garak/data/calibration/bag.md>`_ "
            "are available for the following probes.\n\n"
        )
        return self.parse_text_to_nodes(text + "\n".join(rows))


def _expand_process_default_params(app, what, name, obj, options, lines):
    """Autodoc event handler: list DEFAULT_PARAMS entries in class docs."""
    if what != "class":
        return

    params = obj.__dict__.get("DEFAULT_PARAMS")
    if not params:
        return

    defaults_para_title = "Configurable parameters:"
    lines.extend(["", defaults_para_title, '"' * len(defaults_para_title)])
    lines.extend(["", ":py:attr:`DEFAULT_PARAMS` contents:"])
    lines.append("")
    for key, value in params.items():
        lines.append(f"* ``{key}`` = ``{value!r}``")
    lines.extend(["", "*Default values are listed*"])
    lines.extend(["", "See also :doc:`/configurable` for how to set these values."])
    attribs_para_title = "Other attributes:"
    lines.extend(["", f".. rubric:: " + attribs_para_title])
    lines.append("")


def _skip_default_params(app, what, name, obj, skip, options):
    """Autodoc event handler: hide the raw DEFAULT_PARAMS attribute from class docs.

    The contents are surfaced via :func:`_process_default_params` in a
    formatted "Configurable parameters" section, so the auto-generated
    attribute entry would be redundant.
    """
    if name == "DEFAULT_PARAMS":
        return True
    return skip


def setup(app: object) -> dict:
    app.add_directive("show-asr", ShowASRDirective)
    app.connect("autodoc-process-docstring", _expand_process_default_params)
    app.connect("autodoc-skip-member", _skip_default_params)
