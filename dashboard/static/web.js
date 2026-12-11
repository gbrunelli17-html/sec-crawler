/* dashboard/static/web.js: the spider's web, the night sky and the glowing line (docs/design-system.md).
   Plain canvas drawing, no libraries. Every page that draws a web uses these, so they all look alike.
   Motion: a web "spins itself in" once (spokes, then the spiral) unless the computer asks for reduced motion
   (or the address has ?still, used for screenshots), when it is drawn finished straight away. */
const Web = (() => {
  const STILL = new URLSearchParams(location.search).has("still");
  const REDUCE = STILL || matchMedia("(prefers-reduced-motion: reduce)").matches;
  const css = () => getComputedStyle(document.documentElement);

  // a canvas sized to its box, sharp on retina screens; returns the 2-D context and the size in CSS pixels
  function fit(canvas) {
    const d = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    canvas.width = W * d; canvas.height = H * d; const c = canvas.getContext("2d"); c.scale(d, d);
    return { c, W, H };
  }

  // One orb web. o: cx, cy, R (pixels), spokes, rings, rot (radians), tilt (1 = face on, 0.3 = lying down),
  // tint ("r g b"; empty = the mode's silk), seed (same seed, same web), t (0-1, how much is spun),
  // labels (one per spoke), drops [{spoke, at (0-1 out from the hub), colour, r, data}], alpha.
  // Returns { hits: drops with their screen positions (for hover), at(spoke, fraction): a point on the web }.
  function draw(c, o) {
    const st = css(), glow = +st.getPropertyValue("--glow"), silk = o.tint || st.getPropertyValue("--silk").trim();
    const n = o.spokes, t = o.t ?? 1, A = o.alpha ?? 1, tilt = o.tilt ?? 1, rot = o.rot || 0;
    let s = o.seed || 3; const rnd = () => (s = (s * 48271) % 2147483647) / 2147483647;   // seeded: no two webs alike, each one stable
    const ang = [...Array(n)].map((_, i) => -Math.PI / 2 + rot + i * 2 * Math.PI / n + (rnd() - .5) * .18);
    const len = ang.map(() => o.R * (.9 + rnd() * .12));
    const at = (i, f) => [o.cx + Math.cos(ang[i]) * len[i] * f, o.cy + Math.sin(ang[i]) * len[i] * f * tilt];
    c.save(); c.lineCap = "round"; c.shadowColor = `rgb(${silk} / ${.9 * A})`; c.shadowBlur = glow;
    const spokesT = Math.min(1, t / .35), spiralT = Math.max(0, (t - .3) / .7);
    // three anchor threads out toward the edges
    c.strokeStyle = `rgb(${silk} / ${.22 * A})`; c.lineWidth = .8;
    [0, Math.floor(n / 3), Math.floor(2 * n / 3)].forEach(i => { const [x, y] = at(i, 1), [ex, ey] = at(i, 3.2);
      c.beginPath(); c.moveTo(x, y); c.lineTo(x + (ex - x) * spokesT, y + (ey - y) * spokesT); c.stroke(); });
    // the spokes
    c.strokeStyle = `rgb(${silk} / ${.55 * A})`; c.lineWidth = 1.1;
    ang.forEach((_, i) => { const [x, y] = at(i, spokesT); c.beginPath(); c.moveTo(o.cx, o.cy); c.lineTo(x, y); c.stroke(); });
    // the capture spiral: one thread, each span sagging toward the hub like real silk
    const steps = (o.rings || 9) * n, shown = Math.floor(steps * spiralT);
    c.strokeStyle = `rgb(${silk} / ${.42 * A})`; c.lineWidth = .75; c.beginPath();
    for (let k = 0; k <= shown; k++) {
      const [x, y] = at(k % n, .16 + .8 * (k / steps));
      if (!k) { c.moveTo(x, y); continue; }
      const [px, py] = at((k - 1) % n, .16 + .8 * ((k - 1) / steps)), mx = (x + px) / 2, my = (y + py) / 2;
      c.quadraticCurveTo(mx + (o.cx - mx) * .1, my + (o.cy - my) * .1, x, y);
    }
    c.stroke();
    c.fillStyle = `rgb(${silk} / ${.85 * A})`; c.beginPath(); c.arc(o.cx, o.cy, 2.2, 0, 7); c.fill();
    c.shadowBlur = 0;
    if (o.labels && t >= 1) {
      c.font = "12.5px " + st.getPropertyValue("--font"); c.fillStyle = st.getPropertyValue("--muted"); c.globalAlpha = A;
      o.labels.forEach((lab, i) => { const [x, y] = at(i, 1.1), cs = Math.cos(ang[i]);
        c.textAlign = Math.abs(cs) < .2 ? "center" : cs > 0 ? "left" : "right"; c.fillText(lab, x, y + 4); });
      c.globalAlpha = 1;
    }
    // dew drops: the colour says up or down; the hover label carries the sign, so colour is never alone
    const hits = [];
    if (o.drops && t >= 1) o.drops.forEach(dp => {
      const [x, y] = at(dp.spoke % n, dp.at);
      c.globalAlpha = A; c.shadowColor = dp.colour; c.shadowBlur = glow ? 10 : 0; c.fillStyle = dp.colour;
      c.beginPath(); c.arc(x, y, dp.r || 4.5, 0, 7); c.fill(); c.shadowBlur = 0;
      c.strokeStyle = st.getPropertyValue("--bg"); c.lineWidth = 1.5; c.stroke(); c.globalAlpha = 1;
      hits.push({ x, y, dp });
    });
    c.restore();
    return { hits, at };
  }

  // Run paint(c, W, H, t) with t going 0 to 1 over `ms` (or straight to 1), then again on every resize and on a
  // dark/light switch. Returns { stop, redo }.
  function spin(canvas, paint, ms = 2200) {
    let start = null, alive = true;
    const frame = now => {
      if (!alive || !canvas.isConnected) return; if (start === null) start = now;
      const t = REDUCE ? 1 : Math.min(1, (now - start) / ms), g = fit(canvas);
      if (g.W) paint(g.c, g.W, g.H, t); if (t < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
    const redo = () => { if (!alive || !canvas.isConnected) return; const g = fit(canvas); if (g.W) paint(g.c, g.W, g.H, 1); };
    const ro = new ResizeObserver(redo); ro.observe(canvas);
    const mo = new MutationObserver(redo); mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-mode"] });
    return { stop: () => { alive = false; ro.disconnect(); mo.disconnect(); }, redo };
  }

  // a glowing line through a list of values, from x0 to x1, centred on yMid, amp pixels tall
  function line(c, vals, x0, x1, yMid, amp, silk, glow) {
    const lo = Math.min(...vals), hi = Math.max(...vals);
    c.save(); c.shadowColor = `rgb(${silk})`; c.shadowBlur = glow * 2; c.strokeStyle = `rgb(${silk} / .75)`; c.lineWidth = 1.4; c.beginPath();
    vals.forEach((v, i) => { const x = x0 + (x1 - x0) * i / (vals.length - 1), y = yMid + amp / 2 - (v - lo) / (hi - lo || 1) * amp; i ? c.lineTo(x, y) : c.moveTo(x, y); });
    c.stroke(); c.restore();
  }

  // the night sky behind every page: two soft gray clouds and ~460 still stars (dark mode only; CSS hides it in light)
  function sky(canvas) {
    const { c, W, H } = fit(canvas);
    let s = 42; const rnd = () => (s = (s * 48271) % 2147483647) / 2147483647;
    [[.72, .38, .55, "120,124,132", .11], [.18, .8, .4, "110,104,130", .07]].forEach(([x, y, r, col, a]) => {
      const g = c.createRadialGradient(W * x, H * y, 0, W * x, H * y, W * r);
      g.addColorStop(0, `rgba(${col},${a})`); g.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = g; c.fillRect(0, 0, W, H); });
    for (let i = 0; i < 460; i++) {
      const x = rnd() * W, y = rnd() * H, big = rnd() > .985;
      c.fillStyle = `rgba(235,238,242,${(big ? .9 : .14 + rnd() * .45).toFixed(2)})`;
      c.beginPath(); c.arc(x, y, big ? 1.4 : rnd() * .9 + .2, 0, 7); c.fill();
    }
  }

  return { STILL, REDUCE, fit, draw, spin, line, sky };
})();
