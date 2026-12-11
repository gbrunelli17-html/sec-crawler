"""
dashboard/design.py: the new page's design system (Stage 1 Step B, docs/design-system.md).

It joins four files into the pieces a page needs, so the page stays one file that works offline and from disk:
  - dashboard/vendor/InterVariable.woff2: the font, inlined (Inter, SIL Open Font License: Inter-OFL.txt)
  - dashboard/static/tokens.css: every colour, size and space, for dark and light
  - dashboard/static/base.css: the shared pieces (top bar, headlines, rows, tables, strength marks, terminal ...)
  - dashboard/static/web.js: the spider's web, the night sky and the glowing line

`python3 -m dashboard.design` writes docs/design/system-preview.html: every token and piece on one page, drawn from
these same files, so what the preview shows is what the dashboard gets.
"""
import base64
import re
from pathlib import Path

HERE = Path(__file__).parent
STATIC = HERE / "static"
VENDOR = HERE / "vendor"


def _read(path):
    """A file's text, or "" with one printed line if it can't be read (a missing piece must never crash the build)."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as ex:
        print(f"Design: couldn't read {path.name}: {ex}")
        return ""


def font_css():
    """Inter as an inlined @font-face. Without the file the page falls back to the system font (see --font)."""
    try:
        b64 = base64.b64encode((VENDOR / "InterVariable.woff2").read_bytes()).decode()
    except OSError as ex:
        print(f"Design: couldn't read the Inter font, using the system font: {ex}")
        return ""
    return ("/* Inter 4.1, Copyright (c) 2016 The Inter Project Authors, SIL Open Font License 1.1: dashboard/vendor/Inter-OFL.txt */\n"
            f"@font-face {{ font-family: 'Inter'; src: url(data:font/woff2;base64,{b64}) format('woff2'); font-weight: 100 900; font-display: swap; }}\n")


def css():
    """Everything a page's <style> needs: the font, the tokens, then the shared pieces."""
    return font_css() + _read(STATIC / "tokens.css") + "\n" + _read(STATIC / "base.css")


def js():
    """The web drawing (a `Web` object in the page's script)."""
    return _read(STATIC / "web.js")


def tokens():
    """The colour tokens per mode, read from tokens.css: {"dark": {"--bg": "#000000", ...}, "light": {...}}.
    Used by the contrast test and the preview, so both check the real file rather than a copy."""
    text, out = _read(STATIC / "tokens.css"), {}
    for mode, body in re.findall(r"html\[data-mode=(\w+)\]\s*\{(.*?)\}", text, re.S):
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)   # drop comments, keep "--name: value;" pairs
        out[mode] = {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body)}
    return out


def solid(colour, under):
    """A colour as it shows on screen: "rgb(r g b / a)" mixed over the solid colour beneath it, as #rrggbb."""
    m = re.match(r"rgb\((\d+) (\d+) (\d+) / ([\d.]+)\)", colour)
    if not m:
        return colour
    r, g, b, a = int(m[1]), int(m[2]), int(m[3]), float(m[4])
    u = [int(under[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c * a + uc * (1 - a)):02x}" for c, uc in zip((r, g, b), u))


# ---------------------------------------------------------------------------------------------------------------
# the preview page

def preview():
    """One page showing every token and shared piece, built from the real files. Fake values, labelled as such."""
    from dashboard.themes import contrast
    tk = tokens()
    rows = []
    for name in ("--text", "--silver", "--muted", "--faint", "--up-text", "--down-text", "--amber", "--up", "--down", "--spy"):
        d, l = tk["dark"][name], tk["light"][name]
        rows.append(f"<tr><td><code>{name}</code></td><td><span class='sw' style='background:{d}'></span>{d} "
                    f"<span class='note'>{contrast(d, tk['dark']['--bg']):.2f}:1</span></td>"
                    f"<td><span class='sw' style='background:{l}'></span>{l} <span class='note'>{contrast(l, tk['light']['--bg']):.2f}:1</span></td></tr>")
    body = f"""
<canvas id="sky" aria-hidden="true"></canvas>
<div class="stamp" role="note">Design system preview: made-up values</div>
<header class="top"><div class="wrap"><a class="mark" href="#">SEC Crawler</a>
  <nav class="main"><a href="#" aria-current="page">Markets</a><a href="#">Research</a><a href="#">Data</a><a href="#">Tools</a><a href="#">Crawler</a></nav>
  <div class="tools"><button type="button" id="mode">Light mode</button></div></div></header>
<main class="wrap">
  <div class="page-head"><h1 class="display d1">Design system</h1>
    <p class="lede">Every token and shared piece of the new page, drawn from dashboard/static/. Change a token there and every page follows.</p></div>
  <section class="hub" style="height:420px;min-height:0"><canvas id="hubCv"></canvas>
    <div class="title"><h2 class="display d2">The web</h2><p>Web.draw, Web.line and Web.spin: spun in once, finished at once if motion is reduced.</p></div></section>
  <div class="section-head"><h2 class="display d2">Colours</h2><span class="note">Contrast against the page, dark and light. AA needs 4.5:1 for text, 3:1 for marks.</span></div>
  <table><thead><tr><th>Token</th><th>Dark</th><th>Light</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
  <div class="section-head"><h2 class="display d2">Type</h2></div>
  <p class="display d1" style="margin:0">Display 1</p><p class="display d2" style="margin:8px 0">Display 2</p>
  <h3>Heading 3</h3><p class="lede" style="margin-top:0">Lede: one or two sentences under a headline.</p><p>Body text, 17 px Inter, tabular numbers: 1,234.56 and −7.80%.</p>
  <p class="note">Note text, for the small print.</p><p class="src">Source line: SEC Form 4, accepted Dec 10, 17:02 ET.</p><p class="legal">Says what happened. Not investment advice.</p>
  <div class="section-head"><h2 class="display d2">Pieces</h2></div>
  <div class="grid3">
    <div class="pnl"><h3>A panel</h3><div class="fig">9 <small class="up">+3</small></div><p>One figure, one sentence, a source.</p><p class="src">Findings log.</p></div>
    <div class="pnl"><h3>Strength</h3><p><span class="str" data-s="low"><i><b></b></i>low</span> &nbsp; <span class="str" data-s="medium"><i><b></b></i>medium</span> &nbsp; <span class="str" data-s="high"><i><b></b></i>high</span></p>
      <p style="margin-top:12px"><span class="sim">Simulated</span> &nbsp; <span class="sim bt">Simulated, past data</span> &nbsp; <span class="private">Private copy only</span></p></div>
    <div class="pnl"><h3>Actions</h3><div class="acts" style="margin-top:8px"><a class="act" href="#">Open</a></div>
      <div class="filters" style="margin-top:24px"><button aria-pressed="true">All<b>61</b></button><button aria-pressed="false">Chips<b>6</b></button></div></div>
  </div>
  <ul class="rows"><li><span class="d">Dec 11</span><span class="t">A row: date, title, and something on the right</span><span class="arrow">→</span></li></ul>
  <table style="margin-top:24px"><thead><tr><th>Company</th><th class="n">Close</th><th class="n">Day</th></tr></thead>
    <tbody><tr class="far"><td>A far-from-normal row<span class="sub">its source</span></td><td class="n">$90.73</td><td class="n up">+0.03%</td></tr>
    <tr><td>A plain row<span class="sub">its source</span></td><td class="n">$75.80</td><td class="n down">−1.15%</td></tr></tbody></table>
</main>
<footer class="foot"><div class="wrap"><div class="foot-legal"><span>Says what happened. Not investment advice.</span><span>docs/design-system.md</span></div></div></footer>"""
    script = js() + """
Web.sky(document.getElementById("sky")); addEventListener("resize", () => Web.sky(document.getElementById("sky")));
const root = document.documentElement;
root.dataset.mode = new URLSearchParams(location.search).get("mode") || "dark";
const btn = document.getElementById("mode"); btn.textContent = root.dataset.mode === "dark" ? "Light mode" : "Dark mode";
btn.onclick = () => { root.dataset.mode = root.dataset.mode === "dark" ? "light" : "dark"; btn.textContent = root.dataset.mode === "dark" ? "Light mode" : "Dark mode"; };
Web.spin(document.getElementById("hubCv"), (c, W, H, t) => {
  const st = getComputedStyle(root), silk = st.getPropertyValue("--silk").trim(), glow = +st.getPropertyValue("--glow");
  const vals = [...Array(120)].map((_, i) => Math.sin(i / 9) * 8 + i / 6 + Math.sin(i / 2.3) * 2);   // a made-up line
  c.globalAlpha = Math.min(1, t * 1.6); Web.line(c, vals, W * .04, W * .96, H * .6, H * .4, silk, glow); c.globalAlpha = 1;
  Web.draw(c, { cx: W * .84, cy: H * .58, R: H * .36, spokes: 14, rings: 10, seed: 5, t, rot: .3,
    drops: [{ spoke: 2, at: .5, colour: "#2bb3a3" }, { spoke: 5, at: .7, colour: "#f0703c" }] });
});"""
    return (f'<!DOCTYPE html>\n<html lang="en" data-mode="dark">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Design system preview</title>\n'
            f"<style>\n{css()}\n.sw {{ display:inline-block; width:14px; height:14px; vertical-align:-2px; margin-right:8px; border:1px solid var(--rule2); }}\n</style>\n"
            f"</head>\n<body>{body}\n<script>\n{script}\n</script>\n</body>\n</html>\n")


if __name__ == "__main__":
    out = HERE.parent / "docs" / "design" / "system-preview.html"
    out.write_text(preview(), encoding="utf-8")
    print(f"Wrote {out.relative_to(HERE.parent)} ({out.stat().st_size // 1024} KB)")
