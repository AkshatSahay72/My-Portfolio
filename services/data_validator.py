import ipaddress
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

PROVENANCE_VERIFIED = "verified"
PROVENANCE_IMPORTED = "imported"
PROVENANCE_USER_AUTHORED = "user_authored"
PROVENANCE_AI_GENERATED = "ai_generated"
PROVENANCE_PENDING_REVIEW = "pending_review"

_VALID_PROVENANCES = {
    PROVENANCE_VERIFIED,
    PROVENANCE_IMPORTED,
    PROVENANCE_USER_AUTHORED,
    PROVENANCE_AI_GENERATED,
    PROVENANCE_PENDING_REVIEW,
}


def validate_cgpa(value: Any, max_scale: float = 10.0) -> Tuple[bool, Optional[float], Optional[str]]:
    if value is None or str(value).strip() == "":
        return False, None, "CGPA is empty."
    try:
        num = float(str(value).strip())
    except ValueError:
        return False, None, f"CGPA '{value}' is not numeric."
    if not (0.0 <= num <= max_scale):
        return False, None, f"CGPA {num} out of valid range (0.0 - {max_scale})."
    return True, round(num, 2), None


def validate_date_str(value: Any) -> Tuple[bool, Optional[str], Optional[str]]:
    if not value or not str(value).strip():
        return False, None, "Date is empty."
    text = str(value).strip()
    if text.lower() in {"present", "current", "ongoing"}:
        return True, "Present", None
    if re.match(r"^\d{4}(-\d{2}(-\d{2})?)?$", text):
        return True, text, None
    return False, None, f"Invalid date format: '{text}'."


def validate_external_url(url: Any) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Validate external HTTP(S) URLs and block SSRF targets (loopback, private, link-local).
    """
    if not url or not isinstance(url, str):
        return False, None, "URL is empty."
    candidate = url.strip()
    try:
        parsed = urlparse(candidate)
    except Exception:
        return False, None, "Malformed URL."

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, None, "Only http/https URLs with a valid host are allowed."

    host = parsed.netloc.split(":")[0].lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return False, None, "Localhost URLs are not permitted."

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False, None, "Private or reserved IP addresses are not permitted."
    except ValueError:
        # Hostname, not a raw IP
        pass

    return True, candidate, None


def validate_experience_entry(entry: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if not isinstance(entry, dict):
        return False, "Experience entry must be an object."
    company = (entry.get("company") or "").strip()
    title = (entry.get("title") or "").strip()
    if not company or not title:
        return False, "Experience entry requires both 'company' and 'title'."
    return True, None


def validate_certification_entry(entry: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    if not isinstance(entry, dict):
        return False, "Certification entry must be an object."
    name = (entry.get("name") or "").strip()
    issuer = (entry.get("issuer") or "").strip()
    if not name or not issuer:
        return False, "Certification requires both 'name' and 'issuer'."
    url = entry.get("url")
    if url:
        ok, _, reason = validate_external_url(url)
        if not ok:
            return False, f"Invalid certification URL: {reason}"
    return True, None


def tag_provenance(record: Dict[str, Any], provenance: str, source: str) -> Dict[str, Any]:
    prov = provenance if provenance in _VALID_PROVENANCES else PROVENANCE_PENDING_REVIEW
    tagged = dict(record)
    tagged["_provenance"] = prov
    tagged["_source"] = source
    return tagged


def merge_safe_dict(existing: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge incoming fields into existing dict without overwriting valid non-empty
    values with empty strings, None, or empty lists.
    """
    merged = dict(existing or {})
    for key, val in (incoming or {}).items():
        if val is None:
            continue
        if isinstance(val, str) and not val.strip():
            continue
        if isinstance(val, (list, dict)) and len(val) == 0:
            continue
        merged[key] = val
    return merged
