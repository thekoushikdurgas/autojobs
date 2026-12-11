import { apiFetch } from "@/lib/api";
import type {
  CompanyDomain,
  ContactTimelineResponse,
  EmailAccount,
  EmailFolderSummary,
  EmailJobAssociation,
  EmailMessageItem,
  EmailThreadDetail,
  EmailThreadSummary,
  OpenSearchCompanyHit,
  OpenSearchContactHit,
  OpenSearchStatus,
  CampaignReply,
  OutreachAnalytics,
  OutreachAuditLog,
  OutreachCampaign,
  OutreachCampaignRun,
  OutreachContact,
  OutreachContactCounts,
  OutreachFollowupList,
  OutreachMessage,
  OutreachOutcome,
  OutreachOverview,
  OutreachRecipient,
  OutreachSuppression,
  ReferralCampaignJobMatch,
} from "@/lib/outreach-types";

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const mailApi = {
  listAccounts: () => apiFetch<EmailAccount[]>("/api/v1/email/accounts"),
  connectAccount: (body: {
    email_address: string;
    app_password: string;
    display_name?: string | null;
    sync_window_days?: number;
    daily_send_limit?: number;
    verify_connection?: boolean;
  }) =>
    apiFetch<{ account: EmailAccount; discovered_folders: string[] }>(
      "/api/v1/email/accounts",
      { method: "POST", body: JSON.stringify(body) }
    ),
  testAccount: (id: number) =>
    apiFetch<{
      ok: boolean;
      imap_ok: boolean;
      smtp_ok: boolean;
      folders: string[];
      error: string | null;
    }>(`/api/v1/email/accounts/${id}/test`, { method: "POST" }),
  testAllAccounts: () =>
    apiFetch<{
      total: number;
      ok_count: number;
      results: Array<{
        account_id: number;
        email_address: string;
        ok: boolean;
        imap_ok: boolean;
        smtp_ok: boolean;
        error: string | null;
      }>;
    }>("/api/v1/email/accounts/test-all", { method: "POST" }),
  syncAllAccounts: () =>
    apiFetch<{
      active_accounts: number;
      queued: number;
      account_ids: number[];
      emails: string[];
    }>("/api/v1/email/accounts/sync-all", { method: "POST" }),
  patchAccount: (
    id: number,
    body: {
      display_name?: string | null;
      sync_window_days?: number;
      daily_send_limit?: number;
      status?: "active" | "paused";
      app_password?: string;
      imap_host?: string;
      imap_port?: number;
      smtp_host?: string;
      smtp_port?: number;
      use_tls?: boolean;
    }
  ) =>
    apiFetch<EmailAccount>(`/api/v1/email/accounts/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteAccount: (id: number) =>
    apiFetch<{ deleted: boolean; id: number }>(`/api/v1/email/accounts/${id}`, {
      method: "DELETE",
    }),
  syncAccount: (id: number, maxMessagesPerFolder = 200) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/email/accounts/${id}/sync?max_messages_per_folder=${maxMessagesPerFolder}`,
      { method: "POST" }
    ),
  listFolders: (params?: { account_id?: number }) =>
    apiFetch<EmailFolderSummary[]>(`/api/v1/email/folders${qs(params || {})}`),
  listThreads: (params?: {
    account_id?: number;
    folder_name?: string;
    category?: string;
    q?: string;
    limit?: number;
    offset?: number;
  }) => apiFetch<EmailThreadSummary[]>(`/api/v1/email/threads${qs(params || {})}`),
  getThread: (id: number) => apiFetch<EmailThreadDetail>(`/api/v1/email/threads/${id}`),
  listMessages: (params?: {
    account_id?: number;
    folder_name?: string;
    direction?: string;
    category?: string;
    q?: string;
    limit?: number;
  }) => apiFetch<EmailMessageItem[]>(`/api/v1/email/messages${qs(params || {})}`),
  listDomains: (params?: { company_id?: number; verification_status?: string }) =>
    apiFetch<CompanyDomain[]>(`/api/v1/email/domains${qs(params || {})}`),
  createDomain: (body: {
    company_id: number;
    domain: string;
    domain_type?: string;
    verification_status?: "verified" | "inferred" | "pending";
  }) =>
    apiFetch<CompanyDomain>("/api/v1/email/domains", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteDomain: (id: number) =>
    apiFetch<{ deleted: boolean }>(`/api/v1/email/domains/${id}`, { method: "DELETE" }),
  seedDomains: () =>
    apiFetch<{ added: number }>("/api/v1/email/domains/seed", { method: "POST" }),
  listAssociations: (params?: {
    review_status?: string;
    account_id?: number;
    company_id?: number;
    job_posting_id?: number;
    limit?: number;
  }) => apiFetch<EmailJobAssociation[]>(`/api/v1/email/associations${qs(params || {})}`),
  reviewAssociation: (id: number, action: "verify" | "reject", job_posting_id?: number | null) =>
    apiFetch<EmailJobAssociation>(`/api/v1/email/associations/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ action, job_posting_id: job_posting_id ?? null }),
    }),
  bulkReviewAssociations: (body: {
    action: "verify" | "reject";
    association_ids?: number[];
    dismiss_generic?: boolean;
  }) =>
    apiFetch<{ updated: number; review_status: string }>(
      "/api/v1/email/associations/bulk-review",
      { method: "POST", body: JSON.stringify(body) }
    ),
};

export const outreachApi = {
  overview: () => apiFetch<OutreachOverview>("/api/v1/outreach/overview"),
  analytics: (opts?: { refresh?: boolean }) =>
    apiFetch<OutreachAnalytics>("/api/v1/outreach/analytics", {
      ...(opts?.refresh ? { cache: "reload" as RequestCache } : {}),
    }),
  contactCounts: () => apiFetch<OutreachContactCounts>("/api/v1/outreach/contacts/counts"),
  listContacts: (params?: {
    company_id?: number;
    eligibility_status?: string;
    source?: string;
    q?: string;
    limit?: number;
    offset?: number;
  }) => apiFetch<OutreachContact[]>(`/api/v1/outreach/contacts${qs(params || {})}`),
  createContact: (body: {
    email: string;
    full_name?: string;
    company_id?: number | null;
    job_title?: string;
    department?: string;
    linkedin_url?: string;
    relationship_label?: string;
    notes?: string;
  }) =>
    apiFetch<OutreachContact>("/api/v1/outreach/contacts", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  importContactsFile: (file: File, defaultCompanyId?: number | null) => {
    const fd = new FormData();
    fd.append("file", file);
    if (defaultCompanyId) {
      fd.append("default_company_id", String(defaultCompanyId));
    }
    return apiFetch<{
      total_rows: number;
      imported_count: number;
      updated_count: number;
      invalid_count: number;
      invalid_rows: Array<{ row: number; email?: string; reason: string }>;
    }>("/api/v1/outreach/contacts/import", { method: "POST", body: fd });
  },
  bulkImportContacts: (body: {
    default_company_id?: number | null;
    contacts: Array<{
      email: string;
      full_name?: string;
      company_id?: number | null;
      company_name?: string;
      job_title?: string;
      department?: string;
      notes?: string;
    }>;
  }) =>
    apiFetch<{
      total_rows: number;
      imported_count: number;
      updated_count: number;
      invalid_count: number;
    }>("/api/v1/outreach/contacts/bulk", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  promoteContact: (id: number, company_id?: number | null) =>
    apiFetch<OutreachContact>(`/api/v1/outreach/contacts/${id}/promote`, {
      method: "POST",
      body: JSON.stringify({ company_id: company_id ?? null }),
    }),
  rejectContact: (id: number) =>
    apiFetch<OutreachContact>(`/api/v1/outreach/contacts/${id}/reject`, {
      method: "POST",
    }),
  bulkDecideContacts: (body: {
    contact_ids: number[];
    action: "promote" | "reject";
    company_id?: number | null;
  }) =>
    apiFetch<{ updated: number; action: string }>(
      "/api/v1/outreach/contacts/bulk-decision",
      { method: "POST", body: JSON.stringify(body) }
    ),
  getContactTimeline: (id: number) =>
    apiFetch<ContactTimelineResponse>(`/api/v1/outreach/contacts/${id}/timeline`),
  listSuppressions: () => apiFetch<OutreachSuppression[]>("/api/v1/outreach/suppressions"),
  addSuppression: (body: { email: string; reason: string; notes?: string }) =>
    apiFetch<OutreachSuppression>("/api/v1/outreach/suppressions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteSuppression: (id: number) =>
    apiFetch<{ deleted: boolean }>(`/api/v1/outreach/suppressions/${id}`, {
      method: "DELETE",
    }),
  listCampaigns: (params?: { status?: string; campaign_type?: string }) =>
    apiFetch<OutreachCampaign[]>(`/api/v1/outreach/campaigns${qs(params || {})}`),
  getCampaign: (id: number) => apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}`),
  createCampaign: (body: Record<string, unknown>) =>
    apiFetch<OutreachCampaign>("/api/v1/outreach/campaigns", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  patchCampaign: (id: number, body: Record<string, unknown>) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  activateCampaign: (id: number) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/activate`, { method: "POST" }),
  pauseCampaign: (id: number) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/pause`, { method: "POST" }),
  resumeCampaign: (id: number) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/resume`, { method: "POST" }),
  cancelCampaign: (id: number) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/cancel`, { method: "POST" }),
  deleteCampaign: (id: number) =>
    apiFetch<{ deleted: boolean; id: number }>(`/api/v1/outreach/campaigns/${id}`, {
      method: "DELETE",
    }),
  authorizeAutoSend: (id: number, body?: { daily_limit?: number; reason?: string }) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/authorize-auto`, {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  revokeAutoSend: (id: number) =>
    apiFetch<OutreachCampaign>(`/api/v1/outreach/campaigns/${id}/revoke-auto`, {
      method: "POST",
    }),
  runDiscovery: (id: number, force = true, useLlm = false) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/outreach/campaigns/${id}/run-discovery?force=${force}&use_llm=${useLlm}`,
      { method: "POST" }
    ),
  generateMessages: (id: number, body?: { contact_ids?: number[]; use_llm?: boolean; force?: boolean }) =>
    apiFetch<Record<string, unknown>>(`/api/v1/outreach/campaigns/${id}/messages/generate`, {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  listCampaignMatches: (id: number) =>
    apiFetch<ReferralCampaignJobMatch[]>(`/api/v1/outreach/campaigns/${id}/matches`),
  excludeCampaignMatch: (campaignId: number, matchId: number) =>
    apiFetch<{ excluded: boolean }>(
      `/api/v1/outreach/campaigns/${campaignId}/matches/${matchId}/exclude`,
      { method: "POST" }
    ),
  listCampaignRecipients: (id: number) =>
    apiFetch<OutreachRecipient[]>(`/api/v1/outreach/campaigns/${id}/recipients`),
  listCampaignReplies: (id: number, params?: { limit?: number; offset?: number }) =>
    apiFetch<CampaignReply[]>(
      `/api/v1/outreach/campaigns/${id}/replies${qs(params || {})}`
    ),
  listMessages: (params?: { campaign_id?: number; status?: string }) =>
    apiFetch<OutreachMessage[]>(`/api/v1/outreach/messages${qs(params || {})}`),
  editMessage: (id: number, body: { subject?: string; body_text?: string }) =>
    apiFetch<OutreachMessage>(`/api/v1/outreach/messages/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  approveMessage: (id: number, reason = "") =>
    apiFetch<OutreachMessage>(`/api/v1/outreach/messages/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  approveBatch: (messageIds?: number[]) =>
    apiFetch<{ approved_count: number; approved_ids: number[] }>(
      "/api/v1/outreach/messages/approve-batch",
      { method: "POST", body: JSON.stringify({ message_ids: messageIds ?? null }) }
    ),
  rejectMessage: (id: number, reason = "") =>
    apiFetch<OutreachMessage>(`/api/v1/outreach/messages/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  sendMessage: (id: number) =>
    apiFetch<Record<string, unknown>>(`/api/v1/outreach/messages/${id}/send`, {
      method: "POST",
    }),
  sendBatch: (messageIds?: number[]) =>
    apiFetch<{
      attempted_count: number;
      sent_count: number;
      failed_count: number;
      sent_ids: number[];
      failed_ids: number[];
      results: Record<string, unknown>[];
    }>("/api/v1/outreach/messages/send-batch", {
      method: "POST",
      body: JSON.stringify({ message_ids: messageIds ?? null }),
    }),
  listFollowups: (
    params?: {
      campaign_id?: number;
      status?: string;
      limit?: number;
      offset?: number;
    },
    opts?: { refresh?: boolean }
  ) =>
    apiFetch<OutreachFollowupList>(`/api/v1/outreach/followups${qs(params || {})}`, {
      ...(opts?.refresh ? { cache: "reload" as RequestCache } : {}),
    }),
  processFollowups: (campaignId?: number) =>
    apiFetch<Record<string, unknown>>(
      `/api/v1/outreach/followups/process${qs({ campaign_id: campaignId })}`,
      { method: "POST" }
    ),
  cancelFollowup: (id: number) =>
    apiFetch<{ cancelled: number }>(`/api/v1/outreach/followups/${id}/cancel`, {
      method: "POST",
    }),
  listOutcomes: (campaignId: number) =>
    apiFetch<OutreachOutcome[]>(`/api/v1/outreach/campaigns/${campaignId}/outcomes`),
  createOutcome: (campaignId: number, body: Record<string, unknown>) =>
    apiFetch<OutreachOutcome>(`/api/v1/outreach/campaigns/${campaignId}/outcomes`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listRuns: (campaignId?: number) =>
    apiFetch<OutreachCampaignRun[]>(`/api/v1/outreach/runs${qs({ campaign_id: campaignId })}`),
  listAudit: (campaignId?: number) =>
    apiFetch<OutreachAuditLog[]>(`/api/v1/outreach/audit${qs({ campaign_id: campaignId })}`),
  opensearchStatus: () =>
    apiFetch<OpenSearchStatus>("/api/v1/outreach/opensearch/status"),
  searchOpenSearchContacts: (params?: {
    mode?: "contacts" | "priority";
    q?: string;
    company_name?: string;
    company_domain?: string;
    title?: string;
    verified_only?: boolean;
    limit?: number;
    offset?: number;
  }) =>
    apiFetch<{ items: OpenSearchContactHit[]; count: number; mode: string }>(
      `/api/v1/outreach/opensearch/contacts${qs(params || {})}`
    ),
  searchOpenSearchCompanies: (params?: {
    q?: string;
    domain?: string;
    index_name?: string;
    limit?: number;
    offset?: number;
  }) =>
    apiFetch<{ items: OpenSearchCompanyHit[]; count: number; index_name: string }>(
      `/api/v1/outreach/opensearch/companies${qs(params || {})}`
    ),
  importOpenSearchContacts: (body: {
    items: Array<Record<string, unknown>>;
    target_company_id?: number | null;
    eligibility_status?: "verified" | "pending_review";
  }) =>
    apiFetch<{ imported: number; skipped: number }>(
      "/api/v1/outreach/opensearch/import",
      { method: "POST", body: JSON.stringify(body) }
    ),
  getOpenSearchCompanyCounts: (params?: {
    q?: string;
    verified_only?: boolean;
    limit?: number;
    offset?: number;
  }) =>
    apiFetch<{
      total_companies: number;
      items: Array<{
        company_id: number;
        company_name: string;
        domain: string | null;
        opensearch_contacts_count: number;
      }>;
    }>(`/api/v1/outreach/opensearch/company-counts${qs(params || {})}`),
  syncOpenSearchCompanyContacts: (body: {
    company_ids?: number[] | null;
    include_all_companies?: boolean;
    max_per_company?: number;
    verified_email_only?: boolean;
  }) =>
    apiFetch<{ companies_checked: number; imported: number; skipped: number }>(
      "/api/v1/outreach/opensearch/sync-company-contacts",
      { method: "POST", body: JSON.stringify(body) }
    ),
  searchOpenSearchTemplates: (params?: { q?: string; limit?: number }) =>
    apiFetch<{ count: number; items: import("./outreach-types").OpenSearchTemplateHit[] }>(
      `/api/v1/outreach/opensearch/templates${qs(params || {})}`
    ),
  searchOpenSearchSequences: (params?: { q?: string; limit?: number }) =>
    apiFetch<{ count: number; items: import("./outreach-types").OpenSearchSequenceHit[] }>(
      `/api/v1/outreach/opensearch/sequences${qs(params || {})}`
    ),
  getOpenSearchSequenceDetail: (sequenceId: string) =>
    apiFetch<import("./outreach-types").OpenSearchSequenceDetail>(
      `/api/v1/outreach/opensearch/sequences/${encodeURIComponent(sequenceId)}`
    ),
};
