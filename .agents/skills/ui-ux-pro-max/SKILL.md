---
name: ui-ux-pro-max
description: Distilled UI/UX Pro Max design intelligence adapted strictly for Streamlit + Plotly Light Data Control Room dashboards (Actro). Excludes React, Next.js, Tailwind, GSAP, mobile-only rules, and fragile Emotion CSS hacks.
---

# UI/UX Pro Max — Streamlit + Plotly Edition (Distilled for Actro)

> Adapted from `nextlevelbuilder/ui-ux-pro-max-skill` (`Minimalism & Swiss Style`, `App Shell`, `charts.csv`, `ux-guidelines.csv`) with strict filtering for **offline-first Streamlit + Plotly** dashboards. All React/Next.js/Tailwind/GSAP/native-mobile code and fragile Streamlit Emotion selectors are intentionally excluded.

## 1. Layout & App Shell Rhythm (8px Density Grid)
1. **App Shell Priority:** Top navigation (`st.segmented_control`), compact filter bar, equal-height 4-column KPI strip, primary visualization (`Plotly` / `Scattermap`), and structured detail table/callout. Optimize for **3-second scan speed**, not marketing conversion.
2. **Safe-Area Clearance in Streamlit:** Never let Streamlit's default `header[data-testid="stHeader"]` clip the custom top bar. Collapse header height cleanly or add sufficient top padding, and verify via Playwright bounding-box checks (`top >= 12px`, zero occlusion).
3. **Dense Dashboard Spacing:** Stick to a 4px / 8px grid (`padding: 16px 18px` cards, `gap: 8px` badges, `border-radius: 12px` containers, `1420px` max container width). Adapt gutters gracefully at `1280x720` (`@media (max-width: 1320px)`).

## 2. Semantic Color & Contrast (WCAG AA >= 4.5:1)
- **Light Mode Surface Hierarchy:** Soft canvas (`#F8FAFC`), crisp card (`#FFFFFF`), muted hover (`#F1F5F9`), hairline grid/border (`#E2E8F0`), strong hoverlabel border (`#CBD5E1`).
- **Readable Body & Secondary Text:** Use `#0F172A` (~16:1) for primary text/KPI values and `#475569` (~7.5:1) for subtitles, KPI labels, and body copy. Avoid `#94A3B8` or light gray for readable normal text.
- **Non-Color-Only Encoding:** Never distinguish states, statuses, or chart series by hue alone:
  - Status pills include a crisp geometric indicator (`::before` dot) + explicit Vietnamese status text.
  - Plotly time-series combine color **and** line style (solid Reference, thick solid AI q50, dotted Raw).
  - Fault markers combine color **and** distinct symbol shapes (`diamond` = Spike, `square` = Flatline, `circle` = Drift).

## 3. Typography, Tabular Numerals & Resilient Vietnamese Labels
- Use an offline-safe sans-serif stack supporting full Vietnamese diacritics (`Inter, Segoe UI, Roboto, system-ui, sans-serif`) — no external Google Fonts CDN dependency required.
- Enforce `font-variant-numeric: tabular-nums` on every KPI value, delta badge, and status pill so numbers never jitter when filters or sliders move.
- Compact pills use `white-space: nowrap` inside a `flex-wrap: wrap` container so single badges stay intact on one line while the row wraps cleanly at `1280px`.
- Shorten long station names deterministically in compact summary tables (`shorten_station_name`) while exposing full names in tooltips and `selectbox` options.
- Escape all API-derived strings with `html.escape()` and escape `$` as `&#36;` inside custom HTML blocks to prevent XSS and unintended KaTeX math rendering.

## 4. Data Visualization Standards (Plotly + Scattermap)
- **Single Unified Template (`actro_light`):** Register once in `src/ui_theme.py` (`paper_bgcolor`/`plot_bgcolor="#FFFFFF"`, hidden x-grid, subtle `#E2E8F0` y-grid, white bordered `hoverlabel`, `automargin=True` on both axes, horizontal legend above plot with `margin.t >= 52` / `76`).
- **Line with Confidence Band:** Render `q10–q90` as a `14%` opacity band (`layer="below"` feel, `hoverinfo="skip"` on upper dummy trace), solid dark reference truth, dotted rose raw sensor, solid teal AI median (`q50`).
- **Honest Data Gaps:** Preserve `NaN` timestamps during display resampling (`connectgaps=False`) so multi-week sensor outages render as visible breaks rather than fabricated straight chords.
- **Web Maps (`Scattermap` / `carto-positron`):**
  - Keep OpenStreetMap / CARTO attribution visible (license compliance).
  - Auto-fit bounding-box `center` and `zoom` to **all plotted markers** so no candidate or station is cropped outside the frame.
  - Prevent overlapping marker text labels with per-point `textposition` or clean ranking labels.
  - Escape all hover popup strings with `html.escape()`.
- **Horizontal Bar Charts (TreeSHAP):** Enable `yaxis.automargin=True`, `cliponaxis=False`, and `margin.r >= 56` so Vietnamese feature names and `+X.X` outside labels never clip.

## 5. Pre-Delivery Verification Checklist (Streamlit + Plotly)
- [ ] Zero emojis used as structural UI icons (use clean text/CSS dot indicators or Plotly symbols).
- [ ] Top bar brand & status pills fully visible and unclipped at `1440x900` and `1280x720`.
- [ ] Normal text contrast >= 4.5:1 (`#0F172A` / `#475569` on `#FFFFFF` / `#F8FAFC`).
- [ ] Equal-height KPI cards (`display: flex; justify-content: space-between`), `tabular-nums`, proper delta polarity (no `--X.X%`).
- [ ] Status pills and fault markers encode meaning with shape/text, not color alone.
- [ ] Map attribution visible, all points inside auto-fit bounds, zero overlapping labels.
- [ ] Time-series resampling preserves outage gaps honestly (`connectgaps=False`).
- [ ] `hovermode="x unified"` on multi-series charts; readable white hoverlabel.
- [ ] Empty states, 1-tuple `date_input`, and slider extremes (`0.0` / `1.0`) handled without exceptions.
- [ ] Respect `prefers-reduced-motion` for CSS hover transitions; zero fragile Emotion hash selectors.
