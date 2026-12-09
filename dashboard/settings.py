"""The dashboard's Settings drawer: what's shown, in what order, how big, and how pop-out windows behave.

Everything here runs in the browser. Choices are saved in the browser's localStorage (on this computer only),
so nothing is sent anywhere and the Python side never needs to know about them.
sec_crawler.py pastes these strings into the page template.
"""

# Runs in <head>, before the page draws: read the saved settings first so text size and density
# don't visibly jump after the page loads.
HEAD_JS = r"""<script>
  window.SETTING_DEFAULTS = {
    order: ["ws", "big", "findings", "tape", "crawl", "read", "companies", "compare", "filings", "coverage"],   // section order, top to bottom
    hidden: [],                // sections switched off
    textSize: "m",             // s / m / l
    density: "roomy",          // roomy / compact
    sticky: true,              // keep the section + sector bar on screen while scrolling
    rows: 50,                  // filings shown at a time (0 = all)
    autoplay: true,            // live crawl starts playing on load
    speed: 1, colors: "lime",  // live crawl speed and spider colours
    popSize: "m",              // pop-out window size: s / m / l
    popRemember: true,         // reopen each pop-out window where it was last left
    popReport: false,          // crawler pop-out also takes the paper report with it
    coSort: "default",         // company order: default / findings / due / name
    coView: "cards",           // company view: cards / compact
    folded: [],                // sections folded down to their heading
    pins: [],                  // companies you starred
    findFirst: 6,              // findings shown before "Show all"
    hero: true,                // the big headline and key figures at the top
    charts: true,              // the overview charts above the findings
    chartCols: "auto",         // overview charts per row: auto / 1 / 2 / 3
    popOnTop: false,           // new pop-outs float above other apps (Chrome/Edge, one at a time)
    notify: false,             // a system notification when new filings arrive
    notifyPinned: false,       // ...only for pinned companies
    layout: "terminal",        // terminal (Pixel terminal, the default since 2026-12-09) / tabs (one section at a time) / page (one long scroll)
    termDefault: true,         // marks settings saved after the Pixel terminal became the default (see below)
    termPanes: { l: 260, r: 340, h: 220, lOff: false, rOff: false },   // Pixel terminal: pane widths, dock height, folded sides
    termDock: true,            // Pixel terminal: the bottom dock open
    termDockTab: "tape",       // Pixel terminal: the dock's tab (tape / log)
    termSort: "rank",          // Pixel terminal: watchlist order (rank / t / n)
    termView: "price",         // Pixel terminal chart: price (private page) / fund (quarterly numbers)
    termRange: "1Y",           // Pixel terminal chart: 1Y / 3Y / All
    termMeasure: "Revenue",    // Pixel terminal chart: which quarterly number
    termOver: [],
    crt: false,                // Pixel terminal: scanlines over the screen, like an old monitor
    sounds: false,             // Pixel terminal: short 8-bit beeps on clicks, Start and the results              // Pixel terminal chart: overlays switched on (ma50 ma200 ret vol dd); none at first
    tab: "ws",                 // the tab that was open last
    startTab: "last",          // the tab the page opens on: last / ws / big / findings / filings
    tabCounts: true,           // the numbers on the tabs
    width: "normal",           // page width: normal / wide / full
    motion: true,              // small animations (tab change, hovers); off = none at all
    bpTop: 6,                  // Big picture: companies in "Where to look first"
    bpSince: true,             // Big picture: "new since you last looked"
    bpPinned: true, bpNewest: true, bpGrowth: true, bpPlace: true, bpInsiders: true, bpKinds: true, bpRecent: true, bpEnergy: true, bpHeadlines: true, bpPaper: true,   // its panels
    runEvery: 5,               // Run panel: minutes between checks when "Keep checking" is on
    runNotify: false,          // Run panel: a notification when a run finishes
    theme: "microfiche",       // colour theme (dashboard/themes.py)
    lit: "amber"               // highlight colour: the open tab's lamp, focus rings, "new" badges
  };
  window.SETTINGS = (() => {
    const d = JSON.parse(JSON.stringify(SETTING_DEFAULTS));
    try {
      const saved = JSON.parse(localStorage.getItem("crawler.settings") || "{}");
      // settings saved before the Pixel terminal became the default still say "tabs": move them over once; a layout
      // picked after that (saved with termDefault) is kept
      if (!saved.termDefault) delete saved.layout;
      return Object.assign(d, saved);
    } catch (e) { return d; }
  })();
  // classes on <html> drive the CSS for size, density and the sticky bar
  document.documentElement.dataset.text = SETTINGS.textSize;
  document.documentElement.dataset.density = SETTINGS.density;
  document.documentElement.dataset.sticky = SETTINGS.sticky ? "on" : "off";
  document.documentElement.dataset.hero = SETTINGS.hero ? "on" : "off";
  document.documentElement.dataset.charts = SETTINGS.charts ? "on" : "off";
  document.documentElement.dataset.cols = SETTINGS.chartCols;
  document.documentElement.dataset.layout = SETTINGS.layout;
  document.documentElement.dataset.width = SETTINGS.width;
  document.documentElement.dataset.motion = SETTINGS.motion ? "on" : "off";
  document.documentElement.dataset.crt = SETTINGS.crt ? "on" : "off";
  document.documentElement.dataset.tabcounts = SETTINGS.tabCounts ? "on" : "off";
  // Big picture panels you switched off, as one list the CSS can match ("growth insiders")
  document.documentElement.dataset.bphide = ["Since", "Pinned", "Newest", "Growth", "Place", "Insiders", "Kinds", "Recent", "Energy", "Headlines", "Paper"]
    .filter(k => !SETTINGS["bp" + k]).map(k => k.toLowerCase()).join(" ");
__THEMES_HEAD__
</script>"""

BUTTON_HTML = '<button class="set-btn" id="setBtn" aria-haspopup="dialog" aria-controls="setPanel" title="Settings (,)"><span class="gear" aria-hidden="true"></span>Settings</button>'

# a segmented control: one setting, a few choices
def seg(key, label, choices):
    btns = "".join(f'<button type="button" data-v="{v}">{t}</button>' for v, t in choices)
    return f'<div class="set-row"><span>{label}</span><div class="seg" data-key="{key}" role="group" aria-label="{label}">{btns}</div></div>'

def toggle(key, label, hint=""):
    h = f'<small>{hint}</small>' if hint else ""
    return f'<label class="set-row set-tg"><span>{label}{h}</span><input type="checkbox" data-key="{key}"><i aria-hidden="true"></i></label>'


# the paper predictions are private: page.py puts this toggle in the private page only
PAPER_TOGGLE = toggle("bpPaper", "Paper predictions", "Private page only.")

PANEL_HTML = f"""
<div class="set-scrim" id="setScrim" hidden></div>
<aside class="set-panel" id="setPanel" hidden role="dialog" aria-modal="true" aria-labelledby="setTitle">
  <div class="set-head"><h2 id="setTitle">Settings</h2><button class="set-x" id="setX" aria-label="Close settings">×</button></div>
  <p class="set-sub">Saved in this browser only. Changes apply right away.</p>

  <section class="set-grp"><h3>Quick setups</h3>
    <div class="presets">
      <button type="button" data-preset="full"><b>Everything</b><span>Every section, full size</span></button>
      <button type="button" data-preset="daily"><b>Daily check</b><span>Findings and filings, compact, no charts</span></button>
      <button type="button" data-preset="watch"><b>Watchlist</b><span>Companies first, most findings on top</span></button>
    </div>
    <p class="set-hint" id="presetMsg" role="status">Each one sets several of the options below. Your pins and alerts stay.</p>
  </section>

  <section class="set-grp"><h3>Sections</h3>
    <p class="set-hint">Tick to show. Use the arrows to change the order.</p>
    <ol class="set-secs" id="setSecs"></ol>
  </section>

__THEMES_SETTINGS__
  <section class="set-grp"><h3>Tabs and layout</h3>
    {seg("layout", "Layout", [("tabs", "Tabs"), ("page", "One long page"), ("terminal", "Pixel terminal")])}
    {seg("startTab", "Open on", [("last", "Last tab"), ("ws", "Workspace"), ("big", "Big picture"), ("findings", "Findings"), ("filings", "Filings")])}
    {toggle("tabCounts", "Show counts on the tabs", "They follow the sector filter.")}
    {seg("width", "Page width", [("normal", "Normal"), ("wide", "Wide"), ("full", "Full")])}
    {toggle("motion", "Animations", "Off: nothing slides or fades (the live crawl still moves).")}
    {toggle("crt", "CRT scanlines", "Pixel terminal only: thin lines over the screen, like an old monitor.")}
    {toggle("sounds", "8-bit sounds", "Pixel terminal only: short beeps on clicks, Start and the results screen.")}
  </section>

  <section class="set-grp"><h3>Big picture</h3>
    {seg("bpTop", "Companies to look at first", [("3", "3"), ("6", "6"), ("9", "9"), ("12", "12")])}
    {toggle("bpSince", "New since I last looked", "Findings that weren't there when you last pressed Mark as seen.")}
    {toggle("bpPinned", "My pinned companies")}
    {toggle("bpNewest", "Newest high findings")}
    {toggle("bpGrowth", "Revenue growth by sector")}
    {toggle("bpPlace", "Next to every large company")}
    {toggle("bpInsiders", "Insider buying and selling")}
    {toggle("bpKinds", "Kinds of finding coming up")}
    {toggle("bpRecent", "Recent checks")}
    {toggle("bpEnergy", "Oil and gas")}
    {toggle("bpHeadlines", "Headlines")}
    __PAPER_TOGGLE__
  </section>

  <section class="set-grp"><h3>Run panel</h3>
    <p class="set-hint">Works when the page comes from the crawler's own server (Crawler.command or --serve).</p>
    {seg("runEvery", "Keep checking every", [("5", "5 min"), ("15", "15 min"), ("30", "30 min"), ("60", "1 hour")])}
    {toggle("runNotify", "Notify me when a run finishes", "A system notification, so you can work in another window.")}
  </section>

  <section class="set-grp"><h3>Display</h3>
    {seg("textSize", "Text size", [("s", "Small"), ("m", "Normal"), ("l", "Large")])}
    {seg("density", "Spacing", [("roomy", "Roomy"), ("compact", "Compact")])}
    {toggle("sticky", "Keep the section bar on screen")}
    {toggle("hero", "Show the headline and key figures")}
    {toggle("charts", "Show the overview charts", "The six charts above the findings.")}
    {seg("chartCols", "Charts per row", [("auto", "Auto"), ("1", "1"), ("2", "2"), ("3", "3")])}
  </section>

  <section class="set-grp"><h3>Findings</h3>
    {seg("findFirst", "Shown at first", [("3", "3"), ("6", "6"), ("12", "12"), ("24", "24")])}
  </section>

  <section class="set-grp"><h3>Companies and filings</h3>
    {seg("coView", "Company view", [("cards", "Cards"), ("compact", "Compact")])}
    {seg("coSort", "Sort companies", [("default", "Sector"), ("findings", "Findings"), ("due", "Next due"), ("name", "A–Z")])}
    {seg("rows", "Filings at a time", [("25", "25"), ("50", "50"), ("100", "100"), ("0", "All")])}
  </section>

  <section class="set-grp"><h3>Live crawl</h3>
    {toggle("autoplay", "Start playing when the page opens")}
    {seg("speed", "Speed", [("0.5", "0.5x"), ("1", "1x"), ("2", "2x"), ("4", "4x")])}
    <p class="set-hint">Spider colours (16 of them) are under Colors.</p>
  </section>

  <section class="set-grp"><h3>Alerts</h3>
    {toggle("notify", "Notify me about new filings", "While this page is open. Each filing is announced once.")}
    {toggle("notifyPinned", "Only for pinned companies")}
    <p class="set-hint" id="notifyMsg" role="status"></p>
  </section>

  <section class="set-grp"><h3>Pop-out windows</h3>
    <p class="set-hint">Any section or chart with a ⧉ button can open in its own window.</p>
    {seg("popSize", "New window size", [("s", "Small"), ("m", "Medium"), ("l", "Large")])}
    {toggle("popRemember", "Reopen each window where I left it")}
    <div id="onTopRow">{toggle("popOnTop", "Keep new windows on top of other apps", "One window at a time; the browser picks where it goes. Chrome and Edge only.")}</div>
    {toggle("popReport", "Crawler window brings the report too", "The page and the paper report side by side.")}
    <div class="set-row"><span>Open windows</span><span class="set-open" id="setOpen">None</span></div>
    <div class="set-row"><span>Saved window places</span><button type="button" class="set-small" id="setForget">Forget them</button></div>
  </section>

  <section class="set-grp" id="setKeys"><h3>Keyboard shortcuts</h3>
    <dl class="set-keys">
      <dt><kbd>1</kbd>–<kbd>9</kbd></dt><dd>Open a tab (or jump to a section), in the order shown</dd>
      <dt><kbd>←</kbd> <kbd>→</kbd></dt><dd>Next or previous tab, when a tab has focus</dd>
      <dt><kbd>R</kbd></dt><dd>Open the Run panel</dd>
      <dt><kbd>T</kbd></dt><dd>Open Colors</dd>
      <dt><kbd>/</kbd></dt><dd>Search the filings</dd>
      <dt><kbd>⌘K</kbd> or <kbd>Ctrl K</kbd></dt><dd>Jump to a company, section, sector or kind of finding</dd>
      <dt><kbd>Space</kbd></dt><dd>Pause or play the live crawl (when nothing else has focus)</dd>
      <dt><kbd>,</kbd></dt><dd>Open settings</dd>
      <dt><kbd>?</kbd></dt><dd>Show these shortcuts</dd>
      <dt><kbd>Esc</kbd></dt><dd>Close a panel</dd>
      <dt><kbd>+</kbd> <kbd>−</kbd> <kbd>0</kbd></dt><dd>In a pop-out window: bigger, smaller, normal text</dd>__TERM_KEYS__
    </dl>
  </section>

  <div class="set-foot">
    <button type="button" id="setExport">Save settings to a file</button>
    <label class="set-file"><input type="file" id="setImport" accept=".json,application/json">Load from a file</label>
    <button type="button" id="setReset">Reset to defaults</button>
    <p class="set-hint" id="setMsg" role="status"></p>
  </div>
</aside>
<div class="toast refresh-bar" id="refreshBar" role="status" hidden><span id="refreshMsg">Time to refresh for the latest data.</span>
  <button type="button" id="refreshNow">Refresh now</button><button type="button" id="refreshLater" aria-label="Not now">Later</button></div>
<div class="toast" id="popBlocked" role="status" hidden>The browser blocked the new window. Allow pop-ups for this page, then try again.</div>"""

CSS = r"""
  /* ---- settings drawer ---- */
  .top-right { display:flex; align-items:center; gap:14px; }
  .set-btn { display:inline-flex; align-items:center; gap:7px; background:transparent; color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:5px 11px; font:600 13px var(--sans); cursor:pointer; }
  .set-btn:hover { background:var(--card2); }
  /* the gear: a ring with a dot, drawn in CSS so it needs no icon font */
  .gear { width:13px; height:13px; border-radius:50%; border:2px dotted var(--text); box-shadow:inset 0 0 0 2px var(--bg), inset 0 0 0 4px var(--text); }
  .set-scrim { position:fixed; inset:0; z-index:60; background:rgba(5,10,15,.55); }
  .set-scrim[hidden], .set-panel[hidden] { display:none; }
  .set-panel { position:fixed; z-index:61; top:0; right:0; bottom:0; width:min(400px, 100vw); overflow-y:auto; background:var(--card); border-left:1px solid var(--line2);
               box-shadow:-24px 0 48px rgba(0,0,0,.35); padding:18px 20px 24px; animation:slidein .22s ease; }
  @keyframes slidein { from { transform:translateX(30px); opacity:0; } }
  .set-head { display:flex; justify-content:space-between; align-items:center; }
  .set-x { background:transparent; border:0; color:var(--dim); font-size:26px; line-height:1; cursor:pointer; padding:2px 6px; border-radius:6px; }
  .set-x:hover { color:var(--text); background:var(--card2); }
  .set-sub { margin:2px 0 6px; color:var(--dim); font-size:12.5px; }
  .set-grp { border-top:1px solid var(--line); padding:14px 0 6px; margin-top:10px; }
  .set-grp h3 { margin:0 0 8px; font:700 14px var(--head); }
  .set-hint { margin:-4px 0 8px; color:var(--faint); font-size:12px; }
  .set-row { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:6px 0; font-size:13px; }
  .set-row > span:first-child { color:var(--dim); } .set-row small { display:block; color:var(--faint); font-size:11.5px; }
  .seg { display:inline-flex; border:1px solid var(--line2); border-radius:8px; overflow:hidden; flex:none; }
  .seg button { background:transparent; color:var(--dim); border:0; border-left:1px solid var(--line2); padding:5px 10px; font:600 12px var(--sans); cursor:pointer; display:inline-flex; align-items:center; gap:5px; }
  .seg button:first-child { border-left:0; }
  .seg button:hover { color:var(--text); background:var(--card2); }
  .seg button.on { background:var(--text); color:var(--bg); }
  .set-row:has(.seg[data-key=colors]) { flex-direction:column; align-items:flex-start; gap:6px; }   /* four swatches need the full width */ .swi { display:inline-block; width:14px; height:10px; border-radius:3px; }
  /* a switch built from a real checkbox, so keyboard and screen readers work */
  .set-tg { cursor:pointer; position:relative; }
  .set-tg input { position:absolute; opacity:0; width:1px; height:1px; }
  .set-tg i { flex:none; width:34px; height:20px; border-radius:999px; background:var(--line2); position:relative; transition:background .15s; }
  .set-tg i::after { content:""; position:absolute; top:3px; left:3px; width:14px; height:14px; border-radius:50%; background:var(--dim); transition:transform .15s, background .15s; }
  .set-tg input:checked + i { background:var(--accent); } .set-tg input:checked + i::after { transform:translateX(14px); background:#fff; }
  .set-tg input:focus-visible + i { outline:2px solid var(--act); outline-offset:2px; }
  .set-secs { list-style:none; margin:0; padding:0; border:1px solid var(--line); border-radius:var(--r-sm); }
  .set-secs li { display:flex; align-items:center; gap:10px; padding:7px 8px 7px 10px; border-top:1px solid var(--line); font-size:13.5px; }
  .set-secs li:first-child { border-top:0; }
  .set-secs label { flex:1; display:flex; align-items:center; gap:9px; cursor:pointer; }
  .set-secs input { accent-color:var(--accent); width:15px; height:15px; }
  .set-secs li.off label { color:var(--faint); }
  .set-secs button { background:transparent; border:1px solid var(--line); color:var(--dim); border-radius:6px; width:26px; height:24px; cursor:pointer; font-size:12px; }
  .set-secs button:hover:not(:disabled) { color:var(--text); border-color:var(--line2); }
  .set-secs button:disabled { opacity:.3; cursor:default; }
  .set-open { color:var(--text) !important; text-align:right; font-size:12.5px; }
  .set-foot { border-top:1px solid var(--line); margin-top:12px; padding-top:14px; }
  .presets { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:6px; }
  .presets button { text-align:left; background:var(--bg); color:var(--text); border:1px solid var(--line2); border-radius:var(--r-sm); padding:8px 10px; cursor:pointer; font:inherit; }
  .presets button:hover { border-color:var(--text); }
  .presets b { display:block; font:700 13px var(--head); } .presets span { display:block; color:var(--dim); font-size:11.5px; line-height:1.35; margin-top:2px; }
  .set-foot { display:flex; flex-wrap:wrap; gap:8px; }
  .set-foot .set-hint { flex-basis:100%; margin:4px 0 0; min-height:1em; }
  .set-file { position:relative; display:inline-flex; align-items:center; color:var(--dim); border:1px solid var(--line2); border-radius:8px; padding:7px 14px; font:600 13px var(--sans); cursor:pointer; }
  .set-file:hover, .set-file:focus-within { color:var(--text); }
  .set-file input { position:absolute; inset:0; opacity:0; cursor:pointer; }
  .set-small { background:transparent; color:var(--text); border:1px solid var(--line2); border-radius:6px; padding:3px 9px; font:600 12px var(--sans); cursor:pointer; }
  .set-foot button { background:transparent; color:var(--dim); border:1px solid var(--line2); border-radius:8px; padding:7px 14px; font:600 13px var(--sans); cursor:pointer; }
  .set-foot button:hover { color:var(--text); }

  /* text size: scale everything except the live crawl, whose canvas measures itself in real pixels */
  html[data-text=s] .top, html[data-text=s] .filterbar, html[data-text=s] .blk:not([data-blk=crawl]) { zoom:.9; }
  html[data-text=l] .top, html[data-text=l] .filterbar, html[data-text=l] .blk:not([data-blk=crawl]) { zoom:1.12; }
  /* spacing */
  html[data-density=compact] .sec-h { margin:30px 0 10px; padding-top:12px; }
  html[data-density=compact] .co { padding:10px 12px 9px; }
  html[data-density=compact] .cos, html[data-density=compact] .vgrid { gap:8px; }
  html[data-density=compact] .line { padding:7px 14px; }
  html[data-density=compact] .top { padding:14px 0 10px; } html[data-density=compact] .hero { margin-top:14px; }
  html[data-density=compact] .stat { padding:9px 14px; } html[data-density=compact] .stat b { font-size:24px; }
  html[data-sticky=off] .filterbar { position:static; }
  html[data-hero=off] .hero { display:none; } html[data-hero=off] .top { padding-bottom:10px; }
  html[data-charts=off] .blk .vgrid { display:none; }   /* only on the page: a chart popped into its own window stays */
  html[data-cols="1"] .vgrid { grid-template-columns:minmax(0, 1fr); }
  html[data-cols="2"] .vgrid { grid-template-columns:repeat(2, minmax(0, 1fr)); }
  html[data-cols="3"] .vgrid { grid-template-columns:repeat(3, minmax(0, 1fr)); }
  @media (max-width:760px) { html[data-cols] .vgrid { grid-template-columns:minmax(0, 1fr); } }   /* phones: one column whatever the setting */
  .blk[hidden] { display:none !important; }

  /* companies, compact: name, due date and finding count only, more per row */
  .cos.compact { grid-template-columns:repeat(auto-fill, minmax(210px, 1fr)); gap:8px; }
  .cos.compact .tl-wrap, .cos.compact .dl small { display:none; }
  .cos.compact .co { padding:10px 12px; }
  .cos.compact .dl { margin:6px 0 0; }
  .cos.compact .co-top .sec { display:none; }

  /* pop-out buttons and windows */
  .sec-h > p { margin-left:auto !important; } .sec-h .pop-btn { align-self:center; }
  .pop-btn { background:transparent; color:var(--dim); border:1px solid var(--line); border-radius:7px; width:28px; height:26px; font-size:14px; line-height:1; cursor:pointer; flex:none; }
  .pop-btn:hover { color:var(--text); border-color:var(--line2); background:var(--card2); }
  .vcard { position:relative; } .vcard figcaption { padding-right:34px; }
  .pop-chart { position:absolute; top:12px; right:12px; }
  @media (max-width:620px) { body:not(.popwin) .pop-btn { display:none; } }   /* phones have no room for separate windows */
  .pop-ph { margin:14px 0; } .pop-ph b { color:var(--text); }
  .pop-ph button { margin-left:4px; } .pop-ph .ph-show { background:transparent; color:var(--text); border:1px solid var(--line2); }
  .set-open button { margin-left:6px; background:transparent; color:var(--text); border:1px solid var(--line2); border-radius:6px; padding:2px 8px; font:600 12px var(--sans); cursor:pointer; }
  .toast { position:fixed; z-index:70; left:50%; bottom:22px; transform:translateX(-50%); background:var(--text); color:var(--bg); font-weight:600; font-size:13px; padding:10px 16px; border-radius:9px; box-shadow:0 10px 30px rgba(0,0,0,.4); }
  .toast[hidden] { display:none; }
  body.popwin-part { background:var(--bg); overflow:auto; }
  .pw-bar { position:sticky; top:0; z-index:30; display:flex; align-items:center; gap:10px; padding:8px 14px; background:color-mix(in srgb, var(--bg) 92%, transparent); backdrop-filter:blur(8px); border-bottom:1px solid var(--line); font-size:13px; }
  .pw-bar b { font:700 14px var(--head); } .pw-sp { flex:1; }
  .pw-back { background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:6px 12px; font:700 12.5px var(--sans); cursor:pointer; }
  .pw-main { padding:6px 18px 30px; }
  .pw-main > .vcard { border:0; background:transparent; padding:8px 4px; } .pw-main > .vcard .pop-btn, .pw-main .sec-h .pop-btn { display:none; }
  .pw-main .sec-h { margin-top:8px; border-top:0; padding-top:4px; }
  .pw-main > .vcard svg { display:block; width:auto; max-width:100%; max-height:calc(100vh - 170px); margin:0 auto; }   /* a popped chart fits the window */
  .pop-ph .ph-back { background:var(--text); color:var(--bg); }
  .dd-pop { position:absolute; right:60px; top:10px; height:36px; padding:0 12px; border-radius:8px; background:none; border:1px solid var(--line2); color:var(--text); font:600 12.5px var(--sans); cursor:pointer; }
  .dd-pop:hover { background:var(--card2); }
  .dd-inner .dd-head { padding-right:190px; }
  @media (max-width:620px) { .dd-pop { display:none; } .dd-inner .dd-head { padding-right:48px; } }
  .dd-win .vz .dim { opacity:1; } .dd-win .vtable tr.dim { display:table-row; }   /* the main page's filters don't apply inside a company's own window */
  .dd-win .dd-head { padding-right:0; }

  /* on the page, the spider colours live in Settings, so the crawl's bar fits on one line; a popped-out crawler keeps them */
  body:not(.popwin) .sbar .sw { display:none; }
  .sbar { gap:5px; } .sbar button { padding:4px 8px; }
  /* the four speeds read as one choice: joined into a single group */
  .sbar .sp { border-radius:0; margin-left:-6px; } .sbar .sp[data-s="0.5"] { border-radius:7px 0 0 7px; margin-left:0; } .sbar .sp[data-s="4"] { border-radius:0 7px 7px 0; }
  .sbar .sp.on { position:relative; z-index:1; }
  /* LIVE sits on the document's corner like a broadcast tag, so the controls fit on one line */
  .doc-wrap { position:relative; }
  .sbar .live { position:absolute; top:10px; right:22px; z-index:6; background:rgba(5,6,7,.78); border:1px solid #3a1f22; border-radius:6px; padding:2px 7px; }
  /* the crawler window with the report beside it */
  body.popwin.withrep { display:grid; grid-template-columns:minmax(0, 1.3fr) minmax(320px, 1fr); }
  body.popwin.withrep .report { border-radius:0; max-height:100vh; height:100vh; min-height:0; }
  .stage.rep-gone .pop-note { grid-column:1 / -1; }

  /* folding a section down to its heading */
  .fold { background:transparent; border:0; color:var(--faint); width:22px; height:22px; margin:0 2px 0 -6px; padding:0; border-radius:6px; cursor:pointer; font-size:15px; line-height:1; transition:transform .15s, color .15s; align-self:center; }
  .fold:hover { color:var(--text); background:var(--card2); }
  .fold::before { content:"▾"; }
  .blk.folded .fold { transform:rotate(-90deg); }
  .blk.folded .sec-h ~ * { display:none !important; }
  .blk.folded .sec-h { margin-bottom:0; }
  .blk.folded + .blk.folded .sec-h { margin-top:14px; }   /* a run of folded sections reads as one tidy list */
  .blk.folded .sec-h h2 { color:var(--dim); }
  .sec-h h2 { display:flex; align-items:center; }
  /* the section bar marks where you are */
  .jump a.on { color:var(--text); background:var(--card2); box-shadow:inset 0 -2px 0 var(--amber); }
  .set-keys { display:grid; grid-template-columns:auto 1fr; gap:7px 14px; margin:0; font-size:13px; }
  .set-keys dt { white-space:nowrap; color:var(--faint); } .set-keys dd { margin:0; color:var(--dim); }
  kbd { display:inline-block; min-width:20px; text-align:center; font:600 11.5px var(--sans); color:var(--text); background:var(--card2); border:1px solid var(--line2); border-bottom-width:2px; border-radius:5px; padding:1px 5px; }

  .refresh-bar { display:flex; align-items:center; gap:10px; background:var(--card2); color:var(--text); border:1px solid var(--line2); padding:8px 10px 8px 16px; }
  .refresh-bar button { background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:6px 12px; font:700 12.5px var(--sans); cursor:pointer; }
  .refresh-bar #refreshLater { background:transparent; color:var(--dim); border:1px solid var(--line2); }

  /* pins */
  .pin { background:transparent; border:0; color:var(--faint); font-size:16px; line-height:1; padding:2px 2px 2px 4px; cursor:pointer; flex:none; border-radius:5px; }
  .pin:hover { color:var(--text); } .pin.on { color:var(--text); }
  .chip.pin-chip[hidden] { display:none; }
  .filterbar .chip { padding:4px 10px; font-size:12.5px; }   /* a bit tighter so all the sectors fit in two rows */
  .filterbar .chips { gap:5px; }

  /* filings: a heading per month, held under the sticky bar while you scroll that month */
  #list { overflow:clip; }   /* clip, not hidden: hidden would stop the month headings from sticking */
  .grp { position:sticky; top:var(--bar-h, 0px); z-index:5; display:flex; justify-content:space-between; align-items:baseline; padding:8px 16px 6px;
         background:var(--card2); border-top:1px solid var(--line); border-bottom:1px solid var(--line); font-size:12.5px; }
  .grp:first-child { border-top:0; }
  .grp b { font:700 13px var(--head); } .grp span { color:var(--dim); font-variant-numeric:tabular-nums; }
  .grp + .row { border-top:0; }
  html[data-sticky=off] .grp { top:0; }

  /* filings: search and paging */
  .ftools { display:flex; flex-wrap:wrap; align-items:center; gap:8px 14px; margin:2px 0 8px; }
  .ftools input { flex:1; min-width:220px; max-width:440px; background:var(--card); color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:7px 11px; font:14px var(--sans); }
  .ftools input:focus { outline:none; border-color:var(--act); }
  .ftools input::placeholder { color:var(--faint); }
  .newonly { background:var(--text); color:var(--bg); border:0; border-radius:999px; padding:5px 12px; font:600 12.5px var(--sans); cursor:pointer; }
  .newonly[hidden] { display:none; }
  #fCount { color:var(--dim); font-size:12.5px; font-variant-numeric:tabular-nums; }
"""

JS = r"""
  // ---- settings: apply the saved choices and keep them in step with the drawer ----
  const S = window.SETTINGS;
  const BLOCKS = { ws: "Workspace", big: "Big picture", findings: "Findings", tape: "Tape", crawl: "Live crawl", read: "Read a document", companies: "Companies", compare: "Compare", filings: "Filings", coverage: "Coverage" };
  const ANCHOR = { ws: "#workspace", big: "#bigPicture", findings: "#findings", tape: "#tapeSec", crawl: "#stageWrap", read: "#readDoc", companies: "#companies", compare: "#compareSec", filings: "#filingsSec", coverage: "#coverageSec" };
  const saveSettings = () => { try { localStorage.setItem("crawler.settings", JSON.stringify(S)); } catch (e) {} };
  // tidy what was saved: only sections this page has, each once, and every section somewhere in the order;
  // and only pins for companies still on the watch list (the list in sec_crawler.py can change)
  S.order = [...new Set(S.order.filter(k => BLOCKS[k]))];
  // a section added since the order was saved goes in its default place (after the one before it), not at the bottom
  const DEF_ORDER = window.SETTING_DEFAULTS.order;
  DEF_ORDER.forEach((k, i) => {
    if (S.order.includes(k)) return;
    const prev = DEF_ORDER.slice(0, i).reverse().find(p => S.order.includes(p));
    S.order.splice(prev ? S.order.indexOf(prev) + 1 : 0, 0, k);
  });
  // the Workspace is new (December 2026): put it first and open on it once, even for settings saved before it existed
  if (!S.wsIntro) { S.wsIntro = 1; S.order = ["ws", ...S.order.filter(k => k !== "ws")]; S.tab = "ws"; saveSettings(); }
  S.pins = S.pins.filter(tk => document.querySelector(`.co[data-t="${CSS.escape(tk)}"]`));
  PINS.forEach(tk => { if (!S.pins.includes(tk)) PINS.delete(tk); });

  // sections: put them in the saved order, hide the ones switched off, and rebuild the jump links to match
  function layoutBlocks() {
    const host = document.getElementById("blocks");
    const order = S.order;
    order.forEach(k => { const b = host.querySelector(`.blk[data-blk="${k}"]`); if (b) { host.appendChild(b); b.hidden = S.hidden.includes(k); } });
    const nav = document.querySelector(".jump");
    nav.innerHTML = order.filter(k => !S.hidden.includes(k)).map(k => `<a href="${ANCHOR[k]}">${BLOCKS[k]}</a>`).join("");
    if (typeof spy === "function") requestAnimationFrame(spy);
    if (typeof paused !== "undefined" && S.hidden.includes("crawl") && !paused) document.getElementById("sbPause").click();   // no point animating what you can't see
  }
  // "Watch the crawler read it" and "Run the crawler" need the crawl section visible
  window.showBlock = k => {
    if (S.hidden.includes(k)) { S.hidden = S.hidden.filter(x => x !== k); saveSettings(); layoutBlocks(); drawSecList(); }
    if (S.folded.includes(k)) { S.folded = S.folded.filter(x => x !== k); saveSettings(); drawFolds(); }
    if (k === "crawl" && paused) document.getElementById("sbPause").click();   // you asked to watch, so play
  };

  function drawSecList() {
    const ol = document.getElementById("setSecs");
    const order = S.order;
    ol.innerHTML = order.map((k, i) => `<li class="${S.hidden.includes(k) ? "off" : ""}"><label><input type="checkbox" data-sec="${k}" ${S.hidden.includes(k) ? "" : "checked"}>${BLOCKS[k]}</label>
      <button type="button" data-up="${k}" ${i === 0 ? "disabled" : ""} aria-label="Move ${BLOCKS[k]} up">↑</button>
      <button type="button" data-down="${k}" ${i === order.length - 1 ? "disabled" : ""} aria-label="Move ${BLOCKS[k]} down">↓</button></li>`).join("");
  }
  document.getElementById("setSecs").addEventListener("click", ev => {
    const up = ev.target.dataset.up, down = ev.target.dataset.down;
    if (!up && !down) return;
    const k = up || down, i = S.order.indexOf(k), j = up ? i - 1 : i + 1;
    [S.order[i], S.order[j]] = [S.order[j], S.order[i]];
    saveSettings(); layoutBlocks(); drawSecList();
    document.querySelector(`#setSecs [data-${up ? "up" : "down"}="${k}"]`)?.focus();   // keep focus on the arrow you pressed
  });
  document.getElementById("setSecs").addEventListener("change", ev => {
    const k = ev.target.dataset.sec; if (!k) return;
    S.hidden = ev.target.checked ? S.hidden.filter(x => x !== k) : [...S.hidden, k];
    if (ev.target.checked && k === "crawl" && paused && S.autoplay) document.getElementById("sbPause").click();
    saveSettings(); layoutBlocks(); drawSecList();
  });

  // each setting: what to do when it changes
  const APPLY = {
    textSize: v => document.documentElement.dataset.text = v,
    density: v => document.documentElement.dataset.density = v,
    hero: v => document.documentElement.dataset.hero = v ? "on" : "off",
    charts: v => document.documentElement.dataset.charts = v ? "on" : "off",
    chartCols: v => document.documentElement.dataset.cols = v,
    findFirst: () => filterFindings(),
    sticky: v => { document.documentElement.dataset.sticky = v ? "on" : "off"; document.documentElement.style.setProperty("--bar-h", barH() + "px"); },
    rows: () => { rowLimit = pageSize(); apply(); },
    speed: v => document.querySelector(`.sp[data-s="${v}"]`)?.click(),
    colors: v => document.querySelector(`.sw[data-c="${v}"]`)?.click(),
    coSort: () => typeof arrangeCompanies === "function" && arrangeCompanies(),
    coView: () => typeof arrangeCompanies === "function" && arrangeCompanies(),
    crt: v => document.documentElement.dataset.crt = v ? "on" : "off",
  };
  const asValue = (key, raw) => typeof SETTING_DEFAULTS[key] === "number" ? +raw : raw;
  function drawControls() {
    $$(".seg[data-key]").forEach(g => g.querySelectorAll("button").forEach(b => b.classList.toggle("on", String(S[g.dataset.key]) === b.dataset.v)));
    $$(".set-panel input[data-key]").forEach(i => i.checked = !!S[i.dataset.key]);
  }
  $$(".seg[data-key]").forEach(g => g.addEventListener("click", ev => {
    const b = ev.target.closest("button"); if (!b) return;
    const k = g.dataset.key; S[k] = asValue(k, b.dataset.v);
    saveSettings(); drawControls(); APPLY[k] && APPLY[k](S[k]);
  }));
  $$(".set-panel input[data-key]").forEach(i => i.addEventListener("change", () => {
    S[i.dataset.key] = i.checked; saveSettings(); APPLY[i.dataset.key] && APPLY[i.dataset.key](i.checked);
  }));
  // the crawl's own speed and colour buttons also update the saved choice
  $$(".sp").forEach(b => b.addEventListener("click", () => { S.speed = +b.dataset.s; saveSettings(); drawControls(); }));
  $$(".sw").forEach(b => b.addEventListener("click", () => { S.colors = b.dataset.c; saveSettings(); drawControls(); }));
  // put a whole set of choices in place at once (Reset and the quick setups); pinned companies are kept
  function applyAll(changes) {
    const keep = { pins: S.pins, notify: S.notify, notifyPinned: S.notifyPinned };   // your pins and alerts aren't part of a layout
    Object.assign(S, JSON.parse(JSON.stringify(SETTING_DEFAULTS)), changes, keep);
    saveSettings(); drawControls(); drawSecList(); layoutBlocks(); drawFolds();
    Object.keys(APPLY).forEach(k => APPLY[k](S[k]));
    const crawlOn = !S.folded.includes("crawl") && !S.hidden.includes("crawl");
    if (paused && S.autoplay && crawlOn) document.getElementById("sbPause").click();
  }
  const PRESETS = {
    full: {},
    daily: { hero: false, charts: false, density: "compact", folded: ["crawl", "read"], findFirst: 12, coView: "compact", rows: 100 },
    watch: { order: ["companies", "big", "findings", "filings", "crawl", "read"], coSort: "findings", coView: "compact", hidden: ["read"], folded: ["crawl"], charts: false },
  };
  $$("[data-preset]").forEach(b => b.onclick = () => { applyAll(PRESETS[b.dataset.preset]); document.getElementById("presetMsg").textContent = (`Using "${b.querySelector("b").textContent}". Change anything below to fine-tune it.`); });
  document.getElementById("setReset").onclick = () => { applyAll({}); setMsg("Back to the defaults. Pins and alerts kept."); };

  // opening and closing the drawer
  const setPanel = document.getElementById("setPanel"), setScrim = document.getElementById("setScrim");
  let setReturn = null;
  function openSettings() { setReturn = document.activeElement; drawControls(); drawSecList(); setPanel.hidden = setScrim.hidden = false; document.getElementById("setX").focus(); }
  function closeSettings() { if (setPanel.hidden) return; setPanel.hidden = setScrim.hidden = true; setReturn && setReturn.focus && setReturn.focus(); }
  document.getElementById("setBtn").onclick = openSettings;
  document.getElementById("setX").onclick = closeSettings; setScrim.onclick = closeSettings;
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape") closeSettings();
    if (ev.key === "Tab" && !setPanel.hidden) {   // keep keyboard focus inside the open drawer
      const f = [...setPanel.querySelectorAll("button, input")].filter(x => !x.disabled && x.offsetParent);
      if (ev.shiftKey && document.activeElement === f[0]) { ev.preventDefault(); f[f.length - 1].focus(); }
      else if (!ev.shiftKey && document.activeElement === f[f.length - 1]) { ev.preventDefault(); f[0].focus(); }
    }
  });

  // companies: sort the cards, or switch to a compact grid without the trade timelines
  const coHome = document.getElementById("cos"), coFirst = [...coHome.children];   // the sector order they were drawn in
  const SORTS = {
    default: () => coFirst,
    findings: () => [...coFirst].sort((a, b) => b.dataset.n - a.dataset.n),
    due: () => [...coFirst].sort((a, b) => (a.dataset.due || "9999").localeCompare(b.dataset.due || "9999")),   // ISO dates sort as text; unknown ones go last
    name: () => [...coFirst].sort((a, b) => a.dataset.t.localeCompare(b.dataset.t)),
  };
  window.arrangeCompanies = () => {
    const list = (SORTS[S.coSort] || SORTS.default)();
    // pinned companies first, each group keeping the chosen order
    [...list.filter(c => PINS.has(c.dataset.t)), ...list.filter(c => !PINS.has(c.dataset.t))].forEach(c => coHome.appendChild(c));
    coHome.classList.toggle("compact", S.coView === "compact");
  };

  // ---- pop-out windows: any section or chart can move into its own window and back ----
  const POP_SIZES = { s: [640, 560], m: [960, 760], l: [1280, 900] };
  const popKey = k => "crawler.pop." + k;
  // window.open's size and place: where you left this window last time, or the size chosen in Settings
  function popFeatures(k) {
    let [w, h] = POP_SIZES[S.popSize] || POP_SIZES.m;
    const n = Object.keys(PARTS).length + (popup ? 1 : 0);
    let pos = `,left=${screenX + 60 + n * 40},top=${screenY + 60 + n * 40}`;   // new windows step down and right, so they don't hide each other
    try {
      const saved = S.popRemember && JSON.parse(localStorage.getItem(popKey(k)) || "null");
      if (saved) { w = saved.w; h = saved.h; pos = `,left=${saved.x},top=${saved.y}`; }
    } catch (e) {}
    return `width=${w},height=${h}${pos}`;
  }
  function rememberPop(k, w) {
    try { if (!w.closed) localStorage.setItem(popKey(k), JSON.stringify({ x: w.screenX, y: w.screenY, w: w.innerWidth, h: w.innerHeight, zoom: w.document.body.dataset.zoom || 1 })); } catch (e) {}
  }
  const savedZoom = k => { try { return +(JSON.parse(localStorage.getItem(popKey(k)) || "{}").zoom) || 1; } catch (e) { return 1; } };
  // a fresh window with this page's styles, ready to receive a piece of the page
  function blankWindow(k, title) {
    const w = window.open("", "crawler_" + k, popFeatures(k));
    if (!w) return null;
    w.document.open();
    w.document.write('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>' + esc(title) + ' · Crawler</title><link rel="icon" type="image/svg+xml" href="' + (document.querySelector('link[rel=icon]') || {}).href + '"></head><body></body></html>');
    w.document.close();
    w.document.head.appendChild(w.document.importNode(document.querySelector("style"), true));
    w.document.documentElement.style.cssText = document.documentElement.style.cssText;   // theme and spider colours
    w.document.documentElement.dataset.scheme = document.documentElement.dataset.scheme || "dark";
    return w;
  }
  // a window that floats above other apps (the browser's Document Picture-in-Picture). Chrome and Edge have it;
  // it allows one such window at a time and chooses its position, so only its size is remembered.
  const canOnTop = "documentPictureInPicture" in window;
  if (!canOnTop) document.getElementById("onTopRow").hidden = true;
  async function onTopWindow(k, title) {
    const [w0, h0] = POP_SIZES[S.popSize] || POP_SIZES.m;
    let size = { width: w0, height: h0 };
    try { const sv = S.popRemember && JSON.parse(localStorage.getItem(popKey(k)) || "null"); if (sv) size = { width: sv.w, height: sv.h }; } catch (e) {}
    try {
      const w = await documentPictureInPicture.requestWindow(size);
      const d = w.document;
      d.title = title + " · Crawler"; d.documentElement.lang = "en";
      d.head.appendChild(d.importNode(document.querySelector("style"), true));
      d.documentElement.style.cssText = document.documentElement.style.cssText;
      d.documentElement.dataset.scheme = document.documentElement.dataset.scheme || "dark";
      return w;
    } catch (e) { return null; }   // refused (for example, no click just happened): the caller says so
  }
  // the window for a pop-out: floating on top if that's the setting and the browser can, an ordinary one otherwise.
  // Both are asked for straight away, inside the click, because browsers only open windows in response to one.
  window.getWindow = (k, title) => S.popOnTop && canOnTop ? onTopWindow(k, title) : Promise.resolve(blankWindow(k, title));

  // things the main page does with document-wide listeners, repeated inside the pop-out
  function wirePopup(w) {
    const d = w.document, tip = d.createElement("div");
    tip.className = "vtip"; d.body.appendChild(tip);
    d.addEventListener("mousemove", ev => {
      const el = ev.target.closest && ev.target.closest("[data-tip]");
      if (!el) { tip.style.opacity = 0; return; }
      tip.textContent = el.dataset.tip; tip.style.opacity = 1;
      tip.style.left = Math.min(ev.clientX + 14, w.innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = (ev.clientY + 14) + "px";
    });
    // a deep dive opens on the main page, which is where its panel lives
    d.addEventListener("click", ev => {
      const b = ev.target.closest(".co-deep, .fd-t, [data-deep]");
      if (b) { ev.preventDefault(); ev.stopPropagation(); openDeep(b.dataset.t || b.textContent.trim()); window.focus(); }
    }, true);
    d.addEventListener("keydown", ev => {
      if (ev.target.closest && ev.target.closest("input, textarea")) return;   // typing in the search box
      if (ev.key === "Escape" && ev.target === d.body) w.close();
      // + and - change the text size, 0 puts it back (the same as the A− / A+ buttons in the window's bar)
      const z = { "+": "1", "=": "1", "-": "-1", "0": "0" }[ev.key];
      if (z && !ev.metaKey && !ev.ctrlKey) { const b = d.querySelector(`.pw-zoom [data-z="${z}"]`); if (b) { ev.preventDefault(); b.click(); } }
    });
  }

  const PARTS = {};   // what's popped out: key -> { w, el, ph, title }
  // home = false: the element was made for the window (a deep dive), so there's no spot on the page to return it to
  async function popOutPart(k, el, title, home = true) {
    if (PARTS[k]) { PARTS[k].w.focus(); return; }
    const w = await getWindow(k, title);
    if (!w) { alertBlocked(); return; }
    const d = w.document;
    d.body.className = "popwin popwin-part";
    d.body.innerHTML = `<div class="pw-bar"><b>${esc(title)}</b><span class="pw-sp"></span>
      <div class="seg pw-zoom" role="group" aria-label="Text size"><button type="button" data-z="-1" aria-label="Smaller">A−</button><button type="button" data-z="0" aria-label="Reset size">100%</button><button type="button" data-z="1" aria-label="Larger">A+</button></div>
      <button type="button" class="pw-back">${home ? "Put back on the page" : "Close"}</button></div><main class="pw-main"></main>`;
    // a placeholder keeps its spot on the page
    const ph = document.createElement("div");
    ph.className = "pop-note pop-ph"; ph.dataset.pop = k;
    ph.innerHTML = `<span><b>${esc(title)}</b> is open in its own window.</span><span><button type="button" class="ph-show">Show window</button> <button type="button" class="ph-back">Put it back</button></span>`;
    if (home) el.before(ph);
    d.querySelector(".pw-main").appendChild(d.adoptNode(el));
    PARTS[k] = { w, el, ph: home ? ph : null, title }; POPWINS.add(w);
    // text size inside the window, remembered with its position
    const setZoom = z => { z = Math.min(2, Math.max(.6, Math.round(z * 10) / 10)); d.body.dataset.zoom = z; d.querySelector(".pw-main").style.zoom = z; d.querySelector("[data-z='0']").textContent = Math.round(z * 100) + "%"; };
    setZoom(S.popRemember ? savedZoom(k) : 1);
    d.querySelector(".pw-zoom").onclick = ev => { const z = ev.target.dataset.z; if (z === undefined) return; setZoom(z === "0" ? 1 : +d.body.dataset.zoom + z * .1); rememberPop(k, w); };
    d.querySelector(".pw-back").onclick = () => popInPart(k);
    ph.querySelector(".ph-back").onclick = () => popInPart(k);
    ph.querySelector(".ph-show").onclick = () => w.focus();
    wirePopup(w);
    // inside the window, sticky headings sit under its own toolbar, not the main page's bar
    d.documentElement.style.setProperty("--bar-h", d.querySelector(".pw-bar").offsetHeight + "px");
    w.addEventListener("pagehide", () => popInPart(k));
    w.addEventListener("resize", () => rememberPop(k, w));
    PARTS[k].watch = setInterval(() => { if (w.closed) popInPart(k); else rememberPop(k, w); }, 1000);   // also catches the window being moved
    drawOpenList();
  }
  function popInPart(k) {
    const p = PARTS[k]; if (!p) return;
    delete PARTS[k]; clearInterval(p.watch); POPWINS.delete(p.w);
    rememberPop(k, p.w);
    if (p.ph) p.ph.replaceWith(document.adoptNode(p.el));
    try { if (!p.w.closed) p.w.close(); } catch (e) {}
    drawOpenList();
  }
  function alertBlocked() {
    const n = document.getElementById("popBlocked");
    n.hidden = false; clearTimeout(n.t); n.t = setTimeout(() => n.hidden = true, 6000);
  }
  addEventListener("beforeunload", () => Object.keys(PARTS).forEach(k => { rememberPop(k, PARTS[k].w); try { PARTS[k].w.close(); } catch (e) {} }));

  // a company's deep dive in its own window: open a few to compare companies side by side
  window.openDeepWindow = t => {
    const tpl = _byId("dd-" + t); if (!tpl) return;
    const el = document.createElement("div");
    el.className = "dd-win"; el.appendChild(tpl.content.cloneNode(true));
    popOutPart("dd-" + t, el, t + " deep dive", false);
  };
  document.querySelector(".dd-inner").insertAdjacentHTML("afterbegin",
    '<button type="button" class="dd-pop" title="Open this deep dive in its own window, to compare companies side by side">⧉ Own window</button>');
  document.querySelector(".dd-pop").onclick = () => { const t = document.getElementById("ddPanel").dataset.t; closeDeep(); openDeepWindow(t); };

  // the "Open windows" line in Settings
  function drawOpenList() {
    const names = Object.values(PARTS).map(p => p.title).concat(popup ? ["Live crawl"] : []);
    const el = document.getElementById("setOpen");
    el.innerHTML = names.length ? names.map(esc).join(", ") + ' <button type="button" id="setCloseAll">Close all windows</button>' : "None";
    const all = document.getElementById("setCloseAll");
    if (all) all.onclick = () => { Object.keys(PARTS).forEach(popInPart); if (popup) popIn(); };
  }
  window.drawOpenList = drawOpenList;

  // the ⧉ buttons: on the big sections' headings and on every chart
  const makePopBtn = (label) => { const b = document.createElement("button"); b.type = "button"; b.className = "pop-btn"; b.title = "Open " + label + " in its own window"; b.setAttribute("aria-label", b.title); b.textContent = "⧉"; return b; };
  [["findings", "#findings", "What stands out"], ["companies", "[data-blk=companies]", "Your companies"], ["filings", "[data-blk=filings]", "Filings"]].forEach(([k, sel, title]) => {
    let el = document.querySelector(sel); if (!el) return;
    if (el.classList.contains("blk")) {   // move the section's contents, so its slot (and its place in the order) stays on the page
      const inner = document.createElement("div"); inner.className = "blk-in";
      while (el.firstChild) inner.appendChild(el.firstChild);
      el.appendChild(inner); el = inner;
    }
    const h = el.querySelector(".sec-h"); if (!h) return;
    const b = makePopBtn(title); b.onclick = () => popOutPart(k, el, title);
    h.appendChild(b);
  });
  $$(".vcard").forEach((card, i) => {
    const title = (card.querySelector("figcaption b") || {}).textContent || "Chart";
    const b = makePopBtn(title); b.classList.add("pop-chart"); b.onclick = () => popOutPart("chart" + i, card, title);
    card.prepend(b);
  });
  // a jump link to a section that's in its own window brings that window forward instead
  document.querySelector(".jump").addEventListener("click", ev => {
    const a = ev.target.closest("a"); if (!a) return;
    const k = Object.keys(PARTS).find(k => PARTS[k].w.document.querySelector(a.getAttribute("href")));
    if (k) { ev.preventDefault(); PARTS[k].ph.scrollIntoView({ behavior: "smooth", block: "center" }); PARTS[k].w.focus(); }
  });

  // ---- folding: a section can shrink to its heading; the choice is remembered ----
  function drawFolds() {
    $$(".blk").forEach(b => b.classList.toggle("folded", S.folded.includes(b.dataset.blk)));
    $$(".blk .fold").forEach(f => f.setAttribute("aria-expanded", !f.closest(".blk").classList.contains("folded")));
    // no point animating a folded crawl; unfolding picks up where it was if autoplay is on
    const crawlOff = S.folded.includes("crawl") || S.hidden.includes("crawl");
    if (crawlOff && !paused) document.getElementById("sbPause").click();
  }
  $$(".blk").forEach(b => {
    const h = b.querySelector(".sec-h h2"); if (!h) return;
    const f = document.createElement("button");
    f.type = "button"; f.className = "fold"; f.setAttribute("aria-label", "Fold or unfold " + h.textContent);
    f.onclick = () => {
      const k = b.dataset.blk, was = S.folded.includes(k);
      S.folded = was ? S.folded.filter(x => x !== k) : [...S.folded, k];
      if (was && k === "crawl" && paused && S.autoplay) document.getElementById("sbPause").click();
      saveSettings(); drawFolds();
    };
    h.prepend(f);
  });

  // ---- the section bar marks the section on screen ----
  // the sticky bar's height changes with the window width (the sector chips wrap), so measure it
  const bar = document.querySelector(".filterbar");
  const barH = () => S.sticky ? bar.offsetHeight : 0;
  new ResizeObserver(() => document.documentElement.style.setProperty("--bar-h", barH() + "px")).observe(bar);
  let spyQueued = false;
  function spy() {
    spyQueued = false;
    const blocks = $$(".blk").filter(b => !b.hidden && b.ownerDocument === document);
    let cur = null;
    const line = barH() + 40;   // just under the sticky bar
    blocks.forEach(b => { if (b.getBoundingClientRect().top < line) cur = b.dataset.blk; });
    if (innerHeight + scrollY >= document.body.scrollHeight - 4 && blocks.length) cur = blocks[blocks.length - 1].dataset.blk;   // at the very bottom, the last section
    document.querySelectorAll(".jump a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === ANCHOR[cur]));
  }
  addEventListener("scroll", () => { if (!spyQueued) { spyQueued = true; requestAnimationFrame(spy); } }, { passive: true });

  // ---- keyboard shortcuts (ignored while typing in a box) ----
  document.addEventListener("keydown", ev => {
    const el = ev.target, typing = el.closest && el.closest("input, textarea, select, [contenteditable]");
    if (typing || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    const key = ev.key === "/" && ev.shiftKey ? "?" : ev.key;   // some keyboards report Shift+/ as "/"
    if (!setPanel.hidden && key !== "?" && key !== ",") return;   // the drawer has its own keys
    const links = [...document.querySelectorAll(".jump a")];
    if (/^[1-9]$/.test(key) && links[+key - 1]) { ev.preventDefault(); links[+key - 1].click(); }
    else if (key === "/") {
      ev.preventDefault();
      if (S.hidden.includes("filings")) showBlock("filings");
      if (S.folded.includes("filings")) document.querySelector("[data-blk=filings] .fold").click();
      const box = document.getElementById("fq"); box.focus(); if (box.ownerDocument === document) box.scrollIntoView({ block: "center" });
    }
    else if (key === ",") { ev.preventDefault(); setPanel.hidden ? openSettings() : closeSettings(); }
    else if (key === "?") { ev.preventDefault(); if (setPanel.hidden) openSettings(); document.getElementById("setKeys").scrollIntoView({ block: "start" }); }
    else if (key === " " && el === document.body && typeof started !== "undefined" && started && !S.folded.includes("crawl") && !S.hidden.includes("crawl")) { ev.preventDefault(); document.getElementById("sbPause").click(); }
  });

  // ---- keep your place: filters, search and scroll survive a reload (stored for this tab only) ----
  const PLACE = "crawler.place";
  function savePlace() {
    try { sessionStorage.setItem(PLACE, JSON.stringify({ t, f, sct, q, nw: newOnly, rule: typeof fRule !== "undefined" ? fRule : "ALL",
                                                         str: typeof fStr !== "undefined" ? fStr : "ALL", y: scrollY })); } catch (e) {}
  }
  addEventListener("pagehide", savePlace);
  function restorePlace() {
    let p = null;
    try { p = JSON.parse(sessionStorage.getItem(PLACE) || "null"); } catch (e) {}
    if (!p) return;
    if (p.sct === "PINNED" && !PINS.size) p.sct = "ALL";   // the pins were cleared since
    if (p.sct && p.sct !== "ALL" && document.querySelector(`.chip[data-s="${CSS.escape(p.sct)}"]`)) setChip("s", p.sct);   // sector first: it clears the company
    if (p.t && p.t !== "ALL" && document.querySelector(`.co[data-t="${CSS.escape(p.t)}"]`)) setChip("t", p.t);
    if (p.f && p.f !== "ALL" && document.querySelector(`.chip[data-f="${CSS.escape(p.f)}"]`)) setChip("f", p.f);
    if (p.q) { document.getElementById("fq").value = p.q; q = p.q; apply(); }
    if (p.nw) setNewOnly(true);
    if (p.str && p.str !== "ALL" && typeof setStrength === "function") setStrength(p.str);
    if (p.rule && p.rule !== "ALL") document.querySelector(`.rchip[data-r="${CSS.escape(p.rule)}"]`)?.click();
    if (p.y) { history.scrollRestoration = "manual"; scrollTo({ top: p.y, behavior: "instant" }); }
  }

  // ---- the page's own refresh: reload for new data, but not while you're in the middle of something ----
  const refreshMeta = document.querySelector('meta[name="crawler-refresh"]');
  let refreshSnoozed = false;
  function busyWith() {
    const n = Object.keys(PARTS).length + (popup ? 1 : 0);
    if (n) return `Time to refresh for the latest data. Refreshing puts your ${n === 1 ? "pop-out window" : n + " pop-out windows"} back on the page.`;
    if (typeof loaded !== "undefined" && loaded) return "Time to refresh for the latest data. Refreshing clears the document you loaded.";
    if (!setPanel.hidden || !(document.getElementById("ddPanel") || { hidden: true }).hidden) return "wait";
    const a = document.activeElement;
    if (a && a.matches && a.matches("input, textarea") && a.value) return "wait";
    return "";
  }
  function tryRefresh() {
    const why = busyWith();
    if (!why) { savePlace(); location.reload(); return; }
    if (why !== "wait" && !refreshSnoozed) { document.getElementById("refreshMsg").textContent = why; document.getElementById("refreshBar").hidden = false; }
    setTimeout(tryRefresh, 30000);   // look again in half a minute
  }
  if (refreshMeta) setTimeout(tryRefresh, (+refreshMeta.content || 600) * 1000);
  document.getElementById("refreshNow").onclick = () => { savePlace(); location.reload(); };
  document.getElementById("refreshLater").onclick = () => { refreshSnoozed = true; document.getElementById("refreshBar").hidden = true; };

  // ---- pinned companies: a star on each card; pinned ones sort first and get their own filter chip ----
  const pinChip = document.createElement("button");
  pinChip.className = "chip pin-chip"; pinChip.dataset.s = "PINNED";
  pinChip.onclick = () => setChip("s", "PINNED");
  document.querySelector('.filterbar .chip[data-s="ALL"]').after(pinChip);
  function drawPins() {
    pinChip.textContent = `★ Pinned (${PINS.size})`;
    pinChip.hidden = !PINS.size;
    if (!PINS.size && sct === "PINNED") setChip("s", "ALL");   // unpinned the last one while filtering by pins
    $$(".pin").forEach(b => {
      const on = PINS.has(b.dataset.t);
      b.classList.toggle("on", on); b.textContent = on ? "★" : "☆";
      b.setAttribute("aria-pressed", on); b.title = (on ? "Unpin " : "Pin ") + b.dataset.t;
    });
  }
  $$(".co").forEach(c => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "pin"; b.dataset.t = c.dataset.t;
    b.onclick = ev => {
      ev.stopPropagation();   // the card's own click is the ticker filter
      PINS.has(b.dataset.t) ? PINS.delete(b.dataset.t) : PINS.add(b.dataset.t);
      S.pins = [...PINS]; saveSettings(); drawPins(); arrangeCompanies();
      if (sct === "PINNED") apply();
    };
    c.querySelector(".co-top").appendChild(b);
  });
  drawPins();

  // ---- saving settings to a file and loading them back (to move them to another browser, or keep a copy) ----
  const setMsg = m => { document.getElementById("setMsg").textContent = m; };
  document.getElementById("setExport").onclick = () => {
    const blob = new Blob([JSON.stringify(S, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "crawler-settings.json";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    setMsg("Saved as crawler-settings.json in your downloads.");
  };
  document.getElementById("setImport").onchange = ev => {
    const file = ev.target.files[0]; if (!file) return;
    file.text().then(txt => {
      const got = JSON.parse(txt);
      // only take settings this page knows, and only when they're the right kind of value
      const clean = {};
      Object.keys(SETTING_DEFAULTS).forEach(k => {
        const want = SETTING_DEFAULTS[k];
        if (k in got && (Array.isArray(want) ? Array.isArray(got[k]) && got[k].every(x => typeof x === "string") : typeof got[k] === typeof want)) clean[k] = got[k];
      });
      if (!Object.keys(clean).length) throw new Error("no settings in it");
      Object.assign(S, clean); saveSettings();
      setMsg(`Loaded ${Object.keys(clean).length} settings. Reloading the page to apply them…`);
      setTimeout(() => location.reload(), 900);
    }).catch(err => setMsg(`Couldn't load that file: ${err.message}. Pick a file saved from this page.`));
    ev.target.value = "";   // picking the same file again should work too
  };
  document.getElementById("setForget").onclick = () => {
    Object.keys(localStorage).filter(k => k.startsWith("crawler.pop.")).forEach(k => localStorage.removeItem(k));
    setMsg("Window places forgotten. New windows open at the size chosen above.");
  };

  // ---- the headline figures are shortcuts ----
  window.setNewOnly = on => {
    newOnly = on; rowLimit = pageSize();
    document.getElementById("newOnly").hidden = !on;
    apply();
  };
  document.getElementById("newOnly").onclick = () => setNewOnly(false);
  const goTo = k => {
    showBlock(k);
    document.querySelector(ANCHOR[k]).scrollIntoView({ behavior: "smooth" });
  };
  const GO = {
    high: () => {   // straight to the finding cards, below the overview charts
      if (typeof setStrength === "function") setStrength("high");
      showBlock("findings");
      const el = document.querySelector(".rchips");
      if (el.ownerDocument !== document) { goTo("findings"); return; }   // the findings are in their own window
      scrollTo({ top: el.getBoundingClientRect().top + scrollY - barH() - 16, behavior: "smooth" });
    },
    companies: () => goTo("companies"),
    filings: () => goTo("filings"),
    new: () => { setNewOnly(true); goTo("filings"); },
  };
  $$(".stat[data-go]").forEach(b => {
    if (b.dataset.go === "new" && !$$(".row").some(r => r.isNew)) { b.disabled = true; b.title = "No filings are new this check"; return; }
    b.onclick = () => GO[b.dataset.go]();
  });

  // ---- alerts: a system notification for filings the page hasn't announced before ----
  const SEEN = "crawler.notified";
  const notifyMsg = m => document.getElementById("notifyMsg").textContent = m;
  APPLY.notify = on => {
    if (!on) return;
    if (!("Notification" in window)) { notifyMsg("This browser can't show notifications."); S.notify = false; saveSettings(); drawControls(); return; }
    Notification.requestPermission().then(p => {
      if (p === "granted") { markSeen(); notifyMsg("On. You'll hear about filings that arrive from now on."); return; }
      S.notify = false; saveSettings(); drawControls();
      notifyMsg("The browser didn't allow notifications. You can allow them in the site settings, then try again.");
    });
  };
  // filings already on the page count as announced, so turning alerts on doesn't replay old ones
  function markSeen() {
    const acc = $$(".row").filter(r => r.isNew).map(r => r.dataset.acc);
    let seen = []; try { seen = JSON.parse(localStorage.getItem(SEEN) || "[]"); } catch (e) {}
    localStorage.setItem(SEEN, JSON.stringify([...new Set([...seen, ...acc])].slice(-500)));
  }
  function announceNew() {
    if (!S.notify || !("Notification" in window) || Notification.permission !== "granted") return;
    let seen = []; try { seen = JSON.parse(localStorage.getItem(SEEN) || "[]"); } catch (e) {}
    const fresh = $$(".row").filter(r => r.isNew && !seen.includes(r.dataset.acc) && (!S.notifyPinned || PINS.has(r.dataset.t)));
    markSeen();
    if (!fresh.length) return;
    const what = fresh.slice(0, 4).map(r => `${r.dataset.t} ${r.dataset.f}`).join(", ") + (fresh.length > 4 ? `, and ${fresh.length - 4} more` : "");
    const n = new Notification(`${fresh.length} new filing${fresh.length === 1 ? "" : "s"}`, { body: what, tag: "crawler-new" });
    n.onclick = () => { window.focus(); setNewOnly(true); goTo("filings"); n.close(); };
  }

__TABS_JS__
  // start-up: put things where the settings say
  arrangeCompanies();
  layoutBlocks();
  drawFolds();
  restorePlace();
  spy();
  apply();   // draw the first page of filings
  announceNew();
  if (S.speed !== 1) APPLY.speed(S.speed);
  if (S.colors !== "lime") APPLY.colors(S.colors);
  if (!S.autoplay && !paused) document.getElementById("sbPause").click();
__TABS_START__
"""

# the tabs (dashboard/tabs.py) share this file's names, so their code goes inside this file's CSS and JS
from dashboard import tabs as _tabs   # noqa: E402
from dashboard import big_picture as _big   # noqa: E402
from dashboard import themes as _themes   # noqa: E402
from dashboard import terminal as _terminal   # noqa: E402
HEAD_JS = HEAD_JS.replace("__THEMES_HEAD__", _themes.HEAD_JS)
PANEL_HTML = PANEL_HTML.replace("__THEMES_SETTINGS__", _themes.SETTINGS_HTML).replace("__TERM_KEYS__", _terminal.key_help()) + _themes.POP_HTML
BUTTON_HTML = _themes.BUTTON_HTML + " " + BUTTON_HTML   # the Colors button sits just before Settings
CSS = CSS + _themes.CSS
CSS = CSS + _tabs.CSS + _terminal.CSS
JS = JS.replace("__TABS_JS__", _tabs.JS + _big.JS + _themes.JS + _terminal.JS).replace("__TABS_START__", _tabs.START_JS)
