"""
dashboard/command_bar.py: press Cmd+K (Ctrl+K off a Mac), type, and jump to a company, a section, a sector or a kind
of finding. The list is built from what's on the page when it opens, so it always matches the page.
"""

CMD_BTN = ('<button type="button" class="cmd-open" id="cmdOpen" aria-haspopup="dialog" aria-keyshortcuts="Meta+K Control+K">'
           '<span>Jump to…</span><kbd id="cmdKey">⌘K</kbd></button>')

CMD_HTML = '''<div class="cmd" id="cmd" hidden role="dialog" aria-modal="true" aria-label="Jump to">
  <div class="cmd-box">
    <input id="cmdQ" type="text" autocomplete="off" spellcheck="false" placeholder="A company, a section, a sector or a kind of finding"
      role="combobox" aria-expanded="true" aria-controls="cmdList" aria-autocomplete="list">
    <ul id="cmdList" role="listbox"></ul>
    <p class="cmd-help"><kbd>↑</kbd><kbd>↓</kbd> to choose · <kbd>Enter</kbd> to go · <kbd>Esc</kbd> to close</p>
  </div></div>'''


CSS = """
  /* ---- command bar ---- */
  .cmd-open { display:inline-flex; align-items:center; gap:10px; background:var(--card); color:var(--dim); border:1px solid var(--line); border-radius:999px;
              padding:4px 6px 4px 12px; font:500 13px var(--sans); height:31px; cursor:pointer; white-space:nowrap; }
  .cmd-open:hover { color:var(--text); border-color:var(--line2); }
  kbd { font:600 11px var(--sans); color:var(--dim); border:1px solid var(--line2); border-bottom-width:2px; border-radius:5px; padding:0 5px; background:var(--card2); }
  .cmd { position:fixed; inset:0; z-index:90; background:rgba(8,13,18,.62); display:flex; justify-content:center; align-items:flex-start; padding:12vh 16px 0; }
  .cmd[hidden] { display:none; }
  .cmd-box { width:min(620px, 100%); background:var(--card); border:1px solid var(--line2); border-radius:var(--r); box-shadow:0 24px 60px rgba(0,0,0,.45); overflow:hidden; }
  #cmdQ { width:100%; background:transparent; border:0; border-bottom:1px solid var(--line); color:var(--text); font:500 17px var(--sans); padding:16px 18px; outline:none; }
  #cmdQ::placeholder { color:var(--faint); }
  #cmdList { list-style:none; margin:0; padding:6px; max-height:52vh; overflow-y:auto; }
  #cmdList li { display:flex; align-items:baseline; gap:10px; padding:8px 12px; border-radius:8px; cursor:pointer; }
  #cmdList li b { color:var(--text); font-weight:700; min-width:58px; }
  #cmdList li span { color:var(--dim); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  #cmdList li em { margin-left:auto; font-style:normal; font-size:11.5px; color:var(--faint); white-space:nowrap; }
  #cmdList li[aria-selected=true] { background:var(--card2); box-shadow:inset 3px 0 0 var(--amber); }
  #cmdList .cmd-none { color:var(--faint); cursor:default; }
  .cmd-help { margin:0; padding:8px 16px 10px; border-top:1px solid var(--line); color:var(--faint); font-size:12px; }
  .cmd-help kbd { margin-right:2px; }
  @media (prefers-reduced-motion: no-preference) { .cmd-box { animation:cmdIn .14s ease-out; } }
  @keyframes cmdIn { from { transform:translateY(-6px); opacity:0; } }
"""

JS = r"""
  // ---- command bar: Cmd+K (Ctrl+K off a Mac), then type a company, a section, a sector or a kind of finding ----
  (function commandBar() {
    const box = document.getElementById("cmd"), q = document.getElementById("cmdQ"), list = document.getElementById("cmdList");
    if (!box) return;
    let items = [], hits = [], at = 0, back = null;
    const go = el => { if (el) { el.scrollIntoView({ behavior: "smooth", block: "start" }); } };
    // built when opened, from what's on the page now, so it always matches the page
    const collect = () => {
      const out = [];
      $$(".co[data-t]").forEach(c => {
        const name = (c.querySelector(".co-top span") || {}).textContent || "";
        out.push({ k: c.dataset.t, d: name.trim(), tag: "Company", run: () => openDeep(c.dataset.t) });
      });
      $$(".jump a").forEach(a => out.push({ k: a.textContent.trim(), d: "Go to this section", tag: "Section", run: () => go(document.querySelector(a.getAttribute("href"))) }));
      $$(".chip[data-s]").forEach(c => out.push({ k: c.textContent.trim(), d: "Show only this sector", tag: "Sector", run: () => { c.click(); go(document.getElementById("findings")); } }));
      $$(".rchip[data-r]").forEach(c => { if (c.dataset.r !== "ALL") out.push({ k: c.textContent.replace(/\s*\(\d+\)$/, "").trim(), d: "Findings of this kind", tag: "Finding", run: () => { c.click(); go(document.getElementById("fgrid")); } }); });
      ["high", "medium", "low"].forEach(s => out.push({ k: s[0].toUpperCase() + s.slice(1) + " strength", d: "Only " + s + "-strength findings", tag: "Strength",
        run: () => { if (window.setStrength) setStrength(s); go(document.getElementById("fgrid")); } }));
      return out;
    };
    const score = (it, w) => {   // 0 = no match; higher = better: a ticker typed exactly, then starts-with, then anywhere
      const k = it.k.toLowerCase(), d = it.d.toLowerCase();
      if (!w) return 1;
      if (k === w) return 100;
      if (k.startsWith(w)) return 60 - k.length / 10;
      if (d.startsWith(w) || d.includes(" " + w)) return 40;
      if (k.includes(w)) return 30;
      if (d.includes(w)) return 10;
      return 0;
    };
    const draw = () => {
      const w = q.value.trim().toLowerCase();
      hits = items.map(it => [score(it, w), it]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, 40).map(x => x[1]);
      at = Math.min(at, Math.max(hits.length - 1, 0));
      list.innerHTML = hits.length ? hits.map((it, i) =>
        `<li id="cmd${i}" role="option" aria-selected="${i === at}" data-i="${i}"><b>${esc(it.k)}</b><span>${esc(it.d)}</span><em>${it.tag}</em></li>`).join("")
        : `<li class="cmd-none" role="option" aria-disabled="true">Nothing called that on this page.</li>`;
      q.setAttribute("aria-activedescendant", hits.length ? "cmd" + at : "");
      const sel = document.getElementById("cmd" + at); if (sel) sel.scrollIntoView({ block: "nearest" });
    };
    const open = () => { back = document.activeElement; items = collect(); q.value = ""; at = 0; box.hidden = false; draw(); q.focus(); };
    const close = () => { box.hidden = true; if (back && back.focus) back.focus(); };
    const run = i => { const it = hits[i]; if (!it) return; close(); it.run(); };
    document.getElementById("cmdOpen").onclick = open;
    if (!/Mac|iPhone|iPad/.test(navigator.platform)) document.getElementById("cmdKey").textContent = "Ctrl K";
    q.addEventListener("input", () => { at = 0; draw(); });
    q.addEventListener("keydown", ev => {
      if (ev.key === "ArrowDown") { ev.preventDefault(); at = Math.min(at + 1, hits.length - 1); draw(); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); at = Math.max(at - 1, 0); draw(); }
      else if (ev.key === "Enter") { ev.preventDefault(); run(at); }
      else if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); close(); }
    });
    list.addEventListener("click", ev => { const li = ev.target.closest("li[data-i]"); if (li) run(+li.dataset.i); });
    box.addEventListener("click", ev => { if (ev.target === box) close(); });
    document.addEventListener("keydown", ev => {
      // "/" is already "search the filings", so the command bar has its own key
      if (ev.key.toLowerCase() === "k" && (ev.metaKey || ev.ctrlKey) && !ev.altKey) {
        ev.preventDefault(); box.hidden ? open() : close();
      }
    });
  })();
"""
