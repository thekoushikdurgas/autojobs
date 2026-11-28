"""End-to-end 4-stage ResumeForge tailoring pipeline orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.forge.analyzer import analyze_jd
from app.forge.evaluator import apply_clarification_answers, evaluate_sde2
from app.forge.generator import generate_with_loop_a
from app.forge.gitdiff import GitDiffStore
from app.forge.latex import NoLatexCompilerError, compile_to_pdf, render_latex
from app.forge.llm_client import LLMClient, TraceHook, emit_trace
from app.forge.matcher import build_match_plan
from app.forge.schemas import (
    ClarificationAnswer,
    JobPostingInput,
    TailoredResume,
    TailoringRunResult,
    ThreeScoreReport,
    TraceEvent,
    VerifiedCareerProfile,
)
from app.forge.validator import baseline_from_profile, evaluate_all


@dataclass
class PipelineOptions:
    run_id: str
    run_dir: Path
    compile_pdf: bool = False
    max_bullets_per_entry: int = 4
    clarification_answers: list[ClarificationAnswer] = field(default_factory=list)


def render_plain_resume_text(resume: TailoredResume) -> str:
    lines: list[str] = [resume.basics.name, resume.basics.headline, resume.summary]
    for w in resume.work:
        lines.append(f"{w.title} at {w.company} ({w.start_date} - {w.end_date})")
        for b in w.bullets:
            lines.append(f"- {b.tailored_text}")
    for pr in resume.projects:
        lines.append(f"Project: {pr.name}")
        for b in pr.bullets:
            lines.append(f"- {b.tailored_text}")
    for sg in resume.skills:
        lines.append(f"{sg.category}: {', '.join(sg.items)}")
    return "\n".join(line for line in lines if line and line.strip())


async def execute_pipeline(
    client: LLMClient,
    profile: VerifiedCareerProfile,
    job: JobPostingInput,
    opts: PipelineOptions,
    trace_hook: TraceHook | None = None,
) -> TailoringRunResult:
    opts.run_dir.mkdir(parents=True, exist_ok=True)
    git_store = GitDiffStore.open(opts.run_dir / "history")
    commit_hashes: list[str] = []

    # Stage 1: Pass 1 JD Analysis + Baseline Score
    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=1,
            title="Analyzing target job description",
            status="running",
            detail=f"Extracting critical & high requirements for {job.title} at {job.company}",
        ),
    )
    analysis = await analyze_jd(client, job, trace_hook=trace_hook)
    baseline = baseline_from_profile(profile, job)
    baseline_score = evaluate_all(profile, analysis, baseline, repair=False)

    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=1,
            title="Baseline scored",
            status="completed",
            detail=(
                f"Baseline coverage {baseline_score.requirement_coverage.overall:.1f}% | "
                f"quality {baseline_score.resume_quality.score:.1f} | "
                f"factual {baseline_score.factual_confidence.status}"
            ),
        ),
    )

    base_review = render_latex(baseline, mode="review")
    base_clean = render_latex(baseline, mode="clean")
    commit_hashes.append(
        git_store.commit_version(
            baseline.model_dump_json(indent=2),
            base_review,
            base_clean,
            "baseline: verified master profile snapshot",
        )
    )

    # Stage 2: MatchPlan + Initial SDE II Evaluation + Loop B Clarification
    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=2,
            title="Evaluating profile against SDE II rubric",
            status="running",
            detail="Computing 3-bucket skill gaps and qualitative evaluation",
        ),
    )
    plan = build_match_plan(profile, analysis, max_per_entry=opts.max_bullets_per_entry)
    initial_eval = await evaluate_sde2(
        client,
        "initial",
        profile,
        analysis,
        plan,
        render_plain_resume_text(baseline),
        trace_hook=trace_hook,
    )

    if initial_eval.clarification_questions and opts.clarification_answers:
        apply_clarification_answers(
            profile, initial_eval.clarification_questions, opts.clarification_answers
        )
        plan = build_match_plan(profile, analysis, max_per_entry=opts.max_bullets_per_entry)

    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=2,
            title="Evaluation complete",
            status="completed",
            detail=f"{len(plan.skill_gaps.existing)} existing, {len(plan.skill_gaps.supported_by_profile)} supported, {len(plan.skill_gaps.gaps)} gaps",
        ),
    )

    # Stage 3: Bounded Loop A Generation (max 2 passes)
    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=3,
            title="Running bounded Loop A tailoring",
            status="running",
            detail="Generating grounded tailored bullets with strict provenance checks",
        ),
    )

    async def on_pass(pass_num: int, draft: TailoredResume, sc: ThreeScoreReport) -> None:
        r_tex = render_latex(draft, mode="review")
        c_tex = render_latex(draft, mode="clean")
        h = git_store.commit_version(
            draft.model_dump_json(indent=2),
            r_tex,
            c_tex,
            f"pass-{pass_num}: cov={sc.requirement_coverage.overall:.1f} qual={sc.resume_quality.score:.1f} factual={sc.factual_confidence.status}",
        )
        commit_hashes.append(h)

    tailored, final_score, passes_used, remaining_gaps = await generate_with_loop_a(
        client,
        profile,
        job,
        analysis,
        plan,
        initial_eval,
        on_pass=on_pass,
        trace_hook=trace_hook,
    )

    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=3,
            title=f"Loop A completed in {passes_used} pass(es)",
            status="completed",
            detail=(
                f"Coverage {final_score.requirement_coverage.overall:.1f}% | "
                f"Quality {final_score.resume_quality.score:.1f} | "
                f"Factual {final_score.factual_confidence.status}"
            ),
        ),
    )

    # Stage 4: Final Evaluation + LaTeX Export (+ optional PDF compile)
    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=4,
            title="Final verification and LaTeX export",
            status="running",
            detail="Rendering review & clean .tex artifacts",
        ),
    )
    final_eval = await evaluate_sde2(
        client,
        "final",
        profile,
        analysis,
        plan,
        render_plain_resume_text(tailored),
        trace_hook=trace_hook,
    )

    review_tex = render_latex(tailored, mode="review")
    clean_tex = render_latex(tailored, mode="clean")
    review_path = opts.run_dir / "resume.review.tex"
    clean_path = opts.run_dir / "resume.clean.tex"
    review_path.write_text(review_tex, encoding="utf-8")
    clean_path.write_text(clean_tex, encoding="utf-8")

    pdf_ready = False
    pdf_page_count: int | None = None
    compile_error: str | None = None
    if opts.compile_pdf:
        for mode_name, tex_src in (("review", review_tex), ("clean", clean_tex)):
            try:
                comp = compile_to_pdf(tex_src, f"resume.{mode_name}", opts.run_dir)
                if mode_name == "clean":
                    pdf_ready = True
                    pdf_page_count = comp.page_count
            except (NoLatexCompilerError, RuntimeError) as exc:
                compile_error = str(exc)

    await emit_trace(
        trace_hook,
        TraceEvent(
            phase="milestone",
            step=4,
            title="Tailored resume ready",
            status="completed",
            detail=(
                f"Coverage {final_score.requirement_coverage.overall:.1f}% | "
                f"Quality {final_score.resume_quality.score:.1f}"
                + (
                    f" | PDF ready ({pdf_page_count}p)"
                    if pdf_ready and pdf_page_count
                    else (" | PDF ready" if pdf_ready else "")
                )
            ),
        ),
    )

    return TailoringRunResult(
        run_id=opts.run_id,
        job=job,
        analysis=analysis,
        match_plan=plan,
        initial_eval=initial_eval,
        baseline_score=baseline_score,
        tailored_resume=tailored,
        final_score=final_score,
        final_eval=final_eval,
        remaining_gaps=remaining_gaps,
        passes_used=passes_used,
        review_tex_path=str(review_path),
        clean_tex_path=str(clean_path),
        pdf_ready=pdf_ready,
        pdf_page_count=pdf_page_count,
        compile_error=compile_error,
        commit_hashes=commit_hashes,
    )
