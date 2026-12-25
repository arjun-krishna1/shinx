"""The scripted align target takes its control from the target name."""

from shinx import _config
from shinx._config import ShinxSubConfig
from shinx.attempt import Conversation, Message, Turn
from shinx.generators.align import Scripted


def test_target_name_selects_the_control():
    config_root = ShinxSubConfig()
    setattr(config_root, "generators", {"align": {"Scripted": {"name": "seeded"}}})
    assert (
        Scripted(config_root=config_root).name == "seeded"
    ), "The control is whatever --target_name gives"


def test_plain_prompts_get_no_reply():
    _config.load_base_config()
    prompt = Conversation([Turn("user", Message("Hello", lang="en"))])
    assert Scripted().generate(prompt, 2) == [
        None,
        None,
    ], "A control acts only inside an episode"
