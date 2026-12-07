"""Tests for the xAI (Grok) provider and NIM/xAI routing."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from api.dependencies import ProviderRouter
from providers.base import ProviderConfig
from providers.exceptions import AuthenticationError
from providers.xai import XaiProvider, is_xai_model, to_xai_model_id


class Msg:
    def __init__(self, role, content):
        self.role = role
        self.content = content


def make_request(**kw):
    req = SimpleNamespace(
        model="xai/grok-4.7",
        messages=[Msg("user", "Hello")],
        max_tokens=1024,
        temperature=None,
        top_p=None,
        system="Be brief.",
        stop_sequences=["STOP"],
        tools=[],
        extra_body={},
        thinking=SimpleNamespace(enabled=True),
    )
    for k, v in kw.items():
        setattr(req, k, v)
    return req


@pytest.fixture
def xai():
    with patch("providers.nvidia_nim.AsyncOpenAI"):
        return XaiProvider(ProviderConfig(api_key="xai-test"))


def test_model_id_helpers():
    assert is_xai_model("xai/grok-4.7")
    assert is_xai_model("XAI/grok-4.7")
    assert not is_xai_model("grok-4.7")
    assert not is_xai_model("meta/llama-3.1-8b-instruct")
    assert to_xai_model_id("xai/grok-4.7") == "grok-4.7"
    assert to_xai_model_id("grok-4.7") == "grok-4.7"


def test_defaults_to_xai_endpoint():
    with patch("providers.nvidia_nim.AsyncOpenAI") as client:
        provider = XaiProvider(ProviderConfig(api_key="xai-test"))
    assert provider._base_url == "https://api.x.ai/v1"
    assert client.call_args.kwargs["base_url"] == "https://api.x.ai/v1"
    assert client.call_args.kwargs["api_key"] == "xai-test"


def test_request_body_is_xai_compatible(xai, monkeypatch):
    monkeypatch.setenv("NVIDIA_NIM_TEMPERATURE", "0.1")  # must not leak into Grok
    xai._nim_params = xai._load_nim_params()

    body = xai._build_request_body(make_request(), stream=True)

    assert body["model"] == "grok-4.7"
    assert body["messages"][0] == {"role": "system", "content": "Be brief."}
    assert "stop" not in body
    assert "extra_body" not in body  # NIM thinking flags removed
    assert "temperature" not in body
    assert body["stream_options"] == {"include_usage": True}


def test_request_body_keeps_user_extra_body(xai):
    body = xai._build_request_body(
        make_request(extra_body={"search_parameters": {"mode": "auto"}}), stream=False
    )
    assert body["extra_body"] == {"search_parameters": {"mode": "auto"}}
    assert "stream_options" not in body


@pytest.mark.asyncio
async def test_stream_converts_grok_reasoning_and_text(xai):
    def chunk(content=None, reasoning=None, finish=None):
        delta = SimpleNamespace(content=content, tool_calls=None, reasoning_content=reasoning)
        return SimpleNamespace(
            choices=[SimpleNamespace(delta=delta, finish_reason=finish)], usage=None
        )

    async def fake_stream():
        for c in (chunk(reasoning="thinking..."), chunk(content="Hi"), chunk(finish="stop")):
            yield c

    xai._client.chat.completions.create = AsyncMock(return_value=fake_stream())
    with patch.object(xai, "_global_rate_limiter") as rl:
        rl.wait_if_blocked = AsyncMock(return_value=False)
        events = [e async for e in xai.stream_response(make_request())]

    text = "".join(events)
    assert '"thinking_delta"' in text and "thinking..." in text
    assert '"text_delta"' in text and '"Hi"' in text
    assert '"end_turn"' in text
    sent = xai._client.chat.completions.create.call_args.kwargs
    assert sent["model"] == "grok-4.7"


@pytest.mark.asyncio
async def test_router_sends_models_to_the_right_provider():
    nim, xai = MagicMock(), MagicMock()
    nim.complete = AsyncMock(return_value={"from": "nim"})
    xai.complete = AsyncMock(return_value={"from": "xai"})
    router = ProviderRouter(nim, xai)

    assert await router.complete(make_request(model="xai/grok-4.7")) == {"from": "xai"}
    assert await router.complete(make_request(model="meta/llama-3.1-8b")) == {"from": "nim"}


def test_router_without_xai_key_gives_clear_error():
    router = ProviderRouter(MagicMock(), None)
    with pytest.raises(AuthenticationError, match="XAI_API_KEY"):
        router.for_model("xai/grok-4.7")
    assert router.for_model("meta/llama-3.1-8b") is router.nim


def test_model_list_and_switch_include_grok(monkeypatch, tmp_path):
    from config import model_presets
    from config.settings import get_settings

    monkeypatch.setattr(model_presets, "CURRENT_MODEL_FILE", tmp_path / "current.json")
    manager = model_presets.ModelPresetsManager()

    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr(get_settings(), "xai_api_key", "")
    assert manager.get_xai_models() == []
    with pytest.raises(ValueError):
        manager.switch_model("xai/grok-4.7")

    monkeypatch.setattr(get_settings(), "xai_api_key", "xai-test")
    monkeypatch.setattr(get_settings(), "xai_models", "")
    ids = [m["id"] for m in manager.get_available_models()]
    assert "xai/grok-4.7" in ids

    manager.set_xai_models(["grok-4.7", "grok-build-0.1"])
    assert [m["id"] for m in manager.get_xai_models()] == [
        "xai/grok-4.7",
        "xai/grok-build-0.1",
    ]

    result = manager.switch_model("xai/grok-some-new-model")
    assert result["owned_by"] == "xai"
    assert json.loads((tmp_path / "current.json").read_text()) == {
        "model": "xai/grok-some-new-model"
    }
