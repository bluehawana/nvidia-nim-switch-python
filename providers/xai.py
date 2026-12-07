"""xAI (Grok) provider.

xAI serves an OpenAI-compatible Chat Completions API at https://api.x.ai/v1,
so this provider reuses the NVIDIA NIM pipeline (Anthropic -> OpenAI request
conversion, streaming to Anthropic SSE, tool calls, reasoning output) and only
changes the endpoint, the key and the request body.

Grok models are addressed with an ``xai/`` prefix, e.g. ``xai/grok-4.7``, so
they never collide with NIM model ids. The prefix is stripped before the
request is sent to xAI.
"""

import logging
import os
from typing import Any, Dict

from .base import ProviderConfig
from .nvidia_nim import NvidiaNimProvider

logger = logging.getLogger(__name__)

XAI_BASE_URL = "https://api.x.ai/v1"
XAI_MODEL_PREFIX = "xai/"

# NIM-specific extra_body keys added for "thinking" requests. xAI does not
# accept them; Grok reasoning models return reasoning_content on their own.
_NIM_ONLY_EXTRA_KEYS = ("thinking", "reasoning_split", "chat_template_kwargs")


def is_xai_model(model: str) -> bool:
    """True if the model id should be routed to xAI."""
    return bool(model) and model.lower().startswith(XAI_MODEL_PREFIX)


def to_xai_model_id(model: str) -> str:
    """Strip the ``xai/`` routing prefix to get the id xAI expects."""
    return model[len(XAI_MODEL_PREFIX) :] if is_xai_model(model) else model


class XaiProvider(NvidiaNimProvider):
    """Grok models through xAI's OpenAI-compatible API."""

    def __init__(self, config: ProviderConfig):
        config = config.model_copy(
            update={
                "api_key": config.api_key or os.getenv("XAI_API_KEY", ""),
                "base_url": config.base_url
                or os.getenv("XAI_BASE_URL", XAI_BASE_URL),
            }
        )
        super().__init__(config)

    def _load_nim_params(self) -> Dict[str, Any]:
        # NVIDIA_NIM_* sampling defaults are tuned for NIM; don't apply them to Grok.
        return {}

    def _build_request_body(self, request_data: Any, stream: bool = False) -> dict:
        body = super()._build_request_body(request_data, stream=stream)
        body["model"] = to_xai_model_id(body["model"])

        # Grok reasoning models reject stop sequences.
        body.pop("stop", None)

        extra = body.get("extra_body")
        if extra:
            for key in _NIM_ONLY_EXTRA_KEYS:
                extra.pop(key, None)
            if not extra:
                body.pop("extra_body")

        if stream:
            # Ask for usage in the final chunk so output token counts are exact.
            body["stream_options"] = {"include_usage": True}
        return body

    async def list_models(self) -> list[str]:
        """Model ids available to this API key, from GET /v1/models."""
        page = await self._client.models.list()
        return sorted(m.id for m in page.data)
