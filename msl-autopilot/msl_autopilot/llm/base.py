"""Provider-agnostic LLM interface.

Two concrete backends ship: Anthropic (Claude) and OpenAI (ChatGPT models).
Every pipeline stage talks to this interface only, so switching provider is a
one-line environment change (LLM_PROVIDER=anthropic|openai).
"""
from __future__ import annotations

import base64
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Type, TypeVar

from pydantic import BaseModel

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


@dataclass
class ImageInput:
    data: bytes
    media_type: str = "image/png"

    @property
    def b64(self) -> str:
        return base64.standard_b64encode(self.data).decode("ascii")


@dataclass
class LLMUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)

    def add(self, purpose: str, inp: int, out: int, cached: int = 0) -> None:
        self.calls += 1
        self.input_tokens += inp
        self.output_tokens += out
        self.cached_tokens += cached
        self.by_purpose[purpose] = self.by_purpose.get(purpose, 0) + 1


class LLMClient(ABC):
    """Minimal surface the pipeline needs: text, structured JSON, web-search-grounded text, vision."""

    provider: str = "abstract"
    model: str = ""
    usage: LLMUsage

    def __init__(self) -> None:
        self.usage = LLMUsage()

    @abstractmethod
    def generate(self, system: str, user: str, *, images: list[ImageInput] | None = None,
                 max_tokens: int = 4000, effort: str = "medium", purpose: str = "generate",
                 cache_system: bool = True) -> str:
        """Free-form text completion."""

    @abstractmethod
    def structured(self, system: str, user: str, schema: Type[T], *, images: list[ImageInput] | None = None,
                   max_tokens: int = 8000, effort: str = "medium", purpose: str = "structured",
                   cache_system: bool = True) -> T:
        """Completion validated against a pydantic model."""

    @abstractmethod
    def web_search(self, system: str, user: str, *, max_uses: int = 8, max_tokens: int = 8000,
                   effort: str = "medium", purpose: str = "web_search") -> str:
        """Text answer grounded in the provider's server-side web search tool."""

    # ---- helpers shared by backends ----
    def structured_via_text(self, system: str, user: str, schema: Type[T], **kw: Any) -> T:
        """Fallback for backends without native structured output: ask for JSON and validate."""
        json_schema = json.dumps(schema.model_json_schema(), indent=None)
        sys2 = system + "\n\nRespond with a single JSON object that validates against this JSON schema and nothing else:\n" + json_schema
        text = self.generate(sys2, user, **kw)
        return schema.model_validate_json(_extract_json(text))

    def describe(self) -> str:
        return f"{self.provider}:{self.model}"


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1:
        return text[start:end + 1]
    return text


class LLMError(RuntimeError):
    pass
