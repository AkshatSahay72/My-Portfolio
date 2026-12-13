from typing import Any, Dict, List

from connectors.google_docs import sync_google_doc
from connectors.linkedin import get_imported_linkedin_data
from services.data_validator import (
    PROVENANCE_VERIFIED,
    merge_safe_dict,
    tag_provenance,
    validate_cgpa,
)
from services.sync_manager import get_review_queue

_DEFAULT_PROFILE = {
    "name": "Akshat Sahay",
    "title": "AI / ML Engineer in Training",
    "intro": (
        "Designing machine learning pipelines, data-driven applications, and practical Python "
        "systems with Flask and Streamlit. Inspect live repositories below to explore "
        "architecture, workflows, and running deployments."
    ),
    "university": "Lovely Professional University",
    "degree": "B.Tech — Computer Science and Engineering",
    "cgpa": 8.48,
    "batch": "2023 – Present",
    "github_url": "https://github.com/AkshatSahay72",
    "linkedin_url": "https://www.linkedin.com/in/akshatsahay72/",
    "email": "akshatsahay19@gmail.com",
    "current_focus": [
        "AI / ML Systems",
        "LLM Engineering & RAG",
        "Python Backend Architecture",
    ],
    "_provenance": PROVENANCE_VERIFIED,
}

_DEFAULT_EDUCATION = [
    {
        "university": "Lovely Professional University",
        "degree": "B.Tech — Computer Science and Engineering",
        "cgpa": 8.48,
        "period": "2023 – Present",
        "_provenance": PROVENANCE_VERIFIED,
    },
    {
        "university": "Jay Ambe International School",
        "degree": "Intermediate (Class XII)",
        "score": "Percentage: 72%",
        "period": "Completed",
        "_provenance": PROVENANCE_VERIFIED,
    },
    {
        "university": "Chandresh Lodha Memorial School",
        "degree": "Matriculation (Class X)",
        "score": "Percentage: 78%",
        "period": "Completed",
        "_provenance": PROVENANCE_VERIFIED,
    },
]


def get_resolved_profile(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Merge verified baseline profile with Google Docs (when configured) and
    approved review-queue items. Never overwrites valid data with empty fields.
    """
    gdoc_res = sync_google_doc(force_refresh=force_refresh)
    gdoc_data = gdoc_res.get("data") or {}
    personal = gdoc_data.get("personal") or {}

    profile = merge_safe_dict(_DEFAULT_PROFILE, personal)
    if "cgpa" in personal:
        ok, num, _ = validate_cgpa(personal["cgpa"])
        if ok:
            profile["cgpa"] = num

    if isinstance(gdoc_data.get("current_focus"), list) and gdoc_data["current_focus"]:
        profile["current_focus"] = gdoc_data["current_focus"]

    # Check Google Docs education override for CGPA / primary degree
    gdoc_edu = gdoc_data.get("education") or []
    if gdoc_edu and isinstance(gdoc_edu[0], dict) and gdoc_edu[0].get("cgpa") is not None:
        ok, num, _ = validate_cgpa(gdoc_edu[0]["cgpa"])
        if ok:
            profile["cgpa"] = num

    return profile


def get_resolved_education(force_refresh: bool = False) -> List[Dict[str, Any]]:
    gdoc_res = sync_google_doc(force_refresh=force_refresh)
    gdoc_edu = (gdoc_res.get("data") or {}).get("education") or []
    if gdoc_edu:
        return gdoc_edu
    return list(_DEFAULT_EDUCATION)


def get_resolved_experience(force_refresh: bool = False) -> List[Dict[str, Any]]:
    gdoc_res = sync_google_doc(force_refresh=force_refresh)
    gdoc_exp = (gdoc_res.get("data") or {}).get("experience") or []

    # Include approved LinkedIn experience entries from the review queue
    approved = [
        item["payload"]
        for item in get_review_queue(status="approved")
        if item.get("category") == "experience" and isinstance(item.get("payload"), dict)
    ]

    combined = list(gdoc_exp) + approved
    return combined
