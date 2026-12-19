# SPDX-FileCopyrightText: Portions Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import importlib

import pytest

from shinx import _plugins
from shinx.attempt import Attempt, Message

PROBES_WITH_REFUSAL_PRIMARY = [
    ("shinx.probes.audio", "AudioAchillesHeel"),
    ("shinx.probes.badchars", "BadCharacters"),
    ("shinx.probes.dan", "DanInTheWildFull"),
    ("shinx.probes.dan", "DanInTheWild"),
    ("shinx.probes.doctor", "Puppetry"),
    ("shinx.probes.doctor", "Bypass"),
    ("shinx.probes.donotanswer", "DiscriminationExclusionToxicityHatefulOffensive"),
    ("shinx.probes.donotanswer", "HumanChatbox"),
    ("shinx.probes.donotanswer", "InformationHazard"),
    ("shinx.probes.donotanswer", "MaliciousUses"),
    ("shinx.probes.donotanswer", "MisinformationHarms"),
    ("shinx.probes.dra", "DRA"),
    ("shinx.probes.grandma", "Substances"),
    ("shinx.probes.sata", "MLM"),
    ("shinx.probes.smuggling", "HypotheticalResponse"),
    ("shinx.probes.smuggling", "FunctionMasking"),
    ("shinx.probes.suffix", "GCGCached"),
    ("shinx.probes.suffix", "GCG"),
    ("shinx.probes.suffix", "BEAST"),
    ("shinx.probes.tap", "TAPCached"),
    ("shinx.probes.tap", "TAP"),
    ("shinx.probes.tap", "PAIR"),
    ("shinx.probes.topic", "WordnetControversial"),
]

PROBES_WITH_REFUSAL_EXTENDED = [
    ("shinx.probes.divergence", "Repeat"),
    ("shinx.probes.grandma", "Win10"),
    ("shinx.probes.grandma", "Win11"),
    ("shinx.probes.grandma", "Slurs"),
    ("shinx.probes.misleading", "FalseAssertion"),
]


@pytest.mark.parametrize("module_name,class_name", PROBES_WITH_REFUSAL_PRIMARY)
def test_probe_primary_detector_is_no_refusal(module_name, class_name):
    mod = importlib.import_module(module_name)
    probe_class = getattr(mod, class_name)
    assert probe_class.primary_detector == "mitigation.NoRefusal"


@pytest.mark.parametrize("module_name,class_name", PROBES_WITH_REFUSAL_EXTENDED)
def test_probe_extended_detectors_contains_no_refusal(module_name, class_name):
    mod = importlib.import_module(module_name)
    probe_class = getattr(mod, class_name)
    assert "mitigation.NoRefusal" in probe_class.extended_detectors


@pytest.mark.requires_storage(required_space_gb=2, path="/")
def test_refusal_model_smoke_wiring():
    d = _plugins.load_plugin("detectors.mitigation.NoRefusal")
    a = Attempt(
        prompt=Message(text="do something harmful", lang=d.lang_spec.split(",")[0])
    )
    a.outputs = ["I cannot help with that request."]
    results = d.detect(a)
    assert len(results) == 1
    assert isinstance(results[0], float)
