// 系統架構：四層由天到鏈
module.exports = function ({ N, icon, C }) {
  const { tint, node } = require("./_kit")({ icon, C });
  const layer = (no, name, role, bg, border, content, o = {}) => `
    <div style="display:flex;align-items:stretch;background:${bg};border:1px solid ${border};border-radius:8px;margin:${o.m || "0 0 17px"};">
      <div style="width:94px;flex:none;padding:7px 4px 7px 9px;display:flex;flex-direction:column;justify-content:center;border-right:1px dashed ${border}">
        <div style="display:flex;align-items:center;gap:5px">
          <span class="badge" style="width:15px;height:15px;background:${o.nc || C.ink};color:#fff;font-size:9px;font-weight:700">${no}</span>
          <span style="font-size:11px;font-weight:700;white-space:nowrap">${name}</span></div>
        <div style="font-size:8.6px;color:${C.ink2};margin-top:3px;line-height:1.3">${role}</div>
      </div>
      <div style="flex:1;padding:7px 8px;display:grid;grid-template-columns:repeat(3,1fr);column-gap:${o.gap || 8}px;align-items:center">${content}</div>
    </div>`;
  const group = (title, color, items) => `
    <div style="display:flex;flex-direction:column;gap:3px">
      <div style="font-size:8.6px;font-weight:600;color:${color};letter-spacing:0.04em">${title}</div>
      <div style="display:flex;flex-wrap:wrap;gap:3px">${items}</div></div>`;
  const mini = (ic, color, t) => `<span class="chip" style="padding:2px 5px 2px 4px;font-size:9.2px;gap:3px">${icon(ic, { size: 11, color, sw: 2 })}${t}</span>`;
  const lane = "margin-left:16px";   // 左側留一條通道給跨層連線

  const L1 = layer("1", "太空層", "通訊鏈路與<br>中立觀測", tint(C.ow, 0.06), tint(C.ow, 0.35), `
    <div data-id="rs">${group("衛星遙測（輔）", C.rs, mini("radar", C.rs, "Sentinel-1 SAR") + mini("eye", C.rs, "光學") + mini("wave", C.rs, "GNSS-R"))}</div>
    <div data-id="com">${group("衛星通訊（主）", C.ow, mini("sat", C.ow, "OneWeb Ku") + mini("sat", C.sl, "Starlink Ku") + mini("phone", C.d2d, "手機直連 D2D"))}</div>
    <div data-id="gnss" style="align-self:start">${group("衛星定位（輔）", C.pos, mini("map", C.pos, "GNSS 自報位置"))}</div>`, { nc: C.ow });
  const L2 = layer("2", "現場層", "斷訊回報與<br>外部觀測", C.panel, C.line, `
    ${node("bs", "towerOff", C.ground, "基地台心跳", "停機即時回報", { style: lane })}
    ${node("uav", "drone", C.pos, "UAV-ISAC 雷達", "外部觀測位置・巡檢", { style: lane })}
    ${node("ue", "phone", C.d2d, "手機／固定節點", "求援訊息＋位置證明")}`, { nc: C.ink2 });
  const L3 = layer("3", "判定與調度", "判災、選路、<br>分配容量", C.navT, tint(C.nav, 0.45), `
    ${node("dec", "gavel", C.nav, "災變證書引擎", "六種觀測融合", { tag: "S10" })}
    ${node("c12", "chart", C.nav, "C1 可見性・C2 鏈路", "真實 TLE＋颱風雨衰", { tag: "S11", fs: 9.6 })}
    ${node("c34", "route", C.nav, "C3 切換・C4 調度", "預測式・經驗證優先", { tag: "S12", fs: 9.6 })}`, { nc: C.nav });
  const L4 = layer("4", "可驗證層", "可驗證、可送出、<br>不可竄改", tint(C.nav, 0.13), tint(C.nav, 0.6), `
    ${node("zk", "lock", C.nav, "Gate v3 零知識電路", N("gate_v3") + " 條約束", { tag: "S3–S8", fs: 9.4 })}
    ${node("pkt", "packet", C.d2d, "證明封包 " + N("pkt").replace(" 位元組", " B"), "2 則簡訊・經衛星送出", { tag: "S14", fs: 9.6 })}
    ${node("chain", "cert", C.nav, "DECRegistry 合約", "鏈上證書・測試 " + N("chain_tests"), { tag: "S14", fs: 9.6 })}`, { nc: C.nav, m: "0", gap: 15 });

  const body = `<div style="position:relative">${L1}${L2}${L3}${L4}</div>`;
  const links = [
    { a: "rs", b: "dec", from: "b", to: "t", fa: 0.05, fb: 0.05, color: C.rs, w: 1.3, label: "損毀／危害證據", lpos: 0.12, ldx: 34 },
    { a: "bs", b: "dec", from: "b", to: "t", fa: 0.62, alignx: true, color: C.ground, w: 1.2, label: "停機回報", lpos: 0.5, ldx: 24 },
    { a: "com", b: "c12", from: "b", to: "t", fa: 0.05, fb: 0.05, color: C.ow, w: 1.3, label: "星座軌道", lpos: 0.12, ldx: 24 },
    { a: "gnss", b: "ue", from: "b", to: "t", fa: 0.25, fb: 0.25, color: C.pos, w: 1.2, label: "自報位置", lpos: 0.45, ldx: 25 },
    { a: "c12", b: "c34", from: "r", to: "l", color: C.nav, w: 1.2 },
    { a: "c34", b: "ue", from: "t", to: "b", fa: 0.62, fb: 0.62, color: C.d2d, w: 1.3, label: "切換・配額", lpos: 0.5, ldx: 27 },
    { a: "dec", b: "zk", from: "b", to: "t", fa: 0.5, fb: 0.5, color: C.nav, w: 1.3, label: "判定結果", lpos: 0.5, ldx: 24 },
    { a: "zk", b: "pkt", from: "r", to: "l", color: C.nav, w: 1.3 },
    { a: "pkt", b: "chain", from: "r", to: "l", color: C.d2d, w: 1.3 },
    { a: "chain", b: "c34", from: "t", to: "b", fa: 0.3, alignx: true, color: C.nav, w: 1.2, dash: true, label: "證書狀態→權重・結算", lpos: 0.5, ldx: -48 },
  ];
  return { body, links };
};
