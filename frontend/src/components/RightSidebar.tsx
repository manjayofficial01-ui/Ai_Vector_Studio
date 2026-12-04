import { useMemo, useRef, useState, type DragEvent } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  Copy,
  Eye,
  EyeOff,
  GripVertical,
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
  moveElement,
  renameElement,
  reorderElement,
  setAttributes,
  setTextContent,
  setVisibility,
} from '../store/editor';
import type { ArtifactCertificate, LayerNode } from '../types';
import { api } from '../api/client';
import { COLOR } from '../styles/colorTokens';

type DropPosition = 'before' | 'after' | 'inside';
type DropTarget = { id: string; position: DropPosition } | null;

const CONTAINER_TAGS = new Set(['g', 'svg', 'defs', 'clipPath', 'mask', 'pattern', 'symbol']);

interface LayerRowProps {
  node: LayerNode;
  depth: number;
  parentHidden?: boolean;
  draggingId: string | null;
  dropTarget: DropTarget;
  onDragStart: (id: string) => (event: DragEvent<HTMLDivElement>) => void;
  onDragOver: (node: LayerNode) => (event: DragEvent<HTMLDivElement>) => void;
  onDrop: (node: LayerNode) => (event: DragEvent<HTMLDivElement>) => void;
  onDragEnd: () => void;
}

function LayerRow({
  node,
  depth,
  parentHidden = false,
  draggingId,
  dropTarget,
  onDragStart,
  onDragOver,
  onDrop,
  onDragEnd,
}: LayerRowProps) {
  const { selectedLayerId, selectLayer, applyEdit } = useStudio();
  const [expanded, setExpanded] = useState(depth < 2);
  const [locked, setLocked] = useState(false);
  const selected = selectedLayerId === node.id;
  const hasChildren = node.children.length > 0;
  const effectivelyVisible = node.visible && !parentHidden;
  const iconClass = selected ? 'text-accent-ink hover:bg-transparent hover:text-accent-ink' : '';
  const drop = dropTarget?.id === node.id ? dropTarget.position : null;
  const canDrag = depth > 0 && !locked;

  return (
    <div>
      <div
        draggable={canDrag}
        title={depth > 0 ? 'Drag to reorder or drop onto a group' : 'Root SVG container'}
        onDragStart={canDrag ? onDragStart(node.id) : undefined}
        onDragOver={onDragOver(node)}
        onDrop={onDrop(node)}
        onDragEnd={onDragEnd}
        className={`group flex h-8 select-none items-center gap-1 pr-1 text-dense transition-opacity ${
          selected
            ? 'bg-accent text-accent-ink'
            : effectivelyVisible
              ? 'text-ink hover:bg-surface'
              : 'text-muted hover:bg-surface'
        }`}
        style={{
          paddingLeft: `${8 + depth * 16}px`,
          opacity: draggingId === node.id ? 0.5 : effectivelyVisible ? 1 : 0.65,
          boxShadow: drop === 'before'
            ? 'inset 0 2px 0 var(--accent)'
            : drop === 'after'
              ? 'inset 0 -2px 0 var(--accent)'
              : drop === 'inside'
                ? 'inset 0 0 0 2px var(--accent)'
                : undefined,
        }}
      >
        <span
          aria-hidden="true"
          className={`shrink-0 ${canDrag ? 'cursor-grab' : 'opacity-30'} ${selected ? 'text-accent-ink' : 'text-muted'}`}
        >
          <GripVertical size={14} strokeWidth={1.75} />
        </span>
        <button
          type="button"
          draggable={false}
          aria-label={expanded ? 'Collapse group' : 'Expand group'}
          onMouseDown={(event) => event.stopPropagation()}
          onClick={() => setExpanded((value) => !value)}
          className={`flex h-5 w-5 shrink-0 items-center justify-center ${hasChildren ? '' : 'invisible'}`}
        >
          {expanded ? <ChevronDown size={16} strokeWidth={1.75} /> : <ChevronRight size={16} strokeWidth={1.75} />}
        </button>
        <span
          role="button"
          tabIndex={0}
          aria-label={`Select ${node.name}`}
          onClick={() => selectLayer(node.id)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              selectLayer(node.id);
            }
          }}
          className={`min-w-0 flex-1 cursor-pointer truncate text-left ${!effectivelyVisible && !selected ? 'line-through decoration-muted/60' : ''}`}
        >
          {node.name}
        </span>
        <IconButton
          draggable={false}
          label={node.visible ? 'Hide layer' : 'Show layer'}
          onMouseDown={(event) => event.stopPropagation()}
          onClick={() => applyEdit((svg) => setVisibility(svg, node.id, !node.visible))}
          className={`h-6 w-6 after:-inset-2.5 ${iconClass}`}
        >
          {node.visible ? <Eye size={16} strokeWidth={1.75} /> : <EyeOff size={16} strokeWidth={1.75} />}
        </IconButton>
        <IconButton
          draggable={false}
          label={locked ? 'Unlock layer' : 'Lock layer'}
          onMouseDown={(event) => event.stopPropagation()}
          onClick={() => setLocked((value) => !value)}
          className={`h-6 w-6 after:-inset-2.5 ${iconClass}`}
          active={locked}
        >
          {locked ? <Lock size={16} strokeWidth={1.75} /> : <Unlock size={16} strokeWidth={1.75} />}
        </IconButton>
      </div>
      {expanded && node.children.map((child) => (
        <LayerRow
          key={child.id}
          node={child}
          depth={depth + 1}
          parentHidden={!effectivelyVisible}
          draggingId={draggingId}
          dropTarget={dropTarget}
          onDragStart={onDragStart}
          onDragOver={onDragOver}
          onDrop={onDrop}
          onDragEnd={onDragEnd}
        />
      ))}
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
  const { colors, geometry, effects, vector, palette, optimization, fidelity, output } = certificate;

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
      <Metric
        label="Stacking"
        value={
          geometry.stacking === 'unknown'
            ? '—'
            : `${geometry.stacking} · ${geometry.overlap_index.toFixed(2)}×`
        }
        tone={geometry.viewbox_consistent ? undefined : 'warning'}
      />
      <Metric
        label="ViewBox"
        value={geometry.viewbox_consistent ? (geometry.viewbox ?? 'derived') : 'aspect mismatch'}
        tone={geometry.viewbox_consistent ? undefined : 'warning'}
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
          <Metric label="Mean ΔE2000" value={palette.mean_delta_e_2000.toFixed(2)} />
          <Metric label="Max ΔE2000" value={palette.max_delta_e_2000.toFixed(2)} />
          <Metric label="Collapsed gradients" value={`${palette.collapsed_gradients}`} tone={palette.collapsed_gradients ? 'warning' : undefined} />
          {palette.divergence && <Metric label="Divergence" value={palette.divergence} tone="warning" />}
        </div>
      )}

      {output && (output.mode !== 'color' || output.target_palette.length > 0 || output.target_remapped > 0) && (
        <div className="border-t border-border pt-2">
          <p className="vs-label mb-1">Output pass</p>
          <Metric label="Mode" value={output.mode} />
          {output.mode !== 'color' && <Metric label="Paints converted" value={`${output.converted}`} />}
          {output.target_palette.length > 0 && (
            <>
              <Metric
                label="Brand match"
                value={`${output.target_snapped} snapped · ${output.target_remapped} remapped`}
              />
              <Metric
                label="Brand ΔE"
                value={`${output.target_delta_e_mean.toFixed(1)} mean · ${output.target_delta_e_max.toFixed(1)} max`}
              />
              {output.target_unmatched > 0 && (
                <Metric label="Outside tolerance" value={`${output.target_unmatched}`} tone="warning" />
              )}
              <div className="flex flex-wrap gap-1" aria-label="Target palette">
                {output.target_palette.map((colour) => (
                  <span
                    key={colour}
                    title={colour}
                    className="h-4 w-4 rounded-sm border border-border"
                    style={{ background: colour }}
                  />
                ))}
              </div>
            </>
          )}
          {output.target_remapped > 0 && output.target_palette.length === 0 && (
            <Metric label="Colours substituted" value={`${output.target_remapped}`} />
          )}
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
    applySvg,
    selectLayer,
    optimizedSvg,
    setOptimizedSvg,
    notify,
  } = useStudio();
  const [query, setQuery] = useState('');
  const [preset, setPreset] = useState<'preserve' | 'balanced' | 'minimize'>('balanced');
  const [optimizing, setOptimizing] = useState(false);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dropTarget, setDropTarget] = useState<DropTarget>(null);
  const draggingIdRef = useRef<string | null>(null);
  const dropTargetRef = useRef<DropTarget>(null);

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

  const resolveDropPosition = (node: LayerNode, event: DragEvent<HTMLDivElement>): DropPosition => {
    if (node.tag === 'svg') return 'inside';
    const rect = event.currentTarget.getBoundingClientRect();
    const clientY = event.clientY;
    if (typeof clientY !== 'number' || !Number.isFinite(clientY) || rect.height <= 0) {
      return dropTargetRef.current?.id === node.id ? dropTargetRef.current.position : 'before';
    }
    const offset = clientY - rect.top;
    if (CONTAINER_TAGS.has(node.tag)) {
      if (offset < rect.height * 0.25) return 'before';
      if (offset > rect.height * 0.75) return 'after';
      return 'inside';
    }
    return offset < rect.height / 2 ? 'before' : 'after';
  };

  const onDragStart = (id: string) => (event: DragEvent<HTMLDivElement>) => {
    draggingIdRef.current = id;
    setDraggingId(id);
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', id);
  };
  const onDragOver = (node: LayerNode) => (event: DragEvent<HTMLDivElement>) => {
    const activeId = draggingIdRef.current || draggingId;
    if (!activeId || activeId === node.id) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    const position = resolveDropPosition(node, event);
    const next: DropTarget = { id: node.id, position };
    dropTargetRef.current = next;
    setDropTarget((current) =>
      current?.id === node.id && current.position === position ? current : next,
    );
  };
  const onDrop = (node: LayerNode) => (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    const sourceId = draggingIdRef.current || draggingId || event.dataTransfer.getData('text/plain');
    const position = resolveDropPosition(node, event);
    if (sourceId && sourceId !== node.id) {
      applyEdit((svg) => moveElement(svg, sourceId, node.id, position));
    }
    draggingIdRef.current = null;
    dropTargetRef.current = null;
    setDraggingId(null);
    setDropTarget(null);
  };
  const onDragEnd = () => {
    draggingIdRef.current = null;
    dropTargetRef.current = null;
    setDraggingId(null);
    setDropTarget(null);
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
            <LayerRow
              node={tree}
              depth={0}
              draggingId={draggingId}
              dropTarget={dropTarget}
              onDragStart={onDragStart}
              onDragOver={onDragOver}
              onDrop={onDrop}
              onDragEnd={onDragEnd}
            />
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
                onChange={(event) => {
                  const name = event.target.value;
                  const nextId = name.trim().replace(/[^A-Za-z0-9_-]+/g, '-');
                  applyEdit((svg) => renameElement(svg, selected.id, name), nextId || undefined);
                }}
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
          <Button className="mt-2 w-full" onClick={() => applySvg(optimizedSvg)}>
            Apply optimized version
          </Button>
        )}
      </Panel>
    </aside>
  );
}
