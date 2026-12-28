"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Award,
  Briefcase,
  CheckCircle2,
  FileText,
  Plus,
  RefreshCw,
  Save,
  Trash2,
  Upload,
  User,
  Wrench,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { ConfirmDialog, Dialog } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  Select,
  Skeleton,
  StatusBanner,
  Textarea,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { forgeApi } from "@/lib/forge-api";
import type { ForgeHealthResponse, VerifiedCareerProfile } from "@/lib/forge-types";

type ResumeTab = "basics" | "work" | "skills" | "education";

const RESUME_TABS: Array<{
  id: ResumeTab;
  label: string;
  icon: typeof User;
}> = [
  { id: "basics", label: "Basics & Targets", icon: User },
  { id: "work", label: "Work Experience", icon: Briefcase },
  { id: "skills", label: "Skills", icon: Wrench },
  { id: "education", label: "Education & Credentials", icon: Award },
];

function isResumeTab(value: string | null): value is ResumeTab {
  return RESUME_TABS.some((t) => t.id === value);
}

export default function ResumeProfilePage() {
  const [activeTab, setActiveTab] = useState<ResumeTab>("basics");
  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [selected, setSelected] = useState<VerifiedCareerProfile | null>(null);
  const [dirty, setDirty] = useState(false);
  const [health, setHealth] = useState<ForgeHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activating, setActivating] = useState(false);
  const [rescoring, setRescoring] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importErr, setImportErr] = useState<string | null>(null);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const [rawImport, setRawImport] = useState("");
  const [candidateName, setCandidateName] = useState("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [analyzeWithLLM, setAnalyzeWithLLM] = useState(true);
  const [autoVerify, setAutoVerify] = useState(true);
  const [model, setModel] = useState("");

  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async (preferredId?: string) => {
    setLoading(true);
    setErr(null);
    try {
      const [list, h] = await Promise.all([
        forgeApi.listProfiles(),
        forgeApi.health().catch(() => null),
      ]);
      setProfiles(list);
      if (h) {
        setHealth(h);
        const readyModels = (h.models ?? []).filter((m) => m.has_api_key);
        const defaultIsReady = readyModels.some((m) => m.model === h.default_model);
        const preferredModel = defaultIsReady
          ? h.default_model
          : readyModels[0]?.model || h.default_model || "";
        setModel((prev) => prev || preferredModel);
        if (readyModels.length === 0 && (h.models?.length ?? 0) > 0) {
          setAnalyzeWithLLM(false);
        }
      }
      if (list.length > 0) {
        const match =
          (preferredId ? list.find((p) => p.id === preferredId) : null) ??
          list.find((p) => p.is_active) ??
          list[0];
        setSelected(match ?? list[0]);
        setDirty(false);
      } else {
        setSelected(null);
        setDirty(false);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load resume profiles");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function updateSelected(updater: (prev: VerifiedCareerProfile) => VerifiedCareerProfile) {
    setSelected((prev) => (prev ? updater(prev) : prev));
    setDirty(true);
  }

  const handleSaveSelected = useCallback(async () => {
    if (!selected || saving) return;
    setSaving(true);
    setErr(null);
    try {
      const saved = await forgeApi.saveProfile(selected.id, selected);
      await loadAll(saved.id);
      toast.success(
        `Saved "${saved.basics.name}" (v${saved.version})${
          saved.is_active ? " and synced to InfraHireJobs matcher." : "."
        }`
      );
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }, [selected, saving, loadAll]);

  // Cmd/Ctrl+S keyboard shortcut to save edits
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        if (!selected || !dirty) return;
        e.preventDefault();
        void handleSaveSelected();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selected, dirty, handleSaveSelected]);

  function openImportDialog() {
    setImportErr(null);
    setImportOpen(true);
  }

  async function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImportErr(null);
    const isBinary =
      file.name.toLowerCase().endsWith(".pdf") || file.name.toLowerCase().endsWith(".docx");
    if (isBinary) {
      setUploadedFile(file);
      setRawImport("");
    } else {
      setUploadedFile(null);
      setRawImport(await file.text());
    }
  }

  async function handleImport(e: React.FormEvent) {
    e.preventDefault();
    if (!uploadedFile && !rawImport.trim()) {
      setImportErr("Upload a PDF/DOCX/TXT resume or paste text/JSON to import.");
      return;
    }
    setImporting(true);
    setImportErr(null);
    try {
      const created = uploadedFile
        ? await forgeApi.importProfilePDF({
            file: uploadedFile,
            candidate_name: candidateName,
            auto_verify: autoVerify,
            analyze_with_llm: analyzeWithLLM,
            model: model || undefined,
          })
        : await forgeApi.importProfile({
            candidate_name: candidateName.trim() || undefined,
            raw_content: rawImport,
            auto_verify: autoVerify,
            analyze_with_llm: analyzeWithLLM,
            model: model || undefined,
          });
      setUploadedFile(null);
      setRawImport("");
      setCandidateName("");
      setImportOpen(false);
      await loadAll(created.id);
      toast.success(
        `Imported "${created.basics.name || created.id}" as active profile and synced to matcher.`
      );
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Import failed";
      setImportErr(msg);
      toast.error(msg);
    } finally {
      setImporting(false);
    }
  }

  async function handleConfirmDelete() {
    if (!selected) return;
    setDeleting(true);
    try {
      await forgeApi.deleteProfile(selected.id);
      setConfirmDeleteOpen(false);
      await loadAll();
      toast.success("Profile deleted.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setDeleting(false);
    }
  }

  async function handleActivateSelected() {
    if (!selected) return;
    setActivating(true);
    try {
      const res = await forgeApi.activateProfile(selected.id);
      await loadAll(selected.id);
      toast.success(
        `Activated "${selected.basics.name || selected.id}" and synced ${res.skills_count} skills (v${res.autojobs_resume_version}).`
      );
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Activation failed");
    } finally {
      setActivating(false);
    }
  }

  async function handleRescore() {
    setRescoring(true);
    try {
      await apiFetch("/api/v1/resume/rescore", { method: "POST" });
      toast.success("Queued background re-scoring of all open jobs against your active profile.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to queue re-scoring");
    } finally {
      setRescoring(false);
    }
  }

  function addWorkBullet(workIdx: number) {
    updateSelected((prev) => {
      const copy = structuredClone(prev);
      const entry = copy.work[workIdx];
      entry.bullets.push({
        id: `b-${Date.now()}`,
        entry_id: entry.id,
        text: "",
        verified: true,
      });
      return copy;
    });
  }

  function removeWorkBullet(workIdx: number, bulletIdx: number) {
    updateSelected((prev) => {
      const copy = structuredClone(prev);
      copy.work[workIdx].bullets.splice(bulletIdx, 1);
      return copy;
    });
  }

  function addSkillGroup() {
    updateSelected((prev) => ({
      ...prev,
      skills: [...prev.skills, { category: "New Category", items: [] }],
    }));
  }

  function removeSkillGroup(idx: number) {
    updateSelected((prev) => ({
      ...prev,
      skills: prev.skills.filter((_, i) => i !== idx),
    }));
  }

  useEffect(() => {
    const param = new URLSearchParams(window.location.search).get("tab");
    if (isResumeTab(param)) {
      setActiveTab(param);
    }
  }, []);

  function selectTab(tab: ResumeTab) {
    setActiveTab(tab);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", tab);
    window.history.replaceState(null, "", url.toString());
  }

  function handleTabKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const nextIdx =
      e.key === "ArrowRight"
        ? (idx + 1) % RESUME_TABS.length
        : (idx - 1 + RESUME_TABS.length) % RESUME_TABS.length;
    const nextTab = RESUME_TABS[nextIdx];
    selectTab(nextTab.id);
    document.getElementById(`resume-tab-${nextTab.id}`)?.focus();
  }

  const headerTabs = (
    <div
      role="tablist"
      aria-label="Resume profile sections"
      className="flex items-center gap-1 overflow-x-auto -mb-px"
    >
      {RESUME_TABS.map((tab, idx) => {
        const Icon = tab.icon;
        const selectedTab = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            id={`resume-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selectedTab}
            aria-controls={`resume-panel-${tab.id}`}
            tabIndex={selectedTab ? 0 : -1}
            onClick={() => selectTab(tab.id)}
            onKeyDown={(e) => handleTabKeyDown(e, idx)}
            className={`inline-flex items-center gap-2 px-3.5 py-2.5 text-[13px] font-medium whitespace-nowrap border-b-2 transition-colors duration-150 cursor-pointer ${
              selectedTab
                ? "border-[var(--signal)] text-[var(--ink)]"
                : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)] hover:border-[var(--border-strong)]"
            }`}
          >
            <Icon
              className={`w-3.5 h-3.5 shrink-0 ${
                selectedTab ? "text-[var(--signal)]" : "text-[var(--ink-muted)]"
              }`}
              aria-hidden="true"
            />
            <span>{tab.label}</span>
          </button>
        );
      })}
    </div>
  );

  return (
    <AppShell
      title="Resume profile"
      subtitle="Single source of truth for InfraHireJobs 65%+ job matching and grounded Resume Forge tailoring"
      tabs={headerTabs}
      actions={
        <>
          {profiles.length > 1 && (
            <Select
              aria-label="Select saved resume profile"
              value={selected?.id ?? ""}
              onChange={(e) => {
                const found = profiles.find((p) => p.id === e.target.value);
                if (found) {
                  setSelected(found);
                  setDirty(false);
                }
              }}
              className="w-48 h-8 text-xs"
            >
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.basics.name || p.id} (v{p.version}{p.is_active ? " · Active" : ""})
                </option>
              ))}
            </Select>
          )}
          {dirty && (
            <span className="px-2.5 py-1 rounded-full bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)] text-xs font-medium">
              Unsaved edits
            </span>
          )}
          <Button variant="secondary" size="sm" onClick={openImportDialog}>
            <Upload className="w-3.5 h-3.5" />
            Import resume
          </Button>
          <Button variant="secondary" size="sm" disabled={rescoring} onClick={handleRescore}>
            <RefreshCw className={`w-3.5 h-3.5 ${rescoring ? "animate-spin" : ""}`} />
            {rescoring ? "Queuing..." : "Re-score open jobs"}
          </Button>
          {selected && !selected.is_active && (
            <Button
              variant="secondary"
              size="sm"
              disabled={activating}
              onClick={handleActivateSelected}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {activating ? "Activating..." : "Set active for matching"}
            </Button>
          )}
          {selected && (
            <Button
              variant="primary"
              size="sm"
              disabled={saving}
              onClick={() => void handleSaveSelected()}
              title="Save profile (Ctrl/Cmd + S)"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save profile"}
            </Button>
          )}
        </>
      }
    >
      {err && (
        <StatusBanner tone="danger" className="mb-4">
          {err}
        </StatusBanner>
      )}

      <div className="w-full space-y-6">
        {/* Structured Editor */}
        <div className="w-full space-y-6 min-w-0">
          {loading && !selected ? (
            <Card className="p-6 space-y-4">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-4 w-72" />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            </Card>
          ) : !selected ? (
            <Card className="p-8">
              <EmptyState
                title="No resume profile selected"
                description="Import a PDF, DOCX, TXT, or JSON resume to build your verified career profile."
                action={
                  <Button variant="primary" size="sm" onClick={openImportDialog}>
                    <Upload className="w-3.5 h-3.5" />
                    Import resume
                  </Button>
                }
              />
            </Card>
          ) : (
            <div
              role="tabpanel"
              id={`resume-panel-${activeTab}`}
              aria-labelledby={`resume-tab-${activeTab}`}
              className="w-full space-y-6"
            >
              {activeTab === "basics" && (
              <Card>
                <CardHeader
                  title="Basics, contact & matching targets"
                  description={`Profile ID: ${selected.id} (v${selected.version})${
                    selected.is_active ? " • Active for InfraHireJobs 65% matching" : ""
                  }`}
                  action={
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setConfirmDeleteOpen(true)}
                    >
                      <Trash2 className="w-3.5 h-3.5 text-[var(--status-danger)]" />
                      Delete
                    </Button>
                  }
                />
                <div className="p-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <FieldLabel htmlFor="b-name">Full name</FieldLabel>
                    <Input
                      id="b-name"
                      value={selected.basics.name}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, name: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-head">Headline</FieldLabel>
                    <Input
                      id="b-head"
                      value={selected.basics.headline}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, headline: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-email">Email</FieldLabel>
                    <Input
                      id="b-email"
                      value={selected.basics.email}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, email: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-loc">Location</FieldLabel>
                    <Input
                      id="b-loc"
                      value={selected.basics.location || ""}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, location: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-phone">Phone</FieldLabel>
                    <Input
                      id="b-phone"
                      value={selected.basics.phone || ""}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, phone: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-linkedin">LinkedIn</FieldLabel>
                    <Input
                      id="b-linkedin"
                      value={selected.basics.linkedin || ""}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, linkedin: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-github">GitHub</FieldLabel>
                    <Input
                      id="b-github"
                      value={selected.basics.github || ""}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, github: e.target.value },
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-years">Years of experience (for 65% matcher)</FieldLabel>
                    <Input
                      id="b-years"
                      type="number"
                      step="0.5"
                      min="0"
                      max="50"
                      className="tabular-nums"
                      value={selected.years_of_experience ?? ""}
                      placeholder="Auto-calculated from work dates"
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          years_of_experience:
                            e.target.value === "" ? null : Number(e.target.value),
                        }))
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-titles">Target job titles (comma-separated)</FieldLabel>
                    <Input
                      id="b-titles"
                      value={(selected.target_titles ?? []).join(", ")}
                      placeholder="e.g. Backend Software Engineer, SDE II, Python Developer"
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          target_titles: e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        }))
                      }
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <FieldLabel htmlFor="b-sum">Master summary</FieldLabel>
                    <Textarea
                      id="b-sum"
                      rows={3}
                      value={selected.basics.summary || ""}
                      onChange={(e) =>
                        updateSelected((prev) => ({
                          ...prev,
                          basics: { ...prev.basics, summary: e.target.value },
                        }))
                      }
                    />
                  </div>
                </div>
              </Card>

              )}

              {activeTab === "work" && (
              <Card>
                <CardHeader
                  title={`Work experience (${selected.work.length})`}
                  description="Only bullets marked Verified can be used by the tailoring generator"
                />
                <div className="p-5 space-y-5">
                  {selected.work.map((w, wi) => (
                    <div
                      key={w.id}
                      className="rounded-[var(--radius-md)] border border-[var(--border)] p-4 space-y-3"
                    >
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Input
                          aria-label={`Job title for role ${wi + 1}`}
                          value={w.title}
                          onChange={(e) =>
                            updateSelected((prev) => ({
                              ...prev,
                              work: prev.work.map((item, idx) =>
                                idx === wi ? { ...item, title: e.target.value } : item
                              ),
                            }))
                          }
                          placeholder="Job title"
                        />
                        <Input
                          aria-label={`Company for role ${wi + 1}`}
                          value={w.company}
                          onChange={(e) =>
                            updateSelected((prev) => ({
                              ...prev,
                              work: prev.work.map((item, idx) =>
                                idx === wi ? { ...item, company: e.target.value } : item
                              ),
                            }))
                          }
                          placeholder="Company"
                        />
                      </div>

                      <div className="space-y-2">
                        {w.bullets.map((b, bi) => (
                          <div key={b.id} className="flex items-start gap-2">
                            <input
                              type="checkbox"
                              aria-label={`Mark bullet ${bi + 1} for ${w.company || "role"} as verified`}
                              className="mt-2.5 w-4 h-4 accent-[var(--signal)] cursor-pointer shrink-0"
                              checked={b.verified}
                              title="Verified fact"
                              onChange={(e) =>
                                updateSelected((prev) => ({
                                  ...prev,
                                  work: prev.work.map((item, idx) =>
                                    idx === wi
                                      ? {
                                          ...item,
                                          bullets: item.bullets.map((bul, bIdx) =>
                                            bIdx === bi
                                              ? { ...bul, verified: e.target.checked }
                                              : bul
                                          ),
                                        }
                                      : item
                                  ),
                                }))
                              }
                            />
                            <Textarea
                              aria-label={`Bullet ${bi + 1} text`}
                              rows={2}
                              value={b.text}
                              onChange={(e) =>
                                updateSelected((prev) => ({
                                  ...prev,
                                  work: prev.work.map((item, idx) =>
                                    idx === wi
                                      ? {
                                          ...item,
                                          bullets: item.bullets.map((bul, bIdx) =>
                                            bIdx === bi ? { ...bul, text: e.target.value } : bul
                                          ),
                                        }
                                      : item
                                  ),
                                }))
                              }
                            />
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => removeWorkBullet(wi, bi)}
                              aria-label={`Remove bullet ${bi + 1}`}
                              className="px-2 mt-1 shrink-0"
                            >
                              <Trash2 className="w-3.5 h-3.5 text-[var(--ink-muted)] hover:text-[var(--status-danger)]" />
                            </Button>
                          </div>
                        ))}
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          onClick={() => addWorkBullet(wi)}
                        >
                          <Plus className="w-3.5 h-3.5" />
                          Add bullet
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>

              )}

              {activeTab === "skills" && (
              <Card>
                <CardHeader
                  title={`Skill groups (${selected.skills.length})`}
                  description="Comma-separated verified skills per category"
                  action={
                    <Button type="button" variant="secondary" size="sm" onClick={addSkillGroup}>
                      <Plus className="w-3.5 h-3.5" />
                      Add group
                    </Button>
                  }
                />
                <div className="p-5 space-y-3">
                  {selected.skills.map((g, gi) => (
                    <div
                      key={`${g.category}-${gi}`}
                      className="grid grid-cols-1 sm:grid-cols-[1fr_2fr_auto] gap-2 items-center"
                    >
                      <Input
                        aria-label={`Skill category ${gi + 1}`}
                        value={g.category}
                        onChange={(e) =>
                          updateSelected((prev) => ({
                            ...prev,
                            skills: prev.skills.map((item, idx) =>
                              idx === gi ? { ...item, category: e.target.value } : item
                            ),
                          }))
                        }
                      />
                      <Input
                        aria-label={`Skills in ${g.category}`}
                        value={g.items.join(", ")}
                        onChange={(e) =>
                          updateSelected((prev) => ({
                            ...prev,
                            skills: prev.skills.map((item, idx) =>
                              idx === gi
                                ? {
                                    ...item,
                                    items: e.target.value
                                      .split(",")
                                      .map((s) => s.trim())
                                      .filter(Boolean),
                                  }
                                : item
                            ),
                          }))
                        }
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeSkillGroup(gi)}
                        aria-label={`Remove skill group ${g.category}`}
                        className="px-2"
                      >
                        <Trash2 className="w-3.5 h-3.5 text-[var(--ink-muted)] hover:text-[var(--status-danger)]" />
                      </Button>
                    </div>
                  ))}
                </div>
              </Card>

              )}

              {activeTab === "education" && (
              <>
              {(selected.education?.length ?? 0) > 0 && (
                <Card>
                  <CardHeader
                    title={`Education (${selected.education.length})`}
                    description="Extracted degrees, institutions, dates, and scores"
                  />
                  <div className="p-5 space-y-3 text-xs">
                    {selected.education.map((ed) => (
                      <div
                        key={ed.id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 flex flex-wrap items-center justify-between gap-2"
                      >
                        <div>
                          <div className="font-semibold text-[var(--ink)]">{ed.institution}</div>
                          <div className="text-[var(--ink-secondary)]">
                            {[ed.degree, ed.field, ed.score].filter(Boolean).join(" • ")}
                          </div>
                        </div>
                        <div className="text-[var(--ink-muted)] font-mono tabular-nums">
                          {[ed.start_date, ed.end_date].filter(Boolean).join(" – ")}
                        </div>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              {((selected.certifications?.length ?? 0) > 0 ||
                (selected.awards?.length ?? 0) > 0) && (
                <Card>
                  <CardHeader
                    title="Certifications & awards"
                    description="Verified credentials and recognition extracted from your resume"
                  />
                  <div className="p-5 space-y-3 text-xs">
                    {(selected.certifications?.length ?? 0) > 0 && (
                      <div>
                        <div className="font-semibold text-[var(--ink)] mb-1">Certifications</div>
                        <ul className="list-disc pl-5 space-y-1 text-[var(--ink-secondary)]">
                          {selected.certifications!.map((c, idx) => (
                            <li key={`cert-${idx}`}>{c}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {(selected.awards?.length ?? 0) > 0 && (
                      <div>
                        <div className="font-semibold text-[var(--ink)] mb-1">Awards</div>
                        <ul className="list-disc pl-5 space-y-1 text-[var(--ink-secondary)]">
                          {selected.awards!.map((a, idx) => (
                            <li key={`award-${idx}`}>{a}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </Card>
              )}
              </>
              )}
            </div>
          )}
        </div>
      </div>

      <Dialog
        open={importOpen}
        onClose={() => {
          if (!importing) setImportOpen(false);
        }}
        title="Import resume"
        description="Upload PDF, DOCX, or TXT, or paste resume text or VerifiedCareerProfile JSON."
        maxWidth="max-w-xl"
      >
        <form onSubmit={handleImport} className="space-y-4">
          {importErr && <StatusBanner tone="danger">{importErr}</StatusBanner>}

          <div>
            <FieldLabel htmlFor="imp-name">Candidate name (optional)</FieldLabel>
            <Input
              id="imp-name"
              value={candidateName}
              onChange={(e) => setCandidateName(e.target.value)}
              placeholder="Override parsed name"
            />
          </div>

          <div>
            <FieldLabel>Resume file (PDF, DOCX, TXT, MD, or JSON)</FieldLabel>
            {uploadedFile ? (
              <div className="flex items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--signal-border)] bg-[var(--signal-soft)] px-3.5 py-2.5">
                <div className="flex items-center gap-2.5 min-w-0">
                  <FileText className="w-4 h-4 text-[var(--signal)] shrink-0" aria-hidden="true" />
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-[var(--ink)] truncate">
                      {uploadedFile.name}
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)] tabular-nums">
                      {Math.max(1, Math.round(uploadedFile.size / 1024))} KB
                    </div>
                  </div>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setUploadedFile(null)}
                  aria-label="Clear uploaded file"
                  className="px-2 shrink-0"
                >
                  <X className="w-3.5 h-3.5" />
                </Button>
              </div>
            ) : (
              <label className="flex flex-col items-center justify-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--control-bg)] hover:bg-[var(--surface-subtle)] px-4 py-6 text-center cursor-pointer transition-colors duration-150">
                <span className="w-10 h-10 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] flex items-center justify-center text-[var(--signal)] shadow-[var(--shadow-xs)]">
                  <Upload className="w-4 h-4" aria-hidden="true" />
                </span>
                <span className="text-xs font-medium text-[var(--ink)]">
                  Choose PDF / DOCX / TXT
                </span>
                <span className="text-[11px] text-[var(--ink-muted)]">
                  Supports .pdf, .docx, .txt, .md, and .json
                </span>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md,.json"
                  className="sr-only"
                  onChange={handleFileSelect}
                />
              </label>
            )}
          </div>

          {!uploadedFile && (
            <div>
              <FieldLabel htmlFor="imp-raw">Or paste resume text / JSON</FieldLabel>
              <Textarea
                id="imp-raw"
                rows={5}
                value={rawImport}
                onChange={(e) => setRawImport(e.target.value)}
                placeholder="Paste raw resume text or VerifiedCareerProfile JSON..."
              />
            </div>
          )}

          <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--control-bg)] p-3.5 space-y-2.5">
            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={autoVerify}
                onChange={(e) => setAutoVerify(e.target.checked)}
                className="accent-[var(--signal)] w-4 h-4"
              />
              Mark imported bullets as verified
            </label>

            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={analyzeWithLLM}
                onChange={(e) => setAnalyzeWithLLM(e.target.checked)}
                className="accent-[var(--signal)] w-4 h-4"
              />
              Extract structure with configured LLM
            </label>

            {analyzeWithLLM && (health?.available_models?.length ?? 0) > 0 && (
              <div className="pt-1.5 space-y-1.5">
                <FieldLabel htmlFor="imp-model" className="mb-0">
                  Extraction model
                </FieldLabel>
                <Select
                  id="imp-model"
                  aria-label="LLM model for resume extraction"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  {health?.models && health.models.length > 0 ? (
                    <>
                      {health.models.some((m) => m.has_api_key) && (
                        <optgroup label="Ready (API key configured / local)">
                          {health.models
                            .filter((m) => m.has_api_key)
                            .map((m) => (
                              <option key={`${m.provider}:${m.model}`} value={m.model}>
                                {m.model} ({m.provider})
                              </option>
                            ))}
                        </optgroup>
                      )}
                      {health.models.some((m) => !m.has_api_key) && (
                        <optgroup label="Missing API key">
                          {health.models
                            .filter((m) => !m.has_api_key)
                            .map((m) => (
                              <option key={`${m.provider}:${m.model}`} value={m.model}>
                                {m.model} ({m.provider} • no key)
                              </option>
                            ))}
                        </optgroup>
                      )}
                    </>
                  ) : (
                    health!.available_models.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))
                  )}
                </Select>
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--border)]">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setImportOpen(false)}
              disabled={importing}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={importing}>
              <Plus className="w-4 h-4" />
              {importing
                ? analyzeWithLLM
                  ? "Extracting with AI..."
                  : "Importing..."
                : "Import & activate profile"}
            </Button>
          </div>
        </form>
      </Dialog>

      <ConfirmDialog
        open={confirmDeleteOpen}
        onClose={() => setConfirmDeleteOpen(false)}
        onConfirm={handleConfirmDelete}
        title={`Delete "${selected?.basics.name || selected?.id || "profile"}"?`}
        description="This permanently removes this verified career profile. Existing tailoring runs will keep their snapshots."
        confirmLabel="Delete profile"
        tone="danger"
        busy={deleting}
      />
    </AppShell>
  );
}
