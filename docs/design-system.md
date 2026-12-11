# Design system (Stage 1 Step B)

The look the owner picked on 2026-12-11: direction 4, "the web" (`docs/design/direction-4-web.html`). This file says
where each piece lives and the rules that keep every page alike. To see all of it at once, open
`docs/design/system-preview.html` (rebuild it with `python3 -m dashboard.design`).

## Where things live

| File | Holds |
| --- | --- |
| `dashboard/static/tokens.css` | every colour, font and space, for dark and light. Change a value here and every page follows |
| `dashboard/static/base.css` | the shared pieces: top bar, headlines, hubs, panels, rows, tables, strength marks, filters, terminal, footer |
| `dashboard/static/web.js` | `Web.draw` (one spider's web), `Web.spin` (spins it in once), `Web.line` (a glowing line), `Web.sky` (the stars) |
| `dashboard/vendor/InterVariable.woff2` | the font, Inter 4.1 (SIL Open Font License, `Inter-OFL.txt`) |
| `dashboard/design.py` | joins the four into what a page needs (`css()`, `js()`), inlined so the page still opens from disk |
| `tests/test_design_tokens.py` | checks contrast in both modes, that nothing is fetched online, and that motion can be turned off |

## Rules

- **Two modes.** Dark (a black night sky with stars) is the default; light is pale gray with no stars. Picked by
  `<html data-mode>`, remembered in the browser.
- **One font.** Inter for everything. Numbers use tabular digits so columns line up.
- **Headlines are the loud part:** huge, bold, silver. Everything else is quiet: hairlines instead of boxes,
  small muted labels.
- **Colour only means something.** Teal `#2bb3a3` up / buys, orange `#f0703c` down / sales (darker shades in light
  mode), amber for high findings and "far from normal". Every change also carries a + or −, so colour is never
  alone. The index (SPY) line is gray.
- **Strength** is three bars plus the word (low, medium, high): shape and text, not just colour.
- **Simulated** things wear an amber outlined tag, and past-data (backtest) ones a dashed tag. Private-only things
  say "Private copy only".
- **One web per page.** It spins in once; with reduced motion (or `?still`) it is drawn finished at once.
- **Offline.** No web addresses in the styles or scripts; the font is inlined. The test checks this.

## Contrast (checked by the test)

| | Dark | Light | Needs |
| --- | --- | --- | --- |
| Faintest text (`--faint`) | 5.64:1 | 4.82:1 | 4.5:1 |
| Up / down words | 9.54 / 8.40 | 5.23 / 4.98 | 4.5:1 |
| Up / down marks | 8.08 / 7.09 | 3.92 / 4.27 | 3:1 |
| Index line (`--spy`) | 6.75 | 3.62 | 3:1 |

Text is also checked on the see-through panels, as they show on screen.
