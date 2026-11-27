"""Resume PDF/text/JSON import and LLM-assisted profile parsing."""

from __future__ import annotations

import json
import re
from typing import Any

from app.forge.llm_client import ChatRequest, LLMClient, TraceHook
from app.forge.schemas import (
    Basics,
    EducationEntry,
    ProjectEntry,
    SkillGroup,
    VerifiedBullet,
    VerifiedCareerProfile,
    WorkEntry,
    utc_iso,
)
from app.services.resume_service import extract_text_from_upload, parse_resume_text

LLM_PARSE_SYSTEM = (
    "You are a factual resume structure extractor. Convert raw text extracted from a candidate's resume into structured JSON.\n"
    "STRICT GROUND-TRUTH RULES:\n"
    "1. Extract ONLY facts, companies, titles, dates, projects, skills, education, and accomplishments explicitly present in the resume text.\n"
    "2. NEVER invent companies, dates, metrics, skills, or responsibilities not written in the resume text.\n"
    "3. Preserve each work or project bullet's concrete wording and metrics faithfully.\n"
    "4. Group technical skills cleanly by category (e.g., Languages, Frameworks, Cloud & DevOps, Databases).\n"
    "5. Return ONLY valid JSON matching the schema."
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{3}\)?[\s\-]?)?\d{3}[\s\-]?\d{4}")
_URL_GH_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.\-]+", re.IGNORECASE)
_URL_LI_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.\-]+", re.IGNORECASE)


def extract_uploaded_resume_text(filename: str, raw_bytes: bytes) -> str:
    text = extract_text_from_upload(filename or "resume.txt", raw_bytes)
    if not text.strip():
        raise ValueError("Uploaded resume file is empty or could not be extracted")
    return text.strip()


def parse_profile_deterministic(
    *,
    profile_id: str,
    user_id: str,
    name_override: str,
    raw_content: str,
    auto_verify: bool = True,
) -> VerifiedCareerProfile:
    trimmed = raw_content.strip()
    if not trimmed:
        raise ValueError("Resume content must not be empty")

    # Direct JSON VerifiedCareerProfile import
    if trimmed.startswith("{"):
        data = json.loads(trimmed)
        prof = VerifiedCareerProfile.model_validate(data)
        prof.id = profile_id
        prof.user_id = user_id
        if name_override.strip():
            prof.basics.name = name_override.strip()
        prof.updated_at = utc_iso()
        return prof

    parsed = parse_resume_text(trimmed)
    lines = [ln.strip() for ln in trimmed.split("\n") if ln.strip()]

    inferred_name = name_override.strip()
    if not inferred_name and lines:
        first = lines[0]
        if len(first) <= 60 and "@" not in first and "http" not in first.lower():
            inferred_name = first
    if not inferred_name:
        inferred_name = "Candidate"

    email_m = _EMAIL_RE.search(trimmed)
    phone_m = _PHONE_RE.search(trimmed)
    gh_m = _URL_GH_RE.search(trimmed)
    li_m = _URL_LI_RE.search(trimmed)

    bullets = [
        VerifiedBullet(
            id=f"b-{i + 1}",
            entry_id="work-1",
            text=resp,
            verified=auto_verify,
            source_quote=resp,
            verified_at=utc_iso() if auto_verify else "",
        )
        for i, resp in enumerate(parsed.get("responsibilities") or [])
    ]

    if not bullets:
        bullet_lines = [
            ln.lstrip("-•* ").strip()
            for ln in lines
            if len(ln.lstrip("-•* ").strip().split()) >= 6
        ][:8]
        bullets = [
            VerifiedBullet(
                id=f"b-{i + 1}",
                entry_id="work-1",
                text=bt,
                verified=auto_verify,
                source_quote=bt,
                verified_at=utc_iso() if auto_verify else "",
            )
            for i, bt in enumerate(bullet_lines)
        ]

    titles = parsed.get("target_titles") or ["Software Engineer"]
    work = [
        WorkEntry(
            id="work-1",
            company="Previous Experience",
            title=titles[0],
            start_date="2022",
            end_date="Present",
            bullets=bullets,
        )
    ] if bullets else []

    skills = [
        SkillGroup(category="Technical Skills", items=list(parsed.get("skills") or []))
    ] if parsed.get("skills") else []

    education = [
        EducationEntry(id=f"edu-{i + 1}", institution=ed, degree="")
        for i, ed in enumerate(parsed.get("education") or [])
    ]

    return VerifiedCareerProfile(
        id=profile_id,
        user_id=user_id,
        version=1,
        updated_at=utc_iso(),
        basics=Basics(
            name=inferred_name,
            headline=titles[0],
            email=email_m.group(0) if email_m else "",
            phone=phone_m.group(0) if phone_m else "",
            github=gh_m.group(0) if gh_m else "",
            linkedin=li_m.group(0) if li_m else "",
        ),
        work=work,
        projects=[],
        education=education,
        skills=skills,
    )


def _profile_parse_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["basics", "work", "projects", "skills", "education"],
        "properties": {
            "basics": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "headline": {"type": "string"},
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "location": {"type": "string"},
                    "github": {"type": "string"},
                    "linkedin": {"type": "string"},
                    "summary": {"type": "string"},
                },
            },
            "work": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "company": {"type": "string"},
                        "title": {"type": "string"},
                        "location": {"type": "string"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "projects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "tech_stack": {"type": "array", "items": {"type": "string"}},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "skills": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string"},
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "education": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "institution": {"type": "string"},
                        "degree": {"type": "string"},
                        "field": {"type": "string"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                    },
                },
            },
        },
    }


async def parse_profile_with_llm(
    *,
    client: LLMClient | None,
    profile_id: str,
    user_id: str,
    name_override: str,
    raw_text: str,
    auto_verify: bool = True,
    trace_hook: TraceHook | None = None,
) -> VerifiedCareerProfile:
    trimmed = raw_text.strip()
    if not trimmed:
        raise ValueError("Resume text must not be empty")
    if client is None or trimmed.startswith("{"):
        return parse_profile_deterministic(
            profile_id=profile_id,
            user_id=user_id,
            name_override=name_override,
            raw_content=trimmed,
            auto_verify=auto_verify,
        )

    user_prompt = (
        f"Parse the following resume text into structured JSON.\n"
        f"Candidate name override (if non-empty, use for basics.name): {name_override.strip()!r}\n\n"
        f"Resume Text:\n{trimmed}"
    )
    raw_json = await client.complete_json(
        ChatRequest(
            system_prompt=LLM_PARSE_SYSTEM,
            user_prompt=user_prompt,
            schema_name="profile_parse",
            json_schema=_profile_parse_schema(),
        ),
        trace_hook=trace_hook,
    )
    parsed = json.loads(raw_json)
    b_raw = parsed.get("basics") or {}
    now = utc_iso()

    basics = Basics(
        name=name_override.strip() or str(b_raw.get("name") or "").strip() or "Candidate",
        headline=str(b_raw.get("headline") or "").strip(),
        email=str(b_raw.get("email") or "").strip(),
        phone=str(b_raw.get("phone") or "").strip(),
        location=str(b_raw.get("location") or "").strip(),
        github=str(b_raw.get("github") or "").strip(),
        linkedin=str(b_raw.get("linkedin") or "").strip(),
        summary=str(b_raw.get("summary") or "").strip(),
    )

    bullet_seq = 1
    work: list[WorkEntry] = []
    for wi, w in enumerate(parsed.get("work") or []):
        if not isinstance(w, dict):
            continue
        eid = f"work-{wi + 1}"
        w_bullets: list[VerifiedBullet] = []
        for bt in w.get("bullets") or []:
            text = str(bt).strip()
            if not text:
                continue
            w_bullets.append(
                VerifiedBullet(
                    id=f"b-{bullet_seq}",
                    entry_id=eid,
                    text=text,
                    source_quote=text,
                    verified=auto_verify,
                    verified_at=now if auto_verify else "",
                )
            )
            bullet_seq += 1
        if w.get("company") or w.get("title") or w_bullets:
            work.append(
                WorkEntry(
                    id=eid,
                    company=str(w.get("company") or "").strip(),
                    title=str(w.get("title") or "").strip(),
                    location=str(w.get("location") or "").strip(),
                    start_date=str(w.get("start_date") or "").strip(),
                    end_date=str(w.get("end_date") or "").strip(),
                    bullets=w_bullets,
                )
            )

    projects: list[ProjectEntry] = []
    for pi, pr in enumerate(parsed.get("projects") or []):
        if not isinstance(pr, dict):
            continue
        eid = f"proj-{pi + 1}"
        p_bullets: list[VerifiedBullet] = []
        for bt in pr.get("bullets") or []:
            text = str(bt).strip()
            if not text:
                continue
            p_bullets.append(
                VerifiedBullet(
                    id=f"b-{bullet_seq}",
                    entry_id=eid,
                    text=text,
                    source_quote=text,
                    verified=auto_verify,
                    verified_at=now if auto_verify else "",
                )
            )
            bullet_seq += 1
        if pr.get("name") or p_bullets:
            projects.append(
                ProjectEntry(
                    id=eid,
                    name=str(pr.get("name") or "").strip(),
                    technologies=[str(t).strip() for t in (pr.get("tech_stack") or []) if str(t).strip()],
                    bullets=p_bullets,
                )
            )

    skills: list[SkillGroup] = []
    for sg in parsed.get("skills") or []:
        if isinstance(sg, dict):
            items = [str(x).strip() for x in (sg.get("items") or []) if str(x).strip()]
            if items:
                skills.append(SkillGroup(category=str(sg.get("category") or "Skills").strip(), items=items))

    education: list[EducationEntry] = []
    for ei, ed in enumerate(parsed.get("education") or []):
        if isinstance(ed, dict) and (ed.get("institution") or ed.get("degree")):
            education.append(
                EducationEntry(
                    id=f"edu-{ei + 1}",
                    institution=str(ed.get("institution") or "").strip(),
                    degree=str(ed.get("degree") or "").strip(),
                    field=str(ed.get("field") or "").strip(),
                    start_date=str(ed.get("start_date") or "").strip(),
                    end_date=str(ed.get("end_date") or "").strip(),
                )
            )

    return VerifiedCareerProfile(
        id=profile_id,
        user_id=user_id,
        version=1,
        updated_at=now,
        basics=basics,
        work=work,
        projects=projects,
        education=education,
        skills=skills,
    )
