import { useCallback, useEffect, useRef, useState } from 'react';
import { Check, PlugZap, Plus, Radar, RefreshCw, Trash2, X } from 'lucide-react';
import { Button, Field, IconButton, StatusDot } from './ui';
import { useStudio } from '../store/useStudio';
import { api } from '../api/client';
import { useDialogFocus } from '../hooks/useDialogFocus';
import type { Capabilities, ModelOption, Provider } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
}

const LOOKS_LIKE_URL = /^https?:\/\/\S+$/i;
const DISCOVER_DEBOUNCE_MS = 700;
const DEFAULT_LOCAL_BASE = 'http://127.0.0.1:11434/v1';
/** Types whose form exposes a base URL and model discovery. */
const isUrlBasedType = (type: string) => type !== 'mock' && type !== 'local-tracer';

const EMPTY_FORM = {
  name: '',
  type: 'mock' as Provider['type'],
  base_url: '',
  model_id: '',
  api_key: '',
  timeout_seconds: 120,
  system_prompt: '',
  preprocessing_profile: 'reference',
};

function formForProvider(provider: Provider) {
  return {
    name: provider.name,
    type: provider.type as Provider['type'],
    base_url: provider.base_url ?? '',
    model_id: provider.model_id,
    api_key: '',
    timeout_seconds: provider.timeout_seconds ?? 120,
    system_prompt: provider.system_prompt ?? '',
    preprocessing_profile: provider.preprocessing_profile,
  };
}

const CAPABILITY_LABELS: Array<[keyof Capabilities, string]> = [
  ['streaming', 'streaming'],
  ['continuation', 'continuation'],
  ['native_svg', 'native SVG'],
  ['structured_output', 'structured output'],
  ['temperature', 'temperature'],
  ['seed', 'seed'],
  ['mock', 'mock'],
];

export function SettingsDialog({ open, onClose }: Props) {
  const { providers, setProviders, providerId, setProviderId, notify } = useStudio();
  const [editing, setEditing] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string; capabilities?: Capabilities } | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [discovering, setDiscovering] = useState(false);
  const [discoverError, setDiscoverError] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const discoverySeq = useRef(0);
  useDialogFocus(open);

  const isLocalModel = form.type === 'local-model';

  const editingProvider = providers.find((provider) => provider.id === editing);
  const storedKeyHint = !editingProvider
    ? 'optional'
    : editingProvider.api_key_env
      ? `from ${editingProvider.api_key_env}`
      : editingProvider.api_key_masked
        ? `stored: ${editingProvider.api_key_masked}`
        : 'none stored';
  const apiKeyHint = form.api_key
    ? 'new key will replace the stored value'
    : storedKeyHint;

  useEffect(() => {
    if (!confirmDelete) return;
    const timer = window.setTimeout(() => setConfirmDelete(false), 5000);
    return () => window.clearTimeout(timer);
  }, [confirmDelete]);

  useEffect(() => {
    if (open) {
      void api.listProviders().then(setProviders).catch((error) => notify('error', (error as Error).message));
    }
  }, [open, setProviders, notify]);

  // Open directly on the provider currently used by the workspace, so the
  // hosted demo's default OpenAI-compatible provider is ready to configure.
  const autoSelected = useRef(false);
  useEffect(() => {
    if (!open) {
      autoSelected.current = false;
      return;
    }
    if (autoSelected.current) return;
    const active = providers.find((provider) => provider.id === providerId);
    if (!active) return;
    autoSelected.current = true;
    setEditing(active.id);
    setForm(formForProvider(active));
  }, [open, providers, providerId]);

  const fetchModels = useCallback(async () => {
    const base = form.base_url.trim();
    if (!isUrlBasedType(form.type) || !LOOKS_LIKE_URL.test(base)) return;

    const seq = discoverySeq.current + 1;
    discoverySeq.current = seq;
    setDiscovering(true);
    setDiscoverError(null);

    try {
      const result = await api.discoverModels({
        type: form.type,
        base_url: base,
        api_key: form.api_key || undefined,
        provider_id: editing ?? undefined,
        timeout_seconds: form.timeout_seconds,
      });
      if (seq !== discoverySeq.current) return;
      setModels(result.models);
      if (!result.ok) setDiscoverError(result.message ?? 'No models were listed.');
    } catch (error) {
      if (seq !== discoverySeq.current) return;
      setModels([]);
      setDiscoverError((error as Error).message);
    } finally {
      if (seq === discoverySeq.current) setDiscovering(false);
    }
  }, [form.base_url, form.type, form.api_key, form.timeout_seconds, editing]);

  // Auto-fetch once the base URL looks usable; typing the key retriggers it.
  useEffect(() => {
    if (!open) return;
    if (!isUrlBasedType(form.type) || !LOOKS_LIKE_URL.test(form.base_url.trim())) {
      discoverySeq.current += 1;
      setModels([]);
      setDiscoverError(null);
      setDiscovering(false);
      return;
    }
    const timer = window.setTimeout(() => void fetchModels(), DISCOVER_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [open, fetchModels, form.base_url, form.type]);

  // Probe loopback for Ollama / LM Studio / llama.cpp / ... and adopt the
  // first responsive runtime into the form.
  const scanRuntimes = async () => {
    setScanning(true);
    try {
      const result = await api.scanLocalRuntimes();
      if (!result.ok || !result.runtimes.length) {
        notify('warning', result.message ?? 'No local AI runtime found on loopback.');
        return;
      }
      const first = result.runtimes[0];
      setForm((current) => ({
        ...current,
        base_url: first.base_url,
        model_id: current.model_id || first.models[0]?.id || '',
      }));
      setModels(first.models);
      setDiscoverError(null);
      notify(
        'success',
        result.runtimes.length === 1
          ? `Found ${first.kind} with ${first.models.length} model(s)`
          : `Found ${result.runtimes.length} runtimes; using ${first.kind}`,
      );
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setScanning(false);
    }
  };

  if (!open) return null;

  const choose = (provider: Provider) => {
    setEditing(provider.id);
    setConfirmDelete(false);
    setModels([]);
    setDiscoverError(null);
    setForm(formForProvider(provider));
    setTestResult(null);
  };

  const reset = () => {
    setEditing(null);
    setConfirmDelete(false);
    setForm(EMPTY_FORM);
    setTestResult(null);
    setModels([]);
    setDiscoverError(null);
  };

  const test = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const result = await api.testProvider({
        type: form.type,
        base_url: form.base_url || undefined,
        model_id: form.model_id,
        api_key: form.api_key || undefined,
        // A blank field means "use the server-side key", so identify the
        // provider instead of testing without credentials.
        provider_id: editing ?? undefined,
        timeout_seconds: form.timeout_seconds,
      });
      setTestResult(result);
      notify(result.ok ? 'success' : 'error', result.message);
    } catch (error) {
      setTestResult({ ok: false, message: (error as Error).message });
    } finally {
      setTesting(false);
    }
  };

  const save = async () => {
    if (!form.name.trim()) {
      notify('warning', 'Provider name is required');
      return;
    }
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        name: form.name,
        type: form.type,
        base_url: form.base_url || null,
        model_id: form.model_id,
        timeout_seconds: form.timeout_seconds,
        system_prompt: form.system_prompt || null,
        preprocessing_profile: form.preprocessing_profile,
      };
      if (form.api_key) payload.api_key = form.api_key;
      if (testResult?.capabilities) payload.capabilities = testResult.capabilities;
      const saved = editing
        ? await api.updateProvider(editing, payload)
        : await api.createProvider(payload as Parameters<typeof api.createProvider>[0]);
      const list = await api.listProviders();
      setProviders(list);
      setProviderId(saved.id);
      notify('success', `Saved ${saved.name}`);
      reset();
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const clearKey = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      await api.updateProvider(editing, { api_key: '' });
      const list = await api.listProviders();
      setProviders(list);
      const restored = list.find((provider) => provider.id === editing);
      if (restored) choose(restored);
      else reset();
      notify('success', 'Stored API key cleared');
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="vs-scrim fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Settings">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-lg border border-border bg-panel shadow-e3">
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-border px-4">
          <h2 className="text-h3 font-bold">Model & provider settings</h2>
          <IconButton label="Close settings" onClick={onClose}><X size={16} strokeWidth={1.75} /></IconButton>
        </header>

        <div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto md:grid-cols-[240px_1fr] md:overflow-hidden">
          <div className="flex flex-col border-b border-border md:border-b-0 md:border-r">
            <div className="flex flex-row gap-1 overflow-x-auto p-2 md:flex-col md:overflow-y-auto">
              {providers.map((provider) => (
                <button
                  key={provider.id}
                  type="button"
                  onClick={() => choose(provider)}
                  className={`mb-1 flex h-10 min-w-[160px] shrink-0 items-center gap-2 rounded-sm px-2 text-left text-dense md:w-full md:min-w-0 ${
                    editing === provider.id ? 'bg-surface text-ink' : 'text-muted hover:bg-surface-hover hover:text-ink'
                  }`}
                >
                  <StatusDot tone={provider.capabilities.mock ? 'warning' : 'success'} />
                  <span className="min-w-0 flex-1 truncate">{provider.name}</span>
                  {provider.id === providerId && <Check size={16} strokeWidth={1.75} className="text-accent" />}
                </button>
              ))}
              {!providers.length && <p className="px-2 py-4 text-caption text-muted">No providers configured.</p>}
            </div>
            <div className="border-t border-border p-2">
              <Button className="w-full" icon={<Plus size={16} strokeWidth={1.75} />} onClick={reset}>New provider</Button>
            </div>
          </div>

          <div className="overflow-y-auto p-4">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Name">
                <input className="vs-input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
              </Field>
              <Field label="Provider type">
                <select
                  className="vs-input"
                  value={form.type}
                  onChange={(event) => {
                    const nextType = event.target.value as Provider['type'];
                    const nextProfile =
                      nextType === 'native-svg'
                        ? 'reference'
                        : nextType === 'openai-compatible' || nextType === 'custom-rest' || nextType === 'local-tracer' || nextType === 'local-model'
                          ? form.preprocessing_profile === 'reference'
                            ? 'aspect'
                            : form.preprocessing_profile
                          : form.preprocessing_profile;
                    const nextBase =
                      nextType === 'local-model' && !form.base_url.trim() ? DEFAULT_LOCAL_BASE : form.base_url;
                    setForm({ ...form, type: nextType, preprocessing_profile: nextProfile, base_url: nextBase });
                  }}
                >
                  <option value="local-tracer">Local Precision Tracer (offline cubic-Bézier)</option>
                  <option value="mock">Mock (deterministic, no AI)</option>
                  <option value="local-model">Local AI model (Ollama, LM Studio, llama.cpp)</option>
                  <option value="openai-compatible">OpenAI-compatible</option>
                  <option value="native-svg">Native image-to-SVG</option>
                  <option value="custom-rest">Custom REST</option>
                </select>
              </Field>
              <Field label="Base URL" hint={!isUrlBasedType(form.type) ? 'not used' : undefined}>
                <div className="flex gap-2">
                  <input
                    className="vs-input"
                    placeholder={isLocalModel ? DEFAULT_LOCAL_BASE : 'https://api.example.com/v1'}
                    value={form.base_url}
                    onChange={(event) => setForm({ ...form, base_url: event.target.value })}
                  />
                  {isLocalModel && (
                    <Button
                      size="sm"
                      icon={<Radar size={16} strokeWidth={1.75} className={scanning ? 'animate-pulse' : undefined} />}
                      onClick={() => void scanRuntimes()}
                      disabled={scanning}
                      aria-label="Detect local AI runtimes on loopback"
                    >
                      {scanning ? 'Scanning…' : 'Detect'}
                    </Button>
                  )}
                </div>
              </Field>
              <div>
                <span className="mb-2 flex items-center justify-between gap-2">
                  <span className="text-caption text-ink">Model identifier</span>
                  <span className="text-micro text-muted" aria-live="polite">
                    {discovering
                      ? 'fetching…'
                      : models.length
                        ? `${models.length} available`
                        : !isUrlBasedType(form.type)
                          ? 'not used'
                          : 'auto-detected from the base URL'}
                  </span>
                </span>
                <div className="flex gap-2">
                  <input
                    className="vs-input"
                    list="provider-model-options"
                    autoComplete="off"
                    spellCheck={false}
                    placeholder={!isUrlBasedType(form.type) ? 'not used' : 'model-id'}
                    value={form.model_id}
                    onChange={(event) => setForm({ ...form, model_id: event.target.value })}
                  />
                  <IconButton
                    label="Fetch model list"
                    onClick={() => void fetchModels()}
                    disabled={discovering || !isUrlBasedType(form.type) || !LOOKS_LIKE_URL.test(form.base_url.trim())}
                  >
                    <RefreshCw size={16} strokeWidth={1.75} className={discovering ? 'animate-spin' : undefined} />
                  </IconButton>
                </div>
                <datalist id="provider-model-options">
                  {models.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name ?? model.id}
                    </option>
                  ))}
                </datalist>
                {discoverError && <p className="mt-1 text-micro leading-snug text-danger">{discoverError}</p>}
              </div>
              <Field label="API key" hint={isLocalModel ? 'not required for local runtimes' : apiKeyHint}>
                <div className="flex gap-2">
                  <input
                    type="password"
                    className="vs-input"
                    placeholder={editing ? 'leave blank to keep current' : 'optional'}
                    value={form.api_key}
                    onChange={(event) => setForm({ ...form, api_key: event.target.value })}
                  />
                  {editing && editingProvider?.api_key_masked && (
                    <Button size="sm" aria-label="Clear stored API key" onClick={() => void clearKey()} disabled={saving}>
                      Clear
                    </Button>
                  )}
                </div>
              </Field>
              <Field label="Timeout (seconds)">
                <input
                  type="number"
                  min={5}
                  max={1800}
                  className="vs-input"
                  value={form.timeout_seconds}
                  onChange={(event) => setForm({ ...form, timeout_seconds: Number(event.target.value) })}
                />
              </Field>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-3">
              <Field label="Preprocessing profile">
                <select
                  className="vs-input"
                  value={form.preprocessing_profile}
                  onChange={(event) => setForm({ ...form, preprocessing_profile: event.target.value })}
                >
                  <option value="aspect">Aspect-ratio fit (max 1536px, no pad)</option>
                  <option value="reference">Reference 2048² / gray pad</option>
                  <option value="square">Square 1024² / white pad</option>
                  <option value="preserve-alpha">Preserve alpha 1536²</option>
                </select>
              </Field>
              <div className="flex flex-wrap items-end gap-2">
                <Button icon={<PlugZap size={16} strokeWidth={1.75} />} onClick={() => void test()} disabled={testing}>
                  {testing ? 'Testing…' : 'Test connection'}
                </Button>
                <Button variant="primary" onClick={() => void save()} disabled={saving}>
                  {saving ? 'Saving…' : editing ? 'Save changes' : 'Add provider'}
                </Button>
                {editing && (
                  <>
                  <IconButton
                    label={confirmDelete ? 'Confirm delete' : 'Delete provider'}
                    onClick={() => {
                      if (!confirmDelete) {
                        setConfirmDelete(true);
                        return;
                      }
                      void api.deleteProvider(editing).then(async () => {
                        setProviders(await api.listProviders());
                        reset();
                        notify('success', 'Provider deleted');
                      });
                    }}
                  >
                    <Trash2 size={16} strokeWidth={1.75} />
                  </IconButton>
                  {confirmDelete && <span className="self-center text-caption text-danger">Click again to delete</span>}
                  </>
                )}
              </div>
            </div>

            <div className="mt-4">
              <Field label="System prompt override" hint="blank uses embedded default">
                <textarea
                  className="vs-input min-h-[120px] resize-y vs-mono text-caption"
                  placeholder="Leave blank to use the embedded SVG reconstruction system prompt."
                  value={form.system_prompt}
                  onChange={(event) => setForm({ ...form, system_prompt: event.target.value })}
                />
              </Field>
            </div>

            {testResult && (
              <div className={`mt-3 rounded-sm border p-3 ${testResult.ok ? 'border-success' : 'border-danger'}`}>
                <p className={`text-dense ${testResult.ok ? 'text-success' : 'text-danger'}`}>{testResult.message}</p>
                {testResult.capabilities && (
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                    {CAPABILITY_LABELS.map(([key, label]) => (
                      <span key={key} className="text-micro text-muted">
                        {label}: <span className={testResult.capabilities?.[key] ? 'text-success' : 'text-muted'}>{testResult.capabilities?.[key] ? 'yes' : 'no'}</span>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            <p className="mt-4 text-micro leading-relaxed text-muted">
              Credentials are stored only on the server, shown masked, and never sent to the browser as readable values.
              Local AI models talk to runtimes on this machine (loopback only, no API key needed). Other local/private
              provider URLs require ALLOW_LOCAL_PROVIDERS=true in self-hosted mode.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
