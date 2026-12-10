"""Qualitative SDE II evaluator and Loop B clarification manager."""

from __future__ import annotations

import json
import time
from typing import Any

from app.forge.llm_client import ChatRequest, LLMClient, TraceHook
from app.forge.matcher import contains_term, flatten_profile_text
from app.forge.schemas import (
    ClarificationAnswer,
    ClarificationQuestion,
    EvaluatorReport,
    JobAnalysis,
    MatchPlan,
    SkillGroup,
    UnpossessedGap,
    VerifiedBullet,
    VerifiedCareerProfile,
    utc_iso,
)

SDE2_EVALUATOR_SYSTEM = (
    "You are a Staff Engineering Manager evaluating a resume against an SDE II / experienced software engineer job description.\n"
    "Rules:\n"
    "1. NEVER invent a 0-100 score. Provide actionable, concrete feedback.\n"
    "2. Evaluate on SDE II engineering signals: production ownership, distributed/backend architecture, reliability/scale, measurable impact, and technical depth.\n"
    "3. For clarification_questions (Loop B): ONLY ask about missing critical/high requirements where the candidate's existing experience suggests they might actually have relevant unstated depth. Do NOT ask about non-essential nice-to-haves or already-locked unpossessed gaps.\n"
    "4. Return ONLY valid JSON matching the schema."
)


def _evaluator_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "required": ["summary", "strengths", "findings", "clarification_questions"],
        "properties": {
            "summary": {"type": "string"},
            "strengths": {"type": "array", "items": {"type": "string"}},
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "requirement",
                        "importance",
                        "status",
                        "action_note",
                        "fixable_by_ai",
                    ],
                    "properties": {
                        "requirement": {"type": "string"},
                        "importance": {
                            "type": "string",
                            "enum": ["critical", "high", "meaningful", "preferred", "low_signal"],
                        },
                        "status": {"type": "string", "enum": ["strong", "partial", "missing"]},
                        "action_note": {"type": "string"},
                        "fixable_by_ai": {"type": "boolean"},
                    },
                },
            },
            "clarification_questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "requirement", "question"],
                    "properties": {
                        "id": {"type": "string"},
                        "requirement": {"type": "string"},
                        "question": {"type": "string"},
                        "related_skills": {"type": "array", "items": {"type": "string"}},
                        "target_entry_id": {"type": "string"},
                    },
                },
            },
        },
    }


def filter_clarification_questions(
    report: EvaluatorReport, profile: VerifiedCareerProfile
) -> EvaluatorReport:
    if report.stage == "final":
        report.clarification_questions = []
        return report

    locked = {g.requirement.strip().lower() for g in profile.unpossessed_gaps}
    profile_text = flatten_profile_text(profile)

    filtered: list[ClarificationQuestion] = []
    seen: set[str] = set()
    for idx, q in enumerate(report.clarification_questions):
        req = q.requirement.strip()
        question = q.question.strip()
        if not req or not question:
            continue
        key = req.lower()
        if key in locked or key in seen:
            continue
        low_q = question.lower()
        if (
            contains_term(profile_text, req)
            and "how" not in low_q
            and "detail" not in low_q
            and "have you" not in low_q
        ):
            continue
        seen.add(key)
        if not q.id:
            q.id = f"q-{idx + 1}"
        filtered.append(q)
        if len(filtered) >= 4:
            break

    report.clarification_questions = filtered
    return report


async def evaluate_sde2(
    client: LLMClient,
    stage: str,
    profile: VerifiedCareerProfile,
    analysis: JobAnalysis,
    plan: MatchPlan,
    current_resume_text: str,
    trace_hook: TraceHook | None = None,
) -> EvaluatorReport:
    locked_gaps = ", ".join(g.requirement for g in profile.unpossessed_gaps)
    user_prompt = f"""Stage: {stage}
Target Role: {analysis.role_title} ({analysis.seniority})

Job Analysis:
{analysis.model_dump_json()}

Deterministic Skill Gaps & Match Plan:
{plan.model_dump_json()}

Already Locked Unpossessed Gaps (NEVER re-ask these in clarification_questions):
{locked_gaps}

Verified Career Profile:
{profile.model_dump_json()}

Current Resume Snapshot:
{current_resume_text}

Return JSON with exact shape:
{{
  "summary": "2-3 sentence actionable engineering assessment",
  "strengths": ["concrete strength backed by profile"],
  "findings": [
    {{
      "requirement": "string",
      "importance": "critical|high|meaningful|preferred|low_signal",
      "status": "strong|partial|missing",
      "action_note": "specific guidance for generator or user (never suggest inventing facts)",
      "fixable_by_ai": true
    }}
  ],
  "clarification_questions": [
    {{
      "id": "q-1",
      "requirement": "string",
      "question": "Direct question asking whether the user has real experience in this area and what they built",
      "related_skills": ["string"],
      "target_entry_id": "optional work/project entry id"
    }}
  ]
}}"""

    raw = await client.complete_json(
        ChatRequest(
            system_prompt=SDE2_EVALUATOR_SYSTEM,
            user_prompt=user_prompt,
            schema_name="evaluator_report",
            json_schema=_evaluator_schema(),
        ),
        trace_hook=trace_hook,
    )
    raw_data = json.loads(raw)
    if isinstance(raw_data.get("strengths"), list):
        raw_data["strengths"] = [
            str(s.get("description") or s.get("strength") or s.get("summary") or s.get("text") or " ".join(str(v) for v in s.values()))
            if isinstance(s, dict)
            else str(s)
            for s in raw_data["strengths"]
        ]
    for q in raw_data.get("clarification_questions") or []:
        if isinstance(q, dict) and q.get("target_entry_id") is None:
            q["target_entry_id"] = ""
    report = EvaluatorReport.model_validate(raw_data)
    report.stage = stage
    return filter_clarification_questions(report, profile)


def apply_clarification_answers(
    profile: VerifiedCareerProfile,
    questions: list[ClarificationQuestion],
    answers: list[ClarificationAnswer],
) -> None:
    """Persist Loop B confirmed experience into VerifiedCareerProfile and lock unpossessed gaps."""
    q_by_id = {q.id: q for q in questions}
    now = utc_iso()
    existing_locked = {g.requirement.strip().lower() for g in profile.unpossessed_gaps}

    for idx, ans in enumerate(answers):
        q = q_by_id.get(ans.question_id)
        if not q:
            continue
        if not ans.has_experience:
            req_key = q.requirement.strip().lower()
            if req_key and req_key not in existing_locked:
                profile.unpossessed_gaps.append(
                    UnpossessedGap(requirement=q.requirement.strip(), recorded_at=now)
                )
                existing_locked.add(req_key)
            continue

        bullet_text = ans.confirmed_bullet.strip()
        if not bullet_text:
            continue

        target_id = (
            ans.target_entry_id.strip()
            or q.target_entry_id.strip()
            or (profile.work[0].id if profile.work else "")
        )
        new_bullet = VerifiedBullet(
            id=f"clarified-{int(time.time() * 1000)}-{idx + 1}",
            entry_id=target_id,
            text=bullet_text,
            technologies=list(ans.confirmed_skills or q.related_skills),
            impact_metric=ans.impact_metric.strip(),
            skills=list(ans.confirmed_skills or q.related_skills),
            verified=True,
            source_quote=bullet_text,
            verified_at=now,
            clarified_from=q.id,
        )

        attached = False
        for w in profile.work:
            if w.id == target_id:
                w.bullets.append(new_bullet)
                attached = True
                break
        if not attached:
            for pr in profile.projects:
                if pr.id == target_id:
                    pr.bullets.append(new_bullet)
                    attached = True
                    break
        if not attached and profile.work:
            new_bullet.entry_id = profile.work[0].id
            profile.work[0].bullets.append(new_bullet)

        # Merge confirmed skills into Verified Skills
        skills_to_add = [s.strip() for s in (ans.confirmed_skills or q.related_skills) if s.strip()]
        if skills_to_add:
            existing_skills = {item.lower() for g in profile.skills for item in g.items}
            fresh = [s for s in skills_to_add if s.lower() not in existing_skills]
            if fresh:
                if profile.skills:
                    profile.skills[0].items.extend(fresh)
                else:
                    profile.skills.append(SkillGroup(category="Verified Skills", items=fresh))

    profile.updated_at = now
