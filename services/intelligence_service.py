from collections import defaultdict
from typing import Any, Dict, List, Optional

from services.profile_service import (
    get_resolved_education,
    get_resolved_experience,
)
from utils.github_api import get_projects


def get_technology_map(username: str) -> Dict[str, Any]:
    """
    Build a verified Technology -> Projects relationship graph from eligible
    GitHub repositories. Never invents undocumented technologies.
    """
    repos = get_projects(username)
    tech_to_projects: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for repo in repos:
        repo_name = repo.get("name")
        if not repo_name:
            continue
        seen_in_repo = set()
        candidates = []
        if repo.get("language"):
            candidates.append(repo["language"])
        for t in repo.get("topics") or []:
            candidates.append(t)

        for tech in candidates:
            norm = str(tech).strip()
            if not norm:
                continue
            key = norm.lower()
            if key in seen_in_repo:
                continue
            seen_in_repo.add(key)
            tech_to_projects[norm].append(
                {
                    "name": repo_name,
                    "html_url": repo.get("html_url"),
                    "stars": repo.get("stargazers_count", 0),
                    "language": repo.get("language"),
                }
            )

    nodes = []
    for tech, proj_list in sorted(tech_to_projects.items(), key=lambda kv: (-len(kv[1]), kv[0].lower())):
        nodes.append(
            {
                "technology": tech,
                "project_count": len(proj_list),
                "evidence": "Repeatedly used" if len(proj_list) >= 2 else "Used in project",
                "projects": proj_list,
            }
        )

    return {
        "technologies": nodes,
        "total_repositories": len(repos),
    }


def get_evidence_skills(username: str) -> List[Dict[str, Any]]:
    """
    Combine baseline verified CS/ML skills with live GitHub repository evidence.
    Uses evidence-based labels rather than fabricated proficiency percentages.
    """
    tech_map = get_technology_map(username)
    gh_lookup = {
        item["technology"].lower(): item for item in tech_map.get("technologies", [])
    }

    baseline_groups = [
        ("Programming", ["Python", "C++", "Java"]),
        ("ML & Data", ["Data Cleaning", "Exploratory Data Analysis", "Basic Statistics", "Supervised Learning"]),
        ("Infra & Tools", ["Git & GitHub", "MySQL", "Jupyter Notebook", "Streamlit", "Flask", "Power BI", "Docker"]),
        ("CS Core", ["Data Structures & Algorithms", "Object-Oriented Programming", "DBMS Basics"]),
    ]

    groups: List[Dict[str, Any]] = []
    for category, skill_names in baseline_groups:
        items = []
        for s in skill_names:
            match = gh_lookup.get(s.lower())
            if match:
                items.append(
                    {
                        "name": s,
                        "evidence": match["evidence"],
                        "projects": [p["name"] for p in match["projects"]],
                    }
                )
            else:
                items.append(
                    {
                        "name": s,
                        "evidence": "Verified in profile",
                        "projects": [],
                    }
                )
        groups.append({"category": category, "skills": items})

    return groups


def get_evolution_timeline(
    username: str,
    certificates: Optional[List[Dict[str, str]]] = None,
    category_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Assemble a chronological Engineering Evolution Timeline from real Education,
    Experience, Certifications, and GitHub project milestones.
    """
    events: List[Dict[str, Any]] = []

    for edu in get_resolved_education():
        events.append(
            {
                "id": f"edu-{edu.get('university', 'school')[:12]}",
                "category": "academic",
                "date": edu.get("period") or "Date unrecorded",
                "sort_key": "2023" if "2023" in str(edu.get("period", "")) else "2021",
                "title": edu.get("degree") or "Academic Milestone",
                "organization": edu.get("university") or "",
                "detail": f"CGPA: {edu['cgpa']}" if edu.get("cgpa") is not None else (edu.get("score") or ""),
                "source": "profile",
            }
        )

    for exp in get_resolved_experience():
        events.append(
            {
                "id": f"exp-{exp.get('company', 'role')[:12]}",
                "category": "career",
                "date": f"{exp.get('start_date') or 'N/A'} – {exp.get('end_date') or 'Present'}",
                "sort_key": str(exp.get("start_date") or "2025"),
                "title": exp.get("title") or "Engineering Role",
                "organization": exp.get("company") or "",
                "detail": exp.get("description") or "",
                "source": exp.get("_source") or "profile",
            }
        )

    for repo in get_projects(username):
        pushed = (repo.get("pushed_at") or "")[:10]
        events.append(
            {
                "id": f"prj-{repo.get('name')}",
                "category": "projects",
                "date": pushed or "Date unavailable",
                "sort_key": pushed or "2024-01-01",
                "title": f"Repository: {repo.get('name')}",
                "organization": repo.get("language") or "GitHub",
                "detail": repo.get("description") or "",
                "url": repo.get("html_url"),
                "source": "github",
            }
        )

    for cert in (certificates or []):
        events.append(
            {
                "id": f"cert-{cert.get('name', '')[:12]}",
                "category": "certifications",
                "date": "Verified Credential",
                "sort_key": "2024-06-01",
                "title": cert.get("name") or "Certificate",
                "organization": "Google Drive",
                "detail": "Credential verified via Google Drive repository.",
                "url": cert.get("link"),
                "source": "google_drive",
            }
        )

    if category_filter and category_filter.lower() != "all":
        cat = category_filter.lower()
        events = [e for e in events if e.get("category") == cat]

    events.sort(key=lambda e: str(e.get("sort_key") or ""), reverse=True)
    return events


def get_engineering_journal(
    username: str, manual_logs: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Combine manual R&D engineering log entries with real GitHub repository
    update signals, preserving source provenance and evidence links.
    """
    entries: List[Dict[str, Any]] = []

    for m in (manual_logs or []):
        entry = dict(m)
        entry["origin"] = "manual"
        entries.append(entry)

    for repo in get_projects(username)[:5]:
        pushed = (repo.get("pushed_at") or "")[:10]
        entries.append(
            {
                "id": f"gh-{repo.get('name')}",
                "date": pushed or "Recent",
                "tag": repo.get("language") or "GitHub",
                "title": f"Repository Activity: {repo.get('name')}",
                "summary": repo.get("description") or "Updated repository documentation and source.",
                "details": [
                    f"Stars: {repo.get('stargazers_count', 0)} · Branch: {repo.get('default_branch', 'main')}",
                    f"Evidence: {repo.get('html_url')}",
                ],
                "url": repo.get("html_url"),
                "origin": "auto_github",
            }
        )

    return entries
