import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { CodePane } from '../components/CodePane';
import { LeftSidebar } from '../components/LeftSidebar';
import { SettingsDialog } from '../components/SettingsDialog';
import { EmptyState } from '../components/ui';
import { useStudio } from '../store/useStudio';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  useStudio.setState({ providers: [], generation: null });
});

describe('graphic design audit fixes', () => {
  it('promotes empty-state titles to the h3 tier', () => {
    render(<EmptyState icon={null} title="Nothing to preview yet" body="Upload an image." />);
    const heading = screen.getByRole('heading', { name: 'Nothing to preview yet' });
    expect(heading.className).toContain('text-h3');
  });

  it('shows a neutral empty state instead of an XML warning', () => {
    render(<CodePane />);
    expect(screen.getByText('No document')).toBeTruthy();
    expect(screen.queryByText('incomplete XML')).toBeNull();
  });

  it('wraps the settings action row so the primary CTA stays readable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => [],
    })));

    render(<SettingsDialog open onClose={() => undefined} />);
    const add = await waitFor(() => screen.getByRole('button', { name: 'Add provider' }));
    const row = add.parentElement;
    expect(row?.className).toContain('flex-wrap');
  });

  it('lets the generation mode labels wrap instead of colliding', () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => [],
    })));

    render(<LeftSidebar onFile={() => undefined} onVectorize={() => undefined} onStop={() => undefined} onResume={() => undefined} />);

    const illustration = screen.getByRole('button', { name: 'Illustration' });
    // Five segments in one row shrink each cell below the width of "Illustration",
    // so the labels overlapped. The group wraps to three columns instead.
    const group = illustration.parentElement;
    expect(group?.className).toContain('grid-cols-3');
    expect(group?.className).not.toContain('grid-cols-5');
    expect(illustration.className).toContain('truncate');
    expect(illustration.getAttribute('title')).toBe('Illustration');
  });
});
