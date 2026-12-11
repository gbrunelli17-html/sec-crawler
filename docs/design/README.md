# Stage 1 Step A: four directions

Open each file in a browser (double-click; works offline). Each one has the same three screens: **Overview**,
**Companies** (one company page) and **Paper**, from the sidebar. The button under the sidebar switches dark and
light, and the page remembers your choice. **Everything shown is sample data: made-up companies (Corvo
Semiconductor, Halden Rail, …) and made-up numbers**, stamped on every screen. Hover a chart for the readout.

Screenshots of every screen in dark and light, and the company page at phone width (390 px), are in `screens/`.
Direction 4 is a whole site rather than three screens (see below).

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

## Direction 4: the web (`direction-4-web.html`), the owner's pick

Added 2026-12-11 after the owner pointed to a site they want the build to follow closely, then widened the same day
to the whole of that site: every hub, page and tool now has a counterpart built from our own data. What that site
does, page by page, and what we keep different is in `reference-study.md`. Our own code and words throughout, with a
spider's web where that site has planets.

**The look:** a black night sky (light mode: pale gray, no stars), Inter for everything (vendored, SIL OFL), huge bold
silver headlines, a thin top bar with four sections (Markets, Research, Data, Tools), hairlines instead of boxes, and
almost no colour apart from teal up / orange down. One glowing web per page; it spins itself in once, and is drawn
finished straight away if the computer asks for reduced motion.

**Pages** (the address picks the page, so it still opens from disk; e.g. `#company/CRVO/insiders`):
- **Home:** a scroll story. Five full-screen scenes; the web changes place, tilt and tint from one to the next (drops
  for Markets, a price line for Research, data agents for Data), with a tick ladder on the right.
- **Markets** hub, then **Today** (every measure against its own past, a bar marking the ones far from normal, the
  most active companies), **Dashboards** (a tilted wall of nine one-figure panels, then all of them flat),
  **Calendar** (a countdown to the next event, the week, filters: filings due, the Fed, FINRA, EIA, our checks),
  **Companies** (the watchlist web, search, sector filters with counts, a sortable table), **Big picture**, and one
  page per company with ten tabs: Overview, Findings, Numbers, Price and risk, Insiders, Owners, Short selling, News,
  Ahead, Memo.
- **Research** hub, then **Daily note** (each check as a point on a line, listed by month, each opening as an
  article), **Findings library**, **Chart of the day**, **Event study** (rules frozen first, 95% ranges, "too small"
  under 30 cases), **Filing reader**, **Insider history**.
- **Data:** eight sources as glowing "agents" beaming down onto a web lying flat, each with its own tint, and a strip
  of figures below. Each agent has its own page: latest figure, how often, and what its terms let us show.
- **Tools** hub, then the Lab (**Risk and correlation**, **Drawdown and volatility**, **Compare**, **Position
  size**), the **Paper account** terminal (run by the written rules: no order ticket), **Replay** (the backtest at
  1 to 25 sessions a second, findings and simulated fills appearing as they were public, years hidden until the end),
  **League** (every rule against "always up" and "repeat the last move", no share shown under 30 scored), and
  **Methodology** and **Sources**.
- **⌘K** search grouped by pages, companies, findings and notes. A footer with every page.

**Left out, with the reason:** the reference's crypto, careers, forum and sign-in (no counterpart here), its live
third-party quote widgets (we stay offline), and its many market games (only Replay, which tests our own rules).

**Checked:** text contrast at least 5.6:1 in dark and 4.8:1 in light (AA is 4.5). No script errors on any of the 32
pages. Screenshots in `screens/direction-4-web-*` (16 pages dark, 4 light, 4 at phone width).

`feature-inventory.md` lists everything the current page does. Step E ticks it off.
