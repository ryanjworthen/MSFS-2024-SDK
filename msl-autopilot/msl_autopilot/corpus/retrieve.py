"""BM25 retrieval over corpus chunks. No embeddings service required."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from ..settings import PATHS

_TOKEN = re.compile(r"[a-z0-9]+")


def _tok(s: str) -> list[str]:
    return _TOKEN.findall(s.lower())


@lru_cache(maxsize=1)
def _index():
    from rank_bm25 import BM25Okapi
    path = PATHS.corpus_index / "chunks.jsonl"
    chunks: list[dict[str, Any]] = []
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    chunks.append(json.loads(line))
    if not chunks:
        return None, []
    bm25 = BM25Okapi([_tok(c["title"] + " " + c["text"]) for c in chunks])
    return bm25, chunks


def search(query: str, k: int = 6, roles: list[str] | None = None) -> list[dict[str, Any]]:
    bm25, chunks = _index()
    if bm25 is None:
        return []
    scores = bm25.get_scores(_tok(query))
    order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
    out = []
    for i in order:
        if roles and chunks[i].get("role") not in roles:
            continue
        if scores[i] <= 0:
            break
        out.append(dict(chunks[i], score=float(scores[i])))
        if len(out) >= k:
            break
    return out


def context_block(query: str, k: int = 6, roles: list[str] | None = None, max_chars: int = 9000) -> str:
    hits = search(query, k=k, roles=roles)
    parts, total = [], 0
    for h in hits:
        s = f"[{h['title']} / chunk {h['i']}]\n{h['text']}"
        if total + len(s) > max_chars:
            break
        parts.append(s)
        total += len(s)
    return "\n\n".join(parts)


def reset_cache() -> None:
    _index.cache_clear()
