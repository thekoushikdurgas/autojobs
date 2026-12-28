"""Explainable weighted resume-to-job matching engine (excludes location by design)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.services.skill_taxonomy import (
    ALIAS_TO_CANON,
    SKILL_SYNONYMS,
    canonical_skill,
    expand_resume_skills,
)

CRITICAL_SPECIALIZED_SKILLS = {"cuda", "rust", "c++", "security clearance", "embedded"}

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "your",
        "will",
        "have",
        "are",
        "our",
        "you",
        "their",
        "into",
        "about",
        "using",
        "across",
        "within",
        "including",
        "work",
        "working",
        "team",
        "teams",
        "role",
        "position",
        "company",
        "experience",
        "years",
        "ability",
        "strong",
        "skills",
        "knowledge",
        "preferred",
        "required",
    }
)

_TOKEN_RE = re.compile(r"[a-z][a-z0-9+#.-]{2,}")
_PREF_SPLIT_RE = re.compile(
    r"(?:preferred qualifications|nice to have|bonus points|good to have|desired skills)",
    re.IGNORECASE,
)

# Split skill aliases into O(1) single-token set intersection + tiny multi-word/short-token regex
_SPECIAL_SUBSTRING_ALIASES = {"c++", "c#"}
_ALL_NON_SPECIAL_ALIASES = {
    a.lower()
    for aliases in SKILL_SYNONYMS.values()
    for a in aliases
    if a.lower() not in _SPECIAL_SUBSTRING_ALIASES
}
_SINGLE_TOKEN_ALIASES: frozenset[str] = frozenset(
    a
    for a in _ALL_NON_SPECIAL_ALIASES
    if " " not in a and "/" not in a and len(a) >= 3 and _TOKEN_RE.fullmatch(a)
)
_OTHER_ALIASES = sorted(_ALL_NON_SPECIAL_ALIASES - _SINGLE_TOKEN_ALIASES, key=len, reverse=True)
_SKILL_OTHER_RE = (
    re.compile(r"(?<!\w)(?:" + "|".join(re.escape(a) for a in _OTHER_ALIASES) + r")(?!\w)")
    if _OTHER_ALIASES
    else None
)

# Long JDs burn CPU on tokenization with negligible score lift past ~8k chars.
MATCH_DESC_MAX_CHARS = 8000


def _clip_job_description(description: str | None) -> str | None:
    if description is None:
        return None
    if len(description) <= MATCH_DESC_MAX_CHARS:
        return description
    return description[:MATCH_DESC_MAX_CHARS]


@dataclass(frozen=True)
class PreparedResume:
    """Pre-tokenized resume data reused across bulk job scoring to avoid O(N) re-tokenization."""

    canon_skills: frozenset[str]
    supported_skills: frozenset[str]
    unpossessed_gaps: frozenset[str]
    corpus_tokens: frozenset[str]
    target_titles: tuple[tuple[str, frozenset[str]], ...]
    years_of_experience: float


def prepare_resume(
    *,
    skills: list[str],
    responsibilities: list[str],
    target_titles: list[str],
    years_of_experience: float,
    raw_text: str = "",
    unpossessed_gaps: list[str] | None = None,
) -> PreparedResume:
    locked_gaps = frozenset(
        _canonical_skill(g) for g in (unpossessed_gaps or []) if g and g.strip()
    )
    canon_skills = expand_resume_skills(skills) - locked_gaps
    corpus = " ".join(responsibilities or []) + " " + (raw_text or "")
    corpus_lower = corpus.lower()
    corpus_tokens = frozenset(_tokenize(corpus_lower))

    # ResumeForge 3-bucket support: extract canonical skills evidenced in verified bullets/raw text
    evidenced: set[str] = set()
    _scan_skills_in_text(corpus_lower, evidenced, set(_TOKEN_RE.findall(corpus_lower)))
    supported_skills = frozenset(evidenced - canon_skills - locked_gaps)

    prep_titles = tuple(
        (t.strip().lower(), frozenset(_tokenize(t.strip().lower())))
        for t in (target_titles or [])
        if t and t.strip()
    )
    return PreparedResume(
        canon_skills=canon_skills,
        supported_skills=supported_skills,
        unpossessed_gaps=locked_gaps,
        corpus_tokens=corpus_tokens,
        target_titles=prep_titles,
        years_of_experience=years_of_experience,
    )


@dataclass
class MatchBreakdown:
    total_score: float
    skills_score: float
    responsibilities_score: float
    experience_score: float
    title_score: float
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    mandatory_blockers: list[str] = field(default_factory=list)
    explanation: dict[str, Any] = field(default_factory=dict)


def _canonical_skill(raw: str) -> str:
    return canonical_skill(raw)


def _scan_skills_in_text(text_lower: str, dest: set[str], tokens: set[str] | None = None) -> None:
    if not text_lower:
        return
    if "c++" in text_lower:
        dest.add(ALIAS_TO_CANON["c++"])
    if "c#" in text_lower and "c#" in ALIAS_TO_CANON:
        dest.add(ALIAS_TO_CANON["c#"])
    tok_set = tokens if tokens is not None else set(_TOKEN_RE.findall(text_lower))
    for hit in tok_set & _SINGLE_TOKEN_ALIASES:
        dest.add(ALIAS_TO_CANON[hit])
    if _SKILL_OTHER_RE is not None:
        for match in _SKILL_OTHER_RE.findall(text_lower):
            canon = ALIAS_TO_CANON.get(match)
            if canon:
                dest.add(canon)


def _extract_job_skills_with_tokens(
    title: str,
    description: str | None,
    explicit_required: list[str],
    explicit_preferred: list[str],
) -> tuple[set[str], set[str], set[str]]:
    """Return (required_skills, preferred_skills, desc_tokens) in a single tokenization pass."""
    req: set[str] = {_canonical_skill(s) for s in explicit_required if s.strip()}
    pref: set[str] = {_canonical_skill(s) for s in explicit_preferred if s.strip()}

    title_lower = (title or "").lower()
    desc_lower = (description or "").lower()
    title_tokens = set(_TOKEN_RE.findall(title_lower))

    pref_split = _PREF_SPLIT_RE.split(desc_lower, maxsplit=1) if desc_lower else [""]
    main_desc = pref_split[0]
    pref_desc = pref_split[1] if len(pref_split) > 1 else ""

    main_desc_tokens = set(_TOKEN_RE.findall(main_desc)) if main_desc else set()
    pref_desc_tokens = set(_TOKEN_RE.findall(pref_desc)) if pref_desc else set()

    _scan_skills_in_text(f"{title_lower}\n{main_desc}", req, title_tokens | main_desc_tokens)
    if pref_desc:
        _scan_skills_in_text(pref_desc, pref, pref_desc_tokens)

    pref -= req
    raw_desc_tokens = (main_desc_tokens | pref_desc_tokens) - _STOPWORDS
    all_desc_tokens = {_stem_token(tok) for tok in raw_desc_tokens if _stem_token(tok) not in _STOPWORDS}
    return req, pref, all_desc_tokens


def _extract_job_skills(
    title: str,
    description: str | None,
    explicit_required: list[str],
    explicit_preferred: list[str],
) -> tuple[set[str], set[str]]:
    """Return (required_skills, preferred_skills) as canonical keys."""
    req, pref, _ = _extract_job_skills_with_tokens(
        title, description, explicit_required, explicit_preferred
    )
    return req, pref


def _score_skills(
    resume_skills: set[str] | frozenset[str],
    job_required: set[str],
    job_preferred: set[str],
    supported_skills: set[str] | frozenset[str] = frozenset(),
    unpossessed_gaps: set[str] | frozenset[str] = frozenset(),
) -> tuple[float, list[str], list[str], list[str], dict[str, list[str]]]:
    """Score skills using ResumeForge's 3-bucket classification: existing, supported_by_profile, gaps."""
    empty_report: dict[str, list[str]] = {
        "existing": [],
        "supported_by_profile": [],
        "gaps": [],
    }
    if not job_required and not job_preferred:
        return 25.0, [], [], [], empty_report

    total_weight = 0.0
    earned_weight = 0.0
    matched: list[str] = []
    missing: list[str] = []
    blockers: list[str] = []
    existing_bucket: list[str] = []
    supported_bucket: list[str] = []
    gaps_bucket: list[str] = []

    for skill in sorted(job_required):
        w = 2.0
        total_weight += w
        if skill not in unpossessed_gaps and skill in resume_skills:
            earned_weight += w
            matched.append(skill)
            existing_bucket.append(skill)
        elif skill not in unpossessed_gaps and skill in supported_skills:
            # Evidenced in verified work/project bullets (ResumeForge supported_by_profile bucket)
            earned_weight += w * 0.85
            matched.append(skill)
            supported_bucket.append(skill)
        else:
            missing.append(skill)
            gaps_bucket.append(skill)
            if skill in CRITICAL_SPECIALIZED_SKILLS:
                blockers.append(f"Missing specialized required skill: {skill.upper()}")
            elif skill in unpossessed_gaps:
                blockers.append(f"Confirmed unpossessed required skill: {skill.upper()}")

    for skill in sorted(job_preferred):
        w = 1.0
        total_weight += w
        if skill not in unpossessed_gaps and skill in resume_skills:
            earned_weight += w
            matched.append(skill)
            existing_bucket.append(skill)
        elif skill not in unpossessed_gaps and skill in supported_skills:
            earned_weight += w * 0.85
            matched.append(skill)
            supported_bucket.append(skill)
        else:
            missing.append(skill)
            gaps_bucket.append(skill)

    score = round((earned_weight / total_weight) * 100.0, 2) if total_weight > 0 else 50.0
    report = {
        "existing": existing_bucket,
        "supported_by_profile": supported_bucket,
        "gaps": gaps_bucket,
    }
    return score, matched, missing, blockers, report


def _stem_token(tok: str) -> str:
    """Lightweight suffix normalization for responsibility token matching."""
    if len(tok) <= 4:
        return tok
    for suffix in ("ings", "ment", "tion", "ation", "ing", "ied", "ies", "es", "ed", "ly"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            return tok[: -len(suffix)]
    if tok.endswith("s") and not tok.endswith("ss") and len(tok) > 4:
        return tok[:-1]
    return tok


def _tokenize(text: str) -> set[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    out: set[str] = set()
    for t in tokens:
        if t in _STOPWORDS:
            continue
        stemmed = _stem_token(t)
        if stemmed not in _STOPWORDS:
            out.add(stemmed)
    return out


def _score_responsibilities_from_tokens(
    res_tokens: frozenset[str] | set[str],
    job_tokens: set[str],
) -> float:
    if not res_tokens or not job_tokens:
        return 50.0
    overlap = res_tokens & job_tokens
    # Coverage of job tokens weighted gently so long JDs don't unfairly zero out strong matches
    recall = len(overlap) / max(1, min(len(job_tokens), 60))
    return round(min(100.0, recall * 135.0), 2)


def _score_responsibilities_tokens(
    res_tokens: frozenset[str] | set[str], job_desc: str | None
) -> float:
    if not job_desc or len(job_desc.strip()) < 50:
        return 20.0
    return _score_responsibilities_from_tokens(res_tokens, _tokenize(job_desc))


def _score_responsibilities(
    resume_responsibilities: list[str], resume_raw: str, job_desc: str | None
) -> float:
    if not job_desc or len(job_desc.strip()) < 50:
        return 20.0
    resume_corpus = " ".join(resume_responsibilities) + " " + (resume_raw or "")
    return _score_responsibilities_tokens(_tokenize(resume_corpus), job_desc)


def _coerce_years(val: float | int | str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _score_experience(
    candidate_years: float,
    job_min_years: float | None,
    job_max_years: float | None,
    job_title: str,
    job_desc: str | None,
) -> tuple[float, list[str]]:
    blockers: list[str] = []
    low = _coerce_years(job_min_years)
    if low is not None and (low < 0 or low > 20):
        # Ignore bogus scraped numbers like "60+ years in business"
        low = None
    max_yrs = _coerce_years(job_max_years)
    if max_yrs is not None and (max_yrs < 0 or max_yrs > 25):
        max_yrs = None
    title_low = job_title.lower()

    if low is None:
        if any(k in title_low for k in ("principal", "distinguished", "director", "vp ")):
            low = 10.0
        elif "staff" in title_low:
            low = 7.0
        elif "senior" in title_low or "sr." in title_low or "lead" in title_low:
            low = 5.0
        elif any(k in title_low for k in ("intern", "graduate", "new grad", "junior", "entry")):
            low = 0.0
        else:
            return 80.0, blockers

    if candidate_years >= low:
        if max_yrs is not None and candidate_years > max_yrs + 3:
            return 75.0, blockers
        return 100.0, blockers

    gap = low - candidate_years
    if gap <= 1.0:
        return 85.0, blockers
    if gap <= 2.0:
        return 70.0, blockers
    if gap <= 3.5:
        return 45.0, blockers
    blockers.append(f"Requires {low:g}+ years experience (profile has {candidate_years:g} yrs)")
    return max(10.0, round(40.0 - (gap - 3.5) * 10.0, 2)), blockers


_TITLE_SYNONYMS = {
    "developer": "engineer",
    "dev": "engineer",
    "sde": "engineer",
    "swe": "engineer",
    "fullstack": "full",
    "golang": "go",
}


def _normalize_title_tokens(title: str) -> frozenset[str]:
    return frozenset(_TITLE_SYNONYMS.get(t, t) for t in _tokenize(title))


def _score_title_prepared(
    prepared_titles: tuple[tuple[str, frozenset[str]], ...],
    job_title: str,
) -> float:
    if not prepared_titles or not job_title:
        return 50.0
    norm_job = job_title.strip().lower()
    job_tokens = _normalize_title_tokens(norm_job)
    best = 0.0
    for t_low, t_tokens in prepared_titles:
        norm_t_tokens = frozenset(_TITLE_SYNONYMS.get(t, t) for t in t_tokens)
        if t_low == norm_job or t_low in norm_job or norm_job in t_low:
            return 100.0
        if not norm_t_tokens or not job_tokens:
            continue
        common = len(norm_t_tokens & job_tokens)
        if not common:
            continue
        jaccard = common / len(norm_t_tokens | job_tokens)
        coverage = common / len(norm_t_tokens)
        sim = max(jaccard, coverage * 0.9) * 100.0
        if sim > best:
            best = sim
    return round(min(100.0, best), 2)


def _score_title(target_titles: list[str], job_title: str) -> float:
    if not target_titles or not job_title:
        return 50.0
    prep = tuple(
        (t.strip().lower(), frozenset(_tokenize(t.strip().lower())))
        for t in target_titles
        if t and t.strip()
    )
    return _score_title_prepared(prep, job_title)


@dataclass(frozen=True)
class PreparedJob:
    """Pre-extracted job skills/tokens reused when scoring one job against many resumes."""

    title: str
    description: str | None
    required_skills: frozenset[str]
    preferred_skills: frozenset[str]
    desc_tokens: frozenset[str]
    min_years: float | None
    max_years: float | None


def prepare_job(
    *,
    title: str,
    description: str | None,
    required_skills: list[str],
    preferred_skills: list[str],
    min_years: float | None,
    max_years: float | None,
) -> PreparedJob:
    clipped = _clip_job_description(description)
    req, pref, desc_tokens = _extract_job_skills_with_tokens(
        title, clipped, required_skills, preferred_skills
    )
    return PreparedJob(
        title=title or "",
        description=clipped,
        required_skills=frozenset(req),
        preferred_skills=frozenset(pref),
        desc_tokens=frozenset(desc_tokens),
        min_years=min_years,
        max_years=max_years,
    )


def calculate_match_score_prepared(
    *,
    job_title: str,
    job_description: str | None,
    job_required_skills: list[str],
    job_preferred_skills: list[str],
    job_min_years: float | None,
    job_max_years: float | None,
    prepared_resume: PreparedResume,
    weights: dict[str, float] | None = None,
) -> MatchBreakdown:
    """Fast path using pre-tokenized PreparedResume (for batch rescoring of thousands of jobs)."""
    return calculate_match_score_prepared_job(
        prepared_job=prepare_job(
            title=job_title,
            description=job_description,
            required_skills=job_required_skills,
            preferred_skills=job_preferred_skills,
            min_years=job_min_years,
            max_years=job_max_years,
        ),
        prepared_resume=prepared_resume,
        weights=weights,
    )


def calculate_match_score_prepared_job(
    *,
    prepared_job: PreparedJob,
    prepared_resume: PreparedResume,
    weights: dict[str, float] | None = None,
) -> MatchBreakdown:
    """Fastest path: both resume and job are pre-tokenized."""
    w = weights or {
        "skills": 0.35,
        "responsibilities": 0.30,
        "experience": 0.20,
        "title": 0.15,
    }
    w_skills = float(w.get("skills", 0.35))
    w_resp = float(w.get("responsibilities", 0.30))
    w_exp = float(w.get("experience", 0.20))
    w_title = float(w.get("title", 0.15))

    job_req = set(prepared_job.required_skills)
    job_pref = set(prepared_job.preferred_skills)
    desc_tokens = set(prepared_job.desc_tokens)
    job_description = prepared_job.description
    job_title = prepared_job.title

    skills_score, matched, missing, skill_blockers, skill_gap_report = _score_skills(
        prepared_resume.canon_skills,
        job_req,
        job_pref,
        supported_skills=prepared_resume.supported_skills,
        unpossessed_gaps=prepared_resume.unpossessed_gaps,
    )
    if not job_description or len(job_description.strip()) < 50:
        resp_score = 20.0
    else:
        resp_score = _score_responsibilities_from_tokens(prepared_resume.corpus_tokens, desc_tokens)
    exp_score, exp_blockers = _score_experience(
        prepared_resume.years_of_experience,
        prepared_job.min_years,
        prepared_job.max_years,
        job_title,
        job_description,
    )
    title_score = _score_title_prepared(prepared_resume.target_titles, job_title)

    total = round(
        w_skills * skills_score + w_resp * resp_score + w_exp * exp_score + w_title * title_score,
        2,
    )
    blockers = skill_blockers + exp_blockers
    explanation = {
        "formula": f"{w_skills:.2f}*S + {w_resp:.2f}*R + {w_exp:.2f}*E + {w_title:.2f}*T",
        "weighted_contributions": {
            "skills": round(w_skills * skills_score, 2),
            "responsibilities": round(w_resp * resp_score, 2),
            "experience": round(w_exp * exp_score, 2),
            "title": round(w_title * title_score, 2),
        },
        "skill_gap_report": skill_gap_report,
        "priority_tier": ("excellent" if total >= 80.0 else ("good" if total >= 65.0 else "low")),
    }

    return MatchBreakdown(
        total_score=total,
        skills_score=skills_score,
        responsibilities_score=resp_score,
        experience_score=exp_score,
        title_score=title_score,
        matched_skills=matched,
        missing_skills=missing,
        mandatory_blockers=blockers,
        explanation=explanation,
    )


def calculate_match_score(
    *,
    job_title: str,
    job_description: str | None,
    job_required_skills: list[str],
    job_preferred_skills: list[str],
    job_min_years: float | None,
    job_max_years: float | None,
    resume_skills: list[str],
    resume_responsibilities: list[str],
    resume_target_titles: list[str],
    resume_years_of_experience: float,
    resume_raw_text: str = "",
    unpossessed_gaps: list[str] | None = None,
    weights: dict[str, float] | None = None,
) -> MatchBreakdown:
    """Compute explainable weighted match score (0-100). Location is intentionally excluded."""
    prep = prepare_resume(
        skills=resume_skills,
        responsibilities=resume_responsibilities,
        target_titles=resume_target_titles,
        years_of_experience=resume_years_of_experience,
        raw_text=resume_raw_text,
        unpossessed_gaps=unpossessed_gaps,
    )
    return calculate_match_score_prepared(
        job_title=job_title,
        job_description=job_description,
        job_required_skills=job_required_skills,
        job_preferred_skills=job_preferred_skills,
        job_min_years=job_min_years,
        job_max_years=job_max_years,
        prepared_resume=prep,
        weights=weights,
    )


async def score_and_persist_job(
    db: AsyncSession,
    *,
    job: JobPosting,
    resume: ResumeProfile,
    unpossessed_gaps: list[str] | None = None,
    weights: dict[str, float] | None = None,
    threshold: float = 65.0,
) -> JobMatch:
    breakdown = calculate_match_score(
        job_title=job.title,
        job_description=job.description,
        job_required_skills=job.required_skills_json,
        job_preferred_skills=job.preferred_skills_json,
        job_min_years=job.experience_min_years,
        job_max_years=job.experience_max_years,
        resume_skills=resume.skills_json,
        resume_responsibilities=resume.responsibilities_json,
        resume_target_titles=resume.target_titles_json,
        resume_years_of_experience=resume.years_of_experience,
        resume_raw_text=resume.raw_text,
        unpossessed_gaps=unpossessed_gaps,
        weights=weights,
    )
    is_eligible = job.location_eligibility == "eligible" and breakdown.total_score >= threshold
    existing_rows = list(
        (
            await db.execute(
                select(JobMatch)
                .where(
                    JobMatch.job_posting_id == job.id,
                    JobMatch.resume_profile_id == resume.id,
                )
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            )
        )
        .scalars()
        .all()
    )
    if existing_rows:
        match = existing_rows[0]
        match.profile_version = resume.version
        match.total_score = breakdown.total_score
        match.skills_score = breakdown.skills_score
        match.responsibilities_score = breakdown.responsibilities_score
        match.experience_score = breakdown.experience_score
        match.title_score = breakdown.title_score
        match.matched_skills_json = breakdown.matched_skills
        match.missing_skills_json = breakdown.missing_skills
        match.mandatory_blockers_json = breakdown.mandatory_blockers
        match.explanation_json = breakdown.explanation
        match.is_eligible_for_alert = is_eligible
        match.scored_at = utcnow()
        for dup in existing_rows[1:]:
            await db.delete(dup)
    else:
        match = JobMatch(
            job_posting_id=job.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=breakdown.total_score,
            skills_score=breakdown.skills_score,
            responsibilities_score=breakdown.responsibilities_score,
            experience_score=breakdown.experience_score,
            title_score=breakdown.title_score,
            matched_skills_json=breakdown.matched_skills,
            missing_skills_json=breakdown.missing_skills,
            mandatory_blockers_json=breakdown.mandatory_blockers,
            explanation_json=breakdown.explanation,
            is_eligible_for_alert=is_eligible,
        )
        db.add(match)
    await db.flush()
    return match


async def compute_company_quality_metrics(
    db: AsyncSession,
    *,
    owner_id: int,
) -> list[dict[str, Any]]:
    """Compute per-company job matching coverage and 60+/65+/80+ high-match metrics for a user's active resume."""
    from sqlalchemy import and_, case, func

    from app.models.company import Company
    from app.services.resume_service import get_active_resume

    active_resume = await get_active_resume(db, owner_id=owner_id)
    active_resume_id = active_resume.id if active_resume is not None else -1

    stmt = (
        select(
            Company.id.label("company_id"),
            Company.name.label("company_name"),
            Company.slug.label("company_slug"),
            func.count(JobPosting.id).label("open_jobs"),
            func.sum(
                case((JobPosting.location_eligibility == "eligible", 1), else_=0)
            ).label("eligible_jobs"),
            func.sum(
                case(
                    (
                        and_(
                            JobPosting.location_eligibility == "eligible",
                            JobMatch.id.is_not(None),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("scored_eligible_jobs"),
            func.sum(
                case(
                    (
                        and_(
                            JobPosting.location_eligibility == "eligible",
                            JobMatch.total_score >= 60.0,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("high_match_60_count"),
            func.sum(
                case(
                    (
                        and_(
                            JobPosting.location_eligibility == "eligible",
                            JobMatch.total_score >= 65.0,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("high_match_65_count"),
            func.sum(
                case(
                    (
                        and_(
                            JobPosting.location_eligibility == "eligible",
                            JobMatch.total_score >= 80.0,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("high_match_80_count"),
        )
        .outerjoin(
            JobPosting,
            and_(JobPosting.company_id == Company.id, JobPosting.status == "open"),
        )
        .outerjoin(
            JobMatch,
            and_(
                JobMatch.job_posting_id == JobPosting.id,
                JobMatch.resume_profile_id == active_resume_id,
            ),
        )
        .group_by(Company.id, Company.name, Company.slug)
        .order_by(Company.name.asc())
    )

    rows = (await db.execute(stmt)).all()
    metrics: list[dict[str, Any]] = []
    for row in rows:
        open_jobs = int(row.open_jobs or 0)
        eligible_jobs = int(row.eligible_jobs or 0)
        scored_eligible = int(row.scored_eligible_jobs or 0)
        hm60 = int(row.high_match_60_count or 0)
        hm65 = int(row.high_match_65_count or 0)
        hm80 = int(row.high_match_80_count or 0)
        missing_score = max(0, eligible_jobs - scored_eligible)
        coverage_pct = round((scored_eligible / eligible_jobs) * 100.0, 2) if eligible_jobs > 0 else 0.0
        hm60_pct = round((hm60 / eligible_jobs) * 100.0, 2) if eligible_jobs > 0 else 0.0
        metrics.append(
            {
                "company_id": int(row.company_id),
                "company_name": row.company_name,
                "company_slug": row.company_slug,
                "open_jobs": open_jobs,
                "eligible_jobs": eligible_jobs,
                "scored_eligible_jobs": scored_eligible,
                "high_match_60_count": hm60,
                "high_match_65_count": hm65,
                "high_match_80_count": hm80,
                "missing_score_count": missing_score,
                "matching_coverage_pct": coverage_pct,
                "high_match_60_pct": hm60_pct,
            }
        )
    return metrics
