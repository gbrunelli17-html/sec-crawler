# Stage 1 Step A: four directions

Open each file in a browser (double-click; works offline). Each one has the same three screens: **Overview**,
**Companies** (one company page) and **Paper**, from the sidebar. The button under the sidebar switches dark and
light, and the page remembers your choice. **Everything shown is sample data: made-up companies (Corvo
Semiconductor, Halden Rail, …) and made-up numbers**, stamped on every screen. Hover a chart for the readout.

Screenshots of every screen in dark and light, and the company page at phone width (390 px), are in `screens/`.
Direction 4 uses a top bar instead of a sidebar and adds a Companies screen (see below).

| | Direction 1: research notebook | Direction 2: desk terminal | Direction 3: evidence ledger |
| --- | --- | --- | --- |
| File | `direction-1-research.html` | `direction-2-terminal.html` | `direction-3-ledger.html` |
| Feels like | a well-set report you read top to bottom | a trading desk: everything on one screen | a record: every entry at the moment it became public |
| Type | Charter (serif) for words, SF Mono for numbers | Avenir Next Condensed, SF Mono for numbers | Avenir Next, SF Mono for numbers and times |
| Accent | ink blue | amber (UI only; never in a chart next to the orange of a fall) | violet |
| The one bold thing | sources sit in the right margin next to the claim they back | a tape of every company's day across the top, and a key on every panel | a timeline spine: each filing and finding at its "public at" time, with its "earliest fill" chip |
| Strength badge | ●○○ / ●●○ / ●●● plus the word | a three-block meter plus the word | a tag: outlined (low), dark outline (medium), filled (high) |
| Density | low: one column, lots of air | high: 12-column grid, 1 px seams | medium: two columns, cards |
| Best at | reading and explaining | scanning many companies fast | showing the proof and the timing rule |
| Weak at | seeing many things at once | reading long text; looks busy on a phone | uses more vertical space |

Shared in all three:
- Up/down marks teal `#2bb3a3` / orange `#f0703c` (darker shades in light mode), and every change carries a + or −.
- Chart marks: insider buy ▲, sale ▼, filing ■ (outline), news ●, finding ◆: shape *and* colour, so they read
  without colour.
- Paper is labelled **simulated** everywhere. The backtest has its own dashed label and a dashed line, and its own
  chart, never mixed with the live paper record.
- Numbers in a monospace font with tabular digits.
- Checked: every text colour meets WCAG AA (4.5:1) on its background in both modes (worst: 4.58:1, direction 2
  light). Chart colours (up, down, accent) pass the colour-blindness validator in both modes.

Mixing is fine: for example, direction 3's spine and provenance inside direction 2's density, or direction 1's type
with direction 3's layout.

## Direction 4: the web (`direction-4-web.html`)

Added 2026-12-11 after the owner pointed to a site whose style they want to follow closely. What that site does, and
what we keep different, is in `reference-study.md`. Direction 4 follows its structure and feel, in our own code and
words, with a spider's web where that site has planets:
- A black night sky (light mode: a pale gray page, no stars), **Inter** for everything (vendored in
  `dashboard/vendor/`, SIL OFL), huge bold silver headlines, a thin top bar instead of a sidebar, hairlines instead of
  boxes, and almost no colour apart from up/down.
- One glowing web per section. It spins itself in once when a screen opens (spokes first, then the spiral), and is
  drawn finished straight away if the computer asks for reduced motion.
- **Companies** is a web of the watchlist: one thread per sector, one drop per company, teal if up on the day and
  orange if down (the hover label carries the + or −). The more findings a company has, the nearer the centre it sits.
  Below it: search, sector filters with counts, and a numbered table.
- **Company page**: breadcrumb, huge name, price with its source, a summary sentence, tabs, the chart with filing
  marks, the company against its sector, and "Key figures" on the right. Every block says where its numbers come from.
- **Paper**: a dense simulated terminal (waiting for the open, equity vs SPY, the written rules, positions, journal),
  with the backtest in its own section below it.
- ⌘K opens a search grouped by companies, findings and sections.
- Checked: text contrast at least 8.4:1 in dark and 4.98:1 in light (AA is 4.5).

`feature-inventory.md` lists everything the current page does. Step E ticks it off.
