"""Resume file extraction and versioned profile management."""

from __future__ import annotations

import io
import re
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.matching import ResumeProfile

# Curated engineering skill vocabulary for automatic extraction from uploaded resumes
KNOWN_SKILLS = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "Go",
    "Java",
    "TypeScript",
    "JavaScript",
    "Node.js",
    "React",
    "Next.js",
    "C++",
    "Rust",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "REST APIs",
    "GraphQL",
    "gRPC",
    "Docker",
    "Kubernetes",
    "AWS",
    "GCP",
    "Azure",
    "Terraform",
    "Linux",
    "CI/CD",
    "Microservices",
    "Distributed Systems",
    "Kafka",
    "RabbitMQ",
    "Celery",
    "SQLAlchemy",
    "LLM Integration",
    "RAG",
    "PyTorch",
    "Machine Learning",
    "System Design",
    "Git",
]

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
    """Deterministically extract skills, responsibilities, titles, and experience from resume text."""
    lower = raw_text.lower()
    detected_skills: list[str] = []
    for skill in KNOWN_SKILLS:
        pat = re.compile(rf"(?<!\w){re.escape(skill.lower())}(?!\w)")
        if pat.search(lower):
            detected_skills.append(skill)

    # Extract bullet-like responsibility lines
    responsibilities: list[str] = []
    for line in raw_text.splitlines():
        clean = line.strip().lstrip("•-*–— ").strip()
        if 30 <= len(clean) <= 260 and any(
            verb in clean.lower()
            for verb in (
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
            )
        ):
            responsibilities.append(clean)

    # Estimate years of experience if explicitly mentioned
    years = 2.5
    m_exp = re.search(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?experience", lower)
    if m_exp:
        years = min(30.0, float(m_exp.group(1)))

    return {
        "skills": detected_skills or DEFAULT_INITIAL_RESUME["skills"],
        "responsibilities": responsibilities[:15] or DEFAULT_INITIAL_RESUME["responsibilities"],
        "target_titles": DEFAULT_INITIAL_RESUME["target_titles"],
        "years_of_experience": years,
        "education": DEFAULT_INITIAL_RESUME["education"],
    }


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
