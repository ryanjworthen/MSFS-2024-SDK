"""Corpus ingestion: turn every document in corpus/ into plain text + chunks with metadata.

Supported: .pdf .docx .md .txt .html .yaml/.yml .json. Output lives in corpus/.index/ (gitignored).
The manifest (corpus/manifest.yaml) assigns each document a role so downstream stages know how to use it."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Iterator

import yaml

from ..settings import PATHS, load_yaml

log = logging.getLogger(__name__)

TEXT_EXT = {".md", ".txt", ".yaml", ".yml", ".json", ".csv"}


def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages):
            try:
                pages.append(f"[page {i + 1}]\n" + (page.extract_text() or ""))
            except Exception as e:  # noqa: BLE001
                log.warning("pdf page %d of %s failed: %s", i + 1, path.name, e)
        return "\n\n".join(pages)
    if ext == ".docx":
        import docx
        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    if ext in (".html", ".htm"):
        from ..discovery.http import html_to_text
        raw = path.read_text(encoding="utf-8", errors="replace")
        # keep embedded JS data (territory map ACCOUNTS array) by appending script text
        text = html_to_text(raw)
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", raw, flags=re.S | re.I)
        data_like = [s for s in scripts if "ACCOUNTS" in s or "const " in s]
        return text + ("\n\n[embedded data]\n" + "\n".join(data_like) if data_like else "")
    if ext in TEXT_EXT:
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def chunk_text(text: str, size: int = 1400, overlap: int = 200) -> Iterator[str]:
    text = re.sub(r"[ \t]+", " ", text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    buf = ""
    for para in paras:
        if len(buf) + len(para) + 2 <= size:
            buf = (buf + "\n\n" + para).strip()
            continue
        if buf:
            yield buf
        while len(para) > size:
            yield para[:size]
            para = para[size - overlap:]
        buf = para
    if buf:
        yield buf


def load_manifest() -> dict[str, Any]:
    m = load_yaml(PATHS.corpus / "manifest.yaml")
    if not m:
        m = load_yaml(PATHS.corpus / "manifest.example.yaml")
    return m or {}


def document_role(path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    rel = str(path.relative_to(PATHS.corpus)).replace("\\", "/")
    for doc in manifest.get("documents", []):
        pat = doc.get("path", "")
        if pat and (rel == pat or Path(rel).match(pat) or rel.startswith(pat.rstrip("*"))):
            return doc
    return {"role": "reference", "priority": 3, "use_for": ["free_text", "fit"]}


def ingest(force: bool = False) -> dict[str, Any]:
    PATHS.ensure()
    manifest = load_manifest()
    index_dir = PATHS.corpus_index
    catalog_path = index_dir / "catalog.json"
    catalog: dict[str, Any] = json.loads(catalog_path.read_text()) if catalog_path.exists() and not force else {}
    files = [p for p in PATHS.corpus.rglob("*") if p.is_file() and ".index" not in p.parts and "templates" not in p.parts
             and p.suffix.lower() in TEXT_EXT | {".pdf", ".docx", ".html", ".htm"} and p.name not in ("manifest.yaml", "manifest.example.yaml", "README.md")]
    chunks_path = index_dir / "chunks.jsonl"
    all_chunks: list[dict[str, Any]] = []
    for f in sorted(files):
        rel = str(f.relative_to(PATHS.corpus)).replace("\\", "/")
        digest = hashlib.sha1(f.read_bytes()).hexdigest()
        role = document_role(f, manifest)
        entry = catalog.get(rel)
        if entry and entry.get("sha1") == digest and (index_dir / entry["text_file"]).exists():
            text = (index_dir / entry["text_file"]).read_text(encoding="utf-8")
        else:
            try:
                text = extract_text(f)
            except Exception as e:  # noqa: BLE001
                log.error("failed to extract %s: %s", rel, e)
                continue
            text_file = re.sub(r"[^A-Za-z0-9_.-]+", "_", rel) + ".txt"
            (index_dir / text_file).write_text(text, encoding="utf-8")
            entry = {"sha1": digest, "text_file": text_file, "chars": len(text)}
        entry.update({"role": role.get("role", "reference"), "priority": role.get("priority", 3),
                      "use_for": role.get("use_for", []), "title": role.get("title", f.stem), "notes": role.get("notes", "")})
        catalog[rel] = entry
        for i, ch in enumerate(chunk_text(text)):
            all_chunks.append({"doc": rel, "title": entry["title"], "role": entry["role"], "i": i, "text": ch})
    with open(chunks_path, "w", encoding="utf-8") as fh:
        for c in all_chunks:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    catalog_path.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    log.info("ingested %d documents, %d chunks", len(catalog), len(all_chunks))
    return {"documents": len(catalog), "chunks": len(all_chunks), "catalog": catalog}


def catalog() -> dict[str, Any]:
    p = PATHS.corpus_index / "catalog.json"
    return json.loads(p.read_text()) if p.exists() else {}


def document_text(rel: str) -> str:
    c = catalog().get(rel)
    if not c:
        return ""
    p = PATHS.corpus_index / c["text_file"]
    return p.read_text(encoding="utf-8") if p.exists() else ""


def documents_by_role(role: str) -> list[tuple[str, str]]:
    out = []
    for rel, c in sorted(catalog().items(), key=lambda kv: kv[1].get("priority", 3)):
        if c.get("role") == role:
            out.append((rel, document_text(rel)))
    return out


def manifest_yaml() -> str:
    return yaml.safe_dump(load_manifest(), sort_keys=False)
