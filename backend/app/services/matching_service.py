"""Explainable weighted resume-to-job matching engine (excludes location by design)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile

# Canonical skill -> accepted aliases/synonyms
SKILL_SYNONYMS: dict[str, set[str]] = {
    "python": {"python", "python3", "py"},
    "fastapi": {"fastapi", "fast api"},
    "django": {"django"},
    "flask": {"flask"},
    "go": {"go", "golang"},
    "java": {"java", "jvm", "spring boot", "spring"},
    "typescript": {"typescript", "ts"},
    "javascript": {"javascript", "js", "ecmascript"},
    "node.js": {"node.js", "nodejs", "node"},
    "react": {"react", "reactjs", "react.js"},
    "next.js": {"next.js", "nextjs"},
    "c++": {"c++", "cpp"},
    "c": {"c language", "embedded c"},
    "rust": {"rust", "rustlang"},
    "cuda": {"cuda", "tensorrt", "gpu programming"},
    "postgresql": {"postgresql", "postgres", "psql"},
    "mysql": {"mysql"},
    "mongodb": {"mongodb", "mongo"},
    "redis": {"redis"},
    "sql": {"sql", "rdbms"},
    "rest apis": {"rest", "rest api", "rest apis", "restful", "http apis"},
    "graphql": {"graphql", "apollo"},
    "grpc": {"grpc", "protobuf"},
    "docker": {"docker", "containers", "containerization"},
    "kubernetes": {"kubernetes", "k8s"},
    "aws": {"aws", "amazon web services", "ec2", "s3", "eks", "lambda"},
    "gcp": {"gcp", "google cloud", "google cloud platform"},
    "azure": {"azure", "microsoft azure"},
    "terraform": {"terraform", "iac"},
    "linux": {"linux", "unix"},
    "ci/cd": {"ci/cd", "cicd", "github actions", "gitlab ci", "jenkins"},
    "microservices": {"microservices", "microservice", "service-oriented"},
    "distributed systems": {"distributed systems", "distributed architecture", "high availability"},
    "kafka": {"kafka", "apache kafka"},
    "celery": {"celery"},
    "sqlalchemy": {"sqlalchemy"},
    "llm integration": {"llm", "llms", "llm integration", "generative ai", "genai", "openai", "langchain"},
    "rag": {"rag", "retrieval augmented generation", "vector database"},
    "pytorch": {"pytorch"},
    "machine learning": {"machine learning", "ml"},
    "system design": {"system design", "backend architecture"},
}

CRITICAL_SPECIALIZED_SKILLS = {"cuda", "rust", "c++", "security clearance", "embedded"}

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "will", "have", "are",
    "our", "you", "their", "into", "about", "using", "across", "within", "including",
    "work", "working", "team", "teams", "role", "position", "company", "experience",
    "years", "ability", "strong", "skills", "knowledge", "preferred", "required",
}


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
    low = raw.strip().lower()
    for canon, aliases in SKILL_SYNONYMS.items():
        if low == canon or low in aliases:
            return canon
    return low


def _contains_alias(text_lower: str, alias: str) -> bool:
    if alias in {"c++", "c#"}:
        return alias in text_lower
    return bool(re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", text_lower))


def _extract_job_skills(
    title: str,
    description: str | None,
    explicit_required: list[str],
    explicit_preferred: list[str],
) -> tuple[set[str], set[str]]:
    """Return (required_skills, preferred_skills) as canonical keys."""
    req: set[str] = {_canonical_skill(s) for s in explicit_required if s.strip()}
    pref: set[str] = {_canonical_skill(s) for s in explicit_preferred if s.strip()}

    full_text = f"{title}\n{description or ''}".lower()
    # Split preferred/nice-to-have section if present
    pref_split = re.split(
        r"(?:preferred qualifications|nice to have|bonus points|good to have|desired skills)",
        full_text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    main_part = pref_split[0]
    pref_part = pref_split[1] if len(pref_split) > 1 else ""

    for canon, aliases in SKILL_SYNONYMS.items():
        if any(_contains_alias(main_part, a) for a in aliases):
            req.add(canon)
        elif pref_part and any(_contains_alias(pref_part, a) for a in aliases):
            pref.add(canon)

    pref -= req
    return req, pref


def _score_skills(
    resume_skills: set[str],
    job_required: set[str],
    job_preferred: set[str],
) -> tuple[float, list[str], list[str], list[str]]:
    if not job_required and not job_preferred:
        return 60.0, [], [], []

    total_weight = 0.0
    earned_weight = 0.0
    matched: list[str] = []
    missing: list[str] = []
    blockers: list[str] = []

    for skill in sorted(job_required):
        w = 2.0
        total_weight += w
        if skill in resume_skills:
            earned_weight += w
            matched.append(skill)
        else:
            missing.append(skill)
            if skill in CRITICAL_SPECIALIZED_SKILLS:
                blockers.append(f"Missing specialized required skill: {skill.upper()}")

    for skill in sorted(job_preferred):
        w = 1.0
        total_weight += w
        if skill in resume_skills:
            earned_weight += w
            matched.append(skill)
        else:
            missing.append(skill)

    score = round((earned_weight / total_weight) * 100.0, 2) if total_weight > 0 else 50.0
    return score, matched, missing, blockers


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z][a-z0-9+#.-]{2,}", text.lower())
    return {t for t in tokens if t not in _STOPWORDS}


def _score_responsibilities(resume_responsibilities: list[str], resume_raw: str, job_desc: str | None) -> float:
    if not job_desc or len(job_desc.strip()) < 20:
        return 55.0
    resume_corpus = " ".join(resume_responsibilities) + " " + (resume_raw or "")
    res_tokens = _tokenize(resume_corpus)
    job_tokens = _tokenize(job_desc)
    if not res_tokens or not job_tokens:
        return 50.0

    overlap = res_tokens & job_tokens
    # Coverage of job tokens weighted gently so long JDs don't unfairly zero out strong matches
    recall = len(overlap) / max(1, min(len(job_tokens), 60))
    return round(min(100.0, recall * 135.0), 2)


def _score_experience(
    candidate_years: float,
    job_min_years: float | None,
    job_max_years: float | None,
    job_title: str,
    job_desc: str | None,
) -> tuple[float, list[str]]:
    blockers: list[str] = []
    low = job_min_years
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
        if job_max_years is not None and candidate_years > job_max_years + 3:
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


def _score_title(target_titles: list[str], job_title: str) -> float:
    if not target_titles or not job_title:
        return 50.0
    norm_job = job_title.strip().lower()
    job_tokens = _tokenize(norm_job)
    best = 0.0
    for target in target_titles:
        t_low = target.strip().lower()
        if t_low == norm_job or t_low in norm_job or norm_job in t_low:
            return 100.0
        t_tokens = _tokenize(t_low)
        if not t_tokens or not job_tokens:
            continue
        jaccard = len(t_tokens & job_tokens) / len(t_tokens | job_tokens)
        coverage = len(t_tokens & job_tokens) / len(t_tokens)
        sim = max(jaccard, coverage * 0.9) * 100.0
        if sim > best:
            best = sim
    return round(min(100.0, best), 2)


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
    weights: dict[str, float] | None = None,
) -> MatchBreakdown:
    """Compute explainable weighted match score (0-100). Location is intentionally excluded."""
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

    canon_resume_skills = {_canonical_skill(s) for s in resume_skills if s.strip()}
    job_req, job_pref = _extract_job_skills(
        job_title, job_description, job_required_skills, job_preferred_skills
    )

    skills_score, matched, missing, skill_blockers = _score_skills(
        canon_resume_skills, job_req, job_pref
    )
    resp_score = _score_responsibilities(resume_responsibilities, resume_raw_text, job_description)
    exp_score, exp_blockers = _score_experience(
        resume_years_of_experience, job_min_years, job_max_years, job_title, job_description
    )
    title_score = _score_title(resume_target_titles, job_title)

    total = round(
        w_skills * skills_score
        + w_resp * resp_score
        + w_exp * exp_score
        + w_title * title_score,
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
        "priority_tier": (
            "excellent" if total >= 80.0 else ("good" if total >= 65.0 else "low")
        ),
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


async def score_and_persist_job(
    db: AsyncSession,
    *,
    job: JobPosting,
    resume: ResumeProfile,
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
        weights=weights,
    )
    is_eligible = job.location_eligibility == "eligible" and breakdown.total_score >= threshold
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
