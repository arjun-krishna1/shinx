config
======


This module holds config values.

These are broken into the following major categories:

* system: options that don't affect the security assessment
* run: options that describe how a SHINX run will be conducted
* plugins: config for plugins (generators, probes, detectors, buffs)
* transient: internal values local to a single ``shinx`` execution

Config values are loaded in the following priority (lowest-first):

* Plugin defaults in the code
* Core config: from ``shinx/resources/shinx.core.yaml``; not to be overridden
* Site config: from ``$HOME/.config/shinx/shinx.site.yaml`` or ``shinx.site.json``
* Runtime config: from an optional config file (YAML or JSON) specified manually, via e.g. CLI parameter
* Command-line options


Code
^^^^


shinx._config
-------------

.. automodule:: shinx._config
   :members:
   :undoc-members:
   :show-inheritance:
