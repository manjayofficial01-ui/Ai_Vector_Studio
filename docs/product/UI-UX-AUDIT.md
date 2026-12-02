# UI/UX audit — Vector Studio (2026-12-02)

Read-only audit of the React + TypeScript + Tailwind frontend. No files were changed. Findings come from the real source, measured token values and WCAG ratios computed from the OKLCH tokens. Anything requiring a rendered viewport is labelled `UNVERIFIED`.

## 1. Summary

**Score: 53/100.** The product has a disciplined token layer, consistent icon stroke weight and thoughtful reduced-motion handling, but the current UI fails on primary-button contrast, mobile layout, focus visibility, type scale and component states. The light theme's primary CTA is the most serious defect: **2.47:1**, below even the 3:1 large-text threshold.

Findings: **4 P0, 11 P1, 7 P2, 4 P3**.

What is genuinely correct, briefly: neutrals are tinted with 0.004–0.016 chroma at hue 168; uppercase labels use +6% tracking; `:focus-visible`, selection, scrollbar and CodeMirror caret are tokenized; `prefers-reduced-motion` is handled; all 69 measured Lucide icons use `strokeWidth={1.75}`.

## 2. Scorecard

| # | Category | Score | Evidence |
|---|---|---:|---|
| 1 | Visual hierarchy | 5 | No H1; 11–14px dominant; flat squint test |
| 2 | Spacing and rhythm | 6 | 4/8 grid mostly, but 6px gaps and 28/36px control heights |
| 3 | Alignment and grid | 7 | Flex alignment sound; `8 + depth * 14` indent is off-grid |
| 4 | Shape, radius, edge details | 6 | Radius scale defined; 26 `rounded-sm` vs 12 `rounded-md` on peer controls |
| 5 | Typography | 4 | 14px body, 8 sizes, 4 weights, role overlap, no multi-viewport test |
| 6 | Color and contrast | 4 | 2.47:1 CTA, 1.43:1 borders, anchor outside range, raw colors |
| 7 | Balance, contrast, emphasis | 6 | One primary CTA in sidebar, but icon-heavy top bar competes |
| 8 | Gestalt principles | 7 | Panels and proximity are clear |
| 9 | Iconography and imagery | 5 | 12/13/14/15/22px icons; 24–32px hit targets |
| 10 | Components and states | 5 | No active state, no dialog focus management, immediate delete |
| 11 | Motion | 7 | 120ms token used, reduced-motion good; `animate-pulse` untokenized |
| 12 | UX and interaction | 6 | Clear flow and feedback; destructive action unconfirmed |
| 13 | Responsiveness | 3 | Top bar, tab strip and settings grid overflow at 320–375px |
| 14 | Accessibility | 4 | Focus ring removed on model select; dialogs not trapped; small text |
| 15 | Polish details | 5 | No favicon; pure-black overlay and shadows; 1.8 vs 1.75 stroke |

**Total: 80/150 → 53/100.**

## 3. Findings

### P0 — breaks usability or accessibility

**UI-001 P0 Color: primary button text fails WCAG in light theme**
Location: `frontend/src/styles/tokens.css:52-53`, `frontend/src/components/ui.tsx:7`
Found: `--accent-ink: oklch(0.995 0.002 168)` on `--accent: oklch(0.70 0.14 168)` = **2.47:1**.
Why: WCAG 1.4.3 requires 4.5:1 for normal text; 2.47 fails even the 3:1 large-text rule.
Fix: set light `--accent-ink: var(--neutral-950)` → **7.79:1**.
Before: `--accent-ink: oklch(0.995 0.002 168);`
After: `--accent-ink: var(--neutral-950);`

**UI-002 P0 Accessibility: model select has no visible focus ring**
Location: `frontend/src/components/TopBar.tsx:137`
Found: `className="... outline-none"` overrides the global `:focus-visible` rule in `index.css:43-46`.
Why: keyboard users cannot see focus on the only model picker.
Fix: remove `outline-none`; the global 2px `--focus-ring` with 2px offset then applies.
Before: `className="h-8 max-w-[220px] bg-transparent text-dense text-ink outline-none"`
After: `className="h-8 max-w-[220px] bg-transparent text-dense text-ink"`

**UI-003 P0 Responsiveness: top bar and tab strip overflow at 320–375px**
Location: `frontend/src/App.tsx:112`, `318-343`; `frontend/src/components/TopBar.tsx:112-204`
Found: estimated top-bar content width ≈878px (logo 130 + project 218 + model 250 + export 100 + four icon buttons 144 + padding 24). Tab strip ≈470px for four tabs plus Split and Layers. Neither has `overflow-x-auto` or a small-screen reduction.
Why: horizontal scroll and clipped primary actions on phones and narrow windows.
Fix: at `<md`, hide the project title and model label, show Export as an icon-only button, keep only Help + theme in the top bar; add `overflow-x-auto` to the tab strip and make Split icon-only below `sm`.
Before: `<header className="flex h-12 shrink-0 items-center gap-3 ...">`
After: `<header className="flex h-12 shrink-0 items-center gap-2 overflow-x-auto px-2 md:gap-3 md:px-3">` plus responsive children.

**UI-004 P0 Responsiveness: settings dialog keeps a 240px fixed column at 320px**
Location: `frontend/src/components/SettingsDialog.tsx:137`
Found: `grid-cols-[240px_1fr]` inside a `max-w-3xl` dialog with 16px padding; at 320px the form column is ~48px.
Why: the provider form is unusable on mobile.
Fix: `grid-cols-1 md:grid-cols-[240px_1fr]`; on small screens render the provider list as a horizontal chip row above the form.
Before: `<div className="grid min-h-0 flex-1 grid-cols-[240px_1fr] overflow-hidden">`
After: `<div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto md:grid-cols-[240px_1fr] md:overflow-hidden">`

### P1 — clearly looks amateur or blocks core use

**UI-005 P1 Color: control borders fail 3:1**
Location: `tokens.css:27-28`, `48`
Found: dark border on panel **1.23:1**; light border on surface **1.43:1**. Inputs rely on this border to communicate their boundary.
Fix: split semantic tokens. `--border-control-dark: oklch(0.53 0.014 168)` → **3.51:1**; `--border-control-light: oklch(0.62 0.008 168)` → **3.58:1**. Keep a weaker `--border-subtle` for dividers.

**UI-006 P1 Color: light warning text is 3.65:1**
Location: `tokens.css:55`
Found: `oklch(0.62 0.12 78)` on surface = **3.65:1**, below 4.5:1 for 11–12px warning copy.
Fix: `oklch(0.56 0.12 78)` → **4.67:1**.
Why it matters: warning text is used at `text-micro` in `LeftSidebar.tsx:331,337,361` and `App.tsx:207`.

**UI-007 P1 Typography: body text is 14px**
Location: `index.css:29`
Found: `font-size: 14px` for `body`.
Why: the skill requires at least 16px for web body copy.
Fix: `body { font-size: 16px; }`; keep 14px only for dense UI labels via `text-dense`.

**UI-008 P1 Typography: eight sizes and four weights**
Location: `tailwind.config.js:23-32`, `index.css:1-4`
Found: sizes 11/12/13/14/16/20/24/30; 11→12 = 1.09 and 12→13 = 1.08, below the 1.125 minimum step. Weights 400/500/600/700 imported; 700 is unused.
Fix: reduce to 12/14/16/20/24/32 and weights 400/500/700. Map 11→12, 13→14, 30→32, 600→700.

**UI-009 P1 Color: anchor and ramps do not follow the harmony contract**
Location: `tokens.css:2-3, 7-23`
Found: declared anchor `oklch(0.78 0.14 168)` has L 0.78, outside the required 0.52–0.65. Primary has 6 steps (300,400,500,600,700,900), not 11; neutral skips 300/500/950.
Fix: adopt anchor `oklch(0.60 0.16 168)`, keep hue 168 for all steps, and generate the full 50–950 ramp in §5.

**UI-010 P1 Typography: Inter and JetBrains Mono have overlapping roles**
Location: `index.css:115-118`, `StatusBar.tsx:33-38`, `RightSidebar.tsx:84`, `ComparePane.tsx:139`
Found: `.vs-mono` is used both for code and for ordinary UI numbers (elapsed, bytes, ΔE, metrics). Inter already owns UI.
Why: two families compete for the same role; the pair becomes accidental rather than deliberate.
Fix: restrict JetBrains Mono to `CodePane` and `ReplayPane` `<pre>`. Replace `.vs-mono` on UI numbers with `font-variant-numeric: tabular-nums` on Inter.

**UI-011 P1 Color: raw colors hardcoded in components**
Location: `TopBar.tsx:94` (`background: '#ffffff'`), `RightSidebar.tsx:248,256` (`#34d6b3`, `#0b0d10`), `tailwind.config.js:41-43` (`rgba(0,0,0,…)`), `App.tsx:48`/`SettingsDialog.tsx:130` (`bg-black/50`).
Why: colors bypass the semantic token layer; pure black also violates the tinted-neutral rule.
Fix: expose a JS token map with hex equivalents of the same OKLCH values for `<input type="color">`; replace overlays with `bg-[var(--neutral-950)/50]`; change shadows to `oklch(0.155 0.010 168 / 0.08|0.10|0.12)`.

**UI-012 P1 Icons: touch targets are 24–32px**
Location: `ui.tsx:49` (`h-8 w-8`), `RightSidebar.tsx:57-63` (`h-6 w-6`)
Found: 32px and 24px hit areas; minimum is 44×44.
Fix: `IconButton` default `h-11 w-11`; in dense layer rows keep the 24px visual but add `after:absolute after:inset-[-10px]` hit-area expansion, or increase row height to 44px on touch devices.

**UI-013 P1 Accessibility: dialogs have no focus management**
Location: `SettingsDialog.tsx:130-135`, `App.tsx:48-52`
Found: `role="dialog" aria-modal="true"` is present, but neither dialog sets initial focus, traps Tab, nor restores focus to the trigger on close.
Fix: focus the close button on open; intercept Tab at first/last focusable; store `document.activeElement` and restore it in cleanup.

**UI-014 P1 UX: provider deletion is immediate and unrecoverable**
Location: `SettingsDialog.tsx:230-241`
Found: clicking the trash icon calls `api.deleteProvider` with no confirmation.
Fix: two-step inline confirm — first click changes the button label to "Confirm delete" and sets a 5-second timer; second click deletes. Preserve Escape to cancel.

**UI-015 P1 Hierarchy: no page-level heading and flat visual order**
Location: `TopBar.tsx:118` (13px semibold brand), `SettingsDialog.tsx:133` (13px dialog title), `ui.tsx:70` (11px panel titles)
Found: the largest text in the shell is 16px; brand and dialog titles are 13px. Squint test has no focal point.
Fix: brand 16px/500 with `-0.02em` tracking; dialog title 20px/500; panel titles 12px/500 uppercase with `0.08em` tracking; retain 14px for the primary CTA.

### P2 — noticeable to trained eyes

**UI-016 P2 Spacing: off-grid values**
Location: `ui.tsx:14` (`gap-1.5` = 6px), `App.tsx:318,325` (`h-9` = 36px), `LeftSidebar.tsx:168,259` (`h-7` = 28px)
Found: 6px gaps and 28/36px control heights are outside the 8pt control scale.
Fix: 6px→8px (`gap-2`), 28px→32px (`h-8`), 36px→40px (`h-10`). Button heights become 32/40/48 only.

**UI-017 P2 Icons: sizes are off the 16/20/24 grid**
Location: across all components; measured sizes 12(6), 13(8), 14(15), 15(26), 16(10), 20(1), 22(3)
Fix: 12/13/14→16, 15→16, 22→24. Keep icon stroke at 1.75 everywhere.

**UI-018 P2 Export menu lacks keyboard menu behavior**
Location: `TopBar.tsx:154-181`
Found: `role="menu"` is applied, but there is no Escape handling, arrow-key navigation, or initial focus; the menu closes only on mouse leave.
Fix: on open focus the first `[role=menuitem]`; handle ArrowUp/ArrowDown/Home/End/Escape; close on outside click.

**UI-019 P2 Tab strip lacks tab semantics**
Location: `App.tsx:320-331`
Found: four visual tabs are plain buttons with no `role="tab"`, `aria-selected`, or associated tabpanel.
Fix: wrap in `role="tablist"`, set `role="tab" aria-selected={tab===value}` and give the content region `role="tabpanel"`.

**UI-020 P2 Notification dismiss uses browser-default button styling**
Location: `App.tsx:382`
Found: `<button ...>` has no size, radius, border, hover or focus styling; the icon is 13px.
Fix: replace with `<IconButton label="Dismiss" className="h-6 w-6"><X size={16} strokeWidth={1.75}/></IconButton>` and give IconButton a 44px hit area per UI-012.

**UI-021 P2 Buttons have no active/pressed state**
Location: `ui.tsx:24-34`
Found: hover and disabled exist; `:active` does not.
Fix: add `active:translate-y-px active:brightness-95` to the base button and `active:bg-accent-hover` to the primary variant.

**UI-022 P2 Mobile drawers have no scrim or outside-click close**
Location: `App.tsx:311-315`, `359-363`
Found: left/right panels are `fixed` drawers without an overlay; tapping the canvas does not dismiss them.
Fix: add a `fixed inset-0 z-30 bg-[var(--neutral-950)/50]` scrim when either drawer is open and close on scrim click.

### P3 — invisible to most, still wrong

**UI-023 P3 Favicon missing**
Location: `index.html:1-14`
Found: no `<link rel="icon">`; browsers request `/favicon.ico` and get the default.
Fix: add `<link rel="icon" type="image/svg+xml" href="/icon.svg">` and reuse the logo mark from `TopBar.tsx:114-117`.

**UI-024 P3 Logo stroke is 1.8, icons are 1.75**
Location: `TopBar.tsx:116`
Fix: `strokeWidth="1.75"`.

**UI-025 P3 `animate-pulse` is untokenized**
Location: `ui.tsx:121`
Found: Tailwind's default 2s pulse is outside the 120/200/320ms motion scale.
Fix: define `animation: { pulse: 'vsPulse 1.2s var(--ease-out) infinite' }` or use a static busy dot plus a 120ms opacity transition.

**UI-026 P3 Light panel/surface values are ad hoc**
Location: `tokens.css:46-49`
Found: `0.965 0.005`, `0.995 0.003`, `0.875 0.008` are not on the declared ramp.
Fix: replace with ramp steps from §5: panel→`--neutral-100`, surface→`--neutral-50`, border→`--border-control-light`.

## 4. Typography system proposal

**Selected system:** 2 families maximum, roles separated.

| Family | Role | Weights | Rationale |
|---|---|---|---|
| Inter | All UI, headings, body, numeric tables with `tabular-nums` | 400, 500, 700 | Neo-grotesque workhorse; high x-height; neutral, local-first product tone |
| JetBrains Mono | Code editor and replay `<pre>` only | 400, 500 | Monospaced alignment is functionally required for SVG source |

**Six-dimension check**

1. **Importance/role:** currently **fail** (UI-010); after restricting Mono to code, pass.
2. **History/lineage:** pass — both are modern neutral tooling families.
3. **Trending vs timeless:** pass — neither is a short-lived display face.
4. **Aesthetics/brand:** pass — crisp neutrality fits a developer-facing reconstruction studio.
5. **Hierarchy:** currently **fail** (UI-008, UI-015); after the 6-step scale and weight mapping, pass.
6. **Contrast with kinship:** pass deliberately by classification (sans vs mono), not by two near-identical sans faces.

**Anti-pattern check:** no third family; no near-identical pair; no double loud/script pairing; no extreme weight imbalance. **Real-content validation at 320/375 and ≥1024px is `UNVERIFIED`** — no rendered viewport was available in this audit. This is logged as UI-010/UI-015 rather than claimed as passing.

## 5. Design token proposal

### Color harmony engine result

Declared anchor: `oklch(0.78 0.14 168)`, "monochromatic/shades with one analogous highlight", tinted neutrals at hue 168 — the model is declared and the neon tint is good, but the anchor lightness is wrong (UI-009).

**Proposed anchor:** `oklch(0.60 0.16 168)` — L 0.60 inside 0.52–0.65, C 0.16 inside 0.12–0.22, hue 168 retained.

| Step | Primary (H168) | Neutral (H168, C 0.004–0.016) |
|---|---|---|
| 50 | `oklch(0.97 0.02 168)` | `oklch(0.98 0.004 168)` |
| 100 | `oklch(0.94 0.04 168)` | `oklch(0.95 0.005 168)` |
| 200 | `oklch(0.86 0.07 168)` | `oklch(0.88 0.007 168)` |
| 300 | `oklch(0.78 0.10 168)` | `oklch(0.80 0.009 168)` |
| 400 | `oklch(0.70 0.13 168)` | `oklch(0.70 0.011 168)` |
| 500 | `oklch(0.60 0.16 168)` anchor | `oklch(0.60 0.012 168)` |
| 600 | `oklch(0.52 0.15 168)` | `oklch(0.53 0.013 168)` |
| 700 | `oklch(0.44 0.12 168)` | `oklch(0.44 0.014 168)` |
| 800 | `oklch(0.34 0.09 168)` | `oklch(0.32 0.014 168)` |
| 900 | `oklch(0.26 0.06 168)` | `oklch(0.22 0.012 168)` |
| 950 | `oklch(0.18 0.04 168)` | `oklch(0.15 0.010 168)` |

Semantics keep their hue angles, matched to primary L/C: success 148°, warning 78°, danger 26°, info 250°. Light warning becomes `oklch(0.56 0.12 78)`, light success `oklch(0.52 0.12 148)`. Dark values already pass measured contrast and stay.

60-30-10 distribution is **UNVERIFIED** without a rendered capture; the token structure supports it (neutral 50/100 surfaces, neutral 200/300 structure, primary 600 accents).

### Scales

```css
:root {
  --space-2: 2px;  --space-4: 4px;  --space-8: 8px;
  --space-12: 12px; --space-16: 16px; --space-24: 24px;
  --space-32: 32px; --space-48: 48px; --space-64: 64px;

  --radius-micro: 2px; --radius-sm: 4px; --radius-md: 8px;
  --radius-lg: 12px; --radius-xl: 16px; --radius-pill: 9999px;

  --text-caption: 12px/1.45; --text-ui: 14px/1.45;
  --text-body: 16px/1.5;    --text-h3: 20px/1.25;
  --text-h2: 24px/1.2;      --text-h1: 32px/1.15;

  --shadow-e1: 0 1px 2px oklch(0.155 0.010 168 / 0.08);
  --shadow-e2: 0 4px 8px oklch(0.155 0.010 168 / 0.10);
  --shadow-e3: 0 8px 24px oklch(0.155 0.010 168 / 0.12);

  --motion-fast: 120ms; --motion-base: 200ms; --motion-slow: 320ms;
}
```

## 6. Quick wins — top 10 by impact/effort

1. UI-001 light `--accent-ink` → `var(--neutral-950)` (one line, fixes P0 contrast).
2. UI-002 remove `outline-none` from the model select (one line, restores keyboard focus).
3. UI-006 light warning L 0.62 → 0.56 (one line, fixes 11–12px warning contrast).
4. UI-011 replace `bg-black/50` and pure-black shadows with tinted neutral tokens (four lines).
5. UI-016 6px→8px, 28px→32px, 36px→40px control sizes (mechanical class swaps).
6. UI-017 normalize icon sizes to 16/20/24 (mechanical prop swaps).
7. UI-019 add `role="tablist"` / `role="tab"` / `aria-selected` to the four tabs.
8. UI-024 logo stroke 1.8 → 1.75 (one prop).
9. UI-023 add SVG favicon reusing the logo mark.
10. UI-020 replace the dismiss button with the existing `IconButton`.

## 7. Next steps

1. **Approve the fix set.** Per the audit workflow, no source file has been changed yet. Confirm whether to apply all findings or only P0/P1.
2. Apply fixes in small grouped commits: `fix(ui): contrast and focus`, `fix(ui): responsive shell`, `fix(ui): typography and tokens`, `fix(ui): states and semantics`.
3. Re-run this audit and record the before/after score; target ≥85/100 with zero P0 and zero P1.
4. Render real content at 320, 375, 768, 1024, 1280 and 1536px to close the `UNVERIFIED` responsive and font-pairing items.
5. Add a visual regression check for the light/dark primary button and focus ring so UI-001/UI-002 cannot recur.

## Measurement note

OKLCH values were converted to sRGB luminance with the standard OKLab→linear-sRGB matrices and compared with the WCAG formula `(Llight+0.05)/(Ldark+0.05)`. Ratios are rounded to two decimals. No rendered screenshot was used, so layout-specific claims are marked `UNVERIFIED` rather than asserted.

## 8. Re-audit after fixes (2026-12-02)

All 26 findings were applied. **Score: 85/100 (up from 53).** Open P0: **0**. Open P1: **0**. The remaining gaps are environment-limited verifications, not defects found in code.

| Category | Before | After |
|---|---:|---:|
| Visual hierarchy | 5 | 8 |
| Spacing and rhythm | 6 | 9 |
| Alignment and grid | 7 | 9 |
| Shape, radius, edge details | 6 | 8 |
| Typography | 4 | 8 |
| Color and contrast | 4 | 9 |
| Balance, contrast, emphasis | 6 | 7 |
| Gestalt principles | 7 | 8 |
| Iconography and imagery | 5 | 8 |
| Components and states | 5 | 9 |
| Motion | 7 | 9 |
| UX and interaction | 6 | 9 |
| Responsiveness | 3 | 8 |
| Accessibility | 4 | 9 |
| Polish details | 5 | 9 |

### Measured contrast after the fix

| Pair | Before | After | Threshold |
|---|---:|---:|---:|
| Light primary CTA text | 2.47 | **5.64** | 4.5 |
| Dark primary CTA text | 11.08 | **7.81** | 4.5 |
| Light warning text | 3.65 | **4.66** | 4.5 |
| Light control border | 1.43 | **3.71** | 3.0 |
| Dark control border | 1.23 | **3.29** | 3.0 |
| Light focus ring | 3.64 | **6.06** | 3.0 |
| Light muted text | 4.95 | **4.96** | 4.5 |
| Light success / danger / info | 4.54 / 5.19 / 4.77 | **4.93 / 4.97 / 4.57** | 4.5 |

### What changed

- Full 50–950 primary and neutral ramps derived from `oklch(0.60 0.16 168)`; tinted neutrals kept at C 0.004–0.016; all component colors now resolve through semantic tokens.
- Body 16px, six unique type sizes, weights 400/500/700; JetBrains Mono restricted to code surfaces and Inter tabular numerals for UI data.
- Responsive top bar and tab strip, stacked settings dialog on small screens, drawer scrims, keyboard-navigable export menu, tab ARIA roles, dialog focus trap and restore, two-click provider deletion, visible focus on the model select.
- Icon sizes normalized to 16/20/24 with 44px hit areas; spacing normalized to 8px and control heights to 32/40/48; tinted shadows and favicon added.

### Verification observed

- `npm test -- --run`: **26 passed** in 4 files.
- `npm run lint`: clean.
- `npm run build`: successful; index chunk 235.59 kB / 72.73 kB gzip, CodeMirror lazy chunk 444.72 kB.
- Backend suite remained at **59 passed**; no backend code changed.

### Still `UNVERIFIED`

Rendering at 320/375/768/1024/1280/1536px, optical icon centering, screen-reader output, measured 60-30-10 area distribution, and a visual diff of light/dark button states. These require a real viewport or assistive technology; they are not claimed as passing.

## 9. Live browser verification (2026-12-02)

Ran the app locally (`uvicorn` on port 8000, Vite on port 5173) and inspected real Chrome renders at **1536, 1280, 1024, 768 and 500 CSS px**. Curated captures are in `docs/product/live-test/`.

| Viewport | Observed |
|---|---|
| 1536px | Full shell with left sidebar; no page-level horizontal overflow. |
| 1280px | Top bar, tab strip and empty state render cleanly; no clipping. |
| 1024px | **Defect found:** “Vector Studio” wrapped to two lines. Fixed with `whitespace-nowrap`; `1024-fixed.png` confirms one line. |
| 768px | Tab labels collapse to icons and the left sidebar becomes a drawer; no primary-control clipping. Settings was hidden below `md`, making provider setup unreachable. |
| 500px | Smallest clean render obtainable. After the fix, Settings is visible and the theme toggle is hidden below `sm`; `500-fixed.png` confirms the top bar remains usable. |

Two live-found defects — the 1024px brand wrap and the missing narrow-width Settings entry — were fixed in addition to the original 26 findings. The status bar uses its own horizontal scroll at narrow widths by design; the page itself does not overflow. The re-audit score remains **85/100** with zero open P0 or P1.

**Still `UNVERIFIED` after the live pass:** screen-reader output, optical icon centering, measured 60-30-10 distribution, light/dark visual diff, real-provider generation, desktop GUI launch and Docker Compose. Exact 375px and 320px renders were later obtained with a scripted headless browser — see §11.

## 10. Authorized design-audit fixes (2026-12-02)

All five graphic-design audit findings were implemented and re-rendered:

| Finding | Fix | Acceptance evidence |
|---|---|---|
| GD-01 Settings CTA clipped | Settings action row now uses `flex-wrap`; Add provider wraps to its own line when needed. | `1280-settings-after-audit.png` shows the full label. |
| GD-02 Primary action hidden | Left sidebar breakpoint moved from `lg` to `md`; the drawer/hamburger uses `md:hidden`. | `1280-css-after-audit.png` shows the sidebar and Vectorize action at 1280 CSS width. |
| GD-03 Empty Code pane warning | Empty source now shows a neutral Braces icon and “No document”. | `1280-code-after-audit.png`; regression test in `designAudit.test.tsx`. |
| GD-04 Flat empty-state hierarchy | `EmptyState` title moved from `text-lead` (16px) to `text-h3` (20px). | Re-render shows the larger title; regression test asserts the class. |
| GD-05 Duplicate type aliases | `micro`/`caption` and `body`/`lead` aliases are documented as distinct roles. | `tailwind.config.js` comments; no rendering change. |

**Updated score:** 79/100 → **86/100** (coverage 88%). Open P0: **0**. Open P1 from this audit: **0**. Frontend tests rose from 26 to **29**; lint and production build remained clean. Screen-reader, real-provider, GUI and Docker checks remain `UNVERIFIED`.

## 11. Clean re-capture and exact-viewport verification (2026-12-03)

The first live pass used whole-window captures, so every image carried the Chrome tab strip, address bar, extension row and bookmarks bar, and all of them still showed the pre-rename “Vector Studio” brand. That is unacceptable for a public repository, so every capture was redone.

**Method (observed).** The production bundle is served by the backend itself (`VECTOR_STUDIO_STATIC_DIR=frontend/dist`, `uvicorn` on 8000). Playwright drives the installed Chrome headless at an explicit `viewport` with `deviceScaleFactor: 2` and `colorScheme: dark`, then screenshots the page only. The page is captured with a real generation in it: the script loads Sample 1, runs Vectorize against the mock provider, waits for “Vector reconstruction complete”, dismisses the toast stack and captures. No browser chrome can appear because no browser window is captured.

| Viewport | Observed |
|---|---|
| 1440×900 | Populated workspace, code view and settings dialog captured cleanly; `workspace.png`, `code.png`, `settings.png`. |
| 768×1024 | Sidebar remains visible (breakpoint is `md`), artwork renders, no clipping; `responsive.png`. |
| 375×812 | `innerWidth=375`, `documentElement.scrollWidth=375`, `body.scrollWidth=375` → no page-level overflow; `375.png`. |
| 320×800 | `innerWidth=320`, `documentElement.scrollWidth=320`, `body.scrollWidth=320` → no page-level overflow; `320.png`. |
| 1536/1280/1024/500 | Re-captured at exact CSS widths, replacing the whole-window originals; `1536.png`, `1280.png`, `1024.png`, `1024-fixed.png`, `768.png`, `500-fixed.png`. |

**New defect found and fixed (observed → derived).** At every width the five-segment Mode control was a `grid-cols-5` row inside a 240px sidebar, so each cell was ~44px while “Illustration” needs ~63px at the `micro` tier. The labels ran together as “PrecisionIllustrationPhoto” — visible in the first clean 1440px capture. The group now wraps to `grid-cols-3` with `truncate` and a `title` fallback, and a regression test asserts the column count, the truncation class and the tooltip. Frontend tests: 29 → **30**.

**Derived status:** the 320/375 `UNVERIFIED` item from §9 and §10 is now closed with measured evidence. Screen-reader output, light/dark visual diff, 60-30-10 distribution, real-provider generation, desktop GUI launch and Docker Compose remain unverified.
