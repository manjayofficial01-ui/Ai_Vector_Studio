import { useRef, useState } from 'react';
import { ChevronDown, CircleStop, ImagePlus, Layers3, Play, RotateCcw, Sparkles, Upload } from 'lucide-react';
import { Button, Field, IconButton, Panel, Toggle } from './ui';
import { useStudio } from '../store/useStudio';
import { makeSampleFile, SAMPLE_COUNT } from '../engines/samples';
import { fileFromDesktopImage, isDesktop } from '../engines/desktop';
import { describeUploadFailure, formatBytes } from '../engines/imageInput';
import { COLOR_COUNT_PRESETS, type GenerationSettings } from '../types';

interface Props {
  onFile: (file: File) => void;
  onVectorize: () => void;
  onStop: () => void;
  onResume: () => void;
}

const MODES: Array<{ value: GenerationSettings['mode']; label: string }> = [
  { value: 'auto', label: 'Auto' },
  { value: 'precision', label: 'Precision' },
  { value: 'illustration', label: 'Illustration' },
  { value: 'photo', label: 'Photo' },
  { value: 'custom', label: 'Custom' },
];

const TEMPS = [0, 0.3, 0.5, 0.8];

export function LeftSidebar({ onFile, onVectorize, onStop, onResume }: Props) {
  const {
    image,
    imagePreviewUrl,
    metadata,
    providers,
    providerId,
    settings,
    updateSettings,
    status,
    errorMessage,
    warnings,
    generation,
    stats,
    notify,
  } = useStudio();
  const [dragging, setDragging] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const active = providers.find((provider) => provider.id === providerId);
  const busy = ['connecting', 'queued', 'generating', 'continuing', 'validating'].includes(status);

  const chooseFile = () => {
    if (!isDesktop()) {
      inputRef.current?.click();
      return;
    }
    void (async () => {
      try {
        const payload = await window.desktopApi!.openImage();
        if (!payload) return;
        const file = await fileFromDesktopImage(payload);
        onFile(file);
      } catch (error) {
        notify('error', `Could not read the image: ${describeUploadFailure(error)}`);
      }
    })();
  };
  const takes = Math.min(12, settings.continuation_limit ?? 6);
  const canResume = status === 'cancelled' || status === 'incomplete' || status === 'error';

  return (
    <aside className="flex h-full w-[320px] shrink-0 flex-col overflow-y-auto border-r border-border bg-panel max-lg:w-[280px]">
      <Panel title="Input image">
        {!image ? (
          <div
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              const file = event.dataTransfer.files[0];
              if (file) onFile(file);
            }}
            className={`flex h-40 flex-col items-center justify-center gap-2 rounded-md border border-dashed text-center transition-colors duration-fast ${
              dragging ? 'border-accent bg-surface' : 'border-control bg-canvas'
            }`}
          >
            <Upload size={20} strokeWidth={1.75} className="text-muted" />
            <p className="text-dense text-ink">Drop an image here</p>
            <p className="text-caption text-muted">PNG, JPG, WebP · max 32 MB</p>
            <Button size="sm" icon={<ImagePlus size={16} strokeWidth={1.75} />} onClick={chooseFile}>
              {isDesktop() ? 'Choose image…' : 'Browse files'}
            </Button>
          </div>
        ) : (
          <div>
            <div className="relative overflow-hidden rounded-md border border-border bg-canvas">
              {imagePreviewUrl && (
                <img src={imagePreviewUrl} alt="Uploaded source" className="mx-auto max-h-44 w-full object-contain" />
              )}
              <div className="absolute right-2 top-2 flex gap-1">
                <IconButton label="Replace image" onClick={chooseFile}>
                  <ImagePlus size={16} strokeWidth={1.75} />
                </IconButton>
              </div>
            </div>
            <div className="mt-3 space-y-1 text-caption">
              <div className="flex justify-between gap-2"><span className="text-muted">File</span><span className="max-w-[170px] truncate text-ink">{image.filename}</span></div>
              <div className="flex justify-between"><span className="text-muted">Dimensions</span><span className="vs-numeric text-ink">{image.width} × {image.height}</span></div>
              <div className="flex justify-between"><span className="text-muted">Size</span><span className="vs-numeric text-ink">{formatBytes(image.size)}</span></div>
              {metadata && (
                <>
                  <div className="flex justify-between"><span className="text-muted">Processed</span><span className="vs-numeric text-ink">{metadata.processed_width}²</span></div>
                  <div className="flex justify-between"><span className="text-muted">Scale</span><span className="vs-numeric text-ink">{metadata.scale.toFixed(3)}×</span></div>
                  <div className="flex justify-between"><span className="text-muted">Alpha</span><span className="text-ink">{metadata.alpha_handling}</span></div>
                </>
              )}
            </div>
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/bmp,image/tiff"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onFile(file);
            event.target.value = '';
          }}
        />
        <p className="mt-2 text-micro text-muted">Clipboard paste supported · original bytes kept unchanged</p>
      </Panel>

      {!image && (
        <Panel title="Sample images">
          <div className="grid grid-cols-3 gap-2">
            {Array.from({ length: SAMPLE_COUNT }, (_, index) => (
              <button
                key={index}
                type="button"
                onClick={() => void makeSampleFile(index).then(onFile)}
                className="flex h-16 items-center justify-center rounded-sm border border-control bg-canvas text-caption text-muted transition-colors hover:border-accent hover:text-ink"
              >
                Sample {index + 1}
              </button>
            ))}
          </div>
        </Panel>
      )}

      <Panel title="Generation">
        <div className="space-y-3">
          <Field label="Mode">
            <div className="grid grid-cols-3 gap-1 rounded-sm border border-control bg-canvas p-1">
              {MODES.map((mode) => (
                <button
                  key={mode.value}
                  type="button"
                  title={mode.label}
                  onClick={() => {
                    updateSettings({ mode: mode.value });
                    if (mode.value !== 'custom') {
                      const preset = { precision: 0, auto: 0, illustration: 0.3, photo: 0.6 }[mode.value];
                      updateSettings({ temperature: preset });
                    }
                  }}
                  className={`h-8 truncate rounded-micro px-1 text-micro transition-colors ${
                    settings.mode === mode.value ? 'bg-accent text-accent-ink font-bold' : 'text-muted hover:text-ink'
                  }`}
                >
                  {mode.label}
                </button>
              ))}
            </div>
          </Field>

          <Field label="Temperature" hint={active?.capabilities.temperature === false ? 'unsupported' : undefined}>
            <div className="grid grid-cols-4 gap-1">
              {TEMPS.map((temp) => (
                <button
                  key={temp}
                  type="button"
                  disabled={active?.capabilities.temperature === false}
                  onClick={() => updateSettings({ temperature: temp, mode: 'custom' })}
                  className={`h-8 rounded-sm border text-dense vs-numeric transition-colors disabled:opacity-40 ${
                    settings.temperature === temp
                      ? 'border-accent bg-accent text-accent-ink'
                      : 'border-control bg-canvas text-muted hover:text-ink'
                  }`}
                >
                  {temp}
                </button>
              ))}
            </div>
          </Field>

          <button
            type="button"
            onClick={() => setAdvanced((open) => !open)}
            className="flex h-8 w-full items-center gap-2 text-dense text-muted hover:text-ink"
          >
            <ChevronDown size={16} strokeWidth={1.75} className={`transition-transform duration-fast ${advanced ? 'rotate-180' : ''}`} />
            Advanced settings
          </button>

          {advanced && (
            <div className="space-y-2 rounded-sm border border-border bg-canvas p-3">
              <Toggle
                label="Automatic continuation"
                checked={takes > 1}
                onChange={(value) => updateSettings({ continuation_limit: value ? 6 : 1 })}
                disabled={active?.capabilities.continuation === false}
              />
              <Field label="Max takes" hint={`${takes}`}>
                <input
                  type="range"
                  min={1}
                  max={12}
                  value={takes}
                  onChange={(event) => updateSettings({ continuation_limit: Number(event.target.value) })}
                  className="w-full accent-[var(--accent)]"
                />
              </Field>
              <Toggle label="Scene analysis pass" checked={settings.scene_plan} onChange={(value) => updateSettings({ scene_plan: value })} />
              <Toggle label="Automatic repair" checked={settings.auto_repair} onChange={(value) => updateSettings({ auto_repair: value })} />

              <div className="border-t border-border pt-2">
                <p className="vs-label mb-2">Artifact contract</p>
                <Field label="Colour count" hint="enforced on the server">
                  <select
                    aria-label="Colour count mode"
                    value={settings.color_mode}
                    onChange={(event) => {
                      const colorMode = event.target.value as GenerationSettings['color_mode'];
                      updateSettings({
                        color_mode: colorMode,
                        ...(colorMode !== 'unlimited' && !settings.color_count ? { color_count: 8 } : {}),
                      });
                    }}
                    className="vs-input"
                  >
                    <option value="unlimited">Unlimited</option>
                    <option value="max">At most N colours</option>
                    <option value="exact">Exactly N colours</option>
                  </select>
                </Field>
                {settings.color_mode !== 'unlimited' && (
                  <>
                    <Field label="Reference colours" hint={`${settings.color_count ?? 8}`}>
                      <div className="grid grid-cols-5 gap-1" role="group" aria-label="Colour count presets">
                        {COLOR_COUNT_PRESETS.map((count) => (
                          <button
                            key={count}
                            type="button"
                            aria-label={`${count} colours`}
                            aria-pressed={settings.color_count === count}
                            onClick={() => updateSettings({ color_count: count })}
                            className={`h-8 rounded-sm border text-micro vs-numeric transition-colors ${
                              settings.color_count === count
                                ? 'border-accent bg-accent text-accent-ink'
                                : 'border-control bg-canvas text-muted hover:text-ink'
                            }`}
                          >
                            {count}
                          </button>
                        ))}
                      </div>
                    </Field>
                    <Toggle
                      label="Count transparency separately"
                      checked={settings.count_transparency}
                      onChange={(value) => updateSettings({ count_transparency: value })}
                    />
                    <p className="text-micro text-muted">Merges are measured in ΔE and reported in the certificate.</p>
                  </>
                )}
                <Field label="Optimise before generation" hint={settings.optimize_preset}>
                  <select
                    aria-label="Optimisation preset"
                    value={settings.optimize_preset}
                    onChange={(event) => updateSettings({ optimize_preset: event.target.value as GenerationSettings['optimize_preset'] })}
                    className="vs-input"
                  >
                    <option value="none">Keep model output</option>
                    <option value="preserve">Preserve editability</option>
                    <option value="balanced">Balanced</option>
                    <option value="minimize">Minimise size</option>
                  </select>
                </Field>
                <Toggle
                  label="Accessible SVG (title, description, role)"
                  checked={settings.accessible}
                  onChange={(value) => updateSettings({ accessible: value })}
                />
              </div>

              <Field label="Detail preservation">
                <select
                  value={settings.detail_preservation ?? 'balanced'}
                  onChange={(event) => updateSettings({ detail_preservation: event.target.value })}
                  className="vs-input"
                >
                  <option value="minimal">Minimal</option>
                  <option value="balanced">Balanced</option>
                  <option value="maximum">Maximum</option>
                </select>
              </Field>
              <Field label="Background treatment">
                <select
                  value={settings.background_treatment ?? 'match'}
                  onChange={(event) => updateSettings({ background_treatment: event.target.value })}
                  className="vs-input"
                >
                  <option value="match">Match reference</option>
                  <option value="transparent">Transparent</option>
                  <option value="white">White</option>
                </select>
              </Field>
              <Field label="Coordinate precision" hint="decimals">
                <input
                  type="number"
                  min={0}
                  max={6}
                  value={settings.coordinate_precision ?? 2}
                  onChange={(event) => updateSettings({ coordinate_precision: Number(event.target.value) })}
                  className="vs-input"
                />
              </Field>
              {active?.capabilities.continuation === false && (
                <p className="text-micro text-warning">This provider does not support continuation.</p>
              )}
            </div>
          )}

          {active?.capabilities.mock && (
            <p className="flex items-center gap-2 text-micro text-warning">
              <Sparkles size={16} strokeWidth={1.75} /> Mock provider — deterministic, not AI
            </p>
          )}
          {active?.type === 'local-tracer' && (
            <p className="flex items-center gap-2 text-micro text-accent">
              <Sparkles size={16} strokeWidth={1.75} /> Built-in smooth cubic-Bézier tracer
            </p>
          )}

          {errorMessage && <p className="text-caption text-danger">{errorMessage}</p>}
          {warnings.slice(-2).map((warning, index) => (
            <p key={`${warning}-${index}`} className="text-micro text-warning">{warning}</p>
          ))}

          <div className="grid grid-cols-[1fr_auto] gap-2 pt-1">
            {busy ? (
              <Button variant="danger" icon={<CircleStop size={16} strokeWidth={1.75} />} onClick={onStop}>
                Stop
              </Button>
            ) : (
              <Button variant="primary" icon={<Play size={16} strokeWidth={1.75} />} onClick={onVectorize} disabled={!image || !providerId}>
                Vectorize
              </Button>
            )}
            <IconButton label="Resume last recoverable generation" onClick={onResume} disabled={!canResume || !generation}>
              <RotateCcw size={16} strokeWidth={1.75} />
            </IconButton>
          </div>
          {!providerId && <p className="text-micro text-warning">Configure a model in Settings to vectorize.</p>}
          {busy && (
            <div className="flex items-center justify-between text-micro text-muted">
              <span className="flex items-center gap-1"><Layers3 size={16} strokeWidth={1.75} /> take {stats.take}</span>
              <span className="vs-numeric">{stats.chars.toLocaleString()} chars</span>
            </div>
          )}
        </div>
      </Panel>
    </aside>
  );
}
