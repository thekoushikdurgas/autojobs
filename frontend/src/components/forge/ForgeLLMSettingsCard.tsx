"use client";

import { useEffect, useState } from "react";
import { KeyRound, Plus, RefreshCw, Save, Trash2, Zap } from "lucide-react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
} from "@/components/ui/primitives";
import { forgeApi } from "@/lib/forge-api";
import type { ForgeSettingsResponse, LLMTestResponse } from "@/lib/forge-types";

export function ForgeLLMSettingsCard() {
  const [settings, setSettings] = useState<ForgeSettingsResponse | null>(null);
  const [defaultModel, setDefaultModel] = useState("qwen2.5:7b");
  const [numCtx, setNumCtx] = useState(8192);
  const [temperature, setTemperature] = useState(0.1);

  const [providerName, setProviderName] = useState("nvidia");
  const [providerBaseURL, setProviderBaseURL] = useState("https://integrate.api.nvidia.com/v1");
  const [providerAPIKey, setProviderAPIKey] = useState("");
  const [customModelID, setCustomModelID] = useState("");
  const [setNewDefault, setSetNewDefault] = useState(true);

  const [saving, setSaving] = useState(false);
  const [savingProvider, setSavingProvider] = useState(false);
  const [refreshingProvider, setRefreshingProvider] = useState<string | null>(null);
  const [testingLLM, setTestingLLM] = useState(false);
  const [testResult, setTestResult] = useState<LLMTestResponse | null>(null);
  const [confirmClearProvider, setConfirmClearProvider] = useState<{
    provider: string;
    index?: number;
  } | null>(null);
  const [clearingKey, setClearingKey] = useState(false);
  const [warn, setWarn] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    forgeApi
      .getSettings()
      .then((s) => {
        setSettings(s);
        setDefaultModel(s.default_model || "qwen2.5:7b");
        setNumCtx(s.ollama_num_ctx || 8192);
        const active = s.models.find((m) => m.model === s.default_model);
        if (typeof active?.temperature === "number") {
          setTemperature(active.temperature);
        }
        const nv = (s.providers ?? []).find((p) => p.name === "nvidia");
        if (nv) setProviderBaseURL(nv.base_url);
      })
      .catch((e: Error) => setErr(e.message));
  }, []);

  function handleSelectProvider(name: string) {
    setProviderName(name);
    setProviderAPIKey("");
    const found = (settings?.providers ?? []).find((p) => p.name === name);
    if (found) {
      setProviderBaseURL(found.base_url);
    } else if (name === "nvidia") {
      setProviderBaseURL("https://integrate.api.nvidia.com/v1");
    } else {
      setProviderBaseURL("");
    }
  }

  async function handleSaveDefaults(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    try {
      const updated = await forgeApi.saveSettings({
        default_model: defaultModel,
        ollama_num_ctx: Number(numCtx),
        temperature: Number(temperature),
      });
      setSettings(updated);
      toast.success(`Saved Resume Forge default model: ${updated.default_model}.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to save LLM defaults");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveProvider(e: React.FormEvent) {
    e.preventDefault();
    setSavingProvider(true);
    setWarn(null);
    setErr(null);
    try {
      const updated = await forgeApi.saveProviderEndpoint({
        provider: providerName,
        base_url: providerBaseURL,
        api_key: providerAPIKey,
        add_model: customModelID,
        set_as_default: Boolean(customModelID.trim() && setNewDefault),
        auto_fetch_models: true,
      });
      setSettings(updated);
      setDefaultModel(updated.default_model);
      setProviderAPIKey("");
      setCustomModelID("");
      const sync = updated.model_sync;
      if (sync && sync.fetched_count > 0) {
        toast.success(
          `Saved "${providerName}" and fetched ${sync.fetched_count} chat model(s) (+${sync.added_count} new).`
        );
      } else {
        toast.success(`Saved provider "${providerName}" configuration.`);
      }
      if (sync?.warning) {
        setWarn(`Model auto-discovery note (${providerName}): ${sync.warning}`);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to save provider endpoint");
    } finally {
      setSavingProvider(false);
    }
  }

  async function handleRefreshModels(name: string) {
    setRefreshingProvider(name);
    setWarn(null);
    setErr(null);
    try {
      const updated = await forgeApi.refreshProviderModels(name);
      setSettings(updated);
      const sync = updated.model_sync;
      if (sync?.warning) {
        setWarn(`Model refresh warning (${name}): ${sync.warning}`);
      } else if (sync) {
        toast.success(
          `Refreshed "${name}": fetched ${sync.fetched_count} chat model(s) (+${sync.added_count} new).`
        );
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : `Failed to refresh models for "${name}"`);
    } finally {
      setRefreshingProvider(null);
    }
  }

  async function handleTestLLM() {
    setTestingLLM(true);
    setTestResult(null);
    setErr(null);
    try {
      const res = await forgeApi.testLLM(defaultModel);
      setTestResult(res);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "LLM connection test failed");
    } finally {
      setTestingLLM(false);
    }
  }

  async function handleConfirmClearKey() {
    if (!confirmClearProvider) return;
    setClearingKey(true);
    setWarn(null);
    setErr(null);
    try {
      const updated = await forgeApi.clearProviderKey(
        confirmClearProvider.provider,
        confirmClearProvider.index
      );
      setSettings(updated);
      toast.success(
        confirmClearProvider.index !== undefined
          ? `Removed API key #${confirmClearProvider.index + 1} for "${confirmClearProvider.provider}".`
          : `Cleared all stored API keys for "${confirmClearProvider.provider}".`
      );
      setConfirmClearProvider(null);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Failed to clear key");
    } finally {
      setClearingKey(false);
    }
  }

  const allModels = settings?.models ?? [];
  const readyModels = allModels.filter((m) => m.has_api_key);
  const missingKeyModels = allModels.filter((m) => !m.has_api_key);

  return (
    <div className="space-y-6">
      {warn && <StatusBanner tone="warn">{warn}</StatusBanner>}
      {err && <StatusBanner tone="danger">{err}</StatusBanner>}
      {testResult && (
        <StatusBanner tone={testResult.ok ? "ok" : "danger"} className="[overflow-wrap:anywhere]">
          {testResult.ok
            ? `LLM OK (${testResult.provider} / ${testResult.model}) in ${testResult.latency_ms} ms — ${testResult.response_preview}`
            : `LLM FAILED (${testResult.provider} / ${testResult.model}) in ${testResult.latency_ms} ms — ${testResult.error}`}
        </StatusBanner>
      )}

      <Card>
        <CardHeader
          title="Resume Forge — LLM defaults"
          description="Select the default OpenAI-compatible model used for JD analysis, SDE II evaluation, and Loop A tailoring"
        />
        <form onSubmit={handleSaveDefaults} className="p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <FieldLabel htmlFor="rf-default-model">Default model</FieldLabel>
              <Select
                id="rf-default-model"
                value={defaultModel}
                onChange={(e) => setDefaultModel(e.target.value)}
              >
                {readyModels.length > 0 && (
                  <optgroup label={`Ready (${readyModels.length})`}>
                    {readyModels.map((m) => (
                      <option key={`${m.provider}:${m.model}`} value={m.model}>
                        {m.model} ({m.provider})
                      </option>
                    ))}
                  </optgroup>
                )}
                {missingKeyModels.length > 0 && (
                  <optgroup label={`Missing API key (${missingKeyModels.length})`}>
                    {missingKeyModels.map((m) => (
                      <option key={`${m.provider}:${m.model}`} value={m.model}>
                        {m.model} ({m.provider} • no key)
                      </option>
                    ))}
                  </optgroup>
                )}
              </Select>
            </div>
            <div>
              <FieldLabel htmlFor="rf-ctx">Ollama context window (num_ctx)</FieldLabel>
              <Input
                id="rf-ctx"
                type="number"
                min={2048}
                max={32768}
                step={1024}
                value={numCtx}
                onChange={(e) => setNumCtx(Number(e.target.value))}
                className="tabular-nums"
              />
            </div>
            <div>
              <FieldLabel htmlFor="rf-temp">Ollama temperature</FieldLabel>
              <Input
                id="rf-temp"
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
                className="tabular-nums"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" size="sm" disabled={saving}>
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save LLM defaults"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={testingLLM || !defaultModel}
              onClick={handleTestLLM}
            >
              <Zap className="w-3.5 h-3.5" />
              {testingLLM ? "Testing LLM..." : "Test selected LLM"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader
          title="Resume Forge — LLM provider endpoints & API keys"
          description="Configure Ollama, NVIDIA NIM, Gemini, OpenAI, or any custom OpenAI-compatible endpoint. Saving an API key automatically fetches available chat models."
        />
        <div className="p-6 space-y-5">
          {(settings?.providers?.length ?? 0) > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {settings!.providers.map((p) => (
                <div
                  key={p.name}
                  className="rounded-[var(--radius-md)] border border-[var(--border)] p-3.5 text-xs flex items-start justify-between gap-2"
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="font-semibold text-[var(--ink)] uppercase">{p.name}</div>
                    <div className="text-[var(--ink-muted)] truncate font-mono" title={p.base_url}>
                      {p.base_url}
                    </div>
                    <div className="text-[var(--ink-secondary)]">
                      {p.models.length} model(s) •{" "}
                      {p.api_key_env
                        ? p.has_api_key
                          ? `${p.api_key_count ?? (p.masked_api_keys?.length || 1)} key(s)`
                          : `Missing ${p.api_key_env}`
                        : "Local (no key)"}
                    </div>
                    {p.api_key_env && p.has_api_key && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {(p.masked_api_keys && p.masked_api_keys.length > 0
                          ? p.masked_api_keys
                          : p.masked_api_key
                            ? [p.masked_api_key]
                            : []
                        ).map((mk, idx) => (
                          <span
                            key={`${p.name}-key-${idx}`}
                            className="inline-flex items-center gap-1 rounded bg-[var(--surface-2)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--ink-secondary)] border border-[var(--border)]"
                          >
                            {mk}
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmClearProvider({ provider: p.name, index: idx })
                              }
                              aria-label={`Remove ${p.name} API key ${idx + 1}`}
                              title={`Remove key ${mk}`}
                              className="text-[var(--ink-muted)] hover:text-[var(--status-danger)] ml-0.5"
                            >
                              ×
                            </button>
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    {(p.has_api_key || !p.api_key_env) && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={refreshingProvider === p.name}
                        onClick={() => handleRefreshModels(p.name)}
                        aria-label={`Refresh ${p.name} models`}
                        title={`Fetch latest available models from ${p.name}`}
                        className="px-2"
                      >
                        <RefreshCw
                          className={`w-3.5 h-3.5 text-[var(--ink-secondary)] ${
                            refreshingProvider === p.name ? "animate-spin" : ""
                          }`}
                        />
                      </Button>
                    )}
                    {p.api_key_env && p.has_api_key && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmClearProvider({ provider: p.name })}
                        aria-label={`Clear all ${p.name} API keys`}
                        title={`Clear all ${p.name} API keys`}
                        className="px-2"
                      >
                        <Trash2 className="w-3.5 h-3.5 text-[var(--status-danger)]" />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {(settings?.providers?.length ?? 0) > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium text-[var(--ink-secondary)]">
                Configured API Keys Pool
              </div>
              <div className="divide-y divide-[var(--border)] rounded-[var(--radius-md)] border border-[var(--border)]">
                {settings!.providers.flatMap((p) => {
                  const keys =
                    p.masked_api_keys && p.masked_api_keys.length > 0
                      ? p.masked_api_keys
                      : p.masked_api_key
                        ? [p.masked_api_key]
                        : [];
                  return keys.map((mk, idx) => (
                    <div
                      key={`${p.name}-pool-${idx}`}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                    >
                      <div className="min-w-0 flex items-center gap-2.5">
                        <span className="font-semibold uppercase text-[var(--ink)]">
                          {p.name}
                        </span>
                        <span className="rounded-full bg-[var(--status-ok-bg)] text-[var(--status-ok)] px-2 py-0.5 text-[11px] font-medium">
                          active
                        </span>
                        <span className="font-mono text-[var(--ink-secondary)]">{mk}</span>
                        <span className="text-[var(--ink-muted)]">Key #{idx + 1}</span>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmClearProvider({ provider: p.name, index: idx })}
                        aria-label={`Remove ${p.name} API key ${idx + 1}`}
                        className="px-2 text-[var(--status-danger)]"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        Remove
                      </Button>
                    </div>
                  ));
                })}
              </div>
            </div>
          )}

          <form
            onSubmit={handleSaveProvider}
            className="space-y-4 pt-3 border-t border-[var(--border)]"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <FieldLabel htmlFor="rf-prov">Provider</FieldLabel>
                <Select
                  id="rf-prov"
                  value={providerName}
                  onChange={(e) => handleSelectProvider(e.target.value)}
                >
                  <option value="nvidia">NVIDIA NIM</option>
                  <option value="openai">OpenAI</option>
                  <option value="gemini">Google Gemini (OpenAI compat)</option>
                  <option value="ollama">Ollama (Local)</option>
                  <option value="custom">Custom OpenAI-compatible</option>
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="rf-baseurl">Base URL</FieldLabel>
                <Input
                  id="rf-baseurl"
                  value={providerBaseURL}
                  onChange={(e) => setProviderBaseURL(e.target.value)}
                  placeholder="https://integrate.api.nvidia.com/v1"
                />
              </div>
              <div>
                <FieldLabel htmlFor="rf-apikey">Add API key (appends to provider key pool)</FieldLabel>
                <Input
                  id="rf-apikey"
                  type="password"
                  value={providerAPIKey}
                  onChange={(e) => setProviderAPIKey(e.target.value)}
                  placeholder="nvapi-... / sk-..."
                />
              </div>
              <div>
                <FieldLabel htmlFor="rf-addmodel">Add model ID (optional)</FieldLabel>
                <Input
                  id="rf-addmodel"
                  value={customModelID}
                  onChange={(e) => setCustomModelID(e.target.value)}
                  placeholder="e.g. meta/llama-3.3-70b-instruct"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={setNewDefault}
                onChange={(e) => setSetNewDefault(e.target.checked)}
                className="accent-[var(--signal)] w-4 h-4"
              />
              Set newly added model as default
            </label>
            <Button type="submit" variant="secondary" size="sm" disabled={savingProvider}>
              <KeyRound className="w-3.5 h-3.5" />
              <Plus className="w-3.5 h-3.5" />
              {savingProvider ? "Saving provider..." : "Save provider endpoint"}
            </Button>
          </form>
        </div>
      </Card>

      <ConfirmDialog
        open={Boolean(confirmClearProvider)}
        onClose={() => setConfirmClearProvider(null)}
        onConfirm={handleConfirmClearKey}
        title={
          confirmClearProvider?.index !== undefined
            ? `Remove API key #${confirmClearProvider.index + 1} for ${confirmClearProvider.provider}?`
            : `Clear all API keys for ${confirmClearProvider?.provider || "provider"}?`
        }
        description="The selected API key(s) will be removed from the backend configuration."
        confirmLabel={confirmClearProvider?.index !== undefined ? "Remove key" : "Clear all keys"}
        tone="danger"
        busy={clearingKey}
      />
    </div>
  );
}
