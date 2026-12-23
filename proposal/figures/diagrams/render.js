/*
 * render.js — 構想書概念圖（資訊圖）產生器
 *
 * 每張圖是 figs/<名稱>.js：用 HTML/CSS 排版、SVG 圖示（Tabler，MIT 授權，已抽出在 icons.json），
 * 連接線由瀏覽器量測元素位置後自動繪製。版面寬度 605 px = Word 版心 16 cm（96 dpi），
 * 以 3.125 倍輸出 → 1891 px ≈ 300 dpi。圖中所有數字取自 proposal/build/numbers.json（與正文同一來源）。
 *
 * 輸出：proposal/figures/manual/<名稱>.png（Word 自動嵌入）＋ .pdf（向量，論文用）
 * 用法：node proposal/figures/diagrams/render.js [名稱 ...]
 * 需求：playwright（雲端已預裝；實驗室不需要重跑，PNG 已隨專案提供）
 */
const fs = require("fs");
const path = require("path");

let chromium;
for (const p of ["playwright", "/opt/npm-tools/node_modules/playwright"]) {
  try { ({ chromium } = require(p)); break; } catch (e) { /* 試下一個 */ }
}
if (!chromium) { console.error("需要 playwright（npm i playwright）"); process.exit(1); }

const HERE = __dirname;
const OUT = path.join(HERE, "..", "manual");
const ICONS = JSON.parse(fs.readFileSync(path.join(HERE, "icons.json"), "utf8"));
const NUM = JSON.parse(fs.readFileSync(path.join(HERE, "..", "..", "build", "numbers.json"), "utf8"));
const W = 605;                 // 16 cm @ 96 dpi
const DSF = 1890 / W;          // ≈ 3.124 → 300 dpi

const N = (k) => {
  if (!(k in NUM)) throw new Error("numbers.json 沒有 " + k + "（先跑 python3 proposal/numbers.py）");
  return NUM[k].display;
};

// 色彩（與 journal.py 一致；概念圖另加遙測紫、平台深藍）
const C = {
  ink: "#1f2328", ink2: "#57606a", ink3: "#8c959f", line: "#d0d7de", panel: "#f6f8fa",
  ow: "#2a78d6", sl: "#eb6834", d2d: "#199e70", ground: "#8c8c8c",
  rs: "#7c5cd6", pos: "#0e7490", nav: "#1f3a5f", navT: "#e9eff6",
  red: "#d62f2f", amber: "#eda100", rej: "#3d3d3d",
};

function icon(name, o = {}) {
  const ic = ICONS[name];
  if (!ic) throw new Error("沒有圖示 " + name);
  const s = o.size || 14, col = o.color || "currentColor";
  const attr = ic.stroke
    ? `fill="none" stroke="${col}" stroke-width="${o.sw || 1.8}" stroke-linecap="round" stroke-linejoin="round"`
    : `fill="${col}"`;
  return `<svg class="ic" width="${s}" height="${s}" viewBox="${ic.vb}" ${attr} style="${o.style || ""}">${ic.body}</svg>`;
}

const CSS = `
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: #fff; }
body { font-family: "Noto Sans CJK TC", "Noto Sans CJK HK", sans-serif; color: ${C.ink}; font-size: 10.5px; line-height: 1.32;
  -webkit-font-smoothing: antialiased; font-kerning: normal; }
#fig { width: ${W}px; position: relative; padding: 6px 4px; background: #fff; }
#wires { position: absolute; left: 0; top: 0; pointer-events: none; overflow: visible; z-index: 5; }
.wlabel { z-index: 6; }
.ic { display: inline-block; vertical-align: -0.18em; flex: none; }
b, .b { font-weight: 700; }
.m { font-weight: 500; }
.s { font-size: 9.5px; color: ${C.ink2}; }
.xs { font-size: 9px; color: ${C.ink2}; }
.num { font-family: "Noto Sans CJK TC", sans-serif; font-weight: 700; letter-spacing: -0.01em; }
.row { display: flex; align-items: center; }
.col { display: flex; flex-direction: column; }
.chip { display: inline-flex; align-items: center; gap: 4px; padding: 3px 7px 3px 6px; border: 1px solid ${C.line};
  border-radius: 5px; background: #fff; white-space: nowrap; font-size: 10px; }
.pill { display: inline-block; padding: 0 5px; border-radius: 8px; font-size: 8.5px; line-height: 13px; font-weight: 500; white-space: nowrap; }
.badge { display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; flex: none; }
.card { border: 1px solid ${C.line}; border-radius: 7px; background: #fff; }
.lbl { font-size: 9px; letter-spacing: 0.08em; color: ${C.ink2}; font-weight: 500; }
.wlabel { position: absolute; font-size: 8.8px; color: ${C.ink2}; background: #fff; padding: 0 3px; white-space: nowrap;
  transform: translate(-50%, -50%); line-height: 12px; border-radius: 3px; }
`;

// 連接線：在瀏覽器內量測 [data-id] 元素並畫線
const WIRE_JS = `
(function () {
  const fig = document.getElementById('fig');
  const R0 = fig.getBoundingClientRect();
  const svg = document.getElementById('wires');
  svg.setAttribute('width', R0.width); svg.setAttribute('height', R0.height);
  const NS = 'http://www.w3.org/2000/svg';
  const defs = document.createElementNS(NS, 'defs'); svg.appendChild(defs);
  const marks = {};
  function marker(color, w) {
    const k = color + w; if (marks[k]) return marks[k];
    const id = 'm' + Object.keys(marks).length;
    const m = document.createElementNS(NS, 'marker');
    m.setAttribute('id', id); m.setAttribute('viewBox', '0 0 10 10'); m.setAttribute('refX', '8.6'); m.setAttribute('refY', '5');
    m.setAttribute('markerWidth', 6.2); m.setAttribute('markerHeight', 6.2); m.setAttribute('orient', 'auto-start-reverse');
    m.setAttribute('markerUnits', 'userSpaceOnUse');
    m.setAttribute('markerWidth', 7 + w); m.setAttribute('markerHeight', 7 + w);
    const p = document.createElementNS(NS, 'path'); p.setAttribute('d', 'M1,1.2 L9,5 L1,8.8 L2.6,5 Z'); p.setAttribute('fill', color);
    m.appendChild(p); defs.appendChild(m); marks[k] = id; return id;
  }
  function rect(id) {
    const e = document.querySelector('[data-id="' + id + '"]');
    if (!e) throw new Error('no element ' + id);
    const r = e.getBoundingClientRect();
    return { x: r.left - R0.left, y: r.top - R0.top, w: r.width, h: r.height };
  }
  function anchor(r, side, f) {
    if (f === undefined) f = 0.5;
    if (side === 'r') return [r.x + r.w, r.y + r.h * f];
    if (side === 'l') return [r.x, r.y + r.h * f];
    if (side === 't') return [r.x + r.w * f, r.y];
    if (side === 'b') return [r.x + r.w * f, r.y + r.h];
    return [r.x + r.w / 2, r.y + r.h / 2];
  }
  function rounded(pts, rad) {
    let d = 'M' + pts[0][0] + ',' + pts[0][1];
    for (let i = 1; i < pts.length - 1; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], [x2, y2] = pts[i + 1];
      const l1 = Math.hypot(x1 - x0, y1 - y0), l2 = Math.hypot(x2 - x1, y2 - y1);
      const r = Math.min(rad, l1 / 2, l2 / 2);
      const ax = x1 - (x1 - x0) / (l1 || 1) * r, ay = y1 - (y1 - y0) / (l1 || 1) * r;
      const bx = x1 + (x2 - x1) / (l2 || 1) * r, by = y1 + (y2 - y1) / (l2 || 1) * r;
      d += ' L' + ax + ',' + ay + ' Q' + x1 + ',' + y1 + ' ' + bx + ',' + by;
    }
    const L = pts[pts.length - 1]; d += ' L' + L[0] + ',' + L[1];
    return d;
  }
  (window.LINKS || []).forEach(function (L) {
    const a = anchor(rect(L.a), L.from || 'r', L.fa), b = anchor(rect(L.b), L.to || 'l', L.fb);
    const ga = L.gap === undefined ? 2 : L.gap;
    const off = { r: [ga, 0], l: [-ga, 0], t: [0, -ga], b: [0, ga] };
    const oa = off[L.from || 'r'] || [0, 0], ob = off[L.to || 'l'] || [0, 0];
    a[0] += oa[0]; a[1] += oa[1]; b[0] += ob[0]; b[1] += ob[1];
    if (L.alignx) b[0] = a[0];
    if (L.aligny) b[1] = a[1];
    let pts;
    const route = L.route || 'straight';
    if (route === 'straight') pts = [a, b];
    else if (route === 'hv') pts = [a, [b[0], a[1]], b];
    else if (route === 'vh') pts = [a, [a[0], b[1]], b];
    else if (route === 'hvh') { const mx = L.mid !== undefined ? L.mid : (a[0] + b[0]) / 2; pts = [a, [mx, a[1]], [mx, b[1]], b]; }
    else if (route === 'vhv') { const my = L.mid !== undefined ? L.mid : (a[1] + b[1]) / 2; pts = [a, [a[0], my], [b[0], my], b]; }
    const p = document.createElementNS(NS, 'path');
    const w = L.w || 1.1, col = L.color || '#8c959f';
    if (L.curve) {
      const dx = (b[0] - a[0]) * 0.5, dy = (b[1] - a[1]) * 0.5;
      const c1 = (L.from === 't' || L.from === 'b') ? [a[0], a[1] + dy] : [a[0] + dx, a[1]];
      const c2 = (L.to === 't' || L.to === 'b') ? [b[0], b[1] - dy] : [b[0] - dx, b[1]];
      p.setAttribute('d', 'M' + a + ' C' + c1 + ' ' + c2 + ' ' + b);
    } else p.setAttribute('d', rounded(pts, L.radius === undefined ? 5 : L.radius));
    p.setAttribute('fill', 'none'); p.setAttribute('stroke', col); p.setAttribute('stroke-width', w);
    p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
    if (L.dash) p.setAttribute('stroke-dasharray', L.dash === true ? '3.5 2.5' : L.dash);
    if (L.arrow !== 'none') p.setAttribute('marker-end', 'url(#' + marker(col, w) + ')');
    if (L.arrow === 'both') p.setAttribute('marker-start', 'url(#' + marker(col, w) + ')');
    svg.appendChild(p);
    if (L.label) {
      const t = L.lpos === undefined ? 0.5 : L.lpos;
      const len = p.getTotalLength(), q = p.getPointAtLength(len * t);
      const d = document.createElement('div'); d.className = 'wlabel'; d.innerHTML = L.label;
      d.style.left = (q.x + (L.ldx || 0)) + 'px'; d.style.top = (q.y + (L.ldy || 0)) + 'px';
      if (L.lcolor) d.style.color = L.lcolor;
      fig.appendChild(d);
    }
  });
})();
`;

function page(body, links) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>${CSS}</style></head><body>
<div id="fig"><svg id="wires"></svg>${body}</div>
<script>window.LINKS = ${JSON.stringify(links || [])};</script></body></html>`;
}

async function main() {
  const figDir = path.join(HERE, "figs");
  const all = fs.readdirSync(figDir).filter((f) => f.endsWith(".js") && !f.startsWith("_")).map((f) => f.replace(/\.js$/, ""));
  const want = process.argv.slice(2).length ? process.argv.slice(2) : all;
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: W + 20, height: 800 }, deviceScaleFactor: DSF });
  const pg = await ctx.newPage();
  for (const name of want) {
    const mod = require(path.join(figDir, name + ".js"));
    const { body, links } = mod({ N, icon, C });
    await pg.setContent(page(body, links), { waitUntil: "load" });
    await pg.evaluate(() => document.fonts.ready);
    await pg.addScriptTag({ content: WIRE_JS });
    const el = await pg.$("#fig");
    const box = await el.boundingBox();
    await el.screenshot({ path: path.join(OUT, name + ".png"), omitBackground: false });
    await pg.addStyleTag({ content: `@page { size: ${W + 8}px ${Math.ceil(box.height) + 2}px; margin: 0 } body { margin: 0 }` });
    await pg.pdf({ path: path.join(OUT, name + ".pdf"), width: `${W + 8}px`, height: `${Math.ceil(box.height) + 2}px`, printBackground: true });
    const cm = (box.height / 96 * 2.54).toFixed(1);
    console.log(`  [概念圖] ${name.padEnd(16)} → proposal/figures/manual/${name}.png（16 × ${cm} cm）`);
  }
  await browser.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
