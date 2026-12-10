"""Pass 1 (JD-only) requirement analyzer with inferred-tier importance gate."""

from __future__ import annotations

import json
from typing import Any

from app.forge.llm_client import ChatRequest, LLMClient, TraceHook
from app.forge.schemas import JobAnalysis, JobPostingInput

SYSTEM_PROMPT = (
    "You are a precise technical job-description analyzer.\n"
    "Analyze ONLY the provided job description text (never invent requirements or assume candidate details).\n"
    "Return ONLY valid JSON matching the requested schema."
)


def _job_analysis_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "required": [
            "role_title",
            "seniority",
            "mandatory_skills",
            "preferred_skills",
            "responsibilities",
            "keywords",
            "requirements",
        ],
        "properties": {
            "role_title": {"type": "string"},
            "seniority": {"type": "string"},
            "mandatory_skills": {"type": "array", "items": {"type": "string"}},
            "preferred_skills": {"type": "array", "items": {"type": "string"}},
            "responsibilities": {"type": "array", "items": {"type": "string"}},
            "keywords": {"type": "array", "items": {"type": "string"}},
            "requirements": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "text", "importance", "evidence_tier"],
                    "properties": {
                        "id": {"type": "string"},
                        "text": {"type": "string"},
                        "importance": {
                            "type": "string",
                            "enum": ["critical", "high", "meaningful", "preferred", "low_signal"],
                        },
                        "evidence_tier": {
                            "type": "string",
                            "enum": ["stated", "structural", "inferred"],
                        },
                        "jd_signal": {"type": "string"},
                        "category": {"type": "string"},
                    },
                },
            },
        },
    }


def _dedupe_non_empty(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        trimmed = item.strip()
        if not trimmed:
            continue
        key = trimmed.lower()
        if key not in seen:
            seen.add(key)
            out.append(trimmed)
    return out


def enforce_tier_gate(analysis: JobAnalysis) -> JobAnalysis:
    """Inferred requirements can never be critical or high (matches ResumeForge analyzer.go)."""
    for idx, req in enumerate(analysis.requirements):
        if not req.id:
            req.id = f"req-{idx + 1}"
        if not req.evidence_tier:
            req.evidence_tier = "structural"
        if not req.importance:
            req.importance = "meaningful"
        if req.evidence_tier == "inferred" and req.importance in ("critical", "high"):
            req.importance = "meaningful"
    analysis.mandatory_skills = _dedupe_non_empty(analysis.mandatory_skills)
    analysis.preferred_skills = _dedupe_non_empty(analysis.preferred_skills)
    analysis.keywords = _dedupe_non_empty(analysis.keywords)
    return analysis


async def analyze_jd(
    client: LLMClient,
    job: JobPostingInput,
    trace_hook: TraceHook | None = None,
) -> JobAnalysis:
    if not job.raw_text.strip():
        raise ValueError(f"Cannot analyze empty job description for {job.id}")

    user_prompt = f"""Extract structured requirements from this job description.
Rules:
1. "importance" must be one of: "critical", "high", "meaningful", "preferred", "low_signal".
2. "evidence_tier" must be one of: "stated" (explicitly required with verbatim quote), "structural" (under Requirements vs Preferred section), "inferred" (implied by domain).
3. Put verbatim supporting text from the JD in "jd_signal" when evidence_tier is "stated".
4. Separate "mandatory_skills", "preferred_skills", and general domain "keywords".

Return JSON with shape:
{{
  "role_title": "string",
  "seniority": "string",
  "mandatory_skills": ["string"],
  "preferred_skills": ["string"],
  "responsibilities": ["string"],
  "keywords": ["string"],
  "requirements": [
    {{
      "id": "req-1",
      "text": "string",
      "importance": "critical|high|meaningful|preferred|low_signal",
      "evidence_tier": "stated|structural|inferred",
      "jd_signal": "string",
      "category": "backend|systems|cloud|database|frontend|collaboration|other"
    }}
  ]
}}

Job Metadata:
Company: {job.company}
Title: {job.title}

Job Description:
{job.raw_text}"""

    raw = await client.complete_json(
        ChatRequest(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema_name="job_analysis",
            json_schema=_job_analysis_schema(),
        ),
        trace_hook=trace_hook,
    )
    data = json.loads(raw)
    for req in data.get("requirements") or []:
        if isinstance(req, dict) and req.get("evidence_tier") not in ("stated", "structural", "inferred"):
            req["evidence_tier"] = "inferred"
    parsed = JobAnalysis.model_validate(data)
    parsed.job_id = job.id
    if not parsed.role_title.strip():
        parsed.role_title = job.title
    return enforce_tier_gate(parsed)
