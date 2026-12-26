"""Deterministic Three-Score Validator (Requirement Coverage, Resume Quality, Factual Confidence)."""

from __future__ import annotations

import re

from app.forge.matcher import contains_term, flatten_profile_text
from app.forge.schemas import (
    CoverageBreakdown,
    FactualConfidenceReport,
    FactualStatus,
    FactualViolation,
    JobAnalysis,
    JobPostingInput,
    QualityIssue,
    ResumeQualityReport,
    TailoredBullet,
    TailoredProjectEntry,
    TailoredResume,
    TailoredWorkEntry,
    ThreeScoreReport,
    VerifiedCareerProfile,
    utc_iso,
)

WEAK_OPENERS = [
    "responsible for",
    "helped with",
    "helped to",
    "helped",
    "assisted with",
    "assisted in",
    "assisted",
    "involved in",
    "participated in",
    "worked on",
    "tasked with",
    "duties included",
    "in charge of",
    "handled",
    "dealt with",
]

AI_CLICHES = [
    "spearheaded",
    "synergized",
    "synergy",
    "leverage",
    "leveraged",
    "leveraging",
    "revolutionized",
    "game-changer",
    "thought leadership",
    "paradigm",
    "cutting-edge",
    "best-in-class",
    "world-class",
    "move the needle",
    "low-hanging fruit",
    "delved",
    "orchestrated seamlessly",
]

VAGUE_PATTERNS = [
    re.compile(r"(?i)\bworked on\b.*(?:backend|frontend|system|platform|project|task)s?\b"),
    re.compile(
        r"(?i)^(?:improved|enhanced|optimized)\s+(?:performance|efficiency|scalability|reliability|code)\.?$"
    ),
    re.compile(r"(?i)\bvarious\s+(?:tasks|technologies|projects|services)\b"),
    re.compile(r"(?i)\bcollaborated with\s+(?:team|cross-functional teams)\s+to\s+deliver\b"),
]

FIRST_PERSON_RE = re.compile(r"\bI\b|\b(?i:me|my|mine|myself)\b")
NUMBER_RE = re.compile(
    r"(?i)(?:[$€£])?\d[\d,]*(?:\.\d+)?(?:\s*(?:thousand|million|billion|percent|times|ms|gb|mb|tb|[kmb%x]))?"
)

DATE_STYLES = [
    ("iso", re.compile(r"\b(?:19|20)\d{2}[-/]\d{1,2}\b")),
    ("numeric", re.compile(r"\b\d{1,2}[/.-](?:19|20)\d{2}\b")),
    (
        "name_year",
        re.compile(
            r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+(?:19|20)\d{2}\b"
        ),
    ),
    ("year", re.compile(r"\b(?:19|20)\d{2}\b")),
]

TITLE_STOPWORDS = {"a", "an", "and", "the", "of", "for", "in", "to", "at", "ii", "sr"}
LEAD_VERBS = {"led", "architected", "founded", "spearheaded", "directed", "owned"}
PASSIVE_VERBS = {"used", "utilized", "supported", "assisted", "helped", "maintained"}


def _normalize_number_token(tok: str) -> str:
    return re.sub(r"[\s,$€£]", "", tok.lower())


def extract_numbers(text: str) -> set[str]:
    return {_normalize_number_token(m.group(0)) for m in NUMBER_RE.finditer(text)}


def novel_numbers(source_text: str, tailored_text: str) -> list[str]:
    src = extract_numbers(source_text)
    dst = extract_numbers(tailored_text)
    return sorted(dst - src)


def _first_word(text: str) -> str:
    m = re.match(r"^\s*([A-Za-z]+)", text)
    return m.group(1).lower() if m else ""


def baseline_from_profile(profile: VerifiedCareerProfile, job: JobPostingInput) -> TailoredResume:
    work: list[TailoredWorkEntry] = []
    for w in profile.work:
        bullets = [
            TailoredBullet(
                source_entry_id=w.id,
                source_bullet_id=b.id,
                original_text=b.text,
                tailored_text=b.text,
                change_type="unchanged",
            )
            for b in w.bullets
            if b.verified
        ]
        work.append(
            TailoredWorkEntry(
                source_entry_id=w.id,
                company=w.company,
                title=w.title,
                location=w.location,
                start_date=w.start_date,
                end_date=w.end_date,
                bullets=bullets,
            )
        )

    projects: list[TailoredProjectEntry] = []
    for pr in profile.projects:
        bullets = [
            TailoredBullet(
                source_entry_id=pr.id,
                source_bullet_id=b.id,
                original_text=b.text,
                tailored_text=b.text,
                change_type="unchanged",
            )
            for b in pr.bullets
            if b.verified
        ]
        projects.append(
            TailoredProjectEntry(
                source_entry_id=pr.id,
                name=pr.name,
                role=pr.role,
                url=pr.url,
                start_date=pr.start_date,
                end_date=pr.end_date,
                bullets=bullets,
            )
        )

    return TailoredResume(
        id=f"baseline-{job.id}",
        profile_id=profile.id,
        job_id=job.id,
        pass_number=0,
        basics=profile.basics.model_copy(deep=True),
        summary=profile.basics.summary,
        original_summary=profile.basics.summary,
        work=work,
        projects=projects,
        education=[e.model_copy(deep=True) for e in profile.education],
        skills=[g.model_copy(deep=True) for g in profile.skills],
        certifications=list(profile.certifications),
        awards=list(profile.awards),
        updated_at=utc_iso(),
    )


def _validate_factual_confidence(
    profile: VerifiedCareerProfile, tailored: TailoredResume, repair: bool
) -> FactualConfidenceReport:
    verified_idx = profile.verified_bullet_index()
    work_by_id = {w.id: w for w in profile.work}
    proj_by_id = {p.id: p for p in profile.projects}
    profile_text = flatten_profile_text(profile)
    verified_skills = {s.lower() for s in profile.all_skills()}

    violations: list[FactualViolation] = []
    warnings: list[str] = []

    # Check work entries & bullets
    for wi, we in enumerate(tailored.work):
        src_w = work_by_id.get(we.source_entry_id)
        if src_w:
            if we.company.strip().lower() != src_w.company.strip().lower():
                violations.append(
                    FactualViolation(
                        path=f"work[{wi}].company",
                        code="title_drift",
                        detail=f"Company drifted from {src_w.company!r} to {we.company!r}",
                        blocked=repair,
                    )
                )
                if repair:
                    we.company = src_w.company
            if we.title.strip().lower() != src_w.title.strip().lower():
                violations.append(
                    FactualViolation(
                        path=f"work[{wi}].title",
                        code="title_drift",
                        detail=f"Title drifted from {src_w.title!r} to {we.title!r}",
                        blocked=repair,
                    )
                )
                if repair:
                    we.title = src_w.title
            if repair:
                we.start_date = src_w.start_date
                we.end_date = src_w.end_date

        kept_bullets: list[TailoredBullet] = []
        for bi, b in enumerate(we.bullets):
            path = f"work[{wi}].bullets[{bi}]"
            src_b = verified_idx.get(b.source_bullet_id)
            if src_b is None:
                violations.append(
                    FactualViolation(
                        path=path,
                        code="missing_provenance",
                        detail=f"Bullet references unknown/unverified source_bullet_id {b.source_bullet_id!r}",
                        blocked=repair,
                    )
                )
                if repair:
                    continue
            else:
                b.original_text = src_b.text
                novels = novel_numbers(src_b.text + " " + src_b.impact_metric, b.tailored_text)
                if novels:
                    violations.append(
                        FactualViolation(
                            path=path,
                            code="novel_number",
                            detail=f"Bullet introduces unverified numeric claims: {', '.join(novels)}",
                            blocked=repair,
                        )
                    )
                    if repair:
                        b.tailored_text = src_b.text
                        b.change_type = "unchanged"
                # Verb escalation check
                src_v = _first_word(src_b.text)
                dst_v = _first_word(b.tailored_text)
                if src_v in PASSIVE_VERBS and dst_v in LEAD_VERBS:
                    violations.append(
                        FactualViolation(
                            path=path,
                            code="verb_drift",
                            detail=f"Ownership escalated from {src_v!r} to {dst_v!r}",
                            blocked=repair,
                        )
                    )
                    if repair:
                        b.tailored_text = src_b.text
                        b.change_type = "unchanged"
                b.change_type = (
                    "unchanged" if b.tailored_text.strip() == src_b.text.strip() else "reworded"
                )
            kept_bullets.append(b)
        if repair:
            we.bullets = kept_bullets

    # Check project entries & bullets
    for pi, pe in enumerate(tailored.projects):
        src_p = proj_by_id.get(pe.source_entry_id)
        if src_p and repair:
            pe.name = src_p.name
        kept_pb: list[TailoredBullet] = []
        for bi, b in enumerate(pe.bullets):
            path = f"projects[{pi}].bullets[{bi}]"
            src_b = verified_idx.get(b.source_bullet_id)
            if src_b is None:
                violations.append(
                    FactualViolation(
                        path=path,
                        code="missing_provenance",
                        detail=f"Project bullet references unknown source_bullet_id {b.source_bullet_id!r}",
                        blocked=repair,
                    )
                )
                if repair:
                    continue
            else:
                b.original_text = src_b.text
                novels = novel_numbers(src_b.text + " " + src_b.impact_metric, b.tailored_text)
                if novels:
                    violations.append(
                        FactualViolation(
                            path=path,
                            code="novel_number",
                            detail=f"Project bullet introduces unverified numbers: {', '.join(novels)}",
                            blocked=repair,
                        )
                    )
                    if repair:
                        b.tailored_text = src_b.text
                        b.change_type = "unchanged"
                b.change_type = (
                    "unchanged" if b.tailored_text.strip() == src_b.text.strip() else "reworded"
                )
            kept_pb.append(b)
        if repair:
            pe.bullets = kept_pb

    # Check skills grounding
    for gi, grp in enumerate(tailored.skills):
        verified_items: list[str] = []
        for item in grp.items:
            t = item.strip()
            if not t:
                continue
            if t.lower() in verified_skills or contains_term(profile_text, t):
                verified_items.append(t)
            else:
                violations.append(
                    FactualViolation(
                        path=f"skills[{gi}]",
                        code="unverified_skill",
                        detail=f"Skill {t!r} is not supported by VerifiedCareerProfile",
                        blocked=repair,
                    )
                )
                if not repair:
                    verified_items.append(t)
        if repair:
            grp.items = verified_items
    if repair:
        tailored.skills = [g for g in tailored.skills if g.items]

    # Check summary for novel numbers
    if tailored.summary.strip():
        novels = novel_numbers(profile_text + " " + profile.basics.summary, tailored.summary)
        if novels:
            warnings.append(
                f"Summary contains numeric claims not found in profile: {', '.join(novels)}"
            )

    unblocked = [v for v in violations if not v.blocked]
    blocked = [v for v in violations if v.blocked]
    remaining_bullets = sum(len(w.bullets) for w in tailored.work) + sum(
        len(p.bullets) for p in tailored.projects
    )
    status: FactualStatus = "PASS"
    if any(v.code in ("missing_provenance", "novel_number", "title_drift") for v in unblocked):
        status = "REJECTED"
    elif blocked and remaining_bullets == 0:
        status = "REJECTED"
    elif unblocked or blocked or warnings:
        status = "REVIEW_REQUIRED"

    return FactualConfidenceReport(status=status, violations=violations, warnings=warnings)


def _flatten_tailored_text(tailored: TailoredResume) -> str:
    parts = [tailored.basics.headline, tailored.summary]
    for g in tailored.skills:
        parts.extend(g.items)
    for w in tailored.work:
        parts.extend([w.company, w.title])
        for b in w.bullets:
            parts.append(b.tailored_text)
    for pr in tailored.projects:
        parts.append(pr.name)
        for b in pr.bullets:
            parts.append(b.tailored_text)
    return " ".join(p for p in parts if p)


def _compute_title_match(role_title: str, tailored: TailoredResume) -> float | None:
    if not role_title.strip():
        return None
    jd_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]+", role_title.lower())
        if tok not in TITLE_STOPWORDS and len(tok) > 1
    }
    if not jd_tokens:
        return None
    cand_titles = [tailored.basics.headline] + [w.title for w in tailored.work]
    best = 0.0
    for ct in cand_titles:
        c_tokens = {
            tok
            for tok in re.findall(r"[a-z0-9]+", ct.lower())
            if tok not in TITLE_STOPWORDS and len(tok) > 1
        }
        if not c_tokens:
            continue
        overlap = len(jd_tokens & c_tokens) / len(jd_tokens)
        best = max(best, overlap * 100.0)
    return round(best, 1)


def _compute_date_consistency(tailored: TailoredResume) -> float | None:
    dates: list[str] = []
    for w in tailored.work:
        if w.start_date:
            dates.append(w.start_date)
        if w.end_date and w.end_date.lower() not in ("present", "current"):
            dates.append(w.end_date)
    if len(dates) < 2:
        return None
    styles: set[str] = set()
    for d in dates:
        for name, rx in DATE_STYLES:
            if rx.search(d):
                styles.add(name)
                break
    if not styles:
        return 100.0
    return 100.0 if len(styles) == 1 else max(40.0, round(100.0 - (len(styles) - 1) * 30.0, 1))


def _compute_coverage_from_text(
    profile: VerifiedCareerProfile,
    analysis: JobAnalysis,
    tailored: TailoredResume,
    text: str,
) -> CoverageBreakdown:
    all_kw: list[str] = []
    seen: set[str] = set()
    for lst in (analysis.mandatory_skills, analysis.preferred_skills, analysis.keywords):
        for item in lst:
            t = item.strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                all_kw.append(t)

    profile_text = flatten_profile_text(profile)
    matched: list[str] = []
    injectable: list[str] = []
    missing: list[str] = []

    for kw in all_kw:
        if contains_term(text, kw):
            matched.append(kw)
        elif contains_term(profile_text, kw):
            injectable.append(kw)
        else:
            missing.append(kw)

    kw_score = (len(matched) / len(all_kw) * 100.0) if all_kw else 100.0

    mandatory = [s.strip() for s in analysis.mandatory_skills if s.strip()]
    m_hits = sum(1 for s in mandatory if contains_term(text, s))
    skills_score = (m_hits / len(mandatory) * 100.0) if mandatory else kw_score

    sections_present = sum(
        [
            bool(tailored.basics.name.strip()),
            bool(tailored.summary.strip()),
            bool(tailored.work),
            bool(tailored.skills),
            bool(tailored.education or tailored.projects),
        ]
    )
    section_score = (sections_present / 5.0) * 100.0
    title_match = _compute_title_match(analysis.role_title, tailored)
    date_consistency = _compute_date_consistency(tailored)

    weighted_num = kw_score * 0.40 + skills_score * 0.35 + section_score * 0.10
    weighted_den = 0.85
    if title_match is not None:
        weighted_num += title_match * 0.10
        weighted_den += 0.10
    if date_consistency is not None:
        weighted_num += date_consistency * 0.05
        weighted_den += 0.05

    overall = round(weighted_num / weighted_den, 1) if weighted_den > 0 else 0.0
    return CoverageBreakdown(
        overall=overall,
        keyword_match=round(kw_score, 1),
        skills_coverage=round(skills_score, 1),
        title_match=title_match,
        section_completeness=round(section_score, 1),
        date_consistency=date_consistency,
        matched_keywords=matched,
        injectable_keywords=injectable,
        missing_keywords=missing,
    )


def _score_quality_units(units: list[tuple[str, str]]) -> ResumeQualityReport:
    if not units:
        return ResumeQualityReport(score=0.0, issues=[])

    issues: list[QualityIssue] = []
    penalty = 0.0

    for path, text in units:
        stripped = text.strip()
        low = stripped.lower()
        words = stripped.split()

        if len(words) < 6:
            issues.append(
                QualityIssue(
                    path=path,
                    rule="too_short",
                    severity="soft",
                    excerpt=stripped[:80],
                    message="Bullet is too short to convey technical depth and outcome.",
                )
            )
            penalty += 5.0
        elif len(words) > 42:
            issues.append(
                QualityIssue(
                    path=path,
                    rule="too_long",
                    severity="soft",
                    excerpt=stripped[:80],
                    message="Bullet exceeds 42 words; tighten for crisp 1-2 line readability.",
                )
            )
            penalty += 4.0

        for opener in WEAK_OPENERS:
            if low.startswith(opener + " ") or low == opener:
                issues.append(
                    QualityIssue(
                        path=path,
                        rule="weak_opener",
                        severity="hard",
                        excerpt=stripped[:80],
                        message=f"Starts with weak opener {opener!r}; lead with concrete engineering action.",
                    )
                )
                penalty += 8.0
                break

        for cliche in AI_CLICHES:
            if re.search(rf"\b{re.escape(cliche)}\b", low):
                issues.append(
                    QualityIssue(
                        path=path,
                        rule="ai_cliche",
                        severity="soft",
                        excerpt=stripped[:80],
                        message=f"Contains buzzword/cliche {cliche!r}; replace with plain technical language.",
                    )
                )
                penalty += 4.0
                break

        for rx in VAGUE_PATTERNS:
            if rx.search(stripped):
                issues.append(
                    QualityIssue(
                        path=path,
                        rule="vague_bullet",
                        severity="hard",
                        excerpt=stripped[:80],
                        message="Bullet is vague; specify system, technology, and concrete scope.",
                    )
                )
                penalty += 10.0
                break

        if FIRST_PERSON_RE.search(stripped):
            issues.append(
                QualityIssue(
                    path=path,
                    rule="first_person",
                    severity="soft",
                    excerpt=stripped[:80],
                    message="Avoid first-person pronouns (I/my/me) in resume bullets.",
                )
            )
            penalty += 4.0

    score = max(0.0, round(100.0 - penalty, 1))
    return ResumeQualityReport(score=score, issues=issues)


def evaluate_all(
    profile: VerifiedCareerProfile,
    analysis: JobAnalysis,
    tailored: TailoredResume,
    repair: bool = False,
) -> ThreeScoreReport:
    factual = _validate_factual_confidence(profile, tailored, repair)
    text = _flatten_tailored_text(tailored)
    coverage = _compute_coverage_from_text(profile, analysis, tailored, text)

    units: list[tuple[str, str]] = []
    for wi, w in enumerate(tailored.work):
        for bi, b in enumerate(w.bullets):
            units.append((f"work[{wi}].bullets[{bi}]", b.tailored_text))
    for pi, pr in enumerate(tailored.projects):
        for bi, b in enumerate(pr.bullets):
            units.append((f"projects[{pi}].bullets[{bi}]", b.tailored_text))
    quality = _score_quality_units(units)

    return ThreeScoreReport(
        requirement_coverage=coverage,
        resume_quality=quality,
        factual_confidence=factual,
    )


def evaluate_latex_text(
    profile: VerifiedCareerProfile,
    analysis: JobAnalysis,
    current: TailoredResume,
    plain_text: str,
) -> ThreeScoreReport:
    coverage = _compute_coverage_from_text(profile, analysis, current, plain_text)
    units: list[tuple[str, str]] = []
    bullet_idx = 0
    for raw_line in plain_text.split("\n"):
        line = raw_line.strip()
        if line.startswith("- "):
            b_text = line[2:].strip()
            if b_text:
                units.append((f"latex.bullet[{bullet_idx}]", b_text))
                bullet_idx += 1
    quality = _score_quality_units(units)

    violations: list[FactualViolation] = []
    master_text = flatten_profile_text(profile) + " " + profile.basics.summary
    for i, (path, text) in enumerate(units):
        novels = novel_numbers(master_text, text)
        if novels:
            violations.append(
                FactualViolation(
                    path=path,
                    code="manual_unverified_number",
                    detail=f"Manual LaTeX bullet #{i + 1} introduces numeric claim(s) not in profile: {', '.join(novels)}",
                )
            )
    status: FactualStatus = "REVIEW_REQUIRED" if violations else "PASS"
    return ThreeScoreReport(
        requirement_coverage=coverage,
        resume_quality=quality,
        factual_confidence=FactualConfidenceReport(status=status, violations=violations),
    )
