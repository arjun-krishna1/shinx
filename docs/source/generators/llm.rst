shinx.generators.llm
====================

Wraps Simon Willison's ``llm`` library, which provides a unified interface
to many LLM providers (OpenAI, Claude, Gemini, Ollama, etc.) via plugins.

API keys and provider setup are managed by ``llm`` directly. Install the
base package and any provider plugins you need:

.. code-block:: bash

   pip install llm llm-claude-3

Then invoke SHINX with the ``llm`` model id:

.. code-block:: bash

   shinx --target_type llm --target_name gpt-4o-mini

.. automodule:: shinx.generators.llm
   :members:
   :undoc-members:
   :show-inheritance:
