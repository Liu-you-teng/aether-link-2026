// 零知識證明的比喻：驗證「是真的」，看不到「是什麼」
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const head = (t, s, col) => `<div style="display:flex;align-items:baseline;gap:5px;margin-bottom:5px">
      <span style="font-size:10.2px;font-weight:700;color:${col}">${t}</span><span style="font-size:8.5px;color:${C.ink2}">${s}</span></div>`;
  const blurRow = (k, v) => `<div style="display:flex;justify-content:space-between;gap:6px;font-size:8.8px;line-height:17px">
      <span style="color:${C.ink2}">${k}</span><span style="filter:blur(2.6px);font-weight:600">${v}</span></div>`;
  const A = `<div data-id="A" style="width:168px">
      ${head("① 證明者", "災區現場", C.ink)}
      <div style="position:relative;height:72px;border:1.4px dashed ${C.ink3};border-radius:8px;padding:6px 9px;background:repeating-linear-gradient(135deg,#fafbfc 0 6px,#f1f3f5 6px 12px)">
        ${blurRow("雷達變化 ΔVV", "−4.13 dB")}${blurRow("雷達變化 ΔVH", "−5.27 dB")}${blurRow("手機位置", "23.1°N 120.1°E")}
        <div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">
          <span class="badge" style="width:32px;height:32px;background:${C.nav};box-shadow:0 0 0 4px #fff">${icon("lock", { size: 18, color: "#fff", sw: 2 })}</span></div>
      </div>
      <div style="font-size:8.5px;color:${C.ink2};margin-top:4px;text-align:center">原始數值與座標<b style="color:${C.ink}">不離開現場</b></div></div>`;
  const B = `<div data-id="B" style="width:176px">
      ${head("② 公開的只有", "一句結論＋一個指紋", C.nav)}
      <div style="height:72px;border:1.4px solid ${tint(C.nav, 0.6)};border-radius:8px;background:${tint(C.nav, 0.07)};padding:7px 9px">
        <div style="display:flex;align-items:center;gap:5px;font-size:9.6px;font-weight:700">${icon("check", { size: 13, color: C.d2d, sw: 2.2 })}「這一格的雷達變化顯著」</div>
        <div style="display:flex;align-items:center;gap:5px;font-size:9.6px;font-weight:700;margin-top:3px">${icon("check", { size: 13, color: C.d2d, sw: 2.2 })}「這支手機確實在這一格」</div>
        <div style="display:flex;align-items:center;gap:5px;margin-top:6px;font-size:8.5px;color:${C.ink2}">${icon("finger", { size: 12, color: C.nav, sw: 2 })}
          指紋（承諾值）＋證明，共 ${N("pkt").replace(" 位元組", " B")}</div>
      </div>
      <div style="font-size:8.5px;color:${C.ink2};margin-top:4px;text-align:center">小到可用 <b style="color:${C.ink}">2 則簡訊</b>經衛星送出</div></div>`;
  const Cc = `<div data-id="C" style="width:150px">
      ${head("③ 驗證者", "任何人・智能合約", C.ink)}
      <div style="height:72px;border:1px solid ${C.line};border-radius:8px;padding:5px 8px;background:#fff">
        <div style="display:flex;align-items:center;gap:5px;font-size:8.8px;color:${C.ink2}">${icon("key", { size: 12, color: C.ink2, sw: 2 })}公開驗證金鑰</div>
        <div style="display:flex;align-items:center;gap:6px;margin-top:3px">
          <span class="badge" style="width:19px;height:19px;background:${C.d2d}">${icon("check", { size: 14, color: "#fff", sw: 2.2 })}</span>
          <span style="font-size:10.4px;font-weight:700">真：證書推進</span></div>
        <div style="display:flex;align-items:center;gap:6px;margin-top:3px">
          <span class="badge" style="width:19px;height:19px;background:${C.red}">${icon("x", { size: 14, color: "#fff", sw: 2.2 })}</span>
          <span style="font-size:9px;line-height:1.2"><b>假：拒絕</b><br><span style="color:${C.ink2};font-size:8.3px">${N("pkt_flips")} 種竄改全擋</span></span></div>
      </div>
      <div style="font-size:8.5px;color:${C.ink2};margin-top:4px;text-align:center">全程<b style="color:${C.ink}">看不到</b>盒子裡的內容</div></div>`;
  const body = `<div style="display:flex;justify-content:space-between;align-items:flex-start;padding:0 2px">${A}${B}${Cc}</div>`;
  const links = [
    { a: "A", b: "B", from: "r", to: "l", fa: 0.5, aligny: true, color: C.nav, w: 1.5, gap: 3, label: "零知識電路", lpos: 0.5, ldy: -9 },
    { a: "B", b: "C", from: "r", to: "l", fa: 0.5, aligny: true, color: C.nav, w: 1.5, gap: 3, label: "驗證", lpos: 0.5, ldy: -9 },
  ];
  return { body, links };
};
