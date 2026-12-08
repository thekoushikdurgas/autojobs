"""Hard location eligibility filter (strictly independent from resume match score)."""

from __future__ import annotations

import re
from typing import Any

INDIA_TOKENS = {
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "mumbai",
    "navi mumbai",
    "chennai",
    "delhi",
    "new delhi",
    "ncr",
    "noida",
    "gurugram",
    "gurgaon",
    "kolkata",
    "ahmedabad",
    "kochi",
    "trivandrum",
    "thiruvananthapuram",
    "coimbatore",
    "jaipur",
    "indore",
    "chandigarh",
    "mysuru",
    "mysore",
    "karnataka",
    "telangana",
    "maharashtra",
    "tamil nadu",
    "uttar pradesh",
    "haryana",
    "kerala",
    "gujarat",
    "west bengal",
}

WORLDWIDE_REMOTE_HINTS = (
    "worldwide",
    "global",
    "anywhere",
    "work from anywhere",
    "remote - global",
    "remote (global)",
    "remote, global",
    "international remote",
    "any location",
)

NON_INDIA_COUNTRIES_OR_REGIONS = {
    "united states",
    "usa",
    "u.s.",
    "u.s.a",
    "california",
    "new york",
    "seattle",
    "austin",
    "san francisco",
    "santa clara",
    "mountain view",
    "texas",
    "washington",
    "canada",
    "toronto",
    "vancouver",
    "united kingdom",
    "london",
    "germany",
    "berlin",
    "munich",
    "france",
    "paris",
    "ireland",
    "dublin",
    "netherlands",
    "amsterdam",
    "singapore",
    "japan",
    "tokyo",
    "australia",
    "sydney",
    "melbourne",
    "israel",
    "tel aviv",
    "poland",
    "warsaw",
    "spain",
    "switzerland",
    "zurich",
    "emea",
    "americas",
    "latam",
    "europe",
    "eu",
    "uk",
    "north america",
    "apac",
    "brazil",
    "mexico",
    "china",
    "korea",
    "taiwan",
    "vietnam",
    "philippines",
    "uae",
    "dubai",
    "us only",
    "us-only",
    "eu only",
    "uk only",
}

_WORD_BOUNDARY_CACHE: dict[str, re.Pattern[str]] = {}

# Pre-compiled single-pass alternations (longest-first to avoid partial matches)
_INDIA_RE = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(t) for t in sorted(INDIA_TOKENS, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)
_NON_INDIA_RE = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(t) for t in sorted(NON_INDIA_COUNTRIES_OR_REGIONS, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)
_REMOTE_RE = re.compile(r"(?<!\w)(?:remote|work from home)(?!\w)", re.IGNORECASE)


def _contains_term(haystack: str, term: str) -> bool:
    pat = _WORD_BOUNDARY_CACHE.get(term)
    if pat is None:
        pat = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
        _WORD_BOUNDARY_CACHE[term] = pat
    return bool(pat.search(haystack))


MAX_LOCATION_REASON_LEN = 255


def _cap_reason(reason: str, max_len: int = MAX_LOCATION_REASON_LEN) -> str:
    if len(reason) <= max_len:
        return reason
    return reason[: max_len - 3].rstrip() + "..."


def evaluate_location(
    *,
    locations: list[str],
    work_mode: str,
    title: str = "",
    description: str | None = None,
    policy: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Return (eligibility, reason) where eligibility is eligible | ineligible | needs_review."""
    eligibility, reason = _evaluate_location_raw(
        locations=locations,
        work_mode=work_mode,
        title=title,
        description=description,
        policy=policy,
    )
    return eligibility, _cap_reason(reason)


def _evaluate_location_raw(
    *,
    locations: list[str],
    work_mode: str,
    title: str = "",
    description: str | None = None,
    policy: dict[str, Any] | None = None,
) -> tuple[str, str]:
    cfg = policy or {}
    include_india = bool(cfg.get("include_india", True))
    include_worldwide_remote = bool(cfg.get("include_worldwide_remote", True))
    unknown_policy = str(cfg.get("unknown_location_policy", "needs_review"))
    custom_allowed = [
        str(x).strip().lower() for x in cfg.get("custom_allowed_locations", []) if str(x).strip()
    ]

    loc_text = " | ".join(locations or []).strip()
    lower_loc = loc_text.lower()
    lower_title = (title or "").lower()
    lower_desc = (description or "")[:1500].lower()
    combined_header = f"{lower_loc} {lower_title}".strip()

    # 1. Custom allowed locations configured by admin
    for custom in custom_allowed:
        if _contains_term(lower_loc, custom):
            return "eligible", f"Matches custom allowed location '{custom}'"

    # 2. India location match (single-pass compiled regex)
    if include_india and lower_loc:
        m_india = _INDIA_RE.search(lower_loc)
        if m_india:
            return "eligible", f"Located in India ({m_india.group(0).lower()})"

    # 3. Remote / Worldwide Remote evaluation
    is_remote = (work_mode or "").lower() == "remote" or bool(_REMOTE_RE.search(combined_header))

    if is_remote and include_worldwide_remote:
        # Check if remote is explicitly worldwide/global
        if any(hint in combined_header or hint in lower_desc for hint in WORLDWIDE_REMOTE_HINTS):
            return "eligible", "Worldwide / global remote role"

        # If remote has a non-India geo restriction (e.g. "Remote - US"), exclude it
        if lower_loc and _NON_INDIA_RE.search(lower_loc):
            return "ineligible", f"Geo-restricted non-India remote ({loc_text})"

        # Plain "Remote" with no country restriction: eligible as worldwide remote
        if not loc_text or lower_loc in {"remote", "remote work", "work from home"}:
            return "eligible", "Unrestricted remote role"

    # 4. Non-India explicit location -> ineligible
    if loc_text:
        if _NON_INDIA_RE.search(lower_loc):
            return "ineligible", f"Non-India location ({loc_text})"
        # Has an unrecognized location string -> apply unknown policy
        return unknown_policy, f"Unrecognized location '{loc_text}' (marked {unknown_policy})"

    # 5. Missing location & unknown work mode
    return unknown_policy, f"Location/work mode missing or ambiguous (marked {unknown_policy})"
