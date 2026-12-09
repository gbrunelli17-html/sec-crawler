"""
The "Pixel terminal" layout (Settings > Layout), next to Tabs and One long page.

It isn't a second copy of the Workspace: it's the Workspace (dashboard/workspace.py) laid out as a trading terminal,
four panes on one screen:
  left    the watchlist (ticker, sector, how many findings, the strongest one as a dot; sortable; the page's
          sector filter applies)
  centre  the chart and the company's panels
  right   the company's findings, each with its numbers and source link
  bottom  a dock with the insider tape and the run log

The side panes and the dock can be dragged wider or narrower and folded away; the sizes are saved with the other
settings (in this browser only). Nothing here reads new data: the dock *moves* the tape and the run log in while the
terminal is showing and puts them back when it isn't, so each still has one home and one copy.

Every CSS rule below starts with html[data-layout=terminal] (or html:not([data-layout=terminal]) to hide the dock in
the other layouts), so Tabs and One long page can't change. tests/test_terminal.py checks that.
The JavaScript runs inside the settings script (it uses S, saveSettings and $$ from dashboard/settings.py).
"""


def render(public=False):
    """The bottom dock, placed just after the Workspace. The public copy can't run checks, so it has no run log."""
    log_tab = '' if public else '<button type="button" role="tab" data-dock="log" aria-selected="false" tabindex="-1">Run log</button>'
    log_pane = '' if public else (
        '<div class="tm-pane" id="tmLog" data-pane="log" role="tabpanel" hidden>'
        '<p class="tm-empty">The run log shows here while a check runs. Start one from Run (R); it needs the crawler\'s own server.</p></div>')
    return f'''
  <section class="tm-dock" id="tmDock" aria-label="Dock">
    <div class="tm-grip tm-grip-h" data-grip="h" role="separator" aria-orientation="horizontal" aria-label="Dock height: drag, or use the arrow keys" tabindex="0"></div>
    <div class="tm-dock-bar">
      <div class="tm-dock-tabs" role="tablist" aria-label="Dock">
        <button type="button" role="tab" data-dock="tape" aria-selected="true">Insider tape</button>{log_tab}
      </div>
      <button type="button" class="tm-x" id="tmDockX" aria-controls="tmDockBody" aria-expanded="true" title="Fold the dock (D)">Hide</button>
    </div>
    <div class="tm-dock-body" id="tmDockBody">
      <div class="tm-pane" id="tmTape" data-pane="tape" role="tabpanel"></div>{log_pane}
    </div>
  </section>'''


T = "html[data-layout=terminal]"
T_WS = T + "[data-tab=ws]"
NOT_T = "html:not([data-layout=terminal])"

CSS = (r"""
  /* ---- Pixel terminal layout (dashboard/terminal.py). Every rule starts with the layout, so nothing else moves ---- */
  NOT_T .tm-dock, NOT_T .tm-grip, NOT_T .tm-sort, NOT_T .ws-tm { display:none; }

  /* a terminal uses the whole window, whatever Page width says */
  T .wrap { max-width:none; }

  /* one section at a time, like the Tabs layout */
  T #blocks > .blk:not(.cur) { display:none; }
  T .fold { display:none; }
  T .panel-h { margin:10px 0 14px; padding-top:0; border-top:0; }
  T .panel-h h2 { font-size:19px; letter-spacing:-.01em; }
  T #blocks { min-height:60vh; }

  /* the Workspace tab fills the screen under the bar: header, the three panes, then the dock */
  T_WS .blk[data-blk=ws].cur { display:flex; flex-direction:column; height:calc(100vh - var(--tm-top, 170px)); min-height:520px; }
  T_WS .blk[data-blk=ws] .ws { flex:1 1 auto; min-height:0; display:flex; flex-direction:column; margin-top:6px; border-radius:0; }
  T_WS .blk[data-blk=ws] .ws .ws-grid { flex:1 1 auto; min-height:0; height:auto;
        grid-template-columns:var(--tm-l, 260px) 6px minmax(0, 1fr) 6px var(--tm-r, 340px); }
  T_WS .ws .ws-list { grid-column:1; max-height:none; position:static; height:100%; }
  T_WS .ws .ws-main { grid-column:3; overflow:auto; }
  T_WS .ws .ws-rail { grid-column:5; max-height:none; position:static; height:100%; border-left:0; }
  T_WS .ws .tm-grip-l { grid-column:2; } T_WS .ws .tm-grip-r { grid-column:4; }
  T_WS .ws.tm-l-off .ws-list, T_WS .ws.tm-r-off .ws-rail { display:none; }
  T_WS .ws.tm-l-off .ws-grid { --tm-l:0px; } T_WS .ws.tm-r-off .ws-grid { --tm-r:0px; }
  T_WS .ws .ws-chart { height:clamp(260px, 46vh, 520px); }

  /* the drag handles between panes, with a fold button in the middle */
  T .tm-grip { position:relative; background:var(--line); cursor:col-resize; touch-action:none; }
  T .tm-grip:hover, T .tm-grip:focus-visible, T .tm-grip.drag { background:var(--lit); outline:none; }
  T .tm-grip-h { height:6px; cursor:row-resize; }
  T .tm-fold { position:absolute; top:50%; left:50%; transform:translate(-50%, -50%); width:16px; height:34px; padding:0; border:1px solid var(--line2);
               background:var(--card); color:var(--dim); font:700 11px/1 var(--sans); cursor:pointer; z-index:2; }
  T .tm-fold:hover, T .tm-fold:focus-visible { color:var(--text); border-color:var(--text); }

  /* watchlist rows: strongest finding as a dot, ticker, sector, price change (private page), number of findings */
  T .ws-row { grid-template-columns:10px 50px minmax(0, 1fr) auto auto; gap:7px; padding:6px 10px; }
  T .ws-row .ws-last, T .ws-row .ws-n { display:none; }
  T .ws-row .ws-tm { display:inline; }
  T .ws-sec2 { color:var(--faint); font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  T .ws-tot { min-width:18px; text-align:right; color:var(--dim); font-size:12px; }
  T .ws-dot { display:inline-block; width:8px; height:8px; border-radius:50%; border:1.5px solid var(--line2); align-self:center; }
  T .ws-dot.high { background:var(--amber, #f0b45a); border-color:var(--amber, #f0b45a); }
  T .ws-dot.medium { background:var(--dim); border-color:var(--dim); }
  T .ws-dot.low { border-color:var(--dim); }
  T .tm-sort { position:sticky; top:0; z-index:2; display:flex; gap:2px; padding:6px 8px; background:var(--card); border-bottom:1px solid var(--line); }
  T .tm-sort span { color:var(--faint); font-size:11.5px; margin-right:4px; align-self:center; }
  T .tm-sort button { background:none; border:1px solid transparent; color:var(--dim); font:600 11.5px var(--sans); padding:2px 7px; cursor:pointer; }
  T .tm-sort button[aria-pressed=true] { border-color:var(--line2); color:var(--text); background:var(--card2); }

  /* the dock */
  T .tm-dock { display:none; }
  T_WS .tm-dock { display:flex; flex-direction:column; flex:0 0 auto; height:var(--tm-h, 220px); border:1px solid var(--line); border-top:0; background:var(--card); }
  T_WS .tm-dock.off { height:auto; }
  T_WS .tm-dock.off .tm-dock-body, T_WS .tm-dock.off .tm-grip-h { display:none; }
  T .tm-dock-bar { display:flex; align-items:center; gap:8px; padding:0 8px; border-bottom:1px solid var(--line); }
  T .tm-dock-tabs { display:flex; gap:2px; }
  T .tm-dock-tabs button { background:none; border:0; border-bottom:2px solid transparent; color:var(--dim); padding:6px 10px; font:600 12.5px var(--sans); cursor:pointer; margin-bottom:-1px; }
  T .tm-dock-tabs button[aria-selected=true] { color:var(--text); border-bottom-color:var(--lit); }
  T .tm-x { margin-left:auto; background:none; border:1px solid var(--line2); color:var(--dim); padding:2px 9px; font:600 12px var(--sans); cursor:pointer; }
  T .tm-x:hover { color:var(--text); border-color:var(--text); }
  T .tm-dock-body { flex:1 1 auto; min-height:0; overflow:auto; }
  T .tm-pane { padding:6px 10px 10px; }
  T .tm-pane[hidden] { display:none; }
  T .tm-empty { color:var(--dim); font-size:13px; margin:8px 2px; }
  T #tmLog:has(.run-live:not([hidden])) .tm-empty { display:none; }
  T #tmLog .run-live { margin-top:0; }
  T #tmLog .run-log { max-height:none; }
  T #tmTape .fdisc { display:none; }

  @media (max-width:900px) {
    T_WS .blk[data-blk=ws] .ws .ws-grid { grid-template-columns:minmax(0, 1fr); grid-auto-rows:auto; }
    T_WS .ws .ws-list, T_WS .ws .ws-main, T_WS .ws .ws-rail { grid-column:1; height:auto; }
    T_WS .ws .ws-list { max-height:200px; }
    T .tm-grip-l, T .tm-grip-r { display:none; }
    T_WS .blk[data-blk=ws].cur { height:auto; }
  }
""".replace("NOT_T", NOT_T).replace("T_WS", T_WS).replace("T ", T + " "))

JS = r"""
  // ---- Pixel terminal layout (dashboard/terminal.py) ----
  (() => {
    const el = id => document.getElementById(id);
    const root = document.documentElement, dock = el("tmDock"), ws = document.querySelector(".blk[data-blk=ws] .ws");
    if (!dock || !ws) return;
    const wsBlk = ws.closest(".blk"), grid = ws.querySelector(".ws-grid"), list = el("wsList");
    const PANES = { l: 260, r: 340, h: 220, lOff: false, rOff: false };
    const P = () => Object.assign({}, PANES, S.termPanes || {});
    const savePanes = p => { S.termPanes = p; saveSettings(); };
    const on = () => root.dataset.layout === "terminal";
    const showing = () => on() && root.dataset.tab === "ws";

    // ---- sizes: the panes' widths and the dock's height live in CSS variables on the Workspace block ----
    function sizes() {
      const p = P();
      wsBlk.style.setProperty("--tm-l", p.l + "px"); wsBlk.style.setProperty("--tm-r", p.r + "px"); wsBlk.style.setProperty("--tm-h", p.h + "px");
      ws.classList.toggle("tm-l-off", !!p.lOff); ws.classList.toggle("tm-r-off", !!p.rOff);
      grips.forEach(g => { const side = g.dataset.grip, off = p[side + "Off"]; g.querySelector(".tm-fold").textContent = (side === "l") === !off ? "‹" : "›";
                           g.querySelector(".tm-fold").setAttribute("aria-label", (off ? "Show the " : "Hide the ") + (side === "l" ? "watchlist" : "findings")); });
      dock.classList.toggle("off", !S.termDock);
      el("tmDockX").textContent = S.termDock ? "Hide" : "Show";
      el("tmDockX").setAttribute("aria-expanded", S.termDock ? "true" : "false");
    }
    // how far down the page the Workspace starts, so it can fill the rest of the screen exactly
    function measure() {
      if (!showing()) return;
      const top = wsBlk.getBoundingClientRect().top + scrollY;
      root.style.setProperty("--tm-top", Math.max(80, Math.round(top + 8)) + "px");
    }

    // ---- the drag handles: one each side of the chart, one above the dock ----
    const grips = ["l", "r"].map(side => {
      const g = document.createElement("div");
      g.className = "tm-grip tm-grip-" + side; g.dataset.grip = side; g.tabIndex = 0;
      g.setAttribute("role", "separator"); g.setAttribute("aria-orientation", "vertical");
      g.setAttribute("aria-label", (side === "l" ? "Watchlist" : "Findings") + " width: drag, or use the arrow keys; Enter folds it");
      g.innerHTML = '<button type="button" class="tm-fold"></button>';
      return g;
    });
    list.after(grips[0]); ws.querySelector(".ws-rail").before(grips[1]);
    const LIMITS = { l: [170, 480], r: [240, 560], h: [90, 600] };
    const clamp = (k, v) => Math.max(LIMITS[k][0], Math.min(LIMITS[k][1], Math.round(v)));
    function fold(side) { const p = P(); p[side + "Off"] = !p[side + "Off"]; savePanes(p); sizes(); fire(); }
    function drag(g, k) {
      g.addEventListener("pointerdown", ev => {
        if (ev.target.closest(".tm-fold") || ev.button !== 0) return;
        ev.preventDefault(); g.setPointerCapture(ev.pointerId); g.classList.add("drag");
        const p = P(), x0 = ev.clientX, y0 = ev.clientY, start = p[k];
        const move = e => {
          const d = k === "h" ? y0 - e.clientY : k === "l" ? e.clientX - x0 : x0 - e.clientX;
          p[k] = clamp(k, start + d); if (k !== "h") p[k + "Off"] = false;
          S.termPanes = p; sizes();
        };
        const up = () => { g.classList.remove("drag"); g.removeEventListener("pointermove", move); savePanes(P()); fire(); };
        g.addEventListener("pointermove", move); g.addEventListener("pointerup", up, { once: true }); g.addEventListener("pointercancel", up, { once: true });
      });
      g.addEventListener("keydown", ev => {   // ← → (or ↑ ↓ for the dock) by 20 pixels; Enter folds the pane
        const grow = { l: ["ArrowRight", "ArrowLeft"], r: ["ArrowLeft", "ArrowRight"], h: ["ArrowUp", "ArrowDown"] }[k];
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); k === "h" ? toggleDock() : fold(k); return; }
        const i = grow.indexOf(ev.key); if (i < 0) return;
        ev.preventDefault(); const p = P(); p[k] = clamp(k, p[k] + (i === 0 ? 20 : -20)); savePanes(p); sizes(); fire();
      });
      g.addEventListener("dblclick", () => k === "h" ? toggleDock() : fold(k));
    }
    grips.forEach(g => { drag(g, g.dataset.grip); g.querySelector(".tm-fold").addEventListener("click", () => fold(g.dataset.grip)); });
    drag(dock.querySelector(".tm-grip-h"), "h");
    // the chart measures its box: tell it the box changed
    const fire = () => requestAnimationFrame(() => dispatchEvent(new Event("resize")));

    // ---- the watchlist: a sector and a dot on every row, and three ways to sort ----
    const sortBar = document.createElement("div");
    sortBar.className = "tm-sort"; sortBar.setAttribute("role", "group"); sortBar.setAttribute("aria-label", "Sort the watchlist");
    sortBar.innerHTML = '<span>Sort</span><button type="button" data-sort="rank" title="Strongest findings first">Strongest</button>'
                      + '<button type="button" data-sort="t">A–Z</button><button type="button" data-sort="n" title="Most findings first">Count</button>';
    list.prepend(sortBar);
    function sortRows() {
      const by = S.termSort || "rank", rows = [...list.querySelectorAll(".ws-row")];
      const key = { rank: r => [+r.dataset.i], t: r => [r.dataset.t], n: r => [-(+r.dataset.n || 0), +r.dataset.i] }[by] || (r => [+r.dataset.i]);
      rows.sort((a, b) => { const x = key(a), y = key(b); for (let i = 0; i < x.length; i++) { if (x[i] < y[i]) return -1; if (x[i] > y[i]) return 1; } return 0; });
      rows.forEach(r => list.appendChild(r));
      sortBar.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.sort === by ? "true" : "false"));
    }
    sortBar.addEventListener("click", ev => { const b = ev.target.closest("button"); if (!b) return; S.termSort = b.dataset.sort; saveSettings(); sortRows(); });
    function unsort() {   // back to the Workspace's own order when you leave the terminal
      [...list.querySelectorAll(".ws-row")].sort((a, b) => a.dataset.i - b.dataset.i).forEach(r => list.appendChild(r));
    }

    // ---- the dock: the insider tape and the run log, moved in while the terminal shows, put back after ----
    const tapeBlk = document.querySelector(".blk[data-blk=tape]");
    const tapeNodes = tapeBlk ? [...tapeBlk.children].filter(n => !n.classList.contains("sec-h")) : [];
    const runLive = el("runLive"), runPanel = el("runPanel"), runOff = el("runOff");
    let docked = false;
    function dockIn() {
      if (!docked) { tapeNodes.forEach(n => el("tmTape").appendChild(n)); docked = true; }
      if (runLive && el("tmLog") && runPanel && runPanel.hidden && runLive.parentNode !== el("tmLog")) el("tmLog").appendChild(runLive);
    }
    function dockOut() {
      if (docked) { tapeNodes.forEach(n => tapeBlk.appendChild(n)); docked = false; }
      if (runLive && runOff && runLive.parentNode !== runPanel) runOff.before(runLive);
    }
    function dockTab(k) {
      if (!dock.querySelector(`[data-dock="${k}"]`)) k = "tape";
      S.termDockTab = k;
      dock.querySelectorAll("[data-dock]").forEach(b => { const o = b.dataset.dock === k; b.setAttribute("aria-selected", o ? "true" : "false"); b.tabIndex = o ? 0 : -1; });
      dock.querySelectorAll("[data-pane]").forEach(p => p.hidden = p.dataset.pane !== k);
    }
    function toggleDock() { S.termDock = !S.termDock; saveSettings(); sizes(); fire(); }
    dock.querySelector(".tm-dock-tabs").addEventListener("click", ev => { const b = ev.target.closest("[data-dock]"); if (b) { dockTab(b.dataset.dock); saveSettings(); if (!S.termDock) toggleDock(); } });
    el("tmDockX").addEventListener("click", toggleDock);
    // the Run panel shows its own log while it's open; it comes back to the dock when the panel closes
    if (runPanel) new MutationObserver(() => {
      if (!showing() || !runLive) return;
      if (runPanel.hidden) dockIn(); else runOff.before(runLive);
    }).observe(runPanel, { attributes: true, attributeFilter: ["hidden"] });

    // ---- follow the layout and the open tab ----
    function sync() {
      if (showing()) { dockIn(); sortRows(); sizes(); measure(); fire(); }
      else { dockOut(); if (!on()) unsort(); }
    }
    new MutationObserver(sync).observe(root, { attributes: true, attributeFilter: ["data-layout", "data-tab"] });
    addEventListener("resize", () => { if (showing()) measure(); });
    dockTab(S.termDockTab); sizes(); sync();
  })();
"""
