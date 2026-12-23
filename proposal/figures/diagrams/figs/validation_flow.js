// 驗證流程：真實資料 → 本隊模組 → 可驗證結果（每格標示資料類型）
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const T = { 真實: ["#1f6f4a", 1], 實測: [C.nav, 1], 模擬: ["#b8621b", 0] };
  const pill = (t) => { const [c, solid] = T[t]; return `<span class="pill" style="${solid ? `background:${c};color:#fff` : `border:1px solid ${c};color:${c};line-height:11px`}">${t}</span>`; };
  const head = (t) => `<div style="font-size:9px;font-weight:700;color:${C.ink2};letter-spacing:0.08em;margin-bottom:4px">${t}</div>`;
  const src = (id, ic, col, t, sub, top) => `
    <div data-id="${id}" style="position:absolute;left:0;right:0;top:${top}px;display:flex;align-items:center;gap:6px;padding:5px 7px;border:1px solid ${C.line};border-radius:6px;background:#fff">
      ${badge(ic, col, 21)}<div style="line-height:1.22;min-width:0"><div style="font-size:9.8px;font-weight:700;white-space:nowrap">${t}</div>
      <div style="font-size:8.4px;color:${C.ink2};white-space:nowrap">${sub}</div></div></div>`;
  const RH = 23;
  const mod = (id, s, t) => `
    <div data-id="${id}" style="height:${RH}px;display:flex;align-items:center;gap:6px;padding:0 7px;border-radius:5px;background:${tint(C.nav, 0.08)};border:1px solid ${tint(C.nav, 0.35)}">
      <span style="font-size:8.6px;font-weight:700;color:#fff;background:${C.nav};border-radius:3px;padding:0 4px;line-height:13px">${s}</span>
      <span style="font-size:9.4px;font-weight:600;white-space:nowrap">${t}</span></div>`;
  const out = (id, txt, types) => `
    <div data-id="${id}" style="height:${RH}px;display:flex;align-items:center;gap:6px;padding:0 2px">
      <span style="font-size:9.2px;white-space:nowrap;flex:1">${txt}</span><span style="display:flex;gap:2px">${types.map(pill).join("")}</span></div>`;
  const rows = [
    ["S9", "颱風情境校準", `60 h 待修：模型 <b>${N("cal_ey_model")}</b>／官方 <b>${N("danas_bs_pending_60h_pct")}</b>`, ["真實", "模擬"]],
    ["S10", "災變證書引擎", `謊報接受 <b>${N("p2_fraud")}</b>、真實災情認列 <b>${N("p2_recall")}</b>`, ["模擬"]],
    ["S11", "C1 可見性・C2 鏈路", `豪雨中斷：OneWeb <b>${N("ow_rain_heavy")}</b>、手機直連 ≈ 0`, ["真實", "模擬"]],
    ["S12", "C3 切換・C4 調度", `無預警斷線 <b>−${N("e2_cut")}</b>；冒用 ${N("e3_claim_imp")}→<b>${N("e3_ver_imp")}</b>`, ["模擬"]],
    ["S13", "雷達證據＋零知識", `變化為雜訊 <b>${N("s13_dark_ratio")}</b>；證明 <b>${N("s13_zk")}</b> 正確`, ["真實", "實測"]],
    ["S14", "證明封包＋鏈上合約", `合約測試 <b>${N("chain_tests")}</b>；整場 <b>${N("gas_total")}</b> gas`, ["實測"]],
  ];
  const body = `
  <div style="display:grid;grid-template-columns:158px 134px 1fr;column-gap:22px;align-items:start">
    <div>${head("真實資料")}
      <div style="position:relative;height:${6 * (RH + 3)}px">
        ${src("dA", "file", C.ink2, "丹娜絲官方紀錄", "應變報告・懶人包・業者公告", -3)}
        ${src("dB", "sat", C.ow, "CelesTrak 星座軌道", "OneWeb " + N("tle_oneweb") + "・Starlink " + N("tle_starlink"), 2.5 * (RH + 3) + RH / 2 - 17)}
        ${src("dC", "radar", C.rs, "Sentinel-1 雷達影像", N("s1_scenes") + " 景・2025/6/26–7/20", 4 * (RH + 3) + RH / 2 - 14)}
      </div></div>
    <div>${head("本隊模組（自行開發）")}
      <div style="display:flex;flex-direction:column;gap:3px">${rows.map((r, i) => mod("m" + i, r[0], r[1])).join("")}</div></div>
    <div>${head("驗證結果")}
      <div style="display:flex;flex-direction:column;gap:3px">${rows.map((r, i) => out("o" + i, r[2], r[3])).join("")}</div></div>
  </div>
  <div style="display:flex;gap:12px;align-items:center;margin-top:7px;padding-top:5px;border-top:1px solid ${C.line};font-size:8.4px;color:${C.ink2}">
    <span>${pill("真實")} 官方紀錄、衛星影像、星座軌道</span><span>${pill("實測")} 本隊程式實際執行</span><span>${pill("模擬")} 以真實資料校準的情境</span>
    <span style="margin-left:auto">假設參數皆附敏感度（附錄 A）</span></div>`;
  const ln = (a, b, col, o = {}) => ({ a, b, from: "r", to: "l", color: col, w: 1.1, route: "hvh", radius: 5, gap: 2, ...o });
  const links = [
    ln("dA", "m0", C.ink3),
    ln("dB", "m2", C.ow), ln("dB", "m3", C.ow),
    ln("dC", "m4", C.rs),
    ...rows.map((_, i) => ({ a: "m" + i, b: "o" + i, from: "r", to: "l", color: C.ink3, w: 1, gap: 2 })),
  ];
  return { body, links };
};
