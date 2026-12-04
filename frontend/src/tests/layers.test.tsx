import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { RightSidebar } from '../components/RightSidebar';
import { useStudio } from '../store/useStudio';
import type { LayerNode, SceneTree } from '../types';

const SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g id="bg"><rect id="a" fill="#ff0000"/><rect id="b" fill="#00ff00"/></g></svg>';

function node(id: string, visible = true, children: LayerNode[] = []): LayerNode {
  return {
    id,
    name: id,
    tag: id === 'bg' || id.startsWith('g') ? 'g' : 'rect',
    attributes: {},
    text: '',
    visible,
    locked: false,
    children,
  };
}

function scene(visible = true): SceneTree {
  return {
    tree: node('svg', visible, [node('bg', visible, [node('a', visible), node('b', visible)])]),
    stats: { elements: 4 },
  };
}

function json(body: unknown) {
  return { ok: true, status: 200, json: async () => body } as Response;
}

function dataTransfer() {
  const values: Record<string, string> = {};
  return {
    effectAllowed: '',
    dropEffect: '',
    setData: (type: string, value: string) => {
      values[type] = value;
    },
    getData: (type: string) => values[type] ?? '',
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  useStudio.setState({ layers: null, finalSvg: '', previewSvg: '', selectedLayerId: null, certificate: null });
});

describe('layer tree editing', () => {
  it('rebuilds the tree after hide/show so the eye toggles back', async () => {
    const bodies: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/svg/layers')) {
        const body = JSON.parse(String(init?.body)) as { svg: string };
        bodies.push(body.svg);
        return json(scene(!body.svg.includes('display="none"')));
      }
      return json([]);
    }));

    useStudio.setState({ finalSvg: SVG, previewSvg: '', layers: scene(), selectedLayerId: null });
    render(<RightSidebar />);

    fireEvent.click(screen.getAllByLabelText('Hide layer')[1]);
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toContain('display="none"');
    expect((await screen.findAllByLabelText('Show layer')).length).toBeGreaterThan(0);

    fireEvent.click(screen.getAllByLabelText('Show layer')[1]);
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).not.toContain('display="none"');
    expect(screen.getAllByLabelText('Hide layer').length).toBeGreaterThan(0);
  });

  it('reorders sibling layers by dragging a row', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) =>
      String(input).endsWith('/svg/layers') ? json(scene()) : json([]),
    ));

    useStudio.setState({ finalSvg: SVG, previewSvg: '', layers: scene(), selectedLayerId: null });
    render(<RightSidebar />);

    const rows = screen.getAllByTitle('Drag to reorder or drop onto a group');
    const source = rows[2]; // b (0=bg, 1=a, 2=b)
    const target = rows[1]; // a
    vi.spyOn(target, 'getBoundingClientRect').mockReturnValue({ top: 0, height: 20 } as DOMRect);
    const transfer = dataTransfer();

    fireEvent.dragStart(source, { dataTransfer: transfer });
    fireEvent.dragOver(target, { clientY: 5, dataTransfer: transfer });
    fireEvent.drop(target, { clientY: 5, dataTransfer: transfer });

    await waitFor(() => {
      const svg = useStudio.getState().finalSvg;
      expect(svg.indexOf('id="b"')).toBeLessThan(svg.indexOf('id="a"'));
    });
    expect(useStudio.getState().layers).not.toBeNull();
  });

  it('moves a layer into another group or root when dropped onto a container', async () => {
    const multiGroupSvg =
      '<svg xmlns="http://www.w3.org/2000/svg" id="root" viewBox="0 0 10 10"><g id="g1"><rect id="a" fill="#f00"/></g><g id="g2"><rect id="b" fill="#0f0"/></g></svg>';
    const multiScene: SceneTree = {
      tree: {
        ...node('root', true, [
          node('g1', true, [node('a', true)]),
          node('g2', true, [node('b', true)]),
        ]),
        tag: 'svg',
      },
      stats: { elements: 5 },
    };
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) =>
      String(input).endsWith('/svg/layers') ? json(multiScene) : json([]),
    ));

    useStudio.setState({ finalSvg: multiGroupSvg, previewSvg: '', layers: multiScene, selectedLayerId: null });
    render(<RightSidebar />);

    const rows = screen.getAllByTitle('Drag to reorder or drop onto a group');
    const source = rows[3]; // b inside g2
    const target = rows[0]; // g1
    vi.spyOn(target, 'getBoundingClientRect').mockReturnValue({ top: 0, height: 20 } as DOMRect);
    const transfer = dataTransfer();

    fireEvent.dragStart(source, { dataTransfer: transfer });
    // Drop in middle of g1 (height 20 -> clientY 10 -> inside)
    fireEvent(
      target,
      Object.assign(new Event('dragover', { bubbles: true, cancelable: true }), { clientY: 10, dataTransfer: transfer }),
    );
    fireEvent(
      target,
      Object.assign(new Event('drop', { bubbles: true, cancelable: true }), { clientY: 10, dataTransfer: transfer }),
    );

    await waitFor(() => {
      const svg = useStudio.getState().finalSvg;
      expect(svg).toMatch(/<g id="g1">.*id="b".*<\/g>/);
    });
  });
});
