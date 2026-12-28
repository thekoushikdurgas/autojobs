"use client";

import { useEffect, useState } from "react";
import {
  Bell,
  Eye,
  EyeOff,
  Mail,
  RefreshCw,
  Save,
  Send,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { ForgeLLMSettingsCard } from "@/components/forge/ForgeLLMSettingsCard";
import { GmailAccountsCard } from "@/components/outreach/GmailAccountsCard";
import { ConfirmDialog } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  Select,
  Skeleton,
  StatusBanner,
  StatusPill,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthOrFetch } from "@/lib/auth";
import type { AppSettings } from "@/lib/types";

type SettingsTab = "monitoring" | "telegram" | "llm" | "gmail";

const SETTINGS_TABS: Array<{
  id: SettingsTab;
  label: string;
  icon: typeof SlidersHorizontal;
}> = [
  { id: "monitoring", label: "Monitoring & Scoring", icon: SlidersHorizontal },
  { id: "telegram", label: "Telegram", icon: Bell },
  { id: "llm", label: "Resume Forge LLM", icon: Sparkles },
  { id: "gmail", label: "Gmail Accounts", icon: Mail },
];

function isSettingsTab(value: string | null): value is SettingsTab {
  return SETTINGS_TABS.some((t) => t.id === value);
}

export default function SettingsPage() {
  const { isAdmin } = useAuthOrFetch();
  const [activeTab, setActiveTab] = useState<SettingsTab>("monitoring");
  const [cfg, setCfg] = useState<AppSettings | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [customLocText, setCustomLocText] = useState("");
  const [telegramToken, setTelegramToken] = useState("");
  const [telegramChatId, setTelegramChatId] = useState("");
  const [showToken, setShowToken] = useState(false);
  const [testingTelegram, setTestingTelegram] = useState(false);
  const [clearingTelegram, setClearingTelegram] = useState(false);
  const [confirmClearTg, setConfirmClearTg] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const param = new URLSearchParams(window.location.search).get("tab");
    if (isSettingsTab(param)) {
      setActiveTab(param);
    }
  }, []);

  function selectTab(tab: SettingsTab) {
    setActiveTab(tab);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", tab);
    window.history.replaceState(null, "", url.toString());
  }

  useEffect(() => {
    apiFetch<AppSettings>("/api/v1/settings")
      .then((loaded) => {
        setCfg(loaded);
        setCustomLocText((loaded.location_policy.custom_allowed_locations || []).join(", "));
        setTelegramChatId(loaded.telegram?.telegram_chat_id || "");
      })
      .catch((error) => {
        setLoadErr(
          error instanceof ApiError ? error.message : "Could not load application settings."
        );
      });
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!cfg) return;
    setSaving(true);
    const payload: Record<string, unknown> = {
      match_threshold: cfg.match_threshold,
      score_weights: cfg.score_weights,
      notify_on_material_update: cfg.notify_on_material_update,
      notify_on_tailoring_complete: cfg.notify_on_tailoring_complete ?? true,
      display_timezone: cfg.display_timezone,
    };
    if (isAdmin) {
      payload.monitoring_interval_seconds = cfg.monitoring_interval_seconds;
      payload.closure_confirmation_runs = cfg.closure_confirmation_runs;
      payload.telegram_bot_commands_enabled = cfg.telegram_bot_commands_enabled ?? true;
      payload.location_policy = {
        ...cfg.location_policy,
        custom_allowed_locations: customLocText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      };
    }
    const trimmedToken = telegramToken.trim();
    if (trimmedToken) {
      payload.telegram_bot_token = trimmedToken;
    }
    const trimmedChatId = telegramChatId.trim();
    if (trimmedChatId && trimmedChatId !== (cfg.telegram?.telegram_chat_id || "")) {
      payload.telegram_chat_id = trimmedChatId;
    }
    try {
      const updated = await apiFetch<AppSettings>("/api/v1/settings", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setCustomLocText((updated.location_policy.custom_allowed_locations || []).join(", "));
      setTelegramChatId(updated.telegram?.telegram_chat_id || "");
      setTelegramToken("");
      setShowToken(false);
      toast.success("Settings saved.");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleTestTelegram() {
    setTestingTelegram(true);
    try {
      await apiFetch("/api/v1/notifications/test", { method: "POST" });
      toast.success("Test Telegram alert sent successfully.");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "Failed to send test Telegram alert."
      );
    } finally {
      setTestingTelegram(false);
    }
  }

  async function handleClearTelegram() {
    setClearingTelegram(true);
    try {
      const updated = await apiFetch<AppSettings>("/api/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({
          clear_telegram_bot_token: true,
          clear_telegram_chat_id: true,
        }),
      });
      setCfg(updated);
      setTelegramToken("");
      setTelegramChatId(updated.telegram?.telegram_chat_id || "");
      setShowToken(false);
      setConfirmClearTg(false);
      toast.success(
        "Cleared saved Telegram overrides. Environment defaults will be used if configured."
      );
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "Failed to clear Telegram credentials."
      );
    } finally {
      setClearingTelegram(false);
    }
  }

  async function handleRescore() {
    try {
      await apiFetch("/api/v1/resume/rescore", { method: "POST" });
      toast.success("Queued background re-scoring of all open jobs with updated settings.");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Failed to queue re-scoring.");
    }
  }

  const weightSum = cfg
    ? cfg.score_weights.skills +
    cfg.score_weights.responsibilities +
    cfg.score_weights.experience +
    cfg.score_weights.title
    : 1;
  const weightSumValid = Math.abs(weightSum - 1.0) <= 0.01;

  const activeTabMeta = SETTINGS_TABS.find((t) => t.id === activeTab);

  function handleTabKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const nextIdx =
      e.key === "ArrowRight"
        ? (idx + 1) % SETTINGS_TABS.length
        : (idx - 1 + SETTINGS_TABS.length) % SETTINGS_TABS.length;
    const nextTab = SETTINGS_TABS[nextIdx];
    selectTab(nextTab.id);
    document.getElementById(`settings-tab-${nextTab.id}`)?.focus();
  }

  const headerTabs = (
    <div
      role="tablist"
      aria-label="Settings sections"
      className="flex items-center gap-1 overflow-x-auto -mb-px"
    >
      {SETTINGS_TABS.map((tab, idx) => {
        const Icon = tab.icon;
        const selected = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            id={`settings-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`settings-panel-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => selectTab(tab.id)}
            onKeyDown={(e) => handleTabKeyDown(e, idx)}
            className={`inline-flex items-center gap-2 px-3.5 py-2.5 text-[13px] font-medium whitespace-nowrap border-b-2 transition-colors duration-150 cursor-pointer ${
              selected
                ? "border-[var(--signal)] text-[var(--ink)]"
                : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)] hover:border-[var(--border-strong)]"
            }`}
          >
            <Icon
              className={`w-3.5 h-3.5 shrink-0 ${
                selected ? "text-[var(--signal)]" : "text-[var(--ink-muted)]"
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
      title="Settings"
      subtitle="Configure monitoring interval, location policy, match threshold, and scoring weights"
      tabs={headerTabs}
    >
      <div className="w-full space-y-6">
        {(activeTab === "monitoring" || activeTab === "telegram") && (
          <div
            role="tabpanel"
            id={`settings-panel-${activeTab}`}
            aria-labelledby={`settings-tab-${activeTabMeta?.id}`}
            className="w-full space-y-6"
          >
            {loadErr && <StatusBanner tone="danger">{loadErr}</StatusBanner>}

            {!cfg && !loadErr ? (
              <div className="space-y-6">
                {Array.from({ length: 2 }).map((_, idx) => (
                  <Card key={idx} className="p-6 space-y-4">
                    <Skeleton className="h-5 w-48" />
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                      <Skeleton className="h-10 w-full" />
                      <Skeleton className="h-10 w-full" />
                      <Skeleton className="h-10 w-full" />
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              cfg && (
                <form onSubmit={handleSave} className="w-full space-y-6">
                  {activeTab === "monitoring" && (
                    <>
                      <Card>
                        <CardHeader
                          title={isAdmin ? "Monitoring and thresholds" : "Matching and alert preferences"}
                          description={
                            isAdmin
                              ? "Polling cadence, match alert threshold, and closure confirmation policy"
                              : "Your personal match alert threshold and display timezone"
                          }
                        />
                        <div className="p-6">
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                            {isAdmin && (
                              <div>
                                <FieldLabel htmlFor="set-interval">Global interval (seconds)</FieldLabel>
                                <Input
                                  id="set-interval"
                                  type="number"
                                  min={60}
                                  max={86400}
                                  value={cfg.monitoring_interval_seconds}
                                  onChange={(e) =>
                                    setCfg({ ...cfg, monitoring_interval_seconds: Number(e.target.value) })
                                  }
                                  className="tabular-nums"
                                />
                              </div>
                            )}
                            <div>
                              <FieldLabel htmlFor="set-threshold">Match threshold (%)</FieldLabel>
                              <Input
                                id="set-threshold"
                                type="number"
                                min={0}
                                max={100}
                                value={cfg.match_threshold}
                                onChange={(e) =>
                                  setCfg({ ...cfg, match_threshold: Number(e.target.value) })
                                }
                                className="tabular-nums"
                              />
                            </div>
                            {isAdmin ? (
                              <div>
                                <FieldLabel htmlFor="set-closure">Closure confirm runs</FieldLabel>
                                <Input
                                  id="set-closure"
                                  type="number"
                                  min={1}
                                  max={20}
                                  value={cfg.closure_confirmation_runs}
                                  onChange={(e) =>
                                    setCfg({ ...cfg, closure_confirmation_runs: Number(e.target.value) })
                                  }
                                  className="tabular-nums"
                                />
                              </div>
                            ) : (
                              <div>
                                <FieldLabel htmlFor="set-tz">Display timezone (IANA)</FieldLabel>
                                <Select
                                  id="set-tz"
                                  value={cfg.display_timezone}
                                  onChange={(e) => setCfg({ ...cfg, display_timezone: e.target.value })}
                                  className="font-mono text-xs"
                                >
                                  {!["Asia/Kolkata", "UTC", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Asia/Singapore"].includes(cfg.display_timezone) && (
                                    <option value={cfg.display_timezone}>{cfg.display_timezone}</option>
                                  )}
                                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                                  <option value="UTC">UTC</option>
                                  <option value="America/New_York">America/New_York (ET)</option>
                                  <option value="America/Chicago">America/Chicago (CT)</option>
                                  <option value="America/Los_Angeles">America/Los_Angeles (PT)</option>
                                  <option value="Europe/London">Europe/London (GMT/BST)</option>
                                  <option value="Europe/Berlin">Europe/Berlin (CET)</option>
                                  <option value="Asia/Singapore">Asia/Singapore (SGT)</option>
                                </Select>
                              </div>
                            )}
                          </div>
                        </div>
                      </Card>
                    </>
                  )}

                  {activeTab === "telegram" && (
                    <>
                      <Card>
                        <CardHeader
                          title="Telegram alerts & bot commands"
                          description="Control which events trigger Telegram notifications and interactive bot commands"
                        />
                        <div className="p-6 space-y-3">
                          <label className="flex items-center gap-2.5 text-sm text-[var(--ink-secondary)] cursor-pointer select-none">
                            <input
                              type="checkbox"
                              checked={cfg.notify_on_material_update}
                              onChange={(e) =>
                                setCfg({ ...cfg, notify_on_material_update: e.target.checked })
                              }
                              className="accent-[var(--signal)] w-4 h-4"
                            />
                            Send Telegram alert on material job-description updates
                          </label>
                          <label className="flex items-center gap-2.5 text-sm text-[var(--ink-secondary)] cursor-pointer select-none">
                            <input
                              type="checkbox"
                              checked={cfg.notify_on_tailoring_complete ?? true}
                              onChange={(e) =>
                                setCfg({ ...cfg, notify_on_tailoring_complete: e.target.checked })
                              }
                              className="accent-[var(--signal)] w-4 h-4"
                            />
                            Send tailored resume PDF &amp; LaTeX (.tex) to Telegram when a tailoring run finishes
                          </label>
                          {isAdmin && (
                            <label className="flex items-center gap-2.5 text-sm text-[var(--ink-secondary)] cursor-pointer select-none">
                              <input
                                type="checkbox"
                                checked={cfg.telegram_bot_commands_enabled ?? true}
                                onChange={(e) =>
                                  setCfg({ ...cfg, telegram_bot_commands_enabled: e.target.checked })
                                }
                                className="accent-[var(--signal)] w-4 h-4"
                              />
                              Enable interactive Telegram bot commands (/latest, /search, /job &lt;id&gt;, /tailor &lt;id&gt;, /status)
                            </label>
                          )}
                        </div>
                      </Card>

                      <Card>
                        <CardHeader
                          title="Telegram bot configuration"
                  description="Configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID for instant job alerts (encrypted at rest; overrides .env)"
                  action={
                    <StatusPill
                      status={
                        cfg.telegram?.telegram_token_configured &&
                          cfg.telegram?.telegram_chat_id_configured
                          ? "active"
                          : "error"
                      }
                      label={
                        cfg.telegram?.telegram_token_configured &&
                          cfg.telegram?.telegram_chat_id_configured
                          ? cfg.telegram.telegram_token_source === "ui" ||
                            cfg.telegram.telegram_chat_id_source === "ui"
                            ? "Configured (UI)"
                            : "Configured (Env)"
                          : "Not configured"
                      }
                    />
                  }
                />
                <div className="p-6 space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <FieldLabel htmlFor="set-tg-token">TELEGRAM_BOT_TOKEN</FieldLabel>
                      <div className="relative">
                        <Input
                          id="set-tg-token"
                          type={showToken ? "text" : "password"}
                          autoComplete="off"
                          value={telegramToken}
                          onChange={(e) => setTelegramToken(e.target.value)}
                          placeholder={
                            cfg.telegram?.telegram_token_configured
                              ? "Leave blank to keep existing token"
                              : "123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
                          }
                          className="font-mono text-xs pr-11"
                        />
                        <button
                          type="button"
                          onClick={() => setShowToken((v) => !v)}
                          aria-label={showToken ? "Hide bot token" : "Show bot token"}
                          className="absolute right-1 top-1/2 -translate-y-1/2 min-w-[34px] min-h-[34px] flex items-center justify-center rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] cursor-pointer"
                        >
                          {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                        </button>
                      </div>
                      <p className="mt-1 text-xs text-[var(--ink-muted)]">
                        Status:{" "}
                        {cfg.telegram?.telegram_token_configured
                          ? `Configured via ${cfg.telegram.telegram_token_source === "ui" ? "Settings UI" : ".env"}`
                          : "Missing"}
                        . Token is never returned after saving.
                      </p>
                    </div>

                    <div>
                      <FieldLabel htmlFor="set-tg-chat-id">TELEGRAM_CHAT_ID</FieldLabel>
                      <Input
                        id="set-tg-chat-id"
                        type="text"
                        autoComplete="off"
                        value={telegramChatId}
                        onChange={(e) => setTelegramChatId(e.target.value)}
                        placeholder="e.g. 5603215765"
                        className="font-mono text-xs"
                      />
                      <p className="mt-1 text-xs text-[var(--ink-muted)]">
                        Status:{" "}
                        {cfg.telegram?.telegram_chat_id_configured
                          ? `Configured via ${cfg.telegram.telegram_chat_id_source === "ui" ? "Settings UI" : ".env"}`
                          : "Missing"}
                        .
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5 pt-1">
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={handleTestTelegram}
                      disabled={
                        testingTelegram ||
                        !(
                          cfg.telegram?.telegram_token_configured &&
                          cfg.telegram?.telegram_chat_id_configured
                        )
                      }
                    >
                      <Send className="w-3.5 h-3.5" />
                      {testingTelegram ? "Sending..." : "Send test alert"}
                    </Button>
                    {(cfg.telegram?.telegram_token_source === "ui" ||
                      cfg.telegram?.telegram_chat_id_source === "ui") && (
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          onClick={() => setConfirmClearTg(true)}
                          disabled={clearingTelegram}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Clear saved credentials
                        </Button>
                      )}
                  </div>
                </div>
                      </Card>
                    </>
                  )}

                  {activeTab === "monitoring" && (
                    <>
                      <Card>
                        <CardHeader
                          title="Weighted scoring formula"
                  description="Weights must sum to 1.00 (location is evaluated separately before scoring)"
                  action={
                    <StatusPill
                      status={weightSumValid ? "active" : "error"}
                      label={`Sum: ${weightSum.toFixed(2)}`}
                    />
                  }
                />
                <div className="p-6 grid grid-cols-2 sm:grid-cols-4 gap-4">
                  {(["skills", "responsibilities", "experience", "title"] as const).map((k) => (
                    <div key={k}>
                      <FieldLabel htmlFor={`weight-${k}`} className="capitalize">
                        {k}
                      </FieldLabel>
                      <Input
                        id={`weight-${k}`}
                        type="number"
                        step="0.05"
                        min={0}
                        max={1}
                        value={cfg.score_weights[k]}
                        onChange={(e) =>
                          setCfg({
                            ...cfg,
                            score_weights: { ...cfg.score_weights, [k]: Number(e.target.value) },
                          })
                        }
                        className="tabular-nums"
                      />
                    </div>
                  ))}
                </div>
              </Card>

              {activeTab === "monitoring" && isAdmin && (
              <Card>
                <CardHeader
                  title="Location filter policy"
                  description="Controls which roles qualify for scoring and Telegram notifications"
                />
                <div className="p-6 space-y-4">
                  <div className="flex flex-wrap items-center gap-x-6 gap-y-2.5 text-sm text-[var(--ink-secondary)]">
                    <label className="flex items-center gap-2.5 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={cfg.location_policy.include_india}
                        onChange={(e) =>
                          setCfg({
                            ...cfg,
                            location_policy: {
                              ...cfg.location_policy,
                              include_india: e.target.checked,
                            },
                          })
                        }
                        className="accent-[var(--signal)] w-4 h-4"
                      />
                      Include jobs located in India
                    </label>
                    <label className="flex items-center gap-2.5 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={cfg.location_policy.include_worldwide_remote}
                        onChange={(e) =>
                          setCfg({
                            ...cfg,
                            location_policy: {
                              ...cfg.location_policy,
                              include_worldwide_remote: e.target.checked,
                            },
                          })
                        }
                        className="accent-[var(--signal)] w-4 h-4"
                      />
                      Include worldwide remote jobs
                    </label>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <FieldLabel htmlFor="set-unknown-loc">
                        Unknown or ambiguous location policy
                      </FieldLabel>
                      <Select
                        id="set-unknown-loc"
                        value={cfg.location_policy.unknown_location_policy}
                        onChange={(e) =>
                          setCfg({
                            ...cfg,
                            location_policy: {
                              ...cfg.location_policy,
                              unknown_location_policy: e.target.value as
                                | "needs_review"
                                | "ineligible"
                                | "eligible",
                            },
                          })
                        }
                      >
                        <option value="needs_review">Retain and mark for review (Recommended)</option>
                        <option value="ineligible">Treat as ineligible</option>
                        <option value="eligible">Treat as eligible</option>
                      </Select>
                    </div>

                    <div>
                      <FieldLabel htmlFor="set-tz">Display timezone (IANA)</FieldLabel>
                      <Select
                        id="set-tz"
                        value={cfg.display_timezone}
                        onChange={(e) => setCfg({ ...cfg, display_timezone: e.target.value })}
                        className="font-mono text-xs"
                      >
                        {!["Asia/Kolkata", "UTC", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Asia/Singapore"].includes(cfg.display_timezone) && (
                          <option value={cfg.display_timezone}>{cfg.display_timezone}</option>
                        )}
                        <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                        <option value="UTC">UTC</option>
                        <option value="America/New_York">America/New_York (ET)</option>
                        <option value="America/Chicago">America/Chicago (CT)</option>
                        <option value="America/Los_Angeles">America/Los_Angeles (PT)</option>
                        <option value="Europe/London">Europe/London (GMT/BST)</option>
                        <option value="Europe/Berlin">Europe/Berlin (CET)</option>
                        <option value="Asia/Singapore">Asia/Singapore (SGT)</option>
                      </Select>
                    </div>
                  </div>

                  <div>
                    <FieldLabel htmlFor="set-custom-loc">
                      Custom allowed locations (comma-separated)
                    </FieldLabel>
                    <Input
                      id="set-custom-loc"
                      value={customLocText}
                      onChange={(e) => setCustomLocText(e.target.value)}
                      placeholder="e.g. Singapore, Dubai"
                    />
                  </div>
                </div>
              </Card>
              )}
                    </>
                  )}

                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="submit" variant="primary" disabled={!weightSumValid || saving}>
                      <Save className="w-4 h-4" />
                      {saving ? "Saving..." : "Save settings"}
                    </Button>
                    {activeTab === "monitoring" && (
                      <Button type="button" variant="secondary" onClick={handleRescore}>
                        <RefreshCw className="w-4 h-4" />
                        Re-score open jobs
                      </Button>
                    )}
                  </div>
                </form>
              )
            )}
          </div>
        )}

        {activeTab === "llm" && (
          <div
            role="tabpanel"
            id="settings-panel-llm"
            aria-labelledby="settings-tab-llm"
            className="w-full"
          >
            <ForgeLLMSettingsCard />
          </div>
        )}

        {activeTab === "gmail" && (
          <div
            role="tabpanel"
            id="settings-panel-gmail"
            aria-labelledby="settings-tab-gmail"
            className="w-full"
          >
            <GmailAccountsCard />
          </div>
        )}
      </div>

      <ConfirmDialog
        open={confirmClearTg}
        onClose={() => setConfirmClearTg(false)}
        onConfirm={handleClearTelegram}
        title="Clear saved Telegram credentials?"
        description="This removes UI-saved Telegram bot token and chat ID overrides. Environment variables (.env) will still be used if configured."
        confirmLabel="Clear credentials"
        tone="danger"
        busy={clearingTelegram}
      />
    </AppShell>
  );
}
