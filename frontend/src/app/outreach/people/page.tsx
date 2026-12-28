"use client";

import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Ban, Check, Database, RefreshCw, Search, Trash2, Upload, UserPlus, X } from "lucide-react";
import { IndeterminateCheckbox, Pagination, SortableTh } from "@/components/ui/DataTable";
import { OutreachTabs } from "@/components/outreach/OutreachPrimitives";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  TableSkeleton,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import { computeSelectionState, sortRows, toggleSort, type SortState } from "@/lib/table";
import type {
  ContactTimelineResponse,
  OpenSearchCompanyHit,
  OpenSearchContactHit,
  OpenSearchStatus,
  OutreachContact,
  OutreachContactCounts,
  OutreachSuppression,
} from "@/lib/outreach-types";
import type { Company } from "@/lib/types";

function domainFromEmail(email: string): string | null {
  const idx = email.indexOf("@");
  return idx >= 0 && idx < email.length - 1 ? email.slice(idx + 1) : null;
}

function initialsOf(name: string): string {
  const parts = name.trim().split(/[\s._-]+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export default function PeoplePage() {
  const [contacts, setContacts] = useState<OutreachContact[]>([]);
  const [counts, setCounts] = useState<OutreachContactCounts | null>(null);
  const [suppressions, setSuppressions] = useState<OutreachSuppression[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [tab, setTab] = useState<"verified" | "pending_review" | "import" | "opensearch" | "suppressed">("verified");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [contactsPage, setContactsPage] = useState(0);
  const [contactsPageSize, setContactsPageSize] = useState(25);
  const [contactsSort, setContactsSort] = useState<SortState<"name" | "email" | "company" | "source"> | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [selectAllBusy, setSelectAllBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);

  const [osStatus, setOsStatus] = useState<OpenSearchStatus | null>(null);
  const [osMode, setOsMode] = useState<"contacts" | "priority" | "companies">("contacts");
  const [osQuery, setOsQuery] = useState("");
  const [osCompany, setOsCompany] = useState("");
  const [osVerifiedOnly, setOsVerifiedOnly] = useState(true);
  const [osContacts, setOsContacts] = useState<OpenSearchContactHit[]>([]);
  const [osCompanies, setOsCompanies] = useState<OpenSearchCompanyHit[]>([]);
  const [osTotalCount, setOsTotalCount] = useState(0);
  const [osPage, setOsPage] = useState(0);
  const [osPageSize, setOsPageSize] = useState(25);
  const [osCompSort, setOsCompSort] = useState<SortState<"name" | "domain" | "industries" | "employees"> | null>(null);
  const [osCompanyCountSort, setOsCompanyCountSort] = useState<SortState<"company_name" | "domain" | "opensearch_contacts_count"> | null>(null);
  const [osSelectedCompanyIds, setOsSelectedCompanyIds] = useState<number[]>([]);
  const [osSelected, setOsSelected] = useState<string[]>([]);
  const [osLoading, setOsLoading] = useState(false);
  const [osSyncCompanyId, setOsSyncCompanyId] = useState<string>("");
  const [osCompanyCounts, setOsCompanyCounts] = useState<
    Array<{
      company_id: number;
      company_name: string;
      domain: string | null;
      opensearch_contacts_count: number;
    }>
  >([]);
  const [osCompanyTotal, setOsCompanyTotal] = useState(0);
  const [osCompanyPage, setOsCompanyPage] = useState(0);
  const [osCompanyLoading, setOsCompanyLoading] = useState(false);

  const [supPage, setSupPage] = useState(0);
  const [supPageSize, setSupPageSize] = useState(25);
  const [supSort, setSupSort] = useState<SortState<"email" | "reason" | "notes"> | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [companyId, setCompanyId] = useState<string>("");
  const [bulkText, setBulkText] = useState("");

  const [supEmail, setSupEmail] = useState("");
  const [supReason, setSupReason] = useState("do_not_contact");

  const [timeline, setTimeline] = useState<ContactTimelineResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const timelineDialogRef = useRef<HTMLDialogElement | null>(null);
  const timelineTitleId = useId();
  const tableTitleId = useId();

  const loadSeq = useRef(0);

  const loadCounts = useCallback(async () => {
    try {
      const cnt = await outreachApi.contactCounts();
      if (cnt && typeof cnt.total === "number") {
        setCounts(cnt);
        try {
          window.sessionStorage.setItem("autojobs_people_counts_v1", JSON.stringify(cnt));
        } catch {
          /* ignore storage errors */
        }
      }
    } catch {
      /* banner handled by list load when needed */
    }
  }, []);

  const loadSuppressions = useCallback(async () => {
    try {
      const rows = await outreachApi.listSuppressions();
      setSuppressions(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load suppressions.",
      });
    }
  }, []);

  const loadCompanies = useCallback(async () => {
    if (companies.length > 0) return;
    try {
      const cached = window.sessionStorage.getItem("autojobs_companies_swr_v1");
      if (cached) {
        const parsed = JSON.parse(cached) as Company[];
        if (Array.isArray(parsed) && parsed.length) {
          setCompanies(parsed);
        }
      }
    } catch {
      /* ignore */
    }
    try {
      const list = await apiFetch<Company[]>("/api/v1/companies");
      setCompanies(Array.isArray(list) ? list : []);
      try {
        window.sessionStorage.setItem("autojobs_companies_swr_v1", JSON.stringify(list));
      } catch {
        /* ignore */
      }
    } catch {
      /* import/OS tabs show empty company selects */
    }
  }, [companies.length]);

  const load = useCallback(async () => {
    if (tab !== "verified" && tab !== "pending_review") {
      setLoading(false);
      return;
    }
    const seq = ++loadSeq.current;
    setLoading(true);
    const eligibilityParam = tab === "pending_review" ? "pending_review" : "verified";
    try {
      const rows = await outreachApi.listContacts({
        eligibility_status: eligibilityParam,
        q: debouncedSearch || undefined,
        limit: contactsPageSize,
        offset: contactsPage * contactsPageSize,
      });
      if (seq !== loadSeq.current) return;
      setContacts(Array.isArray(rows) ? rows : []);
      setSelectedIds([]);
    } catch (err) {
      if (seq !== loadSeq.current) return;
      setContacts([]);
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "contacts",
      });
    } finally {
      if (seq === loadSeq.current) setLoading(false);
    }
  }, [contactsPage, contactsPageSize, debouncedSearch, tab]);

  async function handleBulkDecision(action: "promote" | "reject") {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    setBanner(null);
    try {
      let totalUpdated = 0;
      const chunkSize = 200;
      for (let i = 0; i < selectedIds.length; i += chunkSize) {
        const res = await outreachApi.bulkDecideContacts({
          contact_ids: selectedIds.slice(i, i + chunkSize),
          action,
        });
        totalUpdated += res.updated;
      }
      setSelectedIds([]);
      setBanner({
        tone: "ok",
        text: `${action === "promote" ? "Promoted" : "Rejected"} ${totalUpdated} selected contact(s).`,
      });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Bulk update failed.",
      });
    } finally {
      setBulkBusy(false);
    }
  }

  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem("autojobs_people_counts_v1");
      if (raw) {
        const parsed = JSON.parse(raw) as OutreachContactCounts;
        if (parsed && typeof parsed.total === "number") setCounts(parsed);
      }
    } catch {
      /* ignore storage errors */
    }
    void loadCounts();
  }, [loadCounts]);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search), 300);
    return () => clearTimeout(t);
  }, [search]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (tab === "suppressed") void loadSuppressions();
    if (tab === "import" || tab === "opensearch") void loadCompanies();
  }, [tab, loadSuppressions, loadCompanies]);

  useEffect(() => {
    const dialog = timelineDialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const outside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dialog.close();
    };
    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  async function openTimeline(contactId: number) {
    try {
      setTimeline(await outreachApi.getContactTimeline(contactId));
      timelineDialogRef.current?.showModal();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Could not load timeline." });
    }
  }

  async function handleAddContact(e: FormEvent) {
    e.preventDefault();
    try {
      await outreachApi.createContact({
        email: email.trim(),
        full_name: fullName.trim() || undefined,
        job_title: jobTitle.trim() || undefined,
        company_id: companyId ? Number(companyId) : null,
      });
      setEmail("");
      setFullName("");
      setJobTitle("");
      setBanner({ tone: "ok", text: "Added verified contact." });
      await load();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to add contact." });
    }
  }

  async function handleBulkPaste(e: FormEvent) {
    e.preventDefault();
    const lines = bulkText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    if (!lines.length) return;
    const parsed = lines.map((line) => {
      const [em, nm, role, comp] = line.split(",").map((s) => s.trim());
      return { email: em, full_name: nm, job_title: role, company_name: comp };
    });
    try {
      const res = await outreachApi.bulkImportContacts({
        default_company_id: companyId ? Number(companyId) : null,
        contacts: parsed,
      });
      setBulkText("");
      setBanner({
        tone: "ok",
        text: `Imported ${res.imported_count} and updated ${res.updated_count} verified contacts.`,
      });
      setTab("verified");
      await load();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Bulk import failed." });
    }
  }

  async function runOpenSearchQuery(
    overrideMode?: "contacts" | "priority" | "companies",
    overrideCompany?: string,
    overridePage?: number,
    overridePageSize?: number
  ) {
    const activeMode = overrideMode || osMode;
    const activeCompany = overrideCompany !== undefined ? overrideCompany : osCompany;
    const targetPage = overridePage !== undefined ? overridePage : osPage;
    const targetLimit = overridePageSize !== undefined ? overridePageSize : osPageSize;
    setOsLoading(true);
    setOsSelected([]);
    try {
      const [st, data, ccRes] = await Promise.all([
        osStatus ? Promise.resolve(osStatus) : outreachApi.opensearchStatus().catch(() => null),
        activeMode === "companies"
          ? outreachApi.searchOpenSearchCompanies({
            q: osQuery.trim() || activeCompany.trim() || undefined,
            limit: targetLimit,
            offset: targetPage * targetLimit,
          })
          : outreachApi.searchOpenSearchContacts({
            mode: activeMode,
            q: osQuery.trim() || undefined,
            company_name: activeCompany.trim() || undefined,
            verified_only: osVerifiedOnly,
            limit: targetLimit,
            offset: targetPage * targetLimit,
          }),
        outreachApi
          .getOpenSearchCompanyCounts({
            q: activeCompany.trim() || undefined,
            verified_only: osVerifiedOnly,
            limit: 25,
            offset: osCompanyPage * 25,
          })
          .catch(() => null),
      ]);
      if (ccRes) {
        setOsCompanyCounts(Array.isArray(ccRes.items) ? ccRes.items : []);
        setOsCompanyTotal(ccRes.total_companies || 0);
      }
      if (st) setOsStatus(st);
      if (activeMode === "companies") {
        const payload = data as { items?: OpenSearchCompanyHit[]; count?: number };
        const items = Array.isArray(payload?.items) ? payload.items : [];
        setOsCompanies(items);
        setOsTotalCount(typeof payload?.count === "number" ? payload.count : items.length);
      } else {
        const payload = data as { items?: OpenSearchContactHit[]; count?: number };
        const items = Array.isArray(payload?.items) ? payload.items : [];
        setOsContacts(items);
        setOsTotalCount(typeof payload?.count === "number" ? payload.count : items.length);
      }
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "OpenSearch query failed.",
      });
    } finally {
      setOsLoading(false);
    }
  }

  async function handleImportOpenSearch(itemsToImport: OpenSearchContactHit[]) {
    if (!itemsToImport.length) return;
    setOsLoading(true);
    setBanner(null);
    try {
      const res = await outreachApi.importOpenSearchContacts({
        items: itemsToImport.map((h) => ({
          uuid: h.uuid,
          email: h.email,
          full_name: h.full_name,
          title: h.title,
          linkedin_url: h.linkedin_url,
          company_name: h.company_name,
          company_domain: h.company_domain,
          source_index: h.source_index,
        })),
        eligibility_status: "verified",
      });
      setBanner({
        tone: "ok",
        text: `Imported ${res.imported} OpenSearch contact(s) into Verified Contacts (${res.skipped} skipped without email).`,
      });
      setOsSelected([]);
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to import OpenSearch contacts.",
      });
    } finally {
      setOsLoading(false);
    }
  }

  async function handleSyncTrackedFromOpenSearch() {
    setOsLoading(true);
    setBanner(null);
    try {
      const res = await outreachApi.syncOpenSearchCompanyContacts({
        company_ids:
          osSyncCompanyId && osSyncCompanyId !== "__all__"
            ? [Number(osSyncCompanyId)]
            : null,
        include_all_companies: osSyncCompanyId === "__all__",
        max_per_company: 15,
        verified_email_only: true,
      });
      setBanner({
        tone: "ok",
        text: `Synced OpenSearch across ${res.companies_checked} company(s): ${res.imported} verified contacts imported.`,
      });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to sync tracked companies from OpenSearch.",
      });
    } finally {
      setOsLoading(false);
    }
  }

  const verifiedList = contacts.filter((c) => c.eligibility_status === "verified");
  const pendingList = contacts.filter((c) => c.eligibility_status === "pending_review");
  const activeRows = tab === "pending_review" ? pendingList : verifiedList;
  const verifiedTotal =
    typeof counts?.verified === "number" ? counts.verified : verifiedList.length;
  const pendingTotal =
    typeof counts?.pending_review === "number" ? counts.pending_review : pendingList.length;
  const suppressedTotal =
    typeof counts?.suppressed === "number" ? counts.suppressed : suppressions.length;
  const filteredSuppressions = search.trim()
    ? suppressions.filter(
      (s) =>
        s.normalized_email.toLowerCase().includes(search.trim().toLowerCase()) ||
        (s.reason || "").toLowerCase().includes(search.trim().toLowerCase())
    )
    : suppressions;

  const sortedActiveRows = sortRows(activeRows, contactsSort, {
    name: (c) => c.full_name || c.emails[0]?.normalized_email || "",
    email: (c) => c.emails[0]?.normalized_email || "",
    company: (c) => c.company_name || domainFromEmail(c.emails[0]?.normalized_email || "") || "",
    source: (c) => `${c.source} ${c.relationship_label}`,
  });

  const contactsTotalCount = search.trim()
    ? activeRows.length === contactsPageSize
      ? (contactsPage + 2) * contactsPageSize
      : contactsPage * contactsPageSize + activeRows.length
    : tab === "pending_review"
      ? Math.max(pendingTotal, contactsPage * contactsPageSize + activeRows.length)
      : Math.max(verifiedTotal, contactsPage * contactsPageSize + activeRows.length);
  const contactsTotalPages = Math.max(1, Math.ceil(contactsTotalCount / contactsPageSize));

  const contactSelection = computeSelectionState(
    sortedActiveRows.map((r) => r.id),
    new Set(selectedIds)
  );

  return (
    <AppShell
      title="Contacts & Eligibility"
      subtitle="Verified employees, IMAP Pending Review queue, OpenSearch 47.8M directory, CSV import, and DNC registry"
      actions={
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => {
            void loadCounts();
            void load();
            if (tab === "suppressed") void loadSuppressions();
            if (tab === "import" || tab === "opensearch") void loadCompanies();
          }}
          disabled={loading}
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          Refresh
        </Button>
      }
    >
      {banner && <StatusBanner tone={banner.tone} className="mb-5">{banner.text}</StatusBanner>}

      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 mb-5">
        <OutreachTabs
          ariaLabel="Contacts workspace views"
          activeKey={tab}
          onChange={(k) => {
            setTab(k);
            setContactsPage(0);
            setSupPage(0);
            if (k === "opensearch" && !osStatus && !osLoading) {
              void runOpenSearchQuery();
            }
          }}
          items={[
            { key: "verified", label: `Verified (${verifiedTotal})` },
            { key: "pending_review", label: `Pending Review (${pendingTotal})` },
            { key: "import", label: "Add / Import CSV" },
            { key: "opensearch", label: "OpenSearch Directory" },
            { key: "suppressed", label: `Suppressed / DNC (${suppressedTotal})` },
          ]}
        />

        {tab !== "import" && tab !== "opensearch" && (
          <div role="search">
            <Input
              type="search"
              aria-label="Search contacts"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setContactsPage(0);
                setSupPage(0);
              }}
              placeholder={
                tab === "suppressed"
                  ? "Filter suppressed emails…"
                  : "Filter name, email, or title…"
              }
              className="w-64 h-9 text-xs"
            />
          </div>
        )}
      </div>

      {(tab === "verified" || tab === "pending_review") && (
        <Card className="overflow-hidden">
          <CardHeader
            title={
              <span id={tableTitleId}>
                {tab === "pending_review"
                  ? "IMAP-Discovered Pending Review Queue"
                  : "Verified Referral Contacts"}
              </span>
            }
            description={
              tab === "pending_review"
                ? "Contacts discovered from Gmail headers never enter referral campaigns until explicitly confirmed."
                : "Eligible employees ready for active referral & outreach campaigns."
            }
            action={
              activeRows.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={bulkBusy || selectAllBusy}
                    onClick={async () => {
                      const totalForTab =
                        tab === "pending_review" ? pendingTotal : verifiedTotal;
                      if (selectedIds.length >= totalForTab && totalForTab > 0) {
                        setSelectedIds([]);
                        return;
                      }
                      setSelectAllBusy(true);
                      try {
                        const eligibilityParam =
                          tab === "pending_review" ? "pending_review" : "verified";
                        const allIds: number[] = [];
                        const pageLimit = 500;
                        for (let offset = 0; ; offset += pageLimit) {
                          const batch = await outreachApi.listContacts({
                            eligibility_status: eligibilityParam,
                            q: search || undefined,
                            limit: pageLimit,
                            offset,
                          });
                          if (!Array.isArray(batch) || batch.length === 0) break;
                          allIds.push(...batch.map((row) => row.id));
                          if (batch.length < pageLimit) break;
                        }
                        setSelectedIds(allIds);
                      } catch (e) {
                        setBanner({
                          tone: "danger",
                          text:
                            e instanceof ApiError
                              ? e.message
                              : "Failed to select all contacts",
                        });
                      } finally {
                        setSelectAllBusy(false);
                      }
                    }}
                  >
                    {selectAllBusy
                      ? "Selecting…"
                      : selectedIds.length >=
                        (tab === "pending_review" ? pendingTotal : verifiedTotal) &&
                        (tab === "pending_review" ? pendingTotal : verifiedTotal) > 0
                        ? "Clear selection"
                        : `Select all (${tab === "pending_review" ? pendingTotal : verifiedTotal})`}
                  </Button>
                  {selectedIds.length > 0 && (
                    <>
                      <span className="text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                        {selectedIds.length} selected
                      </span>
                      {tab === "pending_review" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          disabled={bulkBusy}
                          onClick={() => void handleBulkDecision("promote")}
                        >
                          <Check className="w-3.5 h-3.5" aria-hidden="true" />
                          Promote selected
                        </Button>
                      )}
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={bulkBusy}
                        onClick={() => void handleBulkDecision("reject")}
                      >
                        <X className="w-3.5 h-3.5" aria-hidden="true" />
                        Reject selected
                      </Button>
                    </>
                  )}
                </div>
              )
            }
          />
          {loading && activeRows.length === 0 ? (
            <div className="responsive-table-wrap">
              <table className="w-full">
                <tbody>
                  <TableSkeleton rows={5} cols={6} />
                </tbody>
              </table>
            </div>
          ) : activeRows.length === 0 ? (
            <EmptyState
              title={tab === "pending_review" ? "No pending IMAP contacts" : "No verified contacts yet"}
              description={
                tab === "pending_review"
                  ? "Sync Gmail to automatically surface corporate emails for confirmation."
                  : "Add contacts manually, import a CSV, or pull verified employees from OpenSearch Directory."
              }
            />
          ) : (
            <>
              <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <th scope="col" className="w-9 min-w-[36px] max-w-[36px] px-3 py-3">
                        <IndeterminateCheckbox
                          ariaLabel="Select all visible contacts"
                          checked={contactSelection.allSelected}
                          indeterminate={contactSelection.someSelected}
                          onChange={() =>
                            setSelectedIds(
                              contactSelection.allSelected ? [] : sortedActiveRows.map((r) => r.id)
                            )
                          }
                        />
                      </th>
                      <SortableTh
                        label="Contact"
                        direction={contactsSort?.key === "name" ? contactsSort.direction : null}
                        onSort={() => setContactsSort((s) => toggleSort(s, "name"))}
                      />
                      <SortableTh
                        label="Email"
                        direction={contactsSort?.key === "email" ? contactsSort.direction : null}
                        onSort={() => setContactsSort((s) => toggleSort(s, "email"))}
                      />
                      <SortableTh
                        label="Company"
                        direction={contactsSort?.key === "company" ? contactsSort.direction : null}
                        onSort={() => setContactsSort((s) => toggleSort(s, "company"))}
                      />
                      <SortableTh
                        label="Source / Label"
                        direction={contactsSort?.key === "source" ? contactsSort.direction : null}
                        onSort={() => setContactsSort((s) => toggleSort(s, "source"))}
                      />
                      <th scope="col" className="px-3 py-3 font-semibold text-right whitespace-nowrap">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {sortedActiveRows.map((c) => {
                      const primaryEmail = c.emails[0]?.normalized_email || "";
                      const hasDistinctName = Boolean(
                        c.full_name &&
                        c.full_name.trim().toLowerCase() !== primaryEmail.toLowerCase()
                      );
                      const displayName =
                        (hasDistinctName ? c.full_name : primaryEmail.split("@")[0]) ||
                        primaryEmail ||
                        "Unnamed";
                      const emailDomain = domainFromEmail(primaryEmail);
                      const isSelected = selectedIds.includes(c.id);
                      return (
                        <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                          <td className="px-2.5 py-2.5 w-9 min-w-[36px] max-w-[36px]">
                            <input
                              type="checkbox"
                              aria-label={`Select ${displayName}`}
                              checked={isSelected}
                              onChange={(e) =>
                                setSelectedIds((prev) =>
                                  e.target.checked
                                    ? [...prev, c.id]
                                    : prev.filter((id) => id !== c.id)
                                )
                              }
                              className="accent-[var(--signal)]"
                            />
                          </td>
                          <td className="px-2.5 py-2.5 max-w-[180px]">
                            <div className="flex items-center gap-2 min-w-0">
                              <span
                                aria-hidden="true"
                                className="w-7 h-7 rounded-full bg-[var(--signal-soft)] text-[var(--signal)] text-[11px] font-semibold flex items-center justify-center shrink-0"
                              >
                                {initialsOf(displayName)}
                              </span>
                              <div className="min-w-0">
                                <button
                                  type="button"
                                  onClick={() => void openTimeline(c.id)}
                                  className="font-medium text-[var(--ink)] hover:text-[var(--signal)] text-left truncate block max-w-[140px]"
                                >
                                  {displayName}
                                </button>
                                {c.job_title && (
                                  <div className="text-xs text-[var(--ink-muted)] truncate max-w-[140px]">
                                    {c.job_title}
                                  </div>
                                )}
                              </div>
                            </div>
                          </td>
                          <td className="px-2.5 py-2.5 font-mono text-xs text-[var(--ink-secondary)] max-w-[180px]">
                            <span className="block truncate" title={primaryEmail || "—"}>
                              {primaryEmail || "—"}
                            </span>
                            {c.is_suppressed && (
                              <span className="mt-0.5 inline-block px-1.5 py-0.5 rounded bg-[var(--status-danger-bg)] text-[var(--status-danger)] text-[10px]">
                                Suppressed
                              </span>
                            )}
                          </td>
                          <td className="px-2.5 py-2.5 text-xs max-w-[120px] truncate">
                            {c.company_name || (
                              <span className="px-1.5 py-0.5 rounded bg-[var(--surface-subtle)] text-[var(--ink-muted)] font-mono text-[11px]">
                                {emailDomain ? `${emailDomain} (unlinked)` : "—"}
                              </span>
                            )}
                          </td>
                          <td className="px-2.5 py-2.5 text-xs">
                            <StatusPill
                              status={c.eligibility_status === "verified" ? "active" : "pending"}
                              label={`${c.source} / ${c.relationship_label}`}
                            />
                          </td>
                          <td className="px-2.5 py-2.5 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1.5">
                              {c.eligibility_status === "pending_review" && (
                                <>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="primary"
                                    onClick={async () => {
                                      await outreachApi.promoteContact(c.id);
                                      setBanner({
                                        tone: "ok",
                                        text: "Contact promoted to verified.",
                                      });
                                      await load();
                                    }}
                                  >
                                    <Check className="w-3.5 h-3.5" aria-hidden="true" />
                                    Promote
                                  </Button>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    aria-label={`Reject ${displayName}`}
                                    onClick={async () => {
                                      await outreachApi.rejectContact(c.id);
                                      await load();
                                    }}
                                  >
                                    <X className="w-3.5 h-3.5" aria-hidden="true" />
                                  </Button>
                                </>
                              )}
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                onClick={() => void openTimeline(c.id)}
                              >
                                Timeline
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={contactsPage}
                totalPages={contactsTotalPages}
                pageSize={contactsPageSize}
                onPageSizeChange={(next) => {
                  setContactsPageSize(next);
                  setContactsPage(0);
                }}
                onPageChange={setContactsPage}
                summary={`Showing ${contactsPage * contactsPageSize + 1}–${contactsPage * contactsPageSize + sortedActiveRows.length
                  }${search.trim()
                    ? ""
                    : ` of ${tab === "pending_review" ? pendingTotal : verifiedTotal}`
                  } contacts`}
                className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
              />
            </>
          )}
        </Card>
      )}

      {tab === "import" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader title="Add Single Verified Contact" />
            <form onSubmit={handleAddContact} className="p-5 space-y-4 mwg-field">
              <div>
                <FieldLabel htmlFor="add-email">Work email</FieldLabel>
                <Input id="add-email" name="email" type="email" required autoCorrect="off" autoCapitalize="none" spellCheck={false} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="engineer@company.com…" />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <FieldLabel htmlFor="add-name">Full name</FieldLabel>
                  <Input id="add-name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
                </div>
                <div>
                  <FieldLabel htmlFor="add-role">Job title</FieldLabel>
                  <Input id="add-role" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} />
                </div>
              </div>
              <div>
                <FieldLabel htmlFor="add-comp">Company</FieldLabel>
                <Select id="add-comp" value={companyId} onChange={(e) => setCompanyId(e.target.value)}>
                  <option value="">Select company (optional)</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </Select>
              </div>
              <Button type="submit" variant="primary">
                <UserPlus className="w-4 h-4" aria-hidden="true" />
                Save Verified Contact
              </Button>
            </form>
          </Card>

          <Card>
            <CardHeader title="Bulk Import CSV / Paste" description="Supports email,full_name,job_title,company format" />
            <div className="p-5 space-y-4">
              <div>
                <label className={`${buttonClasses("secondary", "sm")} cursor-pointer`}>
                  <Upload className="w-3.5 h-3.5" aria-hidden="true" />
                  Upload CSV or JSON file
                  <input
                    type="file"
                    accept=".csv,.json,text/csv,application/json"
                    className="sr-only"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      try {
                        const res = await outreachApi.importContactsFile(file, companyId ? Number(companyId) : null);
                        setBanner({ tone: "ok", text: `Imported ${res.imported_count}, updated ${res.updated_count}, skipped ${res.invalid_count}.` });
                        await load();
                      } catch (err) {
                        setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "CSV upload failed." });
                      }
                    }}
                  />
                </label>
              </div>

              <form onSubmit={handleBulkPaste} className="space-y-3 border-t border-[var(--border)] pt-4">
                <FieldLabel htmlFor="bulk-paste">Or paste CSV lines</FieldLabel>
                <Textarea
                  id="bulk-paste"
                  rows={5}
                  value={bulkText}
                  onChange={(e) => setBulkText(e.target.value)}
                  placeholder={"alice@nvidia.com,Alice Chen,Staff SWE,Nvidia\nbob@nvidia.com,Bob Rao,EM,Nvidia"}
                  className="font-mono text-xs"
                />
                <Button type="submit" variant="primary">Import pasted rows</Button>
              </form>
            </div>
          </Card>
        </div>
      )}

      {tab === "opensearch" && (
        <Card className="overflow-hidden">
          <CardHeader
            title="OpenSearch Contacts & Companies Directory"
            description={
              osStatus?.connected
                ? `Connected OpenSearch v${osStatus.version || "3.x"} — query online indexes directly and selectively import verified contacts`
                : "Query your online OpenSearch indexes and import verified corporate contacts directly into Outreach"
            }
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  aria-label="Select tracked company to auto-pull contacts"
                  value={osSyncCompanyId}
                  onChange={(e) => setOsSyncCompanyId(e.target.value)}
                  className="w-52 h-9 text-xs"
                >
                  <option value="">Top ≥65% job companies</option>
                  <option value="__all__">All companies ({companies.length})</option>
                  {companies.map((c) => (
                    <option key={c.id} value={String(c.id)}>
                      {c.name}
                    </option>
                  ))}
                </Select>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  disabled={osLoading}
                  onClick={() => void handleSyncTrackedFromOpenSearch()}
                >
                  <Database className="w-3.5 h-3.5" aria-hidden="true" />
                  Auto-Pull Verified Contacts
                </Button>
              </div>
            }
          />

          <div className="px-5 py-4 border-b border-[var(--border)] bg-[var(--surface-subtle)]/35 space-y-3.5">
            {osStatus?.indexes && osStatus.indexes.length > 0 && (
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                {osStatus.indexes.slice(0, 8).map((idx) => (
                  <span
                    key={idx.index}
                    className="px-2 py-0.5 rounded border border-[var(--border)] bg-[var(--surface)] font-mono text-[var(--ink-secondary)] tabular-nums"
                  >
                    {idx.index}: {idx.docs_count.toLocaleString()}
                  </span>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                setOsPage(0);
                void runOpenSearchQuery(undefined, undefined, 0);
              }}
              className="flex flex-wrap items-end gap-3"
            >
              <div>
                <FieldLabel htmlFor="os-mode">Index View</FieldLabel>
                <Select
                  id="os-mode"
                  value={osMode}
                  onChange={(e) => {
                    const next = e.target.value as "contacts" | "priority" | "companies";
                    setOsMode(next);
                    setOsPage(0);
                    void runOpenSearchQuery(next, undefined, 0);
                  }}
                  className="w-64 h-9 text-xs whitespace-nowrap"
                >
                  <option value="contacts">All Contacts (contacts_index)</option>
                  <option value="priority">Priority Contacts (priority_job_contacts)</option>
                  <option value="companies">Companies (companies_index)</option>
                </Select>
              </div>
              <div className="w-56">
                <FieldLabel htmlFor="os-query">Keyword / Title / Name</FieldLabel>
                <Input
                  id="os-query"
                  value={osQuery}
                  onChange={(e) => setOsQuery(e.target.value)}
                  placeholder="Staff Engineer, Recruiter…"
                  className="h-9 text-xs"
                />
              </div>
              <div className="w-48">
                <FieldLabel htmlFor="os-company">Company</FieldLabel>
                <Input
                  id="os-company"
                  value={osCompany}
                  onChange={(e) => setOsCompany(e.target.value)}
                  placeholder="Nutanix, Nvidia…"
                  className="h-9 text-xs"
                />
              </div>
              {osMode !== "companies" && (
                <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] pb-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={osVerifiedOnly}
                    onChange={(e) => setOsVerifiedOnly(e.target.checked)}
                    className="accent-[var(--signal)]"
                  />
                  Verified emails only
                </label>
              )}
              <Button type="submit" variant="primary" size="sm" disabled={osLoading}>
                <Search className="w-3.5 h-3.5" aria-hidden="true" />
                {osLoading ? "Searching…" : "Search OpenSearch"}
              </Button>
              {osSelected.length > 0 && osMode !== "companies" && (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={osLoading}
                  onClick={() =>
                    void handleImportOpenSearch(
                      osContacts.filter((c) => osSelected.includes(c.uuid || c.email))
                    )
                  }
                >
                  <Check className="w-3.5 h-3.5" aria-hidden="true" />
                  Import Selected ({osSelected.length})
                </Button>
              )}
            </form>
          </div>

          <div className="border-b border-[var(--border)]">
            <div className="px-5 py-3 flex flex-wrap items-center justify-between gap-2 bg-[var(--surface-subtle)]/20 border-b border-[var(--border)]">
              <div>
                <h3 className="text-sm font-semibold text-[var(--ink)]">
                  InfraHireJobs Companies — OpenSearch Contact Counts ({osCompanyTotal})
                </h3>
                <p className="text-xs text-[var(--ink-muted)]">
                  Live verified contact counts in OpenSearch for your tracked InfraHireJobs companies.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={osCompanyLoading || osCompanyPage === 0}
                  onClick={async () => {
                    const nextPage = Math.max(0, osCompanyPage - 1);
                    setOsCompanyPage(nextPage);
                    setOsCompanyLoading(true);
                    try {
                      const res = await outreachApi.getOpenSearchCompanyCounts({
                        q: osCompany.trim() || undefined,
                        verified_only: osVerifiedOnly,
                        limit: 25,
                        offset: nextPage * 25,
                      });
                      setOsCompanyCounts(res.items || []);
                      setOsCompanyTotal(res.total_companies || 0);
                    } finally {
                      setOsCompanyLoading(false);
                    }
                  }}
                >
                  Previous
                </Button>
                <span className="text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                  Page {osCompanyPage + 1} of {Math.max(1, Math.ceil(osCompanyTotal / 25))}
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={osCompanyLoading || (osCompanyPage + 1) * 25 >= osCompanyTotal}
                  onClick={async () => {
                    const nextPage = osCompanyPage + 1;
                    setOsCompanyPage(nextPage);
                    setOsCompanyLoading(true);
                    try {
                      const res = await outreachApi.getOpenSearchCompanyCounts({
                        q: osCompany.trim() || undefined,
                        verified_only: osVerifiedOnly,
                        limit: 25,
                        offset: nextPage * 25,
                      });
                      setOsCompanyCounts(res.items || []);
                      setOsCompanyTotal(res.total_companies || 0);
                    } finally {
                      setOsCompanyLoading(false);
                    }
                  }}
                >
                  Next
                </Button>
              </div>
            </div>
            {osSelectedCompanyIds.length > 0 && (
              <div className="px-4 py-2 border-b border-[var(--border)] bg-[var(--signal-soft)]/40 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-[var(--ink)] tabular-nums">
                  {osSelectedCompanyIds.length} {osSelectedCompanyIds.length === 1 ? "company" : "companies"} selected
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={osLoading}
                    onClick={async () => {
                      setOsLoading(true);
                      try {
                        const res = await outreachApi.syncOpenSearchCompanyContacts({
                          company_ids: osSelectedCompanyIds,
                          verified_email_only: osVerifiedOnly,
                          max_per_company: 15,
                        });
                        setBanner({
                          tone: "ok",
                          text: `Pulled ${res.imported} contact(s) across ${osSelectedCompanyIds.length} selected companies (skipped ${res.skipped}).`,
                        });
                        setOsSelectedCompanyIds([]);
                        await load();
                      } catch (err) {
                        setBanner({
                          tone: "danger",
                          text: err instanceof ApiError ? err.message : "Bulk pull failed.",
                        });
                      } finally {
                        setOsLoading(false);
                      }
                    }}
                  >
                    Pull Selected ({osSelectedCompanyIds.length})
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setOsSelectedCompanyIds([])}
                  >
                    Clear
                  </Button>
                </div>
              </div>
            )}
            <div className="responsive-table-wrap">
              {(() => {
                const sortedCompanyCounts = sortRows(osCompanyCounts, osCompanyCountSort, {
                  company_name: (r) => r.company_name,
                  domain: (r) => r.domain || "",
                  opensearch_contacts_count: (r) => r.opensearch_contacts_count,
                });
                const visibleCompanyIds = sortedCompanyCounts.map((r) => r.company_id);
                const companySelection = computeSelectionState(visibleCompanyIds, new Set(osSelectedCompanyIds));
                return (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)]/40 text-left text-xs font-medium text-[var(--ink-secondary)]">
                        <th scope="col" className="w-9 min-w-[36px] max-w-[36px] px-2.5 py-2.5">
                          <IndeterminateCheckbox
                            ariaLabel="Select all visible companies"
                            checked={companySelection.allSelected}
                            indeterminate={companySelection.someSelected}
                            disabled={visibleCompanyIds.length === 0}
                            onChange={() =>
                              setOsSelectedCompanyIds(
                                companySelection.allSelected ? [] : visibleCompanyIds
                              )
                            }
                          />
                        </th>
                        <SortableTh
                          label="InfraHireJobs Company"
                          direction={osCompanyCountSort?.key === "company_name" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "company_name"))}
                        />
                        <SortableTh
                          label="Domain"
                          direction={osCompanyCountSort?.key === "domain" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "domain"))}
                        />
                        <SortableTh
                          label="OpenSearch Contacts"
                          align="right"
                          direction={osCompanyCountSort?.key === "opensearch_contacts_count" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "opensearch_contacts_count"))}
                        />
                        <th scope="col" className="px-4 py-2.5 font-medium text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {sortedCompanyCounts.map((row) => {
                        const isChecked = osSelectedCompanyIds.includes(row.company_id);
                        return (
                          <tr key={row.company_id} className="hover:bg-[var(--surface-subtle)]/30">
                            <td className="px-2.5 py-2.5 w-9 min-w-[36px] max-w-[36px]">
                              <input
                                type="checkbox"
                                aria-label={`Select ${row.company_name}`}
                                checked={isChecked}
                                onChange={(e) =>
                                  setOsSelectedCompanyIds((prev) =>
                                    e.target.checked
                                      ? [...prev, row.company_id]
                                      : prev.filter((id) => id !== row.company_id)
                                  )
                                }
                                className="accent-[var(--signal)]"
                              />
                            </td>
                            <td className="px-4 py-2.5 font-medium text-[var(--ink)]">{row.company_name}</td>
                            <td className="px-4 py-2.5 font-mono text-xs text-[var(--ink-muted)]">
                              {row.domain || "—"}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono tabular-nums text-[var(--ink)]">
                              {row.opensearch_contacts_count.toLocaleString()}
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              {row.opensearch_contacts_count === 0 ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={osLoading}
                                  onClick={async () => {
                                    setOsLoading(true);
                                    try {
                                      const res = await outreachApi.getOpenSearchCompanyCounts({
                                        q: row.company_name,
                                        verified_only: osVerifiedOnly,
                                        limit: 25,
                                        offset: 0,
                                      });
                                      const updated = (res.items || []).find(
                                        (item) => item.company_id === row.company_id
                                      );
                                      if (updated) {
                                        setOsCompanyCounts((prev) =>
                                          prev.map((item) =>
                                            item.company_id === row.company_id ? updated : item
                                          )
                                        );
                                      }
                                      const nextCount = updated?.opensearch_contacts_count ?? 0;
                                      setBanner({
                                        tone: nextCount > 0 ? "ok" : "info",
                                        text: `Checked ${row.company_name}: ${nextCount.toLocaleString()} OpenSearch contact(s) found.`,
                                      });
                                    } catch (err) {
                                      setBanner({
                                        tone: "danger",
                                        text: err instanceof ApiError ? err.message : "Check again failed.",
                                      });
                                    } finally {
                                      setOsLoading(false);
                                    }
                                  }}
                                >
                                  Check again
                                </Button>
                              ) : (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={osLoading}
                                  onClick={async () => {
                                    setOsLoading(true);
                                    try {
                                      const res = await outreachApi.syncOpenSearchCompanyContacts({
                                        company_ids: [row.company_id],
                                        verified_email_only: osVerifiedOnly,
                                        max_per_company: 15,
                                      });
                                      setBanner({
                                        tone: "ok",
                                        text: `Pulled ${res.imported} contact(s) for ${row.company_name} (skipped ${res.skipped}).`,
                                      });
                                      await load();
                                    } catch (err) {
                                      setBanner({
                                        tone: "danger",
                                        text: err instanceof ApiError ? err.message : "Pull failed.",
                                      });
                                    } finally {
                                      setOsLoading(false);
                                    }
                                  }}
                                >
                                  Pull Contacts
                                </Button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                      {sortedCompanyCounts.length === 0 && (
                        <tr>
                          <td colSpan={5} className="px-4 py-6 text-center text-xs text-[var(--ink-muted)]">
                            No InfraHireJobs companies found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                );
              })()}
            </div>
          </div>

          {osMode === "companies" ? (
            osCompanies.length === 0 ? (
              <EmptyState title="Search companies in OpenSearch" description="Enter a company name or domain above." />
            ) : (() => {
              const sortedOsCompanies = sortRows(osCompanies, osCompSort, {
                name: (c) => c.name,
                domain: (c) => c.domain || "",
                industries: (c) => c.industries.join(", "),
                employees: (c) => c.employees_count ?? 0,
              });
              const osTotalPages = Math.max(1, Math.ceil(Math.max(osTotalCount, sortedOsCompanies.length) / osPageSize));
              return (
                <>
                  <div tabIndex={0} role="region" aria-label="OpenSearch companies" className="responsive-table-wrap">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                          <SortableTh
                            label="Company"
                            direction={osCompSort?.key === "name" ? osCompSort.direction : null}
                            onSort={() => setOsCompSort((s) => toggleSort(s, "name"))}
                          />
                          <SortableTh
                            label="Domain"
                            direction={osCompSort?.key === "domain" ? osCompSort.direction : null}
                            onSort={() => setOsCompSort((s) => toggleSort(s, "domain"))}
                          />
                          <SortableTh
                            label="Industries"
                            direction={osCompSort?.key === "industries" ? osCompSort.direction : null}
                            onSort={() => setOsCompSort((s) => toggleSort(s, "industries"))}
                          />
                          <SortableTh
                            label="Employees"
                            direction={osCompSort?.key === "employees" ? osCompSort.direction : null}
                            onSort={() => setOsCompSort((s) => toggleSort(s, "employees"))}
                          />
                          <th scope="col" className="px-4 py-3 font-medium text-right">Find Contacts</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)]">
                        {sortedOsCompanies.map((comp, idx) => (
                          <tr key={`${comp.uuid}-${idx}`} className="hover:bg-[var(--surface-subtle)]/40">
                            <td className="px-4 py-3 font-medium text-[var(--ink)]">{comp.name}</td>
                            <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)]">{comp.domain || "—"}</td>
                            <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">{comp.industries.slice(0, 3).join(", ") || "—"}</td>
                            <td className="px-4 py-3 font-mono text-xs tabular-nums">{comp.employees_count ?? "—"}</td>
                            <td className="px-4 py-3 text-right">
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                onClick={() => {
                                  setOsCompany(comp.name);
                                  setOsMode("contacts");
                                  setOsPage(0);
                                  void runOpenSearchQuery("contacts", comp.name, 0);
                                }}
                              >
                                Find Employees
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <Pagination
                    page={osPage}
                    totalPages={osTotalPages}
                    pageSize={osPageSize}
                    onPageSizeChange={(next) => {
                      setOsPageSize(next);
                      setOsPage(0);
                      void runOpenSearchQuery(undefined, undefined, 0, next);
                    }}
                    onPageChange={(next) => {
                      setOsPage(next);
                      void runOpenSearchQuery(undefined, undefined, next);
                    }}
                    summary={`Showing ${osPage * osPageSize + 1}–${osPage * osPageSize + sortedOsCompanies.length} of ${Math.max(osTotalCount, sortedOsCompanies.length)} companies`}
                    className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
                  />
                </>
              );
            })()
          ) : null}
        </Card>
      )}


      {tab === "suppressed" && (
        <Card>
          <CardHeader title="Global Suppression / Do-Not-Contact Registry" description="Blocked strictly across every campaign and connected Gmail account" />
          <div className="p-5 space-y-5">
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!supEmail.trim()) return;
                try {
                  await outreachApi.addSuppression({ email: supEmail.trim(), reason: supReason });
                  setSupEmail("");
                  setBanner({ tone: "ok", text: "Email added to permanent suppression registry." });
                  await load();
                } catch (err) {
                  setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to suppress." });
                }
              }}
              className="flex flex-wrap items-end gap-3 mwg-field"
            >
              <div className="w-72">
                <FieldLabel htmlFor="sup-email">Email to suppress</FieldLabel>
                <Input id="sup-email" name="email" type="email" required autoCorrect="off" autoCapitalize="none" spellCheck={false} value={supEmail} onChange={(e) => setSupEmail(e.target.value)} placeholder="person@company.com…" />
              </div>
              <div>
                <FieldLabel htmlFor="sup-reason">Reason</FieldLabel>
                <Select id="sup-reason" value={supReason} onChange={(e) => setSupReason(e.target.value)}>
                  <option value="do_not_contact">Do not contact</option>
                  <option value="unsubscribe">Unsubscribed</option>
                  <option value="objection">Objection</option>
                  <option value="bounce">Hard bounce</option>
                  <option value="manual">Manual</option>
                </Select>
              </div>
              <Button type="submit" variant="danger">
                <Ban className="w-4 h-4" aria-hidden="true" />
                Suppress email
              </Button>
            </form>

            {(() => {
              const sortedSuppressions = sortRows(filteredSuppressions, supSort, {
                email: (s) => s.normalized_email,
                reason: (s) => s.reason,
                notes: (s) => s.notes || "",
              });
              const supTotalPages = Math.max(1, Math.ceil(sortedSuppressions.length / supPageSize));
              const safeSupPage = Math.min(supPage, supTotalPages - 1);
              const pagedSuppressions = sortedSuppressions.slice(
                safeSupPage * supPageSize,
                (safeSupPage + 1) * supPageSize
              );
              return sortedSuppressions.length === 0 ? (
                <EmptyState
                  title="No suppressed emails"
                  description="Emails you mark Do Not Contact, unsubscribe, or hard bounce appear here."
                />
              ) : (
                <div className="border border-[var(--border)] rounded-[var(--radius-md)] overflow-hidden">
                  <div tabIndex={0} role="region" aria-label="Suppressed emails" className="responsive-table-wrap">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                          <SortableTh
                            label="Email"
                            direction={supSort?.key === "email" ? supSort.direction : null}
                            onSort={() => {
                              setSupSort((s) => toggleSort(s, "email"));
                              setSupPage(0);
                            }}
                          />
                          <SortableTh
                            label="Reason"
                            direction={supSort?.key === "reason" ? supSort.direction : null}
                            onSort={() => {
                              setSupSort((s) => toggleSort(s, "reason"));
                              setSupPage(0);
                            }}
                          />
                          <SortableTh
                            label="Notes"
                            direction={supSort?.key === "notes" ? supSort.direction : null}
                            onSort={() => {
                              setSupSort((s) => toggleSort(s, "notes"));
                              setSupPage(0);
                            }}
                          />
                          <th scope="col" className="px-4 py-3 font-medium text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)] text-xs">
                        {pagedSuppressions.map((s) => (
                          <tr key={s.id} className="hover:bg-[var(--surface-subtle)]/40">
                            <td className="px-4 py-3 font-mono font-medium text-[var(--ink)]">{s.normalized_email}</td>
                            <td className="px-4 py-3 text-[var(--status-danger)] font-medium">{s.reason}</td>
                            <td className="px-4 py-3 text-[var(--ink-muted)]">{s.notes || "—"}</td>
                            <td className="px-4 py-3 text-right">
                              <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                onClick={async () => {
                                  await outreachApi.deleteSuppression(s.id);
                                  await load();
                                }}
                              >
                                <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                                Revoke
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <Pagination
                    page={safeSupPage}
                    totalPages={supTotalPages}
                    pageSize={supPageSize}
                    onPageSizeChange={(next) => {
                      setSupPageSize(next);
                      setSupPage(0);
                    }}
                    onPageChange={setSupPage}
                    summary={`Showing ${safeSupPage * supPageSize + 1}–${Math.min(
                      (safeSupPage + 1) * supPageSize,
                      sortedSuppressions.length
                    )} of ${sortedSuppressions.length} suppressed`}
                    className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
                  />
                </div>
              );
            })()}
          </div>
        </Card>
      )}

      <dialog
        ref={timelineDialogRef}
        aria-labelledby={timelineTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        className="m-auto w-full max-w-2xl rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-0 shadow-[var(--shadow-elevated)] text-[var(--ink)]"
      >
        <div className="p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h1 id={timelineTitleId} className="text-base font-semibold">
                {timeline?.contact.full_name || timeline?.contact.emails[0]?.normalized_email || "Contact Timeline"}
              </h1>
              <p className="text-xs font-mono text-[var(--ink-muted)]">
                {timeline?.contact.emails.map((e) => e.normalized_email).join(", ")}
              </p>
            </div>
            <form method="dialog">
              <button type="submit" value="close" className={buttonClasses("secondary", "sm")} autoFocus>
                Close
              </button>
            </form>
          </div>

          <div className="border-b border-[var(--border)]">
            <div className="px-5 py-3 flex flex-wrap items-center justify-between gap-2 bg-[var(--surface-subtle)]/20 border-b border-[var(--border)]">
              <div>
                <h3 className="text-sm font-semibold text-[var(--ink)]">
                  InfraHireJobs Companies — OpenSearch Contact Counts ({osCompanyTotal})
                </h3>
                <p className="text-xs text-[var(--ink-muted)]">
                  Live verified contact counts in OpenSearch for your tracked InfraHireJobs companies.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={osCompanyLoading || osCompanyPage === 0}
                  onClick={async () => {
                    const nextPage = Math.max(0, osCompanyPage - 1);
                    setOsCompanyPage(nextPage);
                    setOsCompanyLoading(true);
                    try {
                      const res = await outreachApi.getOpenSearchCompanyCounts({
                        q: osCompany.trim() || undefined,
                        verified_only: osVerifiedOnly,
                        limit: 25,
                        offset: nextPage * 25,
                      });
                      setOsCompanyCounts(res.items || []);
                      setOsCompanyTotal(res.total_companies || 0);
                    } finally {
                      setOsCompanyLoading(false);
                    }
                  }}
                >
                  Previous
                </Button>
                <span className="text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                  Page {osCompanyPage + 1} of {Math.max(1, Math.ceil(osCompanyTotal / 25))}
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={osCompanyLoading || (osCompanyPage + 1) * 25 >= osCompanyTotal}
                  onClick={async () => {
                    const nextPage = osCompanyPage + 1;
                    setOsCompanyPage(nextPage);
                    setOsCompanyLoading(true);
                    try {
                      const res = await outreachApi.getOpenSearchCompanyCounts({
                        q: osCompany.trim() || undefined,
                        verified_only: osVerifiedOnly,
                        limit: 25,
                        offset: nextPage * 25,
                      });
                      setOsCompanyCounts(res.items || []);
                      setOsCompanyTotal(res.total_companies || 0);
                    } finally {
                      setOsCompanyLoading(false);
                    }
                  }}
                >
                  Next
                </Button>
              </div>
            </div>
            {osSelectedCompanyIds.length > 0 && (
              <div className="px-4 py-2 border-b border-[var(--border)] bg-[var(--signal-soft)]/40 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-[var(--ink)] tabular-nums">
                  {osSelectedCompanyIds.length} {osSelectedCompanyIds.length === 1 ? "company" : "companies"} selected
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    disabled={osLoading}
                    onClick={async () => {
                      setOsLoading(true);
                      try {
                        const res = await outreachApi.syncOpenSearchCompanyContacts({
                          company_ids: osSelectedCompanyIds,
                          verified_email_only: osVerifiedOnly,
                          max_per_company: 15,
                        });
                        setBanner({
                          tone: "ok",
                          text: `Pulled ${res.imported} contact(s) across ${osSelectedCompanyIds.length} selected companies (skipped ${res.skipped}).`,
                        });
                        setOsSelectedCompanyIds([]);
                        await load();
                      } catch (err) {
                        setBanner({
                          tone: "danger",
                          text: err instanceof ApiError ? err.message : "Bulk pull failed.",
                        });
                      } finally {
                        setOsLoading(false);
                      }
                    }}
                  >
                    Pull Selected ({osSelectedCompanyIds.length})
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setOsSelectedCompanyIds([])}
                  >
                    Clear
                  </Button>
                </div>
              </div>
            )}
            <div className="responsive-table-wrap">
              {(() => {
                const sortedCompanyCounts = sortRows(osCompanyCounts, osCompanyCountSort, {
                  company_name: (r) => r.company_name,
                  domain: (r) => r.domain || "",
                  opensearch_contacts_count: (r) => r.opensearch_contacts_count,
                });
                const visibleCompanyIds = sortedCompanyCounts.map((r) => r.company_id);
                const companySelection = computeSelectionState(visibleCompanyIds, new Set(osSelectedCompanyIds));
                return (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)]/40 text-left text-xs font-medium text-[var(--ink-secondary)]">
                        <th scope="col" className="w-9 min-w-[36px] max-w-[36px] px-2.5 py-2.5">
                          <IndeterminateCheckbox
                            ariaLabel="Select all visible companies"
                            checked={companySelection.allSelected}
                            indeterminate={companySelection.someSelected}
                            disabled={visibleCompanyIds.length === 0}
                            onChange={() =>
                              setOsSelectedCompanyIds(
                                companySelection.allSelected ? [] : visibleCompanyIds
                              )
                            }
                          />
                        </th>
                        <SortableTh
                          label="InfraHireJobs Company"
                          direction={osCompanyCountSort?.key === "company_name" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "company_name"))}
                        />
                        <SortableTh
                          label="Domain"
                          direction={osCompanyCountSort?.key === "domain" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "domain"))}
                        />
                        <SortableTh
                          label="OpenSearch Contacts"
                          align="right"
                          direction={osCompanyCountSort?.key === "opensearch_contacts_count" ? osCompanyCountSort.direction : null}
                          onSort={() => setOsCompanyCountSort((s) => toggleSort(s, "opensearch_contacts_count"))}
                        />
                        <th scope="col" className="px-4 py-2.5 font-medium text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {sortedCompanyCounts.map((row) => {
                        const isChecked = osSelectedCompanyIds.includes(row.company_id);
                        return (
                          <tr key={row.company_id} className="hover:bg-[var(--surface-subtle)]/30">
                            <td className="px-2.5 py-2.5 w-9 min-w-[36px] max-w-[36px]">
                              <input
                                type="checkbox"
                                aria-label={`Select ${row.company_name}`}
                                checked={isChecked}
                                onChange={(e) =>
                                  setOsSelectedCompanyIds((prev) =>
                                    e.target.checked
                                      ? [...prev, row.company_id]
                                      : prev.filter((id) => id !== row.company_id)
                                  )
                                }
                                className="accent-[var(--signal)]"
                              />
                            </td>
                            <td className="px-4 py-2.5 font-medium text-[var(--ink)]">{row.company_name}</td>
                            <td className="px-4 py-2.5 font-mono text-xs text-[var(--ink-muted)]">
                              {row.domain || "—"}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono tabular-nums text-[var(--ink)]">
                              {row.opensearch_contacts_count.toLocaleString()}
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              {row.opensearch_contacts_count === 0 ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={osLoading}
                                  onClick={async () => {
                                    setOsLoading(true);
                                    try {
                                      const res = await outreachApi.getOpenSearchCompanyCounts({
                                        q: row.company_name,
                                        verified_only: osVerifiedOnly,
                                        limit: 25,
                                        offset: 0,
                                      });
                                      const updated = (res.items || []).find(
                                        (item) => item.company_id === row.company_id
                                      );
                                      if (updated) {
                                        setOsCompanyCounts((prev) =>
                                          prev.map((item) =>
                                            item.company_id === row.company_id ? updated : item
                                          )
                                        );
                                      }
                                      const nextCount = updated?.opensearch_contacts_count ?? 0;
                                      setBanner({
                                        tone: nextCount > 0 ? "ok" : "info",
                                        text: `Checked ${row.company_name}: ${nextCount.toLocaleString()} OpenSearch contact(s) found.`,
                                      });
                                    } catch (err) {
                                      setBanner({
                                        tone: "danger",
                                        text: err instanceof ApiError ? err.message : "Check again failed.",
                                      });
                                    } finally {
                                      setOsLoading(false);
                                    }
                                  }}
                                >
                                  Check again
                                </Button>
                              ) : (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={osLoading}
                                  onClick={async () => {
                                    setOsLoading(true);
                                    try {
                                      const res = await outreachApi.syncOpenSearchCompanyContacts({
                                        company_ids: [row.company_id],
                                        verified_email_only: osVerifiedOnly,
                                        max_per_company: 15,
                                      });
                                      setBanner({
                                        tone: "ok",
                                        text: `Pulled ${res.imported} contact(s) for ${row.company_name} (skipped ${res.skipped}).`,
                                      });
                                      await load();
                                    } catch (err) {
                                      setBanner({
                                        tone: "danger",
                                        text: err instanceof ApiError ? err.message : "Pull failed.",
                                      });
                                    } finally {
                                      setOsLoading(false);
                                    }
                                  }}
                                >
                                  Pull Contacts
                                </Button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                      {sortedCompanyCounts.length === 0 && (
                        <tr>
                          <td colSpan={5} className="px-4 py-6 text-center text-xs text-[var(--ink-muted)]">
                            No InfraHireJobs companies found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                );
              })()}
            </div>
          </div>

          {timeline?.evidence.length ? (
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-[var(--ink-secondary)]">Provenance Evidence</div>
              {timeline.evidence.map((ev) => (
                <div key={ev.id} className="text-xs rounded border border-[var(--border)] bg-[var(--surface-subtle)]/40 p-2.5">
                  <span className="font-mono text-[var(--signal)]">{ev.evidence_type}</span>: {ev.summary}
                </div>
              ))}
            </div>
          ) : null}

          <div className="space-y-2 max-h-80 overflow-y-auto">
            <div className="text-xs font-semibold text-[var(--ink-secondary)]">Unified Activity &amp; Emails</div>
            {(timeline?.timeline || []).length === 0 ? (
              <p className="text-xs text-[var(--ink-muted)]">No interactions recorded yet.</p>
            ) : (
              timeline!.timeline.map((item, idx) => (
                <div key={idx} className="border-b border-[var(--border)] pb-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="font-mono text-[var(--signal)]">{item.event_type}</span>
                    <span className="font-mono text-[var(--ink-muted)] tabular-nums">{formatIST(item.occurred_at)}</span>
                  </div>
                  <div className="text-[var(--ink)] mt-0.5">{item.summary}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </dialog>
    </AppShell>
  );
}
