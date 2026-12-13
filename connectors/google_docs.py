import json
import os
import re
from typing import Any, Dict, List, Optional

import requests

from services.cache_manager import compute_hash, get_hash, get_last_valid, set_entry
from services.data_validator import (
    PROVENANCE_USER_AUTHORED,
    merge_safe_dict,
    tag_provenance,
    validate_certification_entry,
    validate_cgpa,
    validate_date_str,
    validate_experience_entry,
    validate_external_url,
)
from services.sync_manager import record_sync_attempt, with_retry

_GDOCS_CACHE_KEY = "connector:google_docs:parsed"

_KNOWN_SECTIONS = {
    "PERSONAL INFORMATION",
    "EDUCATION",
    "EXPERIENCE",
    "CERTIFICATIONS",
    "ACHIEVEMENTS",
    "SKILLS",
    "CURRENT FOCUS",
    "PROFESSIONAL UPDATES",
}


def _fetch_google_doc_text(doc_id: str) -> str:
    """
    Fetch Google Doc content using a restricted Google API key (export plain text
    for public/shared docs) or Google Docs API v1 when an OAuth access token is
    configured. Credentials never leave the backend.
    """
    oauth_token = os.getenv("GOOGLE_DOCS_ACCESS_TOKEN")
    api_key = os.getenv("GOOGLE_API_KEY")

    if oauth_token:
        url = f"https://docs.googleapis.com/v1/documents/{doc_id}"
        headers = {"Authorization": f"Bearer {oauth_token}"}
        resp = requests.get(url, headers=headers, timeout=12)
        resp.raise_for_status()
        doc = resp.json()
        chunks: List[str] = []
        for elem in doc.get("body", {}).get("content", []):
            para = elem.get("paragraph")
            if not para:
                continue
            line = "".join(
                run.get("textRun", {}).get("content", "")
                for run in para.get("elements", [])
            )
            if line:
                chunks.append(line)
        return "".join(chunks)

    if api_key:
        url = f"https://www.googleapis.com/drive/v3/files/{doc_id}/export"
        params = {"mimeType": "text/plain", "key": api_key}
        resp = requests.get(url, params=params, timeout=12)
        resp.raise_for_status()
        return resp.text

    raise RuntimeError("Neither GOOGLE_DOCS_ACCESS_TOKEN nor GOOGLE_API_KEY is configured.")


def parse_google_doc_content(raw_text: str) -> Dict[str, Any]:
    """
    Parse structured headings, key-value lines, bullet lists, and optional
    fenced JSON blocks from the shared Google Doc into a validated model.
    """
    result: Dict[str, Any] = {
        "personal": {},
        "education": [],
        "experience": [],
        "certifications": [],
        "achievements": [],
        "skills": [],
        "current_focus": [],
        "professional_updates": [],
    }

    if not raw_text or not raw_text.strip():
        return result

    # 1. Extract optional fenced JSON blocks first
    json_blocks = re.findall(r"```json\s*([\s\S]*?)```", raw_text, re.IGNORECASE)
    for block in json_blocks:
        try:
            parsed_json = json.loads(block)
            if isinstance(parsed_json, dict):
                if isinstance(parsed_json.get("personal"), dict):
                    result["personal"] = merge_safe_dict(result["personal"], parsed_json["personal"])
                for list_key in (
                    "education",
                    "experience",
                    "certifications",
                    "achievements",
                    "skills",
                    "current_focus",
                    "professional_updates",
                ):
                    if isinstance(parsed_json.get(list_key), list):
                        result[list_key].extend(parsed_json[list_key])
        except ValueError:
            continue

    # Remove JSON blocks before heading-based parsing
    cleaned_text = re.sub(r"```json[\s\S]*?```", "", raw_text, flags=re.IGNORECASE)
    current_section: Optional[str] = None
    current_edu: Dict[str, Any] = {}
    current_exp: Dict[str, Any] = {}

    def _flush_edu() -> None:
        nonlocal current_edu
        if current_edu.get("university") or current_edu.get("degree"):
            if "cgpa" in current_edu:
                ok, num, _ = validate_cgpa(current_edu["cgpa"])
                if ok:
                    current_edu["cgpa"] = num
                else:
                    current_edu.pop("cgpa", None)
            result["education"].append(tag_provenance(current_edu, PROVENANCE_USER_AUTHORED, "google_docs"))
        current_edu = {}

    def _flush_exp() -> None:
        nonlocal current_exp
        ok, _ = validate_experience_entry(current_exp)
        if ok:
            result["experience"].append(tag_provenance(current_exp, PROVENANCE_USER_AUTHORED, "google_docs"))
        current_exp = {}

    for raw_line in cleaned_text.splitlines():
        line = raw_line.strip()
        if not line:
            if current_section == "EDUCATION" and current_edu:
                _flush_edu()
            elif current_section == "EXPERIENCE" and current_exp:
                _flush_exp()
            continue

        heading_candidate = line.lstrip("#").strip().upper()
        if heading_candidate in _KNOWN_SECTIONS:
            _flush_edu()
            _flush_exp()
            current_section = heading_candidate
            continue

        # Parse "Key: Value" or "- Key: Value"
        stripped = line.lstrip("-*• ").strip()
        kv_match = re.match(r"^([A-Za-z0-9 _/\-]+?)\s*:\s*(.+)$", stripped)

        if current_section == "PERSONAL INFORMATION" and kv_match:
            k = kv_match.group(1).strip().lower().replace(" ", "_")
            v = kv_match.group(2).strip()
            if "url" in k or "link" in k or k in {"github", "linkedin"}:
                ok, clean_url, _ = validate_external_url(v)
                if ok and clean_url:
                    result["personal"][k] = clean_url
            elif v:
                result["personal"][k] = v

        elif current_section == "EDUCATION" and kv_match:
            k = kv_match.group(1).strip().lower().replace(" ", "_")
            v = kv_match.group(2).strip()
            if k in {"university", "institution"} and current_edu.get("university"):
                _flush_edu()
            current_edu[k] = v

        elif current_section == "EXPERIENCE" and kv_match:
            k = kv_match.group(1).strip().lower().replace(" ", "_")
            v = kv_match.group(2).strip()
            if k == "company" and current_exp.get("company"):
                _flush_exp()
            if k in {"start_date", "end_date"}:
                ok, clean_d, _ = validate_date_str(v)
                if ok:
                    current_exp[k] = clean_d
            elif k == "technologies":
                current_exp[k] = [t.strip() for t in v.split(",") if t.strip()]
            else:
                current_exp[k] = v

        elif current_section == "CURRENT FOCUS":
            if stripped:
                result["current_focus"].append(stripped)

        elif current_section == "SKILLS":
            if kv_match:
                cat = kv_match.group(1).strip()
                items = [s.strip() for s in kv_match.group(2).split(",") if s.strip()]
                for s in items:
                    result["skills"].append(
                        tag_provenance({"name": s, "category": cat}, PROVENANCE_USER_AUTHORED, "google_docs")
                    )
            elif stripped:
                result["skills"].append(
                    tag_provenance({"name": stripped, "category": "General"}, PROVENANCE_USER_AUTHORED, "google_docs")
                )

        elif current_section == "CERTIFICATIONS" and kv_match:
            k = kv_match.group(1).strip().lower()
            v = kv_match.group(2).strip()
            if k == "name":
                cert_obj = {"name": v, "issuer": "Google Doc"}
                ok, _ = validate_certification_entry(cert_obj)
                if ok:
                    result["certifications"].append(tag_provenance(cert_obj, PROVENANCE_USER_AUTHORED, "google_docs"))

        elif current_section == "ACHIEVEMENTS" and stripped:
            result["achievements"].append(
                tag_provenance({"title": stripped}, PROVENANCE_USER_AUTHORED, "google_docs")
            )

        elif current_section == "PROFESSIONAL UPDATES" and stripped:
            result["professional_updates"].append(
                tag_provenance({"summary": stripped}, PROVENANCE_USER_AUTHORED, "google_docs")
            )

    _flush_edu()
    _flush_exp()
    return result


def sync_google_doc(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Synchronize personal & career data from the configured GOOGLE_DOC_ID.
    Falls back to the last valid cached document if synchronization fails.
    """
    doc_id = os.getenv("GOOGLE_DOC_ID")
    last_valid = get_last_valid(_GDOCS_CACHE_KEY)

    if not doc_id:
        return {
            "ok": False,
            "configured": False,
            "data": last_valid or {},
            "reason": "GOOGLE_DOC_ID not configured.",
        }

    try:
        raw_text = with_retry(lambda: _fetch_google_doc_text(doc_id), max_retries=2, base_delay=0.4)
        new_hash = compute_hash(raw_text)
        if not force_refresh and get_hash(_GDOCS_CACHE_KEY) == new_hash and last_valid:
            record_sync_attempt("google_docs", True)
            return {"ok": True, "configured": True, "cached": True, "data": last_valid}

        parsed = parse_google_doc_content(raw_text)
        set_entry(_GDOCS_CACHE_KEY, parsed, content_hash=new_hash)
        record_sync_attempt("google_docs", True)
        return {"ok": True, "configured": True, "cached": False, "data": parsed}
    except Exception as exc:
        print(f"[GoogleDocs] Sync failed: {exc}")
        record_sync_attempt("google_docs", False, "Failed to read Google Doc; serving cached data.")
        return {
            "ok": False,
            "configured": True,
            "data": last_valid or {},
            "reason": "Failed to fetch Google Doc; using last valid cached data.",
        }
