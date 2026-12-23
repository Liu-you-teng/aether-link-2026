/* AETHER-LINK 穹頂鏈 指揮艙 — 靜態展示頁（資料由 dashboard/export_data.py 產生於 data/bundle.js）
 * 指揮官六步驟：選取七股 → 衛星鏈路可用率 → 讀取災變證書 → 比較派遣方案 → 核准調度 → 可稽核紀錄
 * 驗證情境：正常通過、竄改被拒、重放被拒、證據不足保留待確認
 */
(() => {
  "use strict";
  const D = window.AL;
  if (!D) { document.body.innerHTML = "<p style='padding:40px;font-size:20px'>找不到 data/bundle.js，請先執行 python3 dashboard/export_data.py</p>"; return; }
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const N = (k) => (D.num[k] ? D.num[k].d : "—");
  const NV = (k) => (D.num[k] ? D.num[k].v : null);
  const stage = $("#stage");

  // ---------- 圖示（Tabler，MIT；由 export_data.py 帶入） ----------
  function ic(name, size = 18, color = "currentColor", sw = 1.9) {
    const i = D.icons[name];
    if (!i) return "";
    const a = i.stroke ? `fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"` : `fill="${color}"`;
    return `<svg class="ic" width="${size}" height="${size}" viewBox="${i.vb}" ${a}>${i.body}</svg>`;
  }
  const TAG = { real: "真實", meas: "實測", sim: "模擬", chain: "本地測試鏈" };
  const tags = (...ks) => `<span class="tags">${ks.map((k) => `<span class="tag ${k}">${TAG[k]}</span>`).join("")}</span>`;

  // ---------- 舞台等比縮放 ----------
  let SCALE = 1;
  function fit() {
    SCALE = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transform = `scale(${SCALE})`;
  }
  addEventListener("resize", fit); fit();

  // ---------- 狀態 ----------
  const STEPS = [
    { k: 0, name: "事件通報" }, { k: 1, name: "選取區域" }, { k: 2, name: "鏈路可用率" }, { k: 3, name: "災變證書" },
    { k: 4, name: "派遣方案" }, { k: 5, name: "核准調度" }, { k: 6, name: "稽核紀錄" },
  ];
  const CLOCK = {
    0: ["2025/07/06 23:40", "颱風登陸　+00:00"], 1: ["2025/07/07 00:50", "登陸後 +01:10"], 2: ["2025/07/07 01:00", "登陸後 +01:20"],
    3: ["2025/07/08 18:01", "登陸後 +42:21　Sentinel-1 過境"], V: ["2025/07/08 18:05", "登陸後 +42:25"],
    4: ["2025/07/08 18:30", "登陸後 +42:50"], 5: ["2025/07/08 18:35", "登陸後 +42:55"], 6: ["2025/07/08 18:36", "登陸後 +42:56"],
  };
  const S = { step: 0, sub: "A", layer: true, approved: false, used: new Set(), trail: [], flipped: -1, tampered: false, auditHash: "" };
  const log = (msg) => { S.trail.push({ t: CLOCK[S.step][0].slice(11), m: msg }); };

  // ---------- 頁首、頁尾 ----------
  $("#brandMark").innerHTML = ic("sat", 30, "#0b2e5a", 1.8);
  $("#chipEvent").innerHTML = `${ic("hurricane", 17, "#fff")}<b>情境</b>2025 丹娜絲颱風・嘉南沿海`;
  $("#chipRole").innerHTML = `${ic("govt", 17, "#fff")}<b>使用者</b>電信網管中心／NCC 協調窗口`;
  $("#chipChain").innerHTML = `${ic("chain", 17, "#fff")}<b>鏈</b>本地測試鏈（Foundry）`;
  $("#footer").innerHTML = `
    <span class="kpi">黃燈授權 <b>0 小時</b><span class="arrow">｜人工宣布</span><b>${N("p0_latency")}</b></span>
    <span class="kpi">謊報接受 <b>${N("p2_fraud")}</b><span class="arrow">｜只信自報</span><b>${N("p1_fraud")}</b></span>
    <span class="kpi">行動車白跑 <b>${N("e3_claim_waste")}</b><span class="arrow">→</span><b>${N("e3_ver_waste")}</b></span>
    <span class="kpi">零知識證明 <b>${N("s13_zk")}</b> 與參考判定一致</span>
    <span class="kpi">合約測試 <b>${N("chain_tests")}</b></span>
    <span class="right">${tags("real", "meas", "sim", "chain")}<span class="small" style="margin-left:8px">按 H 看操作說明</span></span>`;

  // ---------- 流程列 ----------
  const nav = $("#steps");
  nav.innerHTML = STEPS.map((s) => `<div class="step" data-k="${s.k}"><span class="n">${s.k}</span>${s.name}</div>`).join("")
    + `<div class="sp"></div><div class="step verify" data-k="V"><span class="n">${ic("shield", 17)}</span>驗證情境（三種）</div>`;
  nav.addEventListener("click", (e) => { const el = e.target.closest(".step"); if (el) go(el.dataset.k === "V" ? "V" : +el.dataset.k); });

  // =====================================================================
  // 地圖（SVG；座標：x = (經度 − 120°) × KX、y = (23.5° − 緯度) × KY）
  // =====================================================================
  const KY = 1000, KX = KY * Math.cos(23.25 * Math.PI / 180);
  const X = (lon) => (lon - 120.0) * KX, Y = (lat) => (23.5 - lat) * KY;
  const svg = $("#map");
  const NS = "http://www.w3.org/2000/svg";
  const B = D.sar.bounds, F = D.focus;
  const VIEW = {
    all: [X(B.lon0) - 160, Y(23.50), 470, 500],
    focus: [X(F.lon0), Y(F.lat1), X(F.lon1) - X(F.lon0), Y(F.lat0) - Y(F.lat1)],
  };
  const inFocus = (c) => c.lat > F.lat0 && c.lat < F.lat1 && c.lon > F.lon0 && c.lon < F.lon1;
  const CERT = D.packet.cellId;
  const certCell = D.sar.cells.find((c) => c.id === CERT) || { lat: 23.08, lon: 120.12, d2: 72.44 };
  const STATIONS = [ // 模擬：七股的三家業者基地台（展示用位置）
    { id: "A", name: "業者 A", lat: 23.098, lon: 120.142 }, { id: "B", name: "業者 B", lat: 23.128, lon: 120.153 },
    { id: "C", name: "業者 C", lat: 23.163, lon: 120.150 }];
  // 派遣方案目標（皆取自 16 份丹娜絲真實零知識證明）：
  //   方案 B＝七股內證明通過（紅燈證書）的網格；方案 A＝宣稱嚴重、但證明判定「未顯著」的網格（宣稱為模擬）
  const cellById = Object.fromEntries(D.sar.cells.map((c) => [c.id, c]));
  const focusCells = D.sar.cells.filter(inFocus);
  const zkCells = D.zk.map((z) => ({ ...z, ...(cellById[z.id] || {}) })).filter((c) => c.lat && inFocus(c));
  const planB = zkCells.filter((c) => c.ok && c.expect).sort((a, b) => b.d2 - a.d2);
  const planA = (() => {
    const pool = zkCells.filter((c) => !c.expect), out = [];
    for (const c of pool) { if (out.every((o) => Math.hypot(o.lat - c.lat, o.lon - c.lon) > 0.022)) out.push(c); if (out.length === 4) break; }
    return out;
  })();
  // 固定螢幕大小的標記：群組以 data-x/y 定位，縮放時套用 scale(每像素的使用者單位)
  function fixed(lon, lat, parent) { const g = el("g", { class: "fx" }, parent); g.dataset.x = X(lon); g.dataset.y = Y(lat); placeFixed(g); return g; }
  let UPP = 0.5;
  function placeFixed(g) { g.setAttribute("transform", `translate(${g.dataset.x},${g.dataset.y}) scale(${UPP})`); }
  function updateScale() {
    const r = svg.getBoundingClientRect(); if (!r.width) return;
    UPP = Math.max(vbNow[2] / (r.width / SCALE), vbNow[3] / (r.height / SCALE));
    $$("g.fx", svg).forEach(placeFixed);
  }
  function el(tag, attrs = {}, parent = svg) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    parent.appendChild(e); return e;
  }
  function buildMap() {
    svg.innerHTML = "";
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    el("rect", { x: -400, y: -400, width: 1400, height: 1400, fill: "#e4ecf4" });
    const g0 = el("g");
    for (let lon = 119.8; lon <= 120.45; lon += 0.05) el("line", { x1: X(lon), x2: X(lon), y1: -400, y2: 1000, class: "grat" }, g0);
    for (let lat = 22.9; lat <= 23.6; lat += 0.05) el("line", { x1: -400, x2: 1000, y1: Y(lat), y2: Y(lat), class: "grat" }, g0);
    for (let lat = 23.05; lat <= 23.46; lat += 0.1) {
      const t = el("text", { x: 6, y: 4, class: "gratlabel" }, fixed(B.lon1, lat, g0)); t.textContent = lat.toFixed(2) + "°N";
    }
    const geo = { x: X(B.lon0), y: Y(B.lat1), width: X(B.lon1) - X(B.lon0), height: Y(B.lat0) - Y(B.lat1), preserveAspectRatio: "none" };
    el("image", { href: D.sar.img_pre || D.sar.img, id: "imgPre", ...geo });
    el("image", { href: D.sar.img, id: "imgPost", class: "postimg", ...geo });
    el("rect", { x: X(B.lon0), y: Y(B.lat1), width: X(B.lon1) - X(B.lon0), height: Y(B.lat0) - Y(B.lat1), fill: "none", stroke: "rgba(11,46,90,.35)", "stroke-width": 0.6, "stroke-dasharray": "2 1.5" });
    el("rect", { id: "focusBox", x: X(F.lon0), y: Y(F.lat1), width: X(F.lon1) - X(F.lon0), height: Y(F.lat0) - Y(F.lat1), rx: 2, class: "focusbox" });
    const gc = el("g", { id: "cells" });
    for (const c of D.sar.cells) {
      const r = el("rect", { x: X(c.lon - 0.005), y: Y(c.lat + 0.005), width: X(c.lon + 0.005) - X(c.lon - 0.005), height: Y(c.lat - 0.005) - Y(c.lat + 0.005), class: "cell" }, gc);
      r.dataset.id = c.id;
      if (c.pass) r.classList.add(c.e && c.e[0] < 0 ? "dark" : "bright");
      const t = document.createElementNS(NS, "title"); t.textContent = `${c.id}　d² = ${c.d2}${c.pass ? "（顯著變化）" : ""}`; r.appendChild(t);
    }
    const gd = el("g", { id: "districts" });
    for (const [name, lat, lon] of D.districts) {
      if (name === "布袋") continue;                     // 與登陸點標籤重疊，改由登陸點標示
      const g = fixed(lon, lat, gd);
      el("circle", { r: 4, fill: "#0b2e5a", stroke: "#fff", "stroke-width": 1.5 }, g);
      const t = el("text", { x: 8, y: 5, class: "dlabel" }, g); t.textContent = name;
    }
    const [llon, llat] = D.event.landfall_lonlat;
    const gl = fixed(llon, llat, el("g", { id: "landfall" }));
    el("circle", { r: 14, fill: "rgba(214,47,47,.15)", stroke: "#d62f2f", "stroke-width": 2 }, gl);
    el("circle", { r: 4, fill: "#d62f2f" }, gl);
    const tl = el("text", { x: 20, y: 6, class: "dlabel big" }, gl); tl.textContent = "布袋　登陸點 07/06 23:40"; tl.setAttribute("fill", "#b42318");
    el("g", { id: "stations" }); el("g", { id: "trucks" }); el("g", { id: "fx" });
  }
  buildMap();

  // viewBox 動畫
  let vbNow = VIEW.all.slice(), vbAnim = null;
  function setView(name, ms = 1100) {
    const to = VIEW[name], from = vbNow.slice(), t0 = performance.now();
    cancelAnimationFrame(vbAnim);
    const ease = (t) => (t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const tick = (now) => {
      const t = Math.min(1, (now - t0) / ms), e = ease(t);
      vbNow = from.map((v, i) => v + (to[i] - v) * e);
      svg.setAttribute("viewBox", vbNow.join(" ")); updateScale();
      if (t < 1) vbAnim = requestAnimationFrame(tick);
    };
    vbAnim = requestAnimationFrame(tick);
    $("#zAll").classList.toggle("pri", name === "all"); $("#zFocus").classList.toggle("pri", name === "focus");
  }
  svg.setAttribute("viewBox", vbNow.join(" ")); requestAnimationFrame(updateScale); addEventListener("resize", () => setTimeout(updateScale, 50));
  $("#zAll").onclick = () => setView("all");
  $("#zFocus").onclick = () => setView("focus");
  $("#zLayer").onclick = () => { S.layer = !S.layer; $$("#cells .cell").forEach((r) => r.classList.toggle("hide", !S.layer && !r.classList.contains("red") && !r.classList.contains("yellow"))); $("#zLayer").classList.toggle("pri", S.layer); };
  $("#zLayer").classList.add("pri");

  function cellRect(id) { return $(`#cells .cell[data-id="${id}"]`); }
  function marker(g, lon, lat, icon, color, label, size = 30) {
    const m = fixed(lon, lat, g);
    el("circle", { r: size / 2, fill: "#fff", stroke: color, "stroke-width": 2.5 }, m);
    const i = D.icons[icon], a = size * .62;
    if (i) {
      const s = el("svg", { x: -a / 2, y: -a / 2, width: a, height: a, viewBox: i.vb }, m);
      if (i.stroke) { s.setAttribute("fill", "none"); s.setAttribute("stroke", color); s.setAttribute("stroke-width", 2.1); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); }
      else s.setAttribute("fill", color);
      s.innerHTML = i.body;
    }
    if (label) { const t = el("text", { x: size / 2 + 6, y: 5, class: "dlabel" }, m); t.textContent = label; }
    return m;
  }
  function mapState(k) {
    const gs = $("#stations"), gt = $("#trucks"), fx = $("#fx");
    gs.innerHTML = ""; gt.innerHTML = ""; fx.innerHTML = "";
    $$("#cells .cell").forEach((r) => r.classList.remove("yellow", "red", "plan"));
    $("#focusBox").style.opacity = k === 0 ? 1 : 0.35;
    svg.classList.toggle("post", POST(k));
    $("#landfall").style.opacity = k === 0 ? 1 : 0.5;
    if (k === 0) { setView("all"); return; }
    setView("focus");
    const down = k === 1 || k === 2 || (k === "V" && S.sub === "D");
    for (const s of STATIONS) marker(gs, s.lon, s.lat, down || k === 1 ? "towerOff" : "tower", down ? "#d23a2f" : "#4f5d6f", `${s.name}${down ? " 停機" : ""}`);
    if (k === 1 || k === 2) {
      const near = D.sar.cells.filter((c) => STATIONS.some((s) => Math.abs(s.lat - c.lat) < 0.011 && Math.abs(s.lon - c.lon) < 0.011));
      near.forEach((c) => cellRect(c.id) && cellRect(c.id).classList.add("yellow"));
    }
    if (k === 3 || k === "V" || k >= 4) {
      planB.forEach((c) => { const r = cellRect(c.id); if (r) r.classList.add("red"); });
      const g = fixed(certCell.lon, certCell.lat, fx);
      el("circle", { r: 16, class: "pulse" }, g);
      const t = el("text", { x: -22, y: 6, class: "dlabel", "text-anchor": "end" }, g); t.textContent = `${CERT}　紅燈`;
      t.setAttribute("fill", "#b42318");
    }
    if (k === "V" && S.sub === "D") {
      const s = STATIONS[2], r = D.sar.cells.find((c) => Math.abs(s.lat - c.lat) < 0.006 && Math.abs(s.lon - c.lon) < 0.006);
      if (r && cellRect(r.id)) { cellRect(r.id).classList.add("yellow"); }
    }
    if (k >= 4 && k !== "V") {
      const topA = planA.reduce((a, c) => (c.lat > a.lat ? c : a), planA[0]), topB = planB.reduce((a, c) => (c.lat > a.lat ? c : a), planB[0]);
      planA.forEach((c) => marker(gt, c.lon, c.lat, "truck", "#8592a3", c === topA ? "方案 A（依宣稱）" : "", 26));
      planB.forEach((c) => {
        marker(gt, c.lon, c.lat, "truck", S.approved ? "#1f8a4c" : "#0f5cb8", c === topB ? (S.approved ? "方案 B　已派遣" : "方案 B（依經驗證）") : "", 32);
        const r = cellRect(c.id); if (r) r.classList.add("plan");
      });
    }
  }

  const POST = (k) => k === 3 || k === "V" || k >= 4;   // 雷達過境（07/08 18:01）之後才有變化證據
  function legend(k) {
    const sw = (c, b) => `<span class="sw" style="background:${c};${b ? "border-color:" + b : ""}"></span>`;
    let rows = POST(k) ? `<div class="row">${sw("rgba(194,24,91,.22)", "#c2185b")}雷達顯著變暗（d² ≥ 13.82，0.01° 網格）</div>
      <div class="row">${sw("rgba(42,120,214,.18)", "#1f63c6")}雷達顯著變亮</div>
      <div class="row">${sw("#d62f2f")}${sw("#ed8c21")}變暗成水：已恢復／07-20 仍為水（像素）</div>`
      : `<div class="row">${sw("rgba(255,255,255,0)", "rgba(30,50,80,.4)")}雷達監測網格（0.01°，約 1 公里見方）</div>
      <div class="row">${sw("#a9c6e3")}常態水體（海、魚塭；ESA WorldCover）</div>`;
    if (k >= 1 && k !== 0) rows += `<div class="row">${sw("rgba(242,183,5,.55)", "#b98a00")}黃燈：停機回報，漫遊已授權</div>`;
    if (k === 3 || k === "V" || k >= 4) rows += `<div class="row">${sw("rgba(214,47,47,.75)", "#8f1010")}紅燈：證據確認，可結算</div>`;
    if (k >= 4 && k !== "V") rows += `<div class="row">${ic("truck", 16, "#0f5cb8")}方案 B：紅燈證書網格　${ic("truck", 16, "#8592a3")}方案 A：宣稱嚴重、證明判定未顯著</div>`;
    $("#legend").innerHTML = rows + (POST(k) ? `<div class="src">底圖：Copernicus Sentinel-1 升軌 VV，2025-07-08（登陸後 42 小時）；網格判定為本隊 S13 實測</div>`
      : `<div class="src">底圖：Copernicus Sentinel-1 升軌 VV，2025-06-26（颱風前）；下一次過境 07/08 18:01</div>`);
  }

  // =====================================================================
  // 小工具：CRC-32、SHA-256、封包
  // =====================================================================
  const CRC_T = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  function crc32(bytes) { let c = 0xFFFFFFFF; for (const b of bytes) c = CRC_T[(c ^ b) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
  function sha256(str) {
    const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
      0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152,
      0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb,
      0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c,
      0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
    const bytes = new TextEncoder().encode(str), l = bytes.length, nb = ((l + 9 + 63) >> 6) << 6, m = new Uint8Array(nb);
    m.set(bytes); m[l] = 0x80; const bits = l * 8; for (let i = 0; i < 4; i++) m[nb - 1 - i] = (bits >>> (8 * i)) & 0xff;
    let h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const w = new Uint32Array(64), r = (x, n) => (x >>> n) | (x << (32 - n));
    for (let o = 0; o < nb; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = (m[o + 4 * i] << 24) | (m[o + 4 * i + 1] << 16) | (m[o + 4 * i + 2] << 8) | m[o + 4 * i + 3];
      for (let i = 16; i < 64; i++) { const s0 = r(w[i - 15], 7) ^ r(w[i - 15], 18) ^ (w[i - 15] >>> 3), s1 = r(w[i - 2], 17) ^ r(w[i - 2], 19) ^ (w[i - 2] >>> 10); w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0; }
      let [a, b, c, d, e, f, g, hh] = h;
      for (let i = 0; i < 64; i++) {
        const t1 = (hh + (r(e, 6) ^ r(e, 11) ^ r(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0, t2 = ((r(a, 2) ^ r(a, 13) ^ r(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
        hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      h = h.map((v, i) => (v + [a, b, c, d, e, f, g, hh][i]) | 0);
    }
    return h.map((v) => (v >>> 0).toString(16).padStart(8, "0")).join("");
  }
  const PKT = Uint8Array.from(D.packet.hex.match(/../g).map((x) => parseInt(x, 16)));
  const fieldOf = (i) => D.packet.fields.findIndex(([, a, b]) => i >= a && i < b);
  function packetHTML(bytes, flip = -1, only1 = false) {
    const seg = D.packet.sms_payload, parts = only1 ? [[0, seg]] : [[0, seg], [seg, bytes.length]];
    const cols = ["#dbe7f7", "#d7efe3", "#fbe9c8", "#e6defa", "#f3d9e6", "#dcecf3", "#e9e9e9", "#f8d4cf"];
    const box = ([a, b], i) => `<div class="sms"><div class="h"><b>簡訊 ${i + 1}／2</b><span>${b - a} 位元組（8 位元二進位）</span></div><div class="bytes">${
      [...bytes.slice(a, b)].map((v, j) => `<span class="f${fieldOf(a + j)}${a + j === flip ? " flip" : ""}">${v.toString(16).padStart(2, "0")}</span>`).join("")}</div></div>`;
    return `<div class="pkt"${only1 ? ' style="grid-template-columns:1fr"' : ""}>${parts.map(box).join("")}</div>
      <div class="fleg">${D.packet.fields.map(([n, a, b], i) => `<span style="--c:${cols[i]}">${n} ${b - a}</span>`).join("")}</div>`;
  }
  const short = (h, n = 10) => "0x" + h.slice(0, n) + "…" + h.slice(-6);
  const epochDate = (h) => { const d = new Date(h * 3600e3 + 8 * 3600e3); return d.toISOString().slice(0, 16).replace("T", " ").replace(/-/g, "/"); };

  // =====================================================================
  // 面板
  // =====================================================================
  const P = {};
  P[0] = () => `
    <div class="card pcard fade-in">
      <div class="ph">${ic("alert", 24, "#d23a2f")}<h2>事件通報</h2>${tags("real")}</div>
      <div class="alert err">${ic("hurricane", 26, "#d23a2f")}<div><b>${D.event.name}</b><br>2025/07/06 23:40 於${D.event.place}登陸，嘉義、臺南沿海通訊大規模中斷。</div></div>
      <div class="hr"></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
        <div><div class="small">登陸後 21 小時　受損基地台</div><div class="big num">${N("danas_bs_21h")}<span style="font-size:17px"> 座</span></div><div class="muted">待修 ${N("danas_bs_pending_21h")} 座（${N("danas_bs_pending_21h_pct")}）</div></div>
        <div><div class="small">登陸後 60 小時　仍待修</div><div class="big num">${N("danas_bs_pending_60h")}<span style="font-size:17px"> 座</span></div><div class="muted">電力只剩 ${N("danas_power_pending_60h_pct")} 待復電</div></div>
        <div><div class="small">受損集中在嘉義與臺南</div><div class="big num">${N("danas_chianan_pct")}</div><div class="muted">業者公告六區最嚴重：東石、布袋、北門、學甲、將軍、七股</div></div>
        <div><div class="small">跨業者災害漫遊首次啟動</div><div class="big" style="font-size:26px">約一個月後</div><div class="muted">現行門檻須等 3 日</div></div>
      </div>
      <div class="small" style="margin-top:10px">來源：中央災害應變中心第 6、9 報、行政院懶人包、業者公告；本隊逐筆保存原文與檔案雜湊。</div>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("scale", 22, "#0f5cb8")}<h2>缺的不是資源，而是可信的決定</h2></div>
      <table class="t"><tr><th style="width:150px">決策</th><th>現況</th><th>本平台</th></tr>
        <tr><td>這格真的斷了嗎</td><td>業者自報，無法查證</td><td>衛星多源仲裁：黃燈即時、紅燈有證據</td></tr>
        <tr><td>三家同時中斷</td><td>漫遊在物理上無效</td><td>預測下一刻可用的衛星鏈路</td></tr>
        <tr><td>稀缺容量給誰</td><td>先到先得或依宣稱</td><td>只依衛星驗證的優先權</td></tr></table>
      <div style="display:flex;justify-content:flex-end;margin-top:14px"><button class="btn pri big" data-go="1">${ic("map", 20, "#fff")}選取臺南七股</button></div>
    </div>`;

  P[1] = () => {
    const n = focusCells.length, np = focusCells.filter((c) => c.pass).length;
    return `
    <div class="card pcard fade-in">
      <div class="ph">${ic("map", 24, "#0f5cb8")}<h2>${F.name}</h2><span class="sub">沿海魚塭與聚落</span>${tags("real", "sim")}</div>
      <dl class="kv">
        <dt>雷達監測網格</dt><dd class="num">${n} 格（0.01°，約 1 公里見方）</dd>
        <dt>停機回報</dt><dd><span class="light y"><i></i>07/07 00:50　業者 A、B、C 同時中斷</span> <span class="tag sim" style="margin-left:6px">模擬</span></dd>
        <dt>快速層簽章</dt><dd>2-of-3 觀測者簽章 → 黃燈（${N("gas_mark")} gas）</dd>
        <dt>雷達證據</dt><dd>等待 Sentinel-1 過境（下一次：07/08 18:01）</dd>
      </dl>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("gavel", 22, "#0f5cb8")}<h2>四項判定分開進行</h2><span class="sub">漫遊從寬、結算從嚴</span></div>
      <div class="judge">
        <div class="j"><div class="k">地表顯著變化</div><div class="v">待雷達過境</div></div>
        <div class="j y"><div class="k">基地台停機</div><div class="v">黃燈</div></div>
        <div class="j g"><div class="k">漫遊授權</div><div class="v">已開通</div></div>
        <div class="j"><div class="k">費用結算</div><div class="v">待紅燈</div></div>
      </div>
      <div class="alert info" style="margin-top:12px">${ic("clock", 22, "#0f5cb8")}<div>停機回報當下即授權漫遊，不必等 3 日門檻（現行規定：${N("ncc_rule")}）。</div></div>
      <div class="alert warn" style="margin-top:10px">${ic("towerOff", 22, "#b77b00")}<div>但七股三家業者<b>同時中斷</b>，漫遊無網可借：只剩衛星。下一步檢查未來 60 分鐘的衛星鏈路。</div></div>
      <div style="display:flex;justify-content:flex-end;margin-top:12px"><button class="btn pri big" data-go="2">${ic("sat", 20, "#fff")}查看衛星鏈路可用率</button></div>
    </div>`;
  };

  // 鏈路：找出「目前有 OneWeb 頭頂衛星、但 60 分鐘內會出現空窗」的時刻，示範預測式先接後斷
  const V = D.vis, OW = V.ow55, SL = V.sl25;
  const K0 = (() => { for (let k = 6; k < OW.length - 24; k++) { const g = [1, 2, 3, 4, 5].find((j) => OW[k + j] === 0); if (OW[k] > 0 && g >= 2) return k; } return 6; })();
  const GAP = [1, 2, 3, 4, 5].find((j) => OW[K0 + j] === 0) * V.step;
  function linkChart() {
    const w = 610, h = 210, l = 40, r = 12, t = 16, b = 34, k0 = K0 - 6, n = 30;
    const xs = (i) => l + (i / (n - 1)) * (w - l - r);
    const ymax = 4, ys = (v) => t + (1 - Math.min(v, ymax) / ymax) * (h - t - b);
    let s = `<svg class="chart" viewBox="0 0 ${w} ${h}">`;
    s += `<rect x="${xs(6)}" y="${t}" width="${xs(12) - xs(6)}" height="${h - t - b}" fill="#e7f0fb"/>`;
    s += `<text x="${(xs(6) + xs(12)) / 2}" y="${t + 14}" text-anchor="middle" style="font-weight:700;fill:#0f5cb8">未來 60 分鐘</text>`;
    for (let v = 0; v <= ymax; v++) s += `<line x1="${l}" x2="${w - r}" y1="${ys(v)}" y2="${ys(v)}" stroke="#e6ecf3"/><text x="${l - 8}" y="${ys(v) + 4}" text-anchor="end">${v}</text>`;
    let p = ""; for (let i = 0; i < n; i++) { const v = OW[k0 + i]; p += `${i ? "L" : "M"}${xs(i)},${ys(v)} L${xs(i + 1 < n ? i + 1 : i)},${ys(v)} `; }
    s += `<path d="${p}" fill="none" stroke="#2a78d6" stroke-width="2.6"/>`;
    for (let i = 0; i < n; i++) if (OW[k0 + i] === 0) s += `<rect x="${xs(i)}" y="${ys(0) - 7}" width="${xs(i + 1) - xs(i)}" height="7" fill="#d23a2f"/>`;
    s += `<line x1="${xs(6)}" x2="${xs(6)}" y1="${t}" y2="${h - b}" stroke="#0b2e5a" stroke-width="2"/><text x="${xs(6)}" y="${h - b + 16}" text-anchor="middle" style="font-weight:700;fill:#0b2e5a">現在</text>`;
    for (const i of [0, 12, 18, 24]) s += `<text x="${xs(i)}" y="${h - b + 16}" text-anchor="middle">${(i - 6) * V.step > 0 ? "+" : ""}${(i - 6) * V.step} 分</text>`;
    s += `<text x="${l}" y="${h - 2}">OneWeb 仰角 55° 以上可見衛星數（紅色＝頭頂無衛星）</text></svg>`;
    return s;
  }
  P[2] = () => {
    const owAvail = (1 - V.ow_stats["55"].outage_frac) * 100, slAvail = (1 - V.sl_stats["25"].outage_frac) * 100;
    return `
    <div class="card pcard fade-in">
      <div class="ph">${ic("sat", 24, "#0f5cb8")}<h2>衛星鏈路可用率</h2><span class="sub">七股上空</span>${tags("real", "sim")}</div>
      ${linkChart()}
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:6px">
        <div class="j" style="border:1px solid var(--line);border-radius:10px;padding:10px"><div class="small">OneWeb 頭頂可用率（≥55°）</div><div class="big num" style="font-size:28px">${owAvail.toFixed(1)}%</div><div class="small">最長空窗 ${V.ow_stats["55"].longest_gap_min} 分鐘；豪雨中斷 ${N("ow_rain_heavy")}</div></div>
        <div class="j" style="border:1px solid var(--line);border-radius:10px;padding:10px"><div class="small">Starlink（≥25°）可用率</div><div class="big num" style="font-size:28px">${slAvail.toFixed(1)}%</div><div class="small">平均可見 ${V.sl_stats["25"].mean} 顆（臺灣尚未落地）</div></div>
        <div class="j" style="border:1px solid var(--line);border-radius:10px;padding:10px"><div class="small">手機直連衛星</div><div class="big" style="font-size:28px">不怕雨</div><div class="small">2 GHz 豪雨每公里 &lt; 0.01 dB；約 ${N("d2d_rate")}</div></div>
      </div>
      <div class="small" style="margin-top:8px">星座幾何：CelesTrak 真實軌道（${N("tle_date")}）以 SGP4 傳播，「若同等級颱風今天來」；雨衰為模擬。</div>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("route", 22, "#0a8f7a")}<h2>預測式切換建議</h2>${tags("sim")}</div>
      <div class="alert ok">${ic("exchange", 24, "#1f8a4c")}<div>預計 <b>+${GAP} 分鐘</b> OneWeb 頭頂無衛星。<b>現在先接上手機直連衛星，再斷開 OneWeb</b>（先接後斷），不在斷線後才反應。</div></div>
      <table class="t" style="margin-top:10px"><tr><th>每需要衛星的用戶小時</th><th>當下量測反應式</th><th>預測式</th></tr>
        <tr><td>無預警斷線</td><td class="n">${N("r1_forced_react")} 次</td><td class="n" style="color:#1f8a4c">${N("e2_pred")} 次（−${N("e2_cut")}）</td></tr>
        <tr><td>總斷線時間</td><td class="n">${N("r1_out_react")} 分</td><td class="n" style="color:#1f8a4c">${N("r1_out_pred")} 分（−${N("r1_out_cut")}）</td></tr></table>
      <div style="display:flex;justify-content:flex-end;margin-top:12px"><button class="btn pri big" data-go="3">${ic("cert", 20, "#fff")}讀取災變證書</button></div>
    </div>`;
  };

  P[3] = () => {
    const z = D.zk, okN = z.filter((x) => x.ok === x.expect).length, first = z.find((x) => x.id === CERT) || z[0];
    return `
    <div class="card pcard fade-in" style="border-top:5px solid var(--l-red)">
      <div class="ph">${ic("cert", 24, "#d62f2f")}<h2>災變事件證書</h2><span class="sub mono">${CERT}</span>${tags("real", "meas", "chain")}</div>
      <div style="display:grid;grid-template-columns:auto 1fr;gap:6px 16px;align-items:center;margin-bottom:12px;padding:10px 12px;background:#fdf3f2;border-radius:10px">
        <span class="light r"><i></i>紅燈：可結算</span>
        <span class="small" style="color:var(--ink2)">07/07 00:50 黃燈（快速層 2-of-3）→ 07/08 18:01 紅燈（雷達＋零知識證明＋仲裁層 2-of-3）</span>
      </div>
      <dl class="kv">
        <dt>雷達證據</dt><dd>Sentinel-1 ${D.sar.pre} → ${D.sar.post}</dd>
        <dt>統計判定</dt><dd class="num">d² = ${first.d2} ≥ 門檻 ${D.sar.tau}（χ²₂ 0.999）</dd>
        <dt>零知識證明</dt><dd>Groth16 驗證通過；每份產生＋驗證${N("s13_zk_ms")}（實驗室桌機）</dd>
        <dt>批次一致性</dt><dd>${okN}/${z.length} 份真實證明與整數參考判定一致</dd>
        <dt>結算時段</dt><dd class="num">${epochDate(D.packet.epoch)}（epoch ${D.packet.epoch}）</dd>
        <dt>承諾值</dt><dd class="mono" style="font-size:14px">${short(D.packet.commitment, 14)}</dd>
        <dt>鏈上確認</dt><dd>confirmByDamage　${N("gas_dmg")} gas</dd>
      </dl>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("sms", 22, "#0f5cb8")}<h2>${N("pkt")} 證明封包＝兩則簡訊</h2>${tags("meas")}</div>
      ${packetHTML(PKT)}
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px">
        <span class="small">封包內容即實驗室產生的第一份丹娜絲真實證明</span>
        <button class="btn vio big" data-go="V">${ic("shield", 20, "#fff")}驗證情境（三種）</button></div>
    </div>`;
  };

  // ---------- 驗證情境 ----------
  const CASES = {
    A: { name: "① 正常通過", tag: ["meas", "chain"] }, B: { name: "② 竄改被拒", tag: ["meas", "chain"] },
    C: { name: "③ 重放被拒", tag: ["chain"] }, D: { name: "④ 證據不足", tag: ["sim"] },
  };
  P.V = () => `
    <div class="card pcard fade-in" style="border-top:5px solid var(--violet)">
      <div class="ph">${ic("shield", 24, "#6b4bc8")}<h2>驗證情境</h2><span class="sub">閘道與合約如何處理每一種封包</span>${tags(...CASES[S.sub].tag)}</div>
      <div class="subtabs">${Object.entries(CASES).map(([k, c]) => `<div class="subtab${S.sub === k ? " on" : ""}" data-sub="${k}">${c.name}</div>`).join("")}</div>
      <div id="caseBody"></div>
    </div>
    <div class="card pcard fade-in" id="caseSide"></div>`;
  const CHECKS = [
    ["crc", "檢查碼 CRC-32", "瀏覽器即時計算"], ["dec", "解出網格與結算時段", "封包第 3–15 位元組"],
    ["rep", "承諾值未曾使用（防重放）", "合約 commitmentUsed"], ["zk", "零知識證明預驗證", "唯讀呼叫，不花燃料"],
    ["sig", "仲裁層 2-of-3 簽章", "封包簽章＋災區外仲裁者"], ["state", "證書狀態更新", "DECRegistry"],
  ];
  function checklist(st) {
    return `<div class="chk">${CHECKS.map(([k, t, d]) => {
      const s = st[k] || ["", ""]; const cls = s[0], mark = { ok: "✓", bad: "✕", pend: "…", run: "•" }[cls] || "";
      return `<div class="it ${cls}" data-c="${k}"><span class="st">${mark}</span><div>${t}<span class="d">${d}</span></div><div class="r">${s[1] || ""}</div></div>`;
    }).join("")}</div>`;
  }
  async function runChecks(steps, delay = 520) {
    const st = {};
    for (const [k, cls, txt] of steps) {
      st[k] = ["run", ""]; $("#caseChecks").innerHTML = checklist(st); await sleep(delay);
      st[k] = [cls, txt]; $("#caseChecks").innerHTML = checklist(st);
      if (cls === "bad") break;
    }
    return st;
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  function caseView() {
    const body = $("#caseBody"), side = $("#caseSide");
    if (!body) return;
    if (S.sub === "A") {
      body.innerHTML = `<div class="alert info">${ic("sms", 22, "#0f5cb8")}<div>現場觀測者送出 ${N("pkt")} 封包（第一份簽章在封包內），閘道依序檢查。</div></div>
        <div style="margin:10px 0;display:flex;gap:8px"><button class="btn pri" id="runA">${ic("check", 18, "#fff")}送出正常封包</button><span class="small" style="align-self:center">合約測試 test_FullLifecycle</span></div>
        <div id="caseChecks">${checklist({})}</div><div id="caseRes"></div>`;
      side.innerHTML = `<div class="ph">${ic("packet", 22, "#0f5cb8")}<h2>收到的封包</h2>${tags("meas")}</div>
        <dl class="kv"><dt>大小</dt><dd>${N("pkt")}＝兩則 8 位元簡訊（134＋110）</dd><dt>網格／時段</dt><dd class="mono">${CERT}／${D.packet.epoch}</dd>
        <dt>承諾值</dt><dd class="mono" style="font-size:14px">${short(D.packet.commitment, 14)}</dd></dl>`;
      $("#runA").onclick = async () => {
        const c = crc32(PKT.slice(0, 240)), want = (PKT[240] << 24 | PKT[241] << 16 | PKT[242] << 8 | PKT[243]) >>> 0;
        const used = S.used.has(D.packet.commitment);
        const st = await runChecks([
          ["crc", c === want ? "ok" : "bad", "0x" + c.toString(16).padStart(8, "0")],
          ["dec", "ok", CERT],
          ["rep", used ? "bad" : "ok", used ? "已使用" : "未使用"],
          ["zk", "ok", "通過（實測）"], ["sig", "ok", "2／3"], ["state", "ok", "紅燈"],
        ]);
        if (!used) S.used.add(D.packet.commitment);
        const ok = Object.values(st).every((x) => x[0] === "ok");
        $("#caseRes").innerHTML = ok ? `<div class="alert ok" style="margin-top:10px">${ic("check", 22, "#1f8a4c")}<div><b>通過</b>：證書 ${CERT} 推進為紅燈；閘道支付 ${N("gas_dmg")} gas。</div></div>`
          : `<div class="alert err" style="margin-top:10px">${ic("x", 22, "#d23a2f")}<div><b>拒絕</b>：同一份證據不能使用兩次（見「③ 重放被拒」）。</div></div>`;
        log(ok ? `正常封包通過，${CERT} 轉紅燈` : "重複封包被拒");
      };
    } else if (S.sub === "B") {
      body.innerHTML = `<div class="alert warn">${ic("alert", 22, "#b77b00")}<div>傳輸中翻轉 1 個位元；或攻擊者改掉承諾值後<b>重算檢查碼</b>。</div></div>
        <div style="margin:10px 0;display:flex;gap:8px"><button class="btn" id="runB1">翻轉 1 個位元</button><button class="btn vio" id="runB2">竄改承諾值並重算檢查碼</button></div>
        <div id="caseChecks">${checklist({})}</div><div id="caseRes"></div>`;
      side.innerHTML = `<div class="ph">${ic("packet", 22, "#d23a2f")}<h2>被竄改的封包</h2><span class="sub">簡訊 1／2，紅色為被改的位元組</span>${tags("meas")}</div><div id="tamperPkt">${packetHTML(PKT, -1, true)}</div>`;
      $("#runB1").onclick = async () => {
        const b = PKT.slice(), i = 100; b[i] ^= 0x10; $("#tamperPkt").innerHTML = packetHTML(b, i, true);
        const c = crc32(b.slice(0, 240)), want = (b[240] << 24 | b[241] << 16 | b[242] << 8 | b[243]) >>> 0;
        await runChecks([["crc", c === want ? "ok" : "bad", "不符：0x" + c.toString(16).padStart(8, "0")]]);
        $("#caseRes").innerHTML = `<div class="alert err" style="margin-top:10px">${ic("x", 22, "#d23a2f")}<div><b>丟棄</b>：第 ${i + 1} 位元組被翻轉，檢查碼當場不符，不做任何驗證運算。實測 ${N("pkt_flips")} 種單位元翻轉全部被擋下。</div></div>`;
        log("位元翻轉封包被檢查碼丟棄");
      };
      $("#runB2").onclick = async () => {
        const b = PKT.slice(), i = 20; b[i] ^= 0x01; const c = crc32(b.slice(0, 240));
        b[240] = c >>> 24; b[241] = (c >>> 16) & 255; b[242] = (c >>> 8) & 255; b[243] = c & 255;
        $("#tamperPkt").innerHTML = packetHTML(b, i, true);
        await runChecks([["crc", "ok", "已重算，通過"], ["dec", "ok", CERT], ["rep", "ok", "未使用"], ["zk", "bad", "BadProof"]]);
        $("#caseRes").innerHTML = `<div class="alert err" style="margin-top:10px">${ic("x", 22, "#d23a2f")}<div><b>預驗證失敗，不上鏈</b>：承諾值被改，證明不再成立。鏈下預驗證 0 gas；即使直接上鏈，每個也最多 ${N("gas_tamper_after")} gas，正常封包照常確認。</div></div>`;
        log("竄改承諾值的封包於預驗證被拒");
      };
    } else if (S.sub === "C") {
      body.innerHTML = `<div class="alert warn">${ic("alert", 22, "#b77b00")}<div>攻擊者把<b>已上鏈過的真實證明</b>再送一次，想重複請款，或挪用到其他網格。</div></div>
        <div style="margin:10px 0;display:flex;gap:8px"><button class="btn vio" id="runC">重送同一份封包</button></div>
        <div id="caseChecks">${checklist({})}</div><div id="caseRes"></div>`;
      side.innerHTML = `<div class="ph">${ic("db", 22, "#6b4bc8")}<h2>合約已使用的承諾值</h2>${tags("chain")}</div>
        <div class="mono" style="font-size:14px;padding:10px;background:#f6f3fd;border-radius:8px">${short(D.packet.commitment, 18)}　→　${CERT}</div>
        <table class="t" style="margin-top:12px"><tr><th>攻擊</th><th>合約測試</th><th>結果</th></tr>
          <tr><td>同一證明重送</td><td class="mono" style="font-size:12.5px">test_ReplaySameProofRejected</td><td>Replay</td></tr>
          <tr><td>挪用到其他網格</td><td class="mono" style="font-size:12.5px">test_ProofMovedToOtherCellRejected</td><td>BadProof</td></tr>
          <tr><td>跨鏈、跨合約重放</td><td class="mono" style="font-size:12.5px">test_SignatureBoundToChainAndContract</td><td>簽章失效</td></tr></table>`;
      S.used.add(D.packet.commitment);
      $("#runC").onclick = async () => {
        await runChecks([["crc", "ok", "通過"], ["dec", "ok", CERT], ["rep", "bad", "Replay"]]);
        $("#caseRes").innerHTML = `<div class="alert err" style="margin-top:10px">${ic("x", 22, "#d23a2f")}<div><b>拒絕</b>：這個承諾值已經確認過 ${CERT}，同一份證據不能請款兩次。</div></div>`;
        log("重放封包被合約拒絕");
      };
    } else {
      const r = D.dec.by_reason || {}, pr = r.power_restored_no_damage || { legit_site_hours: 85, fake_site_hours: 20 }, rv = D.dec.review || {};
      body.innerHTML = `<div class="alert vio">${ic("hourglass", 22, "#6b4bc8")}<div>業者 C 的基地台仍回報停機，但夜光顯示<b>區域已復電</b>，雷達也<b>沒有損毀證據</b>。</div></div>
        <div style="margin:10px 0;display:flex;gap:8px"><button class="btn vio" id="runD">送交判定</button></div>
        <div id="caseChecks">${checklist({})}</div><div id="caseRes"></div>`;
      side.innerHTML = `<div class="ph">${ic("search", 22, "#6b4bc8")}<h2>為什麼不直接駁回？</h2>${tags("sim")}</div>
        <div style="display:grid;grid-template-columns:auto auto 1fr;gap:16px;align-items:center">
          <div><div class="small">真實停機</div><div class="big num">${pr.legit_site_hours}<span style="font-size:15px"> 站·時</span></div></div>
          <div><div class="small">謊報</div><div class="big num">${pr.fake_site_hours}<span style="font-size:15px"> 站·時</span></div></div>
          <div class="muted" style="font-size:14.5px;line-height:1.55">丹娜絲顯示基地台恢復遠慢於電力；這種組合直接駁回會以誤駁為主。改為待確認後，每場颱風只需覆核 ${rv.review_cases || 6} 件（${N("dec_review_pct")}）。</div></div>`;
      $("#runD").onclick = async () => {
        await runChecks([["crc", "ok", "通過"], ["dec", "ok", "業者 C 網格"], ["rep", "ok", "未使用"], ["zk", "pend", "無損毀證據"], ["sig", "pend", "待覆核"], ["state", "pend", "保留待確認"]]);
        $("#caseRes").innerHTML = `<div class="alert vio" style="margin-top:10px">${ic("hourglass", 22, "#6b4bc8")}<div><b>保留待確認</b>：漫遊照開、暫不結算；結算前由 UAV 補拍或搶修工單覆核。自動判定不會誤駁真實停機。</div></div>`;
        log("證據不足案件保留待確認");
      };
    }
    $$(".subtab").forEach((t) => (t.onclick = () => { S.sub = t.dataset.sub; render(); }));
  }

  P[4] = () => {
    const E = D.e3, pct = (v) => (v * 100).toFixed(1) + "%";
    const bars = (e, col) => [
      ["手機直連容量被冒用", e.d2d_impostor_share, pct, "#d23a2f"], ["衛星行動車白跑", e.truck_wasted_frac, pct, "#e3a008"],
      ["受災用戶服務比例", e.served_frac_affected, pct, col], ["公平指數（Jain）", e.jain_needy, (v) => v.toFixed(3), col],
    ].map(([n, v, f, c]) => `<div class="bar"><span>${n}</span><span class="track"><span class="fill" style="width:${Math.min(v, 1) * 100}%;background:${c}"></span></span><span class="val">${f(v)}</span></div>`).join("");
    return `
    <div class="card pcard fade-in">
      <div class="ph">${ic("truck", 24, "#0f5cb8")}<h2>衛星行動車派遣方案比較</h2>${tags("sim")}</div>
      <div class="plans">
        <div class="plan a"><h3>方案 A　依宣稱優先</h3><div class="why">誰說自己最嚴重就先給誰；作弊者會宣稱自己最嚴重。</div>${bars(E.claimed, "#8592a3")}</div>
        <div class="plan b ${S.approved ? "approved" : ""}">${S.approved ? '<span class="stamp">已核准</span>' : ""}<h3>方案 B　依經驗證優先</h3><div class="why">優先權只來自衛星證據：紅燈網格與通過位置證明的請求。</div>${bars(E.verified, "#0f5cb8")}</div>
      </div>
      <div class="small" style="margin-top:10px">整場颱風的模擬統計（同一颱風世界、共同隨機數）。方案 B 的冒用 ${N("e3_ver_imp")} 對應偽造者在 10 公里外或已有公尺級複核；強風期近距偽造時為 ${N("r2_tl_imp_1k")}，仍優於方案 A。</div>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("map", 22, "#0f5cb8")}<h2>七股派遣點</h2>${tags("real", "sim")}</div>
      <table class="t"><tr><th>網格</th><th>雷達 d²</th><th>零知識證明判定</th><th>派遣</th></tr>
        ${planB.map((c) => `<tr><td class="mono">${c.id}</td><td class="n">${c.d2}</td><td><span class="light r" style="font-size:14px"><i style="width:11px;height:11px"></i>顯著，紅燈</span></td><td>方案 B</td></tr>`).join("")}
        ${planA.map((c) => `<tr style="color:var(--ink3)"><td class="mono">${c.id}</td><td class="n">${c.d2}</td><td>未顯著（宣稱嚴重）</td><td>方案 A</td></tr>`).join("")}</table>
      <div class="small" style="margin-top:6px">兩方案的網格皆取自 16 份丹娜絲真實證明；業者的「宣稱」為模擬。</div>
      <div style="display:flex;justify-content:flex-end;margin-top:12px"><button class="btn pri big" data-go="5">${ic("check", 20, "#fff")}核准方案 B</button></div>
    </div>`;
  };

  P[5] = () => `
    <div class="card pcard fade-in" style="border-top:5px solid ${S.approved ? "var(--ok)" : "var(--blue)"}">
      <div class="ph">${ic("gavel", 24, S.approved ? "#1f8a4c" : "#0f5cb8")}<h2>核准調度</h2>${S.approved ? '<span class="light g" style="margin-left:8px"><i></i>已核准</span>' : ""}${tags("sim")}</div>
      <dl class="kv">
        <dt>方案</dt><dd>方案 B　依經驗證優先</dd>
        <dt>依據證書</dt><dd class="mono" style="font-size:14px">${CERT}（紅燈）等 ${planB.length} 格</dd>
        <dt>派遣</dt><dd>OneWeb 衛星行動車 ${planB.length} 輛至紅燈網格，每 6 小時依證書重新評估</dd>
        <dt>手機直連容量</dt><dd>公共層 → 最低緊急服務層（保留 ${N("r2_floor")}）→ 付費層只分剩餘</dd>
        <dt>撥打 112</dt><dd>由電信網路另行保障，不受本平台調度影響</dd>
      </dl>
      <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:16px">
        ${S.approved ? `<button class="btn pri big" data-go="6">${ic("receipt", 20, "#fff")}查看稽核紀錄</button>` : `<button class="btn pri big" id="approveBtn">${ic("check", 20, "#fff")}核准並派遣</button>`}
      </div>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("users", 22, "#0f5cb8")}<h2>核准前的檢查</h2></div>
      <div class="chk">
        <div class="it ok"><span class="st">✓</span><div>目標網格皆有紅燈證書</div><div class="r">${planB.length}/${planB.length}</div></div>
        <div class="it ok"><span class="st">✓</span><div>公共需求優先、付費層只分剩餘</div><div class="r">單元測試 T8</div></div>
        <div class="it ok"><span class="st">✓</span><div>拿不到位置證據的合法求救者有最低緊急服務</div><div class="r">保留 ${N("r2_floor")}</div></div>
      </div>
    </div>`;

  function auditRecord() {
    return {
      record: "AETHER-LINK/dispatch/v1", time: "2025-07-08T18:35:00+08:00", operator: "NCC 協調窗口（展示）",
      decision: "核准方案 B：依經驗證優先", trucks: planB.map((c) => c.id),
      evidence: { certificate: CERT, state: "CONFIRMED", commitment: "0x" + D.packet.commitment.slice(0, 16) + "…", epoch: D.packet.epoch, sar: "Sentinel-1 2025-06-26 → 2025-07-08 升軌" },
      rules: ["公共需求優先", `最低緊急服務保留 ${N("r2_floor")}`, "付費層只分剩餘", "每 6 小時重新評估"],
      chain: "本地測試鏈（Foundry）", simulated: ["停機回報", "派遣方案統計"],
    };
  }
  function jsonHTML(o) {
    return JSON.stringify(o, null, 2).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/("(?:[^"\\]|\\.)*")(\s*:)/g, '<span class="k">$1</span>$2').replace(/:\s("(?:[^"\\]|\\.)*")/g, ': <span class="s">$1</span>')
      .replace(/:\s(\d+)/g, ': <span class="n">$1</span>');
  }
  P[6] = () => {
    const rec = auditRecord(), txt = JSON.stringify(rec); S.auditHash = sha256(txt);
    return `
    <div class="card pcard fade-in">
      <div class="ph">${ic("receipt", 24, "#0f5cb8")}<h2>可稽核紀錄</h2>${tags("sim")}</div>
      <div class="json">${jsonHTML(rec)}</div>
      <div style="margin-top:10px" class="small">紀錄雜湊（SHA-256，瀏覽器即時計算）：</div>
      <div class="hash">${S.auditHash}</div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px">
        <span class="small">雜湊可寫入鏈上，任何人都能比對紀錄是否被改過（展示頁以本地檔案示範）</span>
        <button class="btn" id="dlBtn">${ic("file", 18)}下載紀錄</button></div>
    </div>
    <div class="card pcard fade-in">
      <div class="ph">${ic("clock", 22, "#0f5cb8")}<h2>本次操作軌跡</h2></div>
      <div class="trail">${(S.trail.length ? S.trail : [{ t: "—", m: "尚無操作" }]).slice(-7).map((e) => `<div class="e"><span class="tm">${e.t}</span><span>${e.m}</span></div>`).join("")}</div>
    </div>`;
  };

  // =====================================================================
  // 字幕提示（錄影用）與流程控制
  // =====================================================================
  const CAP = {
    0: "<b>事件通報</b>　丹娜絲颱風登陸，嘉南沿海基地台大規模中斷",
    1: "<b>步驟 1／6</b>　選取臺南七股：停機回報當下即黃燈、漫遊即時授權",
    2: "<b>步驟 2／6</b>　預測未來 60 分鐘衛星鏈路，先接後斷",
    3: "<b>步驟 3／6</b>　讀取災變證書：真實雷達證據＋零知識證明，證書轉紅燈",
    V: "<b>驗證情境</b>　正常通過、竄改與重放被拒、證據不足保留待確認",
    4: "<b>步驟 4／6</b>　比較派遣方案：依宣稱 vs 依經驗證",
    5: "<b>步驟 5／6</b>　核准調度：公共需求優先",
    6: "<b>步驟 6／6</b>　產生可稽核紀錄",
  };
  const TITLE = {
    0: ["嘉南沿海　雷達監測範圍", "Sentinel-1 覆蓋約 17 × 48 公里"], V: ["七股　封包驗證", "閘道與合約"],
  };
  function render() {
    const k = S.step;
    $$(".step").forEach((s) => {
      const sk = s.dataset.k === "V" ? "V" : +s.dataset.k;
      s.classList.toggle("on", sk === k);
      s.classList.toggle("done", k !== "V" && sk !== "V" && sk < k);
    });
    $("#clock1").textContent = CLOCK[k][0]; $("#clock2").textContent = CLOCK[k][1];
    const tt = TITLE[k] || ["臺南七股", "0.01° 網格、雷達證據與證書狀態"];
    $("#mapTitle").innerHTML = `${ic("map", 18, "#0f5cb8")}${tt[0]}<span class="sub">${tt[1]}</span>`;
    $("#caption").innerHTML = CAP[k];
    $("#panel").innerHTML = P[k]();
    legend(k); mapState(k);
    $("#overlay").innerHTML = "";
    $$("[data-go]", $("#panel")).forEach((b) => (b.onclick = () => go(b.dataset.go === "V" ? "V" : +b.dataset.go)));
    if (k === "V") caseView();
    if (k === 5 && !S.approved) $("#approveBtn").onclick = openApprove;
    if (k === 6) $("#dlBtn").onclick = () => {
      const full = auditRecord(); full.evidence.commitment = "0x" + D.packet.commitment;
      const blob = new Blob([JSON.stringify({ ...full, sha256_of_display_record: S.auditHash }, null, 2)], { type: "application/json" });
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "aether-link_audit_record.json"; a.click();
    };
    history.replaceState(null, "", location.pathname + location.search + "#" + k);
  }
  function go(k) {
    if (k === S.step) return;
    S.step = k;
    if (k === 1) log("選取臺南七股");
    if (k === 2) log("查看衛星鏈路可用率");
    if (k === 3) log(`讀取災變證書 ${CERT}`);
    if (k === 4) log("比較派遣方案 A／B");
    render();
  }
  function openApprove() {
    $("#modalBox").innerHTML = `<h3>${ic("gavel", 24, "#0f5cb8")} 確認核准方案 B？</h3>
      <div class="muted" style="line-height:1.7">派遣 ${planB.length} 輛衛星行動車至七股的紅燈網格；手機直連容量依公共需求優先分配。核准後將產生可稽核紀錄。</div>
      <div class="acts"><button class="btn" id="mNo">取消</button><button class="btn pri big" id="mYes">${ic("check", 20, "#fff")}確認核准</button></div>`;
    $("#modal").classList.add("on");
    $("#mNo").onclick = () => $("#modal").classList.remove("on");
    $("#mYes").onclick = () => {
      $("#modal").classList.remove("on"); S.approved = true; log("核准方案 B，派遣衛星行動車");
      toast(`已核准方案 B：${planB.length} 輛衛星行動車派往七股`); render();
    };
  }
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("on"); setTimeout(() => t.classList.remove("on"), 2600); }

  // 鍵盤
  const ORDER = [0, 1, 2, 3, "V", 4, 5, 6];
  addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT") return;
    const i = ORDER.indexOf(S.step);
    if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); if (i < ORDER.length - 1) go(ORDER[i + 1]); }
    else if (e.key === "ArrowLeft") { if (i > 0) go(ORDER[i - 1]); }
    else if (/^[0-6]$/.test(e.key)) go(+e.key);
    else if (e.key === "v" || e.key === "V") go("V");
    else if (e.key === "h" || e.key === "H") $("#help").classList.toggle("on");
    else if (e.key === "f" || e.key === "F") { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); }
    else if (e.key === "r" || e.key === "R") reset();
    else if (e.key === "p" || e.key === "P") autoplay();
    else if (e.key === "Escape") { $("#help").classList.remove("on"); $("#modal").classList.remove("on"); }
  });
  $("#help").onclick = () => $("#help").classList.remove("on");
  function reset() { Object.assign(S, { step: -1, sub: "A", approved: false, used: new Set(), trail: [] }); go(0); }

  // =====================================================================
  // 自動播放（錄影用）：游標移到按鈕上再點擊
  // =====================================================================
  const cur = $("#cursor");
  async function clickOn(sel, pause = 650) {
    const t = typeof sel === "string" ? $(sel) : sel; if (!t) return;
    const sr = stage.getBoundingClientRect(), r = t.getBoundingClientRect();
    cur.style.display = "block";
    cur.style.left = ((r.left + r.width / 2 - sr.left) / SCALE) + "px"; cur.style.top = ((r.top + r.height / 2 - sr.top) / SCALE) + "px";
    await sleep(850); cur.classList.remove("click"); void cur.offsetWidth; cur.classList.add("click");
    t.click(); await sleep(pause);
  }
  let playing = false;
  async function autoplay() {
    if (playing) return; playing = true;
    reset(); cur.style.left = "960px"; cur.style.top = "600px"; await sleep(5500);
    await clickOn('[data-go="1"]'); await sleep(7000);
    await clickOn('[data-go="2"]'); await sleep(8000);
    await clickOn('[data-go="3"]'); await sleep(8500);
    await clickOn('[data-go="V"]'); await sleep(1200);
    await clickOn("#runA"); await sleep(5000);
    await clickOn('.subtab[data-sub="B"]'); await clickOn("#runB1"); await sleep(3200); await clickOn("#runB2"); await sleep(5200);
    await clickOn('.subtab[data-sub="C"]'); await clickOn("#runC"); await sleep(4200);
    await clickOn('.subtab[data-sub="D"]'); await clickOn("#runD"); await sleep(5500);
    await clickOn('.step[data-k="4"]'); await sleep(8000);
    await clickOn('[data-go="5"]'); await sleep(2500);
    await clickOn("#approveBtn"); await sleep(900); await clickOn("#mYes"); await sleep(4000);
    await clickOn('[data-go="6"]'); await sleep(8000);
    cur.style.display = "none"; playing = false;
  }

  // 啟動
  const h = location.hash.replace("#", "");
  S.step = -1; go(h === "V" ? "V" : /^[0-6]$/.test(h) ? +h : 0);
  if (/autoplay=1/.test(location.search)) setTimeout(autoplay, 800);
})();
