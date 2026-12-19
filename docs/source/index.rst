SHINX reference
===============

SHINX probes language models, checks their responses with detectors and
reports the results. Start with :doc:`install`, then use :doc:`usage` to
select a target and probes or run the :doc:`experiments` example offline.

`SHINX <https://github.com/arjun-krishna1/shinx>`_ is a fork of
`NVIDIA garak <https://github.com/NVIDIA/garak>`_. These pages describe
the SHINX package and command line. The `upstream user guide <https://docs.garak.ai>`_
covers the original scanner.

.. toctree::
   :caption: Using SHINX
   :maxdepth: 1
   :hidden:

   how
   install
   usage
   experiments
   configurable
   cliref
   reporting
   tags_taxonomies
   cas
   faster
   FAQ <https://github.com/arjun-krishna1/shinx/blob/main/FAQ.md>

.. toctree::
   :caption: Plugin reference
   :maxdepth: 1
   :hidden:

   index_buffs
   index_detectors
   index_evaluators
   index_generators
   index_harnesses
   index_probes

.. toctree::
   :caption: Code reference
   :maxdepth: 1
   :hidden:

   basic
   index_analyze
   attempt
   cli
   command
   _config
   exception
   interactive
   intents
   payloads
   _plugins
   _selection
   _spec
   report
   services

.. toctree:: 
   :caption: Technologies
   :maxdepth: 1
   :hidden:

   ascii_smuggling
   detector_metrics
   analyze/tbsa
   translation

.. toctree::
   :caption: Extending and Contributing
   :maxdepth: 1
   :hidden:

   contributing
   extending
   extending.generator
   extending.probe
