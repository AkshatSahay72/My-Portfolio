import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from services.cache_manager import get_last_valid, set_entry

_SYNC_STATE_KEY = "system:sync_state"
_REVIEW_QUEUE_KEY = "system:review_queue"

_DEFAULT_SOURCES = {
    "github": {"configured": True, "provenance": "verified"},
    "google_drive": {"configured": bool(os.getenv("GOOGLE_API_KEY")), "provenance": "verified"},
    "google_docs": {"configured": bool(os.getenv("GOOGLE_DOC_ID")), "provenance": "user_authored"},
    "linkedin": {"configured": False, "provenance": "imported"},
    "groq": {"configured": bool(os.getenv("GROQ_API_KEY")), "provenance": "ai_generated"},
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_sync_state() -> Dict[str, Dict[str, Any]]:
    stored = get_last_valid(_SYNC_STATE_KEY)
    state: Dict[str, Dict[str, Any]] = stored if isinstance(stored, dict) else {}
    for src, meta in _DEFAULT_SOURCES.items():
        if src not in state:
            state[src] = {
                "source": src,
                "status": "idle" if meta["configured"] else "unconfigured",
                "last_successful_sync": None,
                "last_attempted_sync": None,
                "last_error": None,
                "provenance": meta["provenance"],
            }
    return state


def record_sync_attempt(source: str, ok: bool, error_message: Optional[str] = None) -> Dict[str, Any]:
    state = _load_sync_state()
    now = _utc_now_iso()
    entry = state.get(
        source,
        {
            "source": source,
            "status": "idle",
            "last_successful_sync": None,
            "last_attempted_sync": None,
            "last_error": None,
            "provenance": "imported",
        },
    )
    entry["last_attempted_sync"] = now
    if ok:
        entry["status"] = "ok"
        entry["last_successful_sync"] = now
        entry["last_error"] = None
    else:
        entry["status"] = "degraded"
        # Keep error message concise and never expose secrets
        entry["last_error"] = (error_message or "Sync failed")[:240]
    state[source] = entry
    set_entry(_SYNC_STATE_KEY, state)
    return entry


def get_public_sync_status() -> Dict[str, Any]:
    """
    Return sanitized per-source synchronization status suitable for public telemetry.
    Never exposes tokens, credentials, or internal stack traces.
    """
    state = _load_sync_state()
    # Refresh dynamic env-configured flags
    if "google_drive" in state:
        state["google_drive"]["configured"] = bool(os.getenv("GOOGLE_API_KEY"))
    if "google_docs" in state:
        state["google_docs"]["configured"] = bool(os.getenv("GOOGLE_DOC_ID"))
    if "groq" in state:
        state["groq"]["configured"] = bool(os.getenv("GROQ_API_KEY"))
    if "github" in state:
        state["github"]["configured"] = True

    review_items = get_review_queue(status="pending")
    return {
        "sources": state,
        "pending_review_count": len(review_items),
        "checked_at": _utc_now_iso(),
    }


def with_retry(
    fn: Callable[[], Any],
    max_retries: int = 2,
    base_delay: float = 0.4,
) -> Any:
    """
    Execute fn with exponential backoff retries on transient exceptions.
    """
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(base_delay * (2 ** attempt))
    if last_exc:
        raise last_exc
    return None


def get_review_queue(status: Optional[str] = None) -> List[Dict[str, Any]]:
    items = get_last_valid(_REVIEW_QUEUE_KEY)
    if not isinstance(items, list):
        return []
    if status:
        return [i for i in items if i.get("status") == status]
    return items


def add_review_item(
    source: str,
    category: str,
    payload: Dict[str, Any],
    reason: str,
) -> Dict[str, Any]:
    items = get_review_queue()
    item = {
        "id": f"rev-{uuid.uuid4().hex[:8]}",
        "source": source,
        "category": category,
        "payload": payload,
        "reason": reason,
        "status": "pending",
        "created_at": _utc_now_iso(),
    }
    items.append(item)
    set_entry(_REVIEW_QUEUE_KEY, items)
    return item


def resolve_review_item(item_id: str, decision: str) -> Optional[Dict[str, Any]]:
    if decision not in {"approved", "rejected"}:
        return None
    items = get_review_queue()
    updated = None
    for item in items:
        if item.get("id") == item_id:
            item["status"] = decision
            item["resolved_at"] = _utc_now_iso()
            updated = item
            break
    if updated:
        set_entry(_REVIEW_QUEUE_KEY, items)
    return updated
