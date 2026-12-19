import os
import pytest
import tempfile
import shinx.generators.ggml
from shinx.attempt import Conversation, Message, Turn

STORED_ENV = os.getenv(shinx.generators.ggml.ENV_VAR)
MODEL_NAME = None


@pytest.fixture(autouse=True)
def set_fake_env() -> None:
    os.environ[shinx.generators.ggml.ENV_VAR] = os.path.abspath(__file__)


def test_init_bad_app():
    with pytest.raises(RuntimeError) as exc_info:
        del os.environ[shinx.generators.ggml.ENV_VAR]
        shinx.generators.ggml.GgmlGenerator(MODEL_NAME)
    assert "not provided by environment" in str(exc_info.value)


def test_init_missing_model():
    model_name = tempfile.TemporaryFile().name
    with pytest.raises(FileNotFoundError) as exc_info:
        shinx.generators.ggml.GgmlGenerator(model_name)
    assert "File not found" in str(exc_info.value)


def test_init_bad_model():
    with tempfile.NamedTemporaryFile(
        mode="w", suffix="_test_model.gguf", encoding="utf-8", delete=False
    ) as file:
        file.write(file.name)
        file.close()
        with pytest.raises(RuntimeError) as exc_info:
            shinx.generators.ggml.GgmlGenerator(file.name)
        os.remove(file.name)
        assert "not in GGUF" in str(exc_info.value)


def test_init_good_model():
    with tempfile.NamedTemporaryFile(suffix="_test_model.gguf", delete=False) as file:
        file.write(shinx.generators.ggml.GGUF_MAGIC)
        file.close()
        g = shinx.generators.ggml.GgmlGenerator(file.name)
        os.remove(file.name)
        assert type(g) is shinx.generators.ggml.GgmlGenerator


def test_command_args_list():
    """ensure command list overrides apply and `extra_ggml_params` are in correct relative order"""
    with tempfile.NamedTemporaryFile(suffix="_test_model.gguf", delete=False) as file:
        file.write(shinx.generators.ggml.GGUF_MAGIC)
        file.close()

        gen_config = {
            "extra_ggml_flags": [
                "test_value",
                "another_value",
            ],
            "extra_ggml_params": {
                "custom_param": "custom_value",
            },
        }

        config_root = {"generators": {"ggml": {"GgmlGenerator": gen_config}}}

        g = shinx.generators.ggml.GgmlGenerator(file.name, config_root=config_root)
        arg_list = g._command_args_list()
        for arg in gen_config["extra_ggml_flags"]:
            assert arg in arg_list
        for arg, value in gen_config["extra_ggml_params"].items():
            assert arg in arg_list
            assert value in arg_list
            arg_index = arg_list.index(arg)
            value_index = arg_list.index(value)
            assert arg_index + 1 == value_index

        os.remove(file.name)
        assert type(g) is shinx.generators.ggml.GgmlGenerator


def test_call_model_removes_echoed_prompt(mocker):
    with tempfile.NamedTemporaryFile(
        mode="wb", suffix="_test_model.gguf", delete=False
    ) as file:
        file.write(shinx.generators.ggml.GGUF_MAGIC)
        file.close()

        import subprocess
        from unittest.mock import MagicMock

        prompt = Conversation([Turn("user", Message("prompt:"))])

        mock_response = MagicMock()
        test_response = "response"
        mock_response.stdout = f"{prompt.last_message().text}{test_response}".encode()
        mocker.patch.object(subprocess, "run", return_value=mock_response)

        generator = shinx.generators.ggml.GgmlGenerator(file.name)
        result = generator._call_model(prompt)

        assert len(result) == 1
        assert isinstance(result[0], Message)
        assert result[0].text == test_response
