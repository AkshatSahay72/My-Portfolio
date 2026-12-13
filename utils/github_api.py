import base64
import os
import time
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

GITHUB_API_BASE = "https://api.github.com"
PROJECTS_CACHE_TTL = 600  # 10 minutes
REPO_DETAIL_CACHE_TTL = 1800  # 30 minutes

_CACHE: Dict[str, Tuple[float, Any]] = {}


def _cache_get(key: str, ttl: int) -> Optional[Any]:
    entry = _CACHE.get(key)
    if not entry:
        return None
    ts, value = entry
    if time.time() - ts > ttl:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.time(), value)


def _github_headers() -> Dict[str, str]:
    """
    Build common GitHub API headers.

    - Always send Accept + User-Agent as required by GitHub.
    - Optionally include an Authorization header when GITHUB_TOKEN is set.
    """
    token = os.getenv("GITHUB_TOKEN")
    user_agent = os.getenv("GITHUB_USER_AGENT", "akshat-portfolio/1.0")

    headers: Dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "User-Agent": user_agent,
    }

    if token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        print(
            "[GitHub] Warning: GITHUB_TOKEN not configured; "
            "unauthenticated requests may hit rate limits."
        )

    return headers


def _serialize_repo(repo: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": repo.get("name"),
        "description": repo.get("description"),
        "html_url": repo.get("html_url"),
        "homepage": repo.get("homepage"),
        "language": repo.get("language"),
        "topics": repo.get("topics") or [],
        "stargazers_count": repo.get("stargazers_count", 0) or 0,
        "forks_count": repo.get("forks_count", 0) or 0,
        "default_branch": repo.get("default_branch") or "main",
        "visibility": repo.get("visibility") or ("private" if repo.get("private") else "public"),
        "archived": bool(repo.get("archived", False)),
        "updated_at": repo.get("updated_at"),
        "pushed_at": repo.get("pushed_at"),
        "open_issues_count": repo.get("open_issues_count", 0) or 0,
    }


def get_projects(username: str, force_refresh: bool = False) -> List[Dict[str, Any]]:
    """
    Fetch non-fork public repositories for the given user from GitHub.
    Cached for PROJECTS_CACHE_TTL seconds to avoid rate-limit exhaustion.
    """
    cache_key = f"projects:{username}"
    if not force_refresh:
        cached = _cache_get(cache_key, PROJECTS_CACHE_TTL)
        if cached is not None:
            return cached

    url = f"{GITHUB_API_BASE}/users/{username}/repos"
    params = {
        "per_page": 100,
        "sort": "pushed",
        "direction": "desc",
    }

    headers = _github_headers()

    try:
        resp = requests.get(url, headers=headers, params=params, timeout=10)
    except requests.RequestException as exc:
        print(f"[GitHub] Request error when fetching repos: {exc}")
        return []

    remaining = resp.headers.get("X-RateLimit-Remaining")
    limit = resp.headers.get("X-RateLimit-Limit")
    reset = resp.headers.get("X-RateLimit-Reset")
    print(
        f"[GitHub] GET {url} status={resp.status_code} "
        f"remaining={remaining} limit={limit} reset={reset}"
    )

    if resp.status_code != 200:
        body_preview = resp.text[:500]
        print(f"[GitHub] Repo API error body snippet: {body_preview}")
        return []

    try:
        data = resp.json()
    except ValueError as exc:
        print(f"[GitHub] Failed to decode repo JSON: {exc}")
        return []

    repos: List[Dict[str, Any]] = []
    for repo in data:
        if repo.get("fork"):
            continue
        repos.append(_serialize_repo(repo))

    # Sort by stars then recent activity (pushed_at), both descending
    repos.sort(
        key=lambda r: (
            r.get("stargazers_count", 0),
            r.get("pushed_at") or "",
        ),
        reverse=True,
    )

    _cache_set(cache_key, repos)
    return repos


def get_github_stats(username: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Aggregate repository statistics and user profile information.
    """
    cache_key = f"stats:{username}"
    if not force_refresh:
        cached = _cache_get(cache_key, PROJECTS_CACHE_TTL)
        if cached is not None:
            return cached

    repos = get_projects(username, force_refresh=force_refresh)
    repo_count = len(repos)
    total_stars = sum(r.get("stargazers_count", 0) for r in repos)

    languages = [r.get("language") for r in repos if r.get("language")]
    top_language = None
    if languages:
        counts = Counter(languages)
        top_language = counts.most_common(1)[0][0]

    last_commit = None
    dates = []
    for r in repos:
        pushed = r.get("pushed_at")
        if pushed:
            try:
                dt = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
                dates.append(dt)
            except Exception:
                continue
    if dates:
        last_commit = max(dates).isoformat()

    user_url = f"{GITHUB_API_BASE}/users/{username}"
    try:
        user_resp = requests.get(
            user_url,
            headers=_github_headers(),
            timeout=10,
        )
    except requests.RequestException as exc:
        print(f"[GitHub] Request error when fetching user: {exc}")
        user = {}
    else:
        remaining = user_resp.headers.get("X-RateLimit-Remaining")
        limit = user_resp.headers.get("X-RateLimit-Limit")
        reset = user_resp.headers.get("X-RateLimit-Reset")
        print(
            f"[GitHub] GET {user_url} status={user_resp.status_code} "
            f"remaining={remaining} limit={limit} reset={reset}"
        )

        if user_resp.status_code != 200:
            print(
                "[GitHub] User API error body snippet:",
                user_resp.text[:500],
            )
            user = {}
        else:
            try:
                user = user_resp.json()
            except ValueError as exc:
                print(f"[GitHub] Failed to decode user JSON: {exc}")
                user = {}

    stats = {
        "repositories": repo_count,
        "stars": total_stars,
        "top_language": top_language or "N/A",
        "last_commit": last_commit,
        "followers": user.get("followers"),
        "following": user.get("following"),
        "public_repos": user.get("public_repos"),
        "created_at": user.get("created_at"),
    }
    _cache_set(cache_key, stats)
    return stats


def get_repo_details(
    username: str, repo_name: str, force_refresh: bool = False
) -> Dict[str, Any]:
    """
    Fetch detailed metadata for a single repository.
    Returns {'ok': True, 'repo': ...} or {'ok': False, 'error': ..., 'status': ...}.
    """
    cache_key = f"repo_detail:{username}/{repo_name}"
    if not force_refresh:
        cached = _cache_get(cache_key, REPO_DETAIL_CACHE_TTL)
        if cached is not None:
            return cached

    url = f"{GITHUB_API_BASE}/repos/{username}/{repo_name}"
    try:
        resp = requests.get(url, headers=_github_headers(), timeout=10)
    except requests.RequestException as exc:
        return {"ok": False, "error": f"Network error reaching GitHub: {exc}", "status": 502}

    if resp.status_code == 404:
        return {"ok": False, "error": "Repository not found or is private.", "status": 404}
    if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
        return {"ok": False, "error": "GitHub API rate limit exceeded. Try again later.", "status": 429}
    if resp.status_code != 200:
        return {"ok": False, "error": f"GitHub API returned HTTP {resp.status_code}.", "status": resp.status_code}

    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "error": "Invalid JSON returned by GitHub.", "status": 502}

    result = {"ok": True, "repo": _serialize_repo(data)}
    _cache_set(cache_key, result)
    return result


def get_repo_readme(
    username: str, repo_name: str, force_refresh: bool = False
) -> Dict[str, Any]:
    """
    Fetch and decode the repository README using GitHub's /readme endpoint
    (handles different filenames/extensions automatically).
    """
    cache_key = f"repo_readme:{username}/{repo_name}"
    if not force_refresh:
        cached = _cache_get(cache_key, REPO_DETAIL_CACHE_TTL)
        if cached is not None:
            return cached

    url = f"{GITHUB_API_BASE}/repos/{username}/{repo_name}/readme"
    try:
        resp = requests.get(url, headers=_github_headers(), timeout=10)
    except requests.RequestException as exc:
        return {"found": False, "content": "", "filename": None, "html_url": None, "reason": str(exc)}

    if resp.status_code == 404:
        result = {
            "found": False,
            "content": "",
            "filename": None,
            "html_url": None,
            "reason": "No README file found in this repository.",
        }
        _cache_set(cache_key, result)
        return result

    if resp.status_code != 200:
        return {
            "found": False,
            "content": "",
            "filename": None,
            "html_url": None,
            "reason": f"GitHub README lookup returned HTTP {resp.status_code}.",
        }

    try:
        data = resp.json()
    except ValueError:
        return {
            "found": False,
            "content": "",
            "filename": None,
            "html_url": None,
            "reason": "Invalid JSON from GitHub README endpoint.",
        }

    raw_content = data.get("content") or ""
    encoding = data.get("encoding")
    decoded = ""
    if raw_content and encoding == "base64":
        try:
            decoded = base64.b64decode(raw_content).decode("utf-8", errors="replace")
        except Exception as exc:
            decoded = ""
            print(f"[GitHub] Failed to decode README base64 for {repo_name}: {exc}")
    else:
        decoded = raw_content

    result = {
        "found": bool(decoded.strip()),
        "content": decoded,
        "filename": data.get("name"),
        "html_url": data.get("html_url"),
        "reason": None if decoded.strip() else "README file is empty.",
    }
    _cache_set(cache_key, result)
    return result


def get_repo_tree(
    username: str, repo_name: str, default_branch: str = "main", force_refresh: bool = False
) -> List[str]:
    """
    Fetch repository file paths (up to 120 entries) to ground architecture and source file references.
    """
    cache_key = f"repo_tree:{username}/{repo_name}:{default_branch}"
    if not force_refresh:
        cached = _cache_get(cache_key, REPO_DETAIL_CACHE_TTL)
        if cached is not None:
            return cached

    url = f"{GITHUB_API_BASE}/repos/{username}/{repo_name}/git/trees/{default_branch}"
    try:
        resp = requests.get(
            url,
            headers=_github_headers(),
            params={"recursive": "1"},
            timeout=10,
        )
    except requests.RequestException:
        return []

    if resp.status_code != 200:
        return []

    try:
        data = resp.json()
    except ValueError:
        return []

    ignored_prefixes = (".git/", "node_modules/", "__pycache__/", ".venv/", "venv/")
    files: List[str] = []
    for item in data.get("tree", []):
        if item.get("type") != "blob":
            continue
        path = item.get("path") or ""
        if any(path.startswith(prefix) or f"/{prefix}" in path for prefix in ignored_prefixes):
            continue
        files.append(path)
        if len(files) >= 120:
            break

    _cache_set(cache_key, files)
    return files
