"""SQLite persistence: postings, assessments, decisions, applications, events, follow-ups.

Single-file database in state/ (gitignored). Designed to be trivially portable:
copy the file, or persist it between GitHub Actions runs with actions/cache.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from .models import AppStatus, Decision, FitAssessment, JobPosting, RuleResult, now_iso
from .settings import PATHS

SCHEMA = """
CREATE TABLE IF NOT EXISTS postings (
    id TEXT PRIMARY KEY,
    source TEXT, company TEXT, title TEXT, location TEXT, remote INTEGER,
    url TEXT, apply_url TEXT, posted_at TEXT, description TEXT, req_id TEXT,
    raw TEXT, discovered_at TEXT, last_seen_at TEXT
);
CREATE TABLE IF NOT EXISTS seen_urls (url TEXT PRIMARY KEY, posting_id TEXT, seen_at TEXT);
CREATE TABLE IF NOT EXISTS rule_results (posting_id TEXT PRIMARY KEY, data TEXT, computed_at TEXT);
CREATE TABLE IF NOT EXISTS assessments (posting_id TEXT PRIMARY KEY, data TEXT, model TEXT, computed_at TEXT);
CREATE TABLE IF NOT EXISTS decisions (posting_id TEXT PRIMARY KEY, tier TEXT, priority TEXT, fit_score INTEGER, action TEXT, data TEXT, computed_at TEXT);
CREATE TABLE IF NOT EXISTS applications (
    posting_id TEXT PRIMARY KEY, status TEXT, package_dir TEXT,
    submitted_at TEXT, updated_at TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, kind TEXT, posting_id TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT, posting_id TEXT, step TEXT, due_at TEXT, done_at TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_postings_company ON postings(company);
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else PATHS.db
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    # ---- postings ----
    def upsert_posting(self, p: JobPosting) -> bool:
        """Insert posting; return True if it is new (not seen before by id or url)."""
        with self.tx() as c:
            existing = c.execute("SELECT id, description FROM postings WHERE id=?", (p.id,)).fetchone()
            url_seen = c.execute("SELECT posting_id FROM seen_urls WHERE url=?", (p.url,)).fetchone()
            if existing:
                # refresh last_seen and keep the longer description
                desc = p.description if len(p.description or "") > len(existing["description"] or "") else existing["description"]
                c.execute("UPDATE postings SET last_seen_at=?, description=? WHERE id=?", (now_iso(), desc, p.id))
                c.execute("INSERT OR IGNORE INTO seen_urls(url, posting_id, seen_at) VALUES (?,?,?)", (p.url, p.id, now_iso()))
                return False
            if url_seen:
                return False
            c.execute(
                "INSERT INTO postings(id, source, company, title, location, remote, url, apply_url, posted_at, description, req_id, raw, discovered_at, last_seen_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (p.id, p.source, p.company, p.title, p.location, int(p.remote), p.url, p.apply_url, p.posted_at,
                 p.description, p.req_id, json.dumps(p.raw, default=str)[:20000], p.discovered_at, now_iso()),
            )
            c.execute("INSERT OR IGNORE INTO seen_urls(url, posting_id, seen_at) VALUES (?,?,?)", (p.url, p.id, now_iso()))
            c.execute("INSERT OR IGNORE INTO applications(posting_id, status, updated_at) VALUES (?,?,?)", (p.id, AppStatus.DISCOVERED.value, now_iso()))
            return True

    def get_posting(self, posting_id: str) -> Optional[JobPosting]:
        row = self._conn.execute("SELECT * FROM postings WHERE id=? OR id LIKE ?", (posting_id, posting_id + "%")).fetchone()
        return self._row_to_posting(row) if row else None

    def update_description(self, posting_id: str, description: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE postings SET description=? WHERE id=?", (description, posting_id))

    def postings(self, status: str | None = None, limit: int = 200) -> list[JobPosting]:
        q = "SELECT p.* FROM postings p JOIN applications a ON a.posting_id=p.id"
        args: tuple = ()
        if status:
            q += " WHERE a.status=?"
            args = (status,)
        q += " ORDER BY p.discovered_at DESC LIMIT ?"
        rows = self._conn.execute(q, args + (limit,)).fetchall()
        return [self._row_to_posting(r) for r in rows]

    @staticmethod
    def _row_to_posting(row: sqlite3.Row) -> JobPosting:
        d = dict(row)
        d["remote"] = bool(d.get("remote"))
        try:
            d["raw"] = json.loads(d.get("raw") or "{}")
        except Exception:
            d["raw"] = {}
        d.pop("last_seen_at", None)
        return JobPosting(**{k: v for k, v in d.items() if k in JobPosting.model_fields and v is not None})

    # ---- scoring ----
    def save_rule_result(self, posting_id: str, r: RuleResult) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO rule_results(posting_id, data, computed_at) VALUES (?,?,?)",
                      (posting_id, r.model_dump_json(), now_iso()))

    def save_assessment(self, posting_id: str, a: FitAssessment, model: str) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO assessments(posting_id, data, model, computed_at) VALUES (?,?,?,?)",
                      (posting_id, a.model_dump_json(), model, now_iso()))

    def get_assessment(self, posting_id: str) -> Optional[FitAssessment]:
        row = self._conn.execute("SELECT data FROM assessments WHERE posting_id=?", (posting_id,)).fetchone()
        return FitAssessment.model_validate_json(row["data"]) if row else None

    def save_decision(self, d: Decision) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO decisions(posting_id, tier, priority, fit_score, action, data, computed_at) VALUES (?,?,?,?,?,?,?)",
                      (d.posting_id, d.tier.value, d.priority.value, d.fit_score, d.action, d.model_dump_json(), d.computed_at))

    def get_decision(self, posting_id: str) -> Optional[Decision]:
        row = self._conn.execute("SELECT data FROM decisions WHERE posting_id=?", (posting_id,)).fetchone()
        return Decision.model_validate_json(row["data"]) if row else None

    def unscored_posting_ids(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT p.id FROM postings p LEFT JOIN decisions d ON d.posting_id=p.id WHERE d.posting_id IS NULL ORDER BY p.discovered_at"
        ).fetchall()
        return [r["id"] for r in rows]

    # ---- applications ----
    def set_status(self, posting_id: str, status: AppStatus, notes: str = "", package_dir: str | None = None) -> None:
        with self.tx() as c:
            row = c.execute("SELECT notes FROM applications WHERE posting_id=?", (posting_id,)).fetchone()
            prev = (row["notes"] or "") if row else ""
            new_notes = (prev + "\n" if prev and notes else prev) + (f"[{now_iso()}] {notes}" if notes else "")
            submitted_at = now_iso() if status == AppStatus.SUBMITTED else None
            c.execute(
                "INSERT INTO applications(posting_id, status, package_dir, submitted_at, updated_at, notes) VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(posting_id) DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at, notes=excluded.notes,"
                " package_dir=COALESCE(excluded.package_dir, applications.package_dir),"
                " submitted_at=COALESCE(excluded.submitted_at, applications.submitted_at)",
                (posting_id, status.value, package_dir, submitted_at, now_iso(), new_notes),
            )

    def get_application(self, posting_id: str) -> Optional[dict[str, Any]]:
        row = self._conn.execute("SELECT * FROM applications WHERE posting_id=?", (posting_id,)).fetchone()
        return dict(row) if row else None

    def applications(self, statuses: list[str] | None = None) -> list[dict[str, Any]]:
        q = ("SELECT a.*, p.company, p.title, p.location, p.url, d.tier, d.priority, d.fit_score FROM applications a"
             " JOIN postings p ON p.id=a.posting_id LEFT JOIN decisions d ON d.posting_id=a.posting_id")
        args: tuple = ()
        if statuses:
            q += " WHERE a.status IN (%s)" % ",".join("?" * len(statuses))
            args = tuple(statuses)
        q += " ORDER BY a.updated_at DESC"
        return [dict(r) for r in self._conn.execute(q, args).fetchall()]

    # ---- events / followups / kv ----
    def log(self, kind: str, posting_id: str | None = None, **payload: Any) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO events(ts, kind, posting_id, payload) VALUES (?,?,?,?)",
                      (now_iso(), kind, posting_id, json.dumps(payload, default=str)[:20000]))

    def events(self, kind: str | None = None, since_hours: float | None = None, limit: int = 500) -> list[dict[str, Any]]:
        q, args = "SELECT * FROM events", []
        conds = []
        if kind:
            conds.append("kind=?"); args.append(kind)
        if since_hours:
            conds.append("ts>=?"); args.append((datetime.now(timezone.utc) - timedelta(hours=since_hours)).isoformat(timespec="seconds"))
        if conds:
            q += " WHERE " + " AND ".join(conds)
        q += " ORDER BY id DESC LIMIT ?"; args.append(limit)
        out = []
        for r in self._conn.execute(q, args).fetchall():
            d = dict(r)
            try:
                d["payload"] = json.loads(d["payload"] or "{}")
            except Exception:
                pass
            out.append(d)
        return out

    def schedule_followups(self, posting_id: str, steps: list[tuple[str, int]]) -> None:
        """steps: list of (step_name, days_after_now)."""
        with self.tx() as c:
            c.execute("DELETE FROM followups WHERE posting_id=? AND done_at IS NULL", (posting_id,))
            for step, days in steps:
                due = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
                c.execute("INSERT INTO followups(posting_id, step, due_at) VALUES (?,?,?)", (posting_id, step, due))

    def due_followups(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT f.*, p.company, p.title, p.url FROM followups f JOIN postings p ON p.id=f.posting_id"
            " WHERE f.done_at IS NULL AND f.due_at<=? ORDER BY f.due_at", (now_iso(),)).fetchall()
        return [dict(r) for r in rows]

    def complete_followup(self, followup_id: int, notes: str = "") -> None:
        with self.tx() as c:
            c.execute("UPDATE followups SET done_at=?, notes=? WHERE id=?", (now_iso(), notes, followup_id))

    def kv_get(self, k: str, default: str | None = None) -> str | None:
        row = self._conn.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return row["v"] if row else default

    def kv_set(self, k: str, v: str) -> None:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO kv(k, v) VALUES (?,?)", (k, v))

    def stats(self) -> dict[str, int]:
        out = {}
        for r in self._conn.execute("SELECT status, COUNT(*) n FROM applications GROUP BY status").fetchall():
            out[r["status"]] = r["n"]
        out["postings_total"] = self._conn.execute("SELECT COUNT(*) FROM postings").fetchone()[0]
        return out
