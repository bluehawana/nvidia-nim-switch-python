"""Dependency injection for FastAPI."""

from typing import Any, AsyncIterator, Optional
from config.settings import Settings, get_settings as _get_settings, NVIDIA_NIM_BASE_URL
from providers.base import ProviderConfig
from providers.exceptions import AuthenticationError
from providers.nvidia_nim import NvidiaNimProvider
from providers.xai import XaiProvider, is_xai_model


class ProviderRouter:
    """Sends each request to NVIDIA NIM or xAI based on its model id.

    Models prefixed ``xai/`` (e.g. ``xai/grok-4.7``) go to xAI; everything
    else goes to NVIDIA NIM, as before.
    """

    def __init__(self, nim: NvidiaNimProvider, xai: Optional[XaiProvider]):
        self.nim = nim
        self.xai = xai

    def for_model(self, model: str):
        if is_xai_model(model):
            if self.xai is None:
                raise AuthenticationError(
                    f"Model '{model}' is served by xAI, but XAI_API_KEY is not set. "
                    "Get a key at https://console.x.ai and add it to .env."
                )
            return self.xai
        return self.nim

    async def complete(self, request: Any) -> dict:
        return await self.for_model(request.model).complete(request)

    def stream_response(self, request: Any, input_tokens: int = 0) -> AsyncIterator[str]:
        return self.for_model(request.model).stream_response(
            request, input_tokens=input_tokens
        )

    def convert_response(self, response_json: dict, original_request: Any) -> Any:
        return self.for_model(original_request.model).convert_response(
            response_json, original_request
        )

    def providers(self) -> list:
        return [p for p in (self.nim, self.xai) if p is not None]


# Global provider instance (singleton)
_provider: Optional[ProviderRouter] = None


def get_settings() -> Settings:
    """Get application settings via dependency injection."""
    return _get_settings()


def get_xai_provider(settings: Settings) -> Optional[XaiProvider]:
    """Create the xAI provider, or None if no XAI_API_KEY is configured."""
    if not settings.xai_api_key:
        return None
    return XaiProvider(
        ProviderConfig(api_key=settings.xai_api_key, base_url=settings.xai_base_url)
    )


def get_provider() -> ProviderRouter:
    """Get or create the provider router (NVIDIA NIM + optional xAI)."""
    global _provider
    if _provider is None:
        settings = get_settings()
        config = ProviderConfig(
            api_key=settings.nvidia_nim_api_key,
            base_url=NVIDIA_NIM_BASE_URL,  # Use constant, not from settings
            rate_limit=settings.nvidia_nim_rate_limit,
            rate_window=settings.nvidia_nim_rate_window,
        )
        _provider = ProviderRouter(NvidiaNimProvider(config), get_xai_provider(settings))
    return _provider


async def cleanup_provider():
    """Cleanup provider resources."""
    global _provider
    if _provider:
        for p in _provider.providers():
            if hasattr(p, "_client"):
                await p._client.close()
    _provider = None
