"""Async OpenAI-compatible LLM client, trace emitter, and deterministic MockLLMClient."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.forge.matcher import contains_term, flatten_profile_text
from app.forge.schemas import (
    ClarificationQuestion,
    EvaluatorFinding,
    EvaluatorReport,
    JobAnalysis,
    JobPostingInput,
    JobRequirement,
    SkillGroup,
    TraceEvent,
    VerifiedCareerProfile,
    utc_iso,
)
from app.forge.settings_store import get_providers_config, resolve_api_key

TraceHook = Callable[[TraceEvent], Awaitable[None] | None]

_THINK_RE = re.compile(r"<think>([\s\S]*?)</think>", re.IGNORECASE)


@dataclass
class ResolvedModel:
    provider_name: str
    model_name: str
    base_url: str
    api_key: str
    structured_output: str = "json_schema"
    params: dict[str, Any] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatRequest:
    system_prompt: str
    user_prompt: str
    schema_name: str
    json_schema: dict[str, Any] | None = None


class LLMClient(Protocol):
    def model_name(self) -> str: ...

    async def complete_json(
        self, req: ChatRequest, trace_hook: TraceHook | None = None
    ) -> str: ...


async def emit_trace(trace_hook: TraceHook | None, ev: TraceEvent) -> None:
    if trace_hook is None:
        return
    if not ev.timestamp:
        ev.timestamp = utc_iso()
    res = trace_hook(ev)
    if res is not None:
        await res


async def resolve_model_from_db(
    db: AsyncSession, model_override: str | None = None
) -> ResolvedModel:
    cfg = await get_providers_config(db)
    target = (model_override or "").strip()
    if not target:
        target = os.environ.get("RESUMEFORGE_MODEL", "").strip()
    if not target:
        target = str(cfg.get("default_model") or "").strip()
    if not target:
        raise ValueError("No model specified and default_model is empty")

    available: list[str] = []
    providers: dict[str, Any] = cfg.get("providers") or {}
    for prov_name, prov in providers.items():
        for m_name, m_params in (prov.get("models") or {}).items():
            available.append(m_name)
            if m_name != target:
                continue
            api_key_env = str(prov.get("api_key_env") or "")
            api_key = ""
            if api_key_env:
                api_key = await resolve_api_key(db, api_key_env)
                if not api_key:
                    raise ValueError(
                        f"Model {target!r} requires API key ({api_key_env}) to be configured in Settings"
                    )
            structured = str(prov.get("structured_output") or "json_schema")
            extra = dict(prov.get("extra_body") or {})
            params: dict[str, Any] = {}
            for k, v in (m_params or {}).items():
                if k == "structured_output" and isinstance(v, str) and v.strip():
                    structured = v.strip()
                elif k == "extra_body" and isinstance(v, dict):
                    extra.update(v)
                else:
                    params[k] = v
            return ResolvedModel(
                provider_name=prov_name,
                model_name=m_name,
                base_url=str(prov.get("base_url") or "").rstrip("/"),
                api_key=api_key,
                structured_output=structured,
                params=params,
                extra_body=extra,
            )

    available.sort()
    raise ValueError(f"Unknown model {target!r}; available models: {', '.join(available)}")


def _extract_json_and_thinking(content: str, reasoning_field: str = "") -> tuple[str, str]:
    thinking_parts: list[str] = []
    if reasoning_field.strip():
        thinking_parts.append(reasoning_field.strip())

    def _collect_think(m: re.Match[str]) -> str:
        t = m.group(1).strip()
        if t:
            thinking_parts.append(t)
        return ""

    cleaned = _THINK_RE.sub(_collect_think, content).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    # Locate outermost JSON object if wrapped in prose
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = cleaned[start : end + 1]
        try:
            json.loads(candidate)
            return candidate, "\n".join(thinking_parts)
        except json.JSONDecodeError:
            pass
    return cleaned, "\n".join(thinking_parts)


def _stage_meta(schema_name: str) -> tuple[int, str]:
    mapping = {
        "profile_parse": (1, "Resume PDF Profile & Skill Extraction"),
        "job_analysis": (1, "Two-Pass JD Requirement Analysis"),
        "evaluator_report": (2, "SDE II Rubric Evaluation"),
        "tailored_resume": (3, "Resume Bullet Tailoring (Loop A)"),
    }
    return mapping.get(schema_name, (2, f"LLM Stage ({schema_name})"))


class OpenAICompatibleClient:
    """Async OpenAI-compatible chat completions client with retries and tracing."""

    def __init__(self, resolved: ResolvedModel, max_retries: int = 3, timeout_s: float = 300.0):
        self.resolved = resolved
        self.max_retries = max_retries
        self.timeout_s = timeout_s

    def model_name(self) -> str:
        return self.resolved.model_name

    async def complete_json(
        self, req: ChatRequest, trace_hook: TraceHook | None = None
    ) -> str:
        step, title = _stage_meta(req.schema_name)
        await emit_trace(
            trace_hook,
            TraceEvent(
                phase="llm_start",
                step=step,
                title=title,
                status="running",
                schema_name=req.schema_name,
                model=self.resolved.model_name,
                detail=f"Calling {self.resolved.provider_name} ({self.resolved.model_name})",
            ),
        )
        t0 = time.monotonic()

        payload: dict[str, Any] = {
            "model": self.resolved.model_name,
            "messages": [
                {"role": "system", "content": req.system_prompt},
                {"role": "user", "content": req.user_prompt},
            ],
        }
        for k, v in self.resolved.params.items():
            payload[k] = v
        for k, v in self.resolved.extra_body.items():
            payload[k] = v

        if self.resolved.structured_output == "json_schema" and req.json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": req.schema_name,
                    "strict": False,
                    "schema": req.json_schema,
                },
            }
        elif self.resolved.structured_output == "json_object":
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.resolved.api_key:
            headers["Authorization"] = f"Bearer {self.resolved.api_key}"

        url = f"{self.resolved.base_url}/chat/completions"
        last_err: Exception | None = None

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(1, self.max_retries + 1):
                try:
                    resp = await client.post(url, json=payload, headers=headers)
                    if resp.status_code >= 400:
                        body_snippet = resp.text[:400]
                        if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                            await emit_trace(
                                trace_hook,
                                TraceEvent(
                                    phase="llm_retry",
                                    step=step,
                                    title=title,
                                    status="running",
                                    schema_name=req.schema_name,
                                    model=self.resolved.model_name,
                                    detail=f"HTTP {resp.status_code}, retrying attempt {attempt + 1}",
                                ),
                            )
                            await asyncio.sleep(min(2.0 * attempt, 8.0))
                            continue
                        raise RuntimeError(
                            f"LLM provider {self.resolved.provider_name} returned HTTP {resp.status_code}: {body_snippet}"
                        )
                    data = resp.json()
                    choices = data.get("choices") or []
                    if not choices:
                        raise RuntimeError("LLM returned empty choices")
                    msg = choices[0].get("message") or {}
                    raw_content = str(msg.get("content") or "")
                    reasoning = str(msg.get("reasoning_content") or msg.get("reasoning") or "")
                    json_str, thinking = _extract_json_and_thinking(raw_content, reasoning)
                    json.loads(json_str)  # validate JSON

                    elapsed_ms = int((time.monotonic() - t0) * 1000)
                    await emit_trace(
                        trace_hook,
                        TraceEvent(
                            phase="llm_done",
                            step=step,
                            title=title,
                            status="completed",
                            schema_name=req.schema_name,
                            model=self.resolved.model_name,
                            thinking=thinking,
                            detail=f"Completed structured JSON ({len(json_str)} chars)",
                            duration_ms=elapsed_ms,
                        ),
                    )
                    return json_str
                except Exception as exc:
                    last_err = exc
                    if attempt < self.max_retries:
                        await asyncio.sleep(min(1.5 * attempt, 6.0))
                        continue
                    await emit_trace(
                        trace_hook,
                        TraceEvent(
                            phase="error",
                            step=step,
                            title=title,
                            status="failed",
                            schema_name=req.schema_name,
                            model=self.resolved.model_name,
                            detail=str(exc),
                            duration_ms=int((time.monotonic() - t0) * 1000),
                        ),
                    )
                    raise

        raise RuntimeError(f"LLM completion failed: {last_err}")


class MockLLMClient:
    """Deterministic grounded mock LLM for offline runs and unit/integration tests."""

    KNOWN_TECH = [
        "Go",
        "Python",
        "TypeScript",
        "Java",
        "Rust",
        "C++",
        "PostgreSQL",
        "MySQL",
        "Redis",
        "Kafka",
        "Kubernetes",
        "Docker",
        "AWS",
        "GCP",
        "gRPC",
        "REST",
        "Microservices",
        "Terraform",
        "Prometheus",
        "Grafana",
        "OpenTelemetry",
        "React",
        "Next.js",
        "FastAPI",
    ]

    def __init__(self, profile: VerifiedCareerProfile, job: JobPostingInput):
        self.profile = profile
        self.job = job

    def model_name(self) -> str:
        return "mock-offline"

    async def complete_json(
        self, req: ChatRequest, trace_hook: TraceHook | None = None
    ) -> str:
        step, title = _stage_meta(req.schema_name)
        await emit_trace(
            trace_hook,
            TraceEvent(
                phase="llm_start",
                step=step,
                title=title,
                status="running",
                schema_name=req.schema_name,
                model="mock-offline",
                detail="Evaluating offline mock schema",
            ),
        )

        lower_jd = self.job.raw_text.lower()
        mandatory: list[str] = []
        preferred: list[str] = []
        for tech in self.KNOWN_TECH:
            if contains_term(lower_jd, tech):
                if len(mandatory) < 5:
                    mandatory.append(tech)
                else:
                    preferred.append(tech)
        if not mandatory:
            mandatory = ["Python", "PostgreSQL", "Microservices"]

        if req.schema_name == "job_analysis":
            reqs = [
                JobRequirement(
                    id=f"req-{i + 1}",
                    text=f"{k} production engineering",
                    importance="critical" if i == 0 else "high",
                    evidence_tier="stated",
                    jd_signal="Extracted from JD requirement scan",
                    category="backend",
                )
                for i, k in enumerate(mandatory)
            ]
            analysis = JobAnalysis(
                job_id=self.job.id,
                role_title=self.job.title,
                seniority="SDE II",
                mandatory_skills=mandatory,
                preferred_skills=preferred,
                responsibilities=[
                    "Design and scale distributed backend services",
                    "Drive latency, reliability, and storage efficiency",
                ],
                keywords=mandatory + preferred,
                requirements=reqs,
            )
            result_str = analysis.model_dump_json()

        elif req.schema_name == "evaluator_report":
            if "Stage: initial" in req.user_prompt:
                prof_text = flatten_profile_text(self.profile)
                locked = {g.requirement.strip().lower() for g in self.profile.unpossessed_gaps}
                findings: list[EvaluatorFinding] = []
                questions: list[ClarificationQuestion] = []
                for i, skill in enumerate(mandatory):
                    if contains_term(prof_text, skill):
                        continue
                    findings.append(
                        EvaluatorFinding(
                            requirement=skill,
                            importance="high",
                            status="missing",
                            action_note=f"Ask candidate if they have production or project experience with {skill}.",
                            fixable_by_ai=False,
                        )
                    )
                    if skill.lower() not in locked and len(questions) < 3:
                        target_entry = self.profile.work[0].id if self.profile.work else ""
                        questions.append(
                            ClarificationQuestion(
                                id=f"q-{i + 1}",
                                requirement=skill,
                                question=f"Have you built or operated {skill} in production or major projects? If yes, describe what you built and the measurable impact.",
                                related_skills=[skill],
                                target_entry_id=target_entry,
                            )
                        )
                report = EvaluatorReport(
                    stage="initial",
                    summary=f"Evaluated verified profile against {self.job.title} at {self.job.company}. Focus tailoring on verified backend ownership and concrete metrics.",
                    strengths=[
                        "Verified production engineering bullets with measurable impact",
                        "Clear alignment with core stack fundamentals",
                    ],
                    findings=findings,
                    clarification_questions=questions,
                )
            else:
                report = EvaluatorReport(
                    stage="final",
                    summary=f"Tailored resume aligns verified engineering achievements with {self.job.title} without inventing unverified claims.",
                    strengths=[
                        "All bullets preserve verified provenance and metrics",
                        "Skills prioritized for target role",
                    ],
                    findings=[],
                    clarification_questions=[],
                )
            result_str = report.model_dump_json()

        elif req.schema_name == "tailored_resume":
            prof_skills = self.profile.all_skills()
            matched_skills = [s for s in prof_skills if contains_term(lower_jd, s)]
            other_skills = [s for s in prof_skills if s not in matched_skills]
            skill_groups: list[SkillGroup] = []
            if matched_skills:
                skill_groups.append(SkillGroup(category="Core Match", items=matched_skills[:12]))
            if other_skills:
                skill_groups.append(SkillGroup(category="Additional Verified", items=other_skills[:12]))
            if not skill_groups:
                skill_groups = list(self.profile.skills)

            work_out = []
            for w in self.profile.work:
                w_bullets = []
                for b in w.bullets:
                    if not b.verified:
                        continue
                    text = b.text.strip()
                    tailored_text = text
                    if b.technologies and not any(t.lower() in text.lower() for t in b.technologies[:1]):
                        tailored_text = f"{text.rstrip('.')} using {b.technologies[0]}."
                    w_bullets.append(
                        {
                            "source_bullet_id": b.id,
                            "tailored_text": tailored_text,
                            "selection_reason": "Verified role bullet prioritized for JD relevance",
                        }
                    )
                if w_bullets:
                    work_out.append({"source_entry_id": w.id, "bullets": w_bullets[:4]})

            proj_out = []
            for p in self.profile.projects:
                p_bullets = [
                    {
                        "source_bullet_id": b.id,
                        "tailored_text": b.text.strip(),
                        "selection_reason": "Verified project bullet",
                    }
                    for b in p.bullets
                    if b.verified
                ]
                if p_bullets:
                    proj_out.append({"source_entry_id": p.id, "bullets": p_bullets[:3]})

            top_tech = ", ".join(matched_skills[:4]) if matched_skills else "backend systems"
            summary = self.profile.basics.summary.strip() or (
                f"{self.profile.basics.headline or 'Software Engineer'} with verified experience in {top_tech}, focused on reliable production systems for {self.job.title}."
            )
            result_str = json.dumps(
                {
                    "summary": summary,
                    "skills": [g.model_dump() for g in skill_groups],
                    "work": work_out,
                    "projects": proj_out,
                }
            )
        else:
            result_str = "{}"

        await emit_trace(
            trace_hook,
            TraceEvent(
                phase="llm_done",
                step=step,
                title=title,
                status="completed",
                schema_name=req.schema_name,
                model="mock-offline",
                thinking=f"Offline deterministic mock evaluated {req.schema_name} against profile {self.profile.id}.",
                detail="Offline deterministic JSON generated",
                duration_ms=5,
            ),
        )
        return result_str
