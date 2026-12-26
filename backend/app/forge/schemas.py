"""Pydantic v2 domain schemas mirroring ResumeForge's domain contracts."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Importance = Literal["critical", "high", "meaningful", "preferred", "low_signal"]
EvidenceTier = Literal["stated", "structural", "inferred"]
ChangeType = Literal["unchanged", "reworded", "removed"]
FactualStatus = Literal["PASS", "REVIEW_REQUIRED", "REJECTED"]
ApplicationStatus = Literal["Saved", "Applied", "Interview", "Offer", "Rejected"]

_VALID_IMPORTANCE = {"critical", "high", "meaningful", "preferred", "low_signal"}
_IMPORTANCE_ALIASES = {
    "medium": "meaningful",
    "moderate": "meaningful",
    "normal": "meaningful",
    "required": "critical",
    "must_have": "critical",
    "must-have": "critical",
    "essential": "critical",
    "nice_to_have": "preferred",
    "nice-to-have": "preferred",
    "optional": "preferred",
    "bonus": "preferred",
    "low": "low_signal",
}
_VALID_EVIDENCE_TIERS = {"stated", "structural", "inferred"}
_EVIDENCE_TIER_ALIASES = {
    "preferred": "inferred",
    "optional": "inferred",
    "implied": "inferred",
    "explicit": "stated",
    "direct": "stated",
    "required": "stated",
}


def _coerce_importance(value: Any) -> str:
    if not isinstance(value, str):
        return "meaningful"
    norm = value.strip().lower()
    if norm in _VALID_IMPORTANCE:
        return norm
    if norm in _IMPORTANCE_ALIASES:
        return _IMPORTANCE_ALIASES[norm]
    if "|" in norm or "/" in norm:
        parts = [p.strip() for p in re.split(r"[|/]", norm) if p.strip()]
        if len(parts) >= 4:
            return "meaningful"
        for part in parts:
            if part in _VALID_IMPORTANCE:
                return part
            if part in _IMPORTANCE_ALIASES:
                return _IMPORTANCE_ALIASES[part]
    return "meaningful"


def _coerce_evidence_tier(value: Any) -> str:
    if not isinstance(value, str):
        return "structural"
    norm = value.strip().lower()
    if norm in _VALID_EVIDENCE_TIERS:
        return norm
    if norm in _EVIDENCE_TIER_ALIASES:
        return _EVIDENCE_TIER_ALIASES[norm]
    if "|" in norm or "/" in norm:
        parts = [p.strip() for p in re.split(r"[|/]", norm) if p.strip()]
        for part in parts:
            if part in _VALID_EVIDENCE_TIERS:
                return part
            if part in _EVIDENCE_TIER_ALIASES:
                return _EVIDENCE_TIER_ALIASES[part]
    return "structural"


def _coerce_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _coerce_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    return [str(value)]


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class VerifiedBullet(BaseModel):
    id: str
    entry_id: str = ""
    text: str
    technologies: list[str] = Field(default_factory=list)
    impact_metric: str = ""
    skills: list[str] = Field(default_factory=list)
    verified: bool = True
    source_quote: str = ""
    verified_at: str = ""
    clarified_from: str = ""


class WorkEntry(BaseModel):
    id: str
    company: str = ""
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: list[VerifiedBullet] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    id: str
    name: str = ""
    role: str = ""
    url: str = ""
    start_date: str = ""
    end_date: str = ""
    technologies: list[str] = Field(default_factory=list)
    bullets: list[VerifiedBullet] = Field(default_factory=list)


class EducationEntry(BaseModel):
    id: str
    institution: str = ""
    degree: str = ""
    field: str = ""
    start_date: str = ""
    end_date: str = ""
    score: str = ""


class SkillGroup(BaseModel):
    category: str
    items: list[str] = Field(default_factory=list)


class Basics(BaseModel):
    name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    summary: str = ""


class UnpossessedGap(BaseModel):
    requirement: str
    recorded_at: str = ""


class VerifiedCareerProfile(BaseModel):
    id: str
    user_id: str = "admin"
    version: int = 1
    is_active: bool = False
    updated_at: str = Field(default_factory=utc_iso)
    years_of_experience: float | None = None
    target_titles: list[str] = Field(default_factory=list)
    basics: Basics = Field(default_factory=Basics)
    work: list[WorkEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    skills: list[SkillGroup] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    unpossessed_gaps: list[UnpossessedGap] = Field(default_factory=list)

    def verified_bullet_index(self) -> dict[str, VerifiedBullet]:
        out: dict[str, VerifiedBullet] = {}
        for w in self.work:
            for b in w.bullets:
                if b.verified:
                    out[b.id] = b
        for pr in self.projects:
            for b in pr.bullets:
                if b.verified:
                    out[b.id] = b
        return out

    def all_skills(self) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []

        def add(s: str) -> None:
            t = s.strip()
            if not t:
                return
            k = t.lower()
            if k not in seen:
                seen.add(k)
                out.append(t)

        for g in self.skills:
            for item in g.items:
                add(item)
        for w in self.work:
            for b in w.bullets:
                if not b.verified:
                    continue
                for t in b.technologies:
                    add(t)
                for s in b.skills:
                    add(s)
        for pr in self.projects:
            for t in pr.technologies:
                add(t)
            for b in pr.bullets:
                if not b.verified:
                    continue
                for t in b.technologies:
                    add(t)
        return out


class JobPostingInput(BaseModel):
    id: str
    user_id: str = "admin"
    company: str
    title: str
    location: str = ""
    source_url: str = ""
    raw_text: str
    submitted_at: str = Field(default_factory=utc_iso)


class JobRequirement(BaseModel):
    id: str = ""
    text: str = ""
    importance: Importance = "meaningful"
    evidence_tier: EvidenceTier = "structural"
    jd_signal: str = ""
    category: str = "other"

    @field_validator("id", "text", "jd_signal", mode="before")
    @classmethod
    def _validate_str_fields(cls, v: Any) -> str:
        return _coerce_str(v)

    @field_validator("category", mode="before")
    @classmethod
    def _validate_category(cls, v: Any) -> str:
        return _coerce_str(v, "other")

    @field_validator("importance", mode="before")
    @classmethod
    def _validate_importance(cls, v: Any) -> str:
        return _coerce_importance(v)

    @field_validator("evidence_tier", mode="before")
    @classmethod
    def _validate_evidence_tier(cls, v: Any) -> str:
        return _coerce_evidence_tier(v)


class JobAnalysis(BaseModel):
    job_id: str = ""
    role_title: str = ""
    seniority: str = ""
    mandatory_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    requirements: list[JobRequirement] = Field(default_factory=list)

    @field_validator("job_id", "role_title", "seniority", mode="before")
    @classmethod
    def _validate_str_fields(cls, v: Any) -> str:
        return _coerce_str(v)

    @field_validator(
        "mandatory_skills",
        "preferred_skills",
        "responsibilities",
        "keywords",
        mode="before",
    )
    @classmethod
    def _validate_str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)

    @field_validator("requirements", mode="before")
    @classmethod
    def _validate_requirements(cls, v: Any) -> Any:
        return [] if v is None else v


class SkillGapReport(BaseModel):
    existing: list[str] = Field(default_factory=list)
    supported_by_profile: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class RankedBullet(BaseModel):
    bullet_id: str
    entry_id: str
    section: str  # "work" or "project"
    score: float
    matched_keys: list[str] = Field(default_factory=list)
    reason: str = ""


class MatchPlan(BaseModel):
    skill_gaps: SkillGapReport = Field(default_factory=SkillGapReport)
    ranked_bullets: list[RankedBullet] = Field(default_factory=list)
    selected_bullet_ids: list[str] = Field(default_factory=list)
    prioritized_tech: list[str] = Field(default_factory=list)


class EvaluatorFinding(BaseModel):
    requirement: str = ""
    importance: Importance = "meaningful"
    status: str = "partial"  # "strong" | "partial" | "missing"
    action_note: str = ""
    fixable_by_ai: bool = True

    @field_validator("requirement", "action_note", mode="before")
    @classmethod
    def _validate_str_fields(cls, v: Any) -> str:
        return _coerce_str(v)

    @field_validator("status", mode="before")
    @classmethod
    def _validate_status(cls, v: Any) -> str:
        return _coerce_str(v, "partial")

    @field_validator("fixable_by_ai", mode="before")
    @classmethod
    def _validate_fixable(cls, v: Any) -> Any:
        return True if v is None else v

    @field_validator("importance", mode="before")
    @classmethod
    def _validate_importance(cls, v: Any) -> str:
        return _coerce_importance(v)


class ClarificationQuestion(BaseModel):
    id: str = ""
    requirement: str = ""
    question: str = ""
    related_skills: list[str] = Field(default_factory=list)
    target_entry_id: str = ""

    @field_validator("id", "requirement", "question", "target_entry_id", mode="before")
    @classmethod
    def _coerce_str_fields(cls, v: Any) -> str:
        return _coerce_str(v)

    @field_validator("related_skills", mode="before")
    @classmethod
    def _coerce_related_skills(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


class ClarificationAnswer(BaseModel):
    question_id: str
    has_experience: bool
    target_entry_id: str = ""
    confirmed_bullet: str = ""
    confirmed_skills: list[str] = Field(default_factory=list)
    impact_metric: str = ""

    @field_validator("target_entry_id", mode="before")
    @classmethod
    def _coerce_target_entry_id(cls, v: Any) -> str:
        return "" if v is None else str(v)


class EvaluatorReport(BaseModel):
    stage: str = "initial"
    summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    findings: list[EvaluatorFinding] = Field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)

    @field_validator("stage", mode="before")
    @classmethod
    def _coerce_stage(cls, v: Any) -> str:
        return _coerce_str(v, "initial")

    @field_validator("summary", mode="before")
    @classmethod
    def _coerce_summary(cls, v: Any) -> str:
        return _coerce_str(v)

    @field_validator("findings", "clarification_questions", mode="before")
    @classmethod
    def _coerce_list_fields(cls, v: Any) -> Any:
        return [] if v is None else v

    @field_validator("strengths", mode="before")
    @classmethod
    def _coerce_strengths(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            text = v.strip()
            return [text] if text else []
        if not isinstance(v, list):
            return [str(v)]
        out: list[str] = []
        for item in v:
            if isinstance(item, str):
                if item.strip():
                    out.append(item.strip())
            elif isinstance(item, dict):
                parts: list[str] = []
                for key in (
                    "title",
                    "strength",
                    "text",
                    "point",
                    "summary",
                    "description",
                    "detail",
                    "evidence",
                    "reason",
                    "note",
                ):
                    val = item.get(key)
                    if isinstance(val, str) and val.strip() and val.strip() not in parts:
                        parts.append(val.strip())
                if not parts:
                    parts = [
                        str(val).strip()
                        for val in item.values()
                        if val is not None and str(val).strip()
                    ]
                if parts:
                    out.append(": ".join(parts))
            elif item is not None:
                out.append(str(item))
        return out


class TailoredBullet(BaseModel):
    source_entry_id: str
    source_bullet_id: str
    original_text: str
    tailored_text: str
    change_type: ChangeType = "unchanged"
    selection_reason: str = ""
    needs_review: bool = False
    review_reason: str = ""


class TailoredWorkEntry(BaseModel):
    source_entry_id: str
    company: str
    title: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: list[TailoredBullet] = Field(default_factory=list)
    removed_bullets: list[TailoredBullet] = Field(default_factory=list)


class TailoredProjectEntry(BaseModel):
    source_entry_id: str
    name: str
    role: str = ""
    url: str = ""
    start_date: str = ""
    end_date: str = ""
    bullets: list[TailoredBullet] = Field(default_factory=list)
    removed_bullets: list[TailoredBullet] = Field(default_factory=list)


class TailoredResume(BaseModel):
    id: str
    profile_id: str
    job_id: str
    pass_number: int = 0
    basics: Basics = Field(default_factory=Basics)
    summary: str = ""
    original_summary: str = ""
    work: list[TailoredWorkEntry] = Field(default_factory=list)
    projects: list[TailoredProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    skills: list[SkillGroup] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    updated_at: str = Field(default_factory=utc_iso)


class CoverageBreakdown(BaseModel):
    overall: float = 0.0
    keyword_match: float = 0.0
    skills_coverage: float = 0.0
    title_match: float | None = None
    section_completeness: float = 0.0
    date_consistency: float | None = None
    matched_keywords: list[str] = Field(default_factory=list)
    injectable_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)


class QualityIssue(BaseModel):
    path: str
    rule: str
    severity: str = "soft"  # "hard" | "soft"
    excerpt: str = ""
    message: str = ""


class ResumeQualityReport(BaseModel):
    score: float = 100.0
    issues: list[QualityIssue] = Field(default_factory=list)


class FactualViolation(BaseModel):
    path: str
    code: str
    detail: str
    blocked: bool = False


class FactualConfidenceReport(BaseModel):
    status: FactualStatus = "PASS"
    violations: list[FactualViolation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ThreeScoreReport(BaseModel):
    requirement_coverage: CoverageBreakdown = Field(default_factory=CoverageBreakdown)
    resume_quality: ResumeQualityReport = Field(default_factory=ResumeQualityReport)
    factual_confidence: FactualConfidenceReport = Field(default_factory=FactualConfidenceReport)


class TailoringRunResult(BaseModel):
    run_id: str
    job: JobPostingInput
    analysis: JobAnalysis
    match_plan: MatchPlan
    initial_eval: EvaluatorReport
    baseline_score: ThreeScoreReport
    tailored_resume: TailoredResume
    final_score: ThreeScoreReport
    final_eval: EvaluatorReport
    remaining_gaps: list[str] = Field(default_factory=list)
    passes_used: int = 1
    review_tex_path: str = ""
    clean_tex_path: str = ""
    pdf_ready: bool = False
    pdf_page_count: int | None = None
    compile_error: str | None = None
    commit_hashes: list[str] = Field(default_factory=list)


class TraceEvent(BaseModel):
    timestamp: str = Field(default_factory=utc_iso)
    phase: str
    step: int = 1
    title: str
    status: str = "running"
    schema_name: str = ""
    model: str = ""
    thinking: str = ""
    detail: str = ""
    duration_ms: int = 0


class RunProgress(BaseModel):
    run_id: str
    company: str = ""
    title: str = ""
    model_used: str = ""
    status: Literal["running", "completed", "failed"] = "running"
    current_stage: int = 1
    started_at: str = Field(default_factory=utc_iso)
    finished_at: str = ""
    events: list[TraceEvent] = Field(default_factory=list)
    error: str = ""


class GitRevision(BaseModel):
    hash: str
    message: str
    timestamp: str


class RunMeta(BaseModel):
    run_id: str
    status: ApplicationStatus = "Saved"
    notes: str = ""
    updated_at: str = Field(default_factory=utc_iso)
    job_posting_id: int | None = None
