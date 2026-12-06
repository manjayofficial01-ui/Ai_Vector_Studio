import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { EditPane } from '../components/EditPane';
import { useStudio } from '../store/useStudio';

const SAMPLE_SVG = `<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
  <path id="p1" d="M 10 10 L 90 10 L 90 90 L 10 90 Z" fill="#ff0000" stroke="#111111" />
</svg>`;

afterEach(() => {
  cleanup();
  useStudio.getState().resetGeneration();
});

describe('EditPane interactive vector editor', () => {
  it('shows an empty state when no vector document is loaded', () => {
    render(<EditPane />);
    expect(screen.getByText(/no vector document to edit/i)).toBeTruthy();
  });

  it('renders document palette, allows bulk color remap, and switches to node edit mode', () => {
    useStudio.getState().applySvg(SAMPLE_SVG, 'p1');
    render(<EditPane />);

    // Document color swatches extracted
    const redSwatch = screen.getByTitle(/Remap #ff0000/i);
    fireEvent.click(redSwatch);
    const colorInput = screen.getByLabelText('Replacement color') as HTMLInputElement;
    fireEvent.change(colorInput, { target: { value: '#00ff00' } });
    fireEvent.click(screen.getByRole('button', { name: /replace all/i }));
    expect(useStudio.getState().finalSvg).toContain('#00ff00');

    // Switch to Node edit mode and open Simplify bar
    fireEvent.click(screen.getByLabelText(/edit bézier nodes/i));
    expect(screen.getByTestId('subpath-overlay-0')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /simplify/i }));
    expect(screen.getByText(/Nodes: 4 →/i)).toBeTruthy();
  });
});
