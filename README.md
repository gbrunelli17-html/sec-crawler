<p align="center"><img src="docs/images/icon.svg" width="120" alt="SEC Crawler icon: a spider reading a filing"></p>

<h1 align="center">SEC Crawler</h1>

<p align="center">What stands out in what big companies file with the SEC? A crawler that reads the real filings to find out.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-2BB3A3?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/requests-2BB3A3?style=for-the-badge" alt="requests">
  <img src="https://img.shields.io/badge/HTML%20%2B%20JavaScript-2BB3A3?style=for-the-badge&logo=javascript&logoColor=white" alt="HTML + JavaScript">
  <img src="docs/images/status-in-progress.svg" alt="status: in progress">
  <a href="https://www.sec.gov/search-filings/edgar-application-programming-interfaces"><img src="https://img.shields.io/badge/data-SEC%20EDGAR-D7F542?style=for-the-badge" alt="data: SEC EDGAR"></a>
</p>

<p align="center"><img src="docs/images/dashboard.jpg" alt="The Workspace tab: the watchlist on the left, Boeing's findings flagged on a time axis in the middle with its signal timeline under it, and its findings on the right" width="900"></p>

SEC Crawler is a Python tool that watches 61 big companies across 11 sectors. It reads their SEC filings and some
free outside data, and flags what looks unusual. Each finding has a strength (low, medium or high), the numbers
behind it and a link to the source. Everything shows up on one page, `dashboard.html`, and can also be exported as
Markdown notes.

It says what happened. It doesn't give buy or sell advice, predict prices, or claim one thing caused another.

## Table of contents

- [Quick start](#quick-start)
- [The question](#the-question)
- [What's on the dashboard](#whats-on-the-dashboard)
- [What it found](#what-it-found)
- [How it works](#how-it-works)
- [Data sources](#data-sources)
- [Commands](#commands)
- [Project structure](#project-structure)
- [Limits](#limits)
- [Progress](#progress)
- [About me](#about-me)

## Quick start

You need Python 3 and an internet connection.

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt  # just one library: requests
```

### 2. Say who you are

The SEC asks every program that uses its data to say who is running it. Make a file
called `.env` in the main folder with this line, using your own name and email:

```text
SEC_USER_AGENT=Your Name you@example.com
```

Without it, the crawler stops with a message saying what to add. `.env` is git-ignored, so it never goes into
the repo.

### 3. Run a first check

```bash
python3 sec_crawler.py
```

The first check takes about 10 minutes, because it reads every recent filing. After that, each check only reads
what's new. When it's done, `dashboard.html` opens in your browser. On later runs, the saved dashboard opens
right away and refreshes itself when the check finishes.

### 4. After that: no commands needed

Double-click **`Crawler.command`** in the project folder (Mac). It starts the local server and opens the dashboard.
Press the **Run** button at the top of the page to:

| Button | What it does |
| --- | --- |
| **Check now** | Reads new SEC filings for every company, then reloads the page. A few minutes. |
| **Keep checking** | A switch: checks again every 5 minutes while the server runs (15, 30 or 60 in Settings). |
| **Fill in news** | Asks GDELT for news counts, for up to an hour. No SEC requests. |
| **Rebuild the page** | Works the findings out again from saved data. No internet, a few seconds. |
| **Fill in all news** | Rounds of news fill-in until every company has counts, waiting 20 minutes whenever GDELT refuses. Up to 6 hours; also `python3 sec_crawler.py --news-all`. |
| **Check every day** | Switches macOS's own daily check on or off (the same as `python3 schedule.py install` / `remove`), at the time you pick. It runs even with the page and server closed. |
| **Companies watched** | Add a company (ticker and sector, or a new sector) or remove one with its ×, with Undo. Tickers the SEC doesn't list are refused. Saved to `watchlist.txt`; takes effect from the next check. |
| **Stop** | Stops whatever is running, like Ctrl+C. |

The panel shows what each one prints while it runs. To stop the server, close its Terminal window.
(`python3 sec_crawler.py --serve` does the same as the double-click.)

### Optional: economy numbers

Get a free key at [fredaccount.stlouisfed.org](https://fredaccount.stlouisfed.org),
add it to `.env`, and open the dashboard with `python3 sec_crawler.py --serve`. The key stays in `.env`: the local
server uses it, and the page never sees it.

```text
FRED_API_KEY=your-key
```

## The question

**When a big company files something with the SEC, what in it actually stands out?**

Public companies have to tell the SEC about a lot of things:
- **10-Q / 10-K**: quarterly and annual reports, with the company's numbers.
- **8-K**: news, like earnings, an executive leaving, or a deal.
- **Form 4**: an insider (an executive, director or big owner) buying or selling the company's stock.
- **Form 144**: an insider's notice that they *plan* to sell. It comes before the sale, and the Form 4 comes after.
- **Schedule 13G / 13D**: someone owning more than 5% of the company. A 13G is the short form for owners who
  certify they're passive, like index funds. A 13D is the longer form for everyone else.

That's thousands of filings, and most of them are routine. I wanted a tool that reads every new filing and points
out the few that look unusual, with the numbers to back it up.

## What's on the dashboard

The page has a header with the main counts and the **Run**, **Jump to…** and **Settings** buttons. Under it is a
row of tabs, one per section, and a sector filter that applies to every tab. Each tab shows a count that
follows the filter. Only one tab is on screen at a time. The page opens in the **Pixel terminal** layout, which turns
the Workspace into a game-style screen (below); Settings → Layout → **Tabs** gives the plain look, and **One long page**
puts every section on one scrolling page. The tabs, in order:

1. **Workspace**. The tab the page opens on: one company at a glance. A watchlist on the left (↑/↓ move through
   it, ordered by how much there is to look at), the company's daily price chart in the middle with its findings
   flagged on the dates they happened, and its findings on the right. Under the chart, tabs for its numbers by
   quarter, insiders, owners, news, headlines and filings. Prices come from Tiingo and Finnhub, so they are shown
   on your own copy only; the public copy shows the findings on a time axis instead. Esc on any other tab comes back
   here.
2. **Big picture**. The summary of everything:
   - **New since you last looked**: findings that weren't there when you last pressed **Mark as seen**. The tab
     shows how many (for example "4 new"). On your first visit everything counts as seen. Kept in your browser only.
   - **My pinned companies**: each company you starred (☆ on the Companies tab), with its findings and the
     strongest one.
   - **Where to look first**: the companies where the most stands out. They're ordered by how many independent
     kinds of source lined up, then by high findings, then by medium. Each card shows its strongest finding and a
     source link. With a sector picked, it shows that sector's top six.
   - **Recent checks**: for each of the last 7 days with a check, how many findings turned up for the first time
     (by strength), how many changed strength, and which companies had high ones. Findings that only appeared
     because a rule was changed are counted apart. From the findings log, so it's left off the public copy.
   - **Newest high findings**, newest first.
   - **Across the market**: four panels covering all the watched companies.
     - Each sector's middle revenue growth (teal up, orange down).
     - How many watched companies beat the middle large company on growth and margins (from the SEC's frames).
     - Open-market insider buying and selling over the last 12 months.
     - Which kinds of finding came up in the last 30 days compared with the 30 before.

   It describes what happened. It's not advice, and no FINRA or FRED numbers are used in it.
3. **Findings** ("What stands out"). Overview charts first, then every finding as a card, strongest first. Filter
   by strength, by kind of finding, or by sector. The charts include:
   - where several independent kinds of source line up for a company;
   - **findings by week**: the busiest companies over the last 12 weeks, each square shaded by that week's
     strongest finding. Click a square to open the company;
   - insider trades by week, one row per sector, teal where more was bought and orange where more was sold;
   - each sector's operating margins side by side, against the middle of all large companies;
   - revenue growth by sector, revenue against net income, accounting checks, news and short volume.

   Click a company to open its panel: a findings timeline, quarterly trends, free cash flow, insider trades, who owns 5% or more,
   and where it sits among all large companies.
4. **Insider tape**. Every saved open-market buy and sale across all companies, newest first, in a dense table.
   A bar on each row shows the trade's size on a log scale (each step is 10x more money), since trades run from
   thousands to hundreds of millions of dollars. It follows the sector filter, and **Buys** / **Sales** narrows it
   further.
5. **Live crawl**. A spider walks down a real filing and highlights each line it uses. A report beside it shows
   each number and whether it matched the SEC's data.
6. **Read a document**. Drop in your own filing and watch the spider read it, right in your browser.
7. **Companies**. A card per company with its insider buys and sales over the last year, and when its next
   report is due. Click a card to filter.
8. **Compare**. Pick two companies and see them side by side: the latest report's revenue, net income, operating
   income and margin, and cash (each with its period, and a warning when one covers a year and the other a
   quarter), saved insider trades, findings by strength, and their strongest findings. Nothing new is fetched.
9. **Filings**. Everything saved, newest first, with search and paging.
10. **Data coverage**. What each source has saved, as bars on one time axis, with counts and limits (like the cap
   on saved Form 4s).

**Pixel terminal** (the default layout; change it in Settings → Layout). The Workspace as a dense, multi-pane screen styled like an old game menu.
All other tabs work as usual.
- **Panes**: the watchlist on the left (sort by strongest finding, A–Z or count), a chart in the middle, the
  company's findings on the right, and a dock at the bottom with the insider tape and the run log. Drag the edges to
  resize, fold any of them away; sizes are saved in your browser.
- **The chart**: on your own copy, daily closes with overlays you switch on: 50- and 200-day averages, daily return,
  20-day volatility and drawdown from the high, all worked out in the browser from saved closes. On both copies,
  quarterly revenue, net income, operating margin and free cash flow from the SEC's XBRL data. Timeframes 1Y, 3Y and
  All. A lane under it marks insider buys (▲ teal) and sales (▼ orange), Form 144s, 13G/13D filings and findings,
  each linking to its filing.
- **Rarity**: each finding gets a badge from its strength: Common (low), Rare (medium) or Legendary (high), with
  the rule's own reason for that strength. On your own copy, the rarest new high finding of the latest check is
  the **Legendary drop**. Block meters in the header count the company's findings, how many independent kinds of
  source line up, and which public sources have data for it.
- **Game feel** (your own copy): **▶ Start** on the dock runs a check (the same as the Run panel's Check now), a
  block loading bar shows how far it has got (an estimate from its log), and a **Check complete** screen afterwards
  lists what the findings log gained. **Last check** brings it back. Live crawl stays exactly as it is in the other layouts.
  CRT scanlines and 8-bit sounds (made in the browser) are in Settings, both off until you switch them on.
- **Keys**: `[` and `]` go to the watchlist and the findings, `j`/`k` move through the watchlist, `⇧1`, `⇧3` and
  `A` set the timeframe, `D` shows or hides the dock.
- The pixel font is **Silkscreen** (The Silkscreen Project Authors, SIL Open Font License 1.1), saved in
  `dashboard/vendor/` with its licence and built into the page, so nothing is downloaded when you view it. The
  charts use uPlot (MIT), saved the same way. Two themes suit it: Cartridge (dark) and Handheld (light).

<p align="center"><img src="docs/images/pixel-terminal.jpg" alt="The Pixel terminal layout in the Cartridge theme: the watchlist on the left, Micron's quarterly revenue as a stepped line with insider trades and filings marked under it, and its findings with rarity badges on the right" width="900"></p>

<p align="center"><img src="docs/images/big-picture.jpg" alt="Big picture, across the market: revenue growth by sector, how the watched companies place among all large companies, insider buying and selling, and kinds of finding lately" width="900"></p>

<p align="center"><img src="docs/images/colors.jpg" alt="The Colors picker: 32 dark and light themes, 8 highlight colours and the spider colours, here Night City with a violet highlight" width="900"></p>

<p align="center"><img src="docs/images/charts.jpg" alt="Insider trades by week for each sector, and each sector's operating margins against the middle of all large companies" width="900"></p>

<p align="center"><img src="docs/images/company.jpg" alt="Micron in the Workspace: findings on a time axis, the Numbers tab with revenue, operating margin, diluted shares and free cash flow by quarter, and its findings on the right" width="900"></p>

<p align="center"><img src="docs/images/live-crawl.jpg" alt="The spider reading a real Form 4 from Disney, with each trade matched" width="900"></p>

**Getting around:**
- **Jump to…** (⌘K on a Mac, Ctrl+K elsewhere): type a ticker, a section, a sector or a kind of finding and go
  straight there.
- `1` to `9` open the tabs in order; with a tab focused, the arrow keys move between them. `R` opens the Run
  panel, `/` jumps to the filings search box, `,` opens Settings, and `?` shows all the keys.
- The open tab is in the address (`#filings`, `#big`), so the back button and bookmarks work, and the page
  reopens on the tab you had last.
- **Colors** (top bar, or `T`): 32 themes in the spirit of code-editor themes, 23 dark (Microfiche, Night City,
  Mocha, Vampire, Monolith, Campfire, Solar Dusk, Terminal, Contrast, Cartridge and more) and 9 light (Paper,
  Daylight, Latte, Solar Day, Handheld and more); 8 highlight colours for the lit tab, focus rings and "new" badges; and 16 spider colours for
  the live crawl. Hover to preview, or press **Surprise me**. Buys stay teal, sales orange and high findings amber
  in every theme, and every theme's text passes a contrast test. Pop-out windows follow it.
- **Settings** has these groups:
  - **Tabs and layout**: tabs, one long page or the Pixel terminal, which tab the page opens on, counts on the
    tabs, page width (normal, wide or full), animations on or off, and the Pixel terminal's CRT scanlines and 8-bit
    sounds (both off at first).
  - **Big picture**: how many companies "Where to look first" shows (3 to 12), and which of its panels show.
  - **Run panel**: how often "Keep checking" checks (5, 15, 30 or 60 minutes), and a notification when a run finishes.
- **Settings** also lets you choose which sections show and in what order, pop the findings, companies, filings, live crawl or any chart out into its own window, pin
  companies, and turn on browser alerts for new filings. These choices are saved in your browser only.

**Markdown notes.** Each check also writes one note per company with its latest findings, and one per filing
worth a look. Any notes app can open them. They go into a `notes/` folder by default; set `NOTES_FOLDER` in
`.env` to put them somewhere else, or `NOTES_FOLDER=off` to turn them off. When it updates a company note, it only
changes the part between its own markers (`<!-- crawler:start -->` and `<!-- crawler:end -->`), so anything you
write in the rest of the note is kept.

A weekly note (`Digests/Week of <Monday>.md`) sums up the week: findings dated this week, and from the
findings log what the week's checks first noticed (by strength), which companies had the most, and what changed
strength (old → new). Company names link to their notes.

## What it found

<!-- numbers:start -->
From the checks up to **December 8, 2026**, with 2,653 saved filings from 61 companies (including 553 Form 144s and
310 Schedule 13G / 13D filings):

- **197 findings** stood out: 33 high, 81 medium and 83 low strength.
- In **19 companies**, several independent kinds of source had findings around the same time.
- The crawler has read the actual documents for 1,745 saved filings. In the Form 4s, it checked
  **1,886 trade rows, and every one matched** the shares and price in the SEC's data.
<!-- numbers:end -->

Some of the high-strength findings:

| Company | Date | What happened |
| --- | --- | --- |
| DIS | Nov 18, 2026 | A director sold $39.5M of stock, 103x the median of the company's 23 earlier insider sales |
| BA | Nov 17, 2026 | 3 different insiders bought shares on the open market within 3 weeks, $2.0M in total |
| AXP | Nov 4, 2026 | The chairman and CEO sold $99.4M of stock, 28x the median of the company's 57 earlier insider sales |
| AAPL | Nov 3, 2026 | Inventory grew 154.3% in a year, while quarterly revenue grew 11.7% |
| META | Oct 22, 2026 | Revenue rose 26.1% from a year earlier, while operating income fell 36.8% |
| MU | Oct 9, 2026 | Revenue was up 256.3% from a year earlier, 171 points above the Chips & AI median (+85.5%) |

And some from the newer sources (medium strength):

| Company | Date | What happened |
| --- | --- | --- |
| PLTR | Nov 20, 2026 | Alexander Karp filed notice to sell 585,000 shares (about $85.9M), 10x the median of the company's 12 saved insider sales; no saved Form 4 reports a sale that size yet |
| BRK-B | Nov 17, 2026 | Warren E. Buffett filed a Schedule 13D update: 38.4% of the Class A stock, up from 38.2% in his July filing |
| MU | Dec 7, 2026 | Revenue growth of +345.7% from a year earlier (April-June 2026), the highest of the 784 companies with $1B+ revenue that reported it |

**Big doesn't mean unusual.** A $10M sale is routine at one company and huge at another. That's why the crawler
compares each sale with the same company's other sales, not with a fixed dollar amount.

**Where the documents disagree, it says so.** The crawler doesn't hide a number it couldn't match. It shows
"double-check it" next to that number.

## How it works

Want to follow the code? [docs/how-it-works.md](docs/how-it-works.md) walks through one check, file by file,
in plain words.

```mermaid
flowchart LR
    A[Check the SEC for new filings] --> B[Read each filing's numbers]
    B --> C[Open the real document and find those numbers]
    C --> D[Add news, short selling and all-company data]
    D --> E[Run the rules to find what stands out]
    E --> F[Build the dashboard and Markdown notes]

    classDef step fill:#0B0D0F,stroke:#D7F542,stroke-width:2px,color:#FFFFFF
    class A,B,C,D,E,F step
    linkStyle default stroke:#2BB3A3,stroke-width:2px
```

**How it reads a filing.** The SEC gives each filing's numbers as structured data. The crawler also opens the real
document and finds the line where each number appears, with the page number. Then it checks the line against the
structured data. If they agree, the dashboard shows a ✓. If not, it says to double-check.
For example, for an insider sale it finds:
- the person's name;
- each trade's row, with the date, shares and price;
- any footnote saying the sale was part of a pre-planned selling schedule (a "10b5-1 plan").

**How it decides what stands out.** Each finding comes from a written rule. Some examples:
- an insider sale far bigger than that company's usual insider sales;
- a planned sale (Form 144) that no saved Form 4 has reported yet. The crawler matches each notice to the
  Form 4 with the same number of shares, sold within two weeks of the planned date;
- a Schedule 13D, or a 5%+ owner whose stake moved at least 1 point, crossed over 5%, or fell under it;
- several insiders buying around the same time;
- inventory or money owed to the company (receivables) growing much faster than sales;
- profit margins below the year before for several quarters in a row;
- risk-factor wording that changed between reports;
- a company far from the rest of its sector;
- shares sold short rising or falling 30% or more between two FINRA reports (about the top 1% of changes
  across the watched companies in the latest three months);
- a company in the top or bottom 2% of **all** large companies (revenue of $1B+ in the quarter) on revenue
  growth, operating margin or profit margin. Banks are measured on revenue net of interest expense, the way they
  report it. 58 of the 61 companies are placed; each company panel says why the other three aren't.

The last rule looks for companies where several independent kinds of source (insider trades, 5%+ owners, filing
text, numbers, 8-Ks, news, short selling) all had findings around the same time. Short volume and short interest
count as one kind, so the same story isn't counted twice. Lining up in time is all it means: not a cause, not a
prediction.

A few rules keep it honest:
- **Every finding shows its proof.** Each one has the ticker, the date, one plain sentence, the actual numbers, a
  link to the filing, and a strength (low, medium or high) with the rule that set it.
- **Nothing is made up.** If data is missing, the finding is left out or says it's missing.
- **Owner-wide changes are set aside.** When one owner changes its filings at 10 or more of the watched
  companies at once, that says something about the owner, not about each company, so those aren't findings. In
  March 2026, for example, The Vanguard Group reported 0% at the watched companies, and Vanguard Capital Management
  filed as a new 5%+ owner of them.
- **One broken source doesn't stop the run.** If FINRA, GDELT or FRED fails, it prints one line and carries on.

## Data sources

All of it is free, public and official:

| Source | What it gives |
| --- | --- |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | every filing, plus each company's reported numbers (XBRL) quarter by quarter |
| The filings themselves on SEC.gov | the actual documents the crawler reads, line by line |
| [SEC frames](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | one number for *every* company in one request, used to compare the watched companies with about 780 large ones |
| [SEC Form 13F data sets](https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets) | which big funds held each company at the last two quarters' ends; a finding when the number of funds changes 15%+. CUSIPs from each company's 13G/13Ds and the SEC's [official 13(f) list](https://www.sec.gov/rules-regulations/staff-guidance/official-list-section-13f-securities) |
| [Federal Reserve RSS](https://www.federalreserve.gov/feeds/feeds.htm) | Fed press releases and speeches (titles and links) |
| [EIA API](https://www.eia.gov/opendata/) | oil and natural gas spot prices, crude stocks and gas storage. Optional: needs a free key (`EIA_API_KEY`) |
| [Finnhub](https://finnhub.io/docs/api/company-news) | headlines about the watched companies (titles and links). Optional: needs a free key (`FINNHUB_API_KEY`). Personal use only, never in the public copy |
| [Tiingo](https://www.tiingo.com/documentation/end-of-day) | past daily prices (about a year) for the watched companies. Optional: needs a free key (`TIINGO_API_KEY`). Internal use only, never in the public copy |
| [FINRA short volume](https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data) | daily off-exchange **short volume**. This is not short interest. Personal use only (see below) |
| [FINRA short interest](https://www.finra.org/finra-data/browse-catalog/equity-short-interest) | twice a month: how many shares are sold short and not yet bought back, and how many days of normal trading that is. Personal use only (see below) |
| [GDELT](https://www.gdeltproject.org/) | how much news there is about each company. Only counts are saved, never article text |
| [FRED](https://fred.stlouisfed.org/) | economy numbers like interest rates and unemployment, for context. Optional: needs a free key, and only shows with `--serve` |

None of the downloaded data is stored in this repo. The code pulls it fresh, so anyone can rerun it.

**FINRA data is for personal use only.** FINRA's terms allow personal, non-commercial use and don't allow passing
the data on. The crawler saves it only for the watched companies, on your own computer. None of it is in this repo,
and the public copy of the dashboard (`--public`) leaves it out.

**FRED numbers are never saved.** They aren't in any file, not even on your own computer: no cache, nothing in the
saved findings, the dashboard file or the notes. When you open the dashboard with `--serve`, a small local server
asks FRED for them right then and keeps them in memory until you stop it. The dashboard shows FRED's notice:
*This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.*

I followed the SEC's rules:
- Every request says who is asking (the `SEC_USER_AGENT` line in your private `.env` file).
- The crawler stays under 10 requests a second.
- Each filing is read once and saved, so it's never downloaded again.

## Commands

```bash
# Most days you don't need these: double-click Crawler.command and use the page's Run button.
python3 sec_crawler.py            # check once, then open the dashboard
python3 sec_crawler.py --loop     # keep checking every 5 minutes; the open page refreshes itself
python3 sec_crawler.py --serve    # the dashboard at http://127.0.0.1:8000 with the Run buttons and economy numbers
python3 sec_crawler.py --serve --loop   # the same, with "Keep checking" switched on from the start
python3 sec_crawler.py --rebuild  # rebuild the page from saved data (no internet): the Run panel's "Rebuild"
python3 sec_crawler.py --news     # only fill in news from GDELT (no SEC requests), for up to an hour
python3 sec_crawler.py --public   # a copy for a public website, without FINRA or FRED (docs/public-site.md)
python3 schedule.py install       # on a Mac: run one check every day at 7:00 by itself (status / remove too)
python3 -m findings               # print the findings from saved data, no internet needed
python3 readme_numbers.py         # update the numbers in "What it found" from saved data
python3 check_public.py           # build the public copy and check it for anything private (never uploads)
python3 -m unittest discover tests -v   # run the tests (423 of them, all on made-up data)
```

**`--serve`** runs a small server that only this computer can reach. It hands out the dashboard, the economy
numbers and the Run buttons, nothing else from the folder. Each Run button starts `sec_crawler.py` as its own
program, the same as typing the command, so the check's lock still keeps two checks from running at once (a
scheduled one and one you pressed, for example). Only this page can press them: the server refuses requests
from other websites open in your browser, and a request without the page's random token. What a job prints stays
in the server's memory. Press Ctrl+C to stop it. Opening `dashboard.html` directly still works;
the economy box then just says to use `--serve`. Settings (pins, hidden sections) are kept per address, so the
`--serve` page starts with its own.

**`--public`** builds `public/index.html` from the saved data, with no SEC requests. It's the same dashboard
without FINRA data, FRED numbers or auto-refresh. Before saving, it checks for anything FINRA-specific and stops if
it finds any.

**`check_public.py`** builds that copy and checks it again for anything private (a `.env` value, a personal
email, a `/Users/` path, FINRA, FRED, the Run panel). It never uploads anything: the dashboard isn't hosted
anywhere, on purpose. [docs/public-site.md](docs/public-site.md) says what the copy leaves out.

**`readme_numbers.py`** rewrites only the counts at the top of "What it found" (between two hidden markers in this
README), from the saved data. The example tables are picked by hand.

**Checking every day by itself (Mac).** `python3 schedule.py install` uses macOS's built-in scheduler to run
`python3 sec_crawler.py --daily` every morning at 7:00, or when the Mac wakes up after that. It opens no window;
what it prints goes to `logs/daily.log`. Pick another time with `python3 schedule.py install 6:30`, check on it with
`python3 schedule.py status`, and stop it with `python3 schedule.py remove`. Two checks never ask the SEC at the
same time: if one is already running, the other skips.

**Alerts (Mac).** When a check finds a high-strength finding that wasn't there the check before, a notification
pops up with the company and what happened. The first check ever sends none. Turn them off with `ALERTS=off` in
`.env`. If none appear, allow notifications for "Script Editor" in System Settings → Notifications.

**On your phone, privately.** [docs/phone.md](docs/phone.md): Tailscale's `serve` passes the dashboard to your
own devices only (never `funnel`, which is public), plus one `PHONE_HOST` line in `.env`.

**Changing the companies.** Use **Companies watched** in the Run panel, or edit `watchlist.txt`. A `[Sector]` line starts a group, then one ticker per line.
For a company the news search doesn't know yet, add its name: `ABNB = Airbnb`. Only companies that file 10-Qs and
10-Ks with the SEC work; foreign companies like TSMC file other forms.

**Starting fresh.** Saved data goes into the `data/` folder. Delete it to start over.

## Project structure

```text
sec-crawler/
├── .gitignore                 # keeps .env (secrets) and the saved data out of the repo
├── README.md
├── CLAUDE.md                  # rules for AI coding sessions on this project
├── requirements.txt           # the one library it needs (requests)
├── watchlist.txt              # the companies to watch, by sector: edit this to change them
├── Crawler.command            # double-click (Mac): starts the server and opens the dashboard
├── sec_crawler.py             # run this: checks the SEC, reads the documents, builds the dashboard
├── watchlist.py               # reads watchlist.txt, and adds or removes a company for the Run panel
├── server.py                  # --serve: shows the dashboard on this computer, fresh FRED numbers, the Run buttons
├── schedule.py                # run one check every day by itself (Mac)
├── notes.py                   # exports the Markdown notes
├── readme_numbers.py          # updates the counts in this README's "What it found"
├── check_public.py            # builds the public copy and checks it for anything private (never uploads)
├── envfile.py                 # loads private settings from .env
├── findings/                  # what stands out
│   ├── rules.py               # insider and filing rules, how rare each finding is, the findings list
│   ├── accounting.py          # checks on quarterly numbers
│   ├── convergence.py         # spotting independent sources lining up (runs last)
│   ├── alerts.py              # a Mac notification for new high-strength findings
│   ├── log.py                 # an append-only log of when each finding first appeared (local only)
│   └── __main__.py            # python3 -m findings: print the findings
├── dashboard/                 # the page you look at
│   ├── template.py            # the page itself: layout, styles, the spider and the live crawl
│   ├── workspace.py           # the Workspace tab: watchlist, one company's chart, its findings and panels
│   ├── terminal.py            # the Pixel terminal layout: panes, chart, rarity, meters, Start, keys
│   ├── vendor/                # uPlot (MIT) and the Silkscreen font (SIL OFL 1.1), with their licences
│   ├── view.py                # charts, overview cards, company deep-dive panels
│   ├── settings.py            # settings drawer, pop-out windows, pins, filings search
│   ├── tabs.py                # one section on screen at a time, the tab strip and its counts
│   ├── big_picture.py         # the Big picture tab: where to look first, and across the market
│   ├── compare.py             # the Compare tab: two companies side by side
│   ├── controls.py            # the Run button and panel (asks server.py to run a check)
│   ├── themes.py              # every colour choice: themes, highlights, spider colours
│   ├── tape.py                # the insider tape
│   ├── heatmap.py             # findings by week, per company
│   ├── coverage.py            # what each source has saved
│   └── command_bar.py         # Jump to… (⌘K)
├── sources/
│   ├── sec_documents.py       # reads the actual filing documents line by line and checks the numbers
│   ├── sec_text.py            # the words in filings: press releases, risk factors, red flags
│   ├── xbrl_series.py         # quarter-by-quarter history of each company's numbers
│   ├── news.py                # news volume from GDELT
│   ├── shorts.py              # short volume from FINRA (daily)
│   ├── short_interest.py      # short interest from FINRA (twice a month)
│   ├── macro.py               # economy numbers from FRED (in memory only)
│   ├── frames.py              # one number for every company: where the watched ones sit among all large ones
│   ├── insider_history.py     # the SEC's quarterly insider data sets: three years of Form 4s to compare with
│   └── holdings_13f.py        # big funds' holdings from the SEC's Form 13F data sets
├── tests/                     # 423 tests, all on made-up data
├── docs/
│   ├── how-it-works.md        # a plain-words tour of one check through the code
│   ├── public-site.md         # putting the dashboard online (Vercel): what's left out and why
│   ├── plan-next-stages.md    # the plan, and what was checked about each data source
│   ├── archive/               # older planning notes, kept for the record
│   └── images/                # the icon and screenshots for this README
│
│   made when you run it (not in the repo):
├── data/                      # saved filings, findings, news, short volume and interest, frames
├── logs/                      # what the daily check printed
├── notes/                     # the Markdown notes, unless NOTES_FOLDER in .env says otherwise
├── public/                    # --public: the copy for a public website
├── dashboard.html             # the page you open
└── .env                       # your SEC contact and keys
```

## Limits

- **Insider history covers about three years.** The insider rules compare with the SEC's insider data sets for the
  last 12 quarters plus every Form 4 since; older trades aren't included. The tape and company charts show only the
  Form 4s the daily check saved (all of them since the newest data set, fewer before).
- **News fills in slowly.** GDELT often turns requests away (HTTP 429, too many requests), so news fills in over
  several checks. A company with no news counted yet is shown as not fetched, not as "no news".
  `python3 sec_crawler.py --news` catches up.
- **Short volume is not short interest.** FINRA's daily files cover off-exchange volume only. The twice-a-month
  short interest numbers are a separate source.
- **Not every company can be placed.** 58 of the 61 companies are compared with all large companies; each company
  panel says why the other three aren't.
- **US filers only.** Only companies that file 10-Qs and 10-Ks with the SEC work.
- **Mac-only extras.** The daily schedule and the notifications use macOS. The checks and the dashboard work
  anywhere Python does.
- **Findings are not explanations.** A finding says what's in the filings. Sources lining up in time doesn't mean
  one caused the other.

## Progress

- [x] Watch 61 companies and save their 10-Q, 10-K, 8-K and Form 4 filings
- [x] Pull each report's key numbers and compare them with the period before
- [x] Read insider trades: who, buy or sale, shares, price, total
- [x] Build the dashboard with the spider animation
- [x] Add quarterly history, filing text, news volume, short volume and economy data
- [x] Write the rules that find what stands out, each with a strength
- [x] Spot companies where several sources line up
- [x] Settings, pop-out windows, pins and alerts on the dashboard
- [x] Read the real documents, including Form 4s, and check each line against the SEC's numbers
- [x] Read Form 144 planned-sale notices and match each one to the Form 4 that follows
- [x] Read Schedule 13G / 13D filings: who owns more than 5% of each company, and how that changes
- [x] Compare each company with every large company that reports the same number (SEC "frames" data)
- [x] More charts: an insider-trade calendar, sector side-by-sides, 5%+ owners and the all-company place per company
- [x] Read the Form 4s laid out differently (the older layout Tesla, Deere and Lockheed use)
- [x] Run one check every day by itself, never two at once
- [x] Keep the company list in a plain text file (`watchlist.txt`)
- [x] A Mac notification when a new high-strength finding turns up
- [x] Short interest from FINRA (twice a month), kept separate from daily short volume
- [x] Economy data from FRED, fetched fresh each time through a local server and never saved
- [x] A public copy of the dashboard, ready for Vercel (without FINRA or FRED data)
- [x] An insider tape, a findings-by-week heatmap, a data coverage table and a Jump to… bar
- [ ] Put it online (needs your Vercel account: see docs/public-site.md)
- [ ] Fill in news for every company (GDELT often turns requests away, so it fills in slowly; `--news` catches up)

Built with Python and requests. The dashboard is plain HTML, CSS and JavaScript.

## About me

Built by [Gio Brunelli](https://github.com/gbrunelli17-html), a high school senior interested in economics and data science. I'm building this one stage at a time to learn how to work with real financial data.
