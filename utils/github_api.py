import base64
import os
import re
import time
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

GITHUB_API_BASE = "https://api.github.com"
PROJECTS_CACHE_TTL = 600  # 10 minutes
REPO_DETAIL_CACHE_TTL = 1800  # 30 minutes

_CACHE: Dict[str, Tuple[float, Any]] = {}

_BLOCKED_DEMO_DOMAINS = {
    "github.com",
    "www.github.com",
    "raw.githubusercontent.com",
    "gist.github.com",
    "shields.io",
    "img.shields.io",
    "badge.fury.io",
    "linkedin.com",
    "www.linkedin.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "youtu.be",
    "colab.research.google.com",
    "drive.google.com",
}

_KNOWN_HOSTING_SUFFIXES = (
    ".vercel.app",
    ".streamlit.app",
    ".onrender.com",
    ".netlify.app",
    ".herokuapp.com",
    ".github.io",
    ".pages.dev",
    ".hf.space",
    ".railway.app",
    "akshatsahay.space",
)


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


def _normalize_external_url(raw_url: Optional[str]) -> Optional[str]:
    if not raw_url or not isinstance(raw_url, str):
        return None
    candidate = raw_url.strip().rstrip(").,;\"'")
    if not candidate:
        return None
    if not candidate.startswith(("http://", "https://")):
        if "." in candidate and " " not in candidate:
            candidate = f"https://{candidate}"
        else:
            return None
    try:
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return None
        host = parsed.netloc.lower().split(":")[0]
        if host in _BLOCKED_DEMO_DOMAINS:
            return None
        return candidate
    except Exception:
        return None


def extract_verified_demo_url(repo: Dict[str, Any], readme_content: str = "") -> Optional[str]:
    """
    Extract a verified live demo URL from repository homepage or explicit
    live/demo/deployment links in the README. Never treats GitHub repo URLs
    or arbitrary external links as live demos.
    """
    homepage_url = _normalize_external_url(repo.get("homepage"))
    if homepage_url:
        return homepage_url

    if not readme_content:
        return None

    # 1. Explicit markdown links with demo/live/app/deploy labels
    md_links = re.findall(r"\[([^\]]{1,60})\]\((https?://[^\s\)]+)\)", readme_content, re.IGNORECASE)
    for label, url in md_links:
        label_lower = label.lower()
        if any(kw in label_lower for kw in ("live demo", "demo", "live app", "website", "deployed", "try it", "preview", "app")):
            normalized = _normalize_external_url(url)
            if normalized:
                return normalized

    # 2. Lines mentioning demo/live/deployment with a URL
    for line in readme_content.splitlines():
        line_lower = line.lower()
        if any(kw in line_lower for kw in ("live demo", "demo:", "live:", "deployed at", "deployment", "website:")):
            urls = re.findall(r"https?://[^\s\)\]>\"']+", line)
            for u in urls:
                normalized = _normalize_external_url(u)
                if normalized:
                    return normalized

    # 3. Known deployment hosting domains in README
    all_urls = re.findall(r"https?://[^\s\)\]>\"']+", readme_content)
    for u in all_urls:
        normalized = _normalize_external_url(u)
        if not normalized:
            continue
        host = urlparse(normalized).netloc.lower().split(":")[0]
        if any(host.endswith(suffix) or host == suffix for suffix in _KNOWN_HOSTING_SUFFIXES):
            return normalized

    return None


def _serialize_repo(
    repo: Dict[str, Any],
    readme_available: Optional[bool] = None,
    demo_url: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "name": repo.get("name"),
        "description": (repo.get("description") or "").strip() or None,
        "html_url": repo.get("html_url"),
        "homepage": repo.get("homepage"),
        "demo_url": demo_url,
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
        "readme_available": readme_available,
    }


def _fetch_raw_non_fork_repos(username: str, force_refresh: bool = False) -> List[Dict[str, Any]]:
    cache_key = f"raw_repos:{username}"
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

    try:
        resp = requests.get(url, headers=_github_headers(), params=params, timeout=10)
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
        print(f"[GitHub] Repo API error body snippet: {resp.text[:500]}")
        return []

    try:
        data = resp.json()
    except ValueError as exc:
        print(f"[GitHub] Failed to decode repo JSON: {exc}")
        return []

    non_forks = [repo for repo in data if not repo.get("fork")]
    _cache_set(cache_key, non_forks)
    return non_forks


def get_projects(username: str, force_refresh: bool = False) -> List[Dict[str, Any]]:
    """
    Fetch curated, eligible repositories for the portfolio:
    1. Not a fork and not archived.
    2. stargazers_count > 0.
    3. Non-empty repository description.
    4. Available, non-empty README file.
    Ranked by stars then recent push date descending.
    """
    cache_key = f"curated_projects:{username}"
    if not force_refresh:
        cached = _cache_get(cache_key, PROJECTS_CACHE_TTL)
        if cached is not None:
            return cached

    raw_repos = _fetch_raw_non_fork_repos(username, force_refresh=force_refresh)
    eligible: List[Dict[str, Any]] = []

    for repo in raw_repos:
        if repo.get("archived"):
            continue
        stars = repo.get("stargazers_count", 0) or 0
        if stars <= 0:
            continue
        description = (repo.get("description") or "").strip()
        if not description:
            continue

        repo_name = repo.get("name")
        if not repo_name:
            continue

        readme_info = get_repo_readme(username, repo_name, force_refresh=force_refresh)
        if not readme_info.get("found"):
            continue

        demo_url = extract_verified_demo_url(repo, readme_info.get("content", ""))
        item = _serialize_repo(
            repo,
            readme_available=True,
            demo_url=demo_url,
        )
        item["_doc_len"] = len(readme_info.get("content", ""))
        eligible.append(item)

    eligible.sort(
        key=lambda r: (
            r.get("stargazers_count", 0),
            1 if r.get("_doc_len", 0) >= 300 else 0,
            r.get("pushed_at") or "",
        ),
        reverse=True,
    )
    for r in eligible:
        r.pop("_doc_len", None)

    _cache_set(cache_key, eligible)
    return eligible


def get_github_stats(username: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Aggregate repository statistics and user profile information.
    """
    cache_key = f"stats:{username}"
    if not force_refresh:
        cached = _cache_get(cache_key, PROJECTS_CACHE_TTL)
        if cached is not None:
            return cached

    repos = _fetch_raw_non_fork_repos(username, force_refresh=force_refresh)
    repo_count = len(repos)
    total_stars = sum((r.get("stargazers_count", 0) or 0) for r in repos)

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
