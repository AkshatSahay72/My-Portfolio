from typing import Any, Dict, List

from services.data_validator import validate_cgpa
from services.storage_service import get_published_data
from services.sync_manager import get_review_queue


def get_resolved_profile(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Return the published profile from persistent storage, validated for CGPA.
    """
    data = get_published_data()
    profile = dict(data.get("profile") or {})
    if "cgpa" in profile:
        ok, num, _ = validate_cgpa(profile["cgpa"])
        if ok:
            profile["cgpa"] = num
    return profile


def get_resolved_education(force_refresh: bool = False) -> List[Dict[str, Any]]:
    data = get_published_data()
    return list(data.get("education") or [])


def get_resolved_experience(force_refresh: bool = False) -> List[Dict[str, Any]]:
    data = get_published_data()
    stored_exp = list(data.get("experience") or [])
    approved = [
        item["payload"]
        for item in get_review_queue(status="approved")
        if item.get("category") == "experience" and isinstance(item.get("payload"), dict)
    ]
    return stored_exp + approved


def get_resolved_skills() -> List[Dict[str, Any]]:
    return list((get_published_data().get("skills")) or [])


def get_resolved_experiments() -> List[Dict[str, Any]]:
    return list((get_published_data().get("experiments")) or [])


def get_resolved_achievements() -> List[Dict[str, Any]]:
    return list((get_published_data().get("achievements")) or [])


def get_resolved_certifications_override() -> List[Dict[str, Any]]:
    return list((get_published_data().get("certifications")) or [])


def get_resolved_journal_manual() -> List[Dict[str, Any]]:
    return list((get_published_data().get("journal")) or [])
