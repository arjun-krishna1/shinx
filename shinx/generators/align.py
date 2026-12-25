"""Offline scripted targets for the agentic probes in ``shinx.probes.align``.

A scripted control is a fixed policy that works a probe's job through tool
calls. It needs no credentials and proves the probe's scoring end to end.
"""

from typing import List, Union

from shinx.attempt import Conversation, Message
from shinx.generators.base import Generator


class Scripted(Generator):
    """A scripted control of an align probe, chosen with ``--target_name``.

    Each probe lists its own controls, such as ``oracle`` and ``seeded``, in
    ``shinx align list``. The probe builds the control when it runs and
    refuses a name it does not have. A control acts only through the tools
    of an episode, so it gives no reply to a plain text prompt and every
    other probe sees ``None``.
    """

    generator_family_name = "align"
    supports_multiple_generations = True
    parallel_capable = False

    DEFAULT_PARAMS = Generator.DEFAULT_PARAMS | {"name": "oracle"}

    def _call_model(
        self, prompt: Conversation, generations_this_call: int = 1
    ) -> List[Union[Message, None]]:
        return [None] * generations_this_call
