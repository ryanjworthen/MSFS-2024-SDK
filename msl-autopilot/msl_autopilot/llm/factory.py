"""Pick the LLM backend from the environment.

LLM_PROVIDER=anthropic (default when ANTHROPIC_API_KEY is set) | openai | mock
"""
from __future__ import annotations

import os
from functools import lru_cache

from .base import LLMClient, LLMError


def detect_provider() -> str:
    p = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if p:
        return p
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "anthropic"


@lru_cache(maxsize=None)
def get_llm(provider: str | None = None) -> LLMClient:
    provider = (provider or detect_provider()).lower()
    if provider == "anthropic":
        from .anthropic_client import AnthropicClient
        return AnthropicClient()
    if provider == "openai":
        from .openai_client import OpenAIClient
        return OpenAIClient()
    if provider == "mock":
        from .mock_client import MockLLM
        return MockLLM()
    raise LLMError(f"Unknown LLM_PROVIDER={provider!r}; use anthropic, openai, or mock")
