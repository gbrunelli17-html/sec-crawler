"""
dashboard/tabs.py: the sections as tabs, one on screen at a time, instead of one long scroll.

The section bar becomes an index strip: a recessed channel (like the slot of a microfiche reader) where each
section is a frame. The open one lifts to the card surface and gets the lit amber corner from the logo's
microfiche sheet. Settings → Display → Layout → "One long page" brings the old scroll back.

settings.py puts CSS at the end of its own CSS and JS just before its start-up code, so this code shares its
names (S, BLOCKS, ANCHOR, layoutBlocks, drawFolds, spy, saveSettings) and the page's (apply, paused, $$).
"""

CSS = r"""
  /* ---- the index strip (used in both layouts) ---- */
  .jump { position:relative; display:flex; gap:3px; padding:4px; margin-bottom:6px; background:#0a131b;
          border:1px solid var(--line); border-radius:11px; box-shadow:inset 0 1px 3px rgba(0,0,0,.5); }
  .jump a { position:relative; display:flex; align-items:center; gap:7px; padding:7px 13px 7px 15px; border-radius:8px;
            color:var(--dim); font:600 13.5px/1.2 var(--sans); text-decoration:none; white-space:nowrap;
            transition:color .15s, background-color .15s, box-shadow .15s; }
  .jump a:hover { color:var(--text); background:color-mix(in srgb, var(--card2) 55%, transparent); }
  .jump a.on { color:var(--text); background:var(--card2);
               box-shadow:inset 0 1px 0 rgba(255,255,255,.06), 0 1px 0 rgba(0,0,0,.4), 0 4px 12px -4px rgba(0,0,0,.55); }
  /* the lit frame: the same amber cell as the logo, on the open tab only */
  .jump a.on::before { content:""; position:absolute; left:5px; top:5px; width:5px; height:4px; border-radius:1px;
                       background:var(--lit); box-shadow:0 0 6px color-mix(in srgb, var(--lit) 70%, transparent); }
  .jump a:focus-visible { outline:2px solid var(--act); outline-offset:1px; }
  .tab-n { min-width:20px; padding:0 6px; border-radius:999px; text-align:center; font:600 11.5px/18px var(--sans);
           font-variant-numeric:tabular-nums; color:var(--faint); background:color-mix(in srgb, var(--line) 75%, transparent);
           transition:color .15s, background-color .15s; }
  .jump a.on .tab-n { color:var(--text); background:var(--line2); }
  .tab-n.new, .jump a.on .tab-n.new { color:#14100a; background:var(--lit); }
  .tab-n:empty { display:none; }
  /* the strip gets its own row; the sector chips sit on the row under it */
  .filterbar .jump { flex:0 1 auto; max-width:100%; }
  .filterbar .chips { flex-basis:100%; }

  /* the bar casts a shadow once it is holding at the top, so the strip reads as above the page */
  .filterbar { transition:box-shadow .2s, border-color .2s; }
  .filterbar.stuck { box-shadow:0 10px 24px -14px rgba(0,0,0,.75); }
  .bar-mark { height:1px; margin-bottom:-1px; }

  /* ---- tabs layout: one section at a time ---- */
  html[data-layout=tabs] #blocks > .blk:not(.cur) { display:none; }
  html[data-layout=tabs] .fold { display:none; }                     /* nothing to fold when it's the only one */
  html[data-layout=tabs] .panel-h { margin:24px 0 18px; padding-top:0; border-top:0; }
  html[data-layout=tabs] .panel-h h2 { font-size:26px; letter-spacing:-.02em; }
  html[data-layout=tabs] .panel-h p { max-width:62ch; }
  html[data-layout=tabs] #blocks { min-height:60vh; }               /* switching to a short tab doesn't jump the page */
  html[data-layout=tabs][data-density=compact] .panel-h { margin:16px 0 12px; }
  /* a tab you just opened eases in: it answers the click, and shows what changed */
  @keyframes panel-in { from { opacity:0; transform:translateY(5px); } }
  html[data-layout=tabs] .blk.cur.enter { animation:panel-in .2s cubic-bezier(.2, .7, .3, 1); }
  @media (prefers-reduced-motion:reduce) { html[data-layout=tabs] .blk.cur.enter { animation:none; } .jump a, .tab-n { transition:none; } }

  /* ---- choices from Settings → Tabs and layout ---- */
  html[data-width=wide] .wrap { max-width:1600px; }
  html[data-width=full] .wrap { max-width:none; }
  html[data-tabcounts=off] .jump .tab-n:not(.new) { display:none; }
  html[data-motion=off] *, html[data-motion=off] *::before, html[data-motion=off] *::after {
    animation:none !important; transition:none !important; scroll-behavior:auto !important; }
  /* Big picture panels switched off in Settings */
  html[data-bphide~=since] .bp-p-since, html[data-bphide~=pinned] .bp-p-pinned, html[data-bphide~=newest] .bp-p-newest,
  html[data-bphide~=growth] .bp-p-growth, html[data-bphide~=place] .bp-p-place,
  html[data-bphide~=insiders] .bp-p-insiders, html[data-bphide~=kinds] .bp-p-kinds, html[data-bphide~=recent] .bp-p-recent,
  html[data-bphide~=energy] .bp-p-energy, html[data-bphide~=headlines] .bp-p-headlines,
  html[data-bphide~=paper] .bp-p-paper { display:none !important; }

  /* ---- smaller touches across the page ---- */
  html { scrollbar-color:var(--line2) var(--bg); }
  ::-webkit-scrollbar { width:12px; height:12px; }
  ::-webkit-scrollbar-track { background:transparent; }
  ::-webkit-scrollbar-thumb { background:var(--line2); border:3px solid var(--bg); border-radius:999px; }
  ::-webkit-scrollbar-thumb:hover { background:var(--faint); }
  .chip { transition:color .15s, border-color .15s, background-color .15s; }
  .chip:active, .jump a:active, button.stat:active { transform:translateY(1px); }
  button.stat { transition:background-color .15s; }
  .co { transition:border-color .15s, background-color .15s, transform .15s; }
  .co:active { transform:scale(.995); }
  footer { border-top:1px solid var(--line); margin-top:56px; padding-top:18px; color:var(--faint); font-size:12.5px; }

  /* phones: the strip scrolls sideways and fades at the edge so it's clear there's more */
  @media (max-width:760px) {
    .jump { scroll-snap-type:x proximity; scroll-padding:4px;
            mask-image:linear-gradient(90deg, #000 calc(100% - 28px), transparent); }
    .jump a { scroll-snap-align:start; padding:8px 12px 8px 14px; }
    html[data-layout=tabs] .panel-h { margin-top:16px; }
    html[data-layout=tabs] .panel-h h2 { font-size:22px; }
  }

  /* ---- the compact shell (stage 5): with tabs, the big headline becomes one status line and the four numbers a
     slim strip beside it, the same on every tab, so each tab's content starts near the top. "One long page" keeps
     the big header. ---- */
  html:not([data-layout=page]) .top { padding:12px 0 6px; }
  html:not([data-layout=page]) .hero { display:flex; align-items:center; gap:10px 22px; flex-wrap:wrap; margin-top:10px; }
  html:not([data-layout=page]) .hero > div:first-child { flex:1 1 360px; min-width:0; }
  html:not([data-layout=page]) .hero h1 { font-size:15px; line-height:1.35; font-weight:600; letter-spacing:0; margin:0; max-width:none; color:var(--dim); }
  html:not([data-layout=page]) .hero .lede { display:none; }
  html:not([data-layout=page]) .stats { display:flex; border:0; background:none; gap:4px; }
  html:not([data-layout=page]) button.stat, html:not([data-layout=page]) .stat { display:flex; align-items:baseline; gap:6px; padding:4px 10px;
       border:1px solid var(--line); border-radius:999px; background:var(--card); }
  html:not([data-layout=page]) button.stat:hover { border-color:var(--line2); }
  html:not([data-layout=page]) .stat b { display:inline; font:700 14px/1.2 var(--sans); letter-spacing:0; }
  html:not([data-layout=page]) .stat span { font-size:12px; white-space:nowrap; }
  html:not([data-layout=page]) .stat.hl b { color:var(--lit); }
  html:not([data-layout=page]) .filterbar { position:sticky; top:0; z-index:20; background:var(--bg); }
  html[data-layout=tabs] .panel-h h2 { font-size:19px !important; letter-spacing:-.01em; }
  html[data-layout=tabs] .panel-h { margin-top:10px !important; }
  @media (max-width:700px) { html:not([data-layout=page]) .stat span { display:none; } }
"""

JS = r"""
  // ---- tabs: one section on screen at a time (Settings → Layout → "One long page" for the scroll) ----
  const HASH_AT_START = location.hash.slice(1);   // read before anything rewrites the address
  const tabsOn = () => S.layout !== "page";
  const KEY_OF = Object.fromEntries(Object.entries(ANCHOR).map(([k, sel]) => [sel, k]));
  let curTab = null, crawlWasPlaying = false;
  const blkOf = k => document.querySelector(`#blocks > .blk[data-blk="${k}"]`);
  const tabKeys = () => S.order.filter(k => !S.hidden.includes(k) && blkOf(k));
  // each section's first heading is the panel's title in the tabs layout
  $$("#blocks > .blk").forEach(b => { b.id = "blk-" + b.dataset.blk; b.querySelector(".sec-h")?.classList.add("panel-h"); });

  // the numbers on the tabs follow the sector and company filters, like the sections themselves
  function tabCounts() {
    if (!document.querySelector(".jump a[data-k]")) return;
    const shown = sel => $$(sel).filter(el => el.style.display !== "none" && !el.hidden).length;
    const n = {
      findings: (document.getElementById("ftAll") || {}).textContent || "",
      tape: parseInt((document.getElementById("tpCount") || {}).textContent, 10) || "",   // the tape counts its own matches
      companies: shown(".co"),
      filings: $$(".row").filter(r => r.matched).length,
    };
    const fresh = $$(".row").filter(r => r.isNew && r.matched).length;
    document.querySelectorAll(".jump a[data-k]").forEach(a => {
      const k = a.dataset.k;
      a.querySelector(".tab-n").textContent = n[k] === undefined || n[k] === "" ? "" : Number(n[k]).toLocaleString();
      const nw = a.querySelector(".tab-n.new");
      if (nw) nw.textContent = k === "filings" && fresh ? `${fresh} new` : k === "big" && window.bpNewCount ? `${window.bpNewCount} new` : "";
    });
  }

  // turn the jump links into tabs (layoutBlocks rebuilds them whenever the order or the shown sections change)
  function decorateTabs() {
    const nav = document.querySelector(".jump");
    nav.setAttribute("role", tabsOn() ? "tablist" : "navigation");
    nav.querySelectorAll("a").forEach(a => {
      const k = KEY_OF[a.getAttribute("href")]; if (!k) return;
      a.dataset.k = k;
      a.innerHTML = `${BLOCKS[k]}<span class="tab-n"></span>${k === "filings" || k === "big" ? '<span class="tab-n new"></span>' : ""}`;
      a.title = `${BLOCKS[k]} (${tabKeys().indexOf(k) + 1})`;
      if (tabsOn()) { a.setAttribute("role", "tab"); a.id = "tab-" + k; a.setAttribute("aria-controls", "blk-" + k); }
      else { a.removeAttribute("role"); a.removeAttribute("aria-selected"); a.removeAttribute("tabindex"); }
    });
    $$("#blocks > .blk").forEach(b => {
      if (tabsOn()) { b.setAttribute("role", "tabpanel"); b.setAttribute("aria-labelledby", "tab-" + b.dataset.blk); }
      else { b.removeAttribute("role"); b.removeAttribute("aria-labelledby"); }
    });
    tabCounts();
  }

  function showTab(k, opts = {}) {
    if (!tabsOn()) return;
    const keys = tabKeys(); if (!keys.length) return;
    if (!keys.includes(k)) k = keys.includes(curTab) ? curTab : keys[0];
    const was = curTab; curTab = k;
    document.documentElement.dataset.tab = k;   // lets a tab change the page around it (the Workspace hides the big headline)
    $$("#blocks > .blk").forEach(b => {
      const on = b.dataset.blk === k;
      b.classList.toggle("cur", on);
      if (on && was && was !== k) { b.classList.remove("enter"); void b.offsetWidth; b.classList.add("enter"); }
    });
    document.querySelectorAll(".jump a[data-k]").forEach(a => {
      const on = a.dataset.k === k;
      a.classList.toggle("on", on); a.setAttribute("aria-selected", on); a.tabIndex = on ? 0 : -1;
      if (on) a.scrollIntoView({ block: "nearest", inline: "nearest" });   // on a phone the strip scrolls to it
    });
    if (S.tab !== k) { S.tab = k; saveSettings(); }
    if (!(k === "ws" && location.hash.startsWith("#ws/"))) history.replaceState(null, "", "#" + k);   // keep the Workspace's company
    // the live crawl only animates while you can see it, and picks up again when you come back
    if (was === "crawl" && k !== "crawl" && !paused) { crawlWasPlaying = true; document.getElementById("sbPause").click(); }
    if (k === "crawl" && was !== "crawl") {
      requestAnimationFrame(() => dispatchEvent(new Event("resize")));   // it measured itself while hidden
      if (paused && crawlWasPlaying) { crawlWasPlaying = false; document.getElementById("sbPause").click(); }
    }
    // keep the strip where it was: if you had scrolled down, the new tab starts just under the bar
    if (opts.scroll !== false && was && was !== k) {
      const top = document.getElementById("blocks").getBoundingClientRect().top + scrollY - barH() - 6;
      if (scrollY > top) scrollTo({ top, behavior: "instant" });
    }
  }

  // wrap the settings code so it knows about tabs
  const _layoutBlocks = layoutBlocks;
  layoutBlocks = function () { _layoutBlocks(); decorateTabs(); if (tabsOn()) showTab(curTab || S.tab, { scroll: false }); };
  const _drawFolds = drawFolds;
  drawFolds = function () {   // folding is for the long page; tabs show their section whole
    if (!tabsOn()) { _drawFolds(); return; }
    const keep = S.folded; S.folded = []; _drawFolds(); S.folded = keep;
  };
  const _spy = spy;
  spy = function () { if (!tabsOn()) _spy(); };
  // the Big picture follows the sector filter too (its market panels are about every company, so they stay)
  function filterBig() {
    $$(".bp-feed li").forEach(el => el.hidden = !sectorOk(el.dataset.s, el.dataset.t));
    // "Where to look first": the top few in the chosen sector, in the same order
    const box = document.querySelector(".bp-cos"); if (!box) return;
    const top = +S.bpTop || +box.dataset.top, fits = $$(".bp-co").filter(el => sectorOk(el.dataset.s, el.dataset.t));
    $$(".bp-co").forEach(el => el.hidden = true);
    fits.slice(0, top).forEach(el => el.hidden = false);
    $$(".bp-co").forEach(el => el.classList.toggle("bp-lead", el === fits[0]));   // the lit corner on the first one shown
    const more = fits.length - top;
    document.querySelector(".bp-more").textContent = more > 0 ? `${more} more ${more === 1 ? "company has" : "companies have"} findings here: see the Findings and Companies tabs.` : "";
    document.querySelector(".bp-empty").hidden = fits.length > 0;
  }
  const _apply = apply;
  apply = function () { _apply(); filterBig(); tabCounts(); };
  if (window.filterTape) { const _filterTape = window.filterTape; window.filterTape = () => { _filterTape(); tabCounts(); }; }
  const _showBlock = window.showBlock;
  window.showBlock = k => { _showBlock(k); showTab(k, { scroll: false }); };
  // anything that scrolls to a part of a section (Jump to…, the headline figures, a finding's company) opens its tab first
  const _scrollIntoView = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function (...args) {
    if (tabsOn() && this.ownerDocument === document) {
      const b = this.closest("#blocks > .blk");
      if (b && !b.classList.contains("cur")) showTab(b.dataset.blk, { scroll: false });
    }
    return _scrollIntoView.apply(this, args);
  };

  // clicking a tab, and the arrow keys between tabs (the usual tab-list keys)
  const strip = document.querySelector(".jump");
  strip.addEventListener("click", ev => {
    const a = ev.target.closest("a[data-k]"); if (!a || !tabsOn()) return;
    ev.preventDefault(); showTab(a.dataset.k);
  }, true);
  strip.addEventListener("keydown", ev => {
    if (!tabsOn()) return;
    const tabs = [...strip.querySelectorAll("a[data-k]")], i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[ev.key];
    if (to === undefined) return;
    ev.preventDefault();
    const a = tabs[(to + tabs.length) % tabs.length]; a.focus(); showTab(a.dataset.k);
  });
  // the back and forward buttons, and a link like dashboard.html#filings
  addEventListener("hashchange", () => { const k = location.hash.slice(1); if (BLOCKS[k]) showTab(k); });
  // Esc on any other tab goes back to the Workspace, unless Esc was closing something (a drawer, a pop-up, the
  // command bar) or you're typing. Checked before those close themselves, in the capture phase.
  let escFree = false;
  addEventListener("keydown", ev => {
    if (ev.key !== "Escape") return;
    const typing = ev.target.closest && ev.target.closest("input, textarea, select, [contenteditable]");
    escFree = !typing && ![...document.querySelectorAll('[role="dialog"]')].some(d => !d.hidden);
  }, true);
  addEventListener("keydown", ev => {
    if (ev.key === "Escape" && escFree && tabsOn() && curTab !== "ws" && BLOCKS.ws && !S.hidden.includes("ws")) showTab("ws");
  });

  // the bar's shadow once it holds at the top
  const mark = document.createElement("div"); mark.className = "bar-mark"; mark.setAttribute("aria-hidden", "true");
  bar.before(mark);
  new IntersectionObserver(([en]) => bar.classList.toggle("stuck", !en.isIntersecting && S.sticky)).observe(mark);

  // the new Settings choices: what each one changes
  const html = document.documentElement;
  APPLY.width = v => html.dataset.width = v;
  APPLY.motion = v => html.dataset.motion = v ? "on" : "off";
  APPLY.tabCounts = v => html.dataset.tabcounts = v ? "on" : "off";
  APPLY.bpTop = () => filterBig();
  APPLY.runEvery = () => window.runEveryChanged && window.runEveryChanged();
  APPLY.runNotify = on => {   // asking the browser's permission once, when you switch it on
    if (on && "Notification" in window && Notification.permission === "default") Notification.requestPermission();
  };
  const bpHide = () => html.dataset.bphide = ["Since", "Pinned", "Newest", "Growth", "Place", "Insiders", "Kinds", "Recent", "Energy", "Headlines", "Paper"]
    .filter(k => !S["bp" + k]).map(k => k.toLowerCase()).join(" ");
  ["Since", "Pinned", "Newest", "Growth", "Place", "Insiders", "Kinds", "Recent", "Energy", "Headlines", "Paper"].forEach(k => APPLY["bp" + k] = bpHide);
  APPLY.layout = v => {
    document.documentElement.dataset.layout = v;
    layoutBlocks(); drawFolds();
    if (v === "page") { $$("#blocks > .blk").forEach(b => b.classList.remove("cur")); spy(); }
  };
  window.showTab = showTab;
"""

# runs at the very end, after the settings start-up: open the tab from the address, or the last one you had
START_JS = r"""
  {
    const fromHash = HASH_AT_START.split("/")[0];   // "#ws/NVDA" opens the Workspace (on NVDA)
    decorateTabs();
    if (tabsOn()) {
      const first = S.startTab && S.startTab !== "last" ? S.startTab : S.tab;   // Settings → Open on
      showTab(BLOCKS[fromHash] ? fromHash : first, { scroll: false });
      if (curTab !== "crawl" && !paused) { crawlWasPlaying = true; document.getElementById("sbPause").click(); }   // it plays when you open it
    }
  }
"""
