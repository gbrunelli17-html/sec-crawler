"""
dashboard/themes.py: colour themes for the page, and the Colors button in the top bar.

A theme changes the page's surfaces and text (the --bg, --card, --line, --text ... variables). A highlight
colour changes the "lit" things: the open tab's lamp, focus rings, the "new" badges.

What never changes: the data colours. Buys/up stay teal #2bb3a3, sales/down orange #f0703c, high findings
amber (CLAUDE.md: they're colourblind-checked, and every chart and legend uses them). The live crawl keeps its
own look and its own spider colours.

The colours go on <html> as inline variables (not a class), because pop-out windows copy the page's inline
style: that way a pop-out has the same theme.
"""
import json

# name: (label, bg, card, card2, line, line2, text, dim, faint)
THEMES = {
    "microfiche": ("Microfiche", "#0f1923", "#152331", "#1b2b3b", "#233444", "#30455a", "#e9eef3", "#93a4b3", "#62778a"),
    "midnight":   ("Midnight",   "#0a0e17", "#111827", "#172033", "#1f2a3d", "#2c3a52", "#e8edf5", "#93a0b8", "#64718a"),
    "slate":      ("Slate",      "#121628", "#191e35", "#212742", "#2a3150", "#384169", "#e9ebf7", "#9aa0c2", "#6a7092"),
    "ocean":      ("Ocean",      "#0a1a22", "#0f2430", "#14303e", "#1b3b4b", "#275063", "#e4f1f5", "#8fb0bd", "#5f818e"),
    "forest":     ("Forest",     "#0d1a15", "#13241d", "#193026", "#213b30", "#2d4d3f", "#e6f0ea", "#93ab9f", "#63796f"),
    "plum":       ("Plum",       "#171221", "#1f182c", "#282037", "#322843", "#433757", "#eee9f5", "#a99fb9", "#786e8a"),
    "oxblood":    ("Oxblood",    "#1a1012", "#24171a", "#2e1e22", "#3a272c", "#4d353b", "#f3e9ea", "#b5a0a4", "#846e72"),
    "espresso":   ("Espresso",   "#17130f", "#201b16", "#2a231d", "#352d25", "#463c32", "#f1ebe4", "#b0a597", "#7f7467"),
    "graphite":   ("Graphite",   "#121314", "#1a1b1d", "#222326", "#2c2e31", "#3a3d41", "#ececec", "#a3a5a8", "#707377"),
    "ink":        ("Ink",        "#000000", "#0c0c0d", "#151517", "#222226", "#303036", "#f2f2f2", "#a0a0a6", "#6c6c72"),
}
VARS = ("--bg", "--card", "--card2", "--line", "--line2", "--text", "--dim", "--faint")

# the highlight ("lit") colour: none of these is teal or orange, so it never looks like a buy or a sale
LITS = {
    "amber": ("Amber", "#f0b45a"), "gold": ("Gold", "#e8cc4a"), "rose": ("Rose", "#ff6fa8"), "violet": ("Violet", "#a78bfa"),
    "sky": ("Sky", "#5cc8ff"), "lime": ("Lime", "#c6f05a"), "white": ("White", "#ffffff"),
}

# for the browser: {name: {"--bg": "#..", ...}}, and {name: "#.."}
THEMES_JSON = json.dumps({k: dict(zip(VARS, v[1:])) for k, v in THEMES.items()})
LITS_JSON = json.dumps({k: v[1] for k, v in LITS.items()})

# runs in <head> (inside settings.HEAD_JS, after SETTINGS is read), so the page never flashes the default colours
HEAD_JS = f"""
  window.THEMES = {THEMES_JSON}; window.LITS = {LITS_JSON};
  window.applyColors = (theme, lit, el) => {{
    el = el || document.documentElement;
    const t = THEMES[theme] || THEMES.microfiche;
    Object.entries(t).forEach(([k, v]) => el.style.setProperty(k, v));
    el.style.setProperty("--lit", LITS[lit] || LITS.amber);
  }};
  applyColors(SETTINGS.theme, SETTINGS.lit);
"""


def swatch(key, t):
    """A little card in the theme's own colours: its surface, a card on it, a line of text."""
    label, bg, card, card2, line, line2, text, dim, faint = t
    return (f'<button type="button" class="th-sw" data-theme="{key}" aria-pressed="false" title="{label}" '
            f'style="--sw-bg:{bg};--sw-card:{card2};--sw-line:{line2};--sw-text:{text};--sw-dim:{dim}">'
            f'<span class="th-prev" aria-hidden="true"><i></i><i></i><i></i></span><span class="th-name">{label}</span></button>')


def lit_dot(key, v):
    label, color = v
    return (f'<button type="button" class="th-lit" data-lit="{key}" aria-pressed="false" title="{label}" style="--dot:{color}">'
            f'<span aria-hidden="true"></span>{label}</button>')


PICKER = (f'<div class="th-grid" role="group" aria-label="Theme">{"".join(swatch(k, t) for k, t in THEMES.items())}</div>'
          f'<p class="th-label">Highlight</p><div class="th-lits" role="group" aria-label="Highlight colour">'
          f'{"".join(lit_dot(k, v) for k, v in LITS.items())}</div>')

BUTTON_HTML = ('<button class="th-btn" id="thBtn" aria-haspopup="dialog" aria-controls="thPop" aria-expanded="false" title="Colors (T)">'
               '<span class="th-chip" aria-hidden="true"></span>Colors</button>')

POP_HTML = f"""
<div class="th-pop" id="thPop" hidden role="dialog" aria-labelledby="thTitle">
  <div class="th-head"><h2 id="thTitle">Colors</h2><button class="set-x" id="thX" aria-label="Close">×</button></div>
  <p class="th-sub">Hover to preview, click to keep. Buys stay teal, sales orange and high findings amber in every theme.</p>
  {PICKER}
  <div class="th-foot"><button type="button" class="th-rand" id="thRand">Surprise me</button>
    <button type="button" class="th-reset" id="thReset">Back to Microfiche</button></div>
</div>"""

# the same picker inside Settings
SETTINGS_HTML = f"""
  <section class="set-grp th-in-settings"><h3>Colors</h3>
    <p class="set-hint">The page's theme and highlight. Buys, sales and high findings keep their colours.</p>
    {PICKER}
  </section>
"""

CSS = r"""
  /* ---- colour themes ---- */
  :root { --lit:var(--amber); }
  body { transition:background-color .25s, color .25s; }
  .th-btn { display:inline-flex; align-items:center; gap:7px; background:transparent; color:var(--text); border:1px solid var(--line2);
            border-radius:8px; padding:5px 11px; font:600 13px var(--sans); cursor:pointer; }
  .th-btn:hover { border-color:var(--faint); }
  .th-btn:focus-visible, .th-sw:focus-visible, .th-lit:focus-visible { outline:2px solid var(--lit); outline-offset:2px; }
  /* the button's chip: the current surface, card and highlight in one little sheet */
  .th-chip { width:16px; height:12px; border-radius:3px; border:1px solid var(--line2);
             background:linear-gradient(90deg, var(--bg) 0 33%, var(--card2) 33% 66%, var(--lit) 66%); }
  .th-pop { position:fixed; z-index:60; top:64px; right:max(16px, calc((100vw - 1180px) / 2)); width:min(480px, calc(100vw - 32px));
            max-height:calc(100vh - 88px); overflow:auto; background:var(--card); border:1px solid var(--line2); border-radius:var(--r);
            box-shadow:0 24px 48px -16px rgba(0,0,0,.7); padding:16px 18px 18px; }
  /* its own header style: the public page has no Run panel to borrow one from */
  .th-head { display:flex; align-items:center; justify-content:space-between; }
  .th-head h2 { margin:0; font-size:17px; }
  .th-sub { margin:4px 0 14px; color:var(--dim); font-size:13px; }
  .th-grid { display:grid; grid-template-columns:repeat(5, 1fr); gap:8px; }
  .th-sw { display:flex; flex-direction:column; gap:5px; padding:0; background:none; border:0; cursor:pointer; color:var(--dim); font:600 11.5px var(--sans); }
  .th-prev { position:relative; display:block; height:52px; border-radius:8px; background:var(--sw-bg); border:2px solid var(--line2);
             overflow:hidden; transition:border-color .15s, transform .15s; }
  .th-prev i { position:absolute; left:7px; right:7px; border-radius:3px; }
  .th-prev i:nth-child(1) { top:8px; height:18px; background:var(--sw-card); border:1px solid var(--sw-line); }
  .th-prev i:nth-child(2) { top:32px; height:4px; right:20px; background:var(--sw-text); opacity:.9; }
  .th-prev i:nth-child(3) { top:40px; height:3px; right:34px; background:var(--sw-dim); }
  .th-sw:hover .th-prev { transform:translateY(-2px); border-color:var(--faint); }
  .th-sw[aria-pressed=true] .th-prev { border-color:var(--lit); }
  .th-sw[aria-pressed=true] .th-name { color:var(--text); }
  .th-label { margin:16px 0 8px; color:var(--faint); font-size:12.5px; font-weight:600; }
  .th-lits { display:flex; flex-wrap:wrap; gap:6px; }
  .th-lit { display:inline-flex; align-items:center; gap:7px; background:var(--bg); color:var(--dim); border:1px solid var(--line2);
            border-radius:999px; padding:4px 11px 4px 6px; font:600 12px var(--sans); cursor:pointer; }
  .th-lit span { width:14px; height:14px; border-radius:50%; background:var(--dot); box-shadow:0 0 8px color-mix(in srgb, var(--dot) 55%, transparent); }
  .th-lit[aria-pressed=true] { color:var(--text); border-color:var(--dot); }
  .th-foot { display:flex; gap:8px; margin-top:16px; }
  .th-rand { background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:6px 12px; font:700 12.5px var(--sans); cursor:pointer; }
  .th-reset { background:transparent; color:var(--dim); border:1px solid var(--line2); border-radius:7px; padding:6px 12px; font:600 12.5px var(--sans); cursor:pointer; }
  @media (max-width:760px) { .th-pop { top:auto; bottom:12px; right:12px; left:12px; width:auto; max-height:75vh; } .th-grid { grid-template-columns:repeat(3, 1fr); } }
"""

JS = r"""
  // ---- colours: the Colors button and the same picker in Settings ----
  (function colors() {
    const btn = document.getElementById("thBtn"), pop = document.getElementById("thPop");
    if (!btn) return;
    const keep = () => applyColors(S.theme, S.lit);   // put the saved choice back (after a hover preview)
    function mark() {
      $$(".th-sw").forEach(b => b.setAttribute("aria-pressed", b.dataset.theme === S.theme));
      $$(".th-lit").forEach(b => b.setAttribute("aria-pressed", b.dataset.lit === S.lit));
    }
    function choose(theme, lit) {
      if (theme) S.theme = theme;
      if (lit) S.lit = lit;
      saveSettings(); keep(); mark();
      // open pop-out windows take the new colours too
      Object.values(typeof PARTS === "object" ? PARTS : {}).forEach(p => { try { applyColors(S.theme, S.lit, p.w.document.documentElement); } catch (e) {} });
    }
    $$(".th-sw").forEach(b => {
      b.onclick = () => choose(b.dataset.theme);
      b.onmouseenter = b.onfocus = () => applyColors(b.dataset.theme, S.lit);   // preview
      b.onmouseleave = b.onblur = keep;
    });
    $$(".th-lit").forEach(b => {
      b.onclick = () => choose(null, b.dataset.lit);
      b.onmouseenter = b.onfocus = () => applyColors(S.theme, b.dataset.lit);
      b.onmouseleave = b.onblur = keep;
    });
    document.getElementById("thRand").onclick = () => {
      const pick = (o, now) => { const ks = Object.keys(o).filter(k => k !== now); return ks[Math.floor(Math.random() * ks.length)]; };
      choose(pick(THEMES, S.theme), pick(LITS, S.lit));
    };
    document.getElementById("thReset").onclick = () => choose("microfiche", "amber");
    const open = on => { pop.hidden = !on; btn.setAttribute("aria-expanded", on); if (on) (pop.querySelector('.th-sw[aria-pressed=true]') || pop.querySelector(".th-sw")).focus(); };
    btn.onclick = () => open(pop.hidden);
    document.getElementById("thX").onclick = () => { open(false); btn.focus(); };
    document.addEventListener("click", ev => { if (!pop.hidden && !pop.contains(ev.target) && !btn.contains(ev.target)) open(false); });
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && !pop.hidden) { open(false); btn.focus(); }
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
      if (!typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey && (ev.key === "t" || ev.key === "T")) { ev.preventDefault(); open(pop.hidden); }
    });
    APPLY.theme = APPLY.lit = keep;   // Reset and the quick setups
    mark();
  })();
"""
