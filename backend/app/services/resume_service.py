"""Resume file extraction and versioned profile management."""

from __future__ import annotations

import io
import logging
import re
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.matching import ResumeProfile
from app.services.skill_taxonomy import ALIAS_TO_CANON, SKILL_SYNONYMS

logger = logging.getLogger(__name__)

# Curated engineering skill vocabulary expanded from unified skill taxonomy
KNOWN_SKILLS = sorted(
    {
        *(canon for canon in SKILL_SYNONYMS),
        *(alias for aliases in SKILL_SYNONYMS.values() for alias in aliases if len(alias) >= 2),
        "RabbitMQ",
        "Power BI",
        "Microsoft Excel",
        "Browser APIs",
    },
    key=len,
    reverse=True,
)

DEFAULT_INITIAL_RESUME = {
    "filename": "initial_profile.txt",
    "raw_text": (
        "Software Engineer specializing in backend, full-stack, and AI-integrated systems. "
        "Experienced with Python, FastAPI, Go, REST APIs, GraphQL, PostgreSQL, MongoDB, "
        "Docker, Kubernetes, AWS, Microservices, and LLM Integration. "
        "Built scalable APIs, distributed background workers, data pipelines, and cloud deployments."
    ),
    "skills": [
        "Python",
        "FastAPI",
        "Go",
        "REST APIs",
        "GraphQL",
        "PostgreSQL",
        "MongoDB",
        "Docker",
        "Kubernetes",
        "AWS",
        "Microservices",
        "LLM Integration",
        "Redis",
        "SQLAlchemy",
        "CI/CD",
    ],
    "responsibilities": [
        "Design and build scalable backend REST and GraphQL APIs using Python, FastAPI, and Go",
        "Architect microservices, asynchronous workers, and distributed data pipelines",
        "Manage relational and NoSQL databases including PostgreSQL and MongoDB",
        "Containerize and deploy services using Docker, Kubernetes, and AWS cloud infrastructure",
        "Integrate LLM APIs and AI-assisted workflows into production software systems",
        "Write automated unit and integration tests and maintain observability and reliability",
    ],
    "target_titles": [
        "Software Engineer",
        "Backend Software Engineer",
        "Full Stack Software Engineer",
        "Python Developer",
        "Golang Developer",
        "AI Software Engineer",
        "Platform Engineer",
    ],
    "years_of_experience": 2.5,
    "education": ["B.Tech / B.E. in Computer Science or Engineering"],
}


def extract_text_from_upload(filename: str, raw_bytes: bytes) -> str:
    """Extract plain text (and embedded hyperlinks) from PDF, DOCX, or TXT/MD resume files."""
    lower = (filename or "").lower()
    if lower.endswith(".pdf"):
        import pdfplumber

        chunks: list[str] = []
        links: list[str] = []
        seen_links: set[str] = set()
        with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
            for page in pdf.pages:
                txt = page.extract_text(x_tolerance=1.5, y_tolerance=3) or ""
                if txt.strip():
                    chunks.append(txt.strip())
                for hl in page.hyperlinks or []:
                    uri = str((hl or {}).get("uri") or "").strip()
                    if uri.lower().startswith(("http://", "https://")) and uri not in seen_links:
                        seen_links.add(uri)
                        links.append(uri)
        combined = "\n".join(chunks)
        missing_links = [u for u in links if u not in combined]
        if missing_links:
            combined = f"{combined}\n\nExtracted Links: {', '.join(missing_links)}"
        return combined

    if lower.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(raw_bytes))
        return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())

    return raw_bytes.decode("utf-8", errors="replace").strip()


def parse_resume_text(raw_text: str) -> dict[str, Any]:
    """Deterministically extract skills, responsibilities, titles, education, and experience from resume text."""
    lower = raw_text.lower()
    detected_skills: list[str] = []
    seen_canon: set[str] = set()
    for skill in KNOWN_SKILLS:
        pat = re.compile(rf"(?<!\w){re.escape(skill.lower())}(?!\w)")
        if pat.search(lower):
            canon = ALIAS_TO_CANON.get(skill.lower(), skill.lower())
            if canon not in seen_canon:
                seen_canon.add(canon)
                detected_skills.append(canon)

    # Extract bullet-like responsibility lines
    action_verbs = (
        "built",
        "designed",
        "developed",
        "implemented",
        "architected",
        "deployed",
        "managed",
        "optimized",
        "integrated",
        "scaled",
        "maintained",
        "created",
        "led",
        "engineered",
        "automated",
        "configured",
        "migrated",
        "refactored",
        "tested",
        "shipped",
        "collaborated",
        "reduced",
        "improved",
        "increased",
    )
    responsibilities: list[str] = []
    education: list[str] = []
    target_titles: list[str] = []
    in_education = False

    edu_markers = (
        "b.tech",
        "b.e.",
        "b.s.",
        "bachelor",
        "m.tech",
        "m.s.",
        "master",
        "ph.d",
        "university",
        "institute of technology",
        "college of engineering",
    )
    title_markers = (
        "software engineer",
        "backend engineer",
        "full stack",
        "fullstack",
        "frontend engineer",
        "platform engineer",
        "devops engineer",
        "sde",
        "ml engineer",
        "ai engineer",
        "data engineer",
    )

    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        low_line = stripped.lower().strip(":")
        if low_line in ("education", "academic background"):
            in_education = True
            continue
        if low_line in ("experience", "work experience", "skills", "technical skills", "projects", "certifications"):
            in_education = False
            continue

        clean = stripped.lstrip("•-*–— ").strip()
        if in_education or any(m in clean.lower() for m in edu_markers):
            if 6 <= len(clean) <= 180 and clean not in education:
                education.append(clean)
        if 30 <= len(clean) <= 260 and any(verb in clean.lower() for verb in action_verbs):
            responsibilities.append(clean)
        elif len(clean) <= 90 and any(tm in clean.lower() for tm in title_markers):
            role_part = clean.split("|")[0].split(" at ")[0].strip()
            if role_part and role_part not in target_titles:
                target_titles.append(role_part)

    # Estimate years of experience from explicit mention or date-range span
    years = 2.5
    m_exp = re.search(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?experience", lower)
    if m_exp:
        years = min(30.0, float(m_exp.group(1)))
    else:
        year_hits = [int(y) for y in re.findall(r"\b(20[0-2]\d|199\d)\b", lower)]
        if year_hits:
            min_y = min(year_hits)
            max_y = datetime.now().year if "present" in lower or "current" in lower else max(year_hits)
            if max_y >= min_y:
                years = round(min(30.0, max(0.5, float(max_y - min_y))), 1)

    return {
        "skills": detected_skills or DEFAULT_INITIAL_RESUME["skills"],
        "responsibilities": responsibilities[:15] or DEFAULT_INITIAL_RESUME["responsibilities"],
        "target_titles": target_titles[:6] or DEFAULT_INITIAL_RESUME["target_titles"],
        "years_of_experience": years,
        "education": education[:5] or DEFAULT_INITIAL_RESUME["education"],
    }


def trigger_rescore_and_invalidate_cache(owner_id: int | None = None) -> bool:
    """Invalidate job/monitoring read caches and safely enqueue background open-job rescoring."""
    from app.services.cache import api_cache

    api_cache.invalidate_prefix("jobs:")
    api_cache.invalidate_prefix("monitoring:")
    try:
        from app.workers.process_tasks import rescore_all_open_jobs

        rescore_all_open_jobs.delay(owner_id=owner_id)
        return True
    except Exception as exc:
        logger.warning("[Resume] Failed to enqueue rescore_all_open_jobs (owner_id=%s): %s", owner_id, exc)
        return False


async def get_active_resume(
    db: AsyncSession, *, owner_id: int | None = None
) -> ResumeProfile | None:
    stmt = select(ResumeProfile).where(ResumeProfile.is_active.is_(True))
    if owner_id is not None:
        stmt = stmt.where(ResumeProfile.owner_id == owner_id)
    res = await db.execute(stmt.order_by(ResumeProfile.version.desc()).limit(1))
    return res.scalar_one_or_none()


async def list_resume_versions(
    db: AsyncSession, *, owner_id: int | None = None
) -> list[ResumeProfile]:
    stmt = select(ResumeProfile)
    if owner_id is not None:
        stmt = stmt.where(ResumeProfile.owner_id == owner_id)
    res = await db.execute(stmt.order_by(ResumeProfile.version.desc()))
    return list(res.scalars().all())


async def create_resume_version(
    db: AsyncSession,
    *,
    raw_text: str,
    skills: list[str],
    responsibilities: list[str],
    target_titles: list[str],
    years_of_experience: float,
    education: list[str],
    filename: str | None = None,
    owner_id: int | None = None,
) -> ResumeProfile:
    max_ver_stmt = select(func.max(ResumeProfile.version))
    if owner_id is not None:
        max_ver_stmt = max_ver_stmt.where(ResumeProfile.owner_id == owner_id)
    max_ver_res = await db.execute(max_ver_stmt)
    next_version = int(max_ver_res.scalar() or 0) + 1

    deactivate_stmt = update(ResumeProfile).values(is_active=False)
    if owner_id is not None:
        deactivate_stmt = deactivate_stmt.where(ResumeProfile.owner_id == owner_id)
    await db.execute(deactivate_stmt)

    profile = ResumeProfile(
        owner_id=owner_id,
        version=next_version,
        is_active=True,
        filename=filename,
        raw_text=raw_text,
        skills_json=[s.strip() for s in skills if s.strip()],
        responsibilities_json=[r.strip() for r in responsibilities if r.strip()],
        target_titles_json=[t.strip() for t in target_titles if t.strip()],
        years_of_experience=years_of_experience,
        education_json=[e.strip() for e in education if e.strip()],
    )
    db.add(profile)
    await db.flush()
    return profile


async def activate_resume_version(
    db: AsyncSession, profile_id: int, *, owner_id: int | None = None
) -> ResumeProfile | None:
    """Activate an existing resume profile version by ID (scoped to owner_id when provided)."""
    target = await db.get(ResumeProfile, profile_id)
    if target is None:
        return None
    if owner_id is not None and target.owner_id != owner_id:
        return None
    deactivate_stmt = update(ResumeProfile).values(is_active=False)
    if owner_id is not None:
        deactivate_stmt = deactivate_stmt.where(ResumeProfile.owner_id == owner_id)
    await db.execute(deactivate_stmt)
    target.is_active = True
    await db.flush()
    return target


async def ensure_default_resume(db: AsyncSession, owner_id: int | None = None) -> ResumeProfile:
    existing = await get_active_resume(db, owner_id=owner_id)
    if existing is not None:
        return existing
    return await create_resume_version(
        db,
        raw_text=DEFAULT_INITIAL_RESUME["raw_text"],
        skills=list(DEFAULT_INITIAL_RESUME["skills"]),
        responsibilities=list(DEFAULT_INITIAL_RESUME["responsibilities"]),
        target_titles=list(DEFAULT_INITIAL_RESUME["target_titles"]),
        years_of_experience=float(DEFAULT_INITIAL_RESUME["years_of_experience"]),
        education=list(DEFAULT_INITIAL_RESUME["education"]),
        filename=str(DEFAULT_INITIAL_RESUME["filename"]),
        owner_id=owner_id,
    )
