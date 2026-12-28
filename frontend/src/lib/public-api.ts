import { apiFetch } from "@/lib/api";

export interface PublicJobItem {
  id: number;
  slug?: string;
  title: string;
  title_slug: string;
  company_id: number;
  company_name: string;
  company_slug: string;
  locations: string[];
  work_mode: string;
  employment_type: string | null;
  experience_text: string | null;
  required_skills: string[];
  status: string;
  first_seen_at: string | null;
  last_seen_at: string | null;
  job_url: string | null;
  apply_url: string | null;
}

export interface PublicJobDetail extends PublicJobItem {
  company_careers_url: string | null;
  description: string | null;
  preferred_skills: string[];
  experience_min_years: number | null;
  experience_max_years: number | null;
  related_jobs: PublicJobItem[];
}

export interface PublicCompanyItem {
  id: number;
  name: string;
  slug: string;
  careers_url: string;
  open_jobs_count: number;
  total_jobs_count: number;
}

export interface PublicTitleItem {
  title: string;
  slug: string;
  open_jobs_count: number;
  company_count: number;
  companies: Array<{ id: number; name: string; slug: string }>;
}

export interface PublicStats {
  open_jobs_count: number;
  active_companies_count: number;
  active_sources_count: number;
}

export interface PublicCompanyDetail {
  company: PublicCompanyItem;
  titles: PublicTitleItem[];
  jobs_total?: number;
  jobs: PublicJobItem[];
}

export interface PublicTitleDetail {
  title: string;
  slug: string;
  open_jobs_count: number;
  company_count: number;
  companies: Array<{ id: number; name: string; slug: string; open_jobs_count: number }>;
  top_skills: string[];
  work_modes: Array<{ mode: string; count: number }>;
  jobs: PublicJobItem[];
}

export interface PublicSearchResponse {
  query: string;
  jobs: { total: number; items: PublicJobItem[] };
  companies: { total: number; items: PublicCompanyItem[] };
  titles: { total: number; items: PublicTitleItem[] };
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export function publicJobPath(job: Pick<PublicJobItem, "id" | "slug">): string {
  return `/browse/jobs/${encodeURIComponent(job.slug || String(job.id))}`;
}

export const publicApi = {
  stats: () => apiFetch<PublicStats>("/api/v1/public/stats"),

  search: (params: {
    q?: string;
    type?: "all" | "jobs" | "companies" | "titles";
    work_mode?: string;
    status?: "open" | "all";
    limit?: number;
    offset?: number;
  }) => apiFetch<PublicSearchResponse>(`/api/v1/public/search${buildQuery(params)}`),

  listJobs: (params: {
    q?: string;
    company_slug?: string;
    work_mode?: string;
    status?: "open" | "all";
    limit?: number;
    offset?: number;
  }) =>
    apiFetch<{ total: number; items: PublicJobItem[] }>(
      `/api/v1/public/jobs${buildQuery(params)}`
    ),

  getJob: (jobId: string | number) =>
    apiFetch<PublicJobDetail>(`/api/v1/public/jobs/${encodeURIComponent(String(jobId))}`),

  listCompanies: (params: { q?: string; limit?: number; offset?: number }) =>
    apiFetch<{ total: number; items: PublicCompanyItem[] }>(
      `/api/v1/public/companies${buildQuery(params)}`
    ),

  getCompany: (
    slugOrId: string,
    status: "open" | "all" = "open",
    params?: { limit?: number; offset?: number }
  ) =>
    apiFetch<PublicCompanyDetail>(
      `/api/v1/public/companies/${encodeURIComponent(slugOrId)}${buildQuery({
        status,
        limit: params?.limit,
        offset: params?.offset,
      })}`
    ),

  listTitles: (params: { q?: string; status?: "open" | "all"; limit?: number; offset?: number }) =>
    apiFetch<{ total: number; items: PublicTitleItem[] }>(
      `/api/v1/public/titles${buildQuery(params)}`
    ),

  getTitle: (slug: string, status: "open" | "all" = "open") =>
    apiFetch<PublicTitleDetail>(
      `/api/v1/public/titles/${encodeURIComponent(slug)}${buildQuery({ status })}`
    ),
};
