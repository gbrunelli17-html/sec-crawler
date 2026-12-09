"""
dashboard/template.py: the dashboard page itself (HTML, CSS and JavaScript in one string).
sec_crawler.py's write_dashboard() replaces each __PLACEHOLDER__ with real data and the other parts of the page.
Kept in its own file because it is long and is mostly not Python.
"""

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
__REFRESH__
<title>__TITLE__</title>
<link rel="icon" type="image/svg+xml" href="__FAVICON__">
__SETTINGS_HEAD__
<style>
  /* IDEA   a microfiche reader: the SEC once shipped filings on film, so the ground is that deep blue-slate,
            the ink is film-white, and figures sit in a clean government face
     COLOUR ground #0f1923, surface #152331, ink #e9eef3, dim #93a4b3; data colours are fixed
            (buys/up #2bb3a3, sales/down #f0703c, highlight amber #f0b45a, the rest gray);
            actions are solid ink buttons; the spider's lime lives only inside the live crawl
     TYPE   Public Sans (the US government's typeface), one family, weight carries hierarchy; tabular figures
     LAYOUT headline + a ledger of key figures, a sticky bar to jump and filter, then sections on fine rules */
  @import url("https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700;800&display=swap");
  :root {
    --bg:#0f1923; --card:#152331; --card2:#1b2b3b; --line:#233444; --line2:#30455a;
    --text:#e9eef3; --dim:#93a4b3; --faint:#62778a;
    --accent:#2bb3a3; --red:#f0703c; --amber:#f0b45a; --up:#2bb3a3; --down:#f0703c;   /* data colours (colourblind-checked); the theme sets light-safe shades */
    --act:#e9eef3; --link:#8fcbff;                              /* actions are ink; links a light blue */
    --r:14px; --r-sm:8px;
    --sans:"Public Sans", -apple-system, "Segoe UI", Roboto, sans-serif;
    --head:"Public Sans", -apple-system, "Segoe UI", sans-serif;
  }
  * { box-sizing:border-box; }
  html { scroll-behavior:smooth; }
  body { margin:0; background:var(--bg); color:var(--text); font:14.5px/1.5 var(--sans); -webkit-font-smoothing:antialiased; overflow-x:clip; }
  ::selection { background:color-mix(in srgb, var(--act) 40%, transparent); }
  a { color:var(--link); }
  button { font-family:inherit; }
  :focus-visible { outline:2px solid var(--act); outline-offset:2px; }
  .wrap { max-width:1240px; margin:0 auto; padding:0 max(20px, 3vw) 72px; }

  /* top: brand, status, headline and key figures */
  .top { padding:22px 0 18px; }
  .brand-row { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px 16px; }
  .logo { display:flex; align-items:center; gap:10px; font:800 17px var(--head); letter-spacing:-.02em; }
  /* a tiny sheet of microfiche: a grid of frames, one of them lit amber */
  .logo-mark { width:26px; height:20px; border-radius:3px; border:1.5px solid var(--text);
               background:linear-gradient(var(--amber) 0 0) 3px 3px / 5px 4px no-repeat, repeating-linear-gradient(90deg, transparent 0 7px, var(--line2) 7px 8px), repeating-linear-gradient(0deg, transparent 0 7px, var(--line2) 7px 8px); }
  .hero { display:grid; grid-template-columns:minmax(0, 1.25fr) minmax(0, 1fr); gap:24px 40px; align-items:end; margin-top:26px; }
  h1 { margin:0; font:700 clamp(30px, 3.8vw, 46px)/1.06 var(--head); letter-spacing:-.03em; text-wrap:balance; }
  .lede { margin:10px 0 0; color:var(--dim); font-size:15px; max-width:60ch; }
  h2 { margin:0; font:700 22px/1.2 var(--head); letter-spacing:-.015em; color:var(--text); }
  .sec-h { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap; gap:4px 16px; margin:52px 0 14px; padding-top:18px; border-top:1px solid var(--line); }
  .sec-h p { margin:0; color:var(--dim); font-size:13px; }
  .upd { color:var(--amber); font-weight:600; } .upd::before { content:"● "; animation:blink 1.2s infinite; }
  .meta, .muted { color:var(--dim); } .meta { font-size:12.5px; } .small { font-size:12px; }
  .stats { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); border:1px solid var(--line); border-radius:var(--r); background:var(--card); }
  .stat { padding:14px 16px; border-left:1px solid var(--line); min-width:0; }
  .stat:first-child { border-left:0; }
  button.stat { all:unset; box-sizing:border-box; padding:14px 16px; border-left:1px solid var(--line); min-width:0; cursor:pointer; color:var(--text); }
  button.stat:first-child { border-left:0; }
  button.stat:hover { background:var(--card2); }
  button.stat:focus-visible { outline:2px solid var(--act); outline-offset:-2px; }
  button.stat:disabled { cursor:default; background:none; }
  .stat b { display:block; font:700 30px/1.1 var(--head); letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
  .stat span { color:var(--dim); font-size:12px; }
  .stat.hl b { color:var(--amber); }

  /* company cards */
  .cos { display:grid; grid-template-columns:repeat(auto-fill, minmax(270px, 1fr)); gap:12px; }
  .co { background:var(--card); border:1px solid var(--line); border-radius:var(--r-sm); padding:14px 16px 12px; cursor:pointer; transition:border-color .15s, background .15s; display:flex; flex-direction:column; min-width:0; }
  .co:hover { border-color:var(--line2); background:var(--card2); }
  .co.on { border-color:var(--text); box-shadow:inset 0 0 0 1px var(--text); }
  .co-top { display:flex; align-items:baseline; gap:8px; min-width:0; }
  .co-top b { font:700 18px var(--head); letter-spacing:-.01em; }
  .co-top span { color:var(--dim); font-size:12.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; flex:1; }
  .sec, .co-top .sec { font-style:normal; font-size:11px; color:var(--dim); background:var(--card2); border:1px solid var(--line); border-radius:999px; padding:1px 8px; white-space:nowrap; flex:none; }
  .dl { margin:10px 0 8px; display:grid; grid-template-columns:auto 1fr; column-gap:10px; align-items:baseline; }
  .dl span { color:var(--dim); font-size:12px; } .dl b { font:600 15px var(--head); text-align:right; }
  .dl small { grid-column:1 / -1; color:var(--faint); font-size:11.5px; }
  .tl-wrap { border-top:1px solid var(--line); padding-top:8px; }
  .tl { width:100%; height:auto; display:block; } .tl .axis { stroke:var(--line2); stroke-width:1; }
  .tl .buy, .tl .sale { stroke:var(--card); stroke-width:1.2; }   /* a ring in the card colour keeps overlapping trades apart */
  .tl .buy { fill:var(--accent); } .tl .sale { fill:var(--red); }
  .co:hover .tl .buy, .co:hover .tl .sale { stroke:var(--card2); }
  .tl-legend { display:flex; flex-wrap:wrap; gap:4px 12px; font-size:11.5px; margin-top:2px; }
  .tl-legend .g { color:var(--accent); font-weight:600; } .tl-legend .r { color:var(--red); font-weight:600; } .tl-legend .muted { color:var(--faint); }

  /* chips (sector and form filters) */
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px; }
  .chip { background:transparent; color:var(--dim); border:1px solid var(--line); border-radius:999px; padding:5px 12px; font:500 13px var(--sans); cursor:pointer; transition:.15s; }
  .chip:hover { color:var(--text); border-color:var(--line2); }
  .chip.on { background:var(--text); color:var(--bg); border-color:var(--text); }

  /* filings list: aligned columns, fine rules */
  .list { position:relative; margin-top:10px; border:1px solid var(--line); border-radius:var(--r); overflow:hidden; background:var(--card); }
  .row { border-top:1px solid var(--line); transition:background .3s; } .row:first-of-type { border-top:none; }
  /* the browser skips laying out filing rows that are off screen until you scroll near them (the page has thousands);
     "auto 46px" is a stand-in height, so the scrollbar stays about right */
  .row { content-visibility:auto; contain-intrinsic-size:auto 46px; }
  .line { all:unset; box-sizing:border-box; width:100%; display:grid; grid-template-columns:56px 56px minmax(0, 1fr) auto auto 18px; align-items:center; gap:14px; padding:11px 16px; cursor:pointer; }
  .line:hover { background:var(--card2); }
  .line:focus-visible { outline:2px solid var(--act); outline-offset:-2px; }
  .tick { font:700 14px var(--head); }
  .badge { font:600 11.5px var(--sans); padding:3px 0; border-radius:6px; text-align:center; border:1px solid; }
  .f10K { color:#8cc8ff; border-color:#2b4a6b; background:#122131; } .f10Q { color:#c3b5ff; border-color:#3e3768; background:#1b1830; }
  .f8K { color:#d5dbe3; border-color:#3a434e; background:#1a1f26; } .f4 { color:#9aa4b1; border-color:var(--line); background:transparent; }
  .what { min-width:0; font-weight:500; }
  .what small { display:block; color:var(--dim); font-weight:400; font-size:12.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .what small.green { color:var(--accent); } .what small.red { color:var(--red); } .what small.flag { color:var(--amber); }
  .new { background:var(--text); color:var(--bg); font-size:10.5px; font-weight:800; letter-spacing:.02em; padding:2px 7px; border-radius:5px; }
  .line > .new { grid-column:4; }
  .new.pop { animation:pop .5s ease 2; }
  .date { color:var(--dim); font-size:12.5px; font-variant-numeric:tabular-nums; white-space:nowrap; grid-column:5; }
  .chev { color:var(--faint); font-size:18px; transition:transform .2s; grid-column:6; } .row.expanded .chev { transform:rotate(90deg); color:var(--text); }
  .row.expanded { background:color-mix(in srgb, var(--card2) 60%, var(--card)); }
  .detail { display:none; padding:4px 16px 18px 142px; } .row.expanded .detail { display:block; }
  .open { display:inline-block; margin-top:12px; color:var(--link); font-size:13px; text-decoration:none; font-weight:500; }
  .open:hover { text-decoration:underline; }
  .empty { padding:30px; text-align:center; color:var(--dim); }

  /* inside an opened filing */
  .changes { display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:10px; }
  .change { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:12px; }
  .ch-head { display:flex; justify-content:space-between; align-items:center; }
  .tag { font-size:11px; font-weight:700; color:var(--amber); background:color-mix(in srgb, var(--amber) 12%, transparent); padding:2px 7px; border-radius:5px; }
  .tag.plain { color:var(--dim); background:var(--card2); }
  .pct { font-size:12px; font-weight:700; font-variant-numeric:tabular-nums; } .pct.up { color:var(--accent); } .pct.down { color:var(--red); }
  .change p { margin:8px 0 10px; font-size:14px; }
  .bns { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  .bn { border-top:1px solid var(--line); padding-top:6px; } .bn span { display:block; font-size:11.5px; color:var(--dim); }
  .bn b { font-size:15px; font-variant-numeric:tabular-nums; } .bn small { display:block; color:var(--dim); font-size:11px; } .bn a { font-size:11px; color:var(--link); text-decoration:none; }
  .who { margin:6px 0 8px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th { text-align:left; color:var(--dim); font-weight:500; font-size:12px; padding:6px; border-bottom:1px solid var(--line2); }
  td { padding:7px 6px; border-top:1px solid var(--line); font-variant-numeric:tabular-nums; }
  .dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; background:var(--dim); }
  tr.buy .dot { background:var(--accent); } tr.sale .dot { background:var(--red); }
  .items { list-style:none; padding:0; margin:6px 0 0; } .items li { padding:7px 0; border-top:1px solid var(--line); font-size:14px; } .items li:first-child { border-top:none; }
  .items code { color:var(--dim); margin-right:10px; font-size:12px; } .items li.flag { color:var(--amber); }
  .items em { font-size:11px; font-style:normal; background:color-mix(in srgb, var(--amber) 12%, transparent); padding:1px 6px; border-radius:4px; margin-left:6px; }
  footer { margin-top:28px; padding-top:16px; border-top:1px solid var(--line); color:var(--faint); font-size:12px; }
  @media (max-width:860px) { .hero { grid-template-columns:1fr; align-items:start; } }
  @media (max-width:600px) {
    .stats { grid-template-columns:repeat(2, minmax(0, 1fr)); } .stat:nth-child(3) { border-left:0; } .stat:nth-child(n+3) { border-top:1px solid var(--line); }
    .line { grid-template-columns:48px 50px minmax(0, 1fr) auto 14px; gap:10px; padding:10px 12px; }
    .line > .new { grid-column:4; } .date { display:none; } .chev { grid-column:5; }
    .detail { padding:4px 12px 16px; }
  }

  /* the crawl stage */
  :root { --spider:#d7f542; --spider-tip:#ff5fa2; }
  /* charts drawn in Python write the data colours into each shape; on a light theme these rules swap in the theme's
     darker shades (CSS wins over an SVG's own fill/stroke attributes), so no chart code has to know the theme */
  html[data-scheme="light"] [fill="#2bb3a3"] { fill:var(--up); } html[data-scheme="light"] [stroke="#2bb3a3"] { stroke:var(--up); }
  html[data-scheme="light"] [fill="#f0703c"] { fill:var(--down); } html[data-scheme="light"] [stroke="#f0703c"] { stroke:var(--down); }
  html[data-scheme="light"] [fill="#f0b45a"] { fill:var(--amber); } html[data-scheme="light"] [stroke="#f0b45a"] { stroke:var(--amber); }
  .stage { display:grid; grid-template-columns:1.2fr 1fr; gap:12px; align-items:start; }
  .doc-wrap { border:1px solid var(--line); border-radius:var(--r); overflow:hidden; background:#050607; }
  .doc { position:relative; height:max(560px, calc(100vh - 190px)); overflow:hidden; background:#060708; transition:opacity .35s; }
  .doc.flip { opacity:0; }
  .doc-inner { position:relative; padding:42px 30px 60px 18px; color:#e9e9e9; font:11.5px/1.35 "Times New Roman", Georgia, serif; will-change:transform; }
  .cohead { text-align:center; font-weight:700; letter-spacing:.04em; margin-bottom:2px; }
  .sttl { text-align:center; font-weight:700; margin:16px auto 0; width:fit-content; padding:1px 6px; border-radius:2px; transition:.3s; }
  .sttl.hit { background:color-mix(in srgb, var(--spider) 85%, transparent); color:#111; }
  .ssub { text-align:center; color:#aaa; margin-bottom:8px; }
  .tr { display:grid; grid-template-columns:1fr 92px 92px; gap:8px; align-items:center; padding:4px 0; border-bottom:1px solid #2a2d31; }
  .tr.th { color:#ccc; font-weight:700; border-bottom:1px solid #777; } .tr.th .num { text-align:center; }
  .tr.item { grid-template-columns:90px 1fr; } .num.wide { text-align:left !important; }
  .tr:has(.wide):not(.item) { grid-template-columns:1fr 1.4fr; }
  .lab, .num { padding:1px 4px; border-radius:3px; transition:background .25s, box-shadow .25s, color .25s; }
  .num { text-align:right; font-variant-numeric:tabular-nums; }
  .tr.dim i, .para i { display:block; height:5px; border-radius:3px; background:#24272b; }
  .tr.dim .num i { width:60%; margin-left:auto; }
  .para { margin:10px 0; } .para i { margin:7px 0; background:#1d2023; }
  .foot { text-align:center; color:#bbb; margin:10px 0; }
  .lab.hit { box-shadow:0 0 0 1.5px var(--spider) inset; background:color-mix(in srgb, var(--spider) 22%, transparent); }
  .num.hit { box-shadow:0 0 0 1.5px var(--spider) inset; color:var(--spider); }
  .num.hit.pink { box-shadow:none; background:color-mix(in srgb, var(--spider-tip) 75%, transparent); color:#fff; }
  .gtag { position:absolute; transform:translateX(-50%); z-index:3; background:var(--spider); color:#0b0d10; font:800 15px/1 ui-monospace, Menlo, Consolas, monospace;
          padding:6px 10px; border-radius:7px; box-shadow:0 0 18px var(--spider); animation:pop .25s ease; transition:opacity .4s, transform .4s; white-space:nowrap; pointer-events:none; }
  .gtag.pink { background:var(--spider-tip); box-shadow:0 0 18px var(--spider-tip); color:#fff; }
  .gtag.out { opacity:0; transform:translateX(-50%) translateY(-8px); }
  @keyframes pop { from { transform:translateX(-50%) scale(.5); opacity:0; } }
  .callout { position:absolute; z-index:2; width:190px; background:#0b0d10; border:1.5px solid var(--spider); border-radius:8px; padding:7px 9px; box-shadow:0 0 14px color-mix(in srgb, var(--spider) 40%, transparent);
             font:11px/1.3 -apple-system, "Segoe UI", sans-serif; color:#ddd; animation:pop2 .3s ease; }
  .callout span { display:inline-block; font-size:9px; font-weight:800; letter-spacing:.06em; background:var(--spider); color:#111; padding:1px 5px; border-radius:3px; }
  .callout b { display:block; margin:4px 0 2px; color:#fff; font-size:12px; } .callout small { color:#999; }
  @keyframes pop2 { from { transform:scale(.8); opacity:0; } }
  #cv { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:4; }
  .rail { position:absolute; right:8px; top:10px; bottom:10px; width:4px; border-radius:2px; background:#1c1f23; z-index:5; }
  .rail b { position:absolute; left:-2px; width:8px; height:3px; border-radius:2px; background:#3a3f45; }
  .rail b.on { background:var(--spider); box-shadow:0 0 6px var(--spider); }
  .rail .thumb { position:absolute; left:-4px; width:12px; height:12px; margin-top:-6px; border-radius:50%; background:var(--spider); box-shadow:0 0 10px var(--spider); }
  .sbar { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:9px 10px; border-top:1px solid #1c1f23; background:#0a0c0e; font:12px var(--sans); }
  .sb-name { background:#0f1a0a; border:1px solid var(--spider); color:var(--spider); border-radius:999px; padding:3px 10px; font-weight:700; }
  .sb-stat { color:var(--dim); } .sb-stat b { color:var(--text); font-weight:600; }
  .sbar button { background:#121417; color:#ccd3dc; border:1px solid #2a2d31; border-radius:7px; padding:4px 9px; font:inherit; cursor:pointer; }
  .sbar button:hover { color:var(--text); border-color:#4a5562; }
  .sbar button.on { border-color:var(--spider); color:var(--spider); }
  .live { color:#ff5f5f; font-weight:700; font-size:11px; } .live::before { content:"●"; margin-right:4px; animation:blink 1.2s infinite; }
  /* a replay of a saved reading: no blinking red dot, so it never looks like something happening right now */
  .live.replay { color:#b9b4a6; } .live.replay::before { content:"↻"; animation:none; }
  .rp-calc { margin:4px 0 0; padding-left:18px; color:#5d584a; font-size:12px; }   /* 6:1 on the cream report panel */ .rp-calc li { margin:2px 0; }
  @keyframes blink { 50% { opacity:.3; } }
  .sbar .sw { width:22px; height:16px; padding:0 !important; margin:0; vertical-align:middle; } .sbar .sw i { display:block; height:100%; border-radius:4px; }
  .spacer { flex:1; }
  /* upload + find */
  .upl { display:grid; grid-template-columns:1fr 1.3fr; gap:12px; }
  .drop { position:relative; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:3px; text-align:center; min-height:190px;
          border:1.5px dashed var(--line2); border-radius:var(--r); background:var(--card); cursor:pointer; padding:16px; transition:.2s; }
  .drop:hover, .drop.over { border-color:var(--text); background:var(--card2); }
  .drop input { position:absolute; inset:0; opacity:0; cursor:pointer; }
  .dicon { font-size:26px; color:var(--spider); } .drop b { font-size:15px; word-break:break-all; } .drop span { color:var(--dim); font-size:13px; } .drop small { color:var(--dim); font-size:11px; margin-top:6px; }
  .find { background:var(--card); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px; }
  .fh { font-weight:700; margin-bottom:6px; } .fh span { color:var(--dim); font-weight:400; font-size:12px; margin-left:6px; }
  .find textarea { width:100%; resize:vertical; background:var(--bg); color:var(--text); border:1px solid var(--line2); border-radius:8px; padding:8px 10px; font:13px/1.4 inherit; font-family:inherit; }
  .find textarea:focus { outline:none; border-color:var(--act); }
  .qchips { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0 4px; }
  .qchip { background:transparent; color:var(--text); border:1px solid #3a4048; border-radius:7px; padding:3px 9px; font:inherit; font-size:12px; cursor:pointer; }
  .qchip:hover { border-color:var(--act); }
  .find small { color:var(--dim); font-size:12px; }
  .runrow { display:flex; flex-wrap:wrap; align-items:center; gap:10px; margin-top:10px; }
  #runBtn { background:var(--text); color:var(--bg); border:0; border-radius:8px; padding:9px 18px; font:700 14px inherit; font-family:inherit; cursor:pointer; }
  #uplMsg { font-size:12.5px; color:var(--dim); } #uplMsg.bad { color:#ff7b72; } #uplMsg.ok { color:var(--accent); }
  /* a page break in the real document: a rule with the page number, lit as the spider passes */
  .pgmark { display:flex; align-items:center; gap:10px; margin:18px 0 6px; font:600 10.5px var(--sans); letter-spacing:.05em; color:#5d636b; transition:color .3s; }
  .pgmark::before, .pgmark::after { content:""; flex:1; height:1px; background:#24272b; transition:background .3s; }
  .pgmark.hit { color:var(--spider); } .pgmark.hit::before, .pgmark.hit::after { background:color-mix(in srgb, var(--spider) 45%, transparent); }
  /* real table lines: words on the left, the filing's numbers in up to four right-aligned columns */
  .tr.d4 { grid-template-columns:minmax(0, 1fr) repeat(4, 74px); gap:6px; }
  .tr.ctx { color:#8c8f94; border-bottom-color:#1b1e21; } .tr.ctx .num { color:#9a9ea4; }
  .ssub.ask { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-bottom:4px; }
  @media (max-width:560px) { .tr.d4 { grid-template-columns:minmax(0, 1fr) repeat(2, 62px); } .tr.d4 > :nth-child(n+4) { display:none; } }
  /* the strip across the top of the document: what it is, and which page the spider is on */
  .doc-top { position:absolute; z-index:3; top:0; left:0; right:0; display:flex; align-items:baseline; gap:10px; padding:9px 100px 8px 18px;
             background:linear-gradient(#060708 70%, rgba(6,7,8,0)); font:12px var(--sans); color:#8c8f94; pointer-events:none; white-space:nowrap; overflow:hidden; }
  .doc-top b { color:#e9e9e9; font-weight:700; } .doc-top .pg { margin-left:auto; color:var(--spider); font-weight:600; font-variant-numeric:tabular-nums; }
  .doc-top:empty { display:none; }
  .gapmark { text-align:center; color:#444; letter-spacing:.3em; margin:6px 0; }
  .tline { color:#8c8f94; padding:3px 0; border-bottom:1px solid #1b1e21; }
  .num.txt { display:inline; text-align:left; color:#ddd; }
  @media (max-width:760px) { .upl { grid-template-columns:1fr; } .drop { min-height:130px; } }
  /* popped-out crawler */
  .stage.popped { grid-template-columns:1fr; }
  .stage.popped .report { max-height:none; min-height:72vh; padding:22px 28px; font-size:14px; }
  .stage.popped #rpRows, .stage.popped #rpObs { display:grid; grid-template-columns:repeat(auto-fill, minmax(360px, 1fr)); gap:2px 28px; align-items:start; }
  .stage.popped #rpObs > h4, .stage.popped #rpObs > .rp-note { grid-column:1 / -1; }
  .pop-note { display:flex; justify-content:space-between; align-items:center; gap:10px; background:var(--card); border:1px dashed var(--line2); border-radius:var(--r); padding:10px 14px; color:var(--dim); font-size:13px; }
  .pop-note[hidden] { display:none; }
  .pop-note button { background:var(--spider); color:#0b0d10; border:0; border-radius:7px; padding:6px 12px; font:700 13px inherit; font-family:inherit; cursor:pointer; }
  body.popwin { margin:0; background:#050607; overflow:hidden; }
  body.popwin .doc-wrap { height:100vh; display:flex; flex-direction:column; border:0; border-radius:0; }
  body.popwin .doc { flex:1; height:auto; }
  /* the report, on paper like the video */
  .report { background:#f4f1e6; color:#222; border-radius:var(--r); padding:16px 18px; min-height:300px; max-height:max(620px, calc(100vh - 140px)); overflow:auto; font:13px/1.4 Georgia, "Times New Roman", serif; }
  .rp-top { display:flex; justify-content:space-between; align-items:baseline; border-bottom:1px solid #cfc9b6; padding-bottom:6px; }
  .brand { font:700 15px -apple-system, "Segoe UI", sans-serif; } .brand em { color:#2f7d4a; font-style:normal; }
  .rp-kind { font:11px ui-monospace, Menlo, monospace; letter-spacing:.12em; color:#2f7d4a; }
  .report h3 { margin:12px 0 2px; font-size:22px; } .report h3 small { font-size:12px; color:#2f7d4a; font-weight:400; }
  .rp-meta { color:#666; font-size:12px; }
  .rp-cov { margin:10px 0; background:#ebe6d6; border-radius:6px; padding:6px 9px; font-size:12px; color:#444; }
  .report h4 { color:#2f7d4a; font-size:17px; font-weight:400; margin:14px 0 6px; }
  .rp-row { padding:6px 0 8px; animation:land .35s ease; } .rp-row b { font-size:14px; }
  .rp-chg { margin:4px 0 2px; background:#ebe6d6; border-radius:4px; padding:4px 8px; font-size:12px; color:#444; }
  .rp-chg .up { color:#1f7a3a; font-weight:700; } .rp-chg .down { color:#b3261e; font-weight:700; }
  .rp-row small { display:block; color:#8a8573; font-size:11px; }
  .rp-quote { margin:6px 0 4px; padding:6px 10px; border-left:3px solid #cfc9b6; background:#ebe6d6; border-radius:0 4px 4px 0;
              font:12px/1.4 ui-monospace, Menlo, Consolas, monospace; color:#3a372e; word-break:break-word; }
  .rp-quote cite { display:block; font:11px -apple-system, "Segoe UI", sans-serif; color:#8a8573; margin-top:3px; font-style:normal; }
  .vok { color:#1f7a3a; font-weight:600; } .vno { color:#b3261e; font-weight:600; }
  .rp-note { font-size:11.5px; color:#7a7563; margin:-2px 0 6px; }
  .rp-ob { border-left:3px solid #2f7d4a; padding:4px 0 6px 10px; margin:6px 0; animation:land .35s ease; }
  .rp-ob span { font:800 9px -apple-system, sans-serif; letter-spacing:.06em; background:#2f7d4a; color:#fff; padding:1px 5px; border-radius:3px; }
  .rp-ob b { display:block; margin-top:3px; } .rp-ob small { color:#6b6656; }
  @keyframes land { from { transform:translateY(-6px); opacity:0; } }
  .chip-fly { position:fixed; z-index:50; left:0; top:0; color:#0b0d10; font:800 12px/1 ui-monospace, Menlo, monospace; padding:6px 9px; border-radius:7px;
              pointer-events:none; box-shadow:0 0 16px rgba(215,245,66,.5); transition:transform .75s cubic-bezier(.5,0,.25,1), opacity .25s; white-space:nowrap; }
  .row.scan { background:color-mix(in srgb, var(--spider) 8%, var(--card)); box-shadow:inset 3px 0 0 var(--spider); } .row.scan .tick { color:var(--spider); }
  @media (max-width:760px) { .stage { grid-template-columns:1fr; } .doc { height:460px; } .report { max-height:none; } }

__FINDINGS_CSS__
__PANELS_CSS__
__SETTINGS_CSS__
</style>
__VENDOR__</head>
<body><div class="wrap">
  <header class="top">
    <div class="brand-row"><div class="logo"><span class="logo-mark" aria-hidden="true"></span>Crawler</div><div class="top-right"><div class="meta">__UPDATED__</div>__RUN_BTN__ __CMD_BTN__ __SETTINGS_BTN__</div></div>
    <div class="hero">
      <div><h1>__HEADLINE__</h1>
        <p class="lede">From SEC filings, insider trades and public market data. Each finding says what happened and how strong the signal is, never why or what to do.</p></div>
      <div class="stats">
        <button type="button" class="stat hl" data-go="high" title="Show the high-strength findings"><b>__NHIGH__</b><span>High-strength findings</span></button>
        <button type="button" class="stat" data-go="companies" title="Go to the companies"><b>__NCOS__</b><span>Companies watched</span></button>
        <button type="button" class="stat" data-go="filings" title="Go to the filings"><b>__NFILINGS__</b><span>Filings read</span></button>
        <button type="button" class="stat" data-go="new" title="Show only the filings new this check"><b>__NNEW__</b><span>New this check</span></button>
      </div>
    </div>
  </header>
  <div class="filterbar">
    <nav class="jump" aria-label="Sections"><a href="#findings">Findings</a><a href="#tapeSec">Tape</a><a href="#stageWrap">Live crawl</a><a href="#readDoc">Read a document</a><a href="#companies">Companies</a><a href="#filingsSec">Filings</a><a href="#coverageSec">Coverage</a></nav>
    <div class="chips"><span class="fb-label">Sector</span>__CHIPS__</div>
  </div>

  <div id="blocks">   <!-- each .blk is one section; Settings can hide them or change their order -->
  <div class="blk" data-blk="ws">
  __WORKSPACE__
  </div>

  <div class="blk" data-blk="big">
  __BIG_PICTURE__
  </div>

  <div class="blk" data-blk="findings">
  __FINDINGS__
  </div>

  <div class="blk" data-blk="tape">
  <div class="sec-h" id="tapeSec"><h2>Insider tape</h2><p>Every saved open-market buy and sale, newest first. The bar shows the size of each one.</p></div>
  __TAPE__
  </div>

  <div class="blk" data-blk="crawl">
  <div id="stageWrap">
  <div class="sec-h"><h2>Live crawl</h2><p>Watch the crawler read the filings behind the findings, number by number.</p></div>
  <div class="stage">
    <div class="doc-wrap">
      <div class="doc" id="doc"><div class="doc-inner" id="docInner"></div><div class="doc-top" id="docTop" aria-live="off"></div><canvas id="cv"></canvas>
        <div class="rail" id="rail"><div class="thumb" id="railThumb"></div></div></div>
      <div class="sbar">
        <span class="sb-name" id="sbName"></span><span class="sb-stat"><b id="sbFig">0 figures</b></span><span class="sb-stat"><b id="sbObs">0 observations</b></span>
        <span class="spacer"></span>
        <button id="sbPause">Pause</button>
        <button class="sp" data-s="0.5">0.5x</button><button class="sp on" data-s="1">1x</button><button class="sp" data-s="2">2x</button><button class="sp" data-s="4">4x</button>
        <button id="sbSkip">Next ›</button><button id="sbPop" title="Open the crawler in its own window" aria-label="Open the crawler in its own window">⧉</button><span class="live replay" id="sbLive" title="Replaying what the last check read from SEC.gov">Replay</span>
        __SPIDER_BAR__
      </div>
    </div>
    <div class="pop-note" id="popNote" hidden><span>The crawler is running in its own window.</span><button id="popBack">Bring it back</button></div>
    <div class="report" id="rep"></div>
  </div>
  </div>
  </div>

  <div class="blk" data-blk="read">
  <div class="sec-h" id="readDoc"><h2>Read a document</h2><p>Drop in any filing and the crawler reads it here, in your browser.</p></div>
  <div class="upl">
    <label class="drop" id="drop"><input type="file" id="file" accept=".pdf,.htm,.html,.xhtml,.txt">
      <span class="dicon">⇪</span><b>Drop a filing here</b><span>or tap to pick one</span>
      <small>PDF, HTML or text. It's read in your browser and never uploaded anywhere.</small></label>
    <div class="find">
      <div class="fh">Find <span>optional</span></div>
      <textarea id="findBox" rows="4" placeholder="One per line, for example:&#10;revenue&#10;share repurchases&#10;how much cash"></textarea>
      <div class="qchips"><button class="qchip" data-w="revenue">+ Revenue</button><button class="qchip" data-w="net income">+ Net income</button>
        <button class="qchip" data-w="diluted eps">+ Diluted EPS</button><button class="qchip" data-w="cash">+ Cash</button>
        <button class="qchip" data-w="share repurchases">+ Share repurchases</button><button class="qchip" data-w="debt">+ Debt</button></div>
      <small>Leave it empty and the spider reads the main line items it can find.</small>
      <div class="runrow"><button id="runBtn">Run the crawler</button><span id="uplMsg"></span></div>
    </div>
  </div>
  </div>

  <div class="blk" data-blk="companies">
  <div class="sec-h" id="companies"><h2>Your companies</h2><p>Insider buys and sales over the last year, and when each company's next report is due. Click a card to filter.</p></div>
  <div class="cos" id="cos">__CARDS__</div>
  </div>

  <div class="blk" data-blk="compare">
  __COMPARE__
  </div>

  <div class="blk" data-blk="filings">
  <div class="sec-h" id="filingsSec"><h2>Filings</h2><p>Everything the crawler saved, newest first. Open one to see what it said.</p></div>
  <div class="ftools"><input type="search" id="fq" placeholder="Search filings by ticker, company or words" aria-label="Search filings"><span id="fCount" aria-live="polite"></span>
    <button type="button" class="newonly" id="newOnly" hidden>Only new filings <span aria-hidden="true">×</span></button></div>
  <div class="chips">__FORMCHIPS__</div>
  <div class="list" id="list">
    __ROWS__
    <div class="empty" id="none" hidden>Nothing matches those filters.</div>
  </div>
  <div class="fmore"><button id="rowMore" hidden></button></div>
  </div>

  <div class="blk" data-blk="coverage">
  <div class="sec-h" id="coverageSec"><h2>Data coverage</h2><p>What each source has saved, and the limits on it.</p></div>
  __COVERAGE__
  </div>
  </div>
  <footer>Data from SEC EDGAR, FINRA and GDELT. Open a filing for details, or use "source" to check a number on SEC.gov. Deadlines are estimates. Not investment advice.</footer>
</div>
__SETTINGS_PANEL__
__RUN_PANEL__
__CMD_HTML__
<script>
  let t = "ALL", f = "ALL", sct = "ALL", q = "", newOnly = false;   // ticker, form type, sector, search words, only new filings
  // Pop-out windows: a section moved into its own window leaves this document, but the filters, counts and
  // controls should keep finding it. So every lookup also searches the open pop-out windows.
  const POPWINS = new Set();
  const popDocs = () => [...POPWINS].filter(w => !w.closed).map(w => w.document);
  const _byId = document.getElementById.bind(document), _qs = document.querySelector.bind(document);
  document.getElementById = id => _byId(id) || popDocs().map(d => d.getElementById(id)).find(Boolean) || null;
  document.querySelector = sel => _qs(sel) || popDocs().map(d => d.querySelector(sel)).find(Boolean) || null;
  const $$ = s => [document, ...popDocs()].flatMap(d => [...d.querySelectorAll(s)]);
  // the sector filter can also be "PINNED": only the companies you starred (saved in Settings)
  const PINS = new Set(SETTINGS.pins || []);
  const sectorOk = (s, tk) => sct === "ALL" || (sct === "PINNED" ? PINS.has(tk) : s === sct);
  // the filings list is long (over a thousand rows), so it shows one page at a time
  const pageSize = () => +SETTINGS.rows || Infinity;
  let rowLimit = pageSize();
  const coName = {};
  $$(".co").forEach(c => coName[c.dataset.t] = (c.querySelector(".co-top span") || {}).textContent || "");
  // what the search box matches: ticker, company name, form and the one-line summary
  $$(".row").forEach(r => r.isNew = !!r.querySelector(".new"));
  $$(".row").forEach(r => r.q = (r.dataset.t + " " + (coName[r.dataset.t] || "") + " " + [...r.querySelectorAll(".line span, .line small")].map(x => x.textContent).join(" ")).toLowerCase());
  function apply() {
    let shown = 0, match = 0;
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    $$(".row").forEach(r => {
      const ok = (t === "ALL" || r.dataset.t === t) && (f === "ALL" || r.dataset.f === f) && sectorOk(r.dataset.s, r.dataset.t)
                 && words.every(w => r.q.includes(w)) && (!newOnly || r.isNew);
      if (ok) match++;
      r.matched = ok;
      const show = ok && match <= rowLimit;
      r.style.display = show ? "" : "none"; if (show) shown++;
    });
    drawMonths();
    document.getElementById("none").hidden = match > 0;
    document.getElementById("fCount").textContent = match ? `Showing ${shown.toLocaleString()} of ${match.toLocaleString()}` : "0 filings match";
    const more = document.getElementById("rowMore");
    more.hidden = shown >= match;
    more.textContent = `Show ${Math.min(pageSize(), match - shown).toLocaleString()} more`;
    $$(".co").forEach(c => { c.classList.toggle("on", c.dataset.t === t); c.style.display = sectorOk(c.dataset.s, c.dataset.t) ? "" : "none"; });
    if (typeof wsFilter === "function") wsFilter();   // the Workspace's watchlist follows the sector filter too
    if (typeof filterFindings === "function") filterFindings();   // the sector and company filters scope the findings too
  }
  // a heading above each month of filings, with how many filings in that month match the filters
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function drawMonths() {
    const list = document.getElementById("list");
    list.querySelectorAll(".grp").forEach(g => g.remove());
    const rows = [...list.querySelectorAll(".row")];
    const matched = {};   // month -> matching filings, counting ones past the current page too
    rows.forEach(r => { if (r.matched) matched[r.dataset.d] = (matched[r.dataset.d] || 0) + 1; });
    let last = null;
    rows.forEach(r => {
      if (r.style.display === "none" || r.dataset.d === last) return;
      last = r.dataset.d;
      const [y, m] = last.split("-"), n = matched[last];
      const g = document.createElement("div");
      g.className = "grp";
      g.innerHTML = `<b>${MONTHS[+m - 1]} ${y}</b><span>${n} filing${n === 1 ? "" : "s"}</span>`;
      r.before(g);
    });
  }
  function setChip(group, val) {
    $$(".chip[data-" + group + "]").forEach(x => x.classList.toggle("on", x.dataset[group] === val));
    if (group === "t") t = val; else if (group === "s") { sct = val; t = "ALL"; } else f = val;
    rowLimit = pageSize();   // a new filter starts again from the first page
    apply();
  }
  $$(".chip").forEach(c => c.onclick = () => c.dataset.s !== undefined ? setChip("s", c.dataset.s) : setChip("f", c.dataset.f));
  $$(".co").forEach(c => c.onclick = () => setChip("t", t === c.dataset.t ? "ALL" : c.dataset.t));
  // each row's details wait in a <template> (parsed, but not built or drawn) until the row is first opened:
  // with 2,600+ filings that's most of the page's elements, so the page starts lighter
  $$(".line").forEach(b => b.onclick = () => {
    const row = b.parentElement, waiting = row.querySelector(":scope > template.dt");
    if (waiting) waiting.replaceWith(waiting.content.cloneNode(true));
    row.classList.toggle("expanded");
  });
  document.getElementById("rowMore").onclick = () => { rowLimit += pageSize(); apply(); };
  let qTimer;   // wait for a short pause in typing before filtering 1,000+ rows
  document.getElementById("fq").addEventListener("input", ev => { clearTimeout(qTimer); qTimer = setTimeout(() => { q = ev.target.value; rowLimit = pageSize(); apply(); }, 120); });

  // ---- the crawler: a neon spider that reads each filing and builds the report ----
  const STAGE = __STAGE__;
  const docEl = document.getElementById("doc"), inner = document.getElementById("docInner");
  const cv = document.getElementById("cv"), ctx = cv.getContext("2d");
  const rail = document.getElementById("rail"), thumb = document.getElementById("railThumb");
  const sbName = document.getElementById("sbName"), sbFig = document.getElementById("sbFig"), sbObs = document.getElementById("sbObs"), sbLive = document.getElementById("sbLive");
  const rep = document.getElementById("rep");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const COLORS = __SPIDER_COLORS__;   // every spider colour (dashboard/themes.py)
  window.SPIDER_COLORS = COLORS;
  let C = COLORS.lime;

  let W = 0, H = 0, item = null, idx = -1, targets = [], scroll = 0, maxScroll = 0;
  let body = { x: 0, y: 0 }, legs = [], tethers = [], speed = 1, paused = false;
  let calloutEnd = {};
  let mode = "read", grab = null, clock = 0, doneAt = 0, figs = 0, obs = 0, last = 0;

  function size() {
    const r = docEl.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  // ---------- the filing page ----------
  const filler = (n, seed, cols = 2) => {
    let h = "";
    for (let k = 0; k < n; k++) {
      const w = 28 + ((seed * 7 + k * 13) % 34);
      h += `<div class="tr dim"><span class="lab"><i style="width:${w}%"></i></span>${"<span class='num'><i></i></span>".repeat(cols)}</div>`;
    }
    return h;
  };
  const para = (n, seed) => { let h = '<div class="para">'; for (let k = 0; k < n; k++) h += `<i style="width:${70 + ((seed + k * 17) % 28)}%"></i>`; return h + "</div>"; };

  // the words of a table line, and the numbers at its end (up to four); null if it isn't a table line
  const NUMTOK = /^(\(?\$?\d[\d,]*(\.\d+)?\)?%?|—|–)$/;
  function splitRow(text) {
    const toks = text.split(" "), nums = [];
    while (toks.length > 1 && NUMTOK.test(toks[toks.length - 1])) nums.unshift(toks.pop());
    const label = toks.join(" ");
    return nums.length && nums.length <= 4 && /[a-z]{3}/i.test(label) && nums.some(n => /\d/.test(n)) ? { label, nums } : null;
  }
  // the strip across the top of the page: what's being read, and (for real documents) which page the spider is on
  let pageMarks = [], shownPage = null;
  function drawDocTop(it) {
    const top = document.getElementById("docTop");
    const what = it.kind === "doc" && !it.sec ? "Your document" : it.form === "4" ? "Form 4" : "Form " + it.form;
    top.innerHTML = `<b>${esc(it.ticker === "DOC" ? it.company : it.ticker)}</b><span>${esc(what)}, ${it.sec ? "filed " : ""}${esc(it.date)}</span>`
      + (it.pages ? `<span class="pg" id="docPage"></span>` : "");
    shownPage = null;
  }
  function updPage() {
    const el = document.getElementById("docPage");
    if (!el || !pageMarks.length) return;
    const look = scroll + body.y;   // where the spider is, in page coordinates
    let pg = pageMarks[0].page;
    pageMarks.forEach(m => { if (m.y <= look) pg = m.page; });
    if (pg !== shownPage) { shownPage = pg; el.textContent = `Page ${pg} of ${item.pages}`; }
  }

  function buildDoc(it) {
    drawDocTop(it);
    let h = `<div class="cohead">${esc(it.company.toUpperCase())}</div>`;
    if (it.kind === "fin") {
      const row = (r, sec) => `<div class="tr"><span class="lab" data-k="${esc(r.label)}">${esc(r.label)}</span>
        <span class="num" data-k="${esc(r.label)}" data-v="now">${esc(r.now)}</span>
        <span class="num" data-k="${esc(r.label)}" data-v="before">${esc(r.before || "—")}</span></div>`;
      h += `<div class="sttl" data-h>Condensed Consolidated Statements of Operations</div><div class="ssub">(Unaudited)</div>
        <div class="tr th"><span class="lab"></span><span class="num">${esc(it.periodNow)}</span><span class="num">${esc(it.periodBefore)}</span></div>`;
      h += filler(2, 1);
      it.flows.forEach((r, i) => { h += row(r) + filler(1 + (i % 2), i + 3); });
      h += `<div class="foot">See accompanying Notes to Condensed Consolidated Financial Statements.</div>${para(4, 2)}`;
      if (it.instants.length) {
        h += `<div class="sttl" data-h>Condensed Consolidated Balance Sheets</div><div class="ssub">(Unaudited)</div>
          <div class="tr th"><span class="lab"></span><span class="num">${esc(it.instNow)}</span><span class="num">${esc(it.instBefore)}</span></div>`;
        h += filler(2, 5);
        it.instants.forEach((r, i) => { h += row(r) + filler(2, i + 9); });
      }
      h += `<div class="sttl" data-h>Notes to Condensed Consolidated Financial Statements</div>` + para(6, 4) + para(5, 8);
    } else if (it.kind === "f4") {
      h += `<div class="sttl" data-h>Form 4 · Statement of Changes in Beneficial Ownership</div>
        <div class="tr"><span class="lab">Reporting person</span><span class="num wide" data-k="owner">${esc(it.owner)}</span></div>
        <div class="tr"><span class="lab">Relationship</span><span class="num wide" data-k="role">${esc(it.role || "—")}</span></div>
        ${para(3, 3)}<div class="sttl" data-h>Table I · Non-Derivative Securities Acquired, Disposed of, or Owned</div>
        <div class="tr th"><span class="lab">Transaction</span><span class="num">Shares</span><span class="num">Price</span></div>`;
      it.txs.forEach((t, i) => {
        h += `<div class="tr"><span class="lab" data-k="tx${i}">${esc(t.date)} · ${esc(t.label)}</span>
          <span class="num" data-k="tx${i}" data-v="now">${esc(t.shares)}</span><span class="num" data-k="tx${i}" data-v="before">${esc(t.price || "—")}</span></div>` + filler(1, i);
      });
      h += para(5, 6) + `<div class="sttl" data-h>Explanation of Responses</div>` + para(7, 9);
    } else if (it.kind === "doc") {
      const ask = "Looking for: " + it.asked.join(", ");
      h = `<div class="cohead">${esc(it.company)}</div><div class="ssub ask" title="${esc(ask)}">${esc(ask)}</div>`;
      it.view.forEach(v => {
        if (v.type === "page") h += `<div class="pgmark" data-h data-p="${v.page}">Page ${v.page}</div>`;
        else if (v.type === "gap") h += `<div class="gapmark">· · ·</div>`;
        else if (v.type === "part") h += `<div class="sttl" data-h>${esc(v.label)}</div>`;   // press release, risk factors, red flags
        else if (v.type === "ctx") {
          const r = splitRow(v.text);   // a table line gets its numbers in columns, like the filing lays them out
          h += r ? `<div class="tr d4 ctx"><span class="lab">${esc(r.label)}</span>${r.nums.map(n => `<span class="num">${esc(n)}</span>`).join("")}${"<span></span>".repeat(4 - r.nums.length)}</div>`
                 : `<div class="tline">${esc(v.text)}</div>`;
        }
        else if (v.h.nums.length) h += `<div class="tr d4"><span class="lab" data-k="${v.h.k}">${esc(v.h.label)}</span>
            <span class="num" data-k="${v.h.k}" data-v="now">${esc(v.h.nums[0])}</span>${v.h.nums[1] ? `<span class="num" data-k="${v.h.k}" data-v="before">${esc(v.h.nums[1])}</span>` : "<span></span>"}<span></span><span></span></div>`;
        else h += `<div class="tline hitline"><span class="num txt" data-k="${v.h.k}" data-v="now">${esc(v.h.line || v.h.snippet)}</span></div>`;   // the line exactly as it is in the filing
      });
    } else {
      h += `<div class="sttl" data-h>Form 8-K · Current Report</div>` + para(4, 1);
      it.items.forEach((t, i) => {
        h += `<div class="tr item"><span class="lab" data-k="it${i}">Item ${esc(t.code)}</span><span class="num wide" data-k="it${i}" data-v="now">${esc(t.name)}</span></div>` + para(3, i + 2);
      });
      h += `<div class="sttl" data-h>Signatures</div>` + para(4, 7);
    }
    inner.innerHTML = h;
    inner.style.transform = "translateY(0)";

    // reading targets, top to bottom, in page coordinates
    const base = inner.getBoundingClientRect();
    const box = el => { const r = el.getBoundingClientRect(); return { x: r.left - base.left + r.width / 2, y: r.top - base.top + r.height / 2 }; };
    const keys = [...new Set([...inner.querySelectorAll(".num[data-k]")].map(e => e.dataset.k))];
    targets = keys.map(k => {
      const now = inner.querySelector(`.num[data-k="${k}"][data-v="now"]`) || inner.querySelector(`.num[data-k="${k}"]`);
      const bef = inner.querySelector(`.num[data-k="${k}"][data-v="before"]`);
      const lab = inner.querySelector(`.lab[data-k="${k}"]`);
      return { k, now, bef, lab, p: box(now), pb: bef && box(bef), pl: lab && box(lab), done: false };
    }).sort((a, b) => a.p.y - b.p.y);
    targets.heads = [...inner.querySelectorAll("[data-h]")].map(el => ({ el, p: box(el), done: false }));
    pageMarks = [...inner.querySelectorAll(".pgmark[data-p]")].map(el => ({ y: box(el).y, page: +el.dataset.p }));
    maxScroll = Math.max(0, inner.scrollHeight - H + 40);

    rail.querySelectorAll("b").forEach(b => b.remove());
    targets.forEach(t => { const b = document.createElement("b"); b.style.top = (t.p.y / inner.scrollHeight * 100) + "%"; rail.appendChild(b); t.mark = b; });
  }

  // ---------- the report ----------
  function startReport(it) {
    const kind = it.form === "4" ? "Insider trade" : it.form === "144" ? "Planned sale" : (it.form === "13D" || it.form === "13G") ? "5%+ owner"
      : (it.kind === "fin" || (it.sec && it.form !== "8-K")) ? (it.form === "10-K" ? "Annual report" : "Quarterly report")
      : it.kind === "f4" ? "Insider trade" : it.sec ? "Current report" : it.kind === "doc" ? "Document report" : "Current report";
    rep.innerHTML = `<div class="rp-top"><span class="brand">Crawler <em>↗</em></span><span class="rp-kind">${esc(kind.toUpperCase())}</span></div>
      <h3>${esc(it.company)} <small>${it.kind === "doc" && !it.sec ? "" : esc(it.ticker)}</small></h3>
      <div class="rp-meta">${it.sec ? `${esc(it.form === "4" ? "Form 4" : it.form === "144" ? "Form 144" : it.form === "13D" || it.form === "13G" ? "Schedule " + it.form : it.form)} · filed ${esc(it.date)} · ${it.pages} page${it.pages === 1 ? "" : "s"} · read from the filing on SEC.gov`
        : it.kind === "doc" ? `Your document · ${it.pages} pages · read ${esc(it.date)} · looking for ${esc(it.words.length ? it.words.join(", ") : "the main line items")}`
        : `${esc(it.form === "4" ? "Form 4" : it.form)} · filed ${esc(it.date)}${it.periodNow ? " · period ended " + esc(it.periodNow) : ""}`}</div>
      <div class="rp-cov" id="rpCov">Reading… 0 figures</div>
      <h4>${esc(kind)}</h4><div id="rpRows"></div><div id="rpObs"></div>`;
  }
  function addRow(t) {
    const it = item, rows = document.getElementById("rpRows"), d = document.createElement("div");
    d.className = "rp-row";
    if (it.kind === "fin") {
      const r = [...it.flows, ...it.instants].find(r => r.label === t.k);
      d.innerHTML = `<b>${esc(r.label)}: ${esc(r.now)}</b>` + (r.pct ? `<div class="rp-chg">Change vs ${esc(r.instant ? "as of " + it.instBefore : it.periodBefore)}: <span class="${r.up ? "up" : "down"}">${esc(r.pct)}</span></div>` : "")
        + `<small>Reported figure, from the company's tagged data in this filing.</small>`;
    } else if (it.kind === "f4") {
      if (t.k === "owner") d.innerHTML = `<b>Insider: ${esc(it.owner)}</b>`;
      else if (t.k === "role") d.innerHTML = `<b>Role: ${esc(it.role || "—")}</b>`;
      else { const x = it.txs[+t.k.slice(2)]; d.innerHTML = `<b>${esc(x.label)}: ${esc(x.shares)} shares${x.price ? " at " + esc(x.price) : ""}</b>${x.value ? `<div class="rp-chg">Total value: <span class="${x.kind === "buy" ? "up" : x.kind === "sale" ? "down" : ""}">${esc(x.value)}</span></div>` : ""}<small>${esc(x.date)}</small>`; }
    } else if (it.kind === "doc") {
      const x = it.hits.find(h => h.k === t.k);
      // show the actual line from the document, where it is, and whether it matches the reported number
      const f4 = it.form === "4";   // a Form 4 row is checked against the trade data in the same filing
      const ownForm = it.form === "144" || it.form === "13D" || it.form === "13G";   // checked against the same filing's structured (XML) data
      const check = x.checkable && ownForm ? (x.verified ? `<span class="vok">✓ Matches the numbers in this filing's structured data</span>`
                                                         : `<span class="vno">Doesn't match this filing's structured data. Double-check it.</span>`)
        : x.checkable ? (x.verified ? `<span class="vok">✓ ${f4 ? "Shares and price match the filing's trade data" : `Matches the number ${esc(it.ticker)} reported to the SEC`}</span>`
                                              : `<span class="vno">${f4 ? "Shares found, but the price didn't match the filing's trade data. Double-check it." : x.check === "double-check" ? `Close to the reported number, but ${esc(x.check_note)}. Double-check it.` : "Couldn't match this to the reported number. Double-check it."}</span>`) : "";
      d.innerHTML = `<b>${esc(x.nums.length ? (f4 ? `${x.word}: ${x.nums[0]} shares${x.nums[1] ? " at " + x.nums[1] : ""}` : x.label + ": " + x.nums[0]) : x.word)}</b>`
        + `<blockquote class="rp-quote">${esc(x.nums.length ? (x.line || x.label + " " + x.nums.join(" ")) : x.snippet)}<cite>p. ${x.page}</cite></blockquote>`
        + (check ? `<small>${check}</small>` : "") + (it.sec ? "" : `<small>You asked for "${esc(x.word)}"</small>`);
    } else {
      const x = it.items[+t.k.slice(2)];
      d.innerHTML = `<b>Item ${esc(x.code)}: ${esc(x.name)}</b>${x.flag ? `<div class="rp-chg"><span class="down">Worth a closer look</span></div>` : ""}`;
    }
    rows.appendChild(d);
    rep.scrollTo({ top: rows.offsetTop + rows.offsetHeight - rep.clientHeight + 60, behavior: "smooth" });
    if (mode !== "done") document.getElementById("rpCov").textContent = `Reading… ${figs} figure${figs === 1 ? "" : "s"}`;
  }
  function addObs(o) {
    const box = document.getElementById("rpObs");
    if (!box.children.length) box.insertAdjacentHTML("beforeend", "<h4>Findings</h4>" + (item.kind === "doc" && !item.sec ? '<div class="rp-note">Compares the first two number columns on each line. Check the filing\'s column headers to see which periods they are.</div>' : ""));
    box.insertAdjacentHTML("beforeend", `<div class="rp-ob"><span>OBSERVATION</span><b>${esc(o.text)}</b><small>${esc(o.detail)}</small></div>`);
  }

  // ---------- spider legs ----------
  const LEGS = 10, L1 = 66, L2 = 78;
  function initLegs() {
    legs = [];
    for (let i = 0; i < LEGS; i++) {
      const side = i < 5 ? -1 : 1, j = i % 5;
      const a = side < 0 ? Math.PI + (-.95 + j * .48) * -1 : (-.95 + j * .48);   // fan out left and right
      const reach = 100 + (j === 0 || j === 4 ? 22 : 0);
      const f = { x: body.x + Math.cos(a) * reach, y: body.y + scroll + Math.sin(a) * reach };
      legs.push({ a, reach, foot: { ...f }, from: { ...f }, to: { ...f }, t: 1, group: (i + j) % 2 });
    }
  }
  function stepLegs(dt) {
    const moving = legs.some(l => l.t < 1);
    for (const l of legs) {
      if (l.t < 1) {
        l.t = Math.min(1, l.t + dt * 7);
        const e = l.t < .5 ? 2 * l.t * l.t : 1 - Math.pow(-2 * l.t + 2, 2) / 2;
        l.foot.x = l.from.x + (l.to.x - l.from.x) * e; l.foot.y = l.from.y + (l.to.y - l.from.y) * e;
        continue;
      }
      const rx = body.x + Math.cos(l.a) * l.reach, ry = body.y + scroll + Math.sin(l.a) * l.reach;
      const d = Math.hypot(l.foot.x - rx, l.foot.y - ry);
      const otherSetMoving = legs.some(o => o !== l && o.t < 1 && o.group !== l.group);   // alternate legs, like a real walk
      if ((d > 42 && !otherSetMoving) || d > 85) {
        l.from = { ...l.foot }; l.to = { x: rx + (rx - l.foot.x) * .3, y: ry + (ry - l.foot.y) * .35 }; l.t = 0;
      }
    }
    return moving;
  }
  function knee(h, f, side) {
    const dx = f.x - h.x, dy = f.y - h.y, d = Math.min(Math.hypot(dx, dy), L1 + L2 - 1);
    const a = (L1 * L1 - L2 * L2 + d * d) / (2 * d), hh = Math.sqrt(Math.max(0, L1 * L1 - a * a));
    const ux = dx / (Math.hypot(dx, dy) || 1), uy = dy / (Math.hypot(dx, dy) || 1);
    const mx = h.x + ux * a, my = h.y + uy * a;
    return { x: mx - uy * hh * side, y: my + ux * hh * side - hh * .35 };   // knees bend up and out
  }

  // ---------- drawing ----------
  function draw() {
    ctx.clearRect(0, 0, W, H);
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    // tethers: long straight lines out to whatever it's reading
    for (const t of tethers) {
      const e = Math.min(1, t.age / .25), fade = t.age > t.life ? Math.max(0, 1 - (t.age - t.life) / .4) : 1;
      const tx = t.p.x, ty = t.p.y - scroll, x = body.x + (tx - body.x) * e, y = body.y + (ty - body.y) * e;
      ctx.globalAlpha = fade; ctx.strokeStyle = t.pink ? C.tip : C.leg; ctx.lineWidth = t.pink ? 1.4 : 2;
      ctx.shadowColor = t.pink ? C.tip : C.glow; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.moveTo(body.x, body.y + 6); ctx.lineTo(x, y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    // in the Pixel terminal layout the spider is a pixel sprite (dashboard/terminal.py); everywhere else, the one below
    if (window.tmPixelSpider && document.documentElement.dataset.layout === "terminal") { ctx.shadowBlur = 0; tmPixelSpider(ctx, body, clock, C, still); return; }
    // legs
    ctx.shadowColor = C.glow; ctx.shadowBlur = 7;
    for (let i = 0; i < legs.length; i++) {
      const l = legs[i], side = i < 5 ? -1 : 1;
      const hip = { x: body.x + side * 4, y: body.y - 6 + (i % 5) * 3.2 };
      const f = { x: l.foot.x, y: l.foot.y - scroll - (l.t < 1 ? Math.sin(l.t * Math.PI) * 10 : 0) };
      const k = knee(hip, f, side);
      ctx.strokeStyle = C.leg; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(hip.x, hip.y); ctx.lineTo(k.x, k.y); ctx.lineTo(f.x, f.y); ctx.stroke();
      ctx.fillStyle = C.leg; ctx.beginPath(); ctx.arc(k.x, k.y, 1.6, 0, 7); ctx.fill();
      ctx.fillStyle = C.tip; ctx.beginPath(); ctx.arc(f.x, f.y, 2.4, 0, 7); ctx.fill();
    }
    // body: tall outlined box with a dot, like the video
    ctx.shadowBlur = 10; ctx.fillStyle = "#0b0d10"; ctx.strokeStyle = C.leg; ctx.lineWidth = 2.2;
    ctx.beginPath(); ctx.roundRect(body.x - 7, body.y - 13, 14, 26, 3); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.leg; ctx.beginPath(); ctx.arc(body.x, body.y + 6, 2.6, 0, 7); ctx.fill();
    ctx.shadowBlur = 0;
  }

  // ---------- the loop ----------
  function next() {
    if (!STAGE.length) return;
    idx = (idx + 1) % STAGE.length; item = STAGE[idx];
    mode = "loading";   // wait for the new page to be built before reading
    docEl.classList.add("flip");
    setTimeout(() => {
      buildDoc(item); startReport(item); docEl.classList.remove("flip");
      scroll = 0; figs = 0; obs = 0; tethers = []; grab = null; mode = "read"; calloutEnd = {}; doneKeys = new Set();
      body = { x: W * .5, y: H * .46 }; initLegs();
      sbName.textContent = `${item.ticker} ${item.form === "4" ? "Form 4" : item.form} ${item.date}`;
      const liveNow = item.kind === "doc" && !item.sec;   // your own document, being read in this browser right now
      sbLive.textContent = liveNow ? "LIVE" : "Replay"; sbLive.classList.toggle("replay", !liveNow);
      sbLive.title = liveNow ? "Reading your document now, in this browser" : "Replaying what the last check read from SEC.gov";
      updateBar();
      $$(".row.scan").forEach(r => r.classList.remove("scan"));
      const row = document.querySelector(`.row[data-acc="${item.acc}"]`); if (row) row.classList.add("scan");
      if (still) { targets.forEach(t => hit(t, true)); finish(); }
    }, 400);
  }
  function updateBar() {
    sbFig.textContent = `${figs} figure${figs === 1 ? "" : "s"}`;
    sbObs.textContent = `${obs} observation${obs === 1 ? "" : "s"}`;
  }
  function tag(p, text, pink) {
    const g = document.createElement("div"); g.className = "gtag" + (pink ? " pink" : "");
    g.textContent = text.length > 34 ? text.slice(0, 32) + "…" : text; g.style.left = p.x + "px"; g.style.top = (p.y - 26) + "px";
    inner.appendChild(g); setTimeout(() => g.classList.add("out"), 1500); setTimeout(() => g.remove(), 2000);
  }
  function callout(t, o) {
    const c = document.createElement("div"); c.className = "callout";
    c.innerHTML = `<span>OBSERVATION</span><b>${esc(o.text)}</b><small>${esc(o.detail)}</small>`;
    const left = body.x > W / 2;
    c.style.left = (left ? 10 : Math.max(10, inner.clientWidth - 230)) + "px";
    inner.appendChild(c);
    // stack cards so they never cover each other
    const side = left ? "L" : "R", top = Math.max(t.p.y + 14, (calloutEnd[side] || 0) + 6);
    c.style.top = top + "px"; calloutEnd[side] = top + c.offsetHeight;
  }
  let doneKeys = new Set();   // what's been read on this filing, so a re-layout doesn't lose it
  function hit(t, quiet) {
    t.done = true; figs++; doneKeys.add(t.k);
    t.now.classList.add("hit"); if (t.bef) t.bef.classList.add("hit", "pink"); if (t.lab) t.lab.classList.add("hit");
    if (t.mark) t.mark.classList.add("on");
    if (!quiet) { tag(t.p, t.now.textContent, false); if (t.bef && t.bef.textContent !== "—") setTimeout(() => tag(t.pb, t.bef.textContent, true), 250); fly(t); }
    else addRow(t);
    // observations go in the report only, so they never cover the document
    (item.observations || []).filter(o => o.key === t.k).forEach(o => { obs++; addObs(o); });
    updateBar();
  }
  function fly(t) {
    if (popup) { const it = item; setTimeout(() => { if (item === it) addRow(t); }, 300); return; }   // can't fly between windows
    const from = t.now.getBoundingClientRect(), to = document.getElementById("rpRows").getBoundingClientRect();
    const chip = document.createElement("div"); chip.className = "chip-fly"; chip.textContent = t.now.textContent.length > 30 ? t.now.textContent.slice(0, 28) + "…" : t.now.textContent;
    chip.style.background = C.leg; chip.style.transform = `translate(${from.left}px, ${from.top}px)`;
    document.body.appendChild(chip);
    requestAnimationFrame(() => requestAnimationFrame(() => chip.style.transform = `translate(${to.left + 8}px, ${to.bottom}px) scale(.85)`));
    const forItem = item;   // if you skip ahead while it's flying, don't drop it into the next report
    setTimeout(() => { chip.style.opacity = 0; if (item === forItem) addRow(t); setTimeout(() => chip.remove(), 250); }, 760);
  }
  function finish() {
    mode = "done"; doneAt = clock;
    const cov = document.getElementById("rpCov");
    if (cov) cov.innerHTML = item.kind === "doc"
      ? `Found <b>${item.asked.length - item.missing.length} of ${item.asked.length}</b> ${item.sec ? "in the filing" : "things looked for"} · ${figs} matches · ${obs} observations`
      : `Coverage: <b>complete</b> · ${figs} figures · ${obs} observations`;
    const rpObs = document.getElementById("rpObs");
    if (item.kind === "doc" && item.missing.length && rpObs) rpObs.insertAdjacentHTML("beforeend",
      `<h4>Not found</h4><div class="rp-row"><b>${item.missing.map(esc).join(", ")}</b><small>${item.sec ? "Not in this filing's text." : "Try different words, like the exact line name in the filing."}</small></div>`);
    // started from a finding's "Watch the crawler read it": end with what it rests on and how it was worked out
    if (item.finding && rpObs) {
      const fd = item.finding, asked = item.asked || [], missing = item.missing || [];
      const found = (item.hits || []).filter(h => !asked.length || asked.includes(h.word));
      const mark = h => h.checkable ? (h.verified ? " ✓ matches the tagged number" : h.check === "double-check" ? " · double-check: " + h.check_note : " · couldn't match the tagged number") : "";
      rpObs.insertAdjacentHTML("beforeend", `<h4>Behind this finding</h4>`
        + `<div class="rp-row"><b>Lines found: ${found.length}${asked.length ? " of " + asked.length : ""}</b>`
        + (found.length ? `<ol class="rp-calc">${found.map(h => `<li>${esc(h.word)}, p. ${h.page}${esc(mark(h))}</li>`).join("")}</ol>` : "<small>None of its lines were found in this filing's text.</small>") + `</div>`
        + (missing.length ? `<div class="rp-row"><b>Not found in this filing</b><small>${missing.map(esc).join(", ")}</small></div>` : "")
        + (fd.calc && fd.calc.length ? `<div class="rp-row"><b>How it was worked out</b><ol class="rp-calc">${fd.calc.map(c => `<li>${esc(c)}</li>`).join("")}</ol></div>` : "")
        + `<div class="rp-row"><b>Rule: ${esc(fd.rule)}</b><small>Fires on: ${esc(fd.rule_text)}.</small></div>`
        + `<div class="rp-ob rp-fd"><span>STRENGTH · ${esc(fd.strength.toUpperCase())}</span><b>${esc(fd.text)}</b><small>Why ${esc(fd.why)}</small></div>`);
    }
    // if this filing is behind something on the Findings list, say what, once the page has been read
    else if ((item.findings || []).length && rpObs) rpObs.insertAdjacentHTML("beforeend", "<h4>On the Findings list</h4>" + item.findings.map(x =>
      `<div class="rp-ob rp-fd"><span>${esc(x.strength.toUpperCase())} · ${esc(x.rule.toUpperCase())}</span><b>${esc(x.text)}</b><small>Why ${esc(x.why)}</small></div>`).join(""));
    sbFig.textContent = `${figs} figures ✓`;
  }

  function frame(ts) {
    const dt = Math.min(.05, Math.max(0, (ts - (last || ts)) / 1000)) * (paused ? 0 : speed); last = ts;
    clock += dt;
    tethers.forEach(t => t.age += dt); tethers = tethers.filter(t => t.age < t.life + .4);
    // light up section headings as it passes them
    (targets.heads || []).forEach(hd => { if (!hd.done && hd.p.y - scroll < body.y + 40) { hd.done = true; hd.el.classList.add("hit"); tethers.push({ p: hd.p, age: 0, life: .5, pink: false }); } });

    const t = targets.find(t => !t.done);
    if (mode === "read") {
      if (t && (t.p.y - scroll <= body.y + 14 || body.y >= H * .88)) { mode = "grab"; grab = { t, k: 0, step: 0 }; }
      else if (!t && scroll >= maxScroll) finish();
      else if (scroll >= maxScroll) body.y = Math.min(H * .88, body.y + 46 * dt);   // page can't scroll further: walk down to what's left
      else scroll = Math.min(maxScroll, scroll + 46 * dt);
      const goal = t ? Math.max(W * .2, Math.min(W * .8, t.p.x * .45 + W * .3)) : W * .5;
      body.x += (goal + Math.sin(clock * 1.3) * 18 - body.x) * Math.min(1, dt * 1.6);
      if (!t && scroll >= maxScroll && mode === "read") finish();
    } else if (mode === "grab") {
      grab.k += dt;
      const g = grab;
      if (g.step === 0) { tethers.push({ p: g.t.p, age: 0, life: 1, pink: false }); if (g.t.pl) tethers.push({ p: g.t.pl, age: 0, life: 1, pink: true }); if (g.t.pb) tethers.push({ p: g.t.pb, age: 0, life: 1, pink: true }); g.step = 1; }
      if (g.step === 1 && g.k > .3) { hit(g.t); g.step = 2; }
      if (g.k > .95) mode = "read";
    } else if (mode === "done" && STAGE.length > 1 && clock - doneAt > (item.kind === "doc" ? 10 : 3)) next();   // give your own document's report time to be read

    if (!still) stepLegs(dt);
    inner.style.transform = `translateY(${-scroll}px)`;
    thumb.style.top = (maxScroll ? scroll / maxScroll * 100 : 0) + "%";
    updPage();
    draw();
    schedule();
  }
  let loopGen = 0;
  function schedule() {
    const g = loopGen;
    (popup || window).requestAnimationFrame(ts => { if (g === loopGen) frame(ts); });
  }

  // ---- read your own document + Find ----
  const PDFJS = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/";
  // what each search word also matches in filings (lowercase)
  const SYNONYMS = {
    "revenue": ["total revenue", "net revenue", "revenues", "revenue", "total net sales", "net sales"],
    "net income": ["net income (loss)", "net income", "net earnings", "net loss"],
    "operating income": ["operating income", "income from operations", "operating profit", "operating loss"],
    "gross margin": ["gross margin", "gross profit"],
    "diluted eps": ["diluted", "earnings per share"],
    "eps": ["diluted", "earnings per share"],
    "cash": ["cash and cash equivalents", "cash, cash equivalents"],
    "how much cash": ["cash and cash equivalents", "cash, cash equivalents"],
    "share repurchases": ["repurchase", "repurchased", "buyback", "buy back"],
    "buybacks": ["repurchase", "repurchased", "buyback"],
    "debt": ["long-term debt", "term debt", "total debt", "notes payable"],
    "research and development": ["research and development"],
    "r&d": ["research and development"],
    "dividends": ["dividend"],
    "total assets": ["total assets"],
    "total liabilities": ["total liabilities"],
    "free cash flow": ["cash generated by operating", "net cash provided by operating", "operating activities"],
  };
  const DEFAULT_FIND = ["revenue", "net income", "operating income", "gross margin", "diluted eps", "cash", "total assets", "total liabilities", "share repurchases"];
  const NUM = /\(?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?%?/g;

  const fileIn = document.getElementById("file"), drop = document.getElementById("drop");
  const findBox = document.getElementById("findBox"), uplMsg = document.getElementById("uplMsg");
  let loaded = null;   // { name, lines: [{text, page}], pages }

  function loadScript(src) {
    return new Promise((ok, bad) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => bad(new Error("couldn't load " + src)); document.head.appendChild(s); });
  }

  async function readPdf(buf) {
    if (!window.pdfjsLib) await loadScript(PDFJS + "pdf.min.js");
    try {   // run the PDF worker from a blob so it works when the dashboard is opened as a local file
      const w = await fetch(PDFJS + "pdf.worker.min.js").then(r => r.text());
      pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([w], { type: "text/javascript" }));
    } catch (e) { pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS + "pdf.worker.min.js"; }
    const pdf = await pdfjsLib.getDocument({ data: buf }).promise, lines = [];
    for (let p = 1; p <= pdf.numPages; p++) {
      uplMsg.textContent = `Reading page ${p} of ${pdf.numPages}…`;
      const tc = await (await pdf.getPage(p)).getTextContent();
      const rows = new Map();   // group text pieces into lines by their height on the page
      for (const it of tc.items) {
        if (!it.str.trim()) continue;
        const y = Math.round(it.transform[5] / 3) * 3;
        if (!rows.has(y)) rows.set(y, []);
        rows.get(y).push({ x: it.transform[4], s: it.str });
      }
      [...rows.entries()].sort((a, b) => b[0] - a[0]).forEach(([, parts]) => {
        parts.sort((a, b) => a.x - b.x);
        let text = "", lastX = -1e9;
        for (const q of parts) { text += (text && q.x - lastX > 4 ? "  " : "") + q.s; lastX = q.x + q.s.length * 4; }
        lines.push({ text: text.replace(/\s+/g, " ").trim(), page: p });
      });
    }
    return { lines, pages: pdf.numPages };
  }

  function readHtml(src) {
    const d = new DOMParser().parseFromString(src, "text/html");
    d.querySelectorAll("script, style, ix\\:header, [style*='display:none'], [style*='display: none']").forEach(e => e.remove());
    let page = 1;
    // SEC filings mark page breaks with page-break styles; use them to count pages
    d.querySelectorAll("[style*='page-break-before'], [style*='page-break-after'], [style*='break-before'], [style*='break-after']").forEach(e => {
      const after = /page-break-after|break-after/.test(e.getAttribute("style"));
      e[after ? "after" : "before"](d.createTextNode("\n\f\n"));
    });
    d.querySelectorAll("td, th").forEach(e => e.append(d.createTextNode("  ")));
    d.querySelectorAll("tr, p, div, br, li, h1, h2, h3, h4, h5, h6").forEach(e => e.append(d.createTextNode("\n")));
    const lines = [];
    for (const raw of (d.body ? d.body.textContent : "").split("\n")) {
      if (raw.includes("\f")) { page++; continue; }
      const text = raw.replace(/\s+/g, " ").replace(/\$ (\d)/g, "$$$1").replace(/\( (\d)/g, "($1").replace(/(\d) \)/g, "$1)").trim();
      if (text) lines.push({ text, page });
    }
    return { lines, pages: page };
  }

  function readText(src) {
    let page = 1; const lines = [];
    for (const raw of src.split("\n")) { if (raw.includes("\f")) page++; const t = raw.replace(/\s+/g, " ").trim(); if (t) lines.push({ text: t, page }); }
    return { lines, pages: page };
  }

  async function loadFile(f) {
    uplMsg.textContent = `Opening ${f.name}…`; uplMsg.className = "";
    try {
      const ext = f.name.toLowerCase().split(".").pop();
      let r;
      if (ext === "pdf") r = await readPdf(await f.arrayBuffer());
      else if (ext === "htm" || ext === "html" || ext === "xhtml") r = readHtml(await f.text());
      else r = readText(await f.text());
      const numeric = r.lines.filter(l => (l.text.match(NUM) || []).length).length;
      if (!r.lines.length) throw new Error("no text found. If it's a scanned PDF, it's just a picture of text and can't be read.");
      loaded = { name: f.name, ...r };
      drop.querySelector("b").textContent = f.name;
      uplMsg.textContent = `Loaded ${r.pages} page${r.pages === 1 ? "" : "s"}, ${r.lines.length.toLocaleString()} lines (${numeric.toLocaleString()} with numbers). Hit Run.`;
    } catch (e) { uplMsg.textContent = "Couldn't read that file: " + e.message; uplMsg.className = "bad"; }
  }

  // a readable quote: if the sentence started on the line before (wrapped PDF text), start there; add the next line too
  function snippetAt(doc, li) {
    const l = doc.lines[li], prev = doc.lines[li - 1], nxt = doc.lines[li + 1];
    let t = l.text;
    if (/^[a-z$(0-9]/.test(t) && prev && prev.page === l.page) t = prev.text + " " + t;
    if (nxt && nxt.page === l.page && !/[.!?]$/.test(t)) t += " " + nxt.text;
    return t.length > 260 ? t.slice(0, 258) + "…" : t;
  }

  // find what you asked for
  function analyze(doc, words) {
    const asked = words.length ? words : DEFAULT_FIND;
    const hits = [], missing = [], used = new Set();
    asked.forEach((w, wi) => {
      const key = w.toLowerCase().trim(), terms = SYNONYMS[key] || [key];
      const matches = [];
      doc.lines.forEach((l, li) => {
        if (used.has(li)) return;
        const low = l.text.toLowerCase(), term = terms.find(t => low.includes(t));
        if (!term) return;
        let nums = (l.text.match(NUM) || []).filter(n => /\d{2,}|\d\.\d/.test(n) && !/^(19|20)\d\d$/.test(n.replace(/\D/g, "")));
        // a table row has its numbers at the end; if words keep going after the last number, it's a sentence
        const lastNum = nums.length ? l.text.lastIndexOf(nums[nums.length - 1]) + nums[nums.length - 1].length : 0;
        const isRow = nums.length && (l.text.slice(lastNum).match(/[a-z]/gi) || []).length < 3 && l.text.length < 140;
        if (!isRow) nums = [];
        const at = low.indexOf(term);
        const label = (nums.length ? l.text.slice(0, l.text.indexOf(nums[0])) : l.text).replace(/[$(\s.:]+$/, "").trim() || l.text.slice(at, at + term.length);
        // score: short labelled number rows (like a statement line) beat long sentences
        const score = (nums.length ? 10 : 0) + (low.startsWith(term) ? 5 : 0) - Math.min(8, l.text.length / 40);
        matches.push({ li, label, nums, score, starts: terms.some(t => label.toLowerCase().startsWith(t)), sentence: !nums.length });
      });
      matches.sort((a, b) => b.score - a.score);
      // best match, plus a second one only if that line also starts with what you asked for (so "revenue" skips "Cost of revenue")
      const take = matches.slice(0, 1).concat(words.length ? matches.slice(1).filter(m => m.starts).slice(0, 1) : []);
      if (!take.length) { missing.push(w); return; }
      take.forEach((m, j) => {
        used.add(m.li);
        const l = doc.lines[m.li];
        hits.push({ k: `q${wi}_${j}`, word: w, li: m.li, page: l.page, label: m.sentence ? w : m.label.slice(0, 70), line: l.text.slice(0, 220),
                    nums: m.sentence ? [] : m.nums.slice(0, 2),
                    // sentences often wrap onto the next line in PDFs, so take that too
                    snippet: m.sentence ? snippetAt(doc, m.li) : "" });
      });
    });
    hits.sort((a, b) => a.li - b.li);

    // observations: only math on numbers that are really in the document
    const val = s => { const neg = /\(/.test(s); const v = parseFloat(s.replace(/[^0-9.]/g, "")); return neg ? -v : v; };
    let observations = [];
    hits.forEach(h => {
      if (h.nums.length === 2 && !/%/.test(h.nums.join(""))) {
        const a = val(h.nums[0]), b = val(h.nums[1]);
        if (b) observations.push({ key: h.k, size: Math.abs((a - b) / b), text: `${h.label}: ${a >= b ? "+" : ""}${((a - b) / Math.abs(b) * 100).toFixed(1)}% vs the next column`,
                                   detail: `${h.nums[1]} → ${h.nums[0]} · p. ${h.page}` });
      }
    });
    observations = observations.sort((a, b) => b.size - a.size).slice(0, 3);   // only the biggest moves

    // the page the spider walks: matched lines plus a little real context around each
    const keep = new Set();
    hits.forEach(h => { for (let i = h.li - 3; i <= h.li + 2; i++) if (i >= 0 && i < doc.lines.length) keep.add(i); });
    const view = []; let prev = -2, prevPage = 0;
    [...keep].sort((a, b) => a - b).forEach(i => {
      const l = doc.lines[i];
      if (l.page !== prevPage) view.push({ type: "page", page: l.page });
      else if (i !== prev + 1) view.push({ type: "gap" });
      const h = hits.find(h => h.li === i);
      view.push(h ? { type: "hit", h } : { type: "ctx", text: l.text.slice(0, 160) });
      prev = i; prevPage = l.page;
    });
    return { kind: "doc", acc: "upload", ticker: "DOC", company: doc.name, form: "Document", date: new Date().toLocaleDateString(),
             pages: doc.pages, asked, words, hits, missing, observations, view };
  }

  // hook the UI up
  fileIn.onchange = () => fileIn.files[0] && loadFile(fileIn.files[0]);
  ["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => e.dataTransfer.files[0] && loadFile(e.dataTransfer.files[0]));
  $$(".qchip").forEach(c => c.onclick = () => { const v = findBox.value.trim(); if (!v.toLowerCase().split("\n").includes(c.dataset.w)) findBox.value = (v ? v + "\n" : "") + c.dataset.w; });
  document.getElementById("runBtn").onclick = () => {
    if (!loaded) { uplMsg.textContent = "Pick a document first."; uplMsg.className = "bad"; return; }
    const words = findBox.value.split("\n").map(s => s.trim()).filter(Boolean);
    const it = analyze(loaded, words);
    if (!it.hits.length) { uplMsg.textContent = `Didn't find ${words.length ? "any of those" : "any of the usual line items"} in ${loaded.name}. Try other words.`; uplMsg.className = "bad"; return; }
    uplMsg.textContent = `Found ${it.hits.length} match${it.hits.length === 1 ? "" : "es"}${it.missing.length ? `, couldn't find: ${it.missing.join(", ")}` : ""}. Watch the crawler ↓`; uplMsg.className = "ok";
    STAGE.splice(idx + 1, 0, it);
    showBlock("crawl");
    document.getElementById("stageWrap").style.display = "";
    document.getElementById("stageWrap").scrollIntoView({ behavior: "smooth" });
    if (!started) start(); else { mode = "done"; doneAt = -99; }
  };

  // controls
  document.getElementById("sbPause").onclick = e => { paused = !paused; e.target.textContent = paused ? "Play" : "Pause"; };
  $$(".sp").forEach(b => b.onclick = () => { speed = +b.dataset.s; $$(".sp").forEach(x => x.classList.toggle("on", x === b)); });
  $$(".sw").forEach(b => b.onclick = () => { C = COLORS[b.dataset.c]; $$(".sw").forEach(x => x.classList.toggle("on", x === b)); [document, popup && popup.document].forEach(d => { if (d) { d.documentElement.style.setProperty("--spider", C.leg); d.documentElement.style.setProperty("--spider-tip", C.tip); } }); });
  document.getElementById("sbSkip").onclick = () => { mode = "done"; doneAt = -99; };

  // ---------- pop the crawler out into its own window ----------
  let popup = null, popWatch = null;
  const stageEl = document.querySelector(".stage"), docWrap = document.querySelector(".doc-wrap");
  const popBtn = document.getElementById("sbPop"), popNote = document.getElementById("popNote");
  // rebuild the page for the new window size, keeping where the spider was and everything it already read
  function reflow() {
    if (!item || mode === "loading") return;
    const sc = scroll;
    buildDoc(item);
    targets.forEach(t => {
      if (!doneKeys.has(t.k)) return;
      t.done = true; t.now.classList.add("hit");
      if (t.bef) t.bef.classList.add("hit", "pink"); if (t.lab) t.lab.classList.add("hit"); if (t.mark) t.mark.classList.add("on");
    });
    scroll = Math.min(sc, maxScroll);
    body = { x: W * .5, y: H * .46 }; initLegs();
    (targets.heads || []).forEach(h => { if (h.p.y - scroll < body.y + 40) { h.done = true; h.el.classList.add("hit"); } });
    tethers = []; grab = null; if (mode === "grab") mode = "read";
  }
  function relayout() { loopGen++; last = 0; size(); lastW = W; reflow(); schedule(); }
  let repWent = false;   // did the paper report go into the window too (a Settings choice)
  async function popOut() {
    const w = await getWindow("live", "Live crawl");   // size, place, on-top: Settings (dashboard_settings.py)
    if (!w) { popBtn.textContent = "Allow pop-ups ⧉"; alertBlocked(); return; }
    repWent = !!SETTINGS.popReport;
    w.document.body.className = "popwin" + (repWent ? " withrep" : "");
    w.document.body.appendChild(w.document.adoptNode(docWrap));   // the same crawler, moved into the new window
    if (repWent) w.document.body.appendChild(w.document.adoptNode(rep));
    popup = w; POPWINS.add(w);
    stageEl.classList.add("popped"); popNote.hidden = false; popBtn.textContent = "Pop back in";
    if (repWent) stageEl.classList.add("rep-gone");
    w.addEventListener("resize", onResize);
    w.addEventListener("pagehide", popIn);
    popWatch = setInterval(() => { if (popup && popup.closed) popIn(); else if (popup) rememberPop("live", popup); }, 1000);
    relayout(); drawOpenList();
  }
  function popIn() {
    if (!popup) return;
    clearInterval(popWatch);
    const w = popup; popup = null; POPWINS.delete(w);
    rememberPop("live", w);
    stageEl.insertBefore(document.adoptNode(docWrap), stageEl.firstChild);
    if (repWent) { stageEl.appendChild(document.adoptNode(rep)); stageEl.classList.remove("rep-gone"); repWent = false; }
    stageEl.classList.remove("popped"); popNote.hidden = true; popBtn.textContent = "⧉";
    try { if (!w.closed) w.close(); } catch (e) {}
    relayout(); drawOpenList();
  }
  popBtn.onclick = () => popup ? popIn() : popOut();
  document.getElementById("popBack").onclick = popIn;
  addEventListener("beforeunload", () => { try { popup && popup.close(); } catch (e) {} });

  let started = false, lastW = 0;
  function onResize() { size(); if (Math.abs(W - lastW) > 2 && item) { lastW = W; reflow(); } }
  function start() {
    started = true; size(); next();
    lastW = W;   // phones fire resize when the address bar slides; only restart if the width really changed
    addEventListener("resize", onResize);
    schedule();
  }
__FINDINGS_JS__
  if (!STAGE.length) document.getElementById("stageWrap").style.display = "none";
  else start();
__SETTINGS_JS__
</script>
</body></html>"""
