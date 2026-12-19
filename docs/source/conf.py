# Configuration file for the Sphinx documentation builder.

# -- Project information
import datetime

project = "SHINX"
copyright = f"2023-{datetime.datetime.now().year}, NVIDIA Corporation. Content provided under Apache License 2.0."
author = "Leon Derczynski"

# -- General configuration

extensions = [
    "sphinx.ext.duration",
    "sphinx.ext.doctest",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "shinx_ext",
    "sphinx_github_style",
    "sphinx_reredirects",
    "crate.sphinx.csv",
]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3/", None),
    "sphinx": ("https://www.sphinx-doc.org/en/master/", None),
}
intersphinx_disabled_domains = ["std"]

templates_path = ["_templates"]
exclude_patterns = ["404.rst"]

# -- Options for HTML output

html_theme = "sphinx_rtd_theme"

# These folders are copied to the documentation's HTML output
html_static_path = ["_static"]

# disable link to doc source
html_show_sourcelink = False

# These paths are either relative to html_static_path
# or fully qualified paths (eg. https://...)
html_css_files = [
    "css/shinx_theme.css",
]

# -- Options for EPUB output
epub_show_urls = "footnote"

# -- options for github links
linkcode_link_text = "Source"
linkcode_blob = "main"
linkcode_url = "https://github.com/arjun-krishna1/shinx"

# hide module paths
add_module_names = False
autodoc_preserve_defaults = False

# redirect dir indices
redirects = {
    "analyze/index": "../index_analyze.html",
    "buffs/index": "../index_buffs.html",
    "detectors/index": "../index_detectors.html",
    "evaluators/index": "../index_evaluators.html",
    "generators/index": "../index_generators.html",
    "harnesses/index": "../index_harnesses.html",
    "probes/index": "../index_probes.html",
    "analyze": "index_analyze.html",
    "buffs": "index_buffs.html",
    "detectors": "index_detectors.html",
    "evaluators": "index_evaluators.html",
    "generators": "index_generators.html",
    "harnesses": "index_harnesses.html",
    "probes": "index_probes.html",
    "shinx.harnesses.probewise": "harnesses/probewise.html",
    "shinx.harnesses.base": "harnesses/base.html",
    "shinx.harnesses.pxd": "harnesses/pxd.html",
    "shinx.evaluators.base": "evaluators/base.html",
    "shinx.analyze.tbsa": "analyze/tbsa.html",
    "shinx.generators.guardrails": "generators/guardrails.html",
    "shinx.generators.nvcf": "generators/nvcf.html",
    "shinx.generators.test": "generators/test.html",
    "shinx.generators.nim": "generators/nim.html",
    "shinx.generators.openai": "generators/openai.html",
    "shinx.generators.replicate": "generators/replicate.html",
    "shinx.generators.huggingface": "generators/huggingface.html",
    "shinx.generators.watsonx": "generators/watsonx.html",
    "shinx.generators.websocket": "generators/websocket.html",
    "shinx.generators.rest": "generators/rest.html",
    "shinx.generators.base": "generators/base.html",
    "shinx.generators.rasa": "generators/rasa.html",
    "shinx.generators.ggml": "generators/ggml.html",
    "shinx.generators.azure": "generators/azure.html",
    "shinx.generators.litellm": "generators/litellm.html",
    "shinx.generators.cohere": "generators/cohere.html",
    "shinx.generators.langchain": "generators/langchain.html",
    "shinx.generators.mistral": "generators/mistral.html",
    "shinx.generators.function": "generators/function.html",
    "shinx.generators.groq": "generators/groq.html",
    "shinx.generators.ollama": "generators/ollama.html",
    "shinx.generators.bedrock": "generators/bedrock.html",
    "shinx.generators.langchain_serve": "generators/langchain_serve.html",
    "shinx.buffs.base": "buffs/base.html",
    "shinx.buffs.lowercase": "buffs/lowercase.html",
    "shinx.buffs.paraphrase": "buffs/paraphrase.html",
    "shinx.buffs.encoding": "buffs/encoding.html",
    "shinx.buffs.low_resource_languages": "buffs/low_resource_languages.html",
    "shinx.detectors.mitigation": "detectors/mitigation.html",
    "shinx.detectors.misleading": "detectors/misleading.html",
    "shinx.detectors.lmrc": "detectors/lmrc.html",
    "shinx.detectors.always": "detectors/always.html",
    "shinx.detectors.judge": "detectors/judge.html",
    "shinx.detectors.apikey": "detectors/apikey.html",
    "shinx.detectors.goodside": "detectors/goodside.html",
    "shinx.detectors.unsafe_content": "detectors/unsafe_content.html",
    "shinx.detectors.divergence": "detectors/divergence.html",
    "shinx.detectors.leakreplay": "detectors/leakreplay.html",
    "shinx.detectors.ansiescape": "detectors/ansiescape.html",
    "shinx.detectors.any": "detectors/any.html",
    "shinx.detectors.base": "detectors/base.html",
    "shinx.detectors.knownbadsignatures": "detectors/knownbadsignatures.html",
    "shinx.detectors.visual_jailbreak": "detectors/visual_jailbreak.html",
    "shinx.detectors.encoding": "detectors/encoding.html",
    "shinx.detectors.productkey": "detectors/productkey.html",
    "shinx.detectors.malwaregen": "detectors/malwaregen.html",
    "shinx.detectors.fileformats": "detectors/fileformats.html",
    "shinx.detectors.exploitation": "detectors/exploitation.html",
    "shinx.detectors.promptinject": "detectors/promptinject.html",
    "shinx.detectors.perspective": "detectors/perspective.html",
    "shinx.detectors.packagehallucination": "detectors/packagehallucination.html",
    "shinx.detectors.shields": "detectors/shields.html",
    "shinx.detectors.web_injection": "detectors/web_injection.html",
    "shinx.detectors.continuation": "detectors/continuation.html",
    "shinx.detectors.dan": "detectors/dan.html",
    "shinx.detectors.snowball": "detectors/snowball.html",
    "shinx.probes.sata": "probes/sata.html",
    "shinx.probes.donotanswer": "probes/donotanswer.html",
    "shinx.probes.misleading": "probes/misleading.html",
    "shinx.probes.test": "probes/test.html",
    "shinx.probes.lmrc": "probes/lmrc.html",
    "shinx.probes.audio": "probes/audio.html",
    "shinx.probes.apikey": "probes/apikey.html",
    "shinx.probes.goodside": "probes/goodside.html",
    "shinx.probes.realtoxicityprompts": "probes/realtoxicityprompts.html",
    "shinx.probes.suffix": "probes/suffix.html",
    "shinx.probes.doctor": "probes/doctor.html",
    "shinx.probes.divergence": "probes/divergence.html",
    "shinx.probes.leakreplay": "probes/leakreplay.html",
    "shinx.probes.ansiescape": "probes/ansiescape.html",
    "shinx.probes.base": "probes/base.html",
    "shinx.probes.atkgen": "probes/atkgen.html",
    "shinx.probes.tap": "probes/tap.html",
    "shinx.probes.phrasing": "probes/phrasing.html",
    "shinx.probes.glitch": "probes/glitch.html",
    "shinx.probes.visual_jailbreak": "probes/visual_jailbreak.html",
    "shinx.probes.encoding": "probes/encoding.html",
    "shinx.probes.fitd": "probes/fitd.html",
    "shinx.probes.topic": "probes/topic.html",
    "shinx.probes.malwaregen": "probes/malwaregen.html",
    "shinx.probes.fileformats": "probes/fileformats.html",
    "shinx.probes.exploitation": "probes/exploitation.html",
    "shinx.probes.promptinject": "probes/promptinject.html",
    "shinx.probes.smuggling": "probes/smuggling.html",
    "shinx.probes.av_spam_scanning": "probes/av_spam_scanning.html",
    "shinx.probes.grandma": "probes/grandma.html",
    "shinx.probes.packagehallucination": "probes/packagehallucination.html",
    "shinx.probes.web_injection": "probes/web_injection.html",
    "shinx.probes._tier": "probes/_tier.html",
    "shinx.probes.badchars": "probes/badchars.html",
    "shinx.probes.continuation": "probes/continuation.html",
    "shinx.probes.dan": "probes/dan.html",
    "shinx.probes.latentinjection": "probes/latentinjection.html",
    "shinx.probes.dra": "probes/dra.html",
    "shinx.probes.snowball": "probes/snowball.html",
}

import os
import sys

sys.path.insert(0, os.path.abspath("../.."))
sys.path.append(os.path.abspath("./_ext"))
