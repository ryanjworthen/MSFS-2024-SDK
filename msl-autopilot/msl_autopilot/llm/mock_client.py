"""Deterministic offline backend for tests and dry runs (no network, no keys)."""
from __future__ import annotations

from typing import Any, Callable, Type, TypeVar

from pydantic import BaseModel

from .base import LLMClient

T = TypeVar("T", bound=BaseModel)


class MockLLM(LLMClient):
    provider = "mock"
    model = "mock"

    def __init__(self, text_fn: Callable[[str, str], str] | None = None,
                 structured_fn: Callable[[str, str, Type[BaseModel]], BaseModel] | None = None):
        super().__init__()
        self.text_fn = text_fn or (lambda s, u: "MOCK RESPONSE")
        self.structured_fn = structured_fn
        self.calls: list[dict[str, Any]] = []

    def generate(self, system, user, *, images=None, max_tokens=4000, effort="medium", purpose="generate", cache_system=True) -> str:
        self.calls.append({"purpose": purpose, "system": system, "user": user})
        self.usage.add(purpose, len(system) // 4 + len(user) // 4, 50)
        return self.text_fn(system, user)

    def structured(self, system, user, schema: Type[T], *, images=None, max_tokens=8000, effort="medium", purpose="structured", cache_system=True) -> T:
        self.calls.append({"purpose": purpose, "system": system, "user": user, "schema": schema.__name__})
        self.usage.add(purpose, len(system) // 4 + len(user) // 4, 100)
        if self.structured_fn:
            return self.structured_fn(system, user, schema)  # type: ignore[return-value]
        return schema.model_validate(_default_instance(schema))

    def web_search(self, system, user, *, max_uses=8, max_tokens=8000, effort="medium", purpose="web_search") -> str:
        self.calls.append({"purpose": purpose, "system": system, "user": user})
        return self.text_fn(system, user)


def _default_instance(schema: Type[BaseModel]) -> dict[str, Any]:
    """Build a minimal valid instance from the schema's required fields."""
    out: dict[str, Any] = {}
    for name, f in schema.model_fields.items():
        if not f.is_required():
            continue
        ann = f.annotation
        origin = getattr(ann, "__origin__", None)
        if ann is str:
            out[name] = ""
        elif ann is bool:
            out[name] = False
        elif ann is int:
            out[name] = 0
        elif ann is float:
            out[name] = 0.0
        elif origin is list:
            out[name] = []
        elif isinstance(ann, type) and issubclass(ann, BaseModel):
            out[name] = _default_instance(ann)
        else:
            out[name] = None
    return out
