# Area themes

## Summary

Four areas get one strong theme each: shops, sessions, the item catalogue and the character sheet.
Each theme is a framed panel below the page header, like the quest corkboard
(`static/css/areas/quests.css`) and the downtime chalkboard (`static/css/areas/downtime.css`).
The page header, the top bar, buttons, badges, coins and form controls stay plain.
Dark mode owns those.

Every theme sets the same nine custom properties in light and in dark. One shared helper
(`core/area_themes.py`) checks the contrast of every pair, and checks that the area CSS matches the
tables in this guide.

Printing is plain. `static/css/print.css` strips every `.wm-themed` element to black on white.

## The contract

- **Root.** The panel element gets `class="wm-themed wm-theme-<area>"`. The areas are `shops`,
  `sessions`, `catalogue` and `sheet`. On the sheet, the root is the existing `<article class="wm-sheet">`.
- **Nine roles.** Each theme sets the same nine custom properties on its root: `--wm-area-surface`,
  `-panel`, `-text`, `-muted`, `-accent`, `-frame`, `-on-frame`, `-texture` and `-trim`. Each value is a
  literal `#rrggbb`. Do not use `var()`, so the test can read the value.
- **Light and dark in one file.** The light block is `.wm-theme-<area> { ... }`. The dark block is
  `[data-bs-theme="dark"] .wm-theme-<area> { ... }`. Both sit at the top of the area's own CSS file.
  A theme never edits `tokens.css`.
- **Text pairs (4.5:1).** `text`, `muted` and `accent` on `surface`, `panel` and `texture`, and
  `on-frame` on `frame`. `frame` against `surface` is 3:1 (non-text).
- **Texture and trim.** `texture` is the colour of lines that text may cross: rules, grid, plank lines,
  vignette edge. `trim` is decor that text never touches: awning stripes, margin line, candle flame.
- **Site colours.** Coin, status, link and badge colours keep their own tokens. They sit on `surface` or
  `panel`, never on `texture`. The test checks them on each light surface. A theme does not restyle
  buttons, badges, coins or form controls.
- **Bootstrap inside a theme.** The root may set `--bs-body-color`, `--bs-secondary-color`,
  `--bs-card-bg`, `--bs-table-bg` and `--bs-border-color` from its roles. It must not set `--bs-primary`
  or button tokens.
- **Decor elements.** A purely decorative element (an awning strip, a candle) gets
  `class="wm-themed-decor"` and `aria-hidden="true"`. Print hides it.
- **Phones.** At 575.98 px and below, frames shrink to 6 px or less, like the corkboard. Nothing scrolls
  sideways at 390 px.
- **Motion.** Tilted cards lose their tilt under `prefers-reduced-motion: reduce`.
- **CSP.** No inline `style=""`. A per-item colour is a class.
- **Print ink.** An element that draws a shape with `background-color` (a CSS mask) adds
  `wm-print-ink`. Print then paints it black. Inline SVG with `currentColor` needs nothing.

## How to add a theme

Put both blocks at the top of the area's CSS file, with literal hex values:

```css
.wm-theme-shops {
  --wm-area-surface: #f6efe2;
  /* ... the other eight roles ... */
}
[data-bs-theme="dark"] .wm-theme-shops {
  --wm-area-surface: #1f1a16;
  /* ... the other eight roles ... */
}
```

Then add one test in the area's own test file:

```python
from accounts.design_tokens import read_tokens
from core.area_themes import area_theme_failures


def test_shops_theme_contrast():
    failures = area_theme_failures(
        "shops", "css/areas/shops.css", ".wm-theme-shops", site_dark=read_tokens("dark")
    )
    assert failures == []
```

Pass `site_dark` only when `read_tokens("dark")` exists (dark mode part 1). The helper reads the
palette of the area from the tables below, so change the table and the CSS together.
The tables keep this exact shape, because the test parses them.

## Themes

### Shops: market street

Pages: the shop page (`shops/browse/_detail.html`) and Town (`shops/browse/index.html`).
Root: the shop panel, `wm-themed wm-theme-shops`. A striped awning in the shop's own preset colour tops the
panel. The area CSS sets `--wm-area-trim` per `.wm-shop-banner--<colour>` to `--wm-shop-<colour>-deep`.
Timber frames the panel. The shop name sits on a timber sign. Faint plank lines run across the surface.

| Role | Light | Dark |
|---|---|---|
| `--wm-area-surface` | `#f6efe2` | `#1f1a16` |
| `--wm-area-panel` | `#fffaf1` | `#2a231d` |
| `--wm-area-text` | `#2b2622` | `#efe6d8` |
| `--wm-area-muted` | `#5f554b` | `#c2b6a6` |
| `--wm-area-accent` | `#9c2f1f` | `#f0937a` |
| `--wm-area-frame` | `#6b4527` | `#b8814f` |
| `--wm-area-on-frame` | `#fdf6e3` | `#1f1a16` |
| `--wm-area-texture` | `#e6d9c3` | `#3a3028` |
| `--wm-area-trim` | `#b8322e` | `#c8553d` |

Print: the awning and plank lines vanish. The sign, stock and prices print black, with dashed row lines.

### Sessions: campaign table

Pages: the calendar (`play_sessions/calendar.html`) and the session page
(`play_sessions/session_detail.html`). Root: `wm-themed wm-theme-sessions`. A thick wooden table frame
holds a map surface with a faint square grid. A warm candle glow sits in the top right corner. Session
cards lie on the map like notes, with a slight tilt.

| Role | Light | Dark |
|---|---|---|
| `--wm-area-surface` | `#f5ecda` | `#1c1712` |
| `--wm-area-panel` | `#fbf5e8` | `#27201a` |
| `--wm-area-text` | `#2a2218` | `#f1e6cf` |
| `--wm-area-muted` | `#5e5140` | `#c9b998` |
| `--wm-area-accent` | `#7a4a0c` | `#f2c063` |
| `--wm-area-frame` | `#5a3a22` | `#ad8350` |
| `--wm-area-on-frame` | `#f7ecd6` | `#1c1712` |
| `--wm-area-texture` | `#ddcba6` | `#3a2e22` |
| `--wm-area-trim` | `#e8a93a` | `#f2c063` |

Print: the grid, glow, candle and tilt vanish. The calendar prints as a plain black grid.

### Catalogue: merchant's ledger

Pages: the item list (`items/index.html`) and the item page (`items/detail.html`).
Root: `wm-themed wm-theme-catalogue`. Ledger paper with blue ruled lines. Each table row sits on one
rule. A red margin line runs down the left. A green cloth binding edges the left side. Column heads are
in red ink. Values line up on the right.

| Role | Light | Dark |
|---|---|---|
| `--wm-area-surface` | `#f7f3e8` | `#191d1b` |
| `--wm-area-panel` | `#fffdf7` | `#232826` |
| `--wm-area-text` | `#22262b` | `#ece6d6` |
| `--wm-area-muted` | `#56606a` | `#b9b3a3` |
| `--wm-area-accent` | `#a3241d` | `#f28b82` |
| `--wm-area-frame` | `#2f4a3a` | `#6f9c82` |
| `--wm-area-on-frame` | `#f3efe2` | `#191d1b` |
| `--wm-area-texture` | `#cfdcea` | `#2e3a44` |
| `--wm-area-trim` | `#d77a74` | `#8c3b36` |

Print: rules, margin line and binding vanish. The table prints as plain black text with a 1 px border.

### Sheet: adventurer's sheet

Page: the character sheet (`player_characters/characters/detail.html`). Root: the existing
`<article class="wm-sheet wm-themed wm-theme-sheet">`. Parchment with a soft darker edge. A double ink
border frames the sheet. The name is in small capitals with an ink rule below. Box titles are in red
ink. Boxes keep today's layout.

| Role | Light | Dark |
|---|---|---|
| `--wm-area-surface` | `#f6eedd` | `#1d1915` |
| `--wm-area-panel` | `#fbf6ea` | `#28221c` |
| `--wm-area-text` | `#1e1a16` | `#efe4cc` |
| `--wm-area-muted` | `#5a4e40` | `#c4b69c` |
| `--wm-area-accent` | `#8c1f1a` | `#ef8f7f` |
| `--wm-area-frame` | `#3b2f25` | `#a8957a` |
| `--wm-area-on-frame` | `#f6eedd` | `#1d1915` |
| `--wm-area-texture` | `#e3d3b0` | `#2f2820` |
| `--wm-area-trim` | `#8c1f1a` | `#ef8f7f` |

Print: the reset removes the parchment and the edge. Boxes print with thin black borders.
