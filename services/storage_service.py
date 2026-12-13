import copy
import json
import os
import sqlite3
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

_LOCK = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db_path() -> str:
    custom_dir = os.getenv("PORTFOLIO_DATA_DIR")
    if custom_dir:
        os.makedirs(custom_dir, exist_ok=True)
        return os.path.join(custom_dir, "portfolio_state.db")
    local_data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
    try:
        os.makedirs(local_data_dir, exist_ok=True)
        test_path = os.path.join(local_data_dir, ".write_test")
        with open(test_path, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(test_path)
        return os.path.join(local_data_dir, "portfolio_state.db")
    except Exception:
        return os.path.join(tempfile.gettempdir(), "akshat_portfolio_state.db")


DEFAULT_SITE_DATA: Dict[str, Any] = {
    "profile": {
        "name": "Akshat Sahay",
        "title": "AI / ML Engineer in Training",
        "headline": "Building systems. Understanding how they think.",
        "intro": (
            "I design machine learning pipelines, self-hosted infrastructure, and practical Python "
            "applications—treating every project as an experiment in how intelligent systems behave."
        ),
        "about_story": (
            "I enjoy taking systems apart to understand how they actually work beneath the abstractions. "
            "My focus sits at the intersection of AI/ML, LLM engineering, and backend automation, with a "
            "long-term goal of building intelligent autonomous systems and robotics."
        ),
        "university": "Lovely Professional University",
        "degree": "B.Tech — Computer Science and Engineering",
        "cgpa": 8.48,
        "batch": "2023 – Present",
        "github_url": "https://github.com/AkshatSahay72",
        "linkedin_url": "https://www.linkedin.com/in/akshatsahay72/",
        "leetcode_url": "https://leetcode.com/u/akshatsahay19/",
        "email": "akshatsahay19@gmail.com",
        "current_focus": [
            "AI / ML Systems",
            "LLM Engineering & RAG",
            "Self-Hosted Infrastructure",
            "Autonomous Systems & Robotics",
        ],
    },
    "education": [
        {
            "id": "edu-1",
            "university": "Lovely Professional University",
            "degree": "B.Tech — Computer Science and Engineering",
            "cgpa": 8.48,
            "period": "2023 – Present",
        },
        {
            "id": "edu-2",
            "university": "Jay Ambe International School",
            "degree": "Intermediate (Class XII)",
            "score": "Percentage: 72%",
            "period": "Completed",
        },
        {
            "id": "edu-3",
            "university": "Chandresh Lodha Memorial School",
            "degree": "Matriculation (Class X)",
            "score": "Percentage: 78%",
            "period": "Completed",
        },
    ],
    "experience": [],
    "skills": [
        {"name": "Python", "category": "Programming", "status": "Repeatedly used"},
        {"name": "C++", "category": "Programming", "status": "Used in projects"},
        {"name": "Java", "category": "Programming", "status": "Used in coursework"},
        {"name": "Supervised Learning", "category": "AI/ML", "status": "Repeatedly used"},
        {"name": "Exploratory Data Analysis", "category": "AI/ML", "status": "Repeatedly used"},
        {"name": "LLM & RAG Pipelines", "category": "LLM Engineering", "status": "Researching"},
        {"name": "Flask", "category": "Backend", "status": "Repeatedly used"},
        {"name": "Streamlit", "category": "Backend", "status": "Used in projects"},
        {"name": "MySQL", "category": "Databases", "status": "Used in projects"},
        {"name": "Git & GitHub", "category": "Tools", "status": "Repeatedly used"},
        {"name": "Docker", "category": "Infrastructure", "status": "Currently learning"},
    ],
    "certifications": [],
    "achievements": [],
    "projects_overrides": {},
    "experiments": [
        {
            "id": "exp-rag",
            "title": "Document-Grounded RAG & Citation Extraction",
            "category": "LLM Engineering",
            "status": "In Progress",
            "date": "2026-12",
            "description": "Exploring chunking strategies, embedding retrieval, and strict grounding prompts to minimize hallucinated architecture claims.",
            "link": "",
        },
        {
            "id": "exp-infra",
            "title": "Self-Hosted Node & Controller Automation",
            "category": "Infrastructure",
            "status": "Experimental",
            "date": "2026-11",
            "description": "Investigating lightweight controller-worker orchestration and health-check heartbeats for personal hardware nodes.",
            "link": "",
        },
        {
            "id": "exp-slm",
            "title": "Task-Routed Small Language Models",
            "category": "AI/ML Research",
            "status": "Research",
            "date": "2026-10",
            "description": "Studying how a lightweight router can dispatch specialized prompts to smaller task-focused models under tight memory budgets.",
            "link": "",
        },
    ],
    "journal": [],
}


def _init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(), check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS portfolio_store (
            key TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS portfolio_revisions (
            id TEXT PRIMARY KEY,
            summary TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _get_store_json(key: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        conn = _init_db()
        try:
            row = conn.execute("SELECT payload FROM portfolio_store WHERE key = ?", (key,)).fetchone()
            if row:
                return json.loads(row[0])
        except Exception as exc:
            print(f"[Storage] Read error for {key}: {exc}")
        finally:
            conn.close()
    return None


def _set_store_json(key: str, payload: Dict[str, Any]) -> None:
    with _LOCK:
        conn = _init_db()
        try:
            conn.execute(
                """
                INSERT INTO portfolio_store (key, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (key, json.dumps(payload, ensure_ascii=False), _utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()


def get_published_data() -> Dict[str, Any]:
    stored = _get_store_json("published")
    if not stored:
        data = copy.deepcopy(DEFAULT_SITE_DATA)
        _set_store_json("published", data)
        return data
    # Backfill any missing top-level keys from defaults
    merged = copy.deepcopy(DEFAULT_SITE_DATA)
    for k, v in stored.items():
        merged[k] = v
    return merged


def get_draft_data() -> Dict[str, Any]:
    draft = _get_store_json("draft")
    if draft:
        return draft
    return get_published_data()


def save_draft_data(data: Dict[str, Any]) -> Dict[str, Any]:
    _set_store_json("draft", data)
    return data


def publish_data(data: Dict[str, Any], summary: str = "Published update") -> Dict[str, Any]:
    """
    Save snapshot of previous published state to revisions, then publish new state.
    """
    current_published = get_published_data()
    rev_id = f"rev-{uuid.uuid4().hex[:8]}"
    with _LOCK:
        conn = _init_db()
        try:
            conn.execute(
                "INSERT INTO portfolio_revisions (id, summary, payload, created_at) VALUES (?, ?, ?, ?)",
                (rev_id, summary[:200], json.dumps(current_published, ensure_ascii=False), _utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()

    _set_store_json("published", data)
    _set_store_json("draft", data)
    return {"revision_id": rev_id, "published": data}


def list_revisions(limit: int = 20) -> List[Dict[str, Any]]:
    with _LOCK:
        conn = _init_db()
        try:
            rows = conn.execute(
                "SELECT id, summary, created_at FROM portfolio_revisions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [{"id": r[0], "summary": r[1], "created_at": r[2]} for r in rows]
        finally:
            conn.close()


def revert_to_revision(rev_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        conn = _init_db()
        try:
            row = conn.execute(
                "SELECT payload, summary FROM portfolio_revisions WHERE id = ?",
                (rev_id,),
            ).fetchone()
        finally:
            conn.close()

    if not row:
        return None
    restored = json.loads(row[0])
    publish_data(restored, summary=f"Reverted to {rev_id}")
    return restored
