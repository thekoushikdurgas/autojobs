# Design Spec: `/jobs` & `/companies` Dropdowns and Faceted Counts

**Date:** 2026-12-09  
**Scope:** `frontend/src/app/jobs/page.tsx`, `frontend/src/app/companies/page.tsx`, `frontend/src/components/ui/FilterCombobox.tsx` (new), `backend/app/api/jobs.py`, `backend/app/schemas/__init__.py`, and tests.

---

## 1. Goals & Principles

1. **Every filter control on `/jobs` and `/companies` displays accurate counts** in every option.
2. **Cross-filtered facet semantics**: For any filter control $D$, `matched_count` reflects all active filters **except $D$ itself**, while `total_count` is the unfiltered baseline.
3. **Adaptive count formatting**:
   - When no *other* filters are active (`matched_count === total_count`): `Label (N)` (e.g., `Open (50)`).
   - When *other* filters are active: `Label (M / N)` (e.g., `Open (12 / 50)`).
4. **Zero-count handling**:
   - Searchable comboboxes (`Company`, `Location`) sort non-zero options first and render `0`-count options muted/disabled (unless currently selected, so active URL filters remain clearable).
   - Compact `<Select>` dropdowns keep all enum options visible with `(0)` or `(0 / N)`.

---

## 2. `/jobs` Backend Design (`backend/app/api/jobs.py`)

### 2.1 Query & Bulk Parameters
Add to `GET /api/v1/jobs` and `BulkJobIdsRequest` / `_resolve_bulk_job_ids`:
- `location: str | None = None`: Matches jobs whose `JobPosting.locations_json` contains `location` (exact string match). Implemented dialect-safely for both PostgreSQL (`json_array_elements_text` / `@>`) and SQLite (`json_each`).
- `repost_filter: Literal["all", "reposts", "originals"] = "all"`:
  - `"reposts"` → `JobPosting.repost_of_job_id.is_not(None)`
  - `"originals"` → `JobPosting.repost_of_job_id.is_(None)`
  - Backward compatibility: if `reposted_only=True` is passed while `repost_filter == "all"`, treat as `"reposts"`.
- Fix `tailored == "tailored"` to require `and_(latest_run_sq.c.run_id.is_not(None), latest_run_sq.c.run_status != "failed")` so `Tailored + Untailored = All` without overlap.

### 2.2 Opt-in Facets (`include_facets: bool = False`)
When `include_facets=True`, `GET /api/v1/jobs` returns `facets` alongside `total` and `items`, reusing `latest_match_sq` and `latest_run_sq`:
- Each facet entry: `{ "value": str, "label": str | None, "matched_count": int, "total_count": int }`.
- Facet groups:
  - `company`: all companies with jobs (plus any active `company_id`), keyed by `str(company_id)`.
  - `location`: distinct strings from `JobPosting.locations_json`.
  - `location_eligibility`: `eligible`, `ineligible`, `needs_review`, `pending`.
  - `work_mode`: `remote`, `hybrid`, `onsite`, `unknown`.
  - `status`: `open`, `closed`.
  - `score`: `80` (`>= 80`), `65` (`>= 65`), `50` (`>= 50`), `unscored` (`total_score IS NULL`).
  - `reposts`: `reposts`, `originals`.
  - `tailored`: `tailored`, `untailored`.

---

## 3. `/jobs` Frontend Design (`frontend/src/app/jobs/page.tsx`)

1. **Hybrid Dropdowns**:
   - New `FilterCombobox` (`frontend/src/components/ui/FilterCombobox.tsx`) for **Company** and **Location**: searchable input, keyboard navigation (`ArrowUp`/`ArrowDown`/`Enter`/`Escape`), clear button, and right-aligned `tabular-nums` count pill.
   - Native `<Select>` with inline adaptive counts for:
     - **Eligibility** (renamed from `"All locations"` → `"All eligibility"`)
     - **Work mode**
     - **Status**
     - **Score** (also injects a synthetic `<option>` if URL has a custom `min_score` such as `?min_score=70`)
     - **Reposts** (`All postings`, `Originals only`, `Reposts only` — replaces the `"Reposts only"` checkbox)
     - **Tailoring** (`All tailoring`, `Tailored`, `Untailored`)
2. **Sort Sync**:
   - Keep the `Sort` `<Select>` synchronized with all table header sorts (`first_seen_at`, `score`/`latest_score`, `last_seen_at`, `title`, `location`, `location_eligibility`, `status`, both `asc` and `desc`).
3. **Facet Fetch Optimization**:
   - Request `include_facets=true` when filter parameters change; reuse cached `facets` when only `page` or `sort` changes.

---

## 4. `/companies` Frontend Design (`frontend/src/app/companies/page.tsx`)

No backend changes required (`companies` is already fetched in full):
1. **`SegmentedTabs` (`Active`, `Paused`, `Errors`, `All`)**:
   - Compute `matched_count` (filtered by `search` + `adapterFilter`, excluding `statusFilter`) and `total_count` (unfiltered).
   - Format adaptively: `Active (12)` when unfiltered, `Active (4 / 12)` when `search` or `adapterFilter` is active.
2. **Adapter `<Select>` (`All adapters`)**:
   - Merge known adapters with any `source_type` present in `companies`.
   - Compute `matched_count` (filtered by `statusFilter` + `search`, excluding `adapterFilter`) and `total_count` (unfiltered).
   - Format adaptively (`All adapters (N)` / `greenhouse (M / N)`), sorting non-zero adapters first.

---

## 5. Verification Plan
- **Backend**: Pytest cases in `backend/tests/` verifying `location` filter, `repost_filter`, `tailored` mutual exclusivity, and `include_facets=true` cross-filtered vs. total counts.
- **Frontend**: Vitest cases in `frontend/src/app/__tests__/pages.test.tsx` verifying `/jobs` and `/companies` adaptive counts, `FilterCombobox` search/selection, sort sync, and custom `min_score` URL handling.
