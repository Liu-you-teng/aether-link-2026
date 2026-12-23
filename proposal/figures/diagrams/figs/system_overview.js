// 系統全景：太空觀測、災區現場、平台四步驟
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const Wd = 597, H = 291, SKY = 116, GND = 214;
  // 絕對定位小工具：anchor c=中心、t=上緣置中
  const at = (x, y, html, o = {}) => `<div style="position:absolute;left:${x}px;top:${y}px;transform:translate(${o.ax ?? -50}%,${o.ay ?? -50}%);${o.style || ""}">${html}</div>`;
  const sat = (x, y, ic, col, name, sub) =>
    at(x, y, `<span class="badge" style="width:27px;height:27px;background:#fff;box-shadow:0 0 0 3px ${tint(col, 0.55)}">${icon(ic, { size: 16, color: col, sw: 2 })}</span>`) +
    at(x, y + 18, `<div style="text-align:center;line-height:1.2"><span style="color:#fff;font-size:9.4px;font-weight:600;white-space:nowrap">${name}</span><br>
      <span style="color:#c9d6e6;font-size:8.3px;white-space:nowrap">${sub}</span></div>`, { ay: 0 });
  const thing = (x, y, ic, col, name, sub, o = {}) => {
    const s = o.s || 26;
    return at(x, y, `<span class="badge" style="width:${s}px;height:${s}px;background:#fff;border:1.4px solid ${col}">${icon(ic, { size: Math.round(s * 0.6), color: col, sw: 2 })}</span>`) +
      at(x, y + s / 2 + 2, `<div style="text-align:center;line-height:1.22"><span style="font-size:9.2px;font-weight:600;white-space:nowrap">${name}</span>${sub ? `<br>
      <span style="font-size:8.3px;color:${C.ink2};white-space:nowrap">${sub}</span>` : ""}</div>`, { ay: 0 });
  };

  // 位置
  const P = { s1: [70, 26], d2d: [300, 22], ow: [420, 30], sl: [536, 22],
    grid: [118, 158], tower: [212, 160], ue: [300, 158], uav: [376, 148], truck: [458, 160], node: [552, 158] };

  // 雷達照射（紫色半透明）、通訊鏈路（虛線）
  const beam = `<path d="M${P.s1[0] - 3},${P.s1[1] + 40} L${P.grid[0] - 36},${P.grid[1] - 6} L${P.grid[0] + 36},${P.grid[1] - 6} Z" fill="${C.rs}" opacity="0.2"/>`;
  const comm = (a, b, col) => `<path d="M${a[0]},${a[1] + 47} L${b[0]},${b[1] - 15}" stroke="${col}" stroke-width="1.3" stroke-dasharray="4 3" fill="none"/>`;

  // 網格（災變證書狀態）
  let cells = "";
  const st = ["n", "c", "c", "s", "n", "c", "c", "c", "s", "r", "c", "s", "n", "n", "c", "n"];
  const colOf = { c: C.red, s: C.amber, r: C.rej, n: "#e9edf1" };
  st.forEach((k, i) => {
    const x = P.grid[0] - 30 + (i % 8) * 7.6, y = P.grid[1] - 6 + Math.floor(i / 8) * 7.6;
    cells += `<rect x="${x}" y="${y}" width="6.6" height="6.6" rx="1" fill="${colOf[k]}"/>`;
  });

  // 背景：天空漸層、星點、軌道弧、地面
  let stars = "";
  [[30, 70], [150, 12], [160, 80], [270, 70], [395, 82], [520, 60], [580, 22], [110, 52], [300, 96], [560, 98]].forEach(([x, y]) => {
    stars += `<circle cx="${x}" cy="${y}" r="0.9" fill="#fff" opacity="0.55"/>`;
  });
  const svg = `<svg width="${Wd}" height="${H}" style="position:absolute;left:0;top:0">
    <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d2238"/><stop offset="1" stop-color="#22507e"/></linearGradient>
      <linearGradient id="gnd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eef3f8"/><stop offset="1" stop-color="#f8fafc"/></linearGradient></defs>
    <rect x="0" y="0" width="${Wd}" height="${SKY}" rx="8" fill="url(#sky)"/>
    <rect x="0" y="${SKY - 10}" width="${Wd}" height="10" fill="#22507e"/>
    ${stars}
    <path d="M-10,64 Q300,-6 610,58" stroke="#fff" stroke-opacity="0.13" fill="none"/>
    <path d="M-10,92 Q300,22 610,86" stroke="#fff" stroke-opacity="0.10" fill="none"/>
    <rect x="0" y="${SKY}" width="${Wd}" height="${GND - SKY}" fill="url(#gnd)"/>
    <path d="M0,${GND - 22} C60,${GND - 30} 120,${GND - 18} 190,${GND - 24} S330,${GND - 16} 400,${GND - 26} S520,${GND - 34} ${Wd},${GND - 24} L${Wd},${GND} L0,${GND} Z" fill="#e2e9f0"/>
    <path d="M0,${GND} L${Wd},${GND}" stroke="${C.line}"/>
    ${beam}
    ${comm(P.d2d, P.ue, C.d2d)}${comm(P.ow, P.truck, C.ow)}${comm(P.sl, P.node, C.sl)}
    ${cells}
    <path d="M${P.uav[0] - 13},${P.uav[1] + 3} Q${(P.uav[0] + P.ue[0]) / 2},${P.uav[1] - 2} ${P.ue[0] + 15},${P.ue[1] - 3}" stroke="${C.pos}" stroke-width="1.2" stroke-dasharray="2.5 2" fill="none"/>
  </svg>`;

  // 颱風與雨
  let rain = "";
  for (let i = 0; i < 14; i++) {
    const x = 8 + i * 13 + (i % 3) * 3, y = SKY + 5 + (i % 4) * 8;
    rain += `<path d="M${x},${y} l-3,7" stroke="#8fb3d9" stroke-width="1" stroke-linecap="round"/>`;
  }

  const towers = [-18, 0, 18].map((dx, i) => at(P.tower[0] + dx, P.tower[1] + (i === 1 ? -4 : 2),
    `<span style="position:relative;display:inline-block">${icon("towerOff", { size: 19, color: C.ground, sw: 1.9 })}</span>`)).join("");

  const scene = `
    ${sat(...P.s1, "radar", C.rs, "Sentinel-1 雷達", "穿雲・日夜成像")}
    ${sat(...P.ow, "sat", C.ow, "OneWeb", "Ku 衛星終端")}
    ${sat(...P.sl, "sat", C.sl, "Starlink", "Ku 衛星終端")}
    ${sat(...P.d2d, "phone", C.d2d, "手機直連衛星", "D2D・2 則簡訊")}
    ${at(310, SKY - 6, `<div style="color:#b9cadd;font-size:8.3px;white-space:nowrap;line-height:1.3">通訊衛星位置：<br>${N("tle_date")}真實軌道</div>`, { ax: 0, ay: -100 })}
    ${at(10, 8, `<span style="color:#9fb6cf;font-size:8.6px;letter-spacing:0.12em;font-weight:600">太空</span>`, { ax: 0, ay: 0, style: "display:none" })}
    <svg width="${Wd}" height="${H}" style="position:absolute;left:0;top:0">${rain}</svg>
    ${at(26, SKY + 40, `<div style="display:flex;flex-direction:column;align-items:center">${icon("hurricane", { size: 26, color: "#5b7fa6" })}
       <span style="font-size:9.2px;font-weight:600;margin-top:2px">颱風</span></div>`)}
    ${at(P.grid[0], P.grid[1] + 12, `<div style="text-align:center;line-height:1.25"><span style="font-size:9.2px;font-weight:600">0.01° 網格判災</span><br>
       <span style="font-size:8.3px;color:${C.ink2}">雷達看見地表變化</span></div>`, { ay: 0 })}
    ${towers}
    ${at(P.tower[0], P.tower[1] + 14, `<div style="text-align:center;line-height:1.25"><span style="font-size:9.2px;font-weight:600">基地台停機</span><br>
       <span style="font-size:8.3px;color:${C.ink2}">三家同時中斷 ${N("isolated")}</span></div>`, { ay: 0 })}
    ${thing(...P.ue, "phone", C.d2d, "受災民眾", "求援＋位置證明")}
    ${thing(...P.uav, "drone", C.pos, "UAV-ISAC", "比對手機位置", { s: 24 })}
    ${thing(...P.truck, "truck", C.ow, "衛星行動車", "依驗證派遣", { s: 24 })}
    ${thing(...P.node, "router", C.sl, "固定節點", "", { s: 22 })}`;

  // 下方：平台四步驟
  const step = (id, no, ic, col, title, l1, l2) => `
    <div data-id="${id}" style="flex:1;border:1px solid ${tint(col, 0.5)};background:${tint(col, 0.06)};border-radius:7px;padding:6px 7px 6px 7px;display:flex;gap:6px;align-items:flex-start">
      <span class="badge" style="width:22px;height:22px;background:${col};margin-top:1px">${icon(ic, { size: 13, color: "#fff", sw: 2.1 })}</span>
      <div style="line-height:1.28;min-width:0">
        <div style="font-size:10.4px;font-weight:700;white-space:nowrap"><span style="color:${col}">${no}</span> ${title}</div>
        <div style="font-size:8.6px;color:${C.ink2};white-space:nowrap">${l1}</div>
        <div style="font-size:8.6px;color:${C.ink2};white-space:nowrap">${l2}</div>
      </div></div>`;
  const pipe = `
    <div style="position:absolute;left:0;top:${GND + 7}px;width:${Wd}px">
      <div style="display:flex;align-items:center;gap:6px;margin-bottom:5px">
        <span style="font-size:9.6px;font-weight:700;color:${C.nav}">AETHER-LINK 平台</span>
        <span style="font-size:8.6px;color:${C.ink2}">C1–C4 智慧鏈路：預測切換、經驗證者優先取得衛星容量</span>
        <span style="flex:1;height:1px;background:${C.line}"></span></div>
      <div style="display:flex;gap:13px">
        ${step("p1", "①", "eye", C.rs, "觀測", "雷達・UAV・基地台心跳", "→ 災變證書引擎判災")}
        ${step("p2", "②", "lock", C.nav, "證明", "零知識電路 " + N("gate_v3") + " 條約束", "看得到結論、看不到資料")}
        ${step("p3", "③", "sms", C.d2d, "送出", N("pkt").replace(" 位元組", " B") + " ＝ 2 則簡訊", "經手機直連衛星送出災區")}
        ${step("p4", "④", "cert", C.red, "上鏈", "鏈上證書：黃燈→紅燈", "漫遊與容量費自動結算")}
      </div></div>`;

  const body = `<div style="position:relative;width:${Wd}px;height:${H}px">${svg}${scene}${pipe}</div>`;
  const links = [
    { a: "p1", b: "p2", from: "r", to: "l", color: C.ink3, w: 1.3 },
    { a: "p2", b: "p3", from: "r", to: "l", color: C.ink3, w: 1.3 },
    { a: "p3", b: "p4", from: "r", to: "l", color: C.ink3, w: 1.3 },
  ];
  return { body, links };
};
