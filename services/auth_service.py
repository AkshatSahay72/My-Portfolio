import os
import secrets
import time
from functools import wraps
from typing import Dict, List, Tuple

from flask import jsonify, request, session
from werkzeug.security import check_password_hash

_LOGIN_ATTEMPTS: Dict[str, List[float]] = {}
MAX_ATTEMPTS = 5
WINDOW_SECONDS = 900  # 15 minutes


def is_auth_configured() -> bool:
    return bool(
        os.getenv("ADMIN_PASSWORD_HASH")
        or os.getenv("ADMIN_PASSWORD")
        or os.getenv("PORTFOLIO_ADMIN_TOKEN")
    )


def verify_admin_password(submitted: str) -> bool:
    """
    Verify submitted password against ADMIN_PASSWORD_HASH (preferred) or
    ADMIN_PASSWORD / PORTFOLIO_ADMIN_TOKEN using constant-time comparison.
    """
    if not submitted:
        return False

    pw_hash = os.getenv("ADMIN_PASSWORD_HASH")
    if pw_hash:
        try:
            if check_password_hash(pw_hash, submitted):
                return True
        except Exception:
            pass

    plain = os.getenv("ADMIN_PASSWORD") or os.getenv("PORTFOLIO_ADMIN_TOKEN")
    if plain and secrets.compare_digest(submitted, plain):
        return True

    return False


def check_rate_limit(client_ip: str) -> Tuple[bool, int]:
    now = time.time()
    attempts = [t for t in _LOGIN_ATTEMPTS.get(client_ip, []) if now - t < WINDOW_SECONDS]
    _LOGIN_ATTEMPTS[client_ip] = attempts
    if len(attempts) >= MAX_ATTEMPTS:
        return False, 0
    return True, MAX_ATTEMPTS - len(attempts)


def record_failed_attempt(client_ip: str) -> None:
    now = time.time()
    attempts = [t for t in _LOGIN_ATTEMPTS.get(client_ip, []) if now - t < WINDOW_SECONDS]
    attempts.append(now)
    _LOGIN_ATTEMPTS[client_ip] = attempts


def clear_attempts(client_ip: str) -> None:
    _LOGIN_ATTEMPTS.pop(client_ip, None)


def is_manage_authenticated() -> bool:
    if not is_auth_configured():
        return False
    header_token = request.headers.get("X-Admin-Token")
    token_secret = os.getenv("PORTFOLIO_ADMIN_TOKEN") or os.getenv("ADMIN_PASSWORD")
    if header_token and token_secret and secrets.compare_digest(header_token, token_secret):
        return True
    if session.get("is_admin") is True:
        exp = float(session.get("admin_exp", 0))
        if exp > time.time():
            return True
        session.clear()
    return False


def require_manage_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_auth_configured():
            return jsonify({"ok": False, "error": "Admin authentication is not configured."}), 503
        if not is_manage_authenticated():
            return jsonify({"ok": False, "error": "Unauthorized"}), 401
        if request.method in {"POST", "PUT", "DELETE"}:
            header_token = request.headers.get("X-Admin-Token")
            if not header_token:
                csrf = request.headers.get("X-CSRF-Token") or (request.get_json(silent=True) or {}).get("csrf_token")
                if not csrf or not session.get("csrf_token") or not secrets.compare_digest(str(csrf), str(session.get("csrf_token"))):
                    return jsonify({"ok": False, "error": "Invalid CSRF token"}), 403
        return fn(*args, **kwargs)
    return wrapper
