"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Globe, Plus, Send, Trash2, Upload, UserPlus, X } from "lucide-react";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  StatusBanner,
  StatusPill,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { mailApi, outreachApi } from "@/lib/outreach-api";
import type { CompanyDomain, OutreachContact } from "@/lib/outreach-types";

export function CompanyContactsPanel({
  companyId,
  companyName,
}: {
  companyId: number;
  companyName: string;
}) {
  const [domains, setDomains] = useState<CompanyDomain[]>([]);
  const [contacts, setContacts] = useState<OutreachContact[]>([]);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);

  const [newDomain, setNewDomain] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("");
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [domRows, contactRows] = await Promise.all([
        mailApi.listDomains({ company_id: companyId }),
        outreachApi.listContacts({ company_id: companyId }),
      ]);
      setDomains(domRows);
      setContacts(contactRows);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load domains and referral contacts.",
      });
    }
  }, [companyId]);

  async function handleDeleteDomain(domainId: number) {
    setSaving(true);
    setBanner(null);
    try {
      await mailApi.deleteDomain(domainId);
      setBanner({ tone: "ok", text: "Corporate domain removed." });
      await loadData();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to remove domain.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleContactDecision(contactId: number, action: "promote" | "reject") {
    setSaving(true);
    setBanner(null);
    try {
      if (action === "promote") {
        await outreachApi.promoteContact(contactId, companyId);
        setBanner({ tone: "ok", text: "Contact verified for referral campaigns." });
      } else {
        await outreachApi.rejectContact(contactId);
        setBanner({ tone: "info", text: "Contact rejected." });
      }
      await loadData();
    } catch (err) {
      setBanner({
        tone: "danger",
        text:
          err instanceof ApiError
            ? err.message
            : `Failed to ${action === "promote" ? "verify" : "reject"} contact.`,
      });
    } finally {
      setSaving(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAddDomain(e: FormEvent) {
    e.preventDefault();
    if (!newDomain.trim()) return;
    setSaving(true);
    setBanner(null);
    try {
      await mailApi.createDomain({ company_id: companyId, domain: newDomain.trim() });
      setNewDomain("");
      setBanner({ tone: "ok", text: "Corporate domain added." });
      await loadData();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to add domain." });
    } finally {
      setSaving(false);
    }
  }

  async function handleAddContact(e: FormEvent) {
    e.preventDefault();
    if (!newEmail.trim()) return;
    setSaving(true);
    setBanner(null);
    try {
      await outreachApi.createContact({
        email: newEmail.trim(),
        full_name: newName.trim() || undefined,
        job_title: newRole.trim() || undefined,
        company_id: companyId,
      });
      setNewEmail("");
      setNewName("");
      setNewRole("");
      setBanner({ tone: "ok", text: "Verified employee contact saved and eligible for referral campaigns." });
      await loadData();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to save contact." });
    } finally {
      setSaving(false);
    }
  }

  async function handleCsvUpload(file: File | undefined) {
    if (!file) return;
    setSaving(true);
    setBanner(null);
    try {
      const res = await outreachApi.importContactsFile(file, companyId);
      setBanner({
        tone: "ok",
        text: `Imported ${res.imported_count} new and updated ${res.updated_count} contacts (${res.invalid_count} invalid rows skipped).`,
      });
      await loadData();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "CSV import failed." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title={`Corporate Domains & Referral Contacts (${contacts.length})`}
        description={`Domains used for automatic Gmail matching + verified employee referral contacts at ${companyName}.`}
        action={
          <Link
            href={`/outreach/campaigns/new?companyId=${companyId}`}
            className={buttonClasses("primary", "sm")}
          >
            <Send className="w-3.5 h-3.5" />
            Start Referral Campaign
          </Link>
        }
      />

      <div className="p-5 space-y-6">
        {banner && <StatusBanner tone={banner.tone}>{banner.text}</StatusBanner>}

        {/* Corporate domains */}
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] flex items-center gap-1.5">
            <Globe className="w-3.5 h-3.5" />
            Corporate Email Domains
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {domains.length === 0 ? (
              <span className="text-xs text-[var(--ink-muted)]">No corporate domains linked yet.</span>
            ) : (
              domains.map((d) => (
                <span
                  key={d.id}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-xs font-mono text-[var(--ink)]"
                >
                  {d.domain}
                  <StatusPill status={d.verification_status === "verified" ? "active" : "pending"} label={d.verification_status} />
                  <button
                    type="button"
                    aria-label={`Remove domain ${d.domain}`}
                    disabled={saving}
                    onClick={() => void handleDeleteDomain(d.id)}
                    className="text-[var(--ink-muted)] hover:text-[var(--status-danger)] disabled:opacity-50"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </span>
              ))
            )}
          </div>
          <form onSubmit={handleAddDomain} className="flex flex-wrap items-end gap-2 pt-1 mwg-field">
            <div className="w-60">
              <FieldLabel htmlFor="comp-dom-input">Add domain</FieldLabel>
              <Input
                id="comp-dom-input"
                value={newDomain}
                onChange={(e) => setNewDomain(e.target.value)}
                placeholder="e.g. nvidia.com"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                className="font-mono text-xs"
              />
            </div>
            <Button type="submit" size="sm" variant="secondary" disabled={saving}>
              <Plus className="w-3.5 h-3.5" />
              Add domain
            </Button>
          </form>
        </div>

        {/* Add employee contact / CSV upload */}
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4 border-t border-[var(--border)] pt-4">
          <form
            onSubmit={handleAddContact}
            className="flex-1 min-w-0 grid grid-cols-1 sm:grid-cols-[minmax(0,2fr)_minmax(0,1.2fr)_minmax(0,1.2fr)_auto] gap-2 items-end mwg-field"
          >
            <div>
              <FieldLabel htmlFor="comp-emp-email">Add verified employee email</FieldLabel>
              <Input
                id="comp-emp-email"
                type="email"
                required
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                placeholder="teammate@company.com"
              />
            </div>
            <div>
              <FieldLabel htmlFor="comp-emp-name">Full name</FieldLabel>
              <Input
                id="comp-emp-name"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Alex Verma"
              />
            </div>
            <div>
              <FieldLabel htmlFor="comp-emp-role">Role</FieldLabel>
              <Input
                id="comp-emp-role"
                value={newRole}
                onChange={(e) => setNewRole(e.target.value)}
                placeholder="Staff SWE"
              />
            </div>
            <Button type="submit" size="sm" variant="primary" disabled={saving} className="shrink-0">
              <UserPlus className="w-3.5 h-3.5" />
              Add
            </Button>
          </form>

          <div className="flex items-center justify-start lg:justify-end gap-2 shrink-0">
            <label className={`${buttonClasses("secondary", "sm")} cursor-pointer`}>
              <Upload className="w-3.5 h-3.5" />
              Import CSV / JSON
              <input
                type="file"
                accept=".csv,.json,text/csv,application/json"
                className="sr-only"
                onChange={(e) => void handleCsvUpload(e.target.files?.[0])}
              />
            </label>
          </div>
        </div>

        {/* Contacts table */}
        <div
          tabIndex={0}
          role="region"
          aria-label={`Employee contacts at ${companyName}`}
          className="responsive-table-wrap rounded-[var(--radius-md)] border border-[var(--border)]"
        >
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                <th scope="col" className="px-4 py-2.5">Contact</th>
                <th scope="col" className="px-4 py-2.5">Email</th>
                <th scope="col" className="px-4 py-2.5">Source</th>
                <th scope="col" className="px-4 py-2.5">Eligibility</th>
                <th scope="col" className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {contacts.length === 0 ? (
                <tr>
                  <td colSpan={5}>
                    <EmptyState
                      title="No employee contacts yet"
                      description="Add employee emails above, import a CSV list, or sync Gmail to discover corporate contacts automatically."
                    />
                  </td>
                </tr>
              ) : (
                contacts.map((c) => (
                  <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-[var(--ink)]">{c.full_name || "—"}</div>
                      {c.job_title && (
                        <div className="text-xs text-[var(--ink-muted)]">{c.job_title}</div>
                      )}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-[var(--ink-secondary)]">
                      {c.emails[0]?.normalized_email || "—"}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-[var(--ink-muted)]">{c.source}</td>
                    <td className="px-4 py-2.5">
                      <StatusPill
                        status={c.eligibility_status === "verified" ? "active" : c.eligibility_status === "pending_review" ? "pending" : "failed"}
                        label={c.eligibility_status.replace("_", " ")}
                      />
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      {c.eligibility_status === "pending_review" ? (
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            disabled={saving}
                            onClick={() => void handleContactDecision(c.id, "promote")}
                          >
                            <Check className="w-3.5 h-3.5" />
                            Verify
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            disabled={saving}
                            aria-label={`Reject ${c.full_name || "contact"}`}
                            onClick={() => void handleContactDecision(c.id, "reject")}
                          >
                            <X className="w-3.5 h-3.5" />
                          </Button>
                        </div>
                      ) : (
                        <Link
                          href="/outreach/people"
                          className="text-xs font-medium text-[var(--signal)] hover:underline"
                        >
                          View in Contacts
                        </Link>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </Card>
  );
}
