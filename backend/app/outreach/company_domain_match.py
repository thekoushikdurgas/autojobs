"""Shared helpers to rank Autojobs CompanyDomain rows for external contact APIs."""

from __future__ import annotations

import re
from typing import Any

from app.mail.parser import is_public_email_domain, normalize_domain


def normalize_company_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def score_company_domain(
    company_name: str,
    domain: str,
    *,
    domain_type: str = "",
    verification_status: str = "",
    confidence_score: float = 0.0,
) -> float:
    """Rank corporate domains so recruiter/spam domains lose to canonical ones."""
    dom = normalize_domain(domain) or (domain or "").strip().lower()
    if not dom or is_public_email_domain(dom):
        return -1000.0
    name = normalize_company_token(company_name)
    label = normalize_company_token(dom.split(".", 1)[0])
    score = float(confidence_score or 0.0)
    if verification_status == "verified":
        score += 10.0
    elif verification_status == "inferred":
        score += 2.0
    if domain_type == "primary":
        score += 5.0
    if name and label:
        if label == name:
            score += 80.0
        elif name in label or label in name:
            score += 40.0
    lowered = dom.lower()
    for marker in ("recruiter", "jobs", "careers", "hiring", "talent", "staffing"):
        if marker in lowered:
            score -= 25.0
    return score


def select_company_domains(
    company_name: str,
    domain_rows: list[dict[str, Any]] | list[str],
    *,
    limit: int = 3,
) -> list[str]:
    """Return best-first normalized domains for company contact filters."""
    scored: list[tuple[float, str]] = []
    seen: set[str] = set()
    for row in domain_rows:
        if isinstance(row, str):
            domain = row
            meta: dict[str, Any] = {}
        elif isinstance(row, dict):
            domain = str(row.get("domain") or "")
            meta = row
        else:
            continue
        dom = normalize_domain(domain)
        if not dom or dom in seen:
            continue
        seen.add(dom)
        scored.append(
            (
                score_company_domain(
                    company_name,
                    dom,
                    domain_type=str(meta.get("domain_type") or ""),
                    verification_status=str(meta.get("verification_status") or ""),
                    confidence_score=float(meta.get("confidence_score") or 0.0),
                ),
                dom,
            )
        )
    scored.sort(key=lambda item: (-item[0], item[1]))
    strong = [dom for sc, dom in scored if sc >= 40.0]
    if strong:
        return strong[: max(1, limit)]
    return [dom for _, dom in scored[: max(1, limit)]] if scored else []
