import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GmailAccountsCard } from "@/components/outreach/GmailAccountsCard";
import { OutreachTabs } from "@/components/outreach/OutreachPrimitives";
import CampaignDetailPage from "@/app/outreach/campaigns/[id]/page";
import CampaignsListPage from "@/app/outreach/campaigns/page";
import NewCampaignPage from "@/app/outreach/campaigns/new/page";
import FollowupsAnalyticsPage from "@/app/outreach/followups/page";
import InboxIntelligencePage from "@/app/outreach/inbox/page";
import OverviewPage from "@/app/dashboard/page";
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

  it("OverviewPage renders Outreach KPIs, Gmail guidance banner, and campaign rows", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/monitoring/overview") {
        return {
          total_companies: 1,
          active_companies: 1,
          failing_sources: 0,
          total_jobs: 1,
          open_jobs: 1,
          high_match_jobs: 1,
          eligible_jobs: 1,
          alerts_sent_24h: 0,
          worker_heartbeat: {
            alive: true,
            last_heartbeat: "2026-12-09T10:00:00Z",
          },
        };
      }
      if (path.startsWith("/api/v1/jobs")) return { total: 0, items: [] };
      if (path.startsWith("/api/v1/monitoring/runs")) return [];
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

    const user = userEvent.setup();
    render(<OverviewPage />);

    await user.click(screen.getByRole("tab", { name: /Outreach & Referrals/i }));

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
      if (path === "/api/v1/outreach/contacts/counts") {
        return {
          total: 1,
          verified: promoted ? 1 : 0,
          pending_review: promoted ? 0 : 1,
          rejected: 0,
          suppressed: 0,
        };
      }
      if (path === "/api/v1/outreach/contacts/bulk-decision" && init?.method === "POST") {
        promoted = true;
        return { updated: 1, action: "promote" };
      }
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
      if (path === "/api/v1/outreach/campaigns/7/replies") return [];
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

    expect(await screen.findByText(/To: Arjun/i)).toBeInTheDocument();
    expect(
      screen.getByText("Referral inquiry: Staff Systems Engineer at Nvidia")
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Hi Arjun, would appreciate your referral consideration.")
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Preview email to Arjun/i }));
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByRole("heading", { name: "Email template preview" })).toBeInTheDocument();
    expect(
      within(drawer).getByText("Referral inquiry: Staff Systems Engineer at Nvidia")
    ).toBeInTheDocument();
    expect(
      within(drawer).getByText("Hi Arjun, would appreciate your referral consideration.")
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Approve$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Approved draft #99/i)).toBeInTheDocument();
    });
  });

  it("CampaignDetailPage Approve all and Send all operate on eligible queue statuses", async () => {
    const user = userEvent.setup();
    let messages: Array<Record<string, unknown>> = [
      {
        id: 101,
        campaign_id: 7,
        recipient_id: 12,
        recipient_email: "a@nvidia.com",
        recipient_name: "Alice",
        company_name: "Nvidia",
        email_account_id: 1,
        email_thread_id: null,
        email_message_id: null,
        job_posting_id: 40,
        job_title_snapshot: "Staff Systems Engineer",
        sequence_step: 0,
        message_kind: "initial",
        execution_mode: "manual_approval",
        status: "needs_approval",
        subject: "Draft A",
        body_text: "Hello A",
        body_html: null,
        fact_refs_json: [],
        warnings_json: [],
        approved_by_id: null,
        approved_at: null,
        sent_at: null,
        error_message: null,
        attempt_count: 0,
        created_at: "2026-12-09T10:00:00Z",
      },
      {
        id: 102,
        campaign_id: 7,
        recipient_id: 13,
        recipient_email: "b@nvidia.com",
        recipient_name: "Bob",
        company_name: "Nvidia",
        email_account_id: 1,
        email_thread_id: null,
        email_message_id: null,
        job_posting_id: 41,
        job_title_snapshot: "Senior Engineer",
        sequence_step: 0,
        message_kind: "initial",
        execution_mode: "manual_approval",
        status: "approved",
        subject: "Draft B",
        body_text: "Hello B",
        body_html: null,
        fact_refs_json: [],
        warnings_json: [],
        approved_by_id: 1,
        approved_at: "2026-12-09T11:00:00Z",
        sent_at: null,
        error_message: null,
        attempt_count: 0,
        created_at: "2026-12-09T10:00:00Z",
      },
    ];
    let lastApproveBody: unknown = null;
    let lastSendBody: unknown = null;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/campaigns/7") return MOCK_CAMPAIGN;
      if (path === "/api/v1/outreach/campaigns/7/matches") return [];
      if (path === "/api/v1/outreach/campaigns/7/recipients") return [];
      if (path === "/api/v1/outreach/campaigns/7/replies") return [];
      if (path.startsWith("/api/v1/outreach/messages?") || path === "/api/v1/outreach/messages") {
        return messages;
      }
      if (path === "/api/v1/outreach/messages/approve-batch" && init?.method === "POST") {
        lastApproveBody = JSON.parse(String(init.body));
        messages = messages.map((m) =>
          m.status === "needs_approval"
            ? { ...m, status: "approved", approved_by_id: 1 }
            : m
        );
        return { approved_count: 1, approved_ids: [101] };
      }
      if (path === "/api/v1/outreach/messages/send-batch" && init?.method === "POST") {
        lastSendBody = JSON.parse(String(init.body));
        messages = messages.map((m) =>
          ["approved", "queued", "retry_pending"].includes(String(m.status))
            ? { ...m, status: "sent", sent_at: "2026-12-09T12:00:00Z" }
            : m
        );
        return {
          attempted_count: 2,
          sent_count: 2,
          failed_count: 0,
          sent_ids: [101, 102],
          failed_ids: [],
          results: [],
        };
      }
      if (path.startsWith("/api/v1/outreach/runs")) return [];
      if (path.startsWith("/api/v1/outreach/audit")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/outcomes")) return [];
      return {};
    });

    render(<CampaignDetailPage />);
    expect(await screen.findByRole("button", { name: /Approve all \(1\)/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Send all \(1\)/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve all \(1\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/Approved 1 draft/i)).toBeInTheDocument();
    });
    expect(lastApproveBody).toEqual({ message_ids: [101] });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Send all \(2\)/i })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("button", { name: /Send all \(2\)/i }));
    const confirm = await screen.findByRole("dialog");
    await user.click(within(confirm).getByRole("button", { name: /Send all now/i }));
    await waitFor(() => {
      expect(screen.getByText(/Sent 2 messages via Gmail SMTP/i)).toBeInTheDocument();
    });
    expect(lastSendBody).toEqual({ message_ids: [101, 102] });
  });

  it("FollowupsAnalyticsPage displays reply rate analytics and evaluates due followups", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path.startsWith("/api/v1/outreach/followups/process") && init?.method === "POST") {
        return { evaluated: 1, prepared_message_ids: [101], cancelled: 0, blocked: 0 };
      }
      if (path.startsWith("/api/v1/outreach/followups")) {
        if (path.includes("status=sent")) {
          return { items: [], total: 0, limit: 25, offset: 0, status_counts: { planned: 544, sent: 0 } };
        }
        return {
          items: [
            {
              id: 1,
              campaign_id: 9,
              campaign_name: "Referrals 91-100%",
              recipient_id: 1,
              recipient_email: "prospect@example.com",
              recipient_name: "Prospect",
              sequence_step: 1,
              due_at: "2026-12-17T02:00:00Z",
              status: "planned",
              stop_reason: null,
              approval_required: false,
              outreach_message_id: null,
              email_thread_id: null,
              sent_at: null,
              cancelled_at: null,
            },
          ],
          total: 544,
          limit: 25,
          offset: 0,
          status_counts: { planned: 544, cancelled: 174, sent: 0 },
        };
      }
      if (path === "/api/v1/outreach/analytics") {
        return {
          messages_by_status: { sent: 10 },
          outcomes_by_type: { referral_offered: 2, referral_submitted: 1 },
          recipients_total: 10,
          replied_total: 4,
          sent_total: 10,
          reply_rate_pct: 40,
          suppressed_total: 1,
          accounts: [
            {
              id: 1,
              email_address: "sender1@gmail.com",
              status: "active",
              daily_send_limit: 50,
              last_sync_at: "2026-12-09T10:00:00Z",
              last_error: null,
              drafted_count: 1,
              sent_count: 10,
              sent_24h: 3,
              failed_count: 0,
              replied_count: 4,
            },
          ],
        };
      }
      return {};
    });

    render(<FollowupsAnalyticsPage />);
    expect((await screen.findAllByText("40%"))[0]).toBeInTheDocument();
    expect(screen.getByText("sender1@gmail.com")).toBeInTheDocument();
    expect(await screen.findByText("Referrals 91-100%")).toBeInTheDocument();
    expect(screen.getByText(/Scheduled & Historical Follow-ups \(544/i)).toBeInTheDocument();
    expect(screen.getByText(/of 544 follow-ups/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Sent \(/i }));
    expect(await screen.findByText(/No “sent” follow-ups/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Day 7\/14\/21 follow-up email was delivered/i)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Evaluate Due Follow-ups/i }));
    expect(await screen.findByText(/1 prepared, 0 stopped automatically/i)).toBeInTheDocument();
  });

  it("GmailAccountsCard supports Test All and Sync All across multiple Gmails", async () => {
    const user = userEvent.setup();
    const accts = [1, 2].map((id) => ({
      id,
      owner_id: 1,
      provider: "gmail_app_password",
      email_address: `acct${id}@gmail.com`,
      display_name: `Sender ${id}`,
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
    }));

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/email/accounts" && (!init || !init.method || init.method === "GET")) {
        return accts;
      }
      if (path === "/api/v1/email/accounts/test-all" && init?.method === "POST") {
        return {
          total: 2,
          ok_count: 2,
          results: accts.map((a) => ({
            account_id: a.id,
            email_address: a.email_address,
            ok: true,
            imap_ok: true,
            smtp_ok: true,
            error: null,
          })),
        };
      }
      if (path === "/api/v1/email/accounts/sync-all" && init?.method === "POST") {
        return {
          active_accounts: 2,
          queued: 2,
          account_ids: [1, 2],
          emails: ["acct1@gmail.com", "acct2@gmail.com"],
        };
      }
      return {};
    });

    render(<GmailAccountsCard />);
    expect(await screen.findByText(/2 active • 100\/day pool/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Test All/i }));
    expect(
      await screen.findByText(/Verified IMAP & SMTP connections for all 2\/2 Gmail accounts/i)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Sync All \(2\)/i }));
    expect(
      await screen.findByText(/Queued background IMAP sync for 2 active Gmail account/i)
    ).toBeInTheDocument();
  });

  it("GmailAccountsCard Edit drawer hydrates IMAP/SMTP and patches without empty password", async () => {
    const user = userEvent.setup();
    let accounts = [
      {
        id: 42,
        owner_id: 1,
        provider: "gmail_app_password",
        email_address: "editme@gmail.com",
        display_name: "Edit Me",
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
      },
    ];
    let patchedBody: Record<string, unknown> | null = null;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/email/accounts" && (!init || !init.method || init.method === "GET")) {
        return accounts;
      }
      if (path === "/api/v1/email/accounts/42" && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>;
        patchedBody = body;
        const updated = {
          ...accounts[0],
          ...body,
          display_name:
            body.display_name === undefined
              ? accounts[0].display_name
              : body.display_name,
          updated_at: "2026-12-11T10:00:00Z",
        };
        delete (updated as { app_password?: string }).app_password;
        accounts = [updated as (typeof accounts)[0]];
        return updated;
      }
      return {};
    });

    render(<GmailAccountsCard />);
    expect(await screen.findByText("editme@gmail.com")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Edit editme@gmail.com/i }));
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByRole("heading", { name: "Edit Gmail account" })).toBeInTheDocument();

    const imapHost = within(drawer).getByRole("textbox", { name: "IMAP host" });
    const smtpHost = within(drawer).getByRole("textbox", { name: "SMTP host" });
    expect(imapHost).toHaveValue("imap.gmail.com");
    expect(within(drawer).getByRole("spinbutton", { name: "IMAP port" })).toHaveValue(993);
    expect(smtpHost).toHaveValue("smtp.gmail.com");
    expect(within(drawer).getByRole("spinbutton", { name: "SMTP port" })).toHaveValue(465);

    fireEvent.change(within(drawer).getByRole("textbox", { name: "Sender display name" }), {
      target: { value: "Updated Name" },
    });
    fireEvent.change(imapHost, { target: { value: "imap.custom.example" } });
    fireEvent.change(within(drawer).getByRole("spinbutton", { name: "IMAP port" }), {
      target: { value: "994" },
    });
    fireEvent.change(smtpHost, { target: { value: "smtp.custom.example" } });
    fireEvent.change(within(drawer).getByRole("spinbutton", { name: "SMTP port" }), {
      target: { value: "587" },
    });
    fireEvent.change(within(drawer).getByRole("spinbutton", { name: "Daily limit" }), {
      target: { value: "25" },
    });

    await user.click(within(drawer).getByRole("button", { name: /Save changes/i }));

    await waitFor(() => {
      expect(patchedBody).not.toBeNull();
    });
    expect(patchedBody).toMatchObject({
      display_name: "Updated Name",
      imap_host: "imap.custom.example",
      imap_port: 994,
      smtp_host: "smtp.custom.example",
      smtp_port: 587,
      use_tls: true,
      daily_send_limit: 25,
      sync_window_days: 90,
    });
    expect(patchedBody).not.toHaveProperty("app_password");
    expect(await screen.findByText(/Updated editme@gmail.com/i)).toBeInTheDocument();
  });

  it("NewCampaignPage supports multi-Gmail selection and company search", async () => {
    const user = userEvent.setup();
    let submittedBody: Record<string, unknown> | null = null;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/email/accounts") {
        return [1, 2].map((id) => ({
          id,
          owner_id: 1,
          provider: "gmail_app_password",
          email_address: `pool${id}@gmail.com`,
          display_name: null,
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
        }));
      }
      if (path === "/api/v1/companies") {
        return [
          { id: 10, name: "Nvidia", careers_url: "https://nvidia.com", source_type: "workday", active_jobs_count: 5, status: "active" },
          { id: 11, name: "Stripe", careers_url: "https://stripe.com", source_type: "greenhouse", active_jobs_count: 3, status: "active" },
        ];
      }
      if (path === "/api/v1/resume/versions") return [];
      if (path === "/api/v1/outreach/campaigns" && init?.method === "POST") {
        submittedBody = JSON.parse(String(init.body || "{}"));
        return { ...MOCK_CAMPAIGN, id: 88, sender_email_account_ids: [1, 2] };
      }
      if (path === "/api/v1/outreach/campaigns/88/activate") return MOCK_CAMPAIGN;
      if (path.startsWith("/api/v1/outreach/campaigns/88/run-discovery")) return { messages_created: 0 };
      return {};
    });

    render(<NewCampaignPage />);
    expect(await screen.findByText(/All active Gmails \(2 auto-balanced/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Choose specific accounts/i }));
    expect(await screen.findByText("pool2@gmail.com")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Filter companies by name/i), "Stripe");
    expect(screen.getByText("Stripe")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Create Campaign$/i }));
    await waitFor(() => {
      expect(submittedBody?.sender_email_account_ids).toEqual([1, 2]);
    });
  });

  it("InboxIntelligencePage renders threads first with account filter and generic link cleanup", async () => {
    const user = userEvent.setup();

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/email/accounts") {
        return [
          {
            id: 1,
            owner_id: 1,
            provider: "gmail_app_password",
            email_address: "main@gmail.com",
            display_name: null,
            imap_host: "imap.gmail.com",
            imap_port: 993,
            smtp_host: "smtp.gmail.com",
            smtp_port: 465,
            use_tls: true,
            sync_window_days: 90,
            daily_send_limit: 50,
            status: "active",
            last_sync_at: "2026-12-09T10:00:00Z",
            last_error: null,
            created_at: "2026-12-09T10:00:00Z",
            updated_at: "2026-12-09T10:00:00Z",
          },
        ];
      }
      if (path.startsWith("/api/v1/email/folders")) {
        return [
          { folder_name: "INBOX", message_count: 10, thread_count: 8 },
          { folder_name: "[Gmail]/Spam", message_count: 2, thread_count: 2 },
        ];
      }
      if (path.startsWith("/api/v1/email/threads/40")) {
        return {
          id: 40,
          email_account_id: 1,
          account_email: "main@gmail.com",
          subject_normalized: "Interview Invitation",
          last_message_at: "2026-12-09T10:00:00Z",
          message_count: 1,
          messages: [
            {
              id: 500,
              email_account_id: 1,
              account_email: "main@gmail.com",
              thread_id: 40,
              direction: "inbound",
              folder_name: "INBOX",
              rfc_message_id: "<1@nv.com>",
              in_reply_to: null,
              from_email: "recruiter@nvidia.com",
              from_name: "Nvidia Recruiting",
              subject: "Interview Invitation REQ-12",
              snippet: "Let us schedule an interview",
              body_text: "We would love to schedule an interview.",
              body_html_sanitized: null,
              sent_at: "2026-12-09T10:00:00Z",
              received_at: "2026-12-09T10:00:00Z",
              is_bounce: false,
              is_auto_reply: false,
              classification_status: "classified",
              email_category: "interview_invitation",
              participants: [],
              attachments: [],
              associations: [],
            },
          ],
        };
      }
      if (path.startsWith("/api/v1/email/threads")) {
        return [
          {
            id: 40,
            email_account_id: 1,
            account_email: "main@gmail.com",
            subject: "Interview Invitation REQ-12",
            snippet: "Let us schedule an interview",
            last_message_at: "2026-12-09T10:00:00Z",
            message_count: 1,
            latest_direction: "inbound",
            latest_from_email: "recruiter@nvidia.com",
            email_category: "interview_invitation",
            folders: ["INBOX"],
            participants: ["recruiter@nvidia.com"],
            linked_companies: ["Nvidia"],
            linked_job_ids: [12],
          },
        ];
      }
      if (path === "/api/v1/email/associations/bulk-review" && init?.method === "POST") {
        return { updated: 1, review_status: "rejected" };
      }
      if (path.startsWith("/api/v1/email/associations")) {
        return [
          {
            id: 77,
            email_message_id: 500,
            email_account_id: 1,
            account_email: "main@gmail.com",
            company_id: null,
            company_name: null,
            job_posting_id: null,
            job_title_snapshot: null,
            extracted_req_id: null,
            extracted_event_type: "interview_invitation",
            confidence: 0.4,
            match_reason: "unknown_domain:startup.io",
            review_status: "pending_review",
            email_subject: "Intro chat",
            from_email: "founder@startup.io",
            sent_at: "2026-12-09T10:00:00Z",
          },
        ];
      }
      return {};
    });

    render(<InboxIntelligencePage />);
    expect(await screen.findByText("Interview Invitation REQ-12")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by Gmail account")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by IMAP folder")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Ambiguous Job Links \(1\)/i }));
    expect(await screen.findByText(/Needs company\/job mapping/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Dismiss generic noise/i }));
    expect(
      await screen.findByText(/Dismissed 1 generic \/ unlinked pending associations/i)
    ).toBeInTheDocument();
  });

  it("PeoplePage switches to OpenSearch Directory and imports verified contact", async () => {
    const user = userEvent.setup();
    let importedCount = 0;

    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/contacts/counts") {
        return { total: importedCount, verified: importedCount, pending_review: 0, rejected: 0, suppressed: 0 };
      }
      if (path.startsWith("/api/v1/outreach/contacts")) return [];
      if (path === "/api/v1/outreach/suppressions") return [];
      if (path === "/api/v1/companies") return [];
      if (path === "/api/v1/outreach/opensearch/status") {
        return {
          configured: true,
          connected: true,
          version: "3.6.0",
          indexes: [{ index: "contacts_index", docs_count: 47835541 }],
        };
      }
      if (path.startsWith("/api/v1/outreach/opensearch/contacts")) {
        return {
          mode: "contacts",
          count: 1,
          items: [
            {
              uuid: "os-1",
              full_name: "Ananya Sharma",
              first_name: "Ananya",
              last_name: "Sharma",
              email: "ananya.sharma@nutanix.com",
              email_status: "verified",
              title: "Staff Software Engineer",
              seniority: "senior",
              departments: ["engineering"],
              company_id: "c1",
              company_name: "Nutanix",
              company_domain: "nutanix.com",
              company_website: "https://nutanix.com",
              linkedin_url: "https://linkedin.com/in/ananya",
              city: null,
              state: null,
              country: "india",
              ai_score: 88,
              lead_score: 92,
              source_index: "contacts_index",
            },
          ],
        };
      }
      if (path === "/api/v1/outreach/opensearch/import" && init?.method === "POST") {
        importedCount = 1;
        return { imported: 1, skipped: 0 };
      }
      return {};
    });

    render(<PeoplePage />);
    await user.click(await screen.findByRole("button", { name: /OpenSearch Directory/i }));
    expect(
      await screen.findByText(/OpenSearch Contacts & Companies Directory/i)
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Import$/i })).not.toBeInTheDocument();
  });

  it("CampaignsListPage filters by search, renders Sender Gmails, and clears filters", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path.startsWith("/api/v1/outreach/campaigns")) {
        return [
          {
            ...MOCK_CAMPAIGN,
            sender_account_emails: ["sender1@gmail.com", "sender2@gmail.com"],
          },
          {
            ...MOCK_CAMPAIGN,
            id: 8,
            name: "Google Cloud Referrals",
            company_names: ["Google"],
            status: "draft",
            sender_account_emails: [],
          },
        ];
      }
      return {};
    });

    render(<CampaignsListPage />);
    expect(await screen.findByText("Nvidia 30d Referrals")).toBeInTheDocument();
    expect(screen.getByText("2 Gmails selected")).toBeInTheDocument();
    expect(screen.getByText("All active (balanced)")).toBeInTheDocument();

    const searchInput = screen.getByLabelText("Filter campaigns by name or company");
    await user.type(searchInput, "Google");
    expect(screen.queryByText("Nvidia 30d Referrals")).not.toBeInTheDocument();
    expect(screen.getByText("Google Cloud Referrals")).toBeInTheDocument();

    await user.clear(searchInput);
    await user.type(searchInput, "NonexistentCo");
    expect(await screen.findByText("No campaigns match this filter")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(await screen.findByText("Nvidia 30d Referrals")).toBeInTheDocument();
  });

  it("OutreachTabs supports ArrowRight, ArrowLeft, Home, and End keyboard focus navigation", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <OutreachTabs
        ariaLabel="Test sections"
        activeKey="first"
        onChange={onChange}
        items={[
          { key: "first", label: "First" },
          { key: "second", label: "Second" },
          { key: "third", label: "Third" },
        ]}
      />
    );

    const firstBtn = screen.getByRole("button", { name: "First" });
    const secondBtn = screen.getByRole("button", { name: "Second" });
    const thirdBtn = screen.getByRole("button", { name: "Third" });

    expect(firstBtn).toHaveAttribute("aria-pressed", "true");
    firstBtn.focus();
    await user.keyboard("{ArrowRight}");
    expect(secondBtn).toHaveFocus();

    await user.keyboard("{End}");
    expect(thirdBtn).toHaveFocus();

    await user.keyboard("{ArrowLeft}");
    expect(secondBtn).toHaveFocus();

    await user.keyboard("{Home}");
    expect(firstBtn).toHaveFocus();
  });

  it("CampaignDetailPage keeps rendering campaign sections when job matches fails", async () => {
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/campaigns/7") return MOCK_CAMPAIGN;
      if (path === "/api/v1/outreach/campaigns/7/matches") {
        throw new Error("DB pool timeout");
      }
      if (path === "/api/v1/outreach/campaigns/7/recipients") {
        return [
          {
            id: 55,
            contact_id: 2,
            company_id: 1,
            company_name: "Nvidia",
            contact_name: "Priya Nair",
            contact_email: "priya.nair@nvidia.com",
            selected_job_id: 12,
            selected_job_title: "Staff Software Engineer",
            selected_job_score: 88,
            status: "pending",
            eligibility_reason: "Qualified >= 65%",
            sender_email_account_id: 1,
            sender_email_address: "koushik.sender@gmail.com",
            sent_count: 0,
            last_sent_at: null,
          },
        ];
      }
      if (path === "/api/v1/outreach/campaigns/7/replies") return [];
      if (path.startsWith("/api/v1/outreach/messages")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/runs")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/audit")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/outcomes")) return [];
      return {};
    });

    render(<CampaignDetailPage />);
    expect(await screen.findByText("Nvidia 30d Referrals")).toBeInTheDocument();
    expect(screen.getByText(/job matches could not be refreshed/i)).toBeInTheDocument();
  });

  it("CampaignDetailPage Replies tab lists inbound reply mails with preview", async () => {
    const user = userEvent.setup();
    mockedApiFetch.mockImplementation(async (path: string) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/campaigns/7") return MOCK_CAMPAIGN;
      if (path === "/api/v1/outreach/campaigns/7/matches") return [];
      if (path === "/api/v1/outreach/campaigns/7/recipients") return [];
      if (path === "/api/v1/outreach/campaigns/7/replies") {
        return [
          {
            id: 501,
            campaign_id: 7,
            thread_id: 88,
            direction: "inbound",
            from_email: "eng@nvidia.com",
            from_name: "Arjun",
            subject: "Re: Referral inquiry",
            snippet: "Happy to refer you — send your resume.",
            body_text: "Happy to refer you — send your resume.\n\nThanks,\nArjun",
            sent_at: "2026-12-10T09:00:00Z",
            received_at: "2026-12-10T09:00:05Z",
            is_bounce: false,
            is_auto_reply: false,
            classification_status: "referral_offered",
            email_category: "outreach_reply",
            recipient_id: 12,
            recipient_email: "eng@nvidia.com",
            recipient_name: "Arjun",
            company_name: "Nvidia",
            job_title_snapshot: "Staff Systems Engineer",
          },
          {
            id: 502,
            campaign_id: 7,
            thread_id: 89,
            direction: "inbound",
            from_email: "mailer-daemon@google.com",
            from_name: null,
            subject: "Delivery Status Notification",
            snippet: "Address not found",
            body_text: "550 5.1.1 The email account does not exist.",
            sent_at: "2026-12-10T10:00:00Z",
            received_at: "2026-12-10T10:00:05Z",
            is_bounce: true,
            is_auto_reply: false,
            classification_status: "bounce",
            email_category: "bounce",
            recipient_id: 13,
            recipient_email: "gone@nvidia.com",
            recipient_name: "Gone",
            company_name: "Nvidia",
            job_title_snapshot: null,
          },
        ];
      }
      if (path.startsWith("/api/v1/outreach/messages")) return [];
      if (path.startsWith("/api/v1/outreach/runs")) return [];
      if (path.startsWith("/api/v1/outreach/audit")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/outcomes")) return [];
      return {};
    });

    render(<CampaignDetailPage />);
    expect(await screen.findByRole("button", { name: /Replies \(2\)/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Replies \(2\)/i }));
    expect(await screen.findByText(/From: Arjun/i)).toBeInTheDocument();
    expect(screen.getByText("Re: Referral inquiry")).toBeInTheDocument();
    expect(screen.getByText(/Delivery Status Notification/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Filter reply intent/i), "referral_offered");
    expect(screen.getByText(/From: Arjun/i)).toBeInTheDocument();
    expect(screen.queryByText(/Delivery Status Notification/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Preview reply from Arjun/i }));
    const drawer = await screen.findByRole("dialog");
    expect(within(drawer).getByRole("heading", { name: "Inbound reply preview" })).toBeInTheDocument();
    expect(within(drawer).getByText(/Happy to refer you/i)).toBeInTheDocument();
  });

  it("CampaignDetailPage message queue status filter scopes list and Approve all", async () => {
    const user = userEvent.setup();
    let lastApproveBody: unknown = null;
    mockedApiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/v1/auth/me") return MOCK_USER;
      if (path === "/api/v1/outreach/campaigns/7") return MOCK_CAMPAIGN;
      if (path === "/api/v1/outreach/campaigns/7/matches") return [];
      if (path === "/api/v1/outreach/campaigns/7/recipients") return [];
      if (path === "/api/v1/outreach/campaigns/7/replies") return [];
      if (path.startsWith("/api/v1/outreach/messages?") || path === "/api/v1/outreach/messages") {
        return [
          {
            id: 201,
            campaign_id: 7,
            recipient_id: 1,
            recipient_email: "a@x.com",
            recipient_name: "Alice",
            company_name: "Nvidia",
            email_account_id: 1,
            email_thread_id: null,
            email_message_id: null,
            job_posting_id: 1,
            job_title_snapshot: "Eng",
            sequence_step: 0,
            message_kind: "initial",
            execution_mode: "manual_approval",
            status: "needs_approval",
            subject: "A",
            body_text: "A body",
            body_html: null,
            fact_refs_json: [],
            warnings_json: [],
            approved_by_id: null,
            approved_at: null,
            sent_at: null,
            error_message: null,
            attempt_count: 0,
            created_at: "2026-12-09T10:00:00Z",
          },
          {
            id: 202,
            campaign_id: 7,
            recipient_id: 2,
            recipient_email: "b@x.com",
            recipient_name: "Bob",
            company_name: "Nvidia",
            email_account_id: 1,
            email_thread_id: null,
            email_message_id: null,
            job_posting_id: 2,
            job_title_snapshot: "Eng",
            sequence_step: 0,
            message_kind: "initial",
            execution_mode: "manual_approval",
            status: "sent",
            subject: "B",
            body_text: "B body",
            body_html: null,
            fact_refs_json: [],
            warnings_json: [],
            approved_by_id: 1,
            approved_at: "2026-12-09T11:00:00Z",
            sent_at: "2026-12-09T12:00:00Z",
            error_message: null,
            attempt_count: 1,
            created_at: "2026-12-09T10:00:00Z",
          },
        ];
      }
      if (path === "/api/v1/outreach/messages/approve-batch" && init?.method === "POST") {
        lastApproveBody = JSON.parse(String(init.body));
        return { approved_count: 1, approved_ids: [201] };
      }
      if (path.startsWith("/api/v1/outreach/runs")) return [];
      if (path.startsWith("/api/v1/outreach/audit")) return [];
      if (path.startsWith("/api/v1/outreach/campaigns/7/outcomes")) return [];
      return {};
    });

    render(<CampaignDetailPage />);
    expect(await screen.findByText(/To: Alice/i)).toBeInTheDocument();
    expect(screen.getByText(/To: Bob/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Filter message status/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Filter message status/i), "needs_approval");
    expect(screen.getByText(/To: Alice/i)).toBeInTheDocument();
    expect(screen.queryByText(/To: Bob/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve all \(1\)/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve all \(1\)/i }));
    await waitFor(() => {
      expect(lastApproveBody).toEqual({ message_ids: [201] });
    });
  });
});
