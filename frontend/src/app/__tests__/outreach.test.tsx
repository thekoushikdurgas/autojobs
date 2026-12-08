import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GmailAccountsCard } from "@/components/outreach/GmailAccountsCard";
import CampaignDetailPage from "@/app/outreach/campaigns/[id]/page";
import FollowupsAnalyticsPage from "@/app/outreach/followups/page";
import OutreachOverviewPage from "@/app/outreach/page";
import PeoplePage from "@/app/outreach/people/page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  usePathname: () => "/outreach",
  useParams: () => ({ id: "7" }),
  useSearchParams: () => new URLSearchParams(),
}));

const mockedApiFetch = vi.fn();

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    apiFetch: (...args: unknown[]) => mockedApiFetch(...args),
  };
});

const MOCK_USER = {
  id: 1,
  username: "koushik",
  email: "koushik@example.com",
  full_name: "Koushik",
  role: "user",
  is_active: true,
  last_login_at: "2026-12-09T10:00:00Z",
  created_at: "2026-12-01T10:00:00Z",
};

const MOCK_CAMPAIGN = {
  id: 7,
  owner_id: 1,
  name: "Nvidia 30d Referrals",
  campaign_type: "job_referral",
  objective: "",
  description: null,
  status: "active",
  sending_mode: "manual_approval",
  sender_email_account_id: 1,
  resume_profile_id: 1,
  attach_tailored_pdf: true,
  timezone: "Asia/Kolkata",
  minimum_match_score: 65,
  max_job_age_days: 30,
  weekly_interval_days: 7,
  campaign_lifetime_days: 30,
  recipient_cooldown_days: 30,
  location_scope: "eligible_only",
  target_all_matching_companies: false,
  followup_policy_json: { enabled: true },
  started_at: "2026-12-09T10:00:00Z",
  expires_at: "2027-01-08T10:00:00Z",
  completed_at: null,
  last_discovery_at: "2026-12-09T10:00:00Z",
  next_discovery_at: "2026-12-16T10:00:00Z",
  auto_send_authorized: false,
  auto_send_authorized_at: null,
  auto_send_revoked_at: null,
  auto_send_daily_limit: 25,
  company_ids: [10],
  company_names: ["Nvidia"],
  recipient_count: 1,
  pending_approval_count: 1,
  sent_count: 0,
  replied_count: 0,
  created_at: "2026-12-09T10:00:00Z",
  updated_at: "2026-12-09T10:00:00Z",
};

describe("Outreach UI workflows", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("OutreachOverviewPage renders KPIs, Gmail guidance banner, and campaign rows", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/overview") {
        return {
          active_email_accounts: 0,
          active_campaigns: 1,
          pending_approvals: 2,
          pending_review_contacts: 3,
          verified_contacts: 4,
          sent_messages: 5,
          replies_received: 1,
          due_followups: 2,
          referrals_recorded: 1,
          ambiguous_email_links: 0,
          recent_audit: [
            {
              id: 1,
              campaign_id: 7,
              event_type: "campaign.created",
              summary: "Created Nvidia referral sprint",
              created_at: "2026-12-09T10:00:00Z",
            },
          ],
        };
      }
      if (path.startsWith("/api/v1/outreach/campaigns")) return [MOCK_CAMPAIGN];
      if (path === "/api/v1/email/accounts") return [];
      return {};
    });

    render(<OutreachOverviewPage />);

    expect(await screen.findByText("Nvidia 30d Referrals")).toBeInTheDocument();
    expect(screen.getByText(/No Gmail account connected yet/i)).toBeInTheDocument();
    expect(screen.getByText("Created Nvidia referral sprint")).toBeInTheDocument();
  });

  it("GmailAccountsCard masks app password with toggle and connects via API", async () => {
    const user = userEvent.setup();
    const accounts: unknown[] = [];

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/email/accounts" && (!init || !init.method || init.method === "GET")) {
        return accounts;
      }
      if (path === "/api/v1/email/accounts" && init?.method === "POST") {
        const created = {
          id: 9,
          owner_id: 1,
          provider: "gmail_app_password",
          email_address: "koushik@gmail.com",
          display_name: "Koushik",
          imap_host: "imap.gmail.com",
          imap_port: 993,
          smtp_host: "smtp.gmail.com",
          smtp_port: 465,
          use_tls: true,
          sync_window_days: 90,
          daily_send_limit: 50,
          status: "active",
          last_sync_at: null,
          last_error: null,
          created_at: "2026-12-09T10:00:00Z",
          updated_at: "2026-12-09T10:00:00Z",
        };
        accounts.push(created);
        return { account: created, discovered_folders: ["INBOX", "[Gmail]/Sent Mail"] };
      }
      return {};
    });

    render(<GmailAccountsCard />);

    const passInput = await screen.findByLabelText("16-character Google App Password");
    expect(passInput).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("button", { name: "Show app password" }));
    expect(passInput).toHaveAttribute("type", "text");

    await user.type(screen.getByLabelText("Gmail address"), "koushik@gmail.com");
    await user.type(passInput, "abcd efgh ijkl mnop");
    await user.click(screen.getByRole("button", { name: /Verify & Connect Gmail/i }));

    expect(await screen.findByText(/Connected koushik@gmail.com/i)).toBeInTheDocument();
  });

  it("PeoplePage switches to Pending Review tab and promotes IMAP-discovered contact", async () => {
    const user = userEvent.setup();
    let promoted = false;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path.startsWith("/api/v1/outreach/contacts/55/promote") && init?.method === "POST") {
        promoted = true;
        return {};
      }
      if (path.startsWith("/api/v1/outreach/contacts")) {
        return [
          {
            id: 55,
            owner_id: 1,
            company_id: 10,
            company_name: "Nvidia",
            full_name: "Meera Rao",
            first_name: "Meera",
            job_title: "Principal Engineer",
            department: null,
            linkedin_url: null,
            source: "imap_discovered",
            eligibility_status: promoted ? "verified" : "pending_review",
            relationship_label: "unknown",
            notes: null,
            last_contacted_at: null,
            emails: [
              {
                id: 1,
                email: "meera@nvidia.com",
                normalized_email: "meera@nvidia.com",
                is_primary: true,
                verification_status: promoted ? "verified" : "unverified",
                verified_at: null,
              },
            ],
            is_suppressed: false,
            created_at: "2026-12-09T10:00:00Z",
            updated_at: "2026-12-09T10:00:00Z",
          },
        ];
      }
      if (path === "/api/v1/outreach/suppressions") return [];
      if (path === "/api/v1/companies") return [];
      return {};
    });

    render(<PeoplePage />);

    await user.click(await screen.findByRole("button", { name: /Pending Review \(1\)/i }));
    expect(await screen.findByText("meera@nvidia.com")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Promote/i }));
    await waitFor(() => {
      expect(screen.getByText(/Contact promoted to verified/i)).toBeInTheDocument();
    });
  });

  it("CampaignDetailPage supports approving pending referral draft", async () => {
    const user = userEvent.setup();
    let approved = false;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/campaigns/7") return MOCK_CAMPAIGN;
      if (path === "/api/v1/outreach/campaigns/7/matches") return [];
      if (path === "/api/v1/outreach/campaigns/7/recipients") return [];
      if (path.startsWith("/api/v1/outreach/messages?") || path === "/api/v1/outreach/messages") {
        return [
          {
            id: 99,
            campaign_id: 7,
            recipient_id: 12,
            recipient_email: "eng@nvidia.com",
            recipient_name: "Arjun",
            company_name: "Nvidia",
            email_account_id: 1,
            email_thread_id: null,
            email_message_id: null,
            job_posting_id: 40,
            job_title_snapshot: "Staff Systems Engineer",
            sequence_step: 0,
            message_kind: "initial",
            execution_mode: "manual_approval",
            status: approved ? "approved" : "needs_approval",
            subject: "Referral inquiry: Staff Systems Engineer at Nvidia",
            body_text: "Hi Arjun, would appreciate your referral consideration.",
            body_html: null,
            fact_refs_json: ["job:40", "job_match:1:91.0%"],
            warnings_json: [],
            approved_by_id: approved ? 1 : null,
            approved_at: null,
            sent_at: null,
            error_message: null,
            attempt_count: 0,
            created_at: "2026-12-09T10:00:00Z",
          },
        ];
      }
      if (path === "/api/v1/outreach/messages/99/approve" && init?.method === "POST") {
        approved = true;
        return {};
      }
      if (path.startsWith("/api/v1/outreach/runs")) return [];
      if (path.startsWith("/api/v1/outreach/audit")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/outcomes")) return [];
      return {};
    });

    render(<CampaignDetailPage />);

    expect(
      await screen.findByText("Referral inquiry: Staff Systems Engineer at Nvidia")
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Approve$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Approved draft #99/i)).toBeInTheDocument();
    });
  });

  it("FollowupsAnalyticsPage displays reply rate analytics and evaluates due followups", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path.startsWith("/api/v1/outreach/followups/process") && init?.method === "POST") {
        return { evaluated: 1, prepared_message_ids: [101], cancelled: 0, blocked: 0 };
      }
      if (path.startsWith("/api/v1/outreach/followups")) return [];
      if (path === "/api/v1/outreach/analytics") {
        return {
          messages_by_status: { sent: 10 },
          outcomes_by_type: { referral_offered: 2, referral_submitted: 1 },
          recipients_total: 10,
          replied_total: 4,
          sent_total: 10,
          reply_rate_pct: 40,
          suppressed_total: 1,
        };
      }
      return {};
    });

    render(<FollowupsAnalyticsPage />);
    expect(await screen.findByText("40%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Evaluate Due Follow-ups/i }));
    expect(await screen.findByText(/1 prepared, 0 stopped automatically/i)).toBeInTheDocument();
  });
});
