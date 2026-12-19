shinx.generators.localchat
==========================

.. automodule:: shinx.generators.localchat
   :members:
   :undoc-members:
   :show-inheritance:

Use ``--target_type localchat.LocalChat --target_name /absolute/path/to/model``
with a trusted, complete local checkpoint. The adapter disables remote code
and downloads. It requests one greedy response per decision, capped at 12 new
tokens. It decodes only the continuation, omits special tokens and strips
surrounding whitespace. Additional words and punctuation remain for scoring.
