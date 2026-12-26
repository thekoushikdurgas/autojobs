"""Bounded Loop A generator (max 2 passes) with strict bullet provenance."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from app.forge.llm_client import ChatRequest, LLMClient, TraceHook
from app.forge.schemas import (
    EvaluatorReport,
    JobAnalysis,
    JobPostingInput,
    MatchPlan,
    SkillGroup,
    TailoredBullet,
    TailoredProjectEntry,
    TailoredResume,
    TailoredWorkEntry,
    ThreeScoreReport,
    VerifiedCareerProfile,
    utc_iso,
)
from app.forge.validator import evaluate_all

MAX_REFINEMENT_PASSES = 2

GENERATOR_SYSTEM_PROMPT = (
    "You are an expert technical resume writer tailoring a resume strictly from a Verified Career Profile.\n"
    "HARD NON-NEGOTIABLE RULES:\n"
    "1. NEVER invent companies, job titles, dates, projects, technologies, skills, or numbers/metrics.\n"
    "2. NEVER write vague, generic filler bullets (e.g., 'Worked on backend systems', 'Improved performance'). "
    "Every bullet must state concrete technologies, engineering action, and verifiable scope/outcome from the source bullet.\n"
    "3. Every single bullet in your output MUST cite its exact 'source_bullet_id' and 'source_entry_id' from the Verified Career Profile.\n"
    "4. Keep job titles, company names, and dates IDENTICAL to the verified profile.\n"
    "5. Only include skills in 'skills' that exist in the Verified Career Profile.\n"
    "6. Return ONLY valid JSON matching the schema."
)

ProgressHook = Callable[[int, TailoredResume, ThreeScoreReport], Awaitable[None] | None]


def _generator_schema() -> dict[str, Any]:
    bullet_schema = {
        "type": "object",
        "required": ["source_bullet_id", "tailored_text"],
        "properties": {
            "source_bullet_id": {"type": "string"},
            "tailored_text": {"type": "string"},
            "selection_reason": {"type": "string"},
        },
    }
    return {
        "type": "object",
        "required": ["summary", "skills", "work", "projects"],
        "properties": {
            "summary": {"type": "string"},
            "skills": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["category", "items"],
                    "properties": {
                        "category": {"type": "string"},
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "work": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["source_entry_id", "bullets"],
                    "properties": {
                        "source_entry_id": {"type": "string"},
                        "bullets": {"type": "array", "items": bullet_schema},
                    },
                },
            },
            "projects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["source_entry_id", "bullets"],
                    "properties": {
                        "source_entry_id": {"type": "string"},
                        "bullets": {"type": "array", "items": bullet_schema},
                    },
                },
            },
        },
    }


def _build_pass1_guidance(eval_report: EvaluatorReport, plan: MatchPlan) -> str:
    lines: list[str] = []
    if plan.skill_gaps.supported_by_profile:
        lines.append(
            "Surface these verified skills from experience into Skills/Summary: "
            + ", ".join(plan.skill_gaps.supported_by_profile)
        )
    if plan.prioritized_tech:
        lines.append(f"Prioritize verified skills: {', '.join(plan.prioritized_tech[:12])}")
    for f in eval_report.findings:
        if f.fixable_by_ai and f.action_note:
            lines.append(f"- [{f.importance}] {f.requirement}: {f.action_note}")
    return (
        "\n".join(lines)
        or "Prioritize bullets matching critical and high JD requirements; omit redundant low-relevance bullets."
    )


def _build_pass2_guidance(score: ThreeScoreReport, analysis: JobAnalysis) -> str:
    lines: list[str] = []
    if score.requirement_coverage.injectable_keywords:
        lines.append(
            "These verified keywords exist in the master profile but are still missing from the tailored draft: "
            + ", ".join(score.requirement_coverage.injectable_keywords[:10])
            + ". Incorporate them truthfully where supported."
        )
    for issue in score.resume_quality.issues[:8]:
        lines.append(f"Fix writing issue at {issue.path} ({issue.rule}): {issue.message}")
    if (
        score.requirement_coverage.title_match is not None
        and score.requirement_coverage.title_match < 75.0
        and analysis.role_title.strip()
    ):
        lines.append(
            f'Reference target role alignment ("{analysis.role_title.strip()}") naturally in the summary without altering past job titles.'
        )
    return "\n".join(lines) or "Refine wording clarity while keeping 100% factual grounding."


def _needs_refinement(score: ThreeScoreReport, eval_report: EvaluatorReport) -> bool:
    if score.requirement_coverage.injectable_keywords:
        return True
    if any(i.severity == "hard" for i in score.resume_quality.issues):
        return True
    if score.resume_quality.score < 85.0:
        return True
    if any(f.fixable_by_ai and f.status != "strong" for f in eval_report.findings):
        return True
    return False


def _assemble_tailored(
    raw_out: dict[str, Any],
    profile: VerifiedCareerProfile,
    job: JobPostingInput,
    pass_num: int,
) -> TailoredResume:
    verified_idx = profile.verified_bullet_index()
    work_map = {w.id: w for w in profile.work}
    proj_map = {p.id: p for p in profile.projects}

    llm_work_by_id = {
        str(w.get("source_entry_id", "")): w.get("bullets") or []
        for w in (raw_out.get("work") or [])
        if isinstance(w, dict)
    }
    work_entries: list[TailoredWorkEntry] = []
    for src_w in profile.work:
        src_w_bullet_ids = {b.id for b in src_w.bullets}
        chosen_raw = llm_work_by_id.get(src_w.id, [])
        chosen_ids: set[str] = set()
        bullets: list[TailoredBullet] = []
        for item in chosen_raw:
            if not isinstance(item, dict):
                continue
            bid = str(item.get("source_bullet_id") or "").strip()
            src_b = verified_idx.get(bid)
            if (
                not src_b
                or (
                    src_b.entry_id != src_w.id
                    and not (src_b.entry_id == "" and bid in src_w_bullet_ids)
                )
                or bid in chosen_ids
            ):
                continue
            chosen_ids.add(bid)
            t_text = str(item.get("tailored_text") or "").strip() or src_b.text
            bullets.append(
                TailoredBullet(
                    source_entry_id=src_w.id,
                    source_bullet_id=bid,
                    original_text=src_b.text,
                    tailored_text=t_text,
                    change_type="unchanged" if t_text == src_b.text.strip() else "reworded",
                    selection_reason=str(item.get("selection_reason") or ""),
                )
            )
        # Fallback if LLM omitted all bullets for a work entry
        if not bullets:
            for src_b in src_w.bullets[:3]:
                if src_b.verified:
                    chosen_ids.add(src_b.id)
                    bullets.append(
                        TailoredBullet(
                            source_entry_id=src_w.id,
                            source_bullet_id=src_b.id,
                            original_text=src_b.text,
                            tailored_text=src_b.text,
                            change_type="unchanged",
                        )
                    )
        removed = [
            TailoredBullet(
                source_entry_id=src_w.id,
                source_bullet_id=src_b.id,
                original_text=src_b.text,
                tailored_text=src_b.text,
                change_type="removed",
            )
            for src_b in src_w.bullets
            if src_b.verified and src_b.id not in chosen_ids
        ]
        work_entries.append(
            TailoredWorkEntry(
                source_entry_id=src_w.id,
                company=src_w.company,
                title=src_w.title,
                location=src_w.location,
                start_date=src_w.start_date,
                end_date=src_w.end_date,
                bullets=bullets,
                removed_bullets=removed,
            )
        )

    llm_proj_by_id = {
        str(p.get("source_entry_id", "")): p.get("bullets") or []
        for p in (raw_out.get("projects") or [])
        if isinstance(p, dict)
    }
    proj_entries: list[TailoredProjectEntry] = []
    for src_p in profile.projects:
        src_p_bullet_ids = {b.id for b in src_p.bullets}
        chosen_raw = llm_proj_by_id.get(src_p.id, [])
        chosen_ids = set()
        bullets = []
        for item in chosen_raw:
            if not isinstance(item, dict):
                continue
            bid = str(item.get("source_bullet_id") or "").strip()
            src_b = verified_idx.get(bid)
            if (
                not src_b
                or (
                    src_b.entry_id != src_p.id
                    and not (src_b.entry_id == "" and bid in src_p_bullet_ids)
                )
                or bid in chosen_ids
            ):
                continue
            chosen_ids.add(bid)
            t_text = str(item.get("tailored_text") or "").strip() or src_b.text
            bullets.append(
                TailoredBullet(
                    source_entry_id=src_p.id,
                    source_bullet_id=bid,
                    original_text=src_b.text,
                    tailored_text=t_text,
                    change_type="unchanged" if t_text == src_b.text.strip() else "reworded",
                    selection_reason=str(item.get("selection_reason") or ""),
                )
            )
        if not bullets:
            for src_b in src_p.bullets[:2]:
                if src_b.verified:
                    chosen_ids.add(src_b.id)
                    bullets.append(
                        TailoredBullet(
                            source_entry_id=src_p.id,
                            source_bullet_id=src_b.id,
                            original_text=src_b.text,
                            tailored_text=src_b.text,
                            change_type="unchanged",
                        )
                    )
        removed = [
            TailoredBullet(
                source_entry_id=src_p.id,
                source_bullet_id=src_b.id,
                original_text=src_b.text,
                tailored_text=src_b.text,
                change_type="removed",
            )
            for src_b in src_p.bullets
            if src_b.verified and src_b.id not in chosen_ids
        ]
        proj_entries.append(
            TailoredProjectEntry(
                source_entry_id=src_p.id,
                name=src_p.name,
                role=src_p.role,
                url=src_p.url,
                start_date=src_p.start_date,
                end_date=src_p.end_date,
                bullets=bullets,
                removed_bullets=removed,
            )
        )

    skills: list[SkillGroup] = []
    for g in raw_out.get("skills") or []:
        if isinstance(g, dict):
            cat = str(g.get("category") or "Technical Skills").strip()
            items = [str(x).strip() for x in (g.get("items") or []) if str(x).strip()]
            if items:
                skills.append(SkillGroup(category=cat, items=items))
    if not skills:
        skills = [g.model_copy(deep=True) for g in profile.skills]

    summary = str(raw_out.get("summary") or "").strip() or profile.basics.summary

    _ = (work_map, proj_map)
    return TailoredResume(
        id=f"tailored-{job.id}-p{pass_num}",
        profile_id=profile.id,
        job_id=job.id,
        pass_number=pass_num,
        basics=profile.basics.model_copy(deep=True),
        summary=summary,
        original_summary=profile.basics.summary,
        work=work_entries,
        projects=proj_entries,
        education=[e.model_copy(deep=True) for e in profile.education],
        skills=skills,
        certifications=list(profile.certifications),
        awards=list(profile.awards),
        updated_at=utc_iso(),
    )


async def generate_with_loop_a(
    client: LLMClient,
    profile: VerifiedCareerProfile,
    job: JobPostingInput,
    analysis: JobAnalysis,
    plan: MatchPlan,
    eval_report: EvaluatorReport,
    on_pass: ProgressHook | None = None,
    trace_hook: TraceHook | None = None,
) -> tuple[TailoredResume, ThreeScoreReport, int, list[str]]:
    tailored: TailoredResume | None = None
    score: ThreeScoreReport | None = None
    passes_used = 0

    for pass_num in range(1, MAX_REFINEMENT_PASSES + 1):
        passes_used = pass_num
        guidance = (
            _build_pass1_guidance(eval_report, plan)
            if pass_num == 1
            else _build_pass2_guidance(score, analysis)  # type: ignore[arg-type]
        )
        prev_text = (
            f"\nPrevious Pass Tailored Draft:\n{tailored.model_dump_json()}"
            if pass_num > 1 and tailored is not None
            else ""
        )

        user_prompt = f"""Pass {pass_num} Tailoring Request
Target Role: {analysis.role_title} at {job.company}

Job Analysis:
{analysis.model_dump_json()}

Experience Match Plan (prioritized bullet IDs and verified skills):
{plan.model_dump_json()}

Actionable Guidance:
{guidance}

Verified Career Profile (SINGLE SOURCE OF TRUTH):
{profile.model_dump_json()}{prev_text}

Return JSON with exact shape:
{{
  "summary": "2-3 sentence targeted summary grounded in profile",
  "skills": [{{"category": "string", "items": ["only verified skills"]}}],
  "work": [{{"source_entry_id": "string", "bullets": [{{"source_bullet_id": "string", "tailored_text": "string", "selection_reason": "string"}}]}}],
  "projects": [{{"source_entry_id": "string", "bullets": [{{"source_bullet_id": "string", "tailored_text": "string", "selection_reason": "string"}}]}}]
}}"""

        try:
            raw = await client.complete_json(
                ChatRequest(
                    system_prompt=GENERATOR_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    schema_name="tailored_resume",
                    json_schema=_generator_schema(),
                ),
                trace_hook=trace_hook,
            )
            draft = _assemble_tailored(json.loads(raw), profile, job, pass_num)
        except Exception:
            if pass_num == 2 and tailored is not None and score is not None:
                passes_used = 1
                break
            raise

        score = evaluate_all(profile, analysis, draft, repair=True)
        tailored = draft

        if on_pass is not None:
            res = on_pass(pass_num, tailored, score)
            if res is not None:
                await res

        if not _needs_refinement(score, eval_report):
            break

    assert tailored is not None and score is not None
    remaining_gaps = list(
        dict.fromkeys(score.requirement_coverage.missing_keywords + plan.skill_gaps.gaps)
    )
    return tailored, score, passes_used, remaining_gaps
