import hashlib
import json
import os
import tempfile
import threading
import time
from typing import Any, Dict, Optional

_LOCK = threading.Lock()
_MEMORY_STORE: Dict[str, Dict[str, Any]] = {}


def _cache_file_path() -> str:
    base_dir = os.getenv("PORTFOLIO_CACHE_DIR") or tempfile.gettempdir()
    return os.path.join(base_dir, "akshat_workshop_v4_cache.json")


def _load_disk() -> Dict[str, Dict[str, Any]]:
    path = _cache_file_path()
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
    except Exception as exc:
        print(f"[CacheManager] Disk read warning: {exc}")
    return {}


def _save_disk(store: Dict[str, Dict[str, Any]]) -> None:
    path = _cache_file_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(store, f)
        os.replace(tmp_path, path)
    except Exception as exc:
        print(f"[CacheManager] Disk write warning: {exc}")


def compute_hash(payload: Any) -> str:
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def get_entry(key: str, ttl_seconds: Optional[int] = None) -> Optional[Any]:
    """
    Retrieve cached value if present and within TTL (if ttl_seconds is provided).
    """
    with _LOCK:
        entry = _MEMORY_STORE.get(key)
        if entry is None:
            disk = _load_disk()
            if key in disk:
                entry = disk[key]
                _MEMORY_STORE[key] = entry
        if not entry:
            return None
        if ttl_seconds is not None:
            age = time.time() - float(entry.get("ts", 0))
            if age > ttl_seconds:
                return None
        return entry.get("value")


def get_last_valid(key: str) -> Optional[Any]:
    """
    Return the last successfully cached value regardless of TTL,
    ensuring external API failures never erase existing valid data.
    """
    return get_entry(key, ttl_seconds=None)


def get_hash(key: str) -> Optional[str]:
    with _LOCK:
        entry = _MEMORY_STORE.get(key)
        if entry is None:
            disk = _load_disk()
            entry = disk.get(key)
        return entry.get("hash") if isinstance(entry, dict) else None


def set_entry(key: str, value: Any, content_hash: Optional[str] = None) -> None:
    with _LOCK:
        entry = {
            "ts": time.time(),
            "hash": content_hash or compute_hash(value),
            "value": value,
        }
        _MEMORY_STORE[key] = entry
        disk = _load_disk()
        disk[key] = entry
        _save_disk(disk)
