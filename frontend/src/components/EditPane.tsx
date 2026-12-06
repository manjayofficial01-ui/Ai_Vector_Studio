import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Circle,
  Copy,
  Diamond,
  Download,
  Grid2X2,
  Hand,
  Minus,
  MousePointer2,
  PaintBucket,
  PenTool,
  Plus,
  Redo2,
  RotateCcw,
  Scan,
  Scissors,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  Undo2,
  Wand2,
} from 'lucide-react';
import { Button, EmptyState, IconButton } from './ui';
import { findLayer, useStudio } from '../store/useStudio';
import { setAttributes } from '../store/editor';
import { copyText } from '../engines/export';
import { saveExport } from '../engines/saveAs';
import {
  booleanPathOp,
  deleteNodeAndBreak,
  deleteNodeAndHeal,
  extractDocumentColors,
  findClosestSegment,
  insertNodeOnSegment,
  moveAnchor,
  moveHandle,
  parseSvgPath,
  remapDocumentColor,
  serializeCleanSvg,
  serializeSvgPath,
  setNodeMode,
  simplifySubpath,
  translateElement,
  type BooleanOp,
  type HandleMode,
  type Point,
  type Subpath,
} from '../engines/pathEditor';

type EditTool = 'select' | 'node' | 'add-node' | 'delete-node';

interface ViewBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

interface NodeSelection {
  subIndex: number;
  nodeIndex: number;
}

type DragState =
  | { kind: 'pan'; startClient: Point; startPan: Point }
  | { kind: 'shape'; id: string; startSvg: Point; delta: Point }
  | { kind: 'anchor'; subIndex: number; nodeIndex: number; startSvg: Point; origin: Point }
  | { kind: 'handle'; subIndex: number; nodeIndex: number; which: 'in' | 'out'; startSvg: Point }
  | null;

function parseViewBox(source: string): { viewBox: ViewBox; innerHtml: string } {
  const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
  const root = doc.documentElement;
  if (!root || root.localName !== 'svg') {
    return { viewBox: { x: 0, y: 0, w: 512, h: 512 }, innerHtml: '' };
  }
  const vb = root.getAttribute('viewBox');
  let viewBox: ViewBox = { x: 0, y: 0, w: 512, h: 512 };
  if (vb) {
    const parts = vb.trim().split(/[\s,]+/).map(Number);
    if (parts.length === 4 && parts.every(Number.isFinite)) {
      viewBox = { x: parts[0], y: parts[1], w: Math.max(1, parts[2]), h: Math.max(1, parts[3]) };
    }
  } else {
    const w = parseFloat(root.getAttribute('width') ?? '');
    const h = parseFloat(root.getAttribute('height') ?? '');
    if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
      viewBox = { x: 0, y: 0, w, h };
    }
  }
  const serializer = new XMLSerializer();
  const innerHtml = Array.from(root.childNodes)
    .map((node) => serializer.serializeToString(node))
    .join('');
  return { viewBox, innerHtml };
}

function normalizeHex(color: string): string {
  if (/^#[0-9a-f]{6}$/i.test(color)) return color;
  if (/^#[0-9a-f]{3}$/i.test(color)) {
    return `#${color[1]}${color[1]}${color[2]}${color[2]}${color[3]}${color[3]}`;
  }
  return '#000000';
}

export function EditPane() {
  const {
    finalSvg,
    previewSvg,
    project,
    image,
    generation,
    layers,
    selectedLayerId,
    selectLayer,
    applyEdit,
    undo,
    redo,
    historyPast,
    historyFuture,
    zoom,
    setZoom,
    pan,
    setPan,
    showCheckerboard,
    toggleCheckerboard,
    notify,
  } = useStudio();

  const source = finalSvg || previewSvg;
  const [tool, setTool] = useState<EditTool>('select');
  const [panMode, setPanMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [selectedNode, setSelectedNode] = useState<NodeSelection | null>(null);
  const [draftSubpaths, setDraftSubpaths] = useState<Subpath[] | null>(null);
  const [drag, setDrag] = useState<DragState>(null);
  const [simplifyOpen, setSimplifyOpen] = useState(false);
  const [simplifyTolerance, setSimplifyTolerance] = useState(1.5);
  const [simplifyAngle, setSimplifyAngle] = useState(135);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportDecimals, setExportDecimals] = useState(2);
  const [exportResponsive, setExportResponsive] = useState(false);
  const [exportStripMeta, setExportStripMeta] = useState(true);
  const [remapTarget, setRemapTarget] = useState<string | null>(null);
  const [remapValue, setRemapValue] = useState('#3b82f6');
  const svgRef = useRef<SVGSVGElement | null>(null);

  const selectedLayer = useMemo(
    () => (layers && selectedLayerId ? findLayer(layers.tree, selectedLayerId) : null),
    [layers, selectedLayerId],
  );

  const isPathSelected = selectedLayer?.tag === 'path' && Boolean(selectedLayer.attributes.d);

  const parsedSubpaths = useMemo(() => {
    if (!isPathSelected || !selectedLayer?.attributes.d) return [];
    return parseSvgPath(selectedLayer.attributes.d);
  }, [isPathSelected, selectedLayer]);

  const activeSubpaths = draftSubpaths ?? parsedSubpaths;

  const { viewBox, innerHtml } = useMemo(
    () => (source ? parseViewBox(source) : { viewBox: { x: 0, y: 0, w: 512, h: 512 }, innerHtml: '' }),
    [source],
  );

  const documentColors = useMemo(() => (source ? extractDocumentColors(source) : []), [source]);

  // Clear node selection when switching layers; keep multi-select in sync
  useEffect(() => {
    setSelectedNode(null);
    setDraftSubpaths(null);
    setSelectedIds((prev) => {
      if (!selectedLayerId) return [];
      return prev.includes(selectedLayerId) ? prev : [selectedLayerId];
    });
  }, [selectedLayerId]);

  const clientToSvg = useCallback(
    (clientX: number, clientY: number): Point => {
      const svg = svgRef.current;
      if (!svg) return { x: 0, y: 0 };
      const ctm = typeof svg.getScreenCTM === 'function' ? svg.getScreenCTM() : null;
      if (ctm) {
        const inv = ctm.inverse();
        return {
          x: inv.a * clientX + inv.c * clientY + inv.e,
          y: inv.b * clientX + inv.d * clientY + inv.f,
        };
      }
      const rect = svg.getBoundingClientRect();
      const rx = rect.width ? (clientX - rect.left) / rect.width : 0;
      const ry = rect.height ? (clientY - rect.top) / rect.height : 0;
      return {
        x: viewBox.x + rx * viewBox.w,
        y: viewBox.y + ry * viewBox.h,
      };
    },
    [viewBox],
  );

  const commitSubpaths = useCallback(
    (nextSubs: Subpath[]) => {
      if (!selectedLayerId) return;
      const nextD = serializeSvgPath(nextSubs);
      applyEdit((svg) => setAttributes(svg, selectedLayerId, { d: nextD }), selectedLayerId);
    },
    [applyEdit, selectedLayerId],
  );

  const activeAnchor = useMemo(() => {
    if (!selectedNode) return null;
    return activeSubpaths[selectedNode.subIndex]?.nodes[selectedNode.nodeIndex] ?? null;
  }, [activeSubpaths, selectedNode]);

  const simplifyPreview = useMemo(() => {
    if (!simplifyOpen || !activeSubpaths.length) return null;
    let before = 0;
    let after = 0;
    const simplified = activeSubpaths.map((sub) => {
      const res = simplifySubpath(sub, simplifyTolerance, simplifyAngle);
      before += res.beforeCount;
      after += res.afterCount;
      return res.subpath;
    });
    return { simplified, before, after };
  }, [simplifyOpen, activeSubpaths, simplifyTolerance, simplifyAngle]);

  // Keyboard shortcuts for EditPane
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest('input, textarea, select, [contenteditable="true"]')) return;

      const key = event.key.toLowerCase();
      if (key === 'v') setTool('select');
      else if (key === 'a' && !event.ctrlKey && !event.metaKey) setTool('node');
      else if ((event.key === 'Delete' || event.key === 'Backspace') && tool === 'node' && selectedNode) {
        event.preventDefault();
        const sub = activeSubpaths[selectedNode.subIndex];
        if (!sub) return;
        const nextSub = event.shiftKey
          ? deleteNodeAndBreak(sub, selectedNode.nodeIndex)
          : deleteNodeAndHeal(sub, selectedNode.nodeIndex);
        const nextSubs = activeSubpaths.map((s, idx) => (idx === selectedNode.subIndex ? nextSub : s));
        setSelectedNode(null);
        commitSubpaths(nextSubs);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [tool, selectedNode, activeSubpaths, commitSubpaths]);

  const handleCanvasPointerDown = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!source) return;
    if (panMode || event.button === 1) {
      setDrag({
        kind: 'pan',
        startClient: { x: event.clientX, y: event.clientY },
        startPan: { ...pan },
      });
      event.currentTarget.setPointerCapture?.(event.pointerId);
      return;
    }

    const svgPt = clientToSvg(event.clientX, event.clientY);

    if (tool === 'add-node' && isPathSelected) {
      let bestSub = -1;
      let bestHit: ReturnType<typeof findClosestSegment> = null;
      activeSubpaths.forEach((sub, idx) => {
        const hit = findClosestSegment(sub, svgPt);
        if (hit && (!bestHit || hit.distance < bestHit.distance)) {
          bestHit = hit;
          bestSub = idx;
        }
      });
      if (bestSub >= 0 && bestHit && (bestHit as { distance: number }).distance < Math.max(viewBox.w, viewBox.h) * 0.04) {
        const hit = bestHit as NonNullable<ReturnType<typeof findClosestSegment>>;
        const nextSub = insertNodeOnSegment(activeSubpaths[bestSub], hit.segIndex, hit.t);
        const nextSubs = activeSubpaths.map((s, idx) => (idx === bestSub ? nextSub : s));
        commitSubpaths(nextSubs);
        setSelectedNode({ subIndex: bestSub, nodeIndex: hit.segIndex + 1 });
        notify('info', 'Inserted curve node (De Casteljau split)');
      }
      return;
    }

    if (tool === 'select') {
      const target = (event.target as Element | null)?.closest?.('[id]');
      const hitId = target?.getAttribute('id');
      if (hitId && hitId !== svgRef.current?.id && hitId !== 'vs-edit-root') {
        if (event.shiftKey) {
          setSelectedIds((prev) => {
            const base = prev.length ? prev : selectedLayerId ? [selectedLayerId] : [];
            if (base.includes(hitId)) return base.filter((id) => id !== hitId);
            return [...base, hitId];
          });
        } else {
          setSelectedIds([hitId]);
        }
        selectLayer(hitId);
        setDrag({
          kind: 'shape',
          id: hitId,
          startSvg: svgPt,
          delta: { x: 0, y: 0 },
        });
        event.currentTarget.setPointerCapture?.(event.pointerId);
      } else {
        setSelectedIds([]);
        selectLayer(null);
      }
    }
  };

  const handleCanvasDoubleClick = (event: React.MouseEvent<SVGSVGElement>) => {
    if (tool === 'select') {
      const target = (event.target as Element | null)?.closest?.('[id]');
      const hitId = target?.getAttribute('id');
      if (hitId && hitId !== 'vs-edit-root') {
        selectLayer(hitId);
        if (target?.localName === 'path') {
          setTool('node');
        }
      }
    } else if (tool === 'node' && isPathSelected) {
      const svgPt = clientToSvg(event.clientX, event.clientY);
      let bestSub = -1;
      let bestHit: ReturnType<typeof findClosestSegment> = null;
      activeSubpaths.forEach((sub, idx) => {
        const hit = findClosestSegment(sub, svgPt);
        if (hit && (!bestHit || hit.distance < bestHit.distance)) {
          bestHit = hit;
          bestSub = idx;
        }
      });
      if (bestSub >= 0 && bestHit && (bestHit as { distance: number }).distance < Math.max(viewBox.w, viewBox.h) * 0.04) {
        const hit = bestHit as NonNullable<ReturnType<typeof findClosestSegment>>;
        const nextSub = insertNodeOnSegment(activeSubpaths[bestSub], hit.segIndex, hit.t);
        const nextSubs = activeSubpaths.map((s, idx) => (idx === bestSub ? nextSub : s));
        commitSubpaths(nextSubs);
        setSelectedNode({ subIndex: bestSub, nodeIndex: hit.segIndex + 1 });
      }
    }
  };

  const handlePointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    if (drag.kind === 'pan') {
      setPan({
        x: drag.startPan.x + event.clientX - drag.startClient.x,
        y: drag.startPan.y + event.clientY - drag.startClient.y,
      });
      return;
    }

    const pt = clientToSvg(event.clientX, event.clientY);
    if (drag.kind === 'shape') {
      let dx = pt.x - drag.startSvg.x;
      let dy = pt.y - drag.startSvg.y;
      if (event.shiftKey) {
        if (Math.abs(dx) > Math.abs(dy)) dy = 0;
        else dx = 0;
      }
      setDrag({ ...drag, delta: { x: dx, y: dy } });
      return;
    }

    if (drag.kind === 'anchor') {
      let dx = pt.x - drag.startSvg.x;
      let dy = pt.y - drag.startSvg.y;
      if (event.shiftKey) {
        const angle = Math.atan2(dy, dx);
        const snapped = Math.round(angle / (Math.PI / 12)) * (Math.PI / 12);
        const r = Math.hypot(dx, dy);
        dx = Math.cos(snapped) * r;
        dy = Math.sin(snapped) * r;
      }
      const targetX = drag.origin.x + dx;
      const targetY = drag.origin.y + dy;
      setDraftSubpaths((prev) => {
        const base = prev ?? parsedSubpaths;
        const sub = base[drag.subIndex];
        const node = sub?.nodes[drag.nodeIndex];
        if (!sub || !node) return base;
        const stepDx = targetX - node.x;
        const stepDy = targetY - node.y;
        return base.map((s, idx) => (idx === drag.subIndex ? moveAnchor(s, drag.nodeIndex, stepDx, stepDy) : s));
      });
      return;
    }

    if (drag.kind === 'handle') {
      setDraftSubpaths((prev) => {
        const base = prev ?? parsedSubpaths;
        const sub = base[drag.subIndex];
        if (!sub) return base;
        return base.map((s, idx) =>
          idx === drag.subIndex ? moveHandle(s, drag.nodeIndex, drag.which, pt, event.altKey) : s,
        );
      });
    }
  };

  const handlePointerUp = () => {
    if (!drag) return;
    if (drag.kind === 'shape' && (Math.abs(drag.delta.x) > 0.01 || Math.abs(drag.delta.y) > 0.01)) {
      applyEdit((svg) => translateElement(svg, drag.id, drag.delta.x, drag.delta.y), drag.id);
    } else if ((drag.kind === 'anchor' || drag.kind === 'handle') && draftSubpaths) {
      commitSubpaths(draftSubpaths);
      setDraftSubpaths(null);
    }
    setDrag(null);
  };

  const handleSetMode = (mode: HandleMode) => {
    if (!selectedNode) return;
    const sub = activeSubpaths[selectedNode.subIndex];
    if (!sub) return;
    const nextSub = setNodeMode(sub, selectedNode.nodeIndex, mode);
    commitSubpaths(activeSubpaths.map((s, idx) => (idx === selectedNode.subIndex ? nextSub : s)));
  };

  const handleToggleClosed = () => {
    const subIdx = selectedNode?.subIndex ?? 0;
    if (!activeSubpaths[subIdx]) return;
    const nextSubs = activeSubpaths.map((s, idx) => (idx === subIdx ? { ...s, closed: !s.closed } : s));
    commitSubpaths(nextSubs);
  };

  const handleDeleteNode = (breakContour: boolean) => {
    if (!selectedNode) return;
    const sub = activeSubpaths[selectedNode.subIndex];
    if (!sub) return;
    const nextSub = breakContour
      ? deleteNodeAndBreak(sub, selectedNode.nodeIndex)
      : deleteNodeAndHeal(sub, selectedNode.nodeIndex);
    setSelectedNode(null);
    commitSubpaths(activeSubpaths.map((s, idx) => (idx === selectedNode.subIndex ? nextSub : s)));
  };

  const handleApplySimplify = () => {
    if (!simplifyPreview) return;
    commitSubpaths(simplifyPreview.simplified);
    setSimplifyOpen(false);
    setSelectedNode(null);
    notify('success', `Simplified path: ${simplifyPreview.before} → ${simplifyPreview.after} nodes`);
  };

  const handleNumericAnchor = (axis: 'x' | 'y', raw: string) => {
    if (!selectedNode || !activeAnchor) return;
    const val = Number(raw);
    if (!Number.isFinite(val)) return;
    const dx = axis === 'x' ? val - activeAnchor.x : 0;
    const dy = axis === 'y' ? val - activeAnchor.y : 0;
    const nextSub = moveAnchor(activeSubpaths[selectedNode.subIndex], selectedNode.nodeIndex, dx, dy);
    commitSubpaths(activeSubpaths.map((s, idx) => (idx === selectedNode.subIndex ? nextSub : s)));
  };

  const handleRemapColor = () => {
    if (!remapTarget) return;
    applyEdit((svg) => remapDocumentColor(svg, remapTarget, remapValue), selectedLayerId ?? undefined);
    notify('success', `Remapped ${remapTarget} → ${remapValue}`);
    setRemapTarget(null);
  };

  const handleBooleanOp = (op: BooleanOp) => {
    if (selectedIds.length < 2) return;
    const [idA, idB] = selectedIds;
    applyEdit((svg) => booleanPathOp(svg, idA, idB, op), idA);
    setSelectedIds([idA]);
    notify('success', `Applied boolean ${op}`);
  };

  const buildCleanExportSvg = () =>
    serializeCleanSvg(source, {
      decimals: exportDecimals,
      responsive: exportResponsive,
      stripMetadata: exportStripMeta,
    });

  const handleCopyCleanSvg = async () => {
    try {
      await copyText(buildCleanExportSvg());
      notify('success', 'Clean SVG copied');
    } catch (error) {
      notify('error', (error as Error).message);
    }
  };

  const handleDownloadCleanSvg = async () => {
    try {
      const baseName = project?.title?.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'vector-studio';
      const outcome = await saveExport(buildCleanExportSvg(), 'svg', baseName, {
        project: { id: project?.id, title: project?.title, imageId: image?.id },
        generationId: generation?.id,
      });
      if (!outcome.canceled) notify('success', `Clean SVG saved as ${outcome.filename}`);
    } catch (error) {
      notify('error', (error as Error).message);
    }
  };

  const handleRadius = Math.max(viewBox.w, viewBox.h) * 0.008;

  if (!source) {
    return (
      <EmptyState
        icon={<PenTool size={24} strokeWidth={1.75} />}
        title="No vector document to edit"
        body="Upload an image and run Vectorize, or render the parametric head first, then switch to Edit to refine paths, Bézier handles, and colors."
      />
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Primary Edit Toolbar */}
      <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-1 border-b border-border bg-panel px-2 py-1">
        <IconButton
          label="Select & move shape (V)"
          active={tool === 'select' && !panMode}
          onClick={() => {
            setPanMode(false);
            setTool('select');
          }}
        >
          <MousePointer2 size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label="Edit Bézier nodes (A)"
          active={tool === 'node' && !panMode}
          onClick={() => {
            setPanMode(false);
            setTool('node');
          }}
        >
          <PenTool size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label="Insert node on segment (+)"
          active={tool === 'add-node' && !panMode}
          disabled={!isPathSelected}
          onClick={() => {
            setPanMode(false);
            setTool('add-node');
          }}
        >
          <Plus size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton
          label="Delete node (-)"
          active={tool === 'delete-node' && !panMode}
          disabled={!isPathSelected}
          onClick={() => {
            setPanMode(false);
            setTool('delete-node');
          }}
        >
          <Minus size={16} strokeWidth={1.75} />
        </IconButton>

        <div className="mx-1 h-4 w-px bg-border" />

        <IconButton label="Undo (Ctrl+Z)" disabled={!historyPast.length} onClick={undo}>
          <Undo2 size={16} strokeWidth={1.75} />
        </IconButton>
        <IconButton label="Redo (Ctrl+Shift+Z)" disabled={!historyFuture.length} onClick={redo}>
          <Redo2 size={16} strokeWidth={1.75} />
        </IconButton>

        {isPathSelected && (
          <>
            <div className="mx-1 h-4 w-px bg-border" />
            <IconButton
              label="Corner node (G0)"
              active={activeAnchor?.mode === 'corner'}
              disabled={!selectedNode}
              onClick={() => handleSetMode('corner')}
            >
              <Square size={14} strokeWidth={1.75} />
            </IconButton>
            <IconButton
              label="Smooth node (G1)"
              active={activeAnchor?.mode === 'smooth'}
              disabled={!selectedNode}
              onClick={() => handleSetMode('smooth')}
            >
              <Circle size={14} strokeWidth={1.75} />
            </IconButton>
            <IconButton
              label="Symmetric node (C1)"
              active={activeAnchor?.mode === 'symmetric'}
              disabled={!selectedNode}
              onClick={() => handleSetMode('symmetric')}
            >
              <Diamond size={14} strokeWidth={1.75} />
            </IconButton>
            <IconButton
              label="Heal delete node (Del)"
              disabled={!selectedNode}
              onClick={() => handleDeleteNode(false)}
            >
              <Trash2 size={15} strokeWidth={1.75} />
            </IconButton>
            <IconButton
              label="Break contour at node (Shift+Del)"
              disabled={!selectedNode}
              onClick={() => handleDeleteNode(true)}
            >
              <Scissors size={15} strokeWidth={1.75} />
            </IconButton>
            <Button
              size="sm"
              variant={simplifyOpen ? 'primary' : 'secondary'}
              icon={<Wand2 size={14} strokeWidth={1.75} />}
              onClick={() => setSimplifyOpen((v) => !v)}
            >
              Simplify
            </Button>
            <Button size="sm" variant="secondary" onClick={handleToggleClosed}>
              {activeSubpaths[selectedNode?.subIndex ?? 0]?.closed ? 'Open' : 'Close'}
            </Button>
          </>
        )}

        {selectedIds.length >= 2 && (
          <>
            <div className="mx-1 h-4 w-px bg-border" />
            <Button size="sm" variant="secondary" onClick={() => handleBooleanOp('unite')}>Unite</Button>
            <Button size="sm" variant="secondary" onClick={() => handleBooleanOp('subtract')}>Subtract</Button>
            <Button size="sm" variant="secondary" onClick={() => handleBooleanOp('intersect')}>Intersect</Button>
            <Button size="sm" variant="secondary" onClick={() => handleBooleanOp('exclude')}>Exclude</Button>
          </>
        )}

        <div className="ml-auto flex items-center gap-1">
          <Button
            size="sm"
            variant={exportOpen ? 'primary' : 'secondary'}
            icon={<SlidersHorizontal size={14} strokeWidth={1.75} />}
            onClick={() => setExportOpen((v) => !v)}
          >
            SVG Options
          </Button>
          <div className="mx-1 h-4 w-px bg-border" />
          <IconButton label="Zoom out" onClick={() => setZoom(zoom / 1.25)}>
            <Minus size={15} strokeWidth={1.75} />
          </IconButton>
          <span className="w-11 text-center text-caption text-muted vs-numeric">{Math.round(zoom * 100)}%</span>
          <IconButton label="Zoom in" onClick={() => setZoom(zoom * 1.25)}>
            <Plus size={15} strokeWidth={1.75} />
          </IconButton>
          <IconButton label="Fit to canvas" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}>
            <Scan size={15} strokeWidth={1.75} />
          </IconButton>
          <IconButton label="Pan" active={panMode} onClick={() => setPanMode((v) => !v)}>
            <Hand size={15} strokeWidth={1.75} />
          </IconButton>
          <IconButton label="Transparency checkerboard" active={showCheckerboard} onClick={toggleCheckerboard}>
            <Grid2X2 size={15} strokeWidth={1.75} />
          </IconButton>
          <IconButton label="Reset viewport" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}>
            <RotateCcw size={15} strokeWidth={1.75} />
          </IconButton>
        </div>
      </div>

      {/* SVG Serialization & Export Options Bar */}
      {exportOpen && (
        <div className="flex flex-wrap items-center gap-3 border-b border-border bg-surface px-3 py-2 text-dense">
          <span className="font-medium text-ink">SVG Export Options</span>
          <label className="flex items-center gap-2 text-caption text-muted">
            Decimals ({exportDecimals})
            <input
              type="range"
              min={0}
              max={6}
              step={1}
              value={exportDecimals}
              onChange={(e) => setExportDecimals(Number(e.target.value))}
            />
          </label>
          <label className="flex items-center gap-1.5 text-caption text-ink">
            <input
              type="checkbox"
              checked={exportResponsive}
              onChange={(e) => setExportResponsive(e.target.checked)}
            />
            Responsive (strip width/height)
          </label>
          <label className="flex items-center gap-1.5 text-caption text-ink">
            <input
              type="checkbox"
              checked={exportStripMeta}
              onChange={(e) => setExportStripMeta(e.target.checked)}
            />
            Clean metadata
          </label>
          <div className="ml-auto flex items-center gap-2">
            <Button size="sm" variant="secondary" icon={<Copy size={14} />} onClick={() => void handleCopyCleanSvg()}>
              Copy Clean SVG
            </Button>
            <Button size="sm" variant="primary" icon={<Download size={14} />} onClick={() => void handleDownloadCleanSvg()}>
              Download Clean SVG
            </Button>
          </div>
        </div>
      )}

      {/* Simplify Path Bar */}
      {simplifyOpen && isPathSelected && simplifyPreview && (
        <div className="flex flex-wrap items-center gap-3 border-b border-border bg-surface px-3 py-2 text-dense">
          <span className="flex items-center gap-1 font-medium text-ink">
            <Sparkles size={14} className="text-accent" /> Simplify Path
          </span>
          <label className="flex items-center gap-2 text-caption text-muted">
            Tolerance ({simplifyTolerance.toFixed(1)}px)
            <input
              type="range"
              min={0.2}
              max={10}
              step={0.2}
              value={simplifyTolerance}
              onChange={(e) => setSimplifyTolerance(Number(e.target.value))}
            />
          </label>
          <label className="flex items-center gap-2 text-caption text-muted">
            Corner angle ({simplifyAngle}°)
            <input
              type="range"
              min={60}
              max={175}
              step={5}
              value={simplifyAngle}
              onChange={(e) => setSimplifyAngle(Number(e.target.value))}
            />
          </label>
          <span className="vs-mono text-caption text-ink">
            Nodes: {simplifyPreview.before} → {simplifyPreview.after}
          </span>
          <div className="ml-auto flex items-center gap-2">
            <Button size="sm" variant="primary" onClick={handleApplySimplify}>
              Apply
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setSimplifyOpen(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {/* Interactive Vector Canvas */}
      <div
        className={`relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-canvas ${
          showCheckerboard ? 'vs-checker' : ''
        } ${panMode ? 'cursor-grab active:cursor-grabbing' : tool === 'add-node' ? 'cursor-crosshair' : 'cursor-default'}`}
      >
        <div
          className="flex h-full w-full items-center justify-center"
          style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`, transformOrigin: 'center' }}
        >
          <svg
            ref={svgRef}
            id="vs-edit-canvas"
            viewBox={`${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`}
            className="max-h-[88%] max-w-[88%] select-none shadow-e1"
            onPointerDown={handleCanvasPointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onDoubleClick={handleCanvasDoubleClick}
          >
            {/* Rendered Document Content */}
            <g
              id="vs-edit-root"
              dangerouslySetInnerHTML={{ __html: innerHtml }}
            />

            {/* Live drag preview indicator for shape translation */}
            {drag?.kind === 'shape' && (
              <g pointerEvents="none">
                <line
                  x1={drag.startSvg.x}
                  y1={drag.startSvg.y}
                  x2={drag.startSvg.x + drag.delta.x}
                  y2={drag.startSvg.y + drag.delta.y}
                  stroke="#3b82f6"
                  strokeWidth={handleRadius * 0.35}
                  strokeDasharray={`${handleRadius} ${handleRadius}`}
                />
              </g>
            )}

            {/* Node & Bézier Handle Overlay */}
            {(tool === 'node' || tool === 'add-node' || tool === 'delete-node') &&
              isPathSelected &&
              activeSubpaths.map((sub, subIdx) => (
                <g key={sub.id} data-testid={`subpath-overlay-${subIdx}`}>
                  <path
                    d={serializeSvgPath([sub])}
                    fill="none"
                    stroke="#3b82f6"
                    strokeWidth={handleRadius * 0.45}
                    pointerEvents="none"
                  />
                  {sub.nodes.map((node, nodeIdx) => {
                    const isSelected =
                      selectedNode?.subIndex === subIdx && selectedNode?.nodeIndex === nodeIdx;
                    return (
                      <g key={node.id}>
                        {node.inHandle && (
                          <>
                            <line
                              x1={node.x}
                              y1={node.y}
                              x2={node.inHandle.x}
                              y2={node.inHandle.y}
                              stroke="#60a5fa"
                              strokeWidth={handleRadius * 0.3}
                            />
                            <circle
                              cx={node.inHandle.x}
                              cy={node.inHandle.y}
                              r={handleRadius * 0.85}
                              fill="#ffffff"
                              stroke="#2563eb"
                              strokeWidth={handleRadius * 0.35}
                              className="cursor-pointer"
                              onPointerDown={(e) => {
                                e.stopPropagation();
                                setSelectedNode({ subIndex: subIdx, nodeIndex: nodeIdx });
                                setDrag({
                                  kind: 'handle',
                                  subIndex: subIdx,
                                  nodeIndex: nodeIdx,
                                  which: 'in',
                                  startSvg: clientToSvg(e.clientX, e.clientY),
                                });
                                svgRef.current?.setPointerCapture?.(e.pointerId);
                              }}
                            />
                          </>
                        )}
                        {node.outHandle && (
                          <>
                            <line
                              x1={node.x}
                              y1={node.y}
                              x2={node.outHandle.x}
                              y2={node.outHandle.y}
                              stroke="#60a5fa"
                              strokeWidth={handleRadius * 0.3}
                            />
                            <circle
                              cx={node.outHandle.x}
                              cy={node.outHandle.y}
                              r={handleRadius * 0.85}
                              fill="#ffffff"
                              stroke="#2563eb"
                              strokeWidth={handleRadius * 0.35}
                              className="cursor-pointer"
                              onPointerDown={(e) => {
                                e.stopPropagation();
                                setSelectedNode({ subIndex: subIdx, nodeIndex: nodeIdx });
                                setDrag({
                                  kind: 'handle',
                                  subIndex: subIdx,
                                  nodeIndex: nodeIdx,
                                  which: 'out',
                                  startSvg: clientToSvg(e.clientX, e.clientY),
                                });
                                svgRef.current?.setPointerCapture?.(e.pointerId);
                              }}
                            />
                          </>
                        )}
                        {node.mode === 'corner' ? (
                          <rect
                            x={node.x - handleRadius}
                            y={node.y - handleRadius}
                            width={handleRadius * 2}
                            height={handleRadius * 2}
                            fill={isSelected ? '#2563eb' : '#ffffff'}
                            stroke="#1d4ed8"
                            strokeWidth={handleRadius * 0.4}
                            className="cursor-move"
                            onPointerDown={(e) => {
                              e.stopPropagation();
                              if (tool === 'delete-node') {
                                const nextSub = e.shiftKey
                                  ? deleteNodeAndBreak(sub, nodeIdx)
                                  : deleteNodeAndHeal(sub, nodeIdx);
                                commitSubpaths(activeSubpaths.map((s, idx) => (idx === subIdx ? nextSub : s)));
                                setSelectedNode(null);
                                return;
                              }
                              setSelectedNode({ subIndex: subIdx, nodeIndex: nodeIdx });
                              setDrag({
                                kind: 'anchor',
                                subIndex: subIdx,
                                nodeIndex: nodeIdx,
                                startSvg: clientToSvg(e.clientX, e.clientY),
                                origin: { x: node.x, y: node.y },
                              });
                              svgRef.current?.setPointerCapture?.(e.pointerId);
                            }}
                          />
                        ) : (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={handleRadius}
                            fill={isSelected ? '#2563eb' : '#ffffff'}
                            stroke="#1d4ed8"
                            strokeWidth={handleRadius * 0.4}
                            className="cursor-move"
                            onPointerDown={(e) => {
                              e.stopPropagation();
                              if (tool === 'delete-node') {
                                const nextSub = e.shiftKey
                                  ? deleteNodeAndBreak(sub, nodeIdx)
                                  : deleteNodeAndHeal(sub, nodeIdx);
                                commitSubpaths(activeSubpaths.map((s, idx) => (idx === subIdx ? nextSub : s)));
                                setSelectedNode(null);
                                return;
                              }
                              setSelectedNode({ subIndex: subIdx, nodeIndex: nodeIdx });
                              setDrag({
                                kind: 'anchor',
                                subIndex: subIdx,
                                nodeIndex: nodeIdx,
                                startSvg: clientToSvg(e.clientX, e.clientY),
                                origin: { x: node.x, y: node.y },
                              });
                              svgRef.current?.setPointerCapture?.(e.pointerId);
                            }}
                          />
                        )}
                      </g>
                    );
                  })}
                </g>
              ))}
          </svg>
        </div>
      </div>

      {/* Bottom Inspector Strip: Document Palette + Numeric Node Precision + Paint Order */}
      <div className="flex flex-wrap items-center gap-3 border-t border-border bg-panel px-3 py-2 text-caption">
        <div className="flex items-center gap-1.5">
          <PaintBucket size={14} className="text-muted" />
          <span className="font-medium text-muted">Document colors:</span>
          {documentColors.length === 0 && <span className="text-muted">None</span>}
          {documentColors.slice(0, 12).map((entry) => (
            <button
              key={entry.color}
              type="button"
              title={`Remap ${entry.color} (${entry.count} uses)`}
              onClick={() => {
                setRemapTarget(entry.color);
                setRemapValue(normalizeHex(entry.color));
              }}
              className={`flex h-6 items-center gap-1 rounded-sm border px-1.5 ${
                remapTarget === entry.color ? 'border-accent bg-surface' : 'border-border bg-canvas hover:bg-surface'
              }`}
            >
              <span
                className="h-3.5 w-3.5 rounded-xs border border-border"
                style={{ backgroundColor: entry.color }}
              />
              <span className="vs-numeric text-micro text-muted">{entry.count}</span>
            </button>
          ))}
        </div>

        {remapTarget && (
          <div className="flex items-center gap-1.5 rounded-sm border border-border bg-surface px-2 py-0.5">
            <span className="vs-mono text-micro text-muted">{remapTarget} →</span>
            <input
              type="color"
              aria-label="Replacement color"
              value={remapValue}
              onChange={(e) => setRemapValue(e.target.value)}
              className="h-5 w-6 cursor-pointer bg-transparent"
            />
            <Button size="sm" variant="primary" onClick={handleRemapColor}>
              Replace all
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setRemapTarget(null)}>
              Cancel
            </Button>
          </div>
        )}

        {selectedLayer && (
          <div className="flex items-center gap-2 border-l border-border pl-3">
            <span className="vs-mono text-micro text-ink">{selectedLayer.name}</span>
            <label className="flex items-center gap-1 text-micro text-muted">
              Paint order
              <select
                aria-label="Paint order"
                value={selectedLayer.attributes['paint-order'] ?? 'normal'}
                onChange={(e) =>
                  applyEdit(
                    (svg) =>
                      setAttributes(svg, selectedLayer.id, {
                        'paint-order': e.target.value === 'normal' ? '' : e.target.value,
                      }),
                    selectedLayer.id,
                  )
                }
                className="h-6 rounded-sm border border-border bg-surface px-1 text-micro text-ink"
              >
                <option value="normal">Fill then stroke</option>
                <option value="stroke fill">Stroke behind fill</option>
              </select>
            </label>
          </div>
        )}

        {activeAnchor && (
          <div className="ml-auto flex items-center gap-2 border-l border-border pl-3">
            <span className="text-micro font-medium text-muted">Node ({activeAnchor.mode}):</span>
            <label className="flex items-center gap-1 text-micro text-muted">
              X
              <input
                type="number"
                step="0.5"
                aria-label="Node X"
                value={Math.round(activeAnchor.x * 100) / 100}
                onChange={(e) => handleNumericAnchor('x', e.target.value)}
                className="h-6 w-16 rounded-sm border border-border bg-surface px-1.5 vs-numeric text-ink"
              />
            </label>
            <label className="flex items-center gap-1 text-micro text-muted">
              Y
              <input
                type="number"
                step="0.5"
                aria-label="Node Y"
                value={Math.round(activeAnchor.y * 100) / 100}
                onChange={(e) => handleNumericAnchor('y', e.target.value)}
                className="h-6 w-16 rounded-sm border border-border bg-surface px-1.5 vs-numeric text-ink"
              />
            </label>
          </div>
        )}
      </div>
    </div>
  );
}
