"""Deterministic 3-bucket skill matcher and bullet ranker."""

from __future__ import annotations

import re

from app.forge.schemas import (
    JobAnalysis,
    MatchPlan,
    RankedBullet,
    SkillGapReport,
    VerifiedBullet,
    VerifiedCareerProfile,
)

SYNONYM_GROUPS: list[list[str]] = [
    ["javascript", "js"],
    ["typescript", "ts"],
    ["kubernetes", "k8s"],
    ["postgresql", "postgres"],
    ["golang", "go"],
    ["machine learning", "ml"],
    ["ci/cd", "cicd"],
    ["infrastructure as code", "iac"],
    ["large language model", "large language models", "llm", "llms"],
    ["amazon web services", "aws"],
    ["google cloud platform", "gcp"],
    ["distributed systems", "distributed architecture"],
]


def expand_term_variants(term: str) -> list[str]:
    t = term.strip().lower()
    if not t:
        return []
    seen: set[str] = {t}

    def add_variants(s: str) -> None:
        seen.add(s)
        if len(s) >= 4:
            if not s.endswith(("s", "+", "#")):
                seen.add(s + "s")
            elif s.endswith("s") and len(s) > 4:
                seen.add(s[:-1])

    add_variants(t)
    for group in SYNONYM_GROUPS:
        if any(member in seen for member in group):
            for member in group:
                add_variants(member)

    return sorted(seen)


def _match_single_term(lower_haystack: str, lower_term: str) -> bool:
    if not lower_term:
        return False
    escaped = re.escape(lower_term)
    pattern = rf"(?:^|[^a-z0-9_]){escaped}(?:$|[^a-z0-9_])"
    return re.search(pattern, lower_haystack) is not None


def contains_term(text: str, term: str) -> bool:
    hay = text.lower()
    for variant in expand_term_variants(term):
        if _match_single_term(hay, variant):
            return True
    return False


def flatten_profile_text(profile: VerifiedCareerProfile) -> str:
    parts: list[str] = [profile.basics.headline, profile.basics.summary]
    for g in profile.skills:
        parts.append(g.category)
        parts.extend(g.items)
    for w in profile.work:
        parts.extend([w.company, w.title])
        for b in w.bullets:
            if not b.verified:
                continue
            parts.extend([b.text, b.impact_metric])
            parts.extend(b.technologies)
            parts.extend(b.skills)
    for pr in profile.projects:
        parts.append(pr.name)
        parts.extend(pr.technologies)
        for b in pr.bullets:
            if not b.verified:
                continue
            parts.extend([b.text, b.impact_metric])
            parts.extend(b.technologies)
    return " ".join(p for p in parts if p)


def _ordered_unique(lists: list[list[str]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for lst in lists:
        for s in lst:
            t = s.strip()
            if not t:
                continue
            k = t.lower()
            if k not in seen:
                seen.add(k)
                out.append(t)
    return out


def classify_skills(
    profile: VerifiedCareerProfile, analysis: JobAnalysis
) -> SkillGapReport:
    listed_skills = {
        item.strip().lower() for g in profile.skills for item in g.items if item.strip()
    }
    profile_text = flatten_profile_text(profile)
    jd_terms = _ordered_unique([analysis.mandatory_skills, analysis.preferred_skills])

    existing: list[str] = []
    supported: list[str] = []
    gaps: list[str] = []

    for term in jd_terms:
        variants = expand_term_variants(term.lower())
        if any(v in listed_skills for v in variants):
            existing.append(term)
        elif contains_term(profile_text, term):
            supported.append(term)
        else:
            gaps.append(term)

    return SkillGapReport(existing=existing, supported_by_profile=supported, gaps=gaps)


def build_match_plan(
    profile: VerifiedCareerProfile, analysis: JobAnalysis, max_per_entry: int = 4
) -> MatchPlan:
    skill_gaps = classify_skills(profile, analysis)
    jd_terms = _ordered_unique(
        [analysis.mandatory_skills, analysis.preferred_skills, analysis.keywords]
    )

    ranked: list[RankedBullet] = []
    selected: list[str] = []

    def score_bullets(
        entry_id: str, section: str, entry_text: str, bullets: list[VerifiedBullet]
    ) -> None:
        entry_ranked: list[RankedBullet] = []
        for b in bullets:
            if not b.verified:
                continue
            combined = " ".join(
                [b.text, " ".join(b.technologies), " ".join(b.skills), entry_text]
            )
            hits = [term for term in jd_terms if contains_term(combined, term)]
            score = len(hits) * 20.0
            if b.impact_metric or any(ch.isdigit() for ch in b.text):
                score += 10.0
            score = min(score, 100.0)
            reason = (
                f"Matches JD terms: {', '.join(hits)}" if hits else "General background context"
            )
            entry_ranked.append(
                RankedBullet(
                    bullet_id=b.id,
                    entry_id=entry_id,
                    section=section,
                    score=score,
                    matched_keys=hits,
                    reason=reason,
                )
            )
        entry_ranked.sort(key=lambda r: r.score, reverse=True)
        ranked.extend(entry_ranked)
        limit = min(len(entry_ranked), max_per_entry) if max_per_entry > 0 else len(entry_ranked)
        for r in entry_ranked[:limit]:
            selected.append(r.bullet_id)

    for w in profile.work:
        score_bullets(w.id, "work", f"{w.title} {w.company}", w.bullets)
    for pr in profile.projects:
        score_bullets(pr.id, "project", f"{pr.name} {' '.join(pr.technologies)}", pr.bullets)

    ranked.sort(key=lambda r: r.score, reverse=True)
    prioritized = list(skill_gaps.existing) + list(skill_gaps.supported_by_profile)

    return MatchPlan(
        skill_gaps=skill_gaps,
        ranked_bullets=ranked,
        selected_bullet_ids=selected,
        prioritized_tech=prioritized,
    )
