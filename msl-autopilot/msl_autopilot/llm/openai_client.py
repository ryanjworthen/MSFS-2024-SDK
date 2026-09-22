"""ChatGPT backend (official OpenAI SDK, Responses API).

Set OPENAI_MODEL to the model you want (default gpt-5). Structured output uses
responses.parse with a pydantic model; web search uses the built-in web_search tool.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from .base import ImageInput, LLMClient, LLMError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "gpt-5"
DEFAULT_FAST_MODEL = "gpt-5-mini"
EFFORT_MAP = {"low": "low", "medium": "medium", "high": "high", "xhigh": "high", "max": "high"}


class OpenAIClient(LLMClient):
    provider = "openai"

    def __init__(self, model: str | None = None, fast_model: str | None = None):
        super().__init__()
        try:
            import openai  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise LLMError("pip install openai") from e
        import openai

        self._openai = openai
        self.client = openai.OpenAI()  # OPENAI_API_KEY from environment
        self.model = model or os.environ.get("OPENAI_MODEL", DEFAULT_MODEL)
        self.fast_model = fast_model or os.environ.get("OPENAI_FAST_MODEL", DEFAULT_FAST_MODEL)

    @staticmethod
    def _input(user: str, images: list[ImageInput] | None) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        for im in images or []:
            content.append({"type": "input_image", "image_url": f"data:{im.media_type};base64,{im.b64}"})
        content.append({"type": "input_text", "text": user})
        return [{"role": "user", "content": content}]

    def _record(self, purpose: str, resp: Any) -> None:
        u = getattr(resp, "usage", None)
        if u:
            cached = 0
            det = getattr(u, "input_tokens_details", None)
            if det is not None:
                cached = getattr(det, "cached_tokens", 0) or 0
            self.usage.add(purpose, getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0, cached)

    def _pick_model(self, purpose: str) -> str:
        return self.fast_model if purpose.startswith("extract") else self.model

    def _reasoning(self, effort: str) -> dict[str, str]:
        return {"effort": EFFORT_MAP.get(effort, "medium")}

    def _wrap(self, fn, **kw):
        o = self._openai
        try:
            return fn(**kw)
        except o.AuthenticationError as e:
            raise LLMError("OpenAI authentication failed: set OPENAI_API_KEY") from e
        except o.RateLimitError as e:
            raise LLMError(f"OpenAI rate limited: {e}") from e
        except o.BadRequestError as e:
            # Some models reject the reasoning parameter; retry once without it.
            if "reasoning" in kw and "reasoning" in str(e).lower():
                kw.pop("reasoning")
                return fn(**kw)
            raise LLMError(f"OpenAI bad request: {e}") from e
        except o.APIStatusError as e:
            raise LLMError(f"OpenAI API error {e.status_code}: {e}") from e
        except o.APIConnectionError as e:
            raise LLMError(f"OpenAI connection error: {e}") from e

    def generate(self, system: str, user: str, *, images=None, max_tokens=4000, effort="medium",
                 purpose="generate", cache_system=True) -> str:
        resp = self._wrap(
            self.client.responses.create,
            model=self._pick_model(purpose), instructions=system or None,
            input=self._input(user, images), max_output_tokens=max_tokens,
            reasoning=self._reasoning(effort),
        )
        self._record(purpose, resp)
        return resp.output_text or ""

    def structured(self, system: str, user: str, schema: Type[T], *, images=None, max_tokens=8000,
                   effort="medium", purpose="structured", cache_system=True) -> T:
        resp = self._wrap(
            self.client.responses.parse,
            model=self._pick_model(purpose), instructions=system or None,
            input=self._input(user, images), max_output_tokens=max_tokens,
            reasoning=self._reasoning(effort), text_format=schema,
        )
        self._record(purpose, resp)
        parsed = getattr(resp, "output_parsed", None)
        if parsed is None:
            return schema.model_validate_json(resp.output_text or "{}")
        return parsed

    def web_search(self, system: str, user: str, *, max_uses=8, max_tokens=8000, effort="medium",
                   purpose="web_search") -> str:
        resp = self._wrap(
            self.client.responses.create,
            model=self.model, instructions=system or None,
            input=self._input(user, None), max_output_tokens=max_tokens,
            reasoning=self._reasoning(effort),
            tools=[{"type": "web_search"}], max_tool_calls=max_uses,
        )
        self._record(purpose, resp)
        return resp.output_text or ""
