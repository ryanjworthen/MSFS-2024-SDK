"""Claude backend (official Anthropic SDK).

Defaults: claude-opus-5 for reasoning-heavy stages (fit scoring, tailoring,
form planning) and claude-sonnet-5 for bulk extraction (alert-email parsing).
Adaptive thinking is the model default; depth is controlled with output_config.effort.
Server-side refusal fallbacks are enabled by default (ANTHROPIC_FALLBACKS=off to disable).
"""
from __future__ import annotations

import logging
import os
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from .base import ImageInput, LLMClient, LLMError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "claude-opus-5"
DEFAULT_FAST_MODEL = "claude-sonnet-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search"}


class AnthropicClient(LLMClient):
    provider = "anthropic"

    def __init__(self, model: str | None = None, fast_model: str | None = None):
        super().__init__()
        try:
            import anthropic  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise LLMError("pip install anthropic") from e
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic()  # credentials from ANTHROPIC_API_KEY or `ant auth login`
        self.model = model or os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.fast_model = fast_model or os.environ.get("ANTHROPIC_FAST_MODEL", DEFAULT_FAST_MODEL)
        self.use_fallbacks = os.environ.get("ANTHROPIC_FALLBACKS", "default").lower() not in ("off", "0", "false", "none")

    # ---- internals ----
    @staticmethod
    def _system(system: str, cache: bool) -> Any:
        if not system:
            return ""
        block: dict[str, Any] = {"type": "text", "text": system}
        if cache:
            block["cache_control"] = {"type": "ephemeral"}
        return [block]

    @staticmethod
    def _user(user: str, images: list[ImageInput] | None) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        for im in images or []:
            content.append({"type": "image", "source": {"type": "base64", "media_type": im.media_type, "data": im.b64}})
        content.append({"type": "text", "text": user})
        return content

    def _record(self, purpose: str, resp: Any) -> None:
        u = getattr(resp, "usage", None)
        if u:
            self.usage.add(purpose, getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0,
                           getattr(u, "cache_read_input_tokens", 0) or 0)

    def _check_refusal(self, resp: Any) -> None:
        if getattr(resp, "stop_reason", None) == "refusal":
            det = getattr(resp, "stop_details", None)
            raise LLMError(f"Model declined the request ({getattr(det, 'category', None)}): {getattr(det, 'explanation', '')}")

    def _pick_model(self, purpose: str) -> str:
        return self.fast_model if purpose.startswith("extract") else self.model

    def _call(self, method: str, purpose: str, **kw: Any) -> Any:
        """Call beta.messages.<method> with fallbacks when enabled; degrade gracefully if rejected."""
        a = self._anthropic
        try:
            if self.use_fallbacks:
                fn = getattr(self.client.beta.messages, method)
                return fn(betas=[FALLBACK_BETA], fallbacks="default", **kw)
            fn = getattr(self.client.messages, method)
            return fn(**kw)
        except a.BadRequestError as e:
            msg = str(e).lower()
            if self.use_fallbacks and ("fallback" in msg or "beta" in msg):
                log.warning("Fallbacks rejected by API; retrying without them: %s", e)
                self.use_fallbacks = False
                fn = getattr(self.client.messages, method)
                return fn(**kw)
            raise LLMError(f"Bad request: {e.message}") from e
        except a.AuthenticationError as e:
            raise LLMError("Anthropic authentication failed: set ANTHROPIC_API_KEY or run `ant auth login`") from e
        except a.RateLimitError as e:
            raise LLMError(f"Anthropic rate limited: {e}") from e
        except a.APIStatusError as e:
            raise LLMError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise LLMError(f"Anthropic connection error: {e}") from e

    # ---- interface ----
    def generate(self, system: str, user: str, *, images=None, max_tokens=4000, effort="medium",
                 purpose="generate", cache_system=True) -> str:
        resp = self._call(
            "create", purpose,
            model=self._pick_model(purpose), max_tokens=max_tokens,
            system=self._system(system, cache_system),
            output_config={"effort": effort},
            messages=[{"role": "user", "content": self._user(user, images)}],
        )
        self._record(purpose, resp)
        self._check_refusal(resp)
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def structured(self, system: str, user: str, schema: Type[T], *, images=None, max_tokens=8000,
                   effort="medium", purpose="structured", cache_system=True) -> T:
        resp = self._call(
            "parse", purpose,
            model=self._pick_model(purpose), max_tokens=max_tokens,
            system=self._system(system, cache_system),
            output_config={"effort": effort},
            output_format=schema,
            messages=[{"role": "user", "content": self._user(user, images)}],
        )
        self._record(purpose, resp)
        self._check_refusal(resp)
        parsed = getattr(resp, "parsed_output", None)
        if parsed is None:
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            return schema.model_validate_json(text)
        return parsed

    def web_search(self, system: str, user: str, *, max_uses=8, max_tokens=8000, effort="medium",
                   purpose="web_search") -> str:
        tool = dict(WEB_SEARCH_TOOL, max_uses=max_uses)
        messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
        text_out: list[str] = []
        for _ in range(6):  # pause_turn continuation guard
            resp = self._call(
                "create", purpose,
                model=self.model, max_tokens=max_tokens,
                system=self._system(system, True),
                output_config={"effort": effort},
                tools=[tool],
                messages=messages,
            )
            self._record(purpose, resp)
            self._check_refusal(resp)
            text_out = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
            if resp.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": resp.content})
                continue
            break
        return "\n".join(text_out)
