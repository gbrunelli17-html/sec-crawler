"""
dashboard/controls.py: the Run button and panel, so checks don't need the terminal.

The page can't start Python by itself, so the buttons ask the local server (server.py, started by
`python3 sec_crawler.py --serve` or by double-clicking Crawler.command). The server runs the same commands you
could type, one at a time, and the panel shows what they print. Opened as a plain file, the panel says how to
start the server instead. Left out of the public page entirely.
"""

BUTTON_HTML = ('<button class="run-btn" id="ctlBtn" aria-haspopup="dialog" aria-controls="runPanel" aria-expanded="false" title="Run the crawler (R)">'
               '<span class="run-dot" id="ctlDot" aria-hidden="true"></span><span id="ctlBtnText">Run</span></button>')

PANEL_HTML = """
<div class="run-panel" id="runPanel" hidden role="dialog" aria-labelledby="runTitle">
  <div class="run-head"><h2 id="runTitle">Run the crawler</h2><button class="set-x" id="runX" aria-label="Close">×</button></div>
  <p class="run-status" id="runStatus" role="status">Looking for the local server…</p>

  <div class="run-acts" id="runActs">
    <button type="button" class="run-act run-main" data-job="check"><b><span class="run-std">Check now</span><span class="run-tm">▶ Start a check</span></b><span>Reads new SEC filings for every watched company, then refreshes this page. A few minutes.</span></button>
    <label class="run-act run-loop"><span><b>Keep checking</b><span id="runEvery">Checks again every 5 minutes while this server is running.</span></span>
      <input type="checkbox" id="runLoop"><i aria-hidden="true"></i></label>
    <div class="run-act run-loop run-daily"><span><b>Check every day</b><span id="dayText">Runs one check a day by itself, even with this page closed.</span></span>
      <span class="day-ctl"><input type="time" id="dayAt" value="07:00" step="900" aria-label="Time of the daily check">
      <label class="day-sw"><input type="checkbox" id="dayOn" aria-label="Check every day"><i aria-hidden="true"></i></label></span></div>
    <button type="button" class="run-act" data-job="news"><b>Fill in news</b><span>Asks GDELT for news counts, one company every 10 seconds, for up to an hour. No SEC requests.</span></button>
    <button type="button" class="run-act" data-job="newsall"><b>Fill in all news</b><span>Keeps going until every company has news counts: rounds of the above, waiting 20 minutes whenever GDELT refuses. Up to 6 hours; Stop keeps what it has.</span></button>
    <button type="button" class="run-act" data-job="rebuild"><b>Rebuild the page</b><span>Works out the findings again from saved data. No internet, a few seconds.</span></button>
  </div>

  <details class="wl" id="wlBox" hidden>
    <summary>Companies watched <span class="wl-n" id="wlCount"></span></summary>
    <form class="wl-add" id="wlAdd" autocomplete="off">
      <label>Ticker<input id="wlTicker" maxlength="10" placeholder="ABNB" required spellcheck="false"></label>
      <label>Sector<select id="wlSector"></select></label>
      <label class="wl-new" id="wlNewWrap" hidden>New sector<input id="wlNew" maxlength="40" placeholder="Travel"></label>
      <button type="submit" class="wl-go">Add</button>
    </form>
    <p class="wl-msg" id="wlMsg" role="status"></p>
    <div class="wl-list" id="wlList"></div>
    <p class="run-fine">Only companies that file 10-Qs and 10-Ks with the SEC work. Changes are saved to watchlist.txt
      and take effect from the next check.</p>
  </details>

  <div class="run-live" id="runLive" hidden>
    <div class="run-live-h"><span id="runLabel"></span><span class="run-time" id="runTime"></span>
      <button type="button" class="run-stop" id="runStop">Stop</button></div>
    <pre class="run-log" id="runLog" aria-live="off"></pre>
  </div>

  <div class="run-off" id="runOff" hidden>
    <p>These buttons work when the page comes from the crawler's own server. Start it either way:</p>
    <ul><li>Double-click <b>Crawler.command</b> in the project folder, or</li>
      <li>run <kbd>python3 sec_crawler.py --serve</kbd> in a terminal.</li></ul>
    <p class="run-fine">Then open the address it prints (usually 127.0.0.1:8000). Only this computer can reach it.</p>
  </div>
</div>"""

CSS = r"""
  /* ---- Run button and panel ---- */
  .run-tm { display:none; }   /* the Pixel terminal's name for Check now (dashboard/terminal.py shows it there) */
  .run-btn { display:inline-flex; align-items:center; gap:8px; background:var(--text); color:var(--bg); border:0; border-radius:8px;
             padding:6px 13px 6px 11px; font:700 13px var(--sans); cursor:pointer; transition:transform .1s; }
  .run-btn:active { transform:translateY(1px); }
  .run-btn:focus-visible { outline:2px solid var(--lit); outline-offset:2px; }
  .run-dot { width:8px; height:8px; border-radius:50%; background:var(--faint); box-shadow:0 0 0 2px color-mix(in srgb, var(--bg) 25%, transparent); }
  .run-btn[data-state=running] .run-dot { background:var(--lit); animation:run-pulse 1.2s ease-in-out infinite; }
  .run-btn[data-state=loop] .run-dot { background:var(--accent); }
  .run-btn[data-state=off] .run-dot { background:transparent; border:1.5px solid var(--faint); }
  @keyframes run-pulse { 50% { opacity:.35; } }
  @media (prefers-reduced-motion:reduce) { .run-btn[data-state=running] .run-dot { animation:none; } }

  .run-panel { position:fixed; z-index:60; top:64px; right:max(16px, calc((100vw - 1180px) / 2)); width:min(440px, calc(100vw - 32px));
               max-height:calc(100vh - 88px); overflow:auto; background:var(--card); border:1px solid var(--line2); border-radius:var(--r);
               box-shadow:0 24px 48px -16px rgba(0,0,0,.7); padding:16px 18px 18px; }
  .run-head { display:flex; align-items:center; justify-content:space-between; }
  .run-head h2 { margin:0; font-size:17px; }
  .run-status { margin:4px 0 14px; color:var(--dim); font-size:13px; }
  .run-status b { color:var(--text); font-weight:600; }
  .run-acts { display:grid; gap:8px; }
  .run-act { display:flex; flex-direction:column; align-items:flex-start; gap:3px; text-align:left; width:100%; background:var(--bg);
             color:var(--text); border:1px solid var(--line2); border-radius:var(--r-sm); padding:10px 12px; font:inherit; cursor:pointer;
             transition:border-color .15s, background-color .15s; }
  .run-act b { font-size:14px; }
  .run-act span, .run-act > span > span { color:var(--faint); font-size:12.5px; line-height:1.4; }
  .run-act:hover:not(:disabled) { border-color:var(--faint); }
  .run-act:focus-visible { outline:2px solid var(--lit); outline-offset:1px; }
  .run-act:disabled { opacity:.45; cursor:not-allowed; }
  .run-act.run-main { background:var(--card2); border-color:var(--faint); }
  .run-act.busy { border-color:var(--lit); }
  .run-act.busy b::after { content:" · running"; color:var(--lit); font-weight:600; }
  /* the loop switch: the same look as the Settings toggles */
  .run-loop { flex-direction:row; align-items:center; justify-content:space-between; gap:12px; }
  .run-loop > span { display:flex; flex-direction:column; gap:3px; }
  .run-loop b { color:var(--text); }
  .run-loop input { position:absolute; opacity:0; pointer-events:none; }
  .run-loop i { flex:none; width:36px; height:20px; border-radius:999px; background:var(--line2); position:relative; transition:background-color .15s; }
  .run-loop i::after { content:""; position:absolute; left:3px; top:3px; width:14px; height:14px; border-radius:50%; background:var(--text); transition:transform .15s; }
  .run-loop input:checked + i { background:var(--accent); }
  .run-loop input:checked + i::after { transform:translateX(16px); }
  .run-loop input:focus-visible + i { outline:2px solid var(--lit); outline-offset:2px; }
  .run-live { margin-top:14px; border:1px solid var(--line); border-radius:var(--r-sm); overflow:hidden; }
  .run-live-h { display:flex; align-items:center; gap:10px; padding:8px 10px 8px 12px; background:var(--card2); font-size:13px; font-weight:600; }
  .run-time { color:var(--faint); font-weight:500; font-variant-numeric:tabular-nums; }
  .run-stop { margin-left:auto; background:transparent; color:var(--red); border:1px solid color-mix(in srgb, var(--red) 55%, transparent);
              border-radius:6px; padding:3px 10px; font:600 12px var(--sans); cursor:pointer; }
  .run-stop:disabled { visibility:hidden; }
  .run-log { margin:0; max-height:220px; overflow:auto; padding:10px 12px; background:#0a131b; color:var(--dim);
             font:12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; white-space:pre-wrap; word-break:break-word; }
  .run-off { margin-top:4px; font-size:13.5px; color:var(--dim); }
  .run-off ul { margin:6px 0; padding-left:18px; } .run-off li { margin:4px 0; }
  .run-fine { color:var(--faint); font-size:12.5px; }
  /* the daily check: the same switch look as Keep checking */
  .run-daily { cursor:default; }
  .day-ctl { flex:none; display:flex; align-items:center; gap:10px; }
  .run-daily .day-ctl input[type=time] { position:static; opacity:1; pointer-events:auto; }   /* .run-loop hides inputs: not this one */
  .day-ctl input[type=time] { background:var(--card); color:var(--text); border:1px solid var(--line2); border-radius:6px; padding:4px 6px; font:13px var(--sans); }
  .day-ctl input[type=time]:focus-visible { outline:2px solid var(--lit); outline-offset:1px; }
  .day-sw { position:relative; display:flex; cursor:pointer; }
  .day-sw input { position:absolute; opacity:0; pointer-events:none; }
  .day-sw i { flex:none; width:36px; height:20px; border-radius:999px; background:var(--line2); position:relative; transition:background-color .15s; }
  .day-sw i::after { content:""; position:absolute; left:3px; top:3px; width:14px; height:14px; border-radius:50%; background:var(--text); transition:transform .15s; }
  .day-sw input:checked + i { background:var(--accent); }
  .day-sw input:checked + i::after { transform:translateX(16px); }
  .day-sw input:focus-visible + i { outline:2px solid var(--lit); outline-offset:2px; }
  /* the watchlist editor */
  .wl { margin-top:14px; border:1px solid var(--line); border-radius:var(--r-sm); }
  .wl summary { padding:10px 12px; cursor:pointer; font-size:14px; font-weight:700; list-style-position:inside; }
  .wl summary:focus-visible { outline:2px solid var(--lit); outline-offset:-2px; }
  .wl-n { color:var(--faint); font-weight:500; font-variant-numeric:tabular-nums; }
  .wl[open] summary { border-bottom:1px solid var(--line); }
  .wl-add { display:flex; flex-wrap:wrap; align-items:flex-end; gap:8px; padding:12px 12px 4px; }
  .wl-add label { display:flex; flex-direction:column; gap:4px; color:var(--faint); font-size:12px; font-weight:600; }
  .wl-add input, .wl-add select { background:var(--bg); color:var(--text); border:1px solid var(--line2); border-radius:6px;
                                  padding:6px 8px; font:13px var(--sans); }
  .wl-add .wl-new[hidden] { display:none; }   /* only when "New sector…" is picked */
  #wlTicker { width:84px; text-transform:uppercase; } #wlSector { max-width:170px; } #wlNew { width:130px; }
  .wl-add :focus-visible { outline:2px solid var(--lit); outline-offset:1px; }
  .wl-go { background:var(--text); color:var(--bg); border:0; border-radius:6px; padding:7px 14px; font:700 13px var(--sans); cursor:pointer; }
  .wl-go:disabled { opacity:.45; cursor:not-allowed; }
  .wl-msg { margin:6px 12px 0; min-height:1.2em; font-size:12.5px; color:var(--dim); }
  .wl-msg.bad { color:var(--red); }
  .wl-msg button { margin-left:6px; background:none; border:0; color:var(--link); font:inherit; text-decoration:underline; cursor:pointer; padding:0; }
  .wl-list { padding:4px 12px 6px; max-height:260px; overflow:auto; }
  .wl-sec { margin:10px 0 0; color:var(--faint); font-size:12px; font-weight:600; }
  .wl-chips { display:flex; flex-wrap:wrap; gap:5px; margin-top:5px; }
  .wl-chip { display:inline-flex; align-items:center; gap:2px; background:var(--bg); border:1px solid var(--line2); border-radius:6px;
             padding:2px 2px 2px 8px; font:600 12px ui-monospace, SFMono-Regular, Menlo, monospace; color:var(--text); }
  .wl-chip button { background:none; border:0; color:var(--faint); font-size:14px; line-height:1; padding:2px 5px; border-radius:4px; cursor:pointer; }
  .wl-chip button:hover { color:var(--red); background:color-mix(in srgb, var(--red) 12%, transparent); }
  .wl-chip button:focus-visible { outline:2px solid var(--lit); }
  .wl-chip button:disabled { visibility:hidden; }
  .wl .run-fine { margin:8px 12px 12px; }
  @media (max-width:760px) { .run-panel { top:auto; bottom:12px; right:12px; left:12px; width:auto; max-height:75vh; } }
"""

JS = r"""
  // ---- Run panel: buttons that ask the local server (server.py) to run the crawler ----
  (function runPanel() {
    const btn = document.getElementById("ctlBtn"); if (!btn) return;
    const panel = document.getElementById("runPanel"), log = document.getElementById("runLog");
    const status = document.getElementById("runStatus"), loopBox = document.getElementById("runLoop");
    // from the local server (or your phone through Tailscale, docs/phone.md); a page opened as a file can't run anything
    const served = /^https?:$/.test(location.protocol);
    let st = null, timer = null, wasRunning = null, seenEnd = null;
    const ago = s => { s = Math.max(0, Math.round(s)); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`; };
    const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    const NAMES = { check: "check", news: "news fill-in", newsall: "news fill-in", rebuild: "rebuild" };

    let draw = function () {
      const off = !st;
      document.getElementById("runOff").hidden = !off;
      document.getElementById("runActs").hidden = off;
      btn.dataset.state = off ? "off" : st.running ? "running" : st.loop ? "loop" : "idle";
      document.documentElement.dataset.running = !off && st.running ? "1" : "";   // the Workspace's "Crawling…" shows while this is 1
      document.getElementById("ctlBtnText").textContent = off ? "Run" : st.running ? "Running…" : "Run";
      if (off) { status.textContent = served ? "Can't reach the local server. Is it still running?" : "Opened as a file, so the buttons can't start anything."; return; }
      let line = st.running ? `<b>${st.label}</b>, for ${ago(st.now - st.started)}.`
        : st.last ? `Last ${NAMES[st.last.job]} ${st.last.ok ? "finished" : "stopped"} at ${clock(st.last.ended)}.` : "Nothing run since the server started.";
      if (st.loop && !st.running && st.next_at) line += ` Next check in ${ago(st.next_at - st.now)}.`;
      status.innerHTML = line;
      document.getElementById("runEvery").textContent = `Checks again every ${st.loop ? st.every : every()} minutes while this server is running. Change it in Settings.`;
      loopBox.checked = st.loop;
      panel.querySelectorAll("[data-job]").forEach(b => { b.disabled = !!st.running; b.classList.toggle("busy", st.running === b.dataset.job); });
      const live = document.getElementById("runLive");
      live.hidden = !st.running && !st.lines.length;
      document.getElementById("runLabel").textContent = st.running ? st.label : st.last ? `Last ${NAMES[st.last.job]}` : "";
      document.getElementById("runTime").textContent = st.running ? ago(st.now - st.started) : "";
      document.getElementById("runStop").disabled = !st.running;
      const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 20;   // keep following unless you scrolled up
      log.textContent = st.lines.join("\n");
      if (atEnd) log.scrollTop = log.scrollHeight;
    };

    async function poll() {
      clearTimeout(timer);
      if (!served) { st = null; draw(); return; }
      try { st = await (await fetch("/api/run", { cache: "no-store" })).json(); } catch (e) { st = null; }
      draw();
      dispatchEvent(new CustomEvent("run:status", { detail: st }));   // the Pixel terminal's loading bar follows the run
      // a job that rewrites the page just ended: load the new page (the open tab and filters come back)
      if (st && wasRunning && !st.running && st.last && st.last.ended !== seenEnd) notifyDone(st.last);
      if (st && wasRunning && !st.running && st.last && st.last.ended !== seenEnd && st.last.ok && st.last.job !== "news") {
        status.innerHTML = "<b>Done.</b> Loading the new page…";
        try { sessionStorage.setItem("crawler.justRan", JSON.stringify({ job: st.last.job, ended: st.last.ended })); } catch (e) {}   // the new page can say how it went
        setTimeout(() => location.reload(), 900); return;
      }
      if (st && st.last) seenEnd = seenEnd ?? st.last.ended;
      wasRunning = st && st.running;
      timer = setTimeout(poll, st && (st.running || !panel.hidden) ? 1500 : 8000);
    }

    // Settings → "Notify me when a run finishes"
    function notifyDone(last) {
      if (!(window.SETTINGS || {}).runNotify || !("Notification" in window) || Notification.permission !== "granted") return;
      const what = { check: "Check", news: "News fill-in", newsall: "News fill-in", rebuild: "Rebuild" }[last.job] || "Run";
      new Notification(`${what} ${last.ok ? "finished" : "stopped"}`, { body: (st.lines.slice(-1)[0] || "").slice(0, 140), tag: "crawler-run" });
    }

    async function send(action) {
      if (!st) return;
      try {
        const r = await fetch("/api/run/" + action, { method: "POST", headers: { "X-Run-Token": st.token } });
        const j = await r.json(); if (!j.ok) status.textContent = j.message;
      } catch (e) { status.textContent = "Couldn't reach the local server."; }
      poll();
    }

    // the Pixel terminal's Start button: the same request as Check now, with the same token (no new way in)
    window.runJob = async job => { if (!st) await poll(); return send(job); };

    const open = on => {
      panel.hidden = !on; btn.setAttribute("aria-expanded", on);
      if (on) { poll(); loadDay(); (panel.querySelector(".run-act:not(:disabled)") || panel.querySelector(".set-x")).focus(); }
    };
    btn.onclick = () => open(panel.hidden);
    document.getElementById("runX").onclick = () => { open(false); btn.focus(); };
    panel.querySelectorAll("[data-job]").forEach(b => b.onclick = () => send(b.dataset.job));
    const every = () => +((window.SETTINGS || {}).runEvery) || 5;   // Settings → Run panel
    loopBox.onchange = () => send(loopBox.checked ? `loop-on?every=${every()}` : "loop-off");
    // a new interval in Settings takes effect right away if Keep checking is on
    window.runEveryChanged = () => { if (st && st.loop) send(`loop-on?every=${every()}`); };
    document.getElementById("runStop").onclick = () => send("stop");

    // ---- "Check every day": macOS's own scheduler (schedule.py), so it runs even with the page and server closed ----
    const dayOn = document.getElementById("dayOn"), dayAt = document.getElementById("dayAt"), dayText = document.getElementById("dayText");
    async function loadDay() {
      let d; try { d = await (await fetch("/api/schedule", { cache: "no-store" })).json(); } catch (e) { return; }
      dayOn.checked = !!d.on;
      if (d.at) dayAt.value = d.at.padStart(5, "0");
      dayText.textContent = d.unsupported ? "Only on a Mac." : d.on
        ? `On: every day at ${d.at}${d.loaded === false ? " (macOS hasn't loaded it: switch it off and on)" : ""}${d.last_exit != null ? `. Last run ended with code ${d.last_exit}${d.last_exit === "0" ? " (fine)" : ""}` : ""}.`
        : "Off. Runs one check a day by itself, even with this page closed.";
    }
    async function setDay(on) {
      if (!st) return;
      try {
        const r = await fetch(`/api/schedule/${on ? "on" : "off"}?at=${encodeURIComponent(dayAt.value || "07:00")}`, { method: "POST", headers: { "X-Run-Token": st.token } });
        const j = await r.json(); if (!j.ok) dayText.textContent = j.message; else await loadDay();
      } catch (e) { dayText.textContent = "Couldn't reach the local server."; }
    }
    dayOn.onchange = () => setDay(dayOn.checked);
    dayAt.onchange = () => { if (dayOn.checked) setDay(true); };   // a new time while it's on moves it

    // ---- the watchlist editor: add or remove companies (server.py writes watchlist.txt) ----
    const wl = document.getElementById("wlBox"), wlMsg = document.getElementById("wlMsg"), sel = document.getElementById("wlSector");
    let list = null;
    const say = (text, bad, undo) => {
      wlMsg.textContent = text; wlMsg.classList.toggle("bad", !!bad);
      if (undo) { const b = document.createElement("button"); b.type = "button"; b.textContent = "Undo"; b.onclick = undo; wlMsg.append(b); }
    };
    async function loadList() {
      try { list = await (await fetch("/api/watchlist", { cache: "no-store" })).json(); } catch (e) { list = null; }
      drawList();
    }
    function drawList() {
      const box = document.getElementById("wlList");
      if (!list) { box.textContent = "Couldn't read the list from the local server."; return; }
      const secs = Object.entries(list.sectors), busy = !!(st && st.running);
      document.getElementById("wlCount").textContent = secs.reduce((n, [, ts]) => n + ts.length, 0);
      box.innerHTML = secs.map(([s, ts]) => `<p class="wl-sec">${esc(s)}</p><div class="wl-chips">` + ts.map(t =>
        `<span class="wl-chip">${esc(t)}<button type="button" data-t="${esc(t)}" data-s="${esc(s)}" aria-label="Stop watching ${esc(t)}" title="Stop watching ${esc(t)}"${busy ? " disabled" : ""}>×</button></span>`).join("") + "</div>").join("");
      const was = sel.value;
      sel.innerHTML = secs.map(([s]) => `<option>${esc(s)}</option>`).join("") + `<option value="__new">New sector…</option>`;
      if ([...sel.options].some(o => o.value === was)) sel.value = was;
      box.querySelectorAll("button[data-t]").forEach(b => b.onclick = () => change("remove", { ticker: b.dataset.t }, b.dataset.s));
      document.querySelector(".wl-go").disabled = busy;
    }
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    async function change(action, body, sector) {
      if (!st) return;
      try {
        const r = await fetch("/api/watchlist/" + action, { method: "POST", headers: { "X-Run-Token": st.token, "Content-Type": "application/json" }, body: JSON.stringify(body) });
        const j = await r.json();
        // removing can be undone: add it back to the sector it came from
        say(j.message, !j.ok, j.ok && action === "remove" ? () => change("add", { ticker: body.ticker, sector, name: (list.names || {})[body.ticker] || "" }) : null);
        if (j.ok && action === "add") document.getElementById("wlTicker").value = "";
      } catch (e) { say("Couldn't reach the local server.", true); }
      loadList();
    }
    sel.onchange = () => { document.getElementById("wlNewWrap").hidden = sel.value !== "__new"; if (sel.value === "__new") document.getElementById("wlNew").focus(); };
    document.getElementById("wlAdd").onsubmit = ev => {
      ev.preventDefault();
      const sector = sel.value === "__new" ? document.getElementById("wlNew").value.trim() : sel.value;
      if (!sector) return say("Give the new sector a name.", true);
      change("add", { ticker: document.getElementById("wlTicker").value.trim(), sector });
    };
    wl.ontoggle = () => { if (wl.open) loadList(); };
    const drawWas = draw;
    draw = function () { drawWas(); wl.hidden = !st; if (wl.open && list) drawList(); };
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && !panel.hidden) { open(false); btn.focus(); }
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
      if (!typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey && (ev.key === "r" || ev.key === "R")) { ev.preventDefault(); open(panel.hidden); }
    });
    document.addEventListener("click", ev => { if (!panel.hidden && !panel.contains(ev.target) && !btn.contains(ev.target)) open(false); });
    poll();
  })();
"""
