import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  WORST_CASE_COMPANIES,
  WORST_CASE_FORGE_HEALTH,
  WORST_CASE_JOBS,
  WORST_CASE_MONITORING_RUNS,
  WORST_CASE_OVERVIEW,
  WORST_CASE_PROFILE,
  WORST_CASE_RUN_PROGRESS_COMPLETED,
  WORST_CASE_RUN_SUMMARY,
  WORST_CASE_RUNS,
} from "@/lib/test-fixtures/worst-case";

const routerReplaceMock = vi.fn();
const routerPushMock = vi.fn();
let currentSearchParams = new URLSearchParams();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: routerReplaceMock, push: routerPushMock }),
  usePathname: () => "/jobs",
  useSearchParams: () => currentSearchParams,
  useParams: () => ({ id: "run_ultra_long_id_01" }),
}));

vi.mock("@/lib/api", () => {
  class MockApiError extends Error {
    status: number;
    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  }
  const apiFetchMock = vi.fn();
  return {
    ApiError: MockApiError,
    apiFetch: apiFetchMock,
    api: {
      get: apiFetchMock,
      post: apiFetchMock,
      patch: apiFetchMock,
      put: apiFetchMock,
      del: apiFetchMock,
    },
  };
});

vi.mock("@/lib/forge-api", () => ({
  forgeApi: {
    health: vi.fn(),
    listRuns: vi.fn(),
    listRunsWithSummary: vi.fn(),
    listProfiles: vi.fn(),
    importProfile: vi.fn(),
    importProfilePDF: vi.fn(),
    deleteRun: vi.fn(),
    updateRunStatus: vi.fn(),
    getRunProgress: vi.fn(),
    retryRun: vi.fn(),
    startRun: vi.fn(),
    tailorMatchedJobs: vi.fn(),
    pdfUrl: (runId: string, variant: string) => `/api/forge/runs/${runId}/pdf?variant=${variant}`,
  },
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}));

import { ApiError, apiFetch } from "@/lib/api";
import { forgeApi } from "@/lib/forge-api";
import OverviewPage from "@/app/page";
import JobsPage from "@/app/jobs/page";
import CompaniesPage from "@/app/companies/page";
import RegisterPage from "@/app/register/page";
import ResumeProfilePage from "@/app/resume/page";
import TailorHistoryPage from "@/app/tailor/history/page";
import ThinkingTracePage from "@/app/tailor/runs/[id]/thinking/page";

const mockedApiFetch = vi.mocked(apiFetch);
const mockedForge = vi.mocked(forgeApi);

const MOCK_ADMIN = {
  id: 1,
  username: "admin",
  is_active: true,
  last_login_at: "2026-11-28T03:00:00Z",
  created_at: "2026-01-01T00:00:00Z",
};

describe("Core desk & Resume Forge page states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
    currentSearchParams = new URLSearchParams();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("Overview renders Signal Summary Strip and worst-case long titles cleanly", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_ADMIN;
      if (path === "/api/v1/monitoring/overview") return WORST_CASE_OVERVIEW;
      if (path.startsWith("/api/v1/monitoring/runs")) return WORST_CASE_MONITORING_RUNS;
      if (path.startsWith("/api/v1/jobs")) {
        return { items: WORST_CASE_JOBS, total: WORST_CASE_JOBS.length, limit: 8, offset: 0 };
      }
      return {};
    });
    mockedForge.health.mockResolvedValue(WORST_CASE_FORGE_HEALTH);
    mockedForge.listRuns.mockResolvedValue(WORST_CASE_RUNS);
    mockedForge.listProfiles.mockResolvedValue([WORST_CASE_PROFILE]);

    render(<OverviewPage />);

    const titles = await screen.findAllByText(WORST_CASE_JOBS[0].title);
    expect(titles.length).toBeGreaterThan(0);
    expect(screen.getByText("Top matched jobs")).toBeInTheDocument();
  });

  it("Overview renders an explicit error banner when monitoring fetch fails", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_ADMIN;
      throw new ApiError(503, "Backend unreachable");
    });
    mockedForge.health.mockResolvedValue(WORST_CASE_FORGE_HEALTH);
    mockedForge.listRuns.mockResolvedValue([]);
    mockedForge.listProfiles.mockResolvedValue([]);

    render(<OverviewPage />);

    expect(
      await screen.findByText(/Could not load monitoring overview/i)
    ).toBeInTheDocument();
  });

  it("JobsPage shows active filter chips from URL params and handles worst-case rows", async () => {
    currentSearchParams = new URLSearchParams("q=Architect&min_score=70");
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_ADMIN;
      if (path === "/api/v1/companies") return WORST_CASE_COMPANIES;
      if (path.startsWith("/api/v1/jobs")) {
        return { items: WORST_CASE_JOBS, total: WORST_CASE_JOBS.length, limit: 30, offset: 0 };
      }
      return {};
    });

    render(<JobsPage />);

    expect(await screen.findByText(/Search: "Architect"/i)).toBeInTheDocument();
    expect(screen.getByText(/Score >= 70%/i)).toBeInTheDocument();
    expect(screen.getByText(WORST_CASE_JOBS[0].title)).toBeInTheDocument();
    expect(screen.getAllByText("Unscored").length).toBeGreaterThanOrEqual(2);
  });

  it("CompaniesPage opens Add Company Drawer and ErrorDetailButton modal", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_ADMIN;
      if (path === "/api/v1/companies") return WORST_CASE_COMPANIES;
      return {};
    });

    render(<CompaniesPage />);

    expect(await screen.findByText(WORST_CASE_COMPANIES[0].name)).toBeInTheDocument();
    expect(screen.getByRole("tablist", { name: "Company status filter" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Add company/i }));
    expect(screen.getByRole("dialog", { name: "Add company source" })).toBeInTheDocument();
    await user.keyboard("{Escape}");

    await user.click(screen.getByRole("button", { name: /HTTP 502 Bad Gateway/i }));
    expect(screen.getByRole("dialog", { name: /Last error/i })).toBeInTheDocument();
  });

  it("TailorHistoryPage guards run deletion behind ConfirmDialog", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_ADMIN;
      if (path.startsWith("/api/v1/jobs")) {
        return { items: WORST_CASE_JOBS, total: WORST_CASE_JOBS.length };
      }
      return {};
    });
    mockedForge.listRunsWithSummary.mockResolvedValue({
      runs: WORST_CASE_RUNS,
      summary: WORST_CASE_RUN_SUMMARY,
    });
    mockedForge.deleteRun.mockResolvedValue({ deleted: "run_ultra_long_id_01" });

    render(<TailorHistoryPage />);

    const deleteButton = await screen.findByRole("button", {
      name: /Delete run run_ultra_long_id_01/i,
    });
    await user.click(deleteButton);

    // Must NOT delete immediately; must show ConfirmDialog first
    expect(mockedForge.deleteRun).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: /Delete tailoring run/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete run" }));
    await waitFor(() => {
      expect(mockedForge.deleteRun).toHaveBeenCalledWith("run_ultra_long_id_01");
    });
  });

  it("ThinkingTracePage stops elapsed timer once run is completed", async () => {
    vi.useFakeTimers();
    mockedApiFetch.mockResolvedValue(MOCK_ADMIN);
    mockedForge.getRunProgress.mockResolvedValue(WORST_CASE_RUN_PROGRESS_COMPLETED);

    render(<ThinkingTracePage />);

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByText(/Tailoring complete/i)).toBeInTheDocument();
    expect(screen.getByText("0s")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(5000);
    });

    // Timer must stay frozen at 0s after completion!
    expect(screen.getByText("0s")).toBeInTheDocument();
  });

  it("CompaniesPage renders read-only view and hides admin nav for standard users", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") {
        return { ...MOCK_ADMIN, id: 2, username: "jane", role: "user" };
      }
      if (path === "/api/v1/companies") return WORST_CASE_COMPANIES;
      return {};
    });

    render(<CompaniesPage />);

    expect(await screen.findByText(WORST_CASE_COMPANIES[0].name)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Add company/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Monitoring" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
  });

  it("RegisterPage validates password match and submits to /api/v1/auth/register", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockResolvedValue({
      id: 3,
      username: "newuser",
      email: "new@example.com",
      role: "user",
      is_active: true,
    });

    render(<RegisterPage />);

    await user.type(screen.getByLabelText(/^Username/i), "newuser");
    await user.type(screen.getByLabelText(/^Email/i), "new@example.com");
    await user.type(screen.getByLabelText(/^Password$/i), "Password123!");
    await user.type(screen.getByLabelText(/Confirm password/i), "Password123!");
    await user.click(screen.getByRole("button", { name: /Create account/i }));

    await waitFor(() => {
      expect(mockedApiFetch).toHaveBeenCalledWith(
        "/api/v1/auth/register",
        expect.objectContaining({ method: "POST" })
      );
    });
  });

  it("ResumeProfilePage opens Import resume in a Dialog popup and hides inline form", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockResolvedValue(MOCK_ADMIN);
    mockedForge.listProfiles.mockResolvedValue([WORST_CASE_PROFILE]);
    mockedForge.health.mockResolvedValue(WORST_CASE_FORGE_HEALTH);
    mockedForge.importProfile.mockResolvedValue(WORST_CASE_PROFILE);

    render(<ResumeProfilePage />);

    expect(await screen.findByText(/Basics, contact & matching targets/i)).toBeInTheDocument();
    // Inline import form must NOT be rendered on the page by default
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Candidate name \(optional\)/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Import resume/i }));
    const dialog = screen.getByRole("dialog", { name: "Import resume" });
    expect(dialog).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Or paste resume text \/ JSON/i), "Jane Doe\nSoftware Engineer");
    await user.click(screen.getByRole("button", { name: /Import & activate profile/i }));

    await waitFor(() => {
      expect(mockedForge.importProfile).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("dialog", { name: "Import resume" })).not.toBeInTheDocument();
    });
  });

  it("AppShell renders mobile bottom navbar and opens bottom sheet navigation menu", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockResolvedValue(MOCK_ADMIN);
    mockedForge.listProfiles.mockResolvedValue([WORST_CASE_PROFILE]);
    mockedForge.health.mockResolvedValue(WORST_CASE_FORGE_HEALTH);

    render(<ResumeProfilePage />);

    const bottomNav = await screen.findByRole("navigation", { name: "Mobile bottom navigation" });
    expect(bottomNav).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "More navigation options" }));
    const sheet = screen.getByRole("dialog", { name: "Navigation menu" });
    expect(sheet).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Mobile navigation" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Navigation menu" })).not.toBeInTheDocument();
  });
});
