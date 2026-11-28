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
    "1. Extract ONLY facts, companies, titles, dates, projects, skills, education, certifications, awards, and accomplishments explicitly present in the resume text.\n"
    "2. NEVER invent companies, dates, metrics, skills, or responsibilities not written in the resume text.\n"
    "3. Extract EVERY role/company as its own entry in `work`, preserving each bullet's concrete wording and metrics faithfully.\n"
    "4. Group technical skills cleanly by category in `skills` (e.g., Languages, Backend & APIs, Cloud & Platform, Databases, AI/ML, Frontend).\n"
    "5. Extract `basics` including name, headline, email, phone, location, linkedin, github, portfolio (check any 'Extracted Links:' line), and summary.\n"
    "6. Extract `education` with institution, degree, field, start_date, end_date, and score (CGPA/percentage if present).\n"
    "7. Extract `certifications` and `awards` as lists of strings when present.\n"
    "8. Return ONLY valid JSON matching the exact schema keys (`basics`, `work`, `projects`, `skills`, `education`, `certifications`, `awards`, `target_titles`)."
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


def _detect_section_heading(line: str) -> str:
    """Ported from ResumeForge parser.go detectSectionHeading."""
    norm = line.strip().strip(":").strip().lower()
    if norm in ("summary", "profile", "objective", "professional summary"):
        return "summary"
    if norm in ("experience", "work experience", "employment", "professional experience"):
        return "work"
    if norm in ("projects", "selected projects", "key projects"):
        return "projects"
    if norm in ("skills", "technical skills", "core skills"):
        return "skills"
    if norm == "education":
        return "education"
    return ""


def _split_role_header(line: str) -> tuple[str, str, str]:
    """Ported from ResumeForge parser.go splitRoleHeader."""
    parts = [p.strip() for p in line.split("|") if p.strip()]
    if len(parts) >= 3:
        return parts[0], parts[1], parts[2]
    if len(parts) == 2:
        return parts[0], parts[1], ""
    if " at " in line:
        left, right = line.split(" at ", 1)
        return left.strip(), right.strip(), ""
    return line.strip(), "Employer", ""


def parse_profile_deterministic(
    *,
    profile_id: str,
    user_id: str,
    name_override: str,
    raw_content: str,
    auto_verify: bool = True,
) -> VerifiedCareerProfile:
    """Section-by-section deterministic parser ported from ResumeForge parser.go (no fabrication)."""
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

    now = utc_iso()
    lines = [ln.strip() for ln in trimmed.replace("\r\n", "\n").split("\n")]
    non_empty = [ln for ln in lines if ln]

    email_m = _EMAIL_RE.search(trimmed)
    phone_m = _PHONE_RE.search(trimmed)
    gh_m = _URL_GH_RE.search(trimmed)
    li_m = _URL_LI_RE.search(trimmed)

    name = name_override.strip()
    headline = ""
    summary = ""
    work: list[WorkEntry] = []
    projects: list[ProjectEntry] = []
    skills: list[SkillGroup] = []
    education: list[EducationEntry] = []

    section = ""
    cur_work: WorkEntry | None = None
    cur_proj: ProjectEntry | None = None
    bullet_idx = 1

    def flush_work() -> None:
        nonlocal cur_work
        if cur_work is not None:
            work.append(cur_work)
            cur_work = None

    def flush_proj() -> None:
        nonlocal cur_proj
        if cur_proj is not None:
            projects.append(cur_proj)
            cur_proj = None

    for i, line in enumerate(non_empty):
        heading = _detect_section_heading(line)
        if heading:
            flush_work()
            flush_proj()
            section = heading
            continue

        if i == 0 and not name and "@" not in line and "http" not in line.lower() and len(line) <= 70:
            name = line
            continue
        if i == 1 and not headline and "@" not in line and "http" not in line.lower() and len(line) < 90:
            headline = line
            continue

        is_bullet = line.startswith(("- ", "* ", "•", "– ", "— "))
        clean_bullet = line.lstrip("-*•–— ").strip()

        if section == "summary":
            summary = f"{summary} {clean_bullet}".strip() if summary else clean_bullet
        elif section == "skills":
            cat = "Core Skills"
            items_raw = clean_bullet
            if ":" in clean_bullet:
                before, after = clean_bullet.split(":", 1)
                cat = before.strip() or "Core Skills"
                items_raw = after
            items = [x.strip() for x in items_raw.split(",") if x.strip()]
            if items:
                skills.append(SkillGroup(category=cat, items=items))
        elif section == "education":
            education.append(
                EducationEntry(
                    id=f"edu-{len(education) + 1}",
                    institution=clean_bullet,
                    degree="",
                )
            )
        elif section == "projects":
            if is_bullet:
                if cur_proj is None:
                    cur_proj = ProjectEntry(id=f"proj-{len(projects) + 1}", name="Project")
                cur_proj.bullets.append(
                    VerifiedBullet(
                        id=f"b-{bullet_idx}",
                        entry_id=cur_proj.id,
                        text=clean_bullet,
                        source_quote=clean_bullet,
                        verified=auto_verify,
                        verified_at=now if auto_verify else "",
                    )
                )
                bullet_idx += 1
            else:
                flush_proj()
                cur_proj = ProjectEntry(id=f"proj-{len(projects) + 1}", name=line)
        else:
            if is_bullet:
                if cur_work is None:
                    cur_work = WorkEntry(
                        id=f"work-{len(work) + 1}",
                        company="Employer",
                        title=headline or "Engineer",
                    )
                cur_work.bullets.append(
                    VerifiedBullet(
                        id=f"b-{bullet_idx}",
                        entry_id=cur_work.id,
                        text=clean_bullet,
                        source_quote=clean_bullet,
                        verified=auto_verify,
                        verified_at=now if auto_verify else "",
                    )
                )
                bullet_idx += 1
            elif section == "work":
                flush_work()
                role_title, company_name, dates = _split_role_header(line)
                cur_work = WorkEntry(
                    id=f"work-{len(work) + 1}",
                    company=company_name,
                    title=role_title,
                    start_date=dates,
                )

    flush_work()
    flush_proj()

    # Fallback skill detection from raw text only when no explicit Skills section was parsed
    if not skills:
        det_skills = parse_resume_text(trimmed).get("skills") or []
        if det_skills:
            skills.append(SkillGroup(category="Technical Skills", items=list(det_skills)))

    target_titles = list(
        dict.fromkeys(
            t for t in ([headline] + [w.title for w in work]) if t and t.strip()
        )
    ) or ["Software Engineer"]

    return VerifiedCareerProfile(
        id=profile_id,
        user_id=user_id,
        version=1,
        updated_at=now,
        target_titles=target_titles,
        basics=Basics(
            name=name or "Candidate",
            headline=headline or target_titles[0],
            summary=summary,
            email=email_m.group(0) if email_m else "",
            phone=phone_m.group(0) if phone_m else "",
            github=gh_m.group(0) if gh_m else "",
            linkedin=li_m.group(0) if li_m else "",
        ),
        work=work,
        projects=projects,
        education=education,
        skills=skills,
    )


def _profile_parse_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["basics", "work", "projects", "skills", "education", "certifications", "awards"],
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
                    "portfolio": {"type": "string"},
                    "summary": {"type": "string"},
                },
            },
            "target_titles": {"type": "array", "items": {"type": "string"}},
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
                        "role": {"type": "string"},
                        "url": {"type": "string"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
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
                        "score": {"type": "string"},
                    },
                },
            },
            "certifications": {"type": "array", "items": {"type": "string"}},
            "awards": {"type": "array", "items": {"type": "string"}},
        },
    }


def _bullet_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("text") or item.get("description") or item.get("bullet") or "").strip()
    return str(item or "").strip()


def _string_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            parts = [
                str(item.get(k) or "").strip()
                for k in ("name", "title", "issuer", "organization", "date", "year")
                if str(item.get(k) or "").strip()
            ]
            val = " — ".join(parts)
        else:
            val = str(item or "").strip()
        if val and val not in out:
            out.append(val)
    return out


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
        f"Parse the following resume text into structured JSON using the exact schema keys.\n"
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
    if not isinstance(parsed, dict):
        raise RuntimeError("LLM profile parser returned non-object JSON")

    b_raw = parsed.get("basics") or parsed.get("personal_info") or parsed.get("contact") or {}
    if not isinstance(b_raw, dict):
        b_raw = {}
    now = utc_iso()

    # Ground-truth regex backfill if LLM omitted explicit contact links/email/phone
    email_m = _EMAIL_RE.search(trimmed)
    phone_m = _PHONE_RE.search(trimmed)
    gh_m = _URL_GH_RE.search(trimmed)
    li_m = _URL_LI_RE.search(trimmed)

    top_summary = str(
        b_raw.get("summary")
        or parsed.get("summary")
        or parsed.get("professional_summary")
        or ""
    ).strip()

    basics = Basics(
        name=name_override.strip()
        or str(b_raw.get("name") or parsed.get("name") or "").strip()
        or "Candidate",
        headline=str(b_raw.get("headline") or b_raw.get("title") or parsed.get("headline") or "").strip(),
        email=str(b_raw.get("email") or "").strip() or (email_m.group(0) if email_m else ""),
        phone=str(b_raw.get("phone") or "").strip() or (phone_m.group(0) if phone_m else ""),
        location=str(b_raw.get("location") or "").strip(),
        github=str(b_raw.get("github") or "").strip() or (gh_m.group(0) if gh_m else ""),
        linkedin=str(b_raw.get("linkedin") or "").strip() or (li_m.group(0) if li_m else ""),
        portfolio=str(b_raw.get("portfolio") or b_raw.get("website") or "").strip(),
        summary=top_summary,
    )

    raw_work = (
        parsed.get("work")
        or parsed.get("experience")
        or parsed.get("professional_experience")
        or parsed.get("work_experience")
        or []
    )
    bullet_seq = 1
    work: list[WorkEntry] = []
    for wi, w in enumerate(raw_work if isinstance(raw_work, list) else []):
        if not isinstance(w, dict):
            continue
        eid = f"work-{wi + 1}"
        w_bullets: list[VerifiedBullet] = []
        raw_bullets = w.get("bullets") or w.get("responsibilities") or w.get("highlights") or []
        for bt in raw_bullets if isinstance(raw_bullets, list) else []:
            text = _bullet_text(bt)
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
        if w.get("company") or w.get("title") or w.get("role") or w_bullets:
            work.append(
                WorkEntry(
                    id=eid,
                    company=str(w.get("company") or w.get("organization") or "").strip(),
                    title=str(w.get("title") or w.get("role") or w.get("position") or "").strip(),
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
        raw_pb = pr.get("bullets") or pr.get("highlights") or []
        for bt in raw_pb if isinstance(raw_pb, list) else []:
            text = _bullet_text(bt)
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
            techs = pr.get("tech_stack") or pr.get("technologies") or []
            projects.append(
                ProjectEntry(
                    id=eid,
                    name=str(pr.get("name") or "").strip(),
                    role=str(pr.get("role") or "").strip(),
                    url=str(pr.get("url") or "").strip(),
                    start_date=str(pr.get("start_date") or "").strip(),
                    end_date=str(pr.get("end_date") or "").strip(),
                    technologies=[str(t).strip() for t in techs if str(t).strip()]
                    if isinstance(techs, list)
                    else [],
                    bullets=p_bullets,
                )
            )

    skills: list[SkillGroup] = []
    raw_skills = parsed.get("skills") or parsed.get("technical_skills") or []
    if isinstance(raw_skills, dict):
        for cat, vals in raw_skills.items():
            if isinstance(vals, list):
                items = [str(x).strip() for x in vals if str(x).strip()]
            elif isinstance(vals, str):
                items = [x.strip() for x in vals.split(",") if x.strip()]
            else:
                items = []
            if items:
                skills.append(SkillGroup(category=str(cat).strip() or "Skills", items=items))
    elif isinstance(raw_skills, list):
        flat_items: list[str] = []
        for sg in raw_skills:
            if isinstance(sg, dict):
                raw_items = sg.get("items") or sg.get("skills") or []
                items = (
                    [str(x).strip() for x in raw_items if str(x).strip()]
                    if isinstance(raw_items, list)
                    else [x.strip() for x in str(raw_items).split(",") if x.strip()]
                )
                if items:
                    skills.append(
                        SkillGroup(category=str(sg.get("category") or sg.get("name") or "Skills").strip(), items=items)
                    )
            elif isinstance(sg, str) and sg.strip():
                flat_items.append(sg.strip())
        if flat_items:
            skills.append(SkillGroup(category="Technical Skills", items=flat_items))

    # Deterministic fallback if LLM returned no skills
    if not skills:
        det_skills = parse_resume_text(trimmed).get("skills") or []
        if det_skills:
            skills.append(SkillGroup(category="Technical Skills", items=list(det_skills)))

    education: list[EducationEntry] = []
    for ei, ed in enumerate(parsed.get("education") or []):
        if isinstance(ed, dict) and (ed.get("institution") or ed.get("school") or ed.get("degree")):
            education.append(
                EducationEntry(
                    id=f"edu-{ei + 1}",
                    institution=str(ed.get("institution") or ed.get("school") or "").strip(),
                    degree=str(ed.get("degree") or "").strip(),
                    field=str(ed.get("field") or ed.get("major") or "").strip(),
                    start_date=str(ed.get("start_date") or "").strip(),
                    end_date=str(ed.get("end_date") or "").strip(),
                    score=str(ed.get("score") or ed.get("gpa") or ed.get("cgpa") or "").strip(),
                )
            )

    certifications = _string_list(
        parsed.get("certifications") or parsed.get("certifications_and_recognition") or []
    )
    awards = _string_list(parsed.get("awards") or parsed.get("recognition") or [])
    target_titles = _string_list(parsed.get("target_titles") or [])
    if not target_titles and work:
        seen_t: set[str] = set()
        for w in work:
            if w.title and w.title.lower() not in seen_t:
                seen_t.add(w.title.lower())
                target_titles.append(w.title)

    # region agent log
    try:
        import time as _t
        from pathlib import Path

        p = Path(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-8be64c.log")
        if p.parent.exists():
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"sessionId": "8be64c", "runId": "post-fix", "hypothesisId": "H6/H7", "location": "profile_parser.py:parse_profile_with_llm", "message": "AI profile parsed", "data": {"work_count": len(work), "total_bullets": sum(len(w.bullets) for w in work), "skills_groups": len(skills), "education_count": len(education), "certs_count": len(certifications), "awards_count": len(awards), "has_linkedin": bool(basics.linkedin), "has_github": bool(basics.github)}, "timestamp": int(_t.time() * 1000)}) + "\n")
    except Exception:
        pass
    # endregion

    return VerifiedCareerProfile(
        id=profile_id,
        user_id=user_id,
        version=1,
        updated_at=now,
        target_titles=target_titles,
        basics=basics,
        work=work,
        projects=projects,
        education=education,
        skills=skills,
        certifications=certifications,
        awards=awards,
    )
