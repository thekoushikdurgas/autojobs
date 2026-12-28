# Resume Forge Screens

Covers all grounded resume tailoring, Loop B clarification, diff/LaTeX editing, Git revision history, and live LLM reasoning trace screens rendered inside `AppShell`.

---

## 1. Tailor Entry (`/tailor`)
- **Source:** [`frontend/src/app/tailor/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/tailor/page.tsx)
- **Behavior:** Server redirect to `/` (or entry point for Resume Forge routes).

---

## 2. New Tailoring (`/tailor/new`)
- **Source:** [`frontend/src/app/tailor/new/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/tailor/new/page.tsx)
- **AppShell:** `title: "New tailoring"`, `actions`: `"Load sample JD"` button (loads sample RazorEdge FinTech JD). Reads optional `?jobId=`.
- **Layout (`grid-cols-1 lg:grid-cols-3`, sticky right column):**
  - **Left (`col-span-2`) — Card `1. Source profile & target job description`:**
    - Verified career profile `<Select>` + Candidate name `<Input>` (links to `/resume` if empty).
    - Resume file upload (`.pdf,.docx,.txt,.md`) + `Clear` button.
    - **Searchable Scraped Jobs Picker:** `SegmentedTabs` (`≥ 65% Matched` | `All Open Jobs`), debounced search (`200ms`), scrollable list (`max-h-52`) with `ScoreBadge` & tailoring status; selecting a job renders a summary box with `matched_skills_json` (ok pills), `missing_skills_json` (warn pills), `mandatory_blockers_json` warning, and external Apply link.
    - `Company`, `Role title`, `Job URL`, `Job description` `<Textarea>` (9 rows + `.txt/.md` loader).
    - LLM model `<Select>` (grouped by `"Ready (API key configured / local)"` vs `"Missing API key"`) + `"Use offline deterministic mock"` checkbox.
    - Actions: `"Preview eval & Loop B"` (secondary) and `"Generate tailored resume"` (primary -> navigates to `/tailor/runs/[id]/thinking`).
  - **Right (`sticky top-24`) — Card `2. Baseline & Loop B`:**
    - Two `ScoreBar`s (`Baseline coverage`, `Baseline quality`), existing skills (ok pills) vs skill gaps (warn pills), and interactive **Loop B clarification questions** (checkbox `"Yes, I have verified experience with this"` + conditional `confirmed_bullet` `<Textarea>`).
- **APIs:** `forgeApi.listProfiles()`, `forgeApi.health()`, `GET /api/v1/jobs`, `forgeApi.previewEval()`, `forgeApi.startRun()`.

---

## 3. Tailored Runs History & Ready Queue (`/tailor/history`)
- **Source:** [`frontend/src/app/tailor/history/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/tailor/history/page.tsx)
- **AppShell:** `title: "Tailored runs"`, `actions`: `"Refresh"` button + `"New tailoring"` primary link (`/tailor/new`).
- **Layout & Interactive Controls:**
  - **5-Column Clickable KPI Strip:** `Ready ≥ 65%`, `Running`, `PDF Ready`, `Applied`, `Failed` (polls every 5s while `running_count > 0`).
  - **`SegmentedTabs`:** `Tailored Resumes History (N)` (`history`) | `Ready to Tailor ≥ 65% (N)` (`ready`, includes `"Tailor top 5 matched jobs"` batch action).
  - **Filter Bar:** Debounced search (`300ms`), Application stage `<Select>` (`Saved`, `Applied`, `Interview`, `Offer`, `Rejected`), Run state `<Select>` (`completed`, `running`, `failed`), `≥ 65%` toggle, `Reset`.
  - **Run Rows (`history`):** `ScoreBadge`, run link (`/tailor/runs/[id]` or `/thinking`), stage pill (`Stage X/4`), inline metrics (`Cov %`, `Qual`, `factual_status`), `Clean PDF` download, `Retry` (if failed), external Apply link, Application stage `<Select>`, Delete (`Trash2`), and `<ErrorDetailButton />` on failures.
- **Dialogs:** `<ConfirmDialog>` confirming permanent deletion of tailored LaTeX, PDFs, and Git history (`forgeApi.deleteRun`).

---

## 4. Tailoring Run Workbench (`/tailor/runs/[id]`)
- **Source:** [`frontend/src/app/tailor/runs/[id]/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/tailor/runs/[id]/page.tsx)
- **AppShell:** `title: job.title`, `actions`: `"Unsaved edits"` badge, `"All runs"` (`/tailor/history`), `"Git history (N)"` button, `"Clean .tex"`, `"Clean PDF"`.
- **Layout & Panels:**
  - **Three-Score Strip Card:** 2 `ScoreRing`s (`Coverage`, `Quality`), 2 `ScoreBar`s (`Keyword match`, `Mandatory skills coverage`), and Factual Confidence badge (`PASS` / `REVIEW_REQUIRED`) + violation counts.
  - **Split Workbench (`lg:grid-cols-2`):**
    - **Left Pane (`SegmentedTabs`):**
      1. `Diff review` (`diff`): Evaluator summary + work bullets showing strikethrough `--diff-remove-bg` (`original_text`) and `--diff-add-bg` (`tailored_text`) + `"Revert to original"`.
      2. `Structured editor` (`structured`): Editable Summary + work bullet `<Textarea>`s + `"Sync structured edits"` (`Cmd/Ctrl+S`).
      3. `Raw LaTeX` (`latex`): 24-row monospace `<Textarea>` + `"Save & re-score LaTeX"` + `"Compile review/clean PDF"`.
    - **Right Pane (`Live preview`):** `"Review highlights"` checkbox + `"Show PDF"` / `"Show Sheet"` toggle; renders `<iframe src={pdfUrl}>` or `<ResumeSheetPreview />` (`components/forge/ResumeSheetPreview.tsx`).
- **Drawers & Popups:**
  - `<GitHistoryDrawer />` (`components/forge/GitHistoryDrawer.tsx`, `maxWidth="max-w-2xl"`): Commit list, `"Diff vs prev"` unified `<pre>` viewer, and `"Restore"` rollback (`forgeApi.rollback`).
  - `<ConfirmDialog>` (`"Overwrite manual LaTeX edits?"`) when syncing structured edits over dirty LaTeX.

---

## 5. Live Thinking & Pipeline Trace (`/tailor/runs/[id]/thinking`)
- **Source:** [`frontend/src/app/tailor/runs/[id]/thinking/page.tsx`](file:///e:/durgas/durgas_ai/Autojobs/frontend/src/app/tailor/runs/[id]/thinking/page.tsx)
- **AppShell:** Dynamic title (`Tailoring in progress` / `Tailoring complete` / `Tailoring failed`), elapsed timer badge (`${elapsedSec}s`), `"Open workbench"` CTA.
- **Layout:**
  - **4-Stage Stepper (`lg:grid-cols-4`):** `1. Analyzing JD requirements`, `2. Baseline score & SDE II evaluation`, `3. Bounded Loop A tailoring`, `4. Final verification & LaTeX export`.
  - **Pipeline Trace Card:** Polls `forgeApi.getRunProgress(runId)` every 800ms; `"Stay on trace page after completion"` checkbox (otherwise auto-redirects to `/tailor/runs/[id]` after 1.2s); event list with `duration_ms`, status, and collapsible `<details>` `"View model reasoning"` (`<pre>`).
