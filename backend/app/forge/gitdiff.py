"""Per-run Git repository for unified diff inspection and non-destructive rollback."""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.forge.schemas import GitRevision


class GitDiffStore:
    def __init__(self, repo_dir: Path):
        self.repo_dir = repo_dir

    def _run_git(self, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(self.repo_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}"
            )
        return proc.stdout

    @classmethod
    def open(cls, repo_dir: Path) -> "GitDiffStore":
        repo_dir.mkdir(parents=True, exist_ok=True)
        store = cls(repo_dir)
        if not (repo_dir / ".git").exists():
            store._run_git("init")
        for key, val in (
            ("user.name", "ResumeForge"),
            ("user.email", "resumeforge@local"),
            ("commit.gpgsign", "false"),
        ):
            store._run_git("config", "--local", key, val)
        return store

    def commit_version(
        self, resume_json: str, resume_tex: str, clean_tex: str, message: str
    ) -> str:
        if not resume_json.strip():
            raise ValueError("resume_json must not be empty")
        msg = message.strip() or "Update tailored resume"
        files = ["resume.json", "resume.tex"]
        (self.repo_dir / "resume.json").write_text(resume_json, encoding="utf-8")
        (self.repo_dir / "resume.tex").write_text(resume_tex, encoding="utf-8")
        if clean_tex:
            (self.repo_dir / "resume.clean.tex").write_text(clean_tex, encoding="utf-8")
            files.append("resume.clean.tex")

        self._run_git("add", "--", *files)
        self._run_git("commit", "--allow-empty", "-m", msg)
        return self._run_git("rev-parse", "HEAD").strip()

    def history(self) -> list[GitRevision]:
        try:
            out = self._run_git("log", "--format=%H%x1f%s%x1f%cI")
        except RuntimeError:
            return []
        revs: list[GitRevision] = []
        for line in out.strip().split("\n"):
            if not line.strip():
                continue
            parts = line.split("\x1f")
            if len(parts) < 3:
                continue
            revs.append(
                GitRevision(
                    hash=parts[0].strip(),
                    message=parts[1].strip(),
                    timestamp=parts[2].strip(),
                )
            )
        return revs

    def unified_diff(self, from_rev: str, to_rev: str) -> str:
        return self._run_git("diff", from_rev, to_rev, "--", "resume.tex", "resume.json")

    def read_at_revision(self, rev: str) -> tuple[str, str]:
        raw_json = self._run_git("show", f"{rev}:resume.json")
        review_tex = self._run_git("show", f"{rev}:resume.tex")
        return raw_json, review_tex

    def rollback_to_revision(self, target_rev: str) -> str:
        raw_json, review_tex = self.read_at_revision(target_rev)
        clean_tex = ""
        try:
            clean_tex = self._run_git("show", f"{target_rev}:resume.clean.tex")
        except RuntimeError:
            pass
        return self.commit_version(
            raw_json,
            review_tex,
            clean_tex,
            f"rollback: restored revision {target_rev[:8]}",
        )
