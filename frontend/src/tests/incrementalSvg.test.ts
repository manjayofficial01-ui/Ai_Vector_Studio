import { describe, expect, it } from 'vitest';
import { buildPreviewSvg, tokenizePartial } from '../engines/incrementalSvg';

describe('incremental SVG tokenizer', () => {
  it('handles tags split across chunks', () => {
    const partial = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect x="1"';
    const tokens = tokenizePartial(partial);
    expect(tokens[tokens.length - 1].complete).toBe(false);
    const preview = buildPreviewSvg(partial);
    expect(preview.complete).toBe(false);
    // The incomplete rect is deferred, and no unsafe markup is emitted.
    expect(preview.svg).not.toContain('rect');
  });

  it('renders complete elements and closes open groups temporarily', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g id="group"><rect width="10" height="10"';
    const preview = buildPreviewSvg(source);
    expect(preview.svg).toContain('group');
    expect(preview.elementCount).toBeGreaterThan(0);
  });

  it('does not mutate the canonical source', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><g>';
    const before = source;
    buildPreviewSvg(source);
    expect(source).toBe(before);
  });

  it('removes scripts, event handlers and external references', () => {
    const source =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onclick="bad()">' +
      '<script>alert(1)</script><image href="https://evil.example/x.png"/>' +
      '<rect width="10" height="10" fill="#fff"/></svg>';
    const preview = buildPreviewSvg(source);
    expect(preview.svg).not.toContain('script');
    expect(preview.svg).not.toContain('onclick');
    expect(preview.svg).not.toContain('evil.example');
    expect(preview.svg).toContain('rect');
  });

  it('removes external url() targets from presentation attributes', () => {
    const source =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">' +
      '<defs><linearGradient id="g"><stop offset="0" stop-color="#fff"/></linearGradient></defs>' +
      '<rect width="10" height="10" fill="url(https://evil.example/x.png)" filter="url(#)"/>' +
      '<circle cx="5" cy="5" r="2" fill="url(#g)" style="fill:url(#g)"/></svg>';
    const preview = buildPreviewSvg(source);
    expect(preview.svg).not.toContain('evil.example');
    expect(preview.svg).not.toContain('url(#)');
    expect(preview.svg).toContain('url(#g)');
  });

  it('handles quoted attributes containing greater-than', () => {
    const source = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><text title="a > b">Hi</text></svg>';
    const preview = buildPreviewSvg(source);
    expect(preview.complete).toBe(true);
    expect(preview.svg).toContain('Hi');
  });
});
