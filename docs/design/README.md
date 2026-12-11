# Stage 1 Step A: three directions

Open each file in a browser (double-click; works offline). Each one has the same three screens: **Overview**,
**Companies** (one company page) and **Paper**, from the sidebar. The button under the sidebar switches dark and
light, and the page remembers your choice. **Everything shown is sample data: made-up companies (Corvo
Semiconductor, Halden Rail, …) and made-up numbers**, stamped on every screen. Hover a chart for the readout.

Screenshots of every screen in dark and light, and the company page at phone width (390 px), are in `screens/`.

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

`feature-inventory.md` lists everything the current page does. Step E ticks it off.
