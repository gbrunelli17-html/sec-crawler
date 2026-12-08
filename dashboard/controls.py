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
    <button type="button" class="run-act run-main" data-job="check"><b>Check now</b><span>Reads new SEC filings for all 61 companies, then refreshes this page. A few minutes.</span></button>
    <label class="run-act run-loop"><span><b>Keep checking</b><span id="runEvery">Checks again every 5 minutes while this server is running.</span></span>
      <input type="checkbox" id="runLoop"><i aria-hidden="true"></i></label>
    <button type="button" class="run-act" data-job="news"><b>Fill in news</b><span>Asks GDELT for news counts, one company every 10 seconds, for up to an hour. No SEC requests.</span></button>
    <button type="button" class="run-act" data-job="rebuild"><b>Rebuild the page</b><span>Works out the findings again from saved data. No internet, a few seconds.</span></button>
  </div>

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
  .run-btn { display:inline-flex; align-items:center; gap:8px; background:var(--text); color:var(--bg); border:0; border-radius:8px;
             padding:6px 13px 6px 11px; font:700 13px var(--sans); cursor:pointer; transition:transform .1s; }
  .run-btn:active { transform:translateY(1px); }
  .run-btn:focus-visible { outline:2px solid var(--amber); outline-offset:2px; }
  .run-dot { width:8px; height:8px; border-radius:50%; background:var(--faint); box-shadow:0 0 0 2px color-mix(in srgb, var(--bg) 25%, transparent); }
  .run-btn[data-state=running] .run-dot { background:var(--amber); animation:run-pulse 1.2s ease-in-out infinite; }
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
  .run-act:focus-visible { outline:2px solid var(--amber); outline-offset:1px; }
  .run-act:disabled { opacity:.45; cursor:not-allowed; }
  .run-act.run-main { background:var(--card2); border-color:var(--faint); }
  .run-act.busy { border-color:var(--amber); }
  .run-act.busy b::after { content:" · running"; color:var(--amber); font-weight:600; }
  /* the loop switch: the same look as the Settings toggles */
  .run-loop { flex-direction:row; align-items:center; justify-content:space-between; gap:12px; }
  .run-loop > span { display:flex; flex-direction:column; gap:3px; }
  .run-loop b { color:var(--text); }
  .run-loop input { position:absolute; opacity:0; pointer-events:none; }
  .run-loop i { flex:none; width:36px; height:20px; border-radius:999px; background:var(--line2); position:relative; transition:background-color .15s; }
  .run-loop i::after { content:""; position:absolute; left:3px; top:3px; width:14px; height:14px; border-radius:50%; background:var(--text); transition:transform .15s; }
  .run-loop input:checked + i { background:var(--accent); }
  .run-loop input:checked + i::after { transform:translateX(16px); }
  .run-loop input:focus-visible + i { outline:2px solid var(--amber); outline-offset:2px; }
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
  @media (max-width:760px) { .run-panel { top:auto; bottom:12px; right:12px; left:12px; width:auto; max-height:75vh; } }
"""

JS = r"""
  // ---- Run panel: buttons that ask the local server (server.py) to run the crawler ----
  (function runPanel() {
    const btn = document.getElementById("ctlBtn"); if (!btn) return;
    const panel = document.getElementById("runPanel"), log = document.getElementById("runLog");
    const status = document.getElementById("runStatus"), loopBox = document.getElementById("runLoop");
    const served = location.protocol === "http:" && /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
    let st = null, timer = null, wasRunning = null, seenEnd = null;
    const ago = s => { s = Math.max(0, Math.round(s)); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`; };
    const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    const NAMES = { check: "check", news: "news fill-in", rebuild: "rebuild" };

    function draw() {
      const off = !st;
      document.getElementById("runOff").hidden = !off;
      document.getElementById("runActs").hidden = off;
      btn.dataset.state = off ? "off" : st.running ? "running" : st.loop ? "loop" : "idle";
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
    }

    async function poll() {
      clearTimeout(timer);
      if (!served) { st = null; draw(); return; }
      try { st = await (await fetch("/api/run", { cache: "no-store" })).json(); } catch (e) { st = null; }
      draw();
      // a job that rewrites the page just ended: load the new page (the open tab and filters come back)
      if (st && wasRunning && !st.running && st.last && st.last.ended !== seenEnd) notifyDone(st.last);
      if (st && wasRunning && !st.running && st.last && st.last.ended !== seenEnd && st.last.ok && st.last.job !== "news") {
        status.innerHTML = "<b>Done.</b> Loading the new page…";
        setTimeout(() => location.reload(), 900); return;
      }
      if (st && st.last) seenEnd = seenEnd ?? st.last.ended;
      wasRunning = st && st.running;
      timer = setTimeout(poll, st && (st.running || !panel.hidden) ? 1500 : 8000);
    }

    // Settings → "Notify me when a run finishes"
    function notifyDone(last) {
      if (!(window.SETTINGS || {}).runNotify || !("Notification" in window) || Notification.permission !== "granted") return;
      const what = { check: "Check", news: "News fill-in", rebuild: "Rebuild" }[last.job] || "Run";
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

    const open = on => {
      panel.hidden = !on; btn.setAttribute("aria-expanded", on);
      if (on) { poll(); (panel.querySelector(".run-act:not(:disabled)") || panel.querySelector(".set-x")).focus(); }
    };
    btn.onclick = () => open(panel.hidden);
    document.getElementById("runX").onclick = () => { open(false); btn.focus(); };
    panel.querySelectorAll("[data-job]").forEach(b => b.onclick = () => send(b.dataset.job));
    const every = () => +((window.SETTINGS || {}).runEvery) || 5;   // Settings → Run panel
    loopBox.onchange = () => send(loopBox.checked ? `loop-on?every=${every()}` : "loop-off");
    // a new interval in Settings takes effect right away if Keep checking is on
    window.runEveryChanged = () => { if (st && st.loop) send(`loop-on?every=${every()}`); };
    document.getElementById("runStop").onclick = () => send("stop");
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && !panel.hidden) { open(false); btn.focus(); }
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
      if (!typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey && (ev.key === "r" || ev.key === "R")) { ev.preventDefault(); open(panel.hidden); }
    });
    document.addEventListener("click", ev => { if (!panel.hidden && !panel.contains(ev.target) && !btn.contains(ev.target)) open(false); });
    poll();
  })();
"""
