import csv
import io
import json
from typing import Any, Dict, List

from services.cache_manager import get_last_valid, set_entry
from services.data_validator import (
    PROVENANCE_IMPORTED,
    tag_provenance,
    validate_certification_entry,
    validate_date_str,
    validate_experience_entry,
)
from services.sync_manager import add_review_item, record_sync_attempt

_LINKEDIN_CACHE_KEY = "connector:linkedin:imported"
MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MB limit


def parse_linkedin_csv(csv_text: str, dataset_type: str) -> Dict[str, Any]:
    """
    Parse a user-supplied LinkedIn data export CSV (positions, education, skills,
    or certifications) safely without executing any content.
    """
    if len(csv_text.encode("utf-8", errors="ignore")) > MAX_IMPORT_BYTES:
        raise ValueError("LinkedIn export exceeds 2 MB size limit.")

    reader = csv.DictReader(io.StringIO(csv_text))
    dtype = (dataset_type or "").strip().lower()
    accepted: List[Dict[str, Any]] = []
    queued_for_review: List[Dict[str, Any]] = []

    for row in reader:
        clean_row = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}

        if dtype in {"positions", "experience"}:
            entry = {
                "company": clean_row.get("company name") or clean_row.get("company") or "",
                "title": clean_row.get("title") or clean_row.get("position") or "",
                "description": clean_row.get("description") or "",
                "location": clean_row.get("location") or "",
                "start_date": clean_row.get("started on") or clean_row.get("start_date") or "",
                "end_date": clean_row.get("finished on") or clean_row.get("end_date") or "Present",
            }
            ok, reason = validate_experience_entry(entry)
            if ok:
                tagged = tag_provenance(entry, PROVENANCE_IMPORTED, "linkedin_export")
                accepted.append(tagged)
                # Route imported employment entries to review queue so verified data is never blindly overwritten
                rev = add_review_item(
                    source="linkedin_export",
                    category="experience",
                    payload=tagged,
                    reason="Imported LinkedIn experience awaiting verification",
                )
                queued_for_review.append(rev)
            else:
                rev = add_review_item(
                    source="linkedin_export",
                    category="experience",
                    payload=entry,
                    reason=reason or "Incomplete experience record",
                )
                queued_for_review.append(rev)

        elif dtype == "education":
            entry = {
                "university": clean_row.get("school name") or clean_row.get("university") or "",
                "degree": clean_row.get("degree name") or clean_row.get("degree") or "",
                "start_year": clean_row.get("start date") or "",
                "end_year": clean_row.get("end date") or "",
            }
            if entry["university"]:
                tagged = tag_provenance(entry, PROVENANCE_IMPORTED, "linkedin_export")
                accepted.append(tagged)
                rev = add_review_item(
                    source="linkedin_export",
                    category="education",
                    payload=tagged,
                    reason="Imported LinkedIn education awaiting verification",
                )
                queued_for_review.append(rev)

        elif dtype == "skills":
            name = clean_row.get("name") or clean_row.get("skill") or ""
            if name:
                accepted.append(
                    tag_provenance({"name": name, "category": "LinkedIn"}, PROVENANCE_IMPORTED, "linkedin_export")
                )

        elif dtype == "certifications":
            cert = {
                "name": clean_row.get("name") or "",
                "issuer": clean_row.get("authority") or clean_row.get("issuer") or "",
                "url": clean_row.get("url") or "",
                "issue_date": clean_row.get("started on") or "",
            }
            ok, reason = validate_certification_entry(cert)
            if ok:
                accepted.append(tag_provenance(cert, PROVENANCE_IMPORTED, "linkedin_export"))
            else:
                rev = add_review_item(
                    source="linkedin_export",
                    category="certifications",
                    payload=cert,
                    reason=reason or "Invalid certification record",
                )
                queued_for_review.append(rev)

    existing = get_last_valid(_LINKEDIN_CACHE_KEY) or {}
    existing[dtype] = accepted
    set_entry(_LINKEDIN_CACHE_KEY, existing)
    record_sync_attempt("linkedin", True)

    return {
        "ok": True,
        "dataset_type": dtype,
        "accepted_count": len(accepted),
        "review_queued_count": len(queued_for_review),
        "accepted": accepted,
    }


def get_imported_linkedin_data() -> Dict[str, Any]:
    data = get_last_valid(_LINKEDIN_CACHE_KEY)
    return data if isinstance(data, dict) else {}
