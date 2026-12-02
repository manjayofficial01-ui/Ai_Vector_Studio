# Vector Studio — Design system

## Typography (Font Pairing Engine result)
- **Selected system: 2 families, max.** Inter = UI/body/display. JetBrains Mono = code/source only.
- Justification for the second family: SVG source and token streams require fixed-width glyph columns; no single family can serve both UI and aligned code.
- Six dimensions: lineage = modern neo-grotesque + modern mono (aligned era); trending vs timeless = both timeless workhorses; personality = crisp neutral tool; hierarchy = weight/size driven; contrast with kinship = classification contrast (sans vs mono) with compatible x-heights; real-content tested at 1280px desktop and 375px mobile in the app shell.
- Anti-pattern check: no third family, no near-identical pair, no double-loud pair, no extreme weight imbalance. Weights used: 400, 500, 600, 700 for Inter; 400, 500 for JetBrains Mono.
- Scale (px): 11 (micro), 12 (caption), 13 (dense UI), 14 (body UI), 16 (body), 20 (h3), 24 (h2), 30 (h1). Body leading 1.5; headings 1.2. ALL-CAPS tracking +0.06em.

## Color (Color Harmony Engine result)
- **Anchor:** `oklch(0.78 0.14 168)` (teal, matching the requested accent intent). Harmony model: **Shades / monochromatic** with one accent hue rotated via analogous +30° only for a secondary highlight.
- Tinted neutrals: hue 168, chroma 0.006–0.014, no pure black and no pure white text on dark surfaces.
- 11-step ramp for primary, accent, and neutral; semantic hues: success 148°, warning 78°, danger 26°, info 250°, matched to primary L/C.
- 60–30–10: 60% tinted neutral surfaces, 30% structural borders/panels, 10% accent fills/indicators.
- Tokens only in components; no raw hex in component files.
- WCAG: body ≥ 4.5:1, large text/UI ≥ 3:1. Verified pairs recorded in the audit report.

## Spacing / radius / elevation / motion
- Spacing grid (px): 2, 4, 8, 12, 16, 24, 32, 48, 64. No off-scale values.
- Radius (px): 2, 4, 8, 12, 9999. Nested radius = outer − padding.
- Border: 1px hairlines. Elevation: e1 `0 1px 2px rgba(tint,.08)`, e2 `0 4px 8px rgba(tint,.10)`, e3 `0 8px 24px rgba(tint,.12)`; tinted, not pure black.
- Motion: 120ms fast, 200ms base, 320ms slow; ease-out entering, ease-in leaving; `prefers-reduced-motion` disables non-essential motion.
- Icon sizes: 16 / 20 / 24 on a 24px grid, stroke 1.75, one family (Lucide).
- Touch targets: ≥ 44px on compact layouts.
