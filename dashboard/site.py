"""
dashboard/site.py: the new page (Stage 1 Step C of docs/quant-plan.md), direction 4 "the web".

One self-contained dashboard.html that opens from disk: a thin top bar (Markets, Research, Data, Tools, Crawler),
hash-routed pages (#companies, #company/NVDA, #lab/risk, ...), the night sky and one spider's web per hub.

Two kinds of page live in it:
  - pages drawn in the browser from one JSON object (dashboard/site_data.py) by dashboard/static/site.js: the hubs,
    Home, Dashboards, Calendar, the Companies web and table, a company's header and tabs, the Lab, the event study,
    the simulated paper account, Data, Methodology and Sources;
  - the sections built in Python before the redesign (findings, insider tape, Big picture, Compare, coverage, the
    Workspace chart, the filings list and the crawler itself), each kept whole in a `.blk` and shown on the page
    that holds it. Their old colour names are mapped onto the design tokens below, so they wear the new look
    without being rewritten, and everything they did still works.
The page fills its placeholders in page.py's write_dashboard().
"""
from pathlib import Path

from dashboard import design

STATIC = Path(__file__).parent / "static"

# the old sections' colour and font names, pointed at the new tokens (dashboard/static/tokens.css)
LEGACY_TOKENS = r"""
html[data-mode=dark] { --card:#0b0c0e; --card2:#141619; --line:var(--rule); --line2:var(--rule2); --dim:var(--muted);
  --accent:var(--up); --red:var(--down); --act:var(--text); --link:var(--silver); --lit:var(--amber); --ink:#0b0c0e; }
html[data-mode=light] { --card:#ffffff; --card2:#eceef0; --line:var(--rule); --line2:var(--rule2); --dim:var(--muted);
  --accent:var(--up); --red:var(--down); --act:var(--text); --link:var(--silver); --lit:var(--amber); --ink:#ffffff; }
:root { --sans:var(--font); --head:var(--font); --r:10px; --r-sm:8px; }
"""


def _read(name):
    try:
        return (STATIC / name).read_text(encoding="utf-8")
    except OSError as ex:   # a missing file must never stop the page
        print(f"Site: couldn't read {name}: {ex}")
        return ""


def css():
    return _read("site.css")


def js():
    return _read("site.js")


# ---------------------------------------------------------------------------------------------------------------
TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" data-mode="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
__REFRESH__
<title>__TITLE__</title>
<link rel="icon" type="image/svg+xml" href="__FAVICON__">
<script>document.documentElement.dataset.mode = new URLSearchParams(location.search).get("mode") || localStorage.getItem("crawler.mode") || "dark";</script>
__SETTINGS_HEAD__
<style>
__DESIGN_CSS__
__LEGACY_TOKENS__
__CRAWLER_CSS__
__FINDINGS_CSS__
__PANELS_CSS__
__SETTINGS_CSS__
__SITE_CSS__
</style>
__VENDOR__</head>
<body>
<canvas id="sky" aria-hidden="true"></canvas>
<a class="skip" href="#app">Skip to the page</a>
<header class="top"><div class="wrap">
  <a class="mark" href="#home" aria-label="SEC Crawler, home"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.2"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2.4"/><path d="M12 2v20M2 12h20M4.9 4.9l14.2 14.2M19.1 4.9L4.9 19.1"/></g></svg>SEC Crawler</a>
  <nav class="main" aria-label="Sections">
    <a href="#markets" data-nav="markets">Markets</a><a href="#research" data-nav="research">Research</a><a href="#data" data-nav="data">Data</a><a href="#tools" data-nav="tools">Tools</a><a href="#crawler" data-nav="crawler">Crawler</a>
  </nav>
  <div class="tools">
    <span class="upd-line">__UPDATED__</span>
    <button type="button" class="search" id="openPal" aria-haspopup="dialog" aria-label="Search" title="Jump to a page or company (⌘K)"><span>Search</span> <kbd>⌘K</kbd></button>
    __RUN_BTN__
    <button type="button" id="modeBtn" data-toggle-mode><span data-mode-label>Light mode</span></button>
    __SETTINGS_BTN__
  </div>
</div></header>
<div class="filterbar" id="secBar" hidden><div class="wrap">
  <nav class="jump" aria-label="Sections" hidden></nav>
  <div class="chips"><span class="fb-label">Sector</span>__CHIPS__</div>
</div></div>
<main class="wrap" id="main">
  <div id="app"></div>
  <div id="blocks">
    <div class="blk" data-blk="ws">__WORKSPACE__</div>
    <div class="blk" data-blk="big">__BIG_PICTURE__</div>
    <div class="blk" data-blk="findings">__FINDINGS__</div>
    <div class="blk" data-blk="tape"><div class="sec-h" id="tapeSec"><h2>Insider tape</h2><p>Every saved open-market buy and sale, newest first. The bar shows the size of each one.</p></div>
      __TAPE__</div>
    <div class="blk" data-blk="crawl">__CRAWL__</div>
    <div class="blk" data-blk="read">__READ__</div>
    <div class="blk" data-blk="companies">__CARDS_BLOCK__</div>
    <div class="blk" data-blk="compare">__COMPARE__</div>
    <div class="blk" data-blk="filings">__FILINGS_BLOCK__</div>
    <div class="blk" data-blk="coverage"><div class="sec-h" id="coverageSec"><h2>Data coverage</h2><p>What each source has saved, and the limits on it.</p></div>
      __COVERAGE__</div>
    __LEAGUE_BLOCK__
  </div>
</main>
<footer class="foot"><div class="wrap">
  <div class="foot-cols">
    <div><h5>Markets</h5><a href="#today">Today</a><a href="#dashboards">Dashboards</a><a href="#calendar">Calendar</a><a href="#companies">Companies</a><a href="#compare">Compare</a></div>
    <div><h5>Research</h5><a href="#notes">Daily note</a><a href="#library">Findings library</a><a href="#study">Event study</a><a href="#chart">Chart of the day</a><a href="#insiders">Insider history</a><a href="#reader">Filing reader</a></div>
    <div><h5>Data</h5><a href="#data">Sources at a glance</a><a href="#coverage">Coverage</a><a href="#filings">Filings</a>__PRICES_LINK__</div>
    <div><h5>Tools</h5><a href="#lab/risk">Risk and correlation</a><a href="#lab/drawdown">Drawdown and volatility</a><a href="#lab/compare">Compare from 100</a>__SIM_LINKS__</div>
    <div><h5>About</h5><a href="#method">Methodology</a><a href="#sources">Sources</a><a href="#crawler">Crawler</a></div>
  </div>
  <div class="foot-legal"><span>__FOOT_SOURCES__</span><span>Says what happened. Not investment advice.</span></div>
</div></footer>
<div class="pal" id="pal" hidden role="dialog" aria-modal="true" aria-label="Jump to"><div class="pal-box">
  <div class="pal-in"><input id="palIn" placeholder="A page, a company or a ticker" aria-label="Search pages and companies" autocomplete="off"></div>
  <ul id="palList" role="listbox"></ul>
  <div class="pal-foot"><span><kbd>↑</kbd><kbd>↓</kbd> to move</span><span><kbd>Enter</kbd> to open</span><span><kbd>Esc</kbd> to close</span></div>
</div></div>
__SETTINGS_PANEL__
__RUN_PANEL__
__SITE_DATA__
<script>
__DESIGN_JS__
__CRAWLER_JS__
__SETTINGS_JS__
__SITE_JS__
</script>
</body></html>"""


def render(parts):
    """parts: placeholder name (without the underscores) -> text. Missing ones become empty."""
    page = TEMPLATE
    for k, v in {"DESIGN_CSS": design.css(), "LEGACY_TOKENS": LEGACY_TOKENS, "SITE_CSS": css(),
                 "DESIGN_JS": design.js(), "SITE_JS": js(), **parts}.items():
        page = page.replace(f"__{k}__", v if v is not None else "", 1)
    return page
