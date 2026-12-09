"""
dashboard/themes.py: every colour choice on the page, in one place.

  - Page themes: the surfaces and text (--bg, --card, --line, --text ...). Dark ones and light ones, in the spirit
    of code-editor themes, with their own names.
  - Highlight: the "lit" things (the open tab's lamp, focus rings, "new" badges).
  - Spider colours: the live crawl's spider (legs, tips, glow). The live crawl and Settings both read this list.

What never changes: the data colours. Buys/up stay teal #2bb3a3, sales/down orange #f0703c, high findings amber
(CLAUDE.md: colourblind-checked, and every chart and legend uses them). None of the highlight colours is teal or
orange, so nothing lit can be mistaken for a buy or a sale.

The colours go on <html> as inline variables, because pop-out windows copy the page's inline style: that way a
pop-out has the same theme.
"""
import json

# name: (label, scheme, bg, card, card2, line, line2, text, dim, faint)
THEMES = {
    # --- dark ---
    "microfiche": ("Microfiche", "dark", "#0f1923", "#152331", "#1b2b3b", "#233444", "#30455a", "#e9eef3", "#93a4b3", "#62778a"),
    "midnight":   ("Midnight",   "dark", "#0a0e17", "#111827", "#172033", "#1f2a3d", "#2c3a52", "#e8edf5", "#93a0b8", "#64718a"),
    "slate":      ("Slate",      "dark", "#121628", "#191e35", "#212742", "#2a3150", "#384169", "#e9ebf7", "#9aa0c2", "#6a7092"),
    "ocean":      ("Ocean",      "dark", "#0a1a22", "#0f2430", "#14303e", "#1b3b4b", "#275063", "#e4f1f5", "#8fb0bd", "#5f818e"),
    "cobalt":     ("Cobalt",     "dark", "#0b1c30", "#12263d", "#18304b", "#1f3a58", "#2c4d73", "#eef4ff", "#9fb6d6", "#6a83a8"),
    "arctic":     ("Arctic",     "dark", "#242933", "#2e3440", "#353c4a", "#3b4252", "#4c566a", "#eceff4", "#b8c0d0", "#7b88a1"),
    "night-city": ("Night City", "dark", "#16161e", "#1a1b26", "#1f2335", "#292e42", "#3b4261", "#c0caf5", "#9aa5ce", "#636c97"),
    "mocha":      ("Mocha",      "dark", "#11111b", "#1e1e2e", "#24273a", "#313244", "#45475a", "#cdd6f4", "#a6adc8", "#6c7086"),
    "vampire":    ("Vampire",    "dark", "#1e1f29", "#282a36", "#2f3241", "#383a4a", "#4a4d63", "#f8f8f2", "#b4b7cf", "#7a7ea0"),
    "neon-dusk":  ("Neon Dusk",  "dark", "#1a1428", "#241b35", "#2b2142", "#34284f", "#4a3a6b", "#f5eefe", "#b9a8d4", "#7d6b9e"),
    "plum":       ("Plum",       "dark", "#171221", "#1f182c", "#282037", "#322843", "#433757", "#eee9f5", "#a99fb9", "#786e8a"),
    "onyx":       ("Onyx",       "dark", "#21252b", "#282c34", "#2c313a", "#353b45", "#454c59", "#e3e6eb", "#abb2bf", "#737b89"),
    "monolith":   ("Monolith",   "dark", "#1e1f1c", "#272822", "#2f302a", "#3a3b33", "#49483e", "#f8f8f2", "#c2c1b0", "#807d68"),
    "campfire":   ("Campfire",   "dark", "#1d2021", "#282828", "#32302f", "#3c3836", "#504945", "#ebdbb2", "#bdae93", "#887b6e"),
    "solar-dusk": ("Solar Dusk", "dark", "#00212b", "#002b36", "#073642", "#0d3d4a", "#2a5561", "#eee8d5", "#93a1a1", "#6c8288"),
    "forest":     ("Forest",     "dark", "#0d1a15", "#13241d", "#193026", "#213b30", "#2d4d3f", "#e6f0ea", "#93ab9f", "#63796f"),
    "terminal":   ("Terminal",   "dark", "#020a04", "#071209", "#0c1a0f", "#142619", "#1e3a25", "#d9f5df", "#8fbf99", "#5a8665"),
    "oxblood":    ("Oxblood",    "dark", "#1a1012", "#24171a", "#2e1e22", "#3a272c", "#4d353b", "#f3e9ea", "#b5a0a4", "#846e72"),
    "espresso":   ("Espresso",   "dark", "#17130f", "#201b16", "#2a231d", "#352d25", "#463c32", "#f1ebe4", "#b0a597", "#7f7467"),
    "graphite":   ("Graphite",   "dark", "#121314", "#1a1b1d", "#222326", "#2c2e31", "#3a3d41", "#ececec", "#a3a5a8", "#707377"),
    "ink":        ("Ink",        "dark", "#000000", "#0c0c0d", "#151517", "#222226", "#303036", "#f2f2f2", "#a0a0a6", "#6c6c72"),
    "cartridge":  ("Cartridge",  "dark", "#17142a", "#211c3a", "#29234a", "#352d5c", "#4a4080", "#f2eeff", "#b4abd8", "#7e75aa"),   # pixel: an indigo game-menu box
    "contrast":   ("Contrast",   "dark", "#000000", "#000000", "#0d0d0d", "#8a8a8a", "#ffffff", "#ffffff", "#e6e6e6", "#c2c2c2"),
    # --- light ---
    "paper":      ("Paper",      "light", "#f4f3ef", "#ffffff", "#faf9f6", "#e2e0d8", "#cbc8bd", "#1c1d21", "#50555e", "#73787f"),
    "daylight":   ("Daylight",   "light", "#f6f8fa", "#ffffff", "#f3f5f7", "#d8dee4", "#bfc7cf", "#1f2328", "#4f5862", "#6e7781"),
    "snow":       ("Snow",       "light", "#e5e9f0", "#eceff4", "#e3e8ef", "#cfd6e1", "#b5bfce", "#2e3440", "#4c566a", "#677389"),
    "latte":      ("Latte",      "light", "#e6e9ef", "#eff1f5", "#e9ecf2", "#ccd0da", "#b4b9c6", "#3c3f56", "#5c5f77", "#73768c"),
    "solar-day":  ("Solar Day",  "light", "#f1ebd8", "#fdf6e3", "#f6efd9", "#e2d9bf", "#cfc4a4", "#073642", "#4f6268", "#6c7a7d"),
    "quiet":      ("Quiet",      "light", "#f3f3f3", "#fdfdfd", "#f0f0f0", "#dcdcdc", "#c4c4c4", "#222222", "#555555", "#727272"),
    "blush":      ("Blush",      "light", "#f7eff1", "#fffafb", "#f9f1f3", "#ead8dd", "#d8bfc6", "#2a1c21", "#5e4b51", "#7d6a70"),
    "handheld":   ("Handheld",   "light", "#cfd8b6", "#ebf0db", "#e2e8cd", "#b3bf92", "#97a576", "#1d2913", "#3f4d2b", "#56633f"),   # pixel: a grey-green handheld screen
    "mint":       ("Mint",       "light", "#edf5f1", "#fbfefc", "#f1f7f4", "#d5e5dd", "#bcd3c7", "#18261f", "#47584f", "#66766d"),
}
VARS = ("--bg", "--card", "--card2", "--line", "--line2", "--text", "--dim", "--faint")

# the highlight colour; on a light theme a few are darkened so they still show up
LITS = {
    "amber":  ("Amber",  "#f0b45a", "#ba7911"),   # light shades: at least 3:1 on every light theme's cards
    "gold":   ("Gold",   "#e8cc4a", "#a08400"),
    "rose":   ("Rose",   "#ff6fa8", "#d1336f"),
    "violet": ("Violet", "#a78bfa", "#6d48e0"),
    "sky":    ("Sky",    "#5cc8ff", "#0a7bc2"),
    "lime":   ("Lime",   "#c6f05a", "#5f8f00"),
    "magenta": ("Magenta", "#f472f6", "#b0189f"),
    "white":  ("White",  "#ffffff", "#1f2328"),   # "white" on a light page is the page's ink
}

# the live crawl's spider: legs, the tips of the legs (and the reading highlight), and the glow
SPIDERS = {
    "lime":      ("Lime",      "#d7f542", "#ff5fa2"),
    "violet":    ("Violet",    "#b48cff", "#4de1ff"),
    "cyan":      ("Cyan",      "#5ef0ff", "#ff6fd8"),
    "ember":     ("Ember",     "#ff9d3c", "#ffe14d"),
    "rose-gold": ("Rose gold", "#ffb4a2", "#ffd36e"),
    "aurora":    ("Aurora",    "#7cf5c4", "#b28dff"),
    "toxic":     ("Toxic",     "#9dff3c", "#00e5ff"),
    "magma":     ("Magma",     "#ff5a36", "#ffc93c"),
    "ice":       ("Ice",       "#cfefff", "#7fb8ff"),
    "bubblegum": ("Bubblegum", "#ff8ad8", "#8af0ff"),
    "sunset":    ("Sunset",    "#ffa94d", "#ff5fa2"),
    "matrix":    ("Matrix",    "#3cff7a", "#d9ffe5"),
    "royal":     ("Royal",     "#8c9eff", "#ffd54f"),
    "coral":     ("Coral",     "#ff7f7f", "#7fffd4"),
    "electric":  ("Electric",  "#3d8bff", "#f5ff3d"),
    "mono":      ("Mono",      "#f2f2f2", "#9a9a9a"),
}


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    """t of the way from colour a to colour b, as #rrggbb."""
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b)))


# the data colours. Same hues in every theme; on light themes, darker shades so they pass contrast there
# (teal and orange measured 2.1-3.0:1 on light backgrounds before). The light pair passes the colourblind check
# (deutan/protan separation ΔE 11+); its teal is a little low in colour strength, which is fine because every up/down
# number also has ▲/▼ and a sign. Measured with the contrast check in tests/test_themes.py.
DATA = {"dark": {"--up": "#2bb3a3", "--down": "#f0703c", "--amber": "#f0b45a"},
        "light": {"--up": "#007366", "--down": "#ba400e", "--amber": "#ba7911"}}
SMALL_TEXT = 4.5   # WCAG AA for small text: --faint is nudged toward --text until it reaches this on --card2


def _lum(h):
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (x / 255 for x in _rgb(h))
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    """WCAG contrast ratio of two colours (1 to 21)."""
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _readable(c, surface, toward, target=SMALL_TEXT):
    """c moved toward `toward` in small steps until it reaches `target` contrast on `surface` (c itself if it does)."""
    out, t = c, 0.0
    while contrast(out, surface) < target and t < 1:
        t = round(t + 0.02, 2)
        out = _mix(c, toward, t)
    return out


def _theme_vars(t):
    label, scheme, bg, card, card2, line, line2, text, dim, faint = t
    v = dict(zip(VARS, (bg, card, card2, line, line2, text, dim, faint)))
    light = scheme == "light"
    v["--sunk"] = _mix(bg, "#000000", .05 if light else .4)    # the recessed tab strip, the Run panel's output
    v["--act"] = text                                           # buttons are ink-coloured
    v["--ink"] = text
    v["--link"] = "#0a5fc2" if light else "#8fcbff"
    v["--shadow"] = "rgba(30,35,45,.16)" if light else "rgba(0,0,0,.7)"
    v["--faint"] = _readable(faint, card2, text)   # small labels stay readable (most dark themes were 3.3-4.0:1)
    v.update(DATA[scheme])
    for k in ("--up", "--down"):   # lifted (dark) or deepened (light) just enough for 4.5:1 text on this theme's cards
        v[k] = _readable(v[k], card, "#000000" if light else "#ffffff")
    v["--accent"], v["--red"] = v["--up"], v["--down"]   # the older names the page's CSS uses for the same colours
    return v


THEMES_JSON = json.dumps({k: {"scheme": t[1], "vars": _theme_vars(t)} for k, t in THEMES.items()})
LITS_JSON = json.dumps({k: {"dark": v[1], "light": v[2]} for k, v in LITS.items()})
SPIDERS_JSON = json.dumps({k: {"leg": leg, "tip": tip, "glow": "rgba(%d,%d,%d,.55)" % _rgb(leg)} for k, (_, leg, tip) in SPIDERS.items()})

# runs in <head> (inside settings.HEAD_JS, after SETTINGS is read), so the page never flashes the default colours
HEAD_JS = f"""
  window.THEMES = {THEMES_JSON}; window.LITS = {LITS_JSON};
  window.applyColors = (theme, lit, el) => {{
    el = el || document.documentElement;
    const t = THEMES[theme] || THEMES.microfiche, l = LITS[lit] || LITS.amber;
    Object.entries(t.vars).forEach(([k, v]) => el.style.setProperty(k, v));
    el.style.setProperty("--lit", l[t.scheme]);
    el.style.colorScheme = t.scheme;           // the browser's own bits (scrollbars, form controls) follow
    el.dataset.scheme = t.scheme;              // for the few light-only touches in the CSS
  }};
  applyColors(SETTINGS.theme, SETTINGS.lit);
"""


def swatch(key, t):
    """A little card in the theme's own colours: its surface, a card on it, a line of text."""
    label, scheme, bg, card, card2, line, line2, text, dim, faint = t
    return (f'<button type="button" class="th-sw" data-theme="{key}" aria-pressed="false" title="{label}" '
            f'style="--sw-bg:{bg};--sw-card:{card2};--sw-line:{line2};--sw-text:{text};--sw-dim:{dim}">'
            f'<span class="th-prev" aria-hidden="true"><i></i><i></i><i></i></span><span class="th-name">{label}</span></button>')


def lit_dot(key, v):
    label, color, _ = v
    return (f'<button type="button" class="th-lit" data-lit="{key}" aria-pressed="false" title="{label}" style="--dot:{color}">'
            f'<span aria-hidden="true"></span>{label}</button>')


def spider_swatch(key, v, cls="sw"):
    """The live crawl's own swatch buttons (class "sw": template.py's code picks them up)."""
    label, leg, tip = v
    return (f'<button class="{cls}" data-c="{key}" title="{label}" aria-label="Spider colours: {label}">'
            f'<i style="background:linear-gradient(90deg,{leg} 60%,{tip} 0)"></i></button>')


def _group(scheme):
    return "".join(swatch(k, t) for k, t in THEMES.items() if t[1] == scheme)


PICKER = (f'<p class="th-label">Dark</p><div class="th-grid" role="group" aria-label="Dark themes">{_group("dark")}</div>'
          f'<p class="th-label">Light</p><div class="th-grid" role="group" aria-label="Light themes">{_group("light")}</div>'
          f'<p class="th-label">Highlight</p><div class="th-lits" role="group" aria-label="Highlight colour">'
          f'{"".join(lit_dot(k, v) for k, v in LITS.items())}</div>'
          f'<p class="th-label">Spider in the live crawl</p><div class="th-spiders" role="group" aria-label="Spider colours">'
          f'{"".join(spider_swatch(k, v) for k, v in SPIDERS.items())}</div>')

# for template.py's live crawl: the colour table and the first few swatches on its control bar
SPIDER_BAR = "".join(spider_swatch(k, v, "sw on" if k == "lime" else "sw") for k, v in list(SPIDERS.items())[:6])

BUTTON_HTML = ('<button class="th-btn" id="thBtn" aria-haspopup="dialog" aria-controls="thPop" aria-expanded="false" title="Colors (T)">'
               '<span class="th-chip" aria-hidden="true"></span>Colors</button>')

POP_HTML = f"""
<div class="th-pop" id="thPop" hidden role="dialog" aria-labelledby="thTitle">
  <div class="th-head"><h2 id="thTitle">Colors</h2><button class="set-x" id="thX" aria-label="Close">×</button></div>
  <p class="th-sub">{len(THEMES)} themes. Hover to preview, click to keep. Buys stay teal, sales orange and high findings amber in every one.</p>
  {PICKER}
  <div class="th-foot"><button type="button" class="th-rand" id="thRand">Surprise me</button>
    <button type="button" class="th-reset" id="thReset">Back to Microfiche</button></div>
</div>"""

# Settings keeps a short pointer instead of a second copy of the whole picker
SETTINGS_HTML = """
  <section class="set-grp"><h3>Colors</h3>
    <div class="set-row"><span>Theme, highlight and spider</span><button type="button" class="set-small" id="setColors">Open Colors</button></div>
  </section>
"""

CSS = r"""
  /* ---- colour themes ---- */
  :root { --lit:var(--amber); --sunk:#0a131b; --shadow:rgba(0,0,0,.7); }
  body { transition:background-color .25s, color .25s; }
  .th-btn { display:inline-flex; align-items:center; gap:7px; background:transparent; color:var(--text); border:1px solid var(--line2);
            border-radius:8px; padding:5px 11px; font:600 13px var(--sans); cursor:pointer; }
  .th-btn:hover { border-color:var(--faint); }
  .th-btn:focus-visible, .th-sw:focus-visible, .th-lit:focus-visible, .th-spiders .sw:focus-visible { outline:2px solid var(--lit); outline-offset:2px; }
  /* the button's chip: the current surface, card and highlight in one little sheet */
  .th-chip { width:16px; height:12px; border-radius:3px; border:1px solid var(--line2);
             background:linear-gradient(90deg, var(--bg) 0 33%, var(--card2) 33% 66%, var(--lit) 66%); }
  .th-pop { position:fixed; z-index:60; top:64px; right:max(16px, calc((100vw - 1180px) / 2)); width:min(600px, calc(100vw - 32px));
            max-height:calc(100vh - 88px); overflow:auto; background:var(--card); border:1px solid var(--line2); border-radius:var(--r);
            box-shadow:0 24px 48px -16px var(--shadow); padding:16px 18px 18px; }
  .th-head { display:flex; align-items:center; justify-content:space-between; }
  .th-head h2 { margin:0; font-size:17px; }
  .th-sub { margin:4px 0 6px; color:var(--dim); font-size:13px; }
  .th-grid { display:grid; grid-template-columns:repeat(6, 1fr); gap:8px; }
  .th-sw { display:flex; flex-direction:column; gap:4px; padding:0; background:none; border:0; cursor:pointer; color:var(--dim); font:600 11px var(--sans); }
  .th-prev { position:relative; display:block; height:44px; border-radius:8px; background:var(--sw-bg); border:2px solid var(--line2);
             overflow:hidden; transition:border-color .15s, transform .15s; }
  .th-prev i { position:absolute; left:6px; right:6px; border-radius:3px; }
  .th-prev i:nth-child(1) { top:6px; height:15px; background:var(--sw-card); border:1px solid var(--sw-line); }
  .th-prev i:nth-child(2) { top:26px; height:4px; right:18px; background:var(--sw-text); opacity:.9; }
  .th-prev i:nth-child(3) { top:33px; height:3px; right:30px; background:var(--sw-dim); }
  .th-sw:hover .th-prev { transform:translateY(-2px); border-color:var(--faint); }
  .th-sw[aria-pressed=true] .th-prev { border-color:var(--lit); }
  .th-sw[aria-pressed=true] .th-name { color:var(--text); }
  .th-label { margin:14px 0 7px; color:var(--faint); font-size:12.5px; font-weight:600; }
  .th-lits { display:flex; flex-wrap:wrap; gap:6px; }
  .th-lit { display:inline-flex; align-items:center; gap:7px; background:var(--bg); color:var(--dim); border:1px solid var(--line2);
            border-radius:999px; padding:4px 11px 4px 6px; font:600 12px var(--sans); cursor:pointer; }
  .th-lit span { width:14px; height:14px; border-radius:50%; background:var(--dot); box-shadow:0 0 0 1px var(--line2), 0 0 8px color-mix(in srgb, var(--dot) 55%, transparent); }
  .th-lit[aria-pressed=true] { color:var(--text); border-color:var(--dot); }
  .th-spiders { display:grid; grid-template-columns:repeat(8, 1fr); gap:6px; }
  .th-spiders .sw { height:22px; padding:2px; background:#0a0c0e; border:2px solid var(--line2); border-radius:6px; cursor:pointer; }
  .th-spiders .sw i { display:block; height:100%; border-radius:3px; }
  .th-spiders .sw.on { border-color:var(--lit); }
  .th-foot { display:flex; gap:8px; margin-top:16px; }
  .th-rand { background:var(--text); color:var(--bg); border:0; border-radius:7px; padding:6px 12px; font:700 12.5px var(--sans); cursor:pointer; }
  .th-reset { background:transparent; color:var(--dim); border:1px solid var(--line2); border-radius:7px; padding:6px 12px; font:600 12.5px var(--sans); cursor:pointer; }

  /* the spots that were drawn for a dark page only now follow the theme */
  .jump, .run-log { background:var(--sunk) !important; }
  .vtip { background:var(--card) !important; box-shadow:0 10px 24px -10px var(--shadow); }
  .run-panel, .set-panel { box-shadow:0 24px 48px -16px var(--shadow) !important; }
  /* light themes: softer shadows, and the filing-form badges in light ink */
  html[data-scheme=light] .jump { box-shadow:inset 0 1px 2px rgba(30,35,45,.12); }
  html[data-scheme=light] .jump a.on { box-shadow:0 1px 2px rgba(30,35,45,.14), 0 3px 8px -4px rgba(30,35,45,.25); background:var(--card); }
  html[data-scheme=light] .filterbar.stuck { box-shadow:0 10px 24px -16px rgba(30,35,45,.35); }
  html[data-scheme=light] .f10K { color:#0b57a8; border-color:#a9c8ea; background:#eaf3fd; }
  html[data-scheme=light] .f10Q { color:#5b3fc4; border-color:#c9bdf2; background:#f2eefd; }
  html[data-scheme=light] .f8K { color:#3b4552; border-color:#c9d0d8; background:#f1f3f5; }
  html[data-scheme=light] .f4 { color:#57606a; }
  html[data-scheme=light] .fd-watch:hover { background:#000; }
  /* amber as text is too pale on a light page: the same amber, darker (bars and badge fills keep the usual amber) */
  html[data-scheme=light] :is(.bp-n.bp-high, .bp-since .bp-str.high, .co-fd, .upd, .stat.hl b, .what small.flag, .tag, .items li.flag) { color:#8f5a00; }
  html[data-scheme=light] .fd-note { color:#6f6244; }
  html[data-scheme=light] .tab-n.new, html[data-scheme=light] .jump a.on .tab-n.new { color:#fff; }
  @media (max-width:760px) {
    .th-pop { top:auto; bottom:12px; right:12px; left:12px; width:auto; max-height:80vh; }
    .th-grid { grid-template-columns:repeat(3, 1fr); } .th-spiders { grid-template-columns:repeat(4, 1fr); }
  }
"""

JS = r"""
  // ---- colours: the Colors button (and the shortcut to it in Settings) ----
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
      const wins = Object.values(typeof PARTS === "object" ? PARTS : {}).map(p => p.w);
      if (typeof popup !== "undefined" && popup) wins.push(popup);
      wins.forEach(w => { try { applyColors(S.theme, S.lit, w.document.documentElement); } catch (e) {} });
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
    const pick = (o, now) => { const ks = Object.keys(o).filter(k => k !== now); return ks[Math.floor(Math.random() * ks.length)]; };
    document.getElementById("thRand").onclick = () => {
      choose(pick(THEMES, S.theme), pick(LITS, S.lit));
      const sw = document.querySelector(`.sw[data-c="${pick(SPIDER_COLORS, S.colors)}"]`); if (sw) sw.click();
    };
    document.getElementById("thReset").onclick = () => { choose("microfiche", "amber"); document.querySelector('.sw[data-c="lime"]')?.click(); };
    const open = on => { pop.hidden = !on; btn.setAttribute("aria-expanded", on); if (on) (pop.querySelector('.th-sw[aria-pressed=true]') || pop.querySelector(".th-sw")).focus(); };
    btn.onclick = () => open(pop.hidden);
    document.getElementById("thX").onclick = () => { open(false); btn.focus(); };
    const fromSettings = document.getElementById("setColors");
    if (fromSettings) fromSettings.onclick = () => { document.getElementById("setX").click(); open(true); };
    document.addEventListener("click", ev => {
      if (!pop.hidden && !pop.contains(ev.target) && !btn.contains(ev.target) && ev.target.id !== "setColors") open(false);
    });
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && !pop.hidden) { open(false); btn.focus(); }
      const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
      if (!typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey && (ev.key === "t" || ev.key === "T")) { ev.preventDefault(); open(pop.hidden); }
    });
    APPLY.theme = APPLY.lit = keep;   // Reset and the quick setups
    mark();
  })();
"""
