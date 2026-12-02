import { useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  Copy,
  Eye,
  EyeOff,
  Lock,
  Search,
  Sparkles,
  Trash2,
  Unlock,
} from 'lucide-react';
import { Button, Field, IconButton, Panel } from './ui';
import { findLayer, useStudio } from '../store/useStudio';
import {
  deleteElement,
  duplicateElement,
  renameElement,
  reorderElement,
  setAttributes,
  setTextContent,
  setVisibility,
} from '../store/editor';
import type { ArtifactCertificate, LayerNode } from '../types';
import { api } from '../api/client';
import { COLOR } from '../styles/colorTokens';

function LayerRow({ node, depth }: { node: LayerNode; depth: number }) {
  const { selectedLayerId, selectLayer, applyEdit } = useStudio();
  const [expanded, setExpanded] = useState(depth < 2);
  const [locked, setLocked] = useState(false);
  const selected = selectedLayerId === node.id;
  const hasChildren = node.children.length > 0;

  return (
    <div>
      <div
        className={`group flex h-8 items-center gap-1 pr-1 text-dense ${selected ? 'bg-accent text-accent-ink' : 'text-ink hover:bg-surface'}`}
        style={{ paddingLeft: `${8 + depth * 16}px` }}
      >
        <button
          type="button"
          aria-label={expanded ? 'Collapse group' : 'Expand group'}
          onClick={() => setExpanded((value) => !value)}
          className={`flex h-5 w-5 items-center justify-center ${hasChildren ? '' : 'invisible'}`}
        >
          {expanded ? <ChevronDown size={16} strokeWidth={1.75} /> : <ChevronRight size={16} strokeWidth={1.75} />}
        </button>
        <button type="button" onClick={() => selectLayer(node.id)} className="min-w-0 flex-1 truncate text-left">
          {node.name}
        </button>
        <IconButton
          label={node.visible ? 'Hide layer' : 'Show layer'}
          onClick={() => applyEdit((svg) => setVisibility(svg, node.id, !node.visible))}
          className="h-6 w-6 after:-inset-2.5"
        >
          {node.visible ? <Eye size={16} strokeWidth={1.75} /> : <EyeOff size={16} strokeWidth={1.75} />}
        </IconButton>
        <IconButton label={locked ? 'Unlock layer' : 'Lock layer'} onClick={() => setLocked((value) => !value)} className="h-6 w-6 after:-inset-2.5" active={locked}>
          {locked ? <Lock size={16} strokeWidth={1.75} /> : <Unlock size={16} strokeWidth={1.75} />}
        </IconButton>
      </div>
      {expanded && node.children.map((child) => <LayerRow key={child.id} node={child} depth={depth + 1} />)}
    </div>
  );
}

function matches(node: LayerNode, query: string): boolean {
  if (!query) return true;
  return (
    node.name.toLowerCase().includes(query.toLowerCase()) ||
    node.id.toLowerCase().includes(query.toLowerCase()) ||
    node.children.some((child) => matches(child, query))
  );
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: 'success' | 'warning' | 'danger' }) {
  const colour = tone === 'success' ? 'text-success' : tone === 'warning' ? 'text-warning' : tone === 'danger' ? 'text-danger' : 'text-ink';
  return (
    <div className="flex justify-between gap-2">
      <span className="text-muted">{label}</span>
      <span className={`vs-numeric ${colour}`}>{value}</span>
    </div>
  );
}

function CertificatePanel({ certificate }: { certificate: ArtifactCertificate | null }) {
  if (!certificate) {
    return <p className="text-caption text-muted">Generate a vector to inspect its measured artifact certificate.</p>;
  }
  const { colors, geometry, effects, vector, palette, optimization, fidelity } = certificate;

  return (
    <div className="space-y-2 text-caption">
      <Metric label="Schema" value={certificate.schema} />
      <Metric label="Published bytes" value={certificate.size_bytes.toLocaleString()} />
      <Metric label="Colours" value={`${colors.actual} · ${colors.opaque} opaque`} />
      <Metric label="Translucent" value={`${colors.translucent}`} />
      <Metric label="Paths / nodes" value={`${geometry.paths} / ${geometry.nodes}`} />
      <Metric label="Elements / primitives" value={`${geometry.elements} / ${geometry.primitives}`} />
      <Metric label="Gradients / stops" value={`${effects.gradients} / ${effects.stops}`} />
      <Metric
        label="True vector"
        value={vector.true_vector ? 'yes' : 'no'}
        tone={vector.true_vector ? 'success' : 'warning'}
      />
      <div className="flex flex-wrap gap-1 pt-1" aria-label="Measured palette">
        {colors.palette.slice(0, 12).map((entry) => (
          <span
            key={`${entry.hex}-${entry.roles.join('-')}`}
            title={`${entry.hex} · ${entry.uses} uses · ${entry.roles.join(', ')}`}
            className="h-4 w-4 rounded-sm border border-border"
            style={{ background: entry.hex }}
          />
        ))}
      </div>

      {palette && (
        <div className="border-t border-border pt-2">
          <p className="vs-label mb-1">Palette enforcement</p>
          <Metric label="Mode / target" value={`${palette.mode} · ${palette.requested ?? '—'}`} />
          <Metric label="Opaque colours" value={`${palette.before} → ${palette.after}`} />
          <Metric label="Mean ΔE" value={palette.mean_delta_e.toFixed(1)} />
          <Metric label="Max ΔE" value={palette.max_delta_e.toFixed(1)} />
          <Metric label="Collapsed gradients" value={`${palette.collapsed_gradients}`} tone={palette.collapsed_gradients ? 'warning' : undefined} />
          {palette.divergence && <Metric label="Divergence" value={palette.divergence} tone="warning" />}
        </div>
      )}

      {optimization && (
        <div className="border-t border-border pt-2">
          <p className="vs-label mb-1">Optimisation</p>
          <Metric label="Preset" value={optimization.preset} />
          <Metric label="Nodes" value={`${optimization.before_nodes} → ${optimization.after_nodes}`} />
          <Metric label="Bytes" value={`${optimization.before_bytes} → ${optimization.after_bytes}`} />
        </div>
      )}

      {fidelity && (
        <div className="border-t border-border pt-2">
          <p className="vs-label mb-1">Reference fidelity</p>
          <Metric label="Palette ΔE" value={fidelity.palette_delta_e_mean.toFixed(1)} />
          <Metric label="Reference colours" value={`${fidelity.reference_colors}`} />
          <p className="text-micro text-muted">{fidelity.note}</p>
        </div>
      )}

      {certificate.warnings.length > 0 && (
        <div className="border-t border-border pt-2">
          {certificate.warnings.map((warning, index) => (
            <p key={`${warning}-${index}`} className="text-micro text-warning">{warning}</p>
          ))}
        </div>
      )}
    </div>
  );
}

export function RightSidebar() {
  const {
    layers,
    selectedLayerId,
    finalSvg,
    previewSvg,
    validation,
    certificate,
    applyEdit,
    selectLayer,
    optimizedSvg,
    setOptimizedSvg,
    notify,
  } = useStudio();
  const [query, setQuery] = useState('');
  const [preset, setPreset] = useState<'preserve' | 'balanced' | 'minimize'>('balanced');
  const [optimizing, setOptimizing] = useState(false);

  const selected = findLayer(layers?.tree ?? null, selectedLayerId);
  const document = finalSvg || previewSvg;
  const tree = useMemo(() => {
    if (!layers || !query) return layers?.tree ?? null;
    const filter = (node: LayerNode): LayerNode | null => {
      if (!matches(node, query)) return null;
      return { ...node, children: node.children.map(filter).filter((child): child is LayerNode => child !== null) };
    };
    return filter(layers.tree);
  }, [layers, query]);

  const update = (attributes: Record<string, string>) => {
    if (!selected) return;
    applyEdit((svg) => setAttributes(svg, selected.id, attributes));
  };

  const runOptimize = async () => {
    if (!document) return;
    setOptimizing(true);
    try {
      const result = await api.optimize(document, preset);
      setOptimizedSvg(result.svg);
      notify('success', `Optimized: ${result.original_bytes} → ${result.optimized_bytes} bytes`);
    } catch (error) {
      notify('error', (error as Error).message);
    } finally {
      setOptimizing(false);
    }
  };

  return (
    <aside className="flex h-full w-[300px] shrink-0 flex-col overflow-y-auto border-l border-border bg-panel">
      <Panel title="Layers" action={<span className="text-micro text-muted">{Number(layers?.stats.elements ?? 0)} elements</span>}>
        <div className="relative mb-2">
          <Search size={16} strokeWidth={1.75} className="absolute left-2 top-2 text-muted" />
          <input
            aria-label="Search layers"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search layers"
            className="vs-input pl-10"
          />
        </div>
        <div className="-mx-1 max-h-64 overflow-y-auto rounded-sm border border-border bg-canvas py-1">
          {tree ? (
            <LayerRow node={tree} depth={0} />
          ) : (
            <p className="px-3 py-4 text-center text-caption text-muted">No semantic layers yet</p>
          )}
        </div>
      </Panel>

      <Panel title="Properties" action={selected ? <span className="text-micro text-muted vs-mono">{selected.tag}</span> : undefined}>
        {selected ? (
          <div className="space-y-2">
            <Field label="Name">
              <input
                className="vs-input"
                value={selected.name}
                onChange={(event) =>
                  applyEdit((svg) => renameElement(svg, selected.id, event.target.value))
                }
              />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Fill">
                <input
                  type="color"
                  className="h-10 w-full cursor-pointer rounded-sm border border-control bg-canvas"
                  value={/^#[0-9a-f]{6}$/i.test(selected.attributes.fill ?? '') ? selected.attributes.fill : COLOR.primary400}
                  onChange={(event) => update({ fill: event.target.value })}
                />
              </Field>
              <Field label="Stroke">
                <input
                  type="color"
                  className="h-10 w-full cursor-pointer rounded-sm border border-control bg-canvas"
                  value={/^#[0-9a-f]{6}$/i.test(selected.attributes.stroke ?? '') ? selected.attributes.stroke : COLOR.neutral950}
                  onChange={(event) => update({ stroke: event.target.value })}
                />
              </Field>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Opacity" hint={selected.attributes.opacity ?? '1'}>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={Number(selected.attributes.opacity ?? 1)}
                  onChange={(event) => update({ opacity: event.target.value })}
                  className="w-full accent-[var(--accent)]"
                />
              </Field>
              <Field label="Stroke width">
                <input
                  className="vs-input"
                  value={selected.attributes['stroke-width'] ?? ''}
                  placeholder="0"
                  onChange={(event) => update({ 'stroke-width': event.target.value })}
                />
              </Field>
            </div>
            {selected.text && (
              <Field label="Text content">
                <input
                  className="vs-input"
                  value={selected.text}
                  onChange={(event) =>
                    applyEdit((svg) => setTextContent(svg, selected.id, event.target.value))
                  }
                />
              </Field>
            )}
            <Field label="Transform">
              <input
                className="vs-input"
                value={selected.attributes.transform ?? ''}
                placeholder="none"
                onChange={(event) => update({ transform: event.target.value })}
              />
            </Field>
            <div className="flex gap-1 pt-1">
              <IconButton label="Move up one sibling" onClick={() => applyEdit((svg) => reorderElement(svg, selected.id, 'up'))}><ArrowUp size={16} strokeWidth={1.75} /></IconButton>
              <IconButton label="Move down one sibling" onClick={() => applyEdit((svg) => reorderElement(svg, selected.id, 'down'))}><ArrowDown size={16} strokeWidth={1.75} /></IconButton>
              <IconButton label="Duplicate object" onClick={() => applyEdit((svg) => duplicateElement(svg, selected.id))}><Copy size={16} strokeWidth={1.75} /></IconButton>
              <IconButton
                label="Delete object"
                onClick={() => {
                  applyEdit((svg) => deleteElement(svg, selected.id));
                  selectLayer(null);
                }}
              >
                <Trash2 size={16} strokeWidth={1.75} />
              </IconButton>
            </div>
          </div>
        ) : (
          <p className="text-caption text-muted">Select a layer to inspect and edit its attributes.</p>
        )}
      </Panel>

      <Panel title="Document">
        <div className="space-y-1 text-caption">
          {Object.entries(layers?.stats ?? {}).map(([key, value]) => (
            <div key={key} className="flex justify-between gap-2">
              <span className="text-muted">{key}</span>
              <span className="vs-numeric text-ink">{typeof value === 'number' ? value : JSON.stringify(value)}</span>
            </div>
          ))}
          <div className="flex justify-between"><span className="text-muted">SVG bytes</span><span className="vs-numeric text-ink">{document.length}</span></div>
          {optimizedSvg && <div className="flex justify-between"><span className="text-muted">Optimized bytes</span><span className="vs-numeric text-ink">{optimizedSvg.length}</span></div>}
        </div>
        {validation && validation.issues.length > 0 && (
          <div className="mt-3 border-t border-border pt-2">
            <p className="vs-label mb-1">Validation</p>
            {validation.issues.slice(0, 8).map((issue, index) => (
              <p key={`${issue.code}-${index}`} className={`text-micro ${issue.severity === 'error' ? 'text-danger' : 'text-warning'}`}>
                {issue.message}
              </p>
            ))}
          </div>
        )}
      </Panel>

      <Panel title="Artifact certificate" action={<span className="text-micro text-muted">measured</span>}>
        <CertificatePanel certificate={certificate} />
      </Panel>

      <Panel title="Optimization">
        <div className="flex gap-2">
          <select
            aria-label="Optimization preset"
            value={preset}
            onChange={(event) => setPreset(event.target.value as typeof preset)}
            className="vs-input flex-1"
          >
            <option value="preserve">Preserve editability</option>
            <option value="balanced">Balanced</option>
            <option value="minimize">Minimize file size</option>
          </select>
          <Button icon={<Sparkles size={16} strokeWidth={1.75} />} onClick={() => void runOptimize()} disabled={!document || optimizing}>
            {optimizing ? '…' : 'Optimize'}
          </Button>
        </div>
        {optimizedSvg && (
          <Button className="mt-2 w-full" onClick={() => useStudio.getState().setFinalSvg(optimizedSvg)}>
            Apply optimized version
          </Button>
        )}
      </Panel>
    </aside>
  );
}
