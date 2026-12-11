# Study of the reference site (Stage 1 Step A, direction 4)

The owner picked a public markets-research site as the model for the redesign on 2026-12-11. Its name stays out of
this repo, as with earlier borrowed ideas. Studied in a browser on 2026-12-11: home page, Markets hub, Companies list
and globe, one company page (Overview and Price and risk tabs), Research hub, daily notes, Dashboards, Tools hub,
Risk and correlation lab, Trading simulator, Hedge Fund Data map, search, methodology. Cookies were declined.

**What we take:** the structure, the way it feels, and the patterns of its tools.
**What we don't take:** its code, text, taglines, logo, illustrations, images or name. Everything gets rebuilt for
our own data, in our own words.

## 1. Visual system (measured from the page)

| Part | What it does |
| --- | --- |
| Ground | Pure black with a slow starfield and soft gray nebula behind every page. No cards: content sits straight on the sky |
| Type | One family for everything: Inter (SIL Open Font License). Body 17 px, regular, near-white `#f2f3f3`. Muted text `#a3a8aa` |
| Headlines | Huge (72 px on inner pages, bigger on the home page), bold 700, tight tracking (−0.04 em), **silver** `#bfc3c6` rather than white. The headline *is* the design |
| Navigation | Thin top bar: wordmark in wide-tracked capitals at left, 7 sections in small 13 px gray, then Search, a contact link and sign-in in wide-tracked capitals at right |
| Colour | Almost none. Gray scale only, plus green/red for up/down figures. Each section's hero has **one** glowing object with its own tint (violet, gold, white) |
| Lines | Hairline dividers (1 px, low-contrast gray) between rows and sections. Section tabs are plain words, the active one bright |
| Data figures | Label in small gray over the number in regular weight. Sign on every change, coloured |
| Links / actions | Wide-tracked capitals followed by a long thin line (`ACCEPT ———→`), or underlined plain words |
| Motion | Scroll-driven: the home page is a sequence of full-screen scenes, the hero object morphing from one to the next, with a tick ladder on the right edge marking which scene you're in. Headlines fade in word by word |

## 2. Structure

- **Home:** a scroll story. One full-screen scene per section (Markets, Research, Hedge Fund Data, Tools, Crypto,
  Careers, Forum), each a big headline, a one-line description and a glowing object. It ends on a closing line and
  two links.
- **Hub pages** (Markets, Research, Tools): the section title in the middle, its sub-pages laid out as big words
  around a glowing line chart (a rising price line, a bell curve, a parabola), with a planet or moon rising from a
  corner. **The planets are the part the owner wants replaced.**
- **List pages** (Companies): a 3-D globe where each sector is a cluster of dots (green or red for the day's move),
  then a search box, filter rows (market, sector) with counts, and a numbered, sortable table.
- **Detail pages** (one company): breadcrumb, huge name, price with a live-source line, a plain-words summary
  sentence, two text actions, then tabs (Overview, Valuation, Income, Balance and cash, Price and risk, News and
  analysts, Ahead, Memo). Each tab is a two-column page: charts and explanations at left, "Key figures" at right.
  Every block ends with a small gray source line ("…daily closes to 8 Dec 2026") and "For information only. Not
  investment advice."
- **Dashboards:** a grid of panels. Each has a title, one headline figure with its change, one sentence saying what
  happened, a small chart and a source line. Filter row by kind, with counts.
- **Daily notes:** a market line across the top where each note is a glowing point. Below it, every note listed by
  month (date, then the headline).
- **Search:** a centred palette, results grouped by kind (Companies, Close notes, …), ticker at right, ↑↓ and Enter.
- **Footer:** wordmark and one line, then columns of links per section, methodology, data sources and a legal note.

## 3. Tools worth matching

| Their tool | What it is | Ours |
| --- | --- | --- |
| Company "Against its peers" | a row of dots per measure (one per peer company), this company filled, the median a dashed tick | the same for our 61 companies vs their sector, and vs all ~780 large companies from SEC frames |
| Company "Price and risk" | price vs the index (both start at 100), a table of 1 month / 3 months / YTD / 1 year vs the sector average and the index; volatility, beta, deepest fall, distance from the high; a drawdown chart | Stage 4, almost one to one (private: prices) |
| Risk and correlation lab | pick companies; a correlation matrix in a single green scale, portfolio volatility, diversification benefit, most and least alike, sessions in common | the old Quant tab plan: correlation heatmap and "moves with" |
| Trading simulator | a dense paper terminal: watchlist, chart, order ticket, positions / orders / fills / trades and journal, a command line, a key bar, costs stated ("2 bp spread…"), "a simulator, not a broker" | the Paper section (Stage 6), but driven by written rules, not by clicking |
| Dashboards grid | one-figure panels with a sentence and a source | Overview |
| Daily notes timeline | notes as points on the market line | our checks: each check's new findings as points on a line of SPY (private) or on a time axis (public) |
| Hedge Fund Data map | eight data "agents" over a world map, each with a headline figure and sparkline | our sources (SEC, FINRA, GDELT, 13F, EIA…) as agents over one picture, each with its latest figure: the Data section |
| Methodology page | how each figure is made and checked, what's held back and why | we already have this in docs: a Methodology page on the dashboard can show it |

## 4. Where it differs from our rules (keep ours)

- **Up/down colours:** they use pure green/red. We keep teal/orange (owner's decision 3, colour-blind checked),
  always with a sign.
- **Live quotes and outside widgets:** their pages pull live quotes from third-party widgets. Ours stays offline from
  local files; nothing is loaded from other sites.
- **Multi-page site:** theirs is many pages. Ours stays one self-contained `dashboard.html` whose "pages" are
  sections switched by the address (`#companies/MU`), so it still opens from disk.
- **Sign-in, forum, careers, crypto:** no counterparts here. Left out.
- **Heavy scenes:** their globes and morphing objects use WebGL. Ours would be canvas/SVG drawn in plain JS, with
  `prefers-reduced-motion` turning the motion off and a setting to switch it off too.

## 5. Every page, and ours (second look, 2026-12-11)

The owner asked for all of it. A second visit listed every page; this is where each one went in direction 4.

| Their page | Ours | Note |
| --- | --- | --- |
| Home scroll story, one scene per section | Home: five scenes, the web changing shape between them | |
| Markets hub | Markets hub: Today, Dashboards, Calendar, Companies, Big picture, Compare | |
| Live Markets ("what the rest shows": counts, measures far from their normal, largest companies, latest research) | Today | Their live chart widgets left out: offline only |
| Dashboards (tilted wall of nine panels, then all) | Dashboards | |
| Calendar (countdown, week strip, importance, filters) | Calendar: SEC deadlines (expected), Fed, FINRA, EIA, our checks | No consensus forecasts, as theirs |
| Companies (globe of sector clusters, search, filters, table) | Companies: the watchlist web | |
| Company page with eight tabs | Company page with ten tabs | Valuation left out: no price targets or multiples we can source |
| Research hub: daily note, library, chart of the day, central banks, recession watch, market history, filing analyzer | Daily note, Findings library, Chart of the day, Event study, Filing reader, Insider history | Central banks and recession watch fold into Big picture; theirs needs a sign-in for the filing analyzer, ours runs locally |
| Hedge Fund Data: eight tinted agents over a map, a strip of figures | Data: eight sources as agents over the web, the strip, a page each | |
| Tools hub: the Lab (11 calculators) | Lab: risk and correlation, drawdown, compare, position size | Their general calculators (options, bonds, DCF) left out: not about our data |
| Simulators: trading terminal, trade the history, nine games | Paper account (rules, not clicks) and Replay | The games left out |
| Leagues | League: every rule against two plain guesses | |
| Methodology, Sources | Methodology, Sources | |
| Crypto, Careers, Forum, sign-in | none | No counterpart |
