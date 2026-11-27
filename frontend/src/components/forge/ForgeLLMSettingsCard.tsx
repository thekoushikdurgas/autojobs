"use client";

import { useEffect, useState } from "react";
import { KeyRound, Plus, Save, Trash2 } from "lucide-react";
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
import type { ForgeSettingsResponse } from "@/lib/forge-types";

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
  const [msg, setMsg] = useState<string | null>(null);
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
    setMsg(null);
    setErr(null);
    try {
      const updated = await forgeApi.saveSettings({
        default_model: defaultModel,
        ollama_num_ctx: Number(numCtx),
        temperature: Number(temperature),
      });
      setSettings(updated);
      setMsg(`Saved Resume Forge default model: ${updated.default_model}.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save LLM defaults");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveProvider(e: React.FormEvent) {
    e.preventDefault();
    setSavingProvider(true);
    setMsg(null);
    setErr(null);
    try {
      const updated = await forgeApi.saveProviderEndpoint({
        provider: providerName,
        base_url: providerBaseURL,
        api_key: providerAPIKey,
        add_model: customModelID,
        set_as_default: Boolean(customModelID.trim() && setNewDefault),
      });
      setSettings(updated);
      setDefaultModel(updated.default_model);
      setProviderAPIKey("");
      setCustomModelID("");
      setMsg(`Saved provider "${providerName}" configuration.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save provider endpoint");
    } finally {
      setSavingProvider(false);
    }
  }

  async function handleClearKey(name: string) {
    setMsg(null);
    setErr(null);
    try {
      const updated = await forgeApi.clearProviderKey(name);
      setSettings(updated);
      setMsg(`Cleared stored API key for "${name}".`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to clear key");
    }
  }

  return (
    <div className="space-y-6 mt-6">
      {msg && <StatusBanner tone="ok">{msg}</StatusBanner>}
      {err && <StatusBanner tone="danger">{err}</StatusBanner>}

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
                {(settings?.models ?? []).map((m) => (
                  <option key={m.model} value={m.model}>
                    {m.model} ({m.provider})
                  </option>
                ))}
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
              />
            </div>
          </div>
          <Button type="submit" variant="primary" size="sm" disabled={saving}>
            <Save className="w-3.5 h-3.5" />
            {saving ? "Saving..." : "Save LLM defaults"}
          </Button>
        </form>
      </Card>

      <Card>
        <CardHeader
          title="Resume Forge — LLM provider endpoints & API keys"
          description="Configure Ollama, NVIDIA NIM, Gemini, OpenAI, or any custom OpenAI-compatible endpoint. Keys are encrypted at rest."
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
                    <div className="text-[var(--ink-muted)] truncate font-mono">{p.base_url}</div>
                    <div className="text-[var(--ink-secondary)]">
                      {p.models.length} model(s) •{" "}
                      {p.api_key_env
                        ? p.has_api_key
                          ? `Key: ${p.masked_api_key}`
                          : `Missing ${p.api_key_env}`
                        : "Local (no key)"}
                    </div>
                  </div>
                  {p.api_key_env && p.has_api_key && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => handleClearKey(p.name)}
                      aria-label={`Clear ${p.name} API key`}
                    >
                      <Trash2 className="w-3.5 h-3.5 text-[var(--status-danger)]" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}

          <form onSubmit={handleSaveProvider} className="space-y-4 pt-3 border-t border-[var(--border)]">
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
                <FieldLabel htmlFor="rf-apikey">API key (leave blank to keep current)</FieldLabel>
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
            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer">
              <input
                type="checkbox"
                checked={setNewDefault}
                onChange={(e) => setSetNewDefault(e.target.checked)}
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
    </div>
  );
}
