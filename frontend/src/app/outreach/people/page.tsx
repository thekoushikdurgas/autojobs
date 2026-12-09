"use client";

import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Ban, Check, RefreshCw, Trash2, Upload, UserPlus, X } from "lucide-react";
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
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import type {
  ContactTimelineResponse,
  OutreachContact,
  OutreachContactCounts,
  OutreachSuppression,
} from "@/lib/outreach-types";
import type { Company } from "@/lib/types";

function domainFromEmail(email: string): string | null {
  const idx = email.indexOf("@");
  return idx >= 0 && idx < email.length - 1 ? email.slice(idx + 1) : null;
}

export default function PeoplePage() {
  const [contacts, setContacts] = useState<OutreachContact[]>([]);
  const [counts, setCounts] = useState<OutreachContactCounts | null>(null);
  const [suppressions, setSuppressions] = useState<OutreachSuppression[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [tab, setTab] = useState<"verified" | "pending_review" | "import" | "suppressed">("verified");
  const [search, setSearch] = useState("");
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [companyId, setCompanyId] = useState<string>("");
  const [bulkText, setBulkText] = useState("");

  const [supEmail, setSupEmail] = useState("");
  const [supReason, setSupReason] = useState("do_not_contact");

  const [timeline, setTimeline] = useState<ContactTimelineResponse | null>(null);
  const timelineDialogRef = useRef<HTMLDialogElement | null>(null);
  const timelineTitleId = useId();
  const tableTitleId = useId();

  const load = useCallback(async () => {
    try {
      const eligibilityParam =
        tab === "pending_review"
          ? "pending_review"
          : tab === "verified"
            ? "verified"
            : undefined;
      const [cRows, cntRows, sRows, compRows] = await Promise.all([
        outreachApi.listContacts({
          eligibility_status: eligibilityParam,
          q: tab === "suppressed" ? undefined : search || undefined,
          limit: 100,
          offset: 0,
        }),
        outreachApi.contactCounts().catch(() => null),
        outreachApi.listSuppressions(),
        apiFetch<Company[]>("/api/v1/companies").catch(() => []),
      ]);
      setContacts(cRows);
      setHasMore(cRows.length === 100);
      if (cntRows && typeof cntRows.total === "number") {
        setCounts(cntRows);
      }
      setSuppressions(sRows);
      setCompanies(compRows);
      setSelectedIds([]);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load contacts.",
      });
    }
  }, [search, tab]);

  async function handleLoadMore() {
    setLoadingMore(true);
    try {
      const eligibilityParam =
        tab === "pending_review"
          ? "pending_review"
          : tab === "verified"
            ? "verified"
            : undefined;
      const more = await outreachApi.listContacts({
        eligibility_status: eligibilityParam,
        q: search || undefined,
        limit: 100,
        offset: contacts.length,
      });
      setContacts((prev) => {
        const seen = new Set(prev.map((x) => x.id));
        return [...prev, ...more.filter((x) => !seen.has(x.id))];
      });
      setHasMore(more.length === 100);
    } finally {
      setLoadingMore(false);
    }
  }

  async function handleBulkDecision(action: "promote" | "reject") {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    setBanner(null);
    try {
      const res = await outreachApi.bulkDecideContacts({
        contact_ids: selectedIds,
        action,
      });
      setBanner({
        tone: "ok",
        text: `${action === "promote" ? "Promoted" : "Rejected"} ${res.updated} selected contact(s).`,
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
    void load();
  }, [load]);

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
    ? suppressions.filter((s) =>
        s.normalized_email.toLowerCase().includes(search.trim().toLowerCase()) ||
        (s.reason || "").toLowerCase().includes(search.trim().toLowerCase())
      )
    : suppressions;
  const allVisibleSelected =
    activeRows.length > 0 && activeRows.every((r) => selectedIds.includes(r.id));

  return (
    <AppShell
      title="Contacts & Eligibility"
      subtitle="Verified employee directory, IMAP-discovered Pending Review promotion queue, CSV import, and DNC suppression list"
      actions={
        <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </Button>
      }
    >
      {banner && <StatusBanner tone={banner.tone} className="mb-5">{banner.text}</StatusBanner>}

      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ["verified", `Verified (${verifiedTotal})`],
              ["pending_review", `Pending Review (${pendingTotal})`],
              ["import", "Add / Import CSV"],
              ["suppressed", `Suppressed / DNC (${suppressedTotal})`],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`px-3 py-1.5 rounded-[var(--radius-sm)] text-xs font-medium transition-colors ${
                tab === k
                  ? "bg-[var(--signal)] text-white"
                  : "border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {tab !== "import" && (
          <div role="search">
            <Input
              type="search"
              aria-label="Search contacts"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={
                tab === "suppressed"
                  ? "Filter suppressed emails..."
                  : "Filter name, email, or title..."
              }
              className="w-64"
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
                : "Ready and eligible for active referral & outreach campaigns."
            }
            action={
              activeRows.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  {!allVisibleSelected && (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      disabled={bulkBusy}
                      onClick={() => setSelectedIds(activeRows.map((r) => r.id))}
                    >
                      Select all ({activeRows.length})
                    </Button>
                  )}
                  {selectedIds.length > 0 && (
                    <>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={bulkBusy}
                        onClick={() => setSelectedIds([])}
                      >
                        Clear
                      </Button>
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
                          <Check className="w-3.5 h-3.5" />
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
                        <X className="w-3.5 h-3.5" />
                        Reject selected
                      </Button>
                    </>
                  )}
                </div>
              )
            }
          />
          {activeRows.length === 0 ? (
            <EmptyState
              title={tab === "pending_review" ? "No pending IMAP contacts" : "No verified contacts yet"}
              description={tab === "pending_review" ? "Sync Gmail to automatically surface unknown corporate emails for confirmation." : "Add contacts individually or import a CSV list."}
            />
          ) : (
            <>
              <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                      <th scope="col" className="w-10 px-4 py-2.5">
                        <input
                          type="checkbox"
                          aria-label="Select all visible contacts"
                          checked={allVisibleSelected}
                          onChange={(e) =>
                            setSelectedIds(
                              e.target.checked ? activeRows.map((r) => r.id) : []
                            )
                          }
                          className="accent-[var(--signal)]"
                        />
                      </th>
                      <th scope="col" className="px-4 py-2.5">Contact</th>
                      <th scope="col" className="px-4 py-2.5">Email</th>
                      <th scope="col" className="px-4 py-2.5">Company</th>
                      <th scope="col" className="px-4 py-2.5">Source / Label</th>
                      <th scope="col" className="px-4 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {activeRows.map((c) => {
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
                          <td className="px-4 py-2.5">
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
                          <td className="px-4 py-2.5">
                            <button
                              type="button"
                              onClick={() => void openTimeline(c.id)}
                              className="font-medium text-[var(--ink)] hover:text-[var(--signal)] text-left"
                            >
                              {displayName}
                            </button>
                            {c.job_title && (
                              <div className="text-xs text-[var(--ink-muted)]">{c.job_title}</div>
                            )}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-xs text-[var(--ink-secondary)]">
                            {primaryEmail || "—"}
                            {c.is_suppressed && (
                              <span className="ml-2 px-1.5 py-0.5 rounded bg-[var(--status-danger-bg)] text-[var(--status-danger)] text-[10px]">
                                Suppressed
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-xs">
                            {c.company_name || (
                              <span className="text-[var(--ink-muted)]">
                                {emailDomain ? `${emailDomain} (unlinked)` : "—"}
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-xs">
                            <StatusPill
                              status={c.eligibility_status === "verified" ? "active" : "pending"}
                              label={`${c.source} / ${c.relationship_label}`}
                            />
                          </td>
                          <td className="px-4 py-2.5 text-right">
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
                                    <Check className="w-3.5 h-3.5" />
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
                                    <X className="w-3.5 h-3.5" />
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
              {hasMore && (
                <div className="p-4 border-t border-[var(--border)] flex items-center justify-between text-xs text-[var(--ink-muted)]">
                  <span>
                    Showing {activeRows.length} loaded contacts
                    {tab === "pending_review" ? ` of ${pendingTotal}` : ` of ${verifiedTotal}`}
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={loadingMore}
                    onClick={() => void handleLoadMore()}
                  >
                    {loadingMore ? "Loading…" : "Load 100 more"}
                  </Button>
                </div>
              )}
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
                <Input id="add-email" type="email" required autoCorrect="off" autoCapitalize="none" spellCheck={false} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="engineer@company.com" />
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
                <UserPlus className="w-4 h-4" />
                Save Verified Contact
              </Button>
            </form>
          </Card>

          <Card>
            <CardHeader title="Bulk Import CSV / Paste" description="Supports email,full_name,job_title,company format" />
            <div className="p-5 space-y-4">
              <div>
                <label className={`${buttonClasses("secondary", "sm")} cursor-pointer`}>
                  <Upload className="w-3.5 h-3.5" />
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
                <Input id="sup-email" type="email" required autoCorrect="off" autoCapitalize="none" spellCheck={false} value={supEmail} onChange={(e) => setSupEmail(e.target.value)} placeholder="person@company.com" />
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
                <Ban className="w-4 h-4" />
                Suppress email
              </Button>
            </form>

            <div className="space-y-2 text-xs">
              {filteredSuppressions.map((s) => (
                <div key={s.id} className="flex items-center justify-between border-b border-[var(--border)] pb-2">
                  <div>
                    <span className="font-mono font-medium text-[var(--ink)]">{s.normalized_email}</span>
                    <span className="ml-2 text-[var(--status-danger)]">{s.reason}</span>
                    {s.notes && <span className="ml-2 text-[var(--ink-muted)]">— {s.notes}</span>}
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      await outreachApi.deleteSuppression(s.id);
                      await load();
                    }}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Revoke
                  </Button>
                </div>
              ))}
            </div>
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
            <div className="text-xs font-semibold text-[var(--ink-secondary)]">Unified Activity & Emails</div>
            {(timeline?.timeline || []).length === 0 ? (
              <p className="text-xs text-[var(--ink-muted)]">No interactions recorded yet.</p>
            ) : (
              timeline!.timeline.map((item, idx) => (
                <div key={idx} className="border-b border-[var(--border)] pb-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="font-mono text-[var(--signal)]">{item.event_type}</span>
                    <span className="font-mono text-[var(--ink-muted)]">{formatIST(item.occurred_at)}</span>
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
