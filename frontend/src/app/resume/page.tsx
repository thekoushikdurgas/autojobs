"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Save, Upload } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  FieldLabel,
  Input,
  StatusBanner,
  StatusPill,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import type { ResumeProfile } from "@/lib/types";

export default function ResumePage() {
  const [versions, setVersions] = useState<ResumeProfile[]>([]);
  const [skillsText, setSkillsText] = useState("");
  const [titlesText, setTitlesText] = useState("");
  const [respText, setRespText] = useState("");
  const [educationText, setEducationText] = useState("");
  const [years, setYears] = useState("2.5");
  const [rawText, setRawText] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function load() {
    const list = await apiFetch<ResumeProfile[]>("/api/v1/resume/versions");
    setVersions(list);
    const active = list.find((v) => v.is_active) || list[0];
    if (active) {
      setSkillsText(active.skills_json.join(", "));
      setTitlesText(active.target_titles_json.join(", "));
      setRespText(active.responsibilities_json.join("\n"));
      setEducationText((active.education_json || []).join("\n"));
      setYears(String(active.years_of_experience));
      setRawText(active.raw_text);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    setSaving(true);
    try {
      await apiFetch("/api/v1/resume", {
        method: "POST",
        body: JSON.stringify({
          raw_text: rawText,
          skills: skillsText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          target_titles: titlesText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          responsibilities: respText
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
          years_of_experience: Number(years) || 2.0,
          education: educationText
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      setMsg("Saved new resume profile version.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to save resume profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleActivate(profileId: number, version: number) {
    setErr(null);
    await apiFetch(`/api/v1/resume/${profileId}/activate`, { method: "POST" });
    setMsg(`Activated resume profile Version ${version}.`);
    await load();
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setMsg(null);
    setErr(null);
    try {
      await apiFetch("/api/v1/resume/upload", { method: "POST", body: fd });
      setMsg(`Uploaded ${file.name} as a new profile version.`);
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Upload failed.");
    } finally {
      e.target.value = "";
    }
  }

  async function handleRescore() {
    setErr(null);
    await apiFetch("/api/v1/resume/rescore", { method: "POST" });
    setMsg("Queued background re-scoring of all open jobs against the active resume version.");
  }

  return (
    <AppShell
      title="Resume profile"
      subtitle="Upload a PDF, DOCX, or TXT resume or refine structured skills, titles, and responsibilities"
      actions={
        <>
          <label className={buttonClasses("secondary", "sm")}>
            <Upload className="w-3.5 h-3.5" />
            Upload resume
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md"
              className="hidden"
              onChange={handleUpload}
            />
          </label>
          <Button variant="primary" size="sm" onClick={handleRescore}>
            <RefreshCw className="w-3.5 h-3.5" />
            Re-score open jobs
          </Button>
        </>
      }
    >
      {msg && (
        <StatusBanner tone="ok" className="mb-5">
          {msg}
        </StatusBanner>
      )}
      {err && (
        <StatusBanner tone="danger" className="mb-5">
          {err}
        </StatusBanner>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Structured profile editor"
            description="Saving creates an immutable new version used for explainable job scoring"
          />
          <form onSubmit={handleSave} className="p-6 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <FieldLabel htmlFor="res-years">Years of experience</FieldLabel>
                <Input
                  id="res-years"
                  type="number"
                  step="0.5"
                  min="0"
                  max="50"
                  value={years}
                  onChange={(e) => setYears(e.target.value)}
                  className="tabular-nums"
                />
              </div>
              <div>
                <FieldLabel htmlFor="res-titles">Target job titles (comma-separated)</FieldLabel>
                <Input
                  id="res-titles"
                  value={titlesText}
                  onChange={(e) => setTitlesText(e.target.value)}
                />
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="res-skills">Technical skills (comma-separated)</FieldLabel>
              <Textarea
                id="res-skills"
                rows={3}
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="res-resp">Key responsibilities (one per line)</FieldLabel>
              <Textarea
                id="res-resp"
                rows={5}
                value={respText}
                onChange={(e) => setRespText(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="res-edu">Education (one per line)</FieldLabel>
              <Textarea
                id="res-edu"
                rows={2}
                value={educationText}
                onChange={(e) => setEducationText(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="res-raw">Raw resume text</FieldLabel>
              <Textarea
                id="res-raw"
                rows={5}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                className="font-mono text-xs"
              />
            </div>

            <div className="pt-1">
              <Button type="submit" variant="primary" disabled={saving}>
                <Save className="w-4 h-4" />
                {saving ? "Saving..." : "Save as new version"}
              </Button>
            </div>
          </form>
        </Card>

        <Card className="lg:sticky lg:top-24">
          <CardHeader
            title="Profile version history"
            description={`${versions.length} saved version${versions.length === 1 ? "" : "s"}`}
          />
          <div className="p-5 space-y-3 text-sm">
            {versions.length === 0 ? (
              <EmptyState
                title="No resume versions yet"
                description="Upload a resume file or save the form to create Version 1."
              />
            ) : (
              versions.map((v) => (
                <div
                  key={v.id}
                  className={`rounded-[var(--radius-md)] border p-3.5 transition-colors ${v.is_active
                      ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/70"
                      : "border-[var(--border)] bg-[var(--surface)]"
                    }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--ink)] tabular-nums">
                      Version {v.version}
                    </span>
                    {v.is_active ? (
                      <StatusPill status="active" />
                    ) : (
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => handleActivate(v.id, v.version)}
                        className="px-2.5 py-1 text-xs"
                      >
                        Activate
                      </Button>
                    )}
                  </div>
                  <div className="text-xs text-[var(--ink-secondary)] mt-1.5 tabular-nums">
                    {v.filename || "Manual edit"} / {v.skills_json.length} skills /{" "}
                    {v.years_of_experience} yrs
                  </div>
                  <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-1 tabular-nums">
                    {formatIST(v.created_at)}
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
