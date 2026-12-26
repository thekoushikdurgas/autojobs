"""Deterministic LaTeX rendering (Review & Clean modes), plain-text extraction, and sandboxed PDF compilation."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.forge.schemas import (
    Basics,
    EducationEntry,
    SkillGroup,
    TailoredProjectEntry,
    TailoredResume,
    TailoredWorkEntry,
)

RenderMode = Literal["review", "clean"]

TEMPLATE_PATH = Path(__file__).parent / "templates" / "classic-single-column.tex"

DISALLOWED_DIRECTIVES = [
    r"\write18",
    r"\openout",
    r"\openin",
    r"\input{|",
    r"\include{|",
]


class NoLatexCompilerError(RuntimeError):
    """Raised explicitly when no supported local LaTeX binary is installed."""


@dataclass
class CompilerInfo:
    name: str
    binary_path: str


@dataclass
class CompileResult:
    compiler: str
    pdf_path: str
    log: str
    duration_ms: int
    page_count: int | None = None


def count_pdf_pages(pdf_path: Path) -> int | None:
    """Count pages in a compiled PDF using pdfplumber (already installed)."""
    if not pdf_path.exists():
        return None
    try:
        import pdfplumber

        with pdfplumber.open(str(pdf_path)) as pdf:
            return len(pdf.pages)
    except Exception:
        return None


_CONTROL_AND_ZERO_WIDTH_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200d\ufeff]")
_MULTI_NEWLINE_RE = re.compile(r"(?:\r?\n\s*){2,}")


def _collapse_newlines(text: str) -> str:
    return _MULTI_NEWLINE_RE.sub(" ", text).strip()


def escape_latex(text: str) -> str:
    if not text:
        return ""
    text = _CONTROL_AND_ZERO_WIDTH_RE.sub("", text)
    replacements = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(ch, ch) for ch in text)


def _render_header(basics: Basics) -> str:
    name = escape_latex(basics.name or "Candidate")
    headline = escape_latex(basics.headline)
    contacts = [
        escape_latex(v)
        for v in (
            basics.email,
            basics.phone,
            basics.location,
            basics.linkedin,
            basics.github,
            basics.portfolio,
        )
        if v and v.strip()
    ]
    lines = [r"\begin{center}", rf"{{\LARGE\bfseries {name}}}\\"]
    if headline:
        lines.append(rf"\vspace{{2pt}}{{\small\textit{{{headline}}}}}\\")
    if contacts:
        sep = r" $\cdot$ "
        lines.append(rf"\vspace{{2pt}}{{\small {sep.join(contacts)}}}")
    lines.append(r"\end{center}")
    return "\n".join(lines)


def _render_summary(summary: str, original_summary: str, mode: RenderMode) -> str:
    s = _collapse_newlines(summary)
    orig = _collapse_newlines(original_summary)
    if not s and (mode == "clean" or not orig):
        return ""
    lines = [r"\section*{Summary}"]
    if mode == "review" and orig and orig != s:
        lines.append(rf"\rfRemoved{{{escape_latex(orig)}}}\\[2pt]")
        if s:
            lines.append(rf"\rfAdded{{{escape_latex(s)}}}")
    elif s:
        lines.append(escape_latex(s))
    return "\n".join(lines)


def _render_work(work: list[TailoredWorkEntry], mode: RenderMode) -> str:
    if not work:
        return ""
    lines = [r"\section*{Experience}"]
    for w in work:
        dates = " -- ".join(p for p in (w.start_date, w.end_date) if p)
        header_left = rf"\textbf{{{escape_latex(w.title)}}} --- {escape_latex(w.company)}"
        if w.location:
            header_left += f", {escape_latex(w.location)}"
        lines.append(rf"{header_left} \hfill \textit{{{escape_latex(dates)}}}")
        has_items = bool(w.bullets) or (mode == "review" and bool(w.removed_bullets))
        if has_items:
            lines.append(r"\begin{itemize}")
            for b in w.bullets:
                tailored_txt = _collapse_newlines(b.tailored_text)
                orig_txt = _collapse_newlines(b.original_text)
                txt = escape_latex(tailored_txt)
                lines.append(
                    f"  % provenance: source_entry_id={b.source_entry_id} source_bullet_id={b.source_bullet_id} change={b.change_type}"
                )
                if mode == "review" and b.change_type == "reworded":
                    if orig_txt and orig_txt != tailored_txt:
                        lines.append(rf"  \item \rfRemoved{{{escape_latex(orig_txt)}}}")
                    lines.append(rf"  \item \rfAdded{{{txt}}}")
                else:
                    lines.append(rf"  \item {txt}")
            if mode == "review":
                for rb in w.removed_bullets:
                    lines.append(
                        f"  % provenance: source_entry_id={rb.source_entry_id} source_bullet_id={rb.source_bullet_id} change=removed"
                    )
                    lines.append(
                        rf"  \item \rfRemoved{{{escape_latex(_collapse_newlines(rb.original_text))}}}"
                    )
            lines.append(r"\end{itemize}")
    return "\n".join(lines)


def _render_projects(projects: list[TailoredProjectEntry], mode: RenderMode) -> str:
    if not projects:
        return ""
    lines = [r"\section*{Projects}"]
    for pr in projects:
        dates = " -- ".join(p for p in (pr.start_date, pr.end_date) if p)
        title_line = rf"\textbf{{{escape_latex(pr.name)}}}"
        if pr.role:
            title_line += f" --- {escape_latex(pr.role)}"
        if dates:
            title_line += rf" \hfill \textit{{{escape_latex(dates)}}}"
        lines.append(title_line)
        if pr.url and pr.url.strip():
            lines.append(rf"\\{{\small {escape_latex(pr.url.strip())}}}")
        has_items = bool(pr.bullets) or (mode == "review" and bool(pr.removed_bullets))
        if has_items:
            lines.append(r"\begin{itemize}")
            for b in pr.bullets:
                tailored_txt = _collapse_newlines(b.tailored_text)
                orig_txt = _collapse_newlines(b.original_text)
                txt = escape_latex(tailored_txt)
                lines.append(
                    f"  % provenance: source_entry_id={b.source_entry_id} source_bullet_id={b.source_bullet_id} change={b.change_type}"
                )
                if mode == "review" and b.change_type == "reworded":
                    if orig_txt and orig_txt != tailored_txt:
                        lines.append(rf"  \item \rfRemoved{{{escape_latex(orig_txt)}}}")
                    lines.append(rf"  \item \rfAdded{{{txt}}}")
                else:
                    lines.append(rf"  \item {txt}")
            if mode == "review":
                for rb in pr.removed_bullets:
                    lines.append(
                        f"  % provenance: source_entry_id={rb.source_entry_id} source_bullet_id={rb.source_bullet_id} change=removed"
                    )
                    lines.append(
                        rf"  \item \rfRemoved{{{escape_latex(_collapse_newlines(rb.original_text))}}}"
                    )
            lines.append(r"\end{itemize}")
    return "\n".join(lines)


def _render_skills(skills: list[SkillGroup]) -> str:
    if not skills:
        return ""
    lines = [r"\section*{Technical Skills}"]
    for g in skills:
        if not g.items:
            continue
        cat = escape_latex(g.category)
        items = ", ".join(escape_latex(i) for i in g.items)
        lines.append(rf"\textbf{{{cat}:}} {items}\\")
    return "\n".join(lines)


def _render_education(education: list[EducationEntry]) -> str:
    if not education:
        return ""
    lines = [r"\section*{Education}"]
    for ed in education:
        dates = " -- ".join(p for p in (ed.start_date, ed.end_date) if p)
        deg = " in ".join(p for p in (ed.degree, ed.field) if p)
        left = rf"\textbf{{{escape_latex(ed.institution)}}}"
        if deg:
            left += f" --- {escape_latex(deg)}"
        if ed.score:
            left += f" ({escape_latex(ed.score)})"
        if dates:
            left += rf" \hfill \textit{{{escape_latex(dates)}}}"
        lines.append(left + r"\\")
    return "\n".join(lines)


def _render_extras(certs: list[str], awards: list[str]) -> str:
    lines: list[str] = []
    if certs:
        lines.append(r"\section*{Certifications}")
        lines.append(", ".join(escape_latex(c) for c in certs))
    if awards:
        lines.append(r"\section*{Awards}")
        lines.append(", ".join(escape_latex(a) for a in awards))
    return "\n".join(lines)


def render_latex(resume: TailoredResume, mode: RenderMode = "clean") -> str:
    if mode not in ("review", "clean"):
        raise ValueError(f"Invalid LaTeX render mode: {mode!r}")
    tmpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    replacements = {
        "%%RF_HEADER%%": _render_header(resume.basics),
        "%%RF_SUMMARY%%": _render_summary(resume.summary, resume.original_summary, mode),
        "%%RF_WORK%%": _render_work(resume.work, mode),
        "%%RF_PROJECTS%%": _render_projects(resume.projects, mode),
        "%%RF_SKILLS%%": _render_skills(resume.skills),
        "%%RF_EDUCATION%%": _render_education(resume.education),
        "%%RF_EXTRAS%%": _render_extras(resume.certifications, resume.awards),
    }
    out = tmpl
    for placeholder, block in replacements.items():
        out = out.replace(placeholder, block)
    comment = f"% ResumeForge Export Mode: {mode} | Pass: {resume.pass_number} | Run/Resume ID: {escape_latex(resume.id)}\n"
    return comment + out


def strip_review_macros_for_clean(review_tex: str) -> str:
    s = review_tex.replace("% ResumeForge Export Mode: review", "% ResumeForge Export Mode: clean")
    out_lines: list[str] = []
    for line in s.split("\n"):
        if r"\rfRemoved{" in line:
            continue
        out_lines.append(line.replace(r"\rfAdded{", "{"))
    return "\n".join(out_lines)


def extract_plain_text(tex_source: str) -> str:
    """Extract readable plain text from LaTeX source for deterministic re-scoring."""
    body = tex_source
    if r"\begin{document}" in body:
        body = body.split(r"\begin{document}", 1)[1]
    if r"\end{document}" in body:
        body = body.split(r"\end{document}", 1)[0]

    lines: list[str] = []
    for raw_line in body.split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("%") or r"\rfRemoved{" in line:
            continue
        is_item = line.startswith(r"\item")
        line = re.sub(r"\\rfAdded\{", "", line)
        line = re.sub(r"\\item\s*", "", line)
        line = re.sub(
            r"\\(?:textbf|textit|section\*?|LARGE|bfseries|small|scshape)\{([^}]*)\}", r"\1", line
        )
        line = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", line)
        line = line.replace("{", "").replace("}", "").replace(r"\\", " ")
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        lines.append(f"- {line}" if is_item else line)
    return "\n".join(lines)


def validate_sandbox_source(tex_source: str) -> None:
    if not tex_source.strip():
        raise ValueError("Empty LaTeX source")
    low = tex_source.lower()
    for directive in DISALLOWED_DIRECTIVES:
        if directive in low:
            raise ValueError(f"Disallowed LaTeX directive {directive!r} rejected by sandbox policy")


def detect_compiler(preferred: str = "") -> CompilerInfo:
    candidates = [preferred] if preferred else ["tectonic", "pdflatex", "xelatex"]
    for name in candidates:
        path = shutil.which(name)
        if not path and os.name == "nt":
            # Fallback for processes started before MiKTeX was added to PATH
            win_dirs = [
                Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64",
                Path("C:/Program Files/MiKTeX/miktex/bin/x64"),
            ]
            for d in win_dirs:
                cand = d / f"{name}.exe"
                if cand.is_file():
                    path = str(cand)
                    break
        if path:
            return CompilerInfo(name=name, binary_path=path)
    raise NoLatexCompilerError(
        "No supported LaTeX compiler found on PATH (install tectonic, pdflatex, or xelatex)"
    )


def compile_to_pdf(
    tex_source: str,
    base_filename: str,
    output_dir: Path,
    compiler_override: str = "",
    timeout_s: int = 30,
) -> CompileResult:
    validate_sandbox_source(tex_source)
    info = detect_compiler(compiler_override)
    raw_base = Path(base_filename or "resume").name
    for ext in (".tex", ".pdf"):
        if raw_base.endswith(ext):
            raw_base = raw_base[: -len(ext)]
            break
    base = raw_base or "resume"
    output_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="resumeforge-latex-") as tmp:
        tmp_path = Path(tmp)
        tex_path = tmp_path / f"{base}.tex"
        tex_path.write_text(tex_source, encoding="utf-8")

        if info.name == "tectonic":
            args = [info.binary_path, "--outdir", str(tmp_path), str(tex_path)]
        else:
            args = [
                info.binary_path,
                "-no-shell-escape",
                "-interaction=nonstopmode",
                "-halt-on-error",
                f"-output-directory={tmp_path}",
                str(tex_path),
            ]

        safe_env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(tmp_path),
            "TMPDIR": str(tmp_path),
            "TEMP": str(tmp_path),
        }
        if os.name == "nt":
            for win_key in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "SystemRoot"):
                val = os.environ.get(win_key)
                if val:
                    safe_env[win_key] = val
        proc = subprocess.run(
            args,
            cwd=str(tmp_path),
            env=safe_env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        log = (proc.stdout or "") + "\n" + (proc.stderr or "")
        compiled_pdf = tmp_path / f"{base}.pdf"
        if proc.returncode != 0 or not compiled_pdf.exists():
            raise RuntimeError(f"LaTeX compile failed ({info.name}): {log[-1500:]}")

        dest_pdf = output_dir / f"{base}.pdf"
        shutil.copyfile(compiled_pdf, dest_pdf)
        return CompileResult(
            compiler=info.name,
            pdf_path=str(dest_pdf),
            log=log[-4000:],
            duration_ms=int((time.monotonic() - t0) * 1000),
            page_count=count_pdf_pages(dest_pdf),
        )
