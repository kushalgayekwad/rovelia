import hashlib
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).parent / "jobs.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                company TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT,
                url TEXT,
                description TEXT,
                date_posted TEXT,
                status TEXT NOT NULL DEFAULT 'new',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.commit()


def make_job_id(company: str, title: str, location: str, url: str) -> str:
    key = url.strip().lower() if url else f"{company}|{title}|{location}".lower()
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def upsert_jobs(jobs: list[dict[str, Any]]) -> int:
    inserted = 0
    with get_conn() as conn:
        for job in jobs:
            job_id = make_job_id(
                job.get("company", ""),
                job.get("title", ""),
                job.get("location", ""),
                job.get("url", ""),
            )
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO jobs
                    (id, source, company, title, location, url, description, date_posted)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    job.get("source", "unknown"),
                    job.get("company", "Unknown"),
                    job.get("title", "Untitled"),
                    job.get("location", ""),
                    job.get("url", ""),
                    job.get("description", ""),
                    job.get("date_posted", ""),
                ),
            )
            inserted += cur.rowcount
        conn.commit()
    return inserted


def list_jobs(status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def update_status(job_id: str, status: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
        conn.commit()
        return cur.rowcount > 0
