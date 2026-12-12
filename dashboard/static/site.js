/* dashboard/static/site.js: the new site's pages (Stage 1 Step C, docs/quant-plan.md), drawn from real saved data.
   The data is one JSON object (#siteData, built by dashboard/site_data.py). The sections built in Python before the
   redesign stay in the page as .blk elements; the router shows the ones each page holds (ROUTES below).
   Nothing here is sample data: a number that isn't saved shows as missing, never made up. */
(() => {
const D = JSON.parse(document.getElementById("siteData").textContent);
const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const REDUCE = Web.REDUCE || !(window.SETTINGS || {}).motion;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const root = document.documentElement;
const PRIVATE = !D.public;
const coBy = Object.fromEntries(D.cos.map(c => [c.t, c]));
const ST = D.stats || null;   // private: licensed prices and the stats built on them
// the price and news providers' names come with the private copy's data only (the public copy never names them)
const PX = D.names?.px || "", NEWS2 = D.names?.news || "";
const size = (v, d = 1) => v == null ? "–" : (v * 100).toFixed(d) + "%";   // a size (volatility, a fall), no sign
const pct = (v, d = 1) => v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(d) + "%";
const dirc = v => v == null ? "" : v > 0 ? "up" : v < 0 ? "down" : "";
const missing = what => `<p class="note">${what}</p>`;
const privateOnly = what => `<p class="note"><span class="private">Private copy only</span> ${what}</p>`;
const daysAgo = n => { const d = new Date(); d.setDate(d.getDate() - n); return d.toISOString().slice(0, 10); };
const fmt = {
  usd: (v, d = 2) => "$" + v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }),
  signed: (v, d = 2, unit = "%") => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + unit,
  signedUsd: v => (v > 0 ? "+" : v < 0 ? "−" : "") + "$" + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 }),
  day: iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }),
};
const dirClass = v => v > 0 ? "up" : v < 0 ? "down" : "flat";

// ---- one small SVG line chart with an optional event lane and a hover readout ----
// opts: { dates, series: [{ name, values, cls, dash }], events, height, yRight, money, labelEnds }
function lineChart(host, opts) {
  const draw = () => {
    const W = Math.max(280, host.clientWidth), H = opts.height || 240, lane = opts.events ? 30 : 0;
    // with names at the line ends, the y labels move to the left so the two never collide
    const yRight = opts.yRight ?? !opts.labelEnds;
    const m = { t: 10, r: yRight ? 52 : (opts.labelEnds ? 70 : 12), b: 22 + lane, l: yRight ? 8 : 56 };
    opts = { ...opts, yRight };
    const n = opts.dates.length, all = opts.series.flatMap(s => s.values);
    let lo = Math.min(...all), hi = Math.max(...all); const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    const x = i => m.l + (W - m.l - m.r) * i / (n - 1), y = v => m.t + (H - m.t - m.b) * (1 - (v - lo) / (hi - lo));
    const NS = "http://www.w3.org/2000/svg", el = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); return e; };
    const svg = el("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
      "aria-label": opts.label || "Line chart" });
    // recessive grid and y labels
    for (let k = 0; k <= 3; k++) {
      const v = lo + (hi - lo) * (k + 0.5) / 4, yy = y(v);
      svg.append(el("line", { x1: m.l, x2: W - m.r, y1: yy, y2: yy, class: "grid" }));
      const t = el("text", { x: opts.yRight === false ? m.l - 6 : W - m.r + 6, y: yy + 4, class: "axis",
        "text-anchor": opts.yRight === false ? "end" : "start" });
      t.textContent = opts.money ? "$" + Math.round(v / 1000) + "k" : v.toFixed(0); svg.append(t);
    }
    // month ticks along the bottom
    let last = "";
    opts.dates.forEach((d, i) => { const mo = d.slice(0, 7); if (mo !== last && i > 3) {
      const every = n > 400 ? 6 : 2; if (+d.slice(5, 7) % every === 1 || every === 1) {
        const t = el("text", { x: x(i), y: H - m.b + 15, class: "axis", "text-anchor": "middle" });
        t.textContent = new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", year: n > 400 ? "2-digit" : undefined, timeZone: "UTC" });
        svg.append(t); } } last = mo; });
    // lines
    const ends = [];
    opts.series.forEach(s => {
      const dPath = s.values.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1)).join("");
      svg.append(el("path", { d: dPath, class: "series " + s.cls, ...(s.dash ? { "stroke-dasharray": s.dash } : {}) }));
      if (opts.labelEnds) { const t = el("text", { x: W - m.r + 8, y: y(s.values[n - 1]) + 4, class: "endlab" });
        t.textContent = s.name; svg.append(t); ends.push(t); }
    });
    // end names closer than 14px are pushed apart, so both stay readable
    ends.sort((a, b) => a.getAttribute("y") - b.getAttribute("y"));
    for (let k = 1; k < ends.length; k++) { const prev = +ends[k - 1].getAttribute("y"), cur = +ends[k].getAttribute("y");
      if (cur - prev < 14) ends[k].setAttribute("y", prev + 14); }
    // event lane: shape AND colour say what each mark is
    if (opts.events) {
      const ly = H - lane + 8;
      svg.append(el("line", { x1: m.l, x2: W - m.r, y1: ly - 12, y2: ly - 12, class: "grid" }));
      const seen = {};
      opts.events.forEach(e => {
        const k = seen[e.i] = (seen[e.i] || 0) + 1;   // two marks on one day sit side by side, not on top of each other
        const cx = x(e.i) + (k - 1) * 13, g = el("g", { class: "ev ev-" + e.kind });
        const shape = { buy: `M${cx} ${ly - 6}L${cx + 6} ${ly + 5}L${cx - 6} ${ly + 5}Z`,
          sell: `M${cx} ${ly + 6}L${cx + 6} ${ly - 5}L${cx - 6} ${ly - 5}Z`,
          filing: `M${cx - 5} ${ly - 5}h10v10h-10Z`, news: null, finding: `M${cx} ${ly - 7}L${cx + 7} ${ly}L${cx} ${ly + 7}L${cx - 7} ${ly}Z` }[e.kind];
        g.append(shape ? el("path", { d: shape }) : el("circle", { cx, cy: ly, r: 5 }));
        if (e.label) { const tt = el("title", {}); tt.textContent = e.label; g.append(tt); }
        svg.append(g);
      });
    }
    // hover: a crosshair and a readout in text colours
    const hair = el("line", { y1: m.t, y2: H - m.b, class: "hair", visibility: "hidden" }); svg.append(hair);
    const hit = el("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" }); svg.append(hit);
    host.replaceChildren(svg);
    const tip = document.createElement("div"); tip.className = "tip"; tip.hidden = true; host.append(tip);
    hit.addEventListener("mousemove", ev => {
      const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round((ev.clientX - r.left - m.l) / (W - m.l - m.r) * (n - 1))));
      hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i)); hair.setAttribute("visibility", "visible");
      const evs = (opts.events || []).filter(e => Math.abs(e.i - i) <= 1);
      tip.innerHTML = `<b>${fmt.day(opts.dates[i])}</b>` + opts.series.map(s =>
        `<div><span class="key ${s.cls}"></span>${s.name} <span class="num">${opts.money ? fmt.usd(s.values[i], 0) : s.values[i].toFixed(2)}</span></div>`).join("") +
        evs.map(e => `<div class="tip-ev">${e.label}</div>`).join("");
      tip.hidden = false; const tx = x(i) + 14; tip.style.left = (tx + 220 > W ? x(i) - 234 : tx) + "px"; tip.style.top = "8px";
    });
    hit.addEventListener("mouseleave", () => { hair.setAttribute("visibility", "hidden"); tip.hidden = true; });
  };
  draw(); new ResizeObserver(() => { clearTimeout(host._t); host._t = setTimeout(draw, 60); }).observe(host);
  addEventListener("resize", () => { if (host.clientWidth && host.clientWidth !== +host.dataset.w) { host.dataset.w = host.clientWidth; draw(); } });   // a screen just shown
}

const rets = v => v.slice(1).map((x, i) => x / v[i] - 1);
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;
const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
const corr = (a, b) => { const ma = mean(a), mb = mean(b); let n = 0, da = 0, db = 0;
  for (let i = 0; i < a.length; i++) { n += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; } return n / Math.sqrt(da * db); };
const spark = (vals, cls = "l", vals2, H = 64) => { const W = 300, all = vals.concat(vals2 || []), lo = Math.min(...all), hi = Math.max(...all);
  const path = v => v.map((y, i) => (i ? "L" : "M") + (i / (v.length - 1) * W).toFixed(1) + " " + (H - 3 - (y - lo) / (hi - lo || 1) * (H - 6)).toFixed(1)).join("");
  return `<svg class="mini" style="height:${H}px" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="${cls}" d="${path(vals)}" vector-effect="non-scaling-stroke"/>${vals2 ? `<path class="l2" d="${path(vals2)}" vector-effect="non-scaling-stroke"/>` : ""}</svg>`; };
const bars = (vals, signed, H = 64) => { const W = 300, m = Math.max(...vals.map(Math.abs)) || 1, bw = W / vals.length;
  return `<svg class="mini" style="height:${H}px" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><line class="base" x1="0" x2="${W}" y1="${signed ? H / 2 : H - .5}" y2="${signed ? H / 2 : H - .5}" vector-effect="non-scaling-stroke"/>` +
    vals.map((v, i) => { const h = Math.max(1, Math.abs(v) / m * (signed ? H / 2 - 3 : H - 4)), x = i * bw + bw * .12, y = signed ? (v >= 0 ? H / 2 - h : H / 2) : H - h;
      return `<rect class="${signed ? (v >= 0 ? "b-up" : "b-down") : "b"}" x="${x}" y="${y}" width="${bw * .76}" height="${h}"/>`; }).join("") + `</svg>`; };
// where today sits against its own past: the track is the 3-year range, the tick its normal, the dot today
const histBar = (lo, hi, normal, now, far) => { const x = v => 4 + (v - lo) / (hi - lo || 1) * 152;
  return `<svg class="hist" viewBox="0 0 160 14" aria-hidden="true"><line class="trk" x1="4" x2="156" y1="7" y2="7"/><line class="nrm" x1="${x(normal)}" x2="${x(normal)}" y1="2" y2="12"/><circle class="now ${far ? "far" : ""}" cx="${x(now)}" cy="7" r="4"/></svg>`; };
const strength = s => s ? `<span class="str" data-s="${s}"><i><b></b></i>${s}</span>` : `<span class="note">none</span>`;
// a headline that comes in word by word; with reduced motion (or ?still, for screenshots) it is simply there
const words = text => REDUCE ? text : `<span class="words">${text.split(" ").map((w, i) => `<span class="w" style="animation-delay:${i * 70}ms">${w}</span>`).join(" ")}</span>`;
const legal = (src, extra = "") => `<p class="src">${src}</p><p class="legal">${extra ? extra + " " : ""}Says what happened. Not investment advice.</p>`;
// a heat colour: teal for up, orange for down, stronger with size (the sign is always in the text too)
const heat = (v, max) => `background:color-mix(in srgb, var(${v >= 0 ? "--up" : "--down"}) ${Math.round(18 + 62 * Math.min(1, Math.abs(v) / max))}%, var(--bg))`;


// ===================== the web on a page =====================
const silkNow = tint => { const css = getComputedStyle(root); return root.dataset.mode === "light" ? css.getPropertyValue("--silk").trim() : (tint || css.getPropertyValue("--silk").trim()); };
function webScene(canvas, o) {
  return Web.spin(canvas, (c, W, H, t) => {
    const glow = +getComputedStyle(root).getPropertyValue("--glow"), small = W < 680, silk = silkNow(o.tint);
    if (o.vals && o.vals.length > 1) { c.globalAlpha = Math.min(1, t * 1.6); Web.line(c, o.vals, W * .04, W * .96, small ? H * .55 : H * .52, small ? H * .4 : H * .3, silk, glow); c.globalAlpha = 1; }
    Web.draw(c, { cx: W * o.corner[0], cy: H * o.corner[1], R: Math.min(W, H) * (small ? .5 : .42), spokes: 14, rings: 10, seed: o.seed, t,
      tint: root.dataset.mode === "light" ? null : o.tint, rot: .3, drops: o.drops || [] });
  });
}
// a real line for each hub's glow: SPY on the private copy, the count of findings by week on both
const weekly = (() => { const by = {}; D.findings.forEach(f => { const d = new Date(f.d + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - d.getUTCDay()); const k = d.toISOString().slice(0, 10); by[k] = (by[k] || 0) + 1; });
  const ks = Object.keys(by).sort().slice(-40); return ks.map(k => by[k]); })();
const spyLine = ST ? ST.spy.filter(v => v != null) : null;

// ===================== router =====================
const PAGES = {}, HUB_OF = {}, BLOCKS_OF = {};
function page(path, hub, fn, blocks) { PAGES[path] = fn; HUB_OF[path] = hub; BLOCKS_OF[path] = blocks || []; }
const ALIAS = { "": "home", bigPicture: "today", bigpicture: "today", findings: "library", tapeSec: "insiders", stageWrap: "crawler",
  readDoc: "reader", filingsSec: "filings", coverageSec: "coverage", compareSec: "compare", workspace: "company", ws: "company" };
const FILTERED = ["library", "insiders", "filings", "crawler", "companies"];   // pages where the sector filter applies
let current = null, lastCo = null;
function route() {
  const parts = decodeURIComponent(location.hash.slice(1)).split("/"); let path = ALIAS[parts[0]] ?? parts[0], arg = parts.slice(1);
  if (["lab", "sim", "data"].includes(path) && arg[0] && PAGES[path + "/" + arg[0]]) { path = path + "/" + arg[0]; arg = arg.slice(1); }
  if (!PAGES[path]) path = "home";
  if (path !== "company") lastCo = null;   // a tab switch on one company keeps the place on the page; anything else starts at the top
  if (current?.stop) current.stop();
  const out = PAGES[path](...arg) || {}; current = out;
  $("#app").innerHTML = out.html || "";
  const blocks = out.blocks || BLOCKS_OF[path];
  $$("#blocks > .blk").forEach(b => b.classList.toggle("cur", blocks.includes(b.dataset.blk)));
  // the blocks a page holds come in the page's own order
  blocks.forEach(k => { const b = $(`#blocks > .blk[data-blk="${k}"]`); if (b) $("#blocks").appendChild(b); });
  $("#secBar").hidden = !FILTERED.includes(path);
  $$("[data-nav]").forEach(a => a.setAttribute("aria-current", a.dataset.nav === HUB_OF[path] ? "page" : "false"));
  $("#pal").hidden = true;
  if (!out.keepScroll) scrollTo(0, 0);
  document.title = (out.title ? out.title + " · " : "") + document.title.replace(/^.* · /, "");
  out.after?.();
  dispatchEvent(new Event("resize"));   // charts in a section just shown measure their width again
}
const later = fn => requestAnimationFrame(() => requestAnimationFrame(fn));
const head = (crumb, title, lede, extra = "") => `<div class="page-head">${crumb ? `<p class="crumb">${crumb}</p>` : ""}<h1 class="display d1">${esc(title)}</h1>${lede ? `<p class="lede">${lede}</p>` : ""}${extra}</div>`;
const crumbOf = (hub, name) => `<a href="#${hub}">${hub[0].toUpperCase() + hub.slice(1)}</a> / ${name}`;

// ===================== hubs =====================
const HUBS = {
  markets: { title: "Markets", line: "The watchlist today, and everything around it.", tint: "226 230 238", corner: [.9, .92], seed: 5, vals: () => spyLine ? spyLine.slice(-160) : weekly,
    subs: [["Today", "#today", "New, pinned, where to look first", 20, 42], ["Dashboards", "#dashboards", "One figure per panel", 50, 44], ["Calendar", "#calendar", "Reports due, our checks", 79, 41],
      ["Companies", "#companies", `${D.cos.length} companies on one web`, 18, 64], ["Compare", "#compare", "Two companies side by side", 80, 66]] },
  research: { title: "Research", line: "What each check found, and what came after.", tint: "200 190 245", corner: [.08, .95], seed: 8, vals: () => weekly,
    subs: [["Daily note", "#notes", "Each check's new findings", 20, 42], ["Findings library", "#library", `All ${D.findings.length} findings`, 50, 44], ["Event study", "#study", "What followed each kind", 80, 41],
      ["Filing reader", "#reader", "Drop a filing, the spider reads it", 23, 66], ["Chart of the day", "#chart", "One chart, one sentence", 50, 76], ["Insider history", "#insiders", "Every saved buy and sale", 78, 66]] },
  data: { title: "Data", line: "Where every number comes from, and how much of it is saved.", tint: "245 215 160", corner: [.1, .1], seed: 11, vals: () => weekly,
    subs: [["Sources", "#sources", "Each source and its terms", 20, 42], ["Coverage", "#coverage", "What each source saved", 50, 44], ["Filings", "#filings", "Everything the crawler read", 80, 41],
      ...(PRIVATE ? [["Prices", "#data/prices", "Days saved per company", 50, 70]] : [])] },
  tools: { title: "Tools", line: "Calculators on the watchlist's own prices, and a strategy run with fake money.", tint: "170 205 245", corner: [.92, .1], seed: 13, vals: () => spyLine ? spyLine.slice(-200) : weekly,
    subs: [["Risk and correlation", "#lab/risk", "Which companies move together", 21, 40], ["Drawdown and volatility", "#lab/drawdown", "How far and how often it fell", 52, 46], ["Position size", "#lab/size", "How the paper strategy sizes", 81, 40],
      ["Paper account", "#sim/paper", "The rules-run simulated account", 19, 66], ["Replay", "#sim/replay", "The backtest, day by day", 48, 77], ["League", "#league", "Each rule against plain guesses", 78, 66]] },
};
function hubPage(key) {
  const h = HUBS[key];
  const html = `<section class="hub"><canvas id="hubCv" aria-hidden="true"></canvas>
    <div class="title"><h1 class="display d1">${h.title}</h1><p>${h.line}</p></div>
    ${h.subs.map(([n, href, d, x, y]) => `<a class="sub" href="${href}" style="left:${x}%;top:${y}%"><b>${n}</b><span>${esc(d)}</span></a>`).join("")}</section>
    <div class="hub-list"><ul class="rows">${h.subs.map(([n, href, d]) => `<li class="click" data-go="${href}"><span class="t">${n}</span><span class="note">${esc(d)}</span></li>`).join("")}</ul></div>`;
  let sp;
  return { title: h.title, html, stop: () => sp?.stop(), after: () => { sp = webScene($("#hubCv"), { ...h, vals: h.vals() }); } };
}
["markets", "research", "data", "tools"].forEach(k => page(k, k, () => hubPage(k)));
document.addEventListener("click", e => { const g = e.target.closest("[data-go]"); if (g && g.dataset.go.startsWith("#")) location.hash = g.dataset.go; });

// ===================== home =====================
const counts = { high: D.findings.filter(f => f.s === "high").length, all: D.findings.length };
const topCos = [...D.cos].sort((a, b) => (b.top === "high") - (a.top === "high") || b.n - a.n).slice(0, 6);
// ---- home: a scroll story, one full-screen scene per section. One web stays behind them all and changes shape
// as you scroll (where it sits, its size, its tilt and tint), so each section's scene has its own picture.
const fresh = D.checks?.[0];   // the newest check day (private copy only: the findings log)
const okSources = (D.sources || []).filter(x => x.status === "ok").length;
const SCENES = [
  { id: "start", kicker: `${D.cos.length} companies · SEC filings, insider trades, public data`,
    h: counts.all ? `${counts.all} things stand out` : `Watching ${D.cos.length} companies`,
    p: `${counts.high} of them high strength. Each one says what happened and how strong it is, never why or what to do.`,
    go: [["Today", "#today"], ["Every finding", "#library"]],
    web: { cx: .72, cy: .58, R: .46, rot: .2, tilt: 1, tint: "226 230 238", drops: 0, line: 1, agents: 0 } },
  { id: "markets", kicker: "Markets", h: "Every company on one web",
    p: `${D.cos.length} companies in ${D.sectors.length} sectors. ${D.cos.filter(c => c.top === "high").length} have a high finding; ${D.cos.filter(c => c.due && c.due >= daysAgo(0) && c.due <= daysAgo(-14)).length} are expected to file a report in the next two weeks.`,
    go: [["Companies", "#companies"], ["Calendar", "#calendar"], ["Dashboards", "#dashboards"]],
    web: { cx: .3, cy: .52, R: .4, rot: .9, tilt: 1, tint: "226 230 238", drops: 1, line: 0, agents: 0 } },
  { id: "research", kicker: "Research", h: "What each check found",
    p: fresh ? `The last check, on ${fmt.day(fresh.day)}, saw ${fresh.new.length} finding${fresh.new.length === 1 ? "" : "s"} for the first time. The event study measures what usually came after each kind.`
             : "Every finding in one library, and an event study of what usually came after each kind.",
    go: [["Daily note", "#notes"], ["Findings library", "#library"], ["Event study", "#study"]],
    web: { cx: .72, cy: .6, R: .42, rot: 1.6, tilt: .55, tint: "200 190 245", drops: 0, line: 1, agents: 0 } },
  { id: "data", kicker: "Data", h: "Every source, one web",
    p: `${(D.sources || []).length} sources: the SEC's filings and data sets, news, energy and more. ${okSources} answered on the last fetch. Official APIs and public files only.`,
    go: [["Sources", "#data"], ["Coverage", "#coverage"], ["Filings", "#filings"]],
    web: { cx: .3, cy: .68, R: .34, rot: 2.2, tilt: .38, tint: "170 205 245", drops: 0, line: 0, agents: 1 } },
  { id: "tools", kicker: "Tools", h: "A lab for the watchlist",
    p: PRIVATE ? "Risk and correlation, drawdown, two companies from 100, and simulated paper trading with written rules and fake money."
               : "Risk and correlation, drawdowns and comparisons, on your own copy (the prices are licensed).",
    go: [["Risk and correlation", "#lab/risk"], ["Compare from 100", "#lab/compare"]],
    web: { cx: .74, cy: .42, R: .4, rot: 2.9, tilt: .8, tint: "240 200 140", drops: 0, line: 1, agents: 0 } },
  { id: "crawler", kicker: "Crawler", h: "Watch it read",
    p: "A spider walks down a real filing and marks each line it uses, then checks every number against the SEC's own data.",
    go: [["The crawler", "#crawler"], ["Read your own filing", "#reader"]],
    web: { cx: .28, cy: .5, R: .44, rot: 3.6, tilt: 1, tint: "226 230 238", drops: 0, line: 0, agents: 0 } },
];
const lerp = (a, b, f) => a + (b - a) * f;
const mixTint = (a, b, f) => { const x = a.split(" ").map(Number), y = b.split(" ").map(Number); return x.map((v, k) => Math.round(lerp(v, y[k], f))).join(" "); };
page("home", "home", () => {
  const html = `<canvas id="storyWeb" aria-hidden="true"></canvas>
  <nav class="ladder" aria-label="Scenes">${SCENES.map((x, i) => `<a href="#home" data-scene="${i}" aria-label="${x.kicker && i ? x.kicker : "Start"}"></a>`).join("")}</nav>
  ${SCENES.map((x, i) => `<section class="scene" data-i="${i}"><div class="wrap" style="width:100%"><div class="copy${i % 2 ? " right" : ""}">
    ${i ? `<div class="kicker">${x.kicker}</div>` : `<div class="kicker">${x.kicker}</div>`}<h${i ? 2 : 1} class="display ${i ? "d1" : "d0"}">${i ? esc(x.h) : words(esc(x.h))}</h${i ? 2 : 1}>
    <p class="lede">${esc(x.p)}</p><div class="acts">${x.go.map(([l, h]) => `<a class="act" href="${h}">${l}</a>`).join("")}</div></div></div></section>`).join("")}
  <section class="closing"><div><h2 class="display d1">Says what happened.<br>Never what to do.</h2>
    <div class="acts" style="justify-content:center"><a class="act" href="#method">Methodology</a><a class="act" href="#sources">Sources</a></div></div></section>`;
  // the companies as drops (amber: a high finding), the sources as "agents" hanging over the web, a real line
  const secs = D.sectors.filter(x => D.cos.some(c => c.sector === x));
  const drops = []; secs.forEach((x, i) => D.cos.filter(c => c.sector === x).forEach((c, j, all) =>
    drops.push({ spoke: Math.round(i * 16 / secs.length), at: .3 + .62 * (j + 1) / (all.length + 1), colour: c.top === "high" ? "#f0b45a" : "#8d9396", r: 3.4 })));
  const agents = (D.sources || []).slice(0, 10);
  const vals = spyLine ? spyLine.slice(-250) : weekly;
  let raf = 0, alive = true, spun = Web.REDUCE ? 1 : 0, t0 = null;
  const paint = now => {
    raf = 0; if (!alive) return; const cv = $("#storyWeb"); if (!cv) return;
    if (spun < 1 && now) { t0 ??= now; spun = Math.min(1, (now - t0) / 2200); if (spun < 1) raf = requestAnimationFrame(paint); }
    const { c, W, H } = Web.fit(cv);
    // which scene the middle of the screen is in, and how far it is toward the next one
    const els = $$(".scene"), mid = scrollY + innerHeight / 2; let i = 0, f = 0;
    els.forEach((el, k) => { if (el.offsetTop <= mid) i = k; });
    const a = els[i], next = els[i + 1];
    if (next) f = Math.max(0, Math.min(1, (mid - a.offsetTop - a.offsetHeight * .5) / (a.offsetHeight * .6)));
    const A = SCENES[i].web, B = (SCENES[i + 1] || SCENES[i]).web, m = k => lerp(A[k], B[k], f);
    const light = root.dataset.mode === "light", tint = light ? null : mixTint(A.tint, B.tint, f);
    const glow = +getComputedStyle(root).getPropertyValue("--glow"), silk = silkNow(tint);
    const o = { cx: W * m("cx"), cy: H * m("cy"), R: Math.min(W, H) * m("R"), rot: m("rot"), tilt: m("tilt"), spokes: 16, rings: 11, seed: 11, tint, t: spun };
    if (W < 680) { o.cx = W * .5; o.cy = H * .28; o.R = W * .44; }   // a phone: the web above the words
    const lineA = m("line"), dropsA = m("drops"), agentsA = m("agents");
    if (lineA > .02) { c.globalAlpha = lineA * Math.min(1, spun * 1.6); Web.line(c, vals, o.cx - o.R * 1.7, o.cx + o.R * 1.7, o.cy, o.R * .9, silk, glow); c.globalAlpha = 1; }
    Web.draw(c, { ...o, drops: dropsA > .05 ? drops : null, alpha: 1 });
    if (dropsA > .05 && dropsA < .95) { /* the drops come in with the Markets scene */ }
    if (agentsA > .02) agents.forEach((ag, k) => {
      // each source hangs over the web on three threads, a small glowing body with a ring; gray when it failed
      const ax = o.cx + (k - (agents.length - 1) / 2) * o.R * .34, ay = o.cy - o.R * (.9 + (k % 3) * .17);
      const col = ag.status === "ok" ? (light ? "40 44 50" : "210 220 240") : "240 180 90";
      c.globalAlpha = agentsA; c.strokeStyle = `rgb(${col} / .3)`; c.lineWidth = 1;
      for (let q = 0; q < 3; q++) { const ang = -Math.PI / 2 + o.rot + ((k * 2 + q * 5) % 16) * Math.PI / 8, fr = .3 + q * .22;
        c.beginPath(); c.moveTo(ax, ay); c.lineTo(o.cx + Math.cos(ang) * o.R * fr, o.cy + Math.sin(ang) * o.R * fr * o.tilt); c.stroke(); }
      c.shadowColor = `rgb(${col})`; c.shadowBlur = glow * 1.6; c.fillStyle = `rgb(${col})`; c.beginPath(); c.arc(ax, ay, 3.5, 0, 7); c.fill(); c.shadowBlur = 0;
      c.strokeStyle = `rgb(${col} / .6)`; c.beginPath(); c.ellipse(ax, ay, 11, 4, -.3, 0, 7); c.stroke();
      if (W >= 680) { c.font = "12px " + getComputedStyle(root).getPropertyValue("--font"); c.fillStyle = `rgb(${col} / .8)`; c.textAlign = "center"; c.fillText(ag.name.replace(/^SEC /, ""), ax, ay - 14); }
      c.globalAlpha = 1; });
    const cur = f > .5 && next ? i + 1 : i;
    $$(".ladder a").forEach((l, k) => l.setAttribute("aria-current", k === cur));
  };
  const onScroll = () => { if (!raf) raf = requestAnimationFrame(paint); };
  const mo = new MutationObserver(onScroll);
  return { title: "", html, stop: () => { alive = false; removeEventListener("scroll", onScroll); removeEventListener("resize", onScroll); mo.disconnect(); },
    after: () => {
      addEventListener("scroll", onScroll, { passive: true }); addEventListener("resize", onScroll);
      mo.observe(root, { attributes: true, attributeFilter: ["data-mode"] });
      requestAnimationFrame(paint);
      const sy = +new URLSearchParams(location.search).get("scroll"); if (sy) later(() => scrollTo(0, sy * innerHeight));   // ?scroll=2: open at the third scene (screenshots)
      $$(".ladder a").forEach(l => l.addEventListener("click", e => { e.preventDefault(); $$(".scene")[+l.dataset.scene].scrollIntoView({ behavior: REDUCE ? "auto" : "smooth" }); }));
    } };
});

// ===================== Markets =====================
page("today", "markets", () => ({ title: "Today", html: head(crumbOf("markets", "Today"), "Today",
  "New since you last looked, your pinned companies, where to look first, recent checks and the newest high findings.") }), ["big"]);

function panel(title, fig, sub, sentence, chart, src) {
  return `<div class="pnl dash-p"><h3>${title}</h3><div class="fig">${fig}${sub ? ` <small>${sub}</small>` : ""}</div><p>${sentence}</p>${chart || ""}<p class="src">${src}</p></div>`;
}
page("dashboards", "markets", () => {
  const wk = D.findings.filter(f => f.d >= daysAgo(7)).length, prev = D.findings.filter(f => f.d >= daysAgo(14) && f.d < daysAgo(7)).length;
  const buys = D.cos.reduce((s, c) => s + c.buys, 0), sales = D.cos.reduce((s, c) => s + c.sales, 0);
  const due = D.cos.filter(c => c.due && c.due >= daysAgo(0) && c.due <= daysAgo(-14));
  const kinds = {}; D.findings.forEach(f => kinds[f.kind] = (kinds[f.kind] || 0) + 1);
  const ks = Object.entries(kinds).sort((a, b) => b[1] - a[1]);
  const storiesWk = Object.values(D.stories).flat().filter(s => s.first.slice(0, 10) >= daysAgo(7)).length;
  const ps = [
    panel("Findings this week", wk, (wk - prev >= 0 ? "+" : "−") + Math.abs(wk - prev), `${wk} findings dated in the last 7 days, against ${prev} the 7 days before.`, bars(weekly.slice(-20), false), "Findings, by the date of the event."),
    panel("High strength", counts.high, `of ${counts.all}`, "Findings the rules rate high. Each one names the rule and the numbers that set it.", "", "Findings."),
    panel("Insider trades, 12 months", `${buys} <small class="up">buys</small> · ${sales} <small class="down">sales</small>`, "", "Open-market Form 4 lines saved across the watchlist. Saved Form 4s are capped per company, so not a complete history.", bars([buys, sales], false, 40), "SEC Form 4."),
    panel("Reports due in 14 days", due.length, "", due.length ? due.slice(0, 6).map(c => c.t).join(", ") + (due.length > 6 ? " …" : "") : "No 10-Q or 10-K is expected in the next two weeks.", "", "Estimated from each company's last report and its filer category."),
    panel("Kinds of finding", ks.length, "", ks.slice(0, 4).map(([k, n]) => `${esc(k)} ${n}`).join(" · "), bars(ks.map(k => k[1]), false, 40), "Findings, grouped by the source they read."),
    panel("News stories this week", storiesWk, "", "Headlines about watched companies, copies of one story counted once. Titles and links only.", "", "GDELT" + (NEWS2 ? ` and ${NEWS2} (private)` : "") + "."),
  ];
  if (ST) {
    const spy = ST.spy.filter(v => v != null), r1 = spy.length > 1 ? spy[spy.length - 1] / spy[0] - 1 : null;
    ps.push(panel("SPY, 1 year", pct(r1), "", "The benchmark every return here is measured against.", spark(spy), `${PX} daily closes (private copy only).`));
  }
  if (D.paper?.backtest?.summary?.days > 1) { const s = D.paper.backtest.summary;
    ps.push(panel('Paper backtest <span class="sim bt">Simulated, past data</span>', pct(s.return), `SPY ${pct(s.spy_return)}`, `${s.opened} simulated positions over ${s.first} to ${s.last}, by written rules.`, spark(D.paper.backtest.equity.map(e => e.equity)), "data/paper/backtest (private copy only).")); }
  if (D.study?.development) { const ok = Object.values(D.study.development).filter(w => w[5] && !w[5].too_small).length;
    ps.push(panel("Event study", ok, `of ${Object.keys(D.study.development).length} kinds`, "Kinds of finding with 30+ events in the development years (5-day window).", "", "research/event_study.py (private copy only).")); }
  return { title: "Dashboards", html: `<div class="page-head center"><p class="crumb">${crumbOf("markets", "Dashboards")}</p><h1 class="display d1">Dashboards</h1><p class="lede">${ps.length} panels. Each one shows one figure, says what happened, and names its source.</p></div>
    <div class="wall-stage"><div class="wall">${ps.slice(0, 9).join("")}</div></div><p class="note center">Hover the wall to straighten it.</p>
    <div class="section-head"><h2 class="display d2">All dashboards</h2></div><div class="grid3">${ps.join("")}</div>` };
});

// ---- Calendar: every expected report as an event; a live countdown to the next one, a strip of the coming weeks
page("calendar", "markets", (wk) => {
  const today = daysAgo(0), until = daysAgo(-56);
  const items = D.cos.filter(c => c.due && c.due >= today && c.due <= until).map(c => ({ d: c.due, t: c.t, form: c.dueForm, sector: c.sector, period: c.duePeriod })).sort((a, b) => a.d.localeCompare(b.d) || a.t.localeCompare(b.t));
  const monday = d => { const x = new Date(d + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() - ((x.getUTCDay() + 6) % 7)); return x.toISOString().slice(0, 10); };
  const weeks = []; for (let k = 0; k < 8; k++) { const x = new Date(monday(today) + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + 7 * k); weeks.push(x.toISOString().slice(0, 10)); }
  let week = weeks.includes(wk) ? wk : (items.length ? monday(items[0].d) : weeks[0]), form = "all";
  const next = items[0];
  const list = () => { const end = new Date(week + "T12:00:00Z"); end.setUTCDate(end.getUTCDate() + 6); const e = end.toISOString().slice(0, 10);
    const xs = items.filter(i => i.d >= week && i.d <= e && (form === "all" || i.form === form));
    return xs.map(i => `<li class="click" data-go="#company/${i.t}/ahead"><span class="d when">${fmt.day(i.d)}</span><div><span class="t"><b>${i.t}</b> ${esc(coBy[i.t]?.name || i.t)}: ${i.form} expected</span><span class="note"> for the period ending ${i.period ? fmt.day(i.period) : "?"}</span></div><span class="note">${esc(i.sector)}</span></li>`).join("")
      || `<li><span></span><span class="note">No ${form === "all" ? "report" : form} is expected that week.</span></li>`; };
  const html = `<div class="page-head center"><p class="crumb">${crumbOf("markets", "Calendar")}</p><h1 class="display d1">Calendar</h1>
      <p class="lede">The reports the watched companies are expected to file in the next eight weeks. Each date is the SEC's deadline worked out from the company's last report and filer category: a company can file earlier, and none of these dates were announced by the companies.</p>
      ${next ? `<p class="cap" style="margin-top:var(--s6)">Next deadline</p><div class="count" id="countdown">–</div>
      <h2 class="next-ev">${esc(coBy[next.t]?.name || next.t)}, ${next.form}</h2><p class="note">${fmt.day(next.d)}, by the end of the day. ${items.filter(i => i.d === next.d).length > 1 ? `${items.filter(i => i.d === next.d).length} companies share that deadline.` : ""}</p>` : ""}</div>
    ${items.length ? `<div class="week" id="week">${weeks.map(w => { const e = new Date(w + "T12:00:00Z"); e.setUTCDate(e.getUTCDate() + 6); const n = items.filter(i => i.d >= w && i.d <= e.toISOString().slice(0, 10)).length;
        return `<button type="button" data-w="${w}" aria-pressed="${w === week}">Week of<b>${fmt.day(w)}</b><span class="note">${n} expected</span></button>`; }).join("")}</div>
    <div class="filters" id="calF" style="margin:var(--s5) 0 var(--s4)">${[["all", "Every report"], ["10-Q", "10-Q"], ["10-K", "10-K"]].map(([k, l]) => `<button type="button" data-k="${k}" aria-pressed="${k === form}">${l}</button>`).join("")}</div>
    <ul class="rows cal" id="calList">${list()}</ul>` : missing("No report deadlines fall in the next eight weeks for the saved companies.")}` +
    legal("SEC filing deadlines: 40 days after the quarter for a 10-Q and 60 days after the year for a 10-K (large accelerated filers), longer for smaller filers. Fed, FINRA and EIA dates are left out: their schedules aren't fetched, so they aren't guessed.");
  let timer;
  return { title: "Calendar", html, stop: () => clearInterval(timer), after: () => {
    if (next) { const end = new Date(next.d + "T23:59:59-05:00");
      const tick = () => { let left = Math.max(0, Math.floor((end - Date.now()) / 1000)); const d = Math.floor(left / 86400), h = Math.floor(left % 86400 / 3600), m = Math.floor(left % 3600 / 60), sec = left % 60;
        const el = $("#countdown"); if (el) el.textContent = `${d}d ${String(h).padStart(2, "0")}h ${String(m).padStart(2, "0")}m ${String(sec).padStart(2, "0")}s`; };
      tick(); if (!Web.STILL) timer = setInterval(tick, 1000); }
    $("#week")?.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; week = b.dataset.w; $$("#week button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#calList").innerHTML = list(); });
    $("#calF")?.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; form = b.dataset.k; $$("#calF button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#calList").innerHTML = list(); });
  } };
});
// ---- Companies: the watchlist web, then a sortable table ----
let coSort = { k: "n", dir: -1 }, coSec = "All", coQ = "";
function coTable() {
  const rows = D.cos.filter(c => (coSec === "All" || c.sector === coSec) && (!coQ || (c.t + " " + c.name).toLowerCase().includes(coQ))).sort((a, b) => { const k = coSort.k, x = a[k] ?? -Infinity, y = b[k] ?? -Infinity; return (x > y ? 1 : x < y ? -1 : 0) * coSort.dir || a.t.localeCompare(b.t); });
  const r1 = t => ST?.co[t]?.return_1y;
  const th = (k, label, n) => `<th data-sort="${k}" class="${n ? "n" : ""}" aria-sort="${coSort.k === k ? (coSort.dir > 0 ? "ascending" : "descending") : "none"}">${label}</th>`;
  return `<p class="note">Showing ${rows.length} of ${D.cos.length} companies</p><table class="co-table"><thead><tr><th></th>${th("t", "Company")}${th("sector", "Sector")}${th("n", "Findings", 1)}${th("buys", "Insider buys", 1)}${th("sales", "Sales", 1)}${th("due", "Next report")}${ST ? th("r1", "1 year", 1) : ""}</tr></thead><tbody>` +
    rows.map((c, i) => `<tr class="click" data-go="#company/${c.t}"><td class="idx">${i + 1}</td><td><span class="tk">${c.t}</span> ${esc(c.name)}</td><td>${esc(c.sector)}</td><td class="n">${c.n} ${c.top ? strength(c.top) : ""}</td><td class="n up">${c.buys}</td><td class="n down">${c.sales}</td><td>${c.due ? fmt.day(c.due) + " " + (c.dueForm || "") : "unknown"}</td>${ST ? `<td class="n ${dirc(r1(c.t))}">${pct(r1(c.t))}</td>` : ""}</tr>`).join("") + "</tbody></table>";
}
page("companies", "markets", () => {
  D.cos.forEach(c => c.r1 = ST?.co[c.t]?.return_1y ?? null);
  const html = head(crumbOf("markets", "Companies"), "Companies", `The ${D.cos.length} watched companies on one web: each spoke a sector, each drop a company, amber when it has a high finding.`) +
    `<section class="hub co-web"><canvas id="coCv" aria-label="The watchlist as a web: one spoke per sector"></canvas><div class="tip web-tip" id="webLabels" hidden></div></section>
     <div class="section-head"><h2 class="display d2">Every company</h2><span class="note">Click a heading to sort. Insider lines are the last 12 months of saved Form 4s.</span></div>
     <div class="searchbox"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg><input id="coSearch" placeholder="Search by ticker or name" aria-label="Search companies" value="${esc(coQ)}"></div>
     <div class="filters" id="secF">${["All", ...D.sectors.filter(x => D.cos.some(c => c.sector === x))].map(x => `<button type="button" aria-pressed="${x === coSec}" data-s="${esc(x)}">${x === "All" ? "All sectors" : esc(x)}<b>${x === "All" ? D.cos.length : D.cos.filter(c => c.sector === x).length}</b></button>`).join("")}</div>
     <div id="coTable">${coTable()}</div>
     <div class="section-head"><h2 class="display d2">As cards</h2><span class="note">Click a card to filter the filings by it.</span></div>`;
  let sp;
  return { title: "Companies", html, stop: () => sp?.stop(), after: () => {
    $("#coTable").addEventListener("click", e => { const th = e.target.closest("th[data-sort]"); if (!th) return; e.stopPropagation();
      coSort = { k: th.dataset.sort, dir: coSort.k === th.dataset.sort ? -coSort.dir : -1 }; $("#coTable").innerHTML = coTable(); });
    $("#coSearch").addEventListener("input", e => { coQ = e.target.value.trim().toLowerCase(); $("#coTable").innerHTML = coTable(); });
    $("#secF").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; coSec = b.dataset.s; $$("#secF button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#coTable").innerHTML = coTable(); });
    const secs = D.sectors.filter(s => D.cos.some(c => c.sector === s));
    const spokes = Math.max(secs.length, 3), drops = [];
    secs.forEach((s, i) => D.cos.filter(c => c.sector === s).forEach((c, j, all) => drops.push({ spoke: i, at: .3 + .65 * (j + 1) / (all.length + 1), colour: c.top === "high" ? "#f0b45a" : c.n ? "#a3a8aa" : "#555b60", t: c.t })));
    let hits = [];
    sp = Web.spin($("#coCv"), (c, W, H, t) => {
      const res = Web.draw(c, { cx: W / 2, cy: H / 2, R: Math.min(W, H) * .4, spokes, rings: 9, seed: 21, t, tint: root.dataset.mode === "light" ? null : "226 230 238", rot: 0, drops, labels: secs });
      hits = res.hits;
    });
    const cv = $("#coCv"), lab = $("#webLabels");
    const near = ev => { const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
      return hits.map(h => ({ h, d: Math.hypot(h.x - x, h.y - y) })).filter(o => o.d < 10).sort((a, b) => a.d - b.d)[0]?.h; };
    cv.addEventListener("mousemove", ev => { const h = near(ev); cv.style.cursor = h ? "pointer" : "";
      if (!h) { lab.hidden = true; return; } const c = coBy[h.dp.t];
      lab.hidden = false; lab.style.left = h.x + 12 + "px"; lab.style.top = h.y - 10 + "px";
      lab.innerHTML = `<b>${c.t}</b> ${esc(c.name)}<br><span class="note">${c.n} finding${c.n === 1 ? "" : "s"}${c.top ? ", strongest " + c.top : ""}</span>`; });
    cv.addEventListener("mouseleave", () => lab.hidden = true);
    cv.addEventListener("click", ev => { const h = near(ev); if (h) location.hash = "#company/" + h.dp.t; });
  } };
}, ["companies"]);

// ---- one company: header, then tabs. Overview holds the Workspace (chart, findings rail, panels) ----
const TABS = [["overview", "Overview"], ["income", "Income"], ["balance", "Balance and cash"], ["peers", "Against its peers"], ["risk", "Price and risk"],
  ["findings", "Findings"], ["news", "News"], ["ahead", "Ahead"], ["memo", "Memo"]];

// ---- the quarterly numbers (SEC XBRL): one bar per quarter; a quarter worked out as the year minus nine months is
// drawn hollow and footnoted, a loss in the "down" colour with its sign. Values in billions or millions.
const QS = t => D.q?.[t]?.s || {};
const big = v => v == null ? "–" : (v < 0 ? "−" : "") + "$" + (Math.abs(v) >= 1e9 ? (Math.abs(v) / 1e9).toFixed(Math.abs(v) >= 1e11 ? 0 : 1) + "B" : (Math.abs(v) / 1e6).toFixed(0) + "M");
const qLabel = e => { const d = new Date(e + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", timeZone: "UTC" }) + " ’" + String(d.getUTCFullYear()).slice(2); };
function qBars(pts, title, note = "") {
  if (!pts || pts.length < 2) return `<div class="block"><h3>${title}</h3>${missing("Not in the company's XBRL data.")}</div>`;
  const W = 560, H = 170, m = { t: 18, b: 26, l: 4, r: 4 }, vals = pts.map(p => p[1]), hi = Math.max(0, ...vals), lo = Math.min(0, ...vals);
  const y = v => m.t + (H - m.t - m.b) * (hi - v) / ((hi - lo) || 1), bw = (W - m.l - m.r) / pts.length;
  const bars = pts.map((p, i) => { const x = m.l + i * bw + bw * .18, w = bw * .64, y0 = y(0), y1 = y(p[1]), last = i === pts.length - 1;
    const cls = p[1] < 0 ? "neg" : last ? "last" : "";
    return `<rect class="qb ${cls} ${p[2] ? "der" : ""}" x="${x.toFixed(1)}" y="${Math.min(y0, y1).toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, Math.abs(y1 - y0)).toFixed(1)}"><title>${qLabel(p[0])}: ${big(p[1])}${p[2] ? " (year minus nine months)" : ""}</title></rect>` +
      (i % 2 === pts.length % 2 || last ? `<text class="axis" x="${(x + w / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle">${qLabel(p[0])}</text>` : "") +
      (last ? `<text class="vlab" x="${(x + w / 2).toFixed(1)}" y="${(Math.min(y0, y1) - 5).toFixed(1)}" text-anchor="middle">${big(p[1])}</text>` : ""); }).join("");
  return `<div class="block"><h3>${title}</h3><svg class="qchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)} by quarter"><line class="zero" x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/>${bars}</svg>${note ? `<p class="note">${note}</p>` : ""}</div>`;
}
// trailing twelve months: the last four quarters added up (flows only), and the four before them
const ttm = (pts, back = 0) => { if (!pts || pts.length < 4 + back) return null; const xs = pts.slice(pts.length - 4 - back, pts.length - back); return xs.reduce((a, p) => a + p[1], 0); };
const lastV = pts => pts?.length ? pts[pts.length - 1][1] : null;
const ratio = (a, b) => a == null || !b ? null : a / b;
const derivedNote = t => Object.values(QS(t)).some(ps => ps.some(p => p[2])) ? "Hollow bars: the quarter worked out as the full year minus the first nine months." : "";
const xbrlSrc = t => legal(`SEC XBRL company facts, as filed${D.q?.[t]?.filed ? `; newest report filed ${D.q[t].filed}` : ""}. ${D.q?.[t]?.link ? `<a href="${esc(D.q[t].link)}" target="_blank" rel="noopener">The filing ↗</a>` : ""}`);
function kf(rows) { return `<div class="kf">${rows.map(([l, v]) => `<div><span>${l}</span>${v}</div>`).join("")}</div>`; }
function incomeTab(t) {
  const q = QS(t), rev = q["Revenue"];
  if (!rev) return missing("The SEC's XBRL data has no quarterly revenue for this company (banks and some others report it under other names).");
  const r4 = ttm(rev), r4b = ttm(rev, 4), gp = ttm(q["Gross profit"]), op = ttm(q["Operating income"]), ni = ttm(q["Net income"]);
  const left = qBars(rev, "Revenue", derivedNote(t)) + qBars(q["Operating income"], "Operating income") + qBars(q["Net income"], "Net income");
  const right = `<h3>Key figures</h3>` + kf([["Revenue, last 4 quarters", big(r4)], ["A year earlier", big(r4b)], ["Change", pct(ratio(r4, r4b) == null ? null : r4 / r4b - 1)],
    ["Gross margin", size(ratio(gp, r4))], ["Operating margin", r4 && op != null ? pct(op / r4) : "–"], ["Net margin", r4 && ni != null ? pct(ni / r4) : "–"]]) +
    `<p class="note">Margins over the last four quarters added up. A dash means the company doesn't report that line in a form the SEC's data can read.</p>`;
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + xbrlSrc(t);
}
function balanceTab(t) {
  const q = QS(t);
  if (!Object.keys(q).length) return missing("No quarterly numbers saved for this company yet.");
  const ocf = q["Operating cash flow"], cap = q["Capital spending"];
  const fcf = ocf && cap ? ocf.map(p => { const c = cap.find(x => x[0] === p[0]); return c ? [p[0], p[1] - Math.abs(c[1]), p[2] || c[2]] : null; }).filter(Boolean) : null;
  const cash = lastV(q["Cash"]), debt = lastV(q["Long-term debt"]), sh = q["Diluted shares"], shNow = lastV(sh), shYear = sh?.length > 4 ? sh[sh.length - 5][1] : null;
  const left = qBars(q["Cash"], "Cash", derivedNote(t)) + qBars(q["Long-term debt"], "Long-term debt") + qBars(fcf, "Free cash flow (operating cash flow minus capital spending)") + qBars(q["Operating cash flow"], "Operating cash flow");
  const right = `<h3>Key figures</h3>` + kf([["Cash, latest", big(cash)], ["Long-term debt, latest", big(debt)], ["Cash minus debt", cash != null && debt != null ? big(cash - debt) : "–"],
    ["Free cash flow, last 4 quarters", big(ttm(fcf))], ["Diluted shares, latest", shNow ? (shNow / 1e6).toFixed(0) + "M" : "–"], ["Shares vs a year earlier", shNow && shYear ? pct(shNow / shYear - 1) : "–"],
    ["Receivables, latest", big(lastV(q["Receivables"]))], ["Inventory, latest", big(lastV(q["Inventory"]))]]);
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + xbrlSrc(t);
}
// ---- against its peers: a row of dots per measure, one per company, this one filled, the middle a dashed tick
const SECT_MEASURES = [
  ["Revenue growth, last 4 quarters vs the 4 before", q => { const a = ttm(q["Revenue"]), b = ttm(q["Revenue"], 4); return a != null && b ? (a / b - 1) * 100 : null; }],
  ["Gross margin", q => { const r = ttm(q["Revenue"]), g = ttm(q["Gross profit"]); return r && g != null ? g / r * 100 : null; }],
  ["Operating margin", q => { const r = ttm(q["Revenue"]), o = ttm(q["Operating income"]); return r && o != null ? o / r * 100 : null; }],
  ["Net margin", q => { const r = ttm(q["Revenue"]), n = ttm(q["Net income"]); return r && n != null ? n / r * 100 : null; }],
  ["Free cash flow margin", q => { const r = ttm(q["Revenue"]), o = ttm(q["Operating cash flow"]), c = ttm(q["Capital spending"]); return r && o != null && c != null ? (o - Math.abs(c)) / r * 100 : null; }],
];
const median = xs => { const v = [...xs].sort((a, b) => a - b), m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
function strip(vals, mine, label, n) {
  // the axis runs from the 5th to the 95th value, so one extreme company doesn't squash the rest; those beyond sit at the edge
  const v = [...vals].sort((a, b) => a - b), lo = v[Math.floor(v.length * .05)], hi = v[Math.ceil(v.length * .95) - 1];
  const W = 560, x = z => 10 + (W - 20) * (Math.max(lo, Math.min(hi, z)) - lo) / ((hi - lo) || 1), med = median(v);
  return `<svg class="dots" viewBox="0 0 ${W} 34" role="img" aria-label="${esc(label)}">${v.map(z => `<circle cx="${x(z).toFixed(1)}" cy="17" r="3.2" class="pd"/>`).join("")}
    <line class="med" x1="${x(med)}" x2="${x(med)}" y1="5" y2="29"/>${mine == null ? "" : `<circle cx="${x(mine).toFixed(1)}" cy="17" r="6" class="me"><title>${mine.toFixed(1)}%</title></circle>`}</svg>
    <div class="dots-legend"><span>${lo.toFixed(0)}%</span><span>middle ${med.toFixed(1)}% · ${n} companies</span><span>${hi.toFixed(0)}%</span></div>`;
}
function peersTab(t) {
  const c = coBy[t], sect = D.cos.filter(x => x.sector === c.sector), q = QS(t);
  const rows = SECT_MEASURES.map(([name, f]) => {
    const mine = f(q), vals = sect.map(x => f(QS(x.t))).filter(v => v != null && isFinite(v));
    if (mine == null || vals.length < 3) return `<div class="peer-row"><h4>${name}</h4><p class="note">${mine == null ? "Not in this company's XBRL data." : "Fewer than three companies in the sector report it."}</p></div>`;
    const rank = vals.filter(v => v > mine).length + 1;
    return `<div class="peer-row"><h4>${name} <span class="num">${mine >= 0 ? "+" : "−"}${Math.abs(mine).toFixed(1)}%</span> <span class="note">${rank === 1 ? "highest" : `#${rank}`} of ${vals.length} in ${esc(c.sector)}</span></h4>${strip(vals, mine, name, vals.length)}</div>`; }).join("");
  const pl = D.place?.co?.[t], names = { growth: "Revenue growth vs a year earlier", op_margin: "Operating margin", net_margin: "Net margin" };
  const all = pl ? Object.entries(pl.measures).map(([k, m]) => {
    const pool = D.place.pools[`${pl.period}|${k}`] || [];
    return `<div class="peer-row"><h4>${names[k]} <span class="num">${m.value >= 0 ? "+" : "−"}${Math.abs(m.value).toFixed(1)}%</span> <span class="note">higher than ${Math.round(m.pct)}% of ${m.of} large companies</span></h4>${strip(pool, m.value, names[k], pool.length)}</div>`; }).join("")
    : missing("Not among the large companies in the SEC's frames (it may report revenue under a tag the frames don't cover, or under $1B a quarter).");
  return `<div class="section-head"><h2 class="display d2">In its sector</h2><span class="note">The ${sect.length} watched ${esc(c.sector)} companies, last four quarters</span></div>${rows}
    <div class="section-head"><h2 class="display d2">Among all large companies</h2><span class="note">${pl ? `Every company with $1B+ revenue in ${pl.period.replace("CY", "").replace("Q", " Q")} (calendar quarter)` : ""}</span></div>${all}
    <p class="note">Filled dot: ${t}. Gray dots: the others. Dashed line: the middle company. Percentages are the company's own reported numbers.</p>` + legal("SEC XBRL company facts and the SEC's frames API.");
}
// ---- memo: everything above in plain sentences. Only what happened, with the numbers; never why or what to do
function memoTab(t) {
  const c = coBy[t], q = QS(t), fs = fdOf(t), s = ST?.co[t];
  const r4 = ttm(q["Revenue"]), r4b = ttm(q["Revenue"], 4), op = ttm(q["Operating income"]), cash = lastV(q["Cash"]), debt = lastV(q["Long-term debt"]);
  const pl = D.place?.co?.[t];
  const lines = [];
  if (r4 != null) lines.push(`Over its last four reported quarters, ${c.name} reported revenue of ${big(r4)}${r4b ? `, ${r4 >= r4b ? "up" : "down"} ${Math.abs((r4 / r4b - 1) * 100).toFixed(1)}% from the four before` : ""}${op != null && r4 ? `, with an operating margin of ${(op / r4 * 100).toFixed(1)}%` : ""}.`);
  if (cash != null || debt != null) lines.push(`At the latest quarter end it held ${big(cash)} in cash${debt != null ? ` and ${big(debt)} in long-term debt` : ""}.`);
  if (pl?.measures?.growth) lines.push(`Its revenue growth was higher than ${Math.round(pl.measures.growth.pct)}% of the ${pl.measures.growth.of} companies with $1B+ quarterly revenue in ${pl.period.replace("CY", "").replace("Q", " Q")}.`);
  lines.push(`Insiders made ${c.buys} open-market buy${c.buys === 1 ? "" : "s"} and ${c.sales} sale${c.sales === 1 ? "" : "s"} in the last 12 months of saved Form 4s.`);
  if (s?.return_1y != null) lines.push(`Its total return over the last year was ${pct(s.return_1y)}, against ${pct(s.spy_1y)} for SPY (private copy: ${PX} prices).`);
  if (c.due) lines.push(`Its next ${c.dueForm} is expected around ${fmt.day(c.due)} (estimated from its filing deadline).`);
  const top = fs.slice(0, 3);
  return `<div class="memo"><h4>What happened</h4>${lines.map(l => `<p>${esc(l)}</p>`).join("")}
    <h4>What stood out</h4>${top.length ? top.map(f => `<p><b>${esc(f.title)}</b> (${f.s}, ${fmt.day(f.d)}): ${esc(f.text)}${f.link ? ` <a href="${esc(f.link)}" target="_blank" rel="noopener">source ↗</a>` : ""}</p>`).join("") : "<p>Nothing the rules flag.</p>"}
    ${fs.length > 3 ? `<p class="note"><a href="#company/${t}/findings">All ${fs.length} findings →</a></p>` : ""}</div>` +
    legal("Written from the saved data on this page, sentence by sentence. It says what happened; it doesn't explain why or say what to do.");
}
const fdOf = t => D.findings.filter(f => f.t === t).sort((a, b) => ({ high: 0, medium: 1, low: 2 }[a.s] - { high: 0, medium: 1, low: 2 }[b.s]) || b.d.localeCompare(a.d));
function findList(fs) {
  return fs.length ? `<ul class="rows find-rows">${fs.map(f => `<li><span class="d">${fmt.day(f.d)}</span><span class="t"><b>${esc(f.title)}</b> ${esc(f.text)}<span class="note why">${esc(f.why)}</span></span>${strength(f.s)}${f.link ? `<a class="arrow" href="${esc(f.link)}" target="_blank" rel="noopener" aria-label="Source">↗</a>` : ""}</li>`).join("")}</ul>`
    : missing("No findings for this company right now.");
}
const rebase = vals => { const first = vals.find(v => v != null); let last = first; return vals.map(v => { if (v != null) last = v; return last / first * 100; }); };
function retOver(px, n) { const v = px.filter(x => x != null); return v.length > n ? v[v.length - 1] / v[v.length - 1 - n] - 1 : null; }
function underwater(px) {
  let peak = -Infinity; return px.map(v => { if (v == null) return 0; peak = Math.max(peak, v); return v / peak - 1; });
}
// the marks under a price chart: each event on the first trading day on or after it (a filing after the close shows
// on the next session). Filings and insider trades from the SEC, findings from the rules, news by the day a story first appeared.
function chartEvents(t) {
  const days = ST.days, first = days[0], at = d => { let lo = 0, hi = days.length; while (lo < hi) { const m = (lo + hi) >> 1; days[m] < d ? lo = m + 1 : hi = m; } return lo < days.length ? lo : -1; };
  const raw = [...(D.ev?.[t] || []).map(([d, kind, label]) => ({ d, kind, label: `${fmt.day(d)}: ${label}` })),
    ...fdOf(t).map(f => ({ d: f.d, kind: "finding", label: `${fmt.day(f.d)}: ${f.title} (${f.s})` })),
    ...(D.stories?.[t] || []).map(st => ({ d: st.first.slice(0, 10), kind: "news", label: `${fmt.day(st.first.slice(0, 10))}: ${st.title}` }))];
  const out = [], seen = new Set();
  raw.filter(e => e.d >= first).sort((a, b) => a.d.localeCompare(b.d)).forEach(e => { const i = at(e.d); const key = i + e.kind;
    if (i < 0 || seen.has(key)) return; seen.add(key); out.push({ i, kind: e.kind, label: e.label }); });
  return out;
}
const EV_LEGEND = `<div class="legend ev-legend"><span><svg width="12" height="12"><path class="ev-filing" d="M1 1h10v10h-10Z"/></svg>Filing (10-K, 10-Q, 8-K)</span>
  <span><svg width="12" height="12"><path class="ev-buy" d="M6 0L12 11L0 11Z"/></svg>Insider buy</span><span><svg width="12" height="12"><path class="ev-sell" d="M6 12L12 1L0 1Z"/></svg>Insider sale</span>
  <span><svg width="14" height="14"><path class="ev-finding" d="M7 0L14 7L7 14L0 7Z"/></svg>Finding</span><span><svg width="12" height="12"><circle class="ev-news" cx="6" cy="6" r="5"/></svg>News story</span></div>`;
function riskTab(t) {
  if (!PRIVATE) return privateOnly("Prices are licensed for internal use only, so price and risk numbers show on the private copy only.");
  const s = ST?.co[t];
  if (!ST) return missing("No SPY prices saved yet. Every return here is measured against SPY, so this tab waits for them (the next check fetches them).");
  if (!s || !s.days) return missing(`No prices saved for ${t} yet.`);
  const peers = D.cos.filter(c => c.sector === coBy[t].sector && c.t !== t && ST.co[c.t]?.px?.length);
  const avg = n => { const xs = peers.map(c => retOver(ST.co[c.t].px, n)).filter(x => x != null); return xs.length ? mean(xs) : null; };
  const ytdN = ST.days.filter(d => d.slice(0, 4) === ST.days[ST.days.length - 1].slice(0, 4)).length - 1;
  const rows = [["1 month", 21], ["3 months", 63], ["Year to date", ytdN], ["1 year", ST.days.length - 1]];
  const hi = Math.max(...s.px.filter(v => v != null)), off = s.close / hi - 1;
  const dd = s.drawdown_1y;
  return `<div class="two"><div>
      <div class="block"><h3>${t} and SPY, from 100 a year ago</h3><div class="chart-host" id="pxChart"></div>${EV_LEGEND}<p class="src">Hover a mark to read it; same-day marks of one kind are one mark. Marks come from the saved filings and stories, which are capped per company, so an empty stretch means none saved, not none filed. Daily closes from ${PX}, ${ST.days[0]} to ${ST.days[ST.days.length - 1]}. Splits and dividends are in the returns below; the chart is the closing price.</p></div>
      <div class="block"><h3>Returns</h3><table><thead><tr><th></th><th class="n">${t}</th><th class="n">Sector average</th><th class="n">SPY</th></tr></thead><tbody>${rows.map(([lab, n]) =>
        `<tr><td>${lab}</td><td class="n ${dirc(retOver(s.px, n))}">${pct(retOver(s.px, n))}</td><td class="n ${dirc(avg(n))}">${pct(avg(n))}</td><td class="n ${dirc(retOver(ST.spy, n))}">${pct(retOver(ST.spy, n))}</td></tr>`).join("")}</tbody></table>
        <p class="src">Price change only, so it differs a little from the total returns below. Sector average: the ${peers.length} other ${esc(coBy[t].sector)} companies with prices.</p></div>
      <div class="block"><h3>Below its high</h3><div class="chart-host" id="uwChart"></div><p class="src">How far the close was under its highest close so far, each day of the last year.</p></div>
    </div><div><div class="block kf-block"><h3>Key figures</h3><div class="kf">
      <div><span>Volatility, 30 days</span>${size(s.vol_30)}</div><div><span>Volatility, 90 days</span>${size(s.vol_90)}</div>
      <div><span>Beta against SPY</span>${s.beta == null ? "–" : s.beta.toFixed(2)}</div><div><span>Sharpe ratio, 1 year</span>${s.sharpe == null ? "–" : s.sharpe.toFixed(2)}</div>
      <div><span>Total return, 1 year</span><b class="${dirc(s.return_1y)}">${pct(s.return_1y)}</b></div><div><span>SPY, 1 year</span>${pct(s.spy_1y)}</div>
      <div><span>Deepest fall, 1 year</span>${dd ? pct(dd.dd) : "–"}</div><div><span>From its 1-year high</span>${pct(off)}</div></div>
      <p class="src">quant.py, from ${s.days} saved days. Sharpe at a 0% risk-free rate (FRED's T-bill rate is never saved). Volatility and Sharpe are yearly. Deepest fall: ${dd ? `${dd.peak} to ${dd.trough}` : "not enough days"}. How each is worked out: <a href="#method">Methodology</a>.</p>
      <p class="legal">Describes the past. Not investment advice.</p></div></div></div>`;
}
function newsTab(t) {
  const ss = D.stories[t] || [];
  return ss.length ? `<ul class="rows">${ss.map(s => `<li><span class="d">${fmt.day(s.first.slice(0, 10))}</span><span class="t"><a href="${esc(s.links[0])}" target="_blank" rel="noopener">${esc(s.title)}</a>
      <span class="note">${s.outlets.length ? esc(s.outlets.join(", ")) : ""}${s.links.length > 1 ? ` · ${s.links.length} copies` : ""}</span>
      ${s.near.length ? `<span class="note near">Near: ${s.near.map(n => `<a href="${esc(n.link)}" target="_blank" rel="noopener">${n.form} ${fmt.day(n.date)}</a>`).join(", ")}</span>` : ""}</span></li>`).join("")}</ul>
      <p class="src">Titles and links only, never article text. Copies of one story (same words, within 24 hours) count once. "Near" lists the company's filings and insider trades within 2 days.</p>`
    : missing("No stories saved for this company. GDELT often refuses requests, so this can mean \"not fetched yet\" rather than \"no news\".");
}
function aheadTab(t) {
  const c = coBy[t];
  return `<ul class="rows ahead">${c.due ? `<li><span class="d">${fmt.day(c.due)}</span><span class="t">${c.dueForm} expected for the period ending ${c.duePeriod || "?"}</span><span class="note">estimated</span></li>` : `<li><span class="t">Next report date unknown.</span></li>`}</ul>
    <p class="src">From the company's last report and its SEC filer category. No forecasts: only what the rules say is due.</p>`;
}
page("company", "markets", (t, tab = "overview") => {
  t = (t || "").toUpperCase(); if (!coBy[t]) t = topCos[0]?.t || D.cos[0].t;
  const c = coBy[t], fs = fdOf(t), s = ST?.co[t];
  const sentence = `${fs.length ? `${fs.length} finding${fs.length === 1 ? "" : "s"}${fs.some(f => f.s === "high") ? `, ${fs.filter(f => f.s === "high").length} high` : ""}` : "No findings"}; insiders made ${c.buys} open-market buy${c.buys === 1 ? "" : "s"} and ${c.sales} sale${c.sales === 1 ? "" : "s"} in 12 months of saved Form 4s${c.due ? `; next ${c.dueForm} expected around ${fmt.day(c.due)}` : ""}.`;
  const price = s?.close != null ? `<div class="price"><span class="big">$${s.close.toFixed(2)}</span> <span class="${dirc(s.return_1y)}">${pct(s.return_1y)} in a year</span> <span class="note">close of ${s.last}, ${PX} (private)</span></div>` : "";
  const html = head(`<a href="#markets">Markets</a> / <a href="#companies">Companies</a> / ${t}`, c.name, esc(sentence), `<p class="note">${t} · ${esc(c.sector)}</p>${price}`) +
    `<nav class="tabs" role="tablist">${TABS.map(([k, n]) => `<a href="#company/${t}/${k}" role="tab" aria-selected="${k === tab}">${n}</a>`).join("")}</nav>` +
    (tab === "overview" ? "" : `<div class="tab-body">${({ risk: riskTab, income: incomeTab, balance: balanceTab, peers: peersTab, memo: memoTab, news: newsTab, ahead: aheadTab }[tab] || (() => findList(fs) + `<p class="legal">Says what happened. Not investment advice.</p>`))(t)}</div>`);
  const same = lastCo === t; lastCo = t;
  return { title: t, html, keepScroll: same, blocks: tab === "overview" ? ["ws"] : [], after: () => {
    if (tab === "overview" && window.wsSelect) window.wsSelect(t);
    if (tab === "risk" && s?.px && ST) {
      lineChart($("#pxChart"), { dates: ST.days, series: [{ name: t, values: rebase(s.px), cls: "price" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 290, label: `${t} and SPY from 100, with its filings, insider trades, findings and news below`, events: chartEvents(t) });
      lineChart($("#uwChart"), { dates: ST.days, series: [{ name: "Below high", values: underwater(s.px).map(v => v * 100), cls: "down" }], height: 150, label: `${t} below its high, %` });
    } } };
});

page("compare", "markets", () => ({ title: "Compare", html: head(crumbOf("markets", "Compare"), "Compare",
  "Two companies side by side, from what's already saved." + (PRIVATE ? ' Their prices from 100 are in <a href="#lab/compare">the Lab</a>.' : "")) }), ["compare"]);

// ===================== Research =====================
// every check as a glowing point on SPY's line (or on a plain time axis), bigger with more new findings; click one to open it
function noteLine(cs, pick) {
  const days = [...cs].reverse(), first = days[0].day, lastD = days[days.length - 1].day;
  // the line starts 30 days before the first saved check, so the checks spread out instead of piling up at the end
  const from = (() => { const x = new Date(first + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() - 30); return x.toISOString().slice(0, 10); })();
  const span = ST ? ST.days.map((d, i) => [d, ST.spy[i]]).filter(([d]) => d >= from) : null;
  const W = 1000, H = 150, x0 = span?.length ? span[0][0] : first, x1 = span?.length ? span[span.length - 1][0] : lastD;
  const tx = d => 20 + (W - 40) * (new Date(d) - new Date(x0)) / ((new Date(x1) - new Date(x0)) || 1);
  const sv = span?.map(p => p[1]).filter(v => v != null) || [], lo = Math.min(...sv), hi = Math.max(...sv);
  const ty = d => { if (!span?.length) return H / 2; const near = span.reduce((a, p) => Math.abs(new Date(p[0]) - new Date(d)) < Math.abs(new Date(a[0]) - new Date(d)) ? p : a); return 20 + (H - 40) * (1 - (near[1] - lo) / ((hi - lo) || 1)); };
  const path = span?.length ? `<path class="nl" d="${span.map((p, i) => (i ? "L" : "M") + tx(p[0]).toFixed(1) + " " + ty(p[0]).toFixed(1)).join("")}"/>` : `<line class="nl" x1="20" x2="${W - 20}" y1="${H / 2}" y2="${H / 2}"/>`;
  const pts = days.map(c => `<a href="#notes/${c.day}"><circle class="np${c === pick ? " on" : ""}" cx="${tx(c.day).toFixed(1)}" cy="${ty(c.day).toFixed(1)}" r="${(3 + Math.min(9, Math.sqrt(c.new.length) * 1.6)).toFixed(1)}"><title>${c.day}: ${c.new.length} new</title></circle></a>`).join("");
  return `<svg class="noteline" viewBox="0 0 ${W} ${H}" role="img" aria-label="Each check as a point${span ? " on SPY's line" : ""}">${path}${pts}</svg>
    <p class="note">${span ? `SPY from 30 days before the first saved check (${PX}, private copy), each` : "Each"} check a point, bigger with more new findings. Click one to read it.</p>`;
}
page("notes", "research", id => {
  if (!PRIVATE) return { title: "Daily note", html: head(crumbOf("research", "Daily note"), "Daily note", "") + privateOnly("The daily note is written from the findings log, which stays on the private copy (it holds FINRA-based findings too).") };
  const cs = D.checks || [];
  if (!cs.length) return { title: "Daily note", html: head(crumbOf("research", "Daily note"), "Daily note", "") + missing("No checks logged yet. Each check writes its new findings to data/findings_log.jsonl.") };
  const pick = cs.find(c => c.day === id) || cs[0];
  const months = {}; cs.forEach(c => (months[c.day.slice(0, 7)] = months[c.day.slice(0, 7)] || []).push(c));
  const html = head(crumbOf("research", "Daily note"), `${fmt.day(pick.day)}: ${pick.new.length} new`, `What the check on ${pick.day} found that wasn't there before. ${pick.new.filter(n => n.s === "high").length} high.`) +
    noteLine(cs, pick) +
    findList(pick.new.map(n => ({ ...n, title: n.title || n.rule, why: n.why || "" }))) +
    `<div class="section-head"><h2 class="display d2">Every check</h2></div>` +
    Object.entries(months).map(([m, list]) => `<div class="month"><h4>${new Date(m + "-15T12:00:00Z").toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })}</h4><ul class="rows">${list.map(c =>
      `<li class="click" data-go="#notes/${c.day}"><span class="d">${fmt.day(c.day)}</span><span class="t">${c.new.length} new finding${c.new.length === 1 ? "" : "s"}${c.new.length ? ": " + esc(c.new.slice(0, 3).map(n => n.t).join(", ")) : ""}</span><span class="arrow">→</span></li>`).join("")}</ul></div>`).join("");
  return { title: "Daily note", html };
});
// ---- chart of the day: one chart and one sentence, a different one each day, every one from the saved data
function chartCandidates() {
  const out = [];
  // the company whose revenue changed most over its last four quarters
  const g = D.cos.map(c => { const q = QS(c.t), a = ttm(q["Revenue"]), b = ttm(q["Revenue"], 4); return a != null && b > 0 ? { c, ch: a / b - 1, pts: q["Revenue"] } : null; }).filter(Boolean);
  if (g.length) { const top = g.sort((x, y) => Math.abs(y.ch) - Math.abs(x.ch))[0];
    out.push({ key: "revenue", title: `${top.c.t}'s revenue, quarter by quarter`, sentence: `Of the ${g.length} watched companies with comparable revenue, ${top.c.name}'s changed most over its last four quarters: ${top.ch >= 0 ? "up" : "down"} ${Math.abs(top.ch * 100).toFixed(1)}% on the four before.`,
      html: () => qBars(top.pts, `${top.c.t} revenue`, derivedNote(top.c.t)), src: "SEC XBRL company facts.", link: `#company/${top.c.t}/income` }); }
  // findings by week
  if (weekly.length > 3) { const last = weekly[weekly.length - 1], avg = mean(weekly.slice(0, -1));
    out.push({ key: "weekly", title: "Findings by week", sentence: `The latest week has ${last} finding${last === 1 ? "" : "s"} dated in it, against an average of ${avg.toFixed(1)} a week over the ${weekly.length - 1} weeks before.`,
      html: () => `<div class="block">${bars(weekly, false, 160)}</div>`, src: "Findings, by the date of the event.", link: "#library" }); }
  // the widest operating-margin spread inside one sector
  const spreads = D.sectors.map(sec => { const vals = D.cos.filter(c => c.sector === sec).map(c => ({ t: c.t, v: SECT_MEASURES[2][1](QS(c.t)) })).filter(x => x.v != null && isFinite(x.v));
    return vals.length >= 4 ? { sec, vals, gap: Math.max(...vals.map(x => x.v)) - Math.min(...vals.map(x => x.v)) } : null; }).filter(Boolean);
  if (spreads.length) { const w = spreads.sort((a, b) => b.gap - a.gap)[0], hi = w.vals.reduce((a, b) => b.v > a.v ? b : a), lo = w.vals.reduce((a, b) => b.v < a.v ? b : a);
    out.push({ key: "margins", title: `Operating margins in ${w.sec}`, sentence: `${w.sec} has the widest spread of operating margins among the watched sectors: from ${lo.v.toFixed(1)}% (${lo.t}) to ${hi.v.toFixed(1)}% (${hi.t}) over the last four quarters.`,
      html: () => strip(w.vals.map(x => x.v), hi.v, "Operating margins", w.vals.length), src: "SEC XBRL company facts; the filled dot is the highest.", link: `#company/${hi.t}/peers` }); }
  // insider buying and selling across the watchlist
  const buys = D.cos.reduce((a, c) => a + c.buys, 0), sales = D.cos.reduce((a, c) => a + c.sales, 0);
  if (buys + sales) { const most = [...D.cos].sort((a, b) => b.sales - a.sales)[0];
    out.push({ key: "insiders", title: "Insider trades, last 12 months", sentence: `Across the watchlist, insiders made ${buys} open-market buys and ${sales} sales in saved Form 4s; ${most.name} had the most sales (${most.sales}).`,
      html: () => `<div class="block">${bars(D.cos.filter(c => c.buys + c.sales).sort((a, b) => b.sales - a.sales).slice(0, 30).map(c => c.sales), false, 160)}<p class="note">Sales per company, most first (the 30 with the most).</p></div>`, src: "SEC Form 4; saved Form 4s are capped per company, so never a complete history.", link: "#insiders" }); }
  // private: the largest one-year move against SPY
  if (ST) { const m = D.cos.map(c => ({ c, r: ST.co[c.t]?.return_1y })).filter(x => x.r != null).sort((a, b) => Math.abs(b.r) - Math.abs(a.r))[0];
    if (m) out.push({ key: "move", title: `${m.c.t} and SPY, from 100`, sentence: `${m.c.name} had the largest one-year total return of the watched companies, in either direction: ${pct(m.r)}, against ${pct(ST.co[m.c.t].spy_1y)} for SPY.`,
      html: () => `<div class="chart-host" id="codChart"></div>`, after: () => lineChart($("#codChart"), { dates: ST.days, series: [{ name: m.c.t, values: rebase(ST.co[m.c.t].px), cls: "price" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 300 }),
      src: `${PX} daily closes (private copy only).`, link: `#company/${m.c.t}/risk` }); }
  return out;
}
page("chart", "research", key => {
  const all = chartCandidates();
  if (!all.length) return { title: "Chart of the day", html: head(crumbOf("research", "Chart of the day"), "Chart of the day", "") + missing("Not enough saved data for a chart yet.") };
  const day = Math.floor(Date.now() / 864e5), pick = all.find(c => c.key === key) || all[day % all.length];
  return { title: "Chart of the day", html: head(crumbOf("research", "Chart of the day"), pick.title, esc(pick.sentence)) + pick.html() +
    `<p class="note"><a href="${pick.link}">More on this →</a></p>` + legal(pick.src) +
    `<div class="section-head"><h2 class="display d2">The other charts</h2><span class="note">A different one comes up each day</span></div><ul class="rows">${all.filter(c => c !== pick).map(c =>
      `<li class="click" data-go="#chart/${c.key}"><span class="t">${esc(c.title)}</span><span class="arrow">→</span></li>`).join("")}</ul>`, after: () => pick.after?.() };
});

page("library", "research", () => ({ title: "Findings library", html: head(crumbOf("research", "Findings library"), "Findings library",
  "Every finding: the strongest first, the overview charts above them, filters by strength, kind and sector.") }), ["findings"]);
page("insiders", "research", () => ({ title: "Insider history", html: head(crumbOf("research", "Insider history"), "Insider history",
  "Every saved open-market buy and sale. Insider history is the SEC data sets' last 12 quarters plus every Form 4 since; saved Form 4s are capped per company, so it's never a complete history.") }), ["tape"]);
page("reader", "research", () => ({ title: "Filing reader", html: head(crumbOf("research", "Filing reader"), "Filing reader",
  "Drop in any filing. The spider reads it in your browser; nothing is uploaded.") }), ["read", "crawl"]);

const W_LABEL = { 1: "1 day", 5: "5 days", 20: "20 days" };
function studyTable(sum, w) {
  const rows = Object.entries(sum).map(([rule, by]) => [rule, by[w]]).filter(r => r[1]).sort((a, b) => b[1].n - a[1].n);
  return `<table class="study"><thead><tr><th>Kind of finding</th><th class="n">Events</th><th class="n">Companies</th><th class="n">Average</th><th class="n">Median</th><th class="n">Beat SPY</th><th>95% range of the average</th></tr></thead><tbody>${rows.map(([rule, s]) => {
    const small = s.too_small, zero = s.range95 && s.range95[0] <= 0 && 0 <= s.range95[1];
    return `<tr class="${small ? "too-small" : ""}"><td>${esc(TITLE[rule] || rule)}${small ? ' <span class="note">sample too small</span>' : zero ? ' <span class="note">range includes 0</span>' : ""}</td><td class="n">${s.n}</td><td class="n">${s.companies}</td>
      <td class="n ${small ? "" : dirc(s.mean)}">${pct(s.mean, 2)}</td><td class="n">${pct(s.median, 2)}</td><td class="n">${s.hit == null ? "–" : Math.round(s.hit * 100) + "%"}</td>
      <td>${s.range95 ? `${pct(s.range95[0], 2)} to ${pct(s.range95[1], 2)}` : "–"}</td></tr>`; }).join("")}</tbody></table>`;
}
const TITLE = Object.fromEntries(D.findings.map(f => [f.rule, f.title]));
page("study", "research", (w = "5") => {
  const S = D.study;
  let body;
  if (!PRIVATE) body = privateOnly("The event study measures returns from licensed prices (internal use only), so it shows on the private copy only.");
  else if (!S || !S.development) body = missing("Not run yet. Run <code>python3 research/replay.py --accounting</code>, then <code>python3 research/event_study.py</code>.");
  else body = `<div class="filters" role="group" aria-label="Window">${[1, 5, 20].map(k => `<button aria-pressed="${String(k) === String(w)}" data-go="#study/${k}">${W_LABEL[k]}</button>`).join("")}</div>
    <div class="section-head"><h2 class="display d2">Development years</h2><span class="note">Entries before 2026. Excess return = the stock minus SPY over the same days, from the first open after the finding was public.</span></div>
    ${studyTable(S.development, w)}
    ${S.held_out ? `<div class="section-head"><h2 class="display d2">Held-out year</h2><span class="note">Entries in 2026, run once (${S.held_out_made}).</span></div>${studyTable(S.held_out, w)}` : `<p class="note">The held-out year (2026) hasn't been run yet; it's run once, after the development numbers are written down.</p>`}
    <p class="src">${S.events} findings measured (${S.sources.live} live, ${S.sources.replayed} replayed on past data, point in time). Prices ${S.prices_from} to ${S.prices_to}. Under ${S.min_events} events: "sample too small", and the average is not a conclusion. If the 95% range includes 0, the average could easily be chance.
      The universe is today's watched companies (survivorship bias). Rules frozen before any result: docs/event-study-rules.md.</p>
    <p class="legal">Says what happened after each kind of finding. A difference doesn't show the finding caused it. Not investment advice.</p>`;
  return { title: "Event study", html: head(crumbOf("research", "Event study"), "Event study", "How each kind of finding's stock did against SPY after it became public.") + body };
});

// ===================== Data =====================
const statusWord = s => ({ ok: "ok", partly: "partly", failed: "failed", "key missing": "key missing", "not fetched": "not fetched" }[s] || s || "unknown");
function sourcesTable() {
  return `<table class="src-table"><thead><tr><th>Source</th><th>What it gives</th><th>Status</th><th>Saved</th><th>Terms</th></tr></thead><tbody>${D.sources.map(s =>
    `<tr><td><b>${esc(s.name)}</b>${s.private ? ' <span class="private">Private copy only</span>' : ""}</td><td>${esc(s.what)}</td><td class="${s.status === "ok" ? "" : "warn"}">${esc(statusWord(s.status))}${s.detail ? `<span class="sub">${esc(s.detail)}</span>` : ""}</td><td>${esc(s.saved || "")}</td><td class="note">${esc(s.terms || "")}</td></tr>`).join("")}</tbody></table>`;
}
page("sources", "data", () => ({ title: "Sources", html: head(crumbOf("data", "Sources"), "Sources", "Every outside source, what it gives, how the last fetch went, and the terms it comes with.") + sourcesTable() +
  `<p class="src">Official APIs and public data files only. No scraping, no paywalls, no article text saved.</p>` }));
page("coverage", "data", () => ({ title: "Coverage", html: head(crumbOf("data", "Coverage"), "Coverage", "What each source has saved, on one time axis, with its limits.") }), ["coverage"]);
page("filings", "data", () => ({ title: "Filings", html: head(crumbOf("data", "Filings"), "Filings", "Everything the crawler saved, newest first. Open one to see what it said. Press / to search.") }), ["filings"]);
page("data/prices", "data", () => {
  const rows = D.priceCoverage || [];
  const body = !PRIVATE ? privateOnly("Prices are licensed for personal use, so their coverage shows on the private copy only.")
    : !rows.length ? missing("No prices saved yet.")
    : `<table><thead><tr><th>Ticker</th><th>First day</th><th>Last day</th><th class="n">Days saved</th><th class="n">Trading days missing</th><th class="n">With volume</th><th class="n">Closes that differ</th></tr></thead><tbody>${rows.map(r =>
      `<tr><td class="tk">${r.ticker}</td><td>${r.first || "–"}</td><td>${r.last || "–"}</td><td class="n">${r.days}</td><td class="n ${r.missing ? "warn" : ""}">${r.missing == null ? "unknown" : r.missing}</td><td class="n">${r.volume ?? "–"}</td><td class="n ${r.differs ? "warn" : ""}">${r.differs}</td></tr>`).join("")}</tbody></table>
      <p class="src">"Missing" counts SPY's saved trading days between a ticker's first and last day that the ticker lacks, so holidays never count; without SPY it's unknown. "Differ": days where ${PX}'s close was more than a cent from the one already saved; the saved one stays.</p>`;
  return { title: "Prices", html: head(crumbOf("data", "Prices"), "Prices", "Daily prices saved per company: five years of past prices, then each day's close.") + body };
});
// the Data hub: the web, then every source at a glance
// ---- the Data hub: every source as an "agent" hanging over a web that lies flat, beams down to the companies it
// reads about, then a strip with each one's latest state. Amber agents failed on their last fetch.
const SRC_TINTS = ["226 230 238", "200 190 245", "170 205 245", "245 215 160", "180 230 215", "240 200 170", "210 215 225", "190 210 250"];
page("data", "data", () => {
  const src = D.sources || [], tint = (a, k) => a.status === "ok" || a.status === "live" ? SRC_TINTS[k % SRC_TINTS.length] : "240 180 90";
  const html = `<div class="page-head" style="padding-bottom:0;position:relative;z-index:2"><p class="crumb">Data</p><h1 class="display d1">Data</h1>
      <p class="lede">Where every number comes from: ${src.length} sources, what each one gives, how its last fetch went, and what its terms let this page show.</p></div>
    <div class="agents" id="agents"><canvas id="agCv" aria-hidden="true"></canvas>${src.map((a, k) => `<a class="agent" data-k="${k}" href="#data/src/${a.id}"><b>${esc(a.name)}</b></a>`).join("")}</div>
    <div class="srcstrip">${src.map((a, k) => `<a href="#data/src/${a.id}"><span class="lab"><i style="background:rgb(${tint(a, k)})"></i>${esc(a.name)}${a.private ? " · private" : ""}</span>
      <b class="${a.status === "ok" || a.status === "live" ? "" : "warn"}">${esc(statusWord(a.status))}</b><small>${esc(a.saved || a.detail || a.every)}</small></a>`).join("")}</div>
    <div class="section-head"><h2 class="display d2">Every source</h2><span class="note"><a href="#coverage">What each one has saved, on one time axis →</a></span></div>${sourcesTable()}` +
    legal("Official APIs and public data files only. Private sources (FINRA, licensed prices) never reach the public copy; FRED is fetched when the page opens and never saved.");
  let sp;
  return { title: "Data", html, stop: () => sp?.stop(), after: () => {
    const cv = $("#agCv"), drops = D.cos.map((c, k) => ({ spoke: k % 18, at: .25 + ((k * 29) % 70) / 100, colour: c.top === "high" ? "#f0b45a" : "#8d9396", r: 2.6 }));
    sp = Web.spin(cv, (c, W, H, t) => {
      const light = root.dataset.mode === "light", glow = +getComputedStyle(root).getPropertyValue("--glow"), small = W < 680;
      const o = { cx: W * .5, cy: H * .7, R: Math.min(W * .46, H * 1.1), spokes: 18, rings: 12, seed: 21, rot: .2, tilt: .3, t, tint: light ? null : "200 205 215", drops };
      if (small) { o.R = W * .5; o.cy = H * .74; }
      const { hits, at } = Web.draw(c, o);
      const pts = drops.map(dp => at(dp.spoke % 18, dp.at));
      src.forEach((ag, k) => {
        const n = src.length, cols = small ? 4 : n, row = small ? Math.floor(k / 4) : 0;
        const ax = small ? W * (.12 + (k % 4) * .25) : W * (.06 + .88 * k / Math.max(1, n - 1)), ay = small ? H * (.1 + row * .13) : H * [.3, .16, .38, .22, .44, .14, .34, .26][k % 8];
        const col = light ? "50 54 60" : tint(ag, k), el = $(`.agent[data-k="${k}"]`);
        if (el) { el.style.left = ax + "px"; el.style.top = (ay - 12) + "px"; }
        for (let j = 0; j < 4; j++) { const [tx, ty] = pts[(k * 7 + j * 11) % pts.length];
          const g = c.createLinearGradient(ax, ay, tx, ty); g.addColorStop(0, `rgb(${col} / ${.5 * t})`); g.addColorStop(1, `rgb(${col} / 0)`);
          c.strokeStyle = g; c.lineWidth = 1; c.beginPath(); c.moveTo(ax, ay); c.quadraticCurveTo((ax + tx) / 2, ay + (ty - ay) * .2, tx, ty); c.stroke(); }
        c.shadowColor = `rgb(${col})`; c.shadowBlur = glow * 2; c.fillStyle = `rgb(${col})`; c.beginPath(); c.arc(ax, ay, 4, 0, 7); c.fill(); c.shadowBlur = 0;
        c.strokeStyle = `rgb(${col} / .7)`; c.lineWidth = 1; c.beginPath(); c.ellipse(ax, ay, 16, 6, -.25, 0, 7); c.stroke(); });
    }, 2600); } };
});
// one page per source: what it gives, how often, how the last fetch went, what its terms let us show
page("data/src", "data", id => {
  const a = (D.sources || []).find(x => x.id === id);
  if (!a) return { title: "Source", html: head(crumbOf("data", "Source"), "Source", "") + missing("No source by that name on this copy.") };
  const ok = a.status === "ok" || a.status === "live";
  const html = head(`<a href="#data">Data</a> / ${esc(a.name)}`, a.name, esc(a.what) + ".") +
    `<div class="grid3"><div class="pnl"><h3>Last fetch</h3><div class="fig ${ok ? "" : "warn"}">${esc(statusWord(a.status))}</div><p>${esc(a.detail || "No detail recorded.")}</p></div>
      <div class="pnl"><h3>What's saved</h3><div class="fig">${esc(a.saved || "–")}</div><p>${a.saved ? "As of this page's build." : "Nothing is saved from this source, or the count isn't recorded."}</p></div>
      <div class="pnl"><h3>How often</h3><div class="fig">${esc(a.every || "–")}</div><p>${esc(a.terms || "")}</p></div></div>
    <div class="section-head"><h2 class="display d2">What its terms allow</h2></div><p>${esc(a.terms || "Public data.")}${a.private ? " It is shown on your private copy only and never reaches the public one." : " It appears on both copies."}</p>
    <p class="note"><a href="#coverage">See what it saved on the coverage page →</a></p>` + legal(a.name + ".");
  return { title: a.name, html };
});

// ===================== Tools: the Lab =====================
const statCos = () => ST ? D.cos.filter(c => ST.co[c.t]?.ret?.filter(x => x != null).length > 120) : [];
const labGate = () => !PRIVATE ? privateOnly("The Lab works on licensed prices (internal use only), so it runs on the private copy only.")
  : !ST ? missing("No SPY prices saved yet: the Lab measures everything against SPY. The next check fetches them.") : null;
function pickBar(sel, multi, key) {
  return `<div class="chips lab-pick" data-key="${key}">${statCos().map(c => `<button aria-pressed="${sel.includes(c.t)}" data-t="${c.t}">${c.t}</button>`).join("")}</div>`;
}
let riskSel = null;
page("lab/risk", "tools", () => {
  const gate = labGate(); if (gate) return { title: "Risk and correlation", html: head(crumbOf("tools", "Risk and correlation"), "Risk and correlation", "") + gate };
  const cos = statCos();
  if (!riskSel) { const big = D.sectors.find(s => cos.filter(c => c.sector === s).length >= 4) || D.sectors[0]; riskSel = cos.filter(c => c.sector === big).slice(0, 8).map(c => c.t); }
  const draw = () => {
    const sel = riskSel.filter(t => ST.co[t]);
    if (sel.length < 2) { $("#riskOut").innerHTML = missing("Pick at least two companies."); return; }
    const R = Object.fromEntries(sel.map(t => [t, ST.co[t].ret]));
    const pair = (a, b) => { const x = [], y = []; R[a].forEach((v, i) => { if (v != null && R[b][i] != null) { x.push(v); y.push(R[b][i]); } }); return x.length >= 120 ? { c: corr(x, y), n: x.length } : { c: null, n: x.length }; };
    const M = sel.map(a => sel.map(b => a === b ? { c: 1 } : pair(a, b)));
    const flat = []; sel.forEach((a, i) => sel.forEach((b, j) => { if (j > i && M[i][j].c != null) flat.push([a, b, M[i][j].c, M[i][j].n]); }));
    flat.sort((p, q) => q[2] - p[2]);
    // an equal-weight basket of the picked companies: its volatility against the average of theirs
    const days = ST.days.length - 1, basket = [];
    for (let i = 0; i < days; i++) { const xs = sel.map(t => R[t][i]).filter(v => v != null); if (xs.length === sel.length) basket.push(mean(xs)); }
    const vols = sel.map(t => { const xs = R[t].filter(v => v != null); return sd(xs) * Math.sqrt(252); });
    const bVol = basket.length > 20 ? sd(basket) * Math.sqrt(252) : null, avgVol = mean(vols);
    $("#riskOut").innerHTML = `<div class="two"><div><div class="matrix" style="grid-template-columns:56px repeat(${sel.length}, 1fr)"><span></span>${sel.map(t => `<span class="h">${t}</span>`).join("")}${sel.map((a, i) => `<span class="h">${a}</span>${sel.map((b, j) =>
        `<span style="${M[i][j].c == null ? "" : `background:color-mix(in srgb, var(--silver) ${Math.round(Math.max(0, M[i][j].c) * 60)}%, var(--bg));color:${M[i][j].c > .55 ? "var(--bg)" : "var(--text)"}`}" title="${a} and ${b}: ${M[i][j].c == null ? "fewer than 120 shared days" : M[i][j].c.toFixed(2)}">${M[i][j].c == null ? "–" : M[i][j].c.toFixed(2)}</span>`).join("")}`).join("")}</div>
        <p class="src">Correlation of daily total returns over the last year (one gray scale: lighter = moved more alike). Blank under 120 shared days. Correlation is not cause.</p></div>
      <div><div class="kf"><div><span>Basket volatility (equal weights)</span>${size(bVol)}</div><div><span>Average volatility on their own</span>${size(avgVol)}</div>
        <div><span>Spread across them lowers it by</span>${bVol == null ? "–" : size(1 - bVol / avgVol)}</div><div><span>Days in common</span>${basket.length}</div></div>
        <h4>Most alike</h4><ul class="rows">${flat.slice(0, 3).map(p => `<li><span class="t">${p[0]} and ${p[1]}</span><span class="n">${p[2].toFixed(2)}</span></li>`).join("")}</ul>
        <h4>Least alike</h4><ul class="rows">${flat.slice(-3).reverse().map(p => `<li><span class="t">${p[0]} and ${p[1]}</span><span class="n">${p[2].toFixed(2)}</span></li>`).join("")}</ul></div></div>
      <p class="legal">Describes the past year. Not investment advice.</p>`;
  };
  return { title: "Risk and correlation", html: head(crumbOf("tools", "Risk and correlation"), "Risk and correlation", "Pick companies: which moved together over the last year, and how much spreading across them evened out the swings.") +
    pickBar(riskSel, true, "risk") + `<div id="riskOut"></div>`, after: () => {
      draw();
      $(".lab-pick").addEventListener("click", e => { const b = e.target.closest("button[data-t]"); if (!b) return; const t = b.dataset.t;
        riskSel = riskSel.includes(t) ? riskSel.filter(x => x !== t) : [...riskSel, t].slice(-12); b.setAttribute("aria-pressed", riskSel.includes(t)); draw(); });
    } };
});
let ddSel = null;
page("lab/drawdown", "tools", t => {
  const gate = labGate(); if (gate) return { title: "Drawdown and volatility", html: head(crumbOf("tools", "Drawdown and volatility"), "Drawdown and volatility", "") + gate };
  ddSel = (t || ddSel || statCos()[0]?.t || "").toUpperCase(); const s = ST.co[ddSel];
  const vol20 = s.ret.map((_, i) => { const xs = s.ret.slice(Math.max(0, i - 19), i + 1).filter(v => v != null); return xs.length >= 10 ? sd(xs) * Math.sqrt(252) * 100 : 0; });
  return { title: "Drawdown and volatility", html: head(crumbOf("tools", "Drawdown and volatility"), "Drawdown and volatility", "How far a company fell from its high, and how much it swung, over the last year.") +
    `<div class="field"><label for="ddPick">Company</label><select id="ddPick">${statCos().map(c => `<option ${c.t === ddSel ? "selected" : ""}>${c.t}</option>`).join("")}</select></div>
    <div class="kf"><div><span>Deepest fall, 1 year</span>${s.drawdown_1y ? pct(s.drawdown_1y.dd) + ` (${s.drawdown_1y.peak} to ${s.drawdown_1y.trough})` : "–"}</div><div><span>Deepest fall, all saved days</span>${s.drawdown_all ? pct(s.drawdown_all.dd) + ` (${s.drawdown_all.peak} to ${s.drawdown_all.trough})` : "–"}</div>
      <div><span>Volatility, 30 days</span>${size(s.vol_30)}</div><div><span>Volatility, 90 days</span>${size(s.vol_90)}</div></div>
    <div class="block"><h3>Below its high</h3><div class="chart-host" id="ddUw"></div></div>
    <div class="block"><h3>20-day volatility, yearly terms</h3><div class="chart-host" id="ddVol"></div></div>
    <p class="src">quant.py's total returns from ${PX} closes. <a href="#method">How these are worked out</a>.</p>`,
    after: () => { $("#ddPick").onchange = e => location.hash = "#lab/drawdown/" + e.target.value;
      lineChart($("#ddUw"), { dates: ST.days, series: [{ name: "Below high, %", values: underwater(s.px).map(v => v * 100), cls: "down" }], height: 170 });
      lineChart($("#ddVol"), { dates: ST.days.slice(1), series: [{ name: "Volatility, %", values: vol20, cls: "price" }], height: 170 }); } };
});
page("lab/size", "tools", () => {
  const html = head(crumbOf("tools", "Position size"), "Position size", "How the simulated strategy sizes a position: the written rules in paper/strategy.py, worked through for any numbers you type.") +
    `<div class="grid3"><div class="field"><label for="szEq">Simulated equity ($)</label><input id="szEq" type="number" value="100000" min="0"></div>
      <div class="field"><label for="szPx">Open price ($)</label><input id="szPx" type="number" value="50" min="0" step="0.01"></div>
      <div class="field"><label for="szSec">Already in that sector (%)</label><input id="szSec" type="number" value="0" min="0" max="100"></div></div><div id="szOut"></div>
    <p class="src">Rules: each position 5% of equity, never more than 10% in one company or 25% in one sector, whole shares only, 0.05% slippage plus a 0.05% half-spread each way, no commission. <span class="sim">Simulated</span> No brokerage, no real orders.</p>`;
  return { title: "Position size", html, after: () => {
    const calc = () => { const eq = +$("#szEq").value, px = +$("#szPx").value, sec = +$("#szSec").value / 100;
      const fill = px * 1.001, spend = Math.min(eq * .05, eq * .1), shares = fill > 0 ? Math.floor(spend / fill) : 0, blocked = sec + .05 > .25;
      $("#szOut").innerHTML = `<div class="kf"><div><span>Fill price after costs</span>$${fill.toFixed(2)}</div><div><span>Shares</span>${blocked ? "0 (sector cap)" : shares.toLocaleString()}</div>
        <div><span>Cost of the position</span>$${blocked ? 0 : (shares * fill).toLocaleString(undefined, { maximumFractionDigits: 0 })}</div><div><span>Costs paid going in</span>$${blocked ? 0 : (shares * px * .001).toFixed(2)}</div></div>`; };
    $$("#szEq, #szPx, #szSec").forEach(i => i.oninput = calc); calc(); } };
});
let cmpSel = null;
page("lab/compare", "tools", (a, b) => {
  const gate = labGate(); if (gate) return { title: "Compare from 100", html: head(crumbOf("tools", "Compare from 100"), "Compare from 100", "") + gate };
  const cos = statCos(); cmpSel = [(a || cmpSel?.[0] || topCos[0]?.t || cos[0].t).toUpperCase(), (b || cmpSel?.[1] || topCos[1]?.t || cos[1].t).toUpperCase()];
  const opt = sel => cos.map(c => `<option ${c.t === sel ? "selected" : ""}>${c.t}</option>`).join("");
  return { title: "Compare from 100", html: head(crumbOf("tools", "Compare from 100"), "Compare from 100", "Two companies and SPY, each starting at 100 a year ago.") +
    `<div class="grid3"><div class="field"><label for="cA">First</label><select id="cA">${opt(cmpSel[0])}</select></div><div class="field"><label for="cB">Second</label><select id="cB">${opt(cmpSel[1])}</select></div></div>
     <div class="chart-host" id="cmpChart"></div>
     <table><thead><tr><th></th>${cmpSel.map(t => `<th class="n">${t}</th>`).join("")}<th class="n">SPY</th></tr></thead><tbody>${[["Total return, 1 year", "return_1y"], ["Volatility, 90 days", "vol_90"], ["Beta", "beta"], ["Sharpe (0% rate)", "sharpe"]].map(([l, k]) =>
       `<tr><td>${l}</td>${cmpSel.map(t => { const v = ST.co[t]?.[k]; return `<td class="n">${v == null ? "–" : k === "beta" || k === "sharpe" ? v.toFixed(2) : k === "vol_90" ? size(v) : pct(v)}</td>`; }).join("")}<td class="n">${k === "return_1y" ? pct(ST.co[cmpSel[0]]?.spy_1y) : k === "beta" ? "1.00" : "–"}</td></tr>`).join("")}</tbody></table>
     <p class="src">${PX} closes (private copy only). Not investment advice.</p>`,
    after: () => { const go = () => location.hash = `#lab/compare/${$("#cA").value}/${$("#cB").value}`; $("#cA").onchange = go; $("#cB").onchange = go;
      lineChart($("#cmpChart"), { dates: ST.days, series: [{ name: cmpSel[0], values: rebase(ST.co[cmpSel[0]].px), cls: "price" }, { name: cmpSel[1], values: rebase(ST.co[cmpSel[1]].px), cls: "alt" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 280 }); } };
});

// ===================== Tools: simulated paper trading =====================
function paperView(part, label, cls) {
  const s = part.summary || part.state?.summary || {};
  const eq = part.equity || [];
  const trades = (part.trades || []).filter(t => t.kind !== "decided").slice().reverse();
  const pos = part.state?.positions || null;
  return `<p><span class="${cls}">${label}</span></p>
    <div class="kf"><div><span>Simulated equity</span>${s.equity != null ? "$" + Math.round(s.equity).toLocaleString() : "–"}</div><div><span>Simulated return</span><b class="${dirc(s.return)}">${pct(s.return)}</b></div>
      <div><span>SPY over the same days</span>${pct(s.spy_return)}</div><div><span>Sharpe (0% rate)</span>${s.sharpe == null ? "–" : s.sharpe.toFixed(2)}</div>
      <div><span>Deepest fall</span>${s.drawdown ? pct(s.drawdown.drawdown) : "–"}</div><div><span>Positions opened / closed</span>${s.opened ?? 0} / ${s.closed ?? 0}${s.closed ? ` (${s.won} gained)` : ""}</div></div>
    ${eq.length > 1 ? `<div class="block"><h3>Simulated equity and SPY, from 100</h3><div class="chart-host" id="eqChart"></div></div>` : missing("Not enough trading days yet to draw the equity curve.")}
    ${pos && Object.keys(pos).length ? `<div class="block"><h3>The strategy's simulated positions</h3><table><thead><tr><th>Company</th><th>Opened</th><th class="n">Shares</th><th class="n">Entry</th></tr></thead><tbody>${Object.entries(pos).map(([t, p]) => `<tr><td class="tk">${t}</td><td>${p.opened}</td><td class="n">${p.shares}</td><td class="n">$${p.entry.toFixed(2)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    <div class="block"><h3>Trade log</h3>${trades.length ? `<table><thead><tr><th>Day</th><th>What</th><th>Company</th><th class="n">Shares</th><th class="n">Price</th><th class="n">Result</th><th>Why</th></tr></thead><tbody>${trades.slice(0, 120).map(t =>
      `<tr><td>${t.day}</td><td>${t.kind === "open" ? "simulated position opened" : t.kind === "close" ? "simulated position closed" : "skipped"}</td><td class="tk">${t.ticker}</td><td class="n">${t.shares ?? ""}</td><td class="n">${t.price != null ? "$" + t.price.toFixed(2) : ""}</td>
       <td class="n ${dirc(t.pnl)}">${t.pnl != null ? (t.pnl >= 0 ? "+" : "−") + "$" + Math.abs(t.pnl).toFixed(0) : ""}</td><td class="note">${esc(t.kind === "skipped" ? t.skip : t.why)}${t.link ? ` <a href="${esc(t.link)}" target="_blank" rel="noopener">finding ↗</a>` : ""}</td></tr>`).join("")}</tbody></table>` : missing("No trades yet.")}</div>
    <p class="src">Rules in paper/strategy.py: long only, on insider-buying findings; 5% per position, caps of 10% per company and 25% per sector; held 20 trading days or closed after a 15% fall; filled at the first open after the finding was public, plus 0.1% costs each way.</p>
    <p class="legal">Simulated research with fake money. No brokerage, no real orders, ever. Not investment advice.</p>`;
}
function eqChart(part) {
  const eq = part.equity || []; if (eq.length < 2) return;
  const spy = eq.map(e => e.spy);
  lineChart($("#eqChart"), { dates: eq.map(e => e.day), series: [{ name: "Simulated", values: rebase(eq.map(e => e.equity)), cls: "paper" }, ...(spy.some(v => v != null) ? [{ name: "SPY", values: rebase(spy), cls: "spy", dash: "4 3" }] : [])], labelEnds: true, height: 260 });
}
page("sim/paper", "tools", () => {
  const P = D.paper;
  const body = !PRIVATE ? privateOnly("Simulated paper trading stays on the private copy.")
    : !P?.live ? missing("Live paper hasn't started. It starts with the first daily run (<code>python3 -m paper</code>), and acts only on findings that become public after that.") + (P?.backtest ? `<p class="note">The backtest on past data is in <a href="#sim/replay">Replay</a>.</p>` : "")
    : paperView(P.live, "Live paper (simulated)", "sim");
  return { title: "Paper account", html: head(crumbOf("tools", "Paper account"), "Paper account", "A strategy run by written rules with fake money, on the crawler's own findings, from the day it started.") + body,
    after: () => P?.live && eqChart(P.live) };
});
page("sim/replay", "tools", () => {
  const P = D.paper;
  const body = !PRIVATE ? privateOnly("The backtest uses licensed prices and stays on the private copy.")
    : !P?.backtest ? missing("Not run yet: <code>python3 -m paper --backtest</code>.")
    : paperView(P.backtest, "Backtest (simulated, past data)", "sim bt") + `<p class="note">Kept apart from live paper: past findings here include ones replayed on old data, and the rules were written before the event study's results were seen.</p>`;
  return { title: "Replay", html: head(crumbOf("tools", "Replay"), "Replay", "The same written rules run over the past: every finding since the prices start, filled at the first open after it was public.") + body,
    after: () => P?.backtest && eqChart(P.backtest) };
});
page("league", "tools", () => ({ title: "League", html: head(crumbOf("tools", "League"), "League", "Simple written up/down rules against two plain guesses: \"always up\" and \"repeat the last move\".") +
  (PRIVATE ? "" : privateOnly("The League stays on the private copy.")) }), PRIVATE ? ["league"] : []);

// ===================== Crawler =====================
page("crawler", "crawler", () => ({ title: "Crawler", html: head("Crawler", "The crawler", "Watch it read the filings behind the findings, number by number. Drop in your own filing below, and search everything it saved.") }), ["crawl", "read", "filings"]);

// ===================== Methodology =====================
page("method", "about", () => ({ title: "Methodology", html: head("About / Methodology", "Methodology", "How each figure is made, what's held back and why.") + `<div class="memo">
  <h4>Findings</h4><p>Written rules run on saved SEC filings and outside data. Every finding has the company, the date, one plain sentence, the actual numbers, a source link, and a strength (low, medium, high) with the rule that set it. A rule that fires for more than 30% of the companies it could check ranks one level lower.</p>
  <h4>When a finding was public</h4><p>A finding's date is the event (a trade, a quarter end). Its <i>public_at</i> is the end of the filing day of the newest filing behind it, or the SEC's acceptance time if later. Anything acting on a finding starts at the first market open on the next trading day (timing.py).</p>
  <h4>Prices and stats</h4><p>Five years of licensed daily prices, then each day's close. Returns are total returns from the raw close plus dividends and splits. Volatility, beta against SPY, correlation, deepest fall and Sharpe are in docs/quant-math.md with a five-day example you can check by hand. Private copy only.</p>
  <h4>Event study</h4><p>Rules frozen before any result (docs/event-study-rules.md). Insider and accounting rules are replayed on the past point in time; returns are measured against SPY over 1, 5 and 20 trading days from the first open after a finding was public. Under 30 events: "sample too small".</p>
  <h4>Simulated paper trading</h4><p>Fake money only, no brokerage, no real orders, ever. Written rules in paper/strategy.py; live paper and the backtest are kept apart.</p>
  <h4>News</h4><p>Titles and links only, never article text. Copies of one story count once. An 8-K "with no news" is said only when the news source's coverage of those days is known to be complete.</p>
  <h4>Held back</h4><p>FINRA short data, licensed prices and headlines, FRED numbers, predictions and paper trading never reach the public copy. FRED numbers are never saved at all.</p></div>
  <p class="legal">Says what happened, never why or what to do. Not investment advice.</p>` }));

// ===================== search palette and keys =====================
function palette() {
  const PAGES_LIST = { Home: "#home", Today: "#today", Dashboards: "#dashboards", Calendar: "#calendar", Companies: "#companies", Compare: "#compare", "Daily note": "#notes", "Findings library": "#library", "Event study": "#study", "Chart of the day": "#chart", "Filing reader": "#reader", "Insider history": "#insiders",
    Sources: "#sources", Coverage: "#coverage", Filings: "#filings", "Risk and correlation": "#lab/risk", "Drawdown and volatility": "#lab/drawdown", "Position size": "#lab/size", "Compare from 100": "#lab/compare", "Paper account": "#sim/paper", Replay: "#sim/replay", League: "#league", Crawler: "#crawler", Methodology: "#method", ...(PRIVATE ? { Prices: "#data/prices" } : {}) };
  const ITEMS = [...Object.entries(PAGES_LIST).map(([l, h]) => ({ g: "Pages", label: l, right: "", go: h })),
    ...D.cos.map(c => ({ g: "Companies", label: c.name, right: c.t, go: "#company/" + c.t })),
    ...D.findings.map(f => ({ g: "Findings", label: f.text.slice(0, 110), right: f.t, go: "#company/" + f.t + "/findings" }))];
  let sel = 0, shown = [];
  const draw = () => { const qv = $("#palIn").value.trim().toLowerCase();
    const m = ITEMS.filter(it => !qv || (it.label + " " + it.right).toLowerCase().includes(qv)); shown = [];
    ["Pages", "Companies", "Findings"].forEach(g => shown.push(...m.filter(it => it.g === g).slice(0, qv ? 8 : 4)));
    sel = Math.max(0, Math.min(sel, shown.length - 1)); let last = "";
    $("#palList").innerHTML = shown.map((it, i) => { const h = it.g !== last ? `<li class="g">${it.g}</li>` : ""; last = it.g;
      return h + `<li class="r" role="option" data-i="${i}" aria-selected="${i === sel}">${esc(it.label)}<span>${esc(it.right)}</span></li>`; }).join("") || `<li class="g">Nothing matches. Try a ticker.</li>`; };
  const open = on => { $("#pal").hidden = !on; if (on) { $("#palIn").value = ""; sel = 0; draw(); $("#palIn").focus(); } };
  $("#openPal").addEventListener("click", () => open(true));
  $("#pal").addEventListener("click", e => { const li = e.target.closest("li.r"); if (li) { location.hash = shown[+li.dataset.i].go; open(false); } else if (e.target.id === "pal") open(false); });
  $("#palIn").addEventListener("input", () => { sel = 0; draw(); });
  addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open($("#pal").hidden); return; }
    if ($("#pal").hidden) return;
    if (e.key === "Escape") open(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, shown.length - 1); draw(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); draw(); }
    else if (e.key === "Enter" && shown[sel]) { location.hash = shown[sel].go; open(false); } });
}
// the site's own keys, taken before the older handlers (which used 1-9 for the old tabs); KEYS is checked by a test
const KEYS = { "1": "#markets", "2": "#research", "3": "#data", "4": "#tools", "5": "#crawler", h: "#home" };
addEventListener("keydown", e => {
  const typing = e.target.closest && e.target.closest("input, textarea, select, [contenteditable]");
  if (typing || e.metaKey || e.ctrlKey || e.altKey || !$("#pal").hidden) return;
  if (KEYS[e.key]) { e.preventDefault(); e.stopImmediatePropagation(); location.hash = KEYS[e.key]; return; }
  if (e.key === "t" || e.key === "T") { e.preventDefault(); e.stopImmediatePropagation(); $("#modeBtn").click(); return; }
  if ((e.key === "j" || e.key === "k") && location.hash.startsWith("#company/")) {
    const ts = D.cos.map(c => c.t), cur = location.hash.split("/")[1], i = ts.indexOf(cur);
    if (i >= 0) { e.preventDefault(); e.stopImmediatePropagation(); location.hash = "#company/" + ts[(i + (e.key === "j" ? 1 : -1) + ts.length) % ts.length] + (location.hash.split("/")[2] ? "/" + location.hash.split("/")[2] : ""); }
  }
}, true);

// ===================== start =====================
const sky = $("#sky"); Web.sky(sky); addEventListener("resize", () => Web.sky(sky));
const modeLabel = () => $$("[data-mode-label]").forEach(s => s.textContent = root.dataset.mode === "dark" ? "Light mode" : "Dark mode");
$("#modeBtn").addEventListener("click", () => { root.dataset.mode = root.dataset.mode === "dark" ? "light" : "dark"; try { localStorage.setItem("crawler.mode", root.dataset.mode); } catch (e) {} modeLabel(); Web.sky(sky); });
modeLabel(); palette();
addEventListener("hashchange", route); route();
// an address like #findings is also an old section's id, and the browser jumps to it once the page has loaded: back to the top
if ("scrollRestoration" in history) history.scrollRestoration = "manual";
addEventListener("load", () => { if (!current?.keepScroll) scrollTo(0, 0); });
})();
