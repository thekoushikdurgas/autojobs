"use client";

import { useEffect, useState } from "react";
import { Plus, RefreshCw, Save, Trash2, Upload } from "lucide-react";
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
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { ForgeHealthResponse, VerifiedCareerProfile } from "@/lib/forge-types";

export default function VerifiedProfilesPage() {
  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [selected, setSelected] = useState<VerifiedCareerProfile | null>(null);
  const [health, setHealth] = useState<ForgeHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [syncingAutojobs, setSyncingAutojobs] = useState(false);
  const [importing, setImporting] = useState(false);

  const [rawImport, setRawImport] = useState("");
  const [candidateName, setCandidateName] = useState("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [analyzeWithLLM, setAnalyzeWithLLM] = useState(false);
  const [autoVerify, setAutoVerify] = useState(true);
  const [model, setModel] = useState("");

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function loadAll(preferredId?: string) {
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
        setModel((prev) => prev || h.default_model || "");
      }
      if (list.length > 0) {
        const match = preferredId ? list.find((p) => p.id === preferredId) : list[0];
        setSelected(match ?? list[0]);
      } else {
        setSelected(null);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load verified profiles");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setErr(null);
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
      setErr("Upload a PDF/DOCX/TXT resume or paste text/JSON to import.");
      return;
    }
    setImporting(true);
    setErr(null);
    setMsg(null);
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
      await loadAll(created.id);
      setMsg(`Imported verified profile "${created.basics.name || created.id}".`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Import failed");
    } finally {
      setImporting(false);
    }
  }

  async function handleSaveSelected() {
    if (!selected) return;
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      const saved = await forgeApi.saveProfile(selected.id, selected);
      await loadAll(saved.id);
      setMsg(`Saved profile "${saved.basics.name}" (v${saved.version}).`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteSelected() {
    if (!selected) return;
    if (!window.confirm(`Delete verified profile "${selected.basics.name || selected.id}"?`)) {
      return;
    }
    setErr(null);
    setMsg(null);
    try {
      await forgeApi.deleteProfile(selected.id);
      await loadAll();
      setMsg("Profile deleted.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Delete failed");
    }
  }

  async function handleSyncToAutojobs() {
    if (!selected) return;
    setSyncingAutojobs(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await forgeApi.syncProfileToAutojobs(selected.id);
      setMsg(
        `Synced to AutoJobs Resume Profile v${res.autojobs_resume_version} (${res.skills_count} skills active for job scoring).`
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Sync to AutoJobs failed");
    } finally {
      setSyncingAutojobs(false);
    }
  }

  function addWorkBullet(workIdx: number) {
    if (!selected) return;
    const copy = structuredClone(selected);
    const entry = copy.work[workIdx];
    entry.bullets.push({
      id: `b-${Date.now()}`,
      entry_id: entry.id,
      text: "",
      verified: true,
    });
    setSelected(copy);
  }

  return (
    <AppShell
      title="Verified career profiles"
      subtitle="Ground-truth work history, projects, skills, and verified bullets used by Resume Forge"
      actions={
        selected && (
          <>
            <Button
              variant="secondary"
              size="sm"
              disabled={syncingAutojobs}
              onClick={handleSyncToAutojobs}
            >
              <RefreshCw className="w-3.5 h-3.5" />
              {syncingAutojobs ? "Syncing..." : "Sync to AutoJobs matcher"}
            </Button>
            <Button variant="primary" size="sm" disabled={saving} onClick={handleSaveSelected}>
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save profile"}
            </Button>
          </>
        )
      }
    >
      {msg && (
        <StatusBanner tone="ok" className="mb-4">
          {msg}
        </StatusBanner>
      )}
      {err && (
        <StatusBanner tone="danger" className="mb-4">
          {err}
        </StatusBanner>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        {/* Left: Import & Selector */}
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="Import resume"
              description="Upload PDF/DOCX/TXT or paste resume text or VerifiedCareerProfile JSON"
            />
            <form onSubmit={handleImport} className="p-5 space-y-3.5">
              <div>
                <FieldLabel htmlFor="imp-name">Candidate name (optional)</FieldLabel>
                <Input
                  id="imp-name"
                  value={candidateName}
                  onChange={(e) => setCandidateName(e.target.value)}
                  placeholder="Override parsed name"
                />
              </div>

              <div className="flex items-center justify-between gap-2">
                <label className={buttonClasses("secondary", "sm")}>
                  <Upload className="w-3.5 h-3.5" />
                  {uploadedFile ? uploadedFile.name : "Choose PDF / DOCX / TXT"}
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.md,.json"
                    className="hidden"
                    onChange={handleFileSelect}
                  />
                </label>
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

              <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoVerify}
                  onChange={(e) => setAutoVerify(e.target.checked)}
                />
                Mark imported bullets as verified
              </label>

              <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={analyzeWithLLM}
                  onChange={(e) => setAnalyzeWithLLM(e.target.checked)}
                />
                Extract structure with configured LLM
              </label>

              {analyzeWithLLM && (health?.available_models?.length ?? 0) > 0 && (
                <Select value={model} onChange={(e) => setModel(e.target.value)}>
                  {health!.available_models.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </Select>
              )}

              <Button type="submit" variant="primary" disabled={importing} className="w-full">
                <Plus className="w-4 h-4" />
                {importing ? "Importing..." : "Import verified profile"}
              </Button>
            </form>
          </Card>

          <Card>
            <CardHeader
              title={`Saved profiles (${profiles.length})`}
              description={loading ? "Loading..." : "Select a profile to edit"}
            />
            <div className="p-4 space-y-2">
              {profiles.length === 0 ? (
                <p className="text-xs text-[var(--ink-muted)]">No verified profiles yet.</p>
              ) : (
                profiles.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setSelected(p)}
                    className={`w-full text-left rounded-[var(--radius-md)] border px-3 py-2.5 text-xs transition-colors cursor-pointer ${
                      selected?.id === p.id
                        ? "border-[var(--signal-border)] bg-[var(--signal-soft)]"
                        : "border-[var(--border)] hover:bg-[var(--surface-subtle)]"
                    }`}
                  >
                    <div className="font-semibold text-[var(--ink)]">
                      {p.basics.name || p.id}
                    </div>
                    <div className="text-[var(--ink-muted)] mt-0.5">
                      v{p.version} • {p.work?.length ?? 0} roles • {p.skills?.length ?? 0} skill groups
                    </div>
                  </button>
                ))
              )}
            </div>
          </Card>
        </div>

        {/* Right: Structured Editor */}
        <div className="lg:col-span-2 space-y-6">
          {!selected ? (
            <Card className="p-8">
              <EmptyState
                title="No verified profile selected"
                description="Import a PDF, DOCX, TXT, or JSON resume on the left to build your verified career profile."
              />
            </Card>
          ) : (
            <>
              <Card>
                <CardHeader
                  title="Basics & contact"
                  description={`Profile ID: ${selected.id} (v${selected.version})`}
                  action={
                    <Button variant="ghost" size="sm" onClick={handleDeleteSelected}>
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
                        setSelected({
                          ...selected,
                          basics: { ...selected.basics, name: e.target.value },
                        })
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-head">Headline</FieldLabel>
                    <Input
                      id="b-head"
                      value={selected.basics.headline}
                      onChange={(e) =>
                        setSelected({
                          ...selected,
                          basics: { ...selected.basics, headline: e.target.value },
                        })
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-email">Email</FieldLabel>
                    <Input
                      id="b-email"
                      value={selected.basics.email}
                      onChange={(e) =>
                        setSelected({
                          ...selected,
                          basics: { ...selected.basics, email: e.target.value },
                        })
                      }
                    />
                  </div>
                  <div>
                    <FieldLabel htmlFor="b-loc">Location</FieldLabel>
                    <Input
                      id="b-loc"
                      value={selected.basics.location || ""}
                      onChange={(e) =>
                        setSelected({
                          ...selected,
                          basics: { ...selected.basics, location: e.target.value },
                        })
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
                        setSelected({
                          ...selected,
                          basics: { ...selected.basics, summary: e.target.value },
                        })
                      }
                    />
                  </div>
                </div>
              </Card>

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
                          value={w.title}
                          onChange={(e) => {
                            const copy = structuredClone(selected);
                            copy.work[wi].title = e.target.value;
                            setSelected(copy);
                          }}
                          placeholder="Job title"
                        />
                        <Input
                          value={w.company}
                          onChange={(e) => {
                            const copy = structuredClone(selected);
                            copy.work[wi].company = e.target.value;
                            setSelected(copy);
                          }}
                          placeholder="Company"
                        />
                      </div>

                      <div className="space-y-2">
                        {w.bullets.map((b, bi) => (
                          <div key={b.id} className="flex items-start gap-2">
                            <input
                              type="checkbox"
                              className="mt-2.5"
                              checked={b.verified}
                              title="Verified fact"
                              onChange={(e) => {
                                const copy = structuredClone(selected);
                                copy.work[wi].bullets[bi].verified = e.target.checked;
                                setSelected(copy);
                              }}
                            />
                            <Textarea
                              rows={2}
                              value={b.text}
                              onChange={(e) => {
                                const copy = structuredClone(selected);
                                copy.work[wi].bullets[bi].text = e.target.value;
                                setSelected(copy);
                              }}
                            />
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

              <Card>
                <CardHeader
                  title={`Skill groups (${selected.skills.length})`}
                  description="Comma-separated verified skills per category"
                />
                <div className="p-5 space-y-3">
                  {selected.skills.map((g, gi) => (
                    <div key={`${g.category}-${gi}`} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <Input
                        value={g.category}
                        onChange={(e) => {
                          const copy = structuredClone(selected);
                          copy.skills[gi].category = e.target.value;
                          setSelected(copy);
                        }}
                      />
                      <Input
                        className="sm:col-span-2"
                        value={g.items.join(", ")}
                        onChange={(e) => {
                          const copy = structuredClone(selected);
                          copy.skills[gi].items = e.target.value
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean);
                          setSelected(copy);
                        }}
                      />
                    </div>
                  ))}
                </div>
              </Card>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
