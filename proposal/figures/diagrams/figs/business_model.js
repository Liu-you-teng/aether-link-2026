// 商業模式：價值流與金流
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const MONEY = "#b8621b";
  const kv = (k, v, col) => `<div style="display:flex;gap:4px;font-size:8.5px;line-height:1.3"><span style="color:${col || C.ink2};font-weight:700;flex:none">${k}</span><span>${v}</span></div>`;
  const party = (id, ic, col, name, sub, rows, o = {}) => `
    <div data-id="${id}" style="border:1px solid ${C.line};border-radius:7px;background:#fff;padding:5px 7px;${o.style || ""}">
      <div style="display:flex;align-items:center;gap:5px;margin-bottom:3px">${badge(ic, col, 19)}
        <div style="line-height:1.15"><div style="font-size:9.8px;font-weight:700;white-space:nowrap">${name}</div>
        ${sub ? `<div style="font-size:8px;color:${C.ink2};white-space:nowrap">${sub}</div>` : ""}</div></div>${rows}</div>`;
  const center = `
    <div data-id="P" style="border-radius:9px;background:${C.nav};color:#fff;padding:8px 10px;text-align:center">
      <div style="font-size:8.6px;letter-spacing:0.12em;color:#b9cadd;font-weight:600">AETHER-LINK</div>
      <div style="font-size:11.6px;font-weight:700;margin:1px 0 5px">中立驗證與調度層</div>
      <div style="display:flex;flex-direction:column;gap:2px;font-size:8.5px;text-align:left;color:#e3ebf4">
        <span>${icon("cert", { size: 11, color: "#fff", sw: 2 })} 每格每天一張災變證書</span>
        <span>${icon("ban", { size: 11, color: "#fff", sw: 2 })} 不擁有衛星與基地台</span>
        <span>${icon("coins", { size: 11, color: "#fff", sw: 2 })} 新臺幣計價・不發行代幣</span></div></div>`;
  const tel = party("T", "tower", C.ground, "電信業者", "中華・台灣大・遠傳",
    kv("提供", "停機回報、漫遊紀錄") + kv("得到", "即時授權、自動結算") + kv("付費", "平台年費＋證書處理費", MONEY));
  const sat = party("S", "sat", C.ow, "衛星業者", "OneWeb・Starlink・D2D",
    kv("提供", "衛星容量") + kv("得到", "經驗證的真實需求") + kv("收入", "容量費（依證書結算）", MONEY));
  const ncc = party("G", "govt", C.ink2, "NCC／災害應變中心", "",
    kv("得到", "可驗證災情・稽核軌跡") + kv("提供", "規則・監理沙盒"), { style: "width:190px" });
  const ppl = party("U", "users", C.d2d, "受災民眾", "",
    kv("免費", "緊急通訊（公共安全永遠第一）", C.d2d));
  const sla = party("V", "hospital", C.rs, "服務等級用戶", "醫院・金融機構",
    kv("使用", "公共需求滿足後的剩餘容量") + kv("付費", "服務等級保證", MONEY));
  const legend = `<div style="display:flex;flex-direction:column;gap:3px;font-size:8.5px;color:${C.ink2};align-items:flex-start;justify-content:center;padding-left:4px">
      <span><svg width="26" height="6"><path d="M1,3 H25" stroke="${C.ink3}" stroke-width="1.4"/></svg> 服務／資料</span>
      <span><svg width="26" height="6"><path d="M1,3 H25" stroke="${MONEY}" stroke-width="1.4" stroke-dasharray="3.5 2.5"/></svg> 金流（新臺幣）</span></div>`;
  const body = `
  <div style="display:grid;grid-template-columns:170px minmax(0,1fr) 170px;grid-template-rows:auto auto auto;column-gap:32px;row-gap:22px;align-items:center">
    ${legend}<div style="display:flex;justify-content:center">${ncc}</div><div></div>
    ${tel}${center}${sat}
    ${ppl}<div></div>${sla}
  </div>`;
  const svc = (a, b, from, to, o = {}) => ({ a, b, from, to, color: C.ink3, w: 1.2, gap: 2, ...o });
  const pay = (a, b, from, to, o = {}) => ({ a, b, from, to, color: MONEY, w: 1.2, gap: 2, dash: true, ...o });
  const links = [
    svc("T", "P", "r", "l", { fa: 0.35, aligny: true, arrow: "both" }),
    pay("T", "P", "r", "l", { fa: 0.72, aligny: true }),
    svc("P", "S", "r", "l", { fa: 0.35, aligny: true, arrow: "both" }),
    pay("P", "S", "r", "l", { fa: 0.72, aligny: true }),
    svc("G", "P", "b", "t", { fa: 0.5, alignx: true, arrow: "both" }),
    svc("P", "U", "b", "r", { fa: 0.22, route: "vh", radius: 6 }),
    svc("P", "V", "b", "l", { fa: 0.66, fb: 0.32, route: "vh", radius: 6 }),
    pay("V", "P", "l", "b", { fa: 0.78, fb: 0.56, route: "hv", radius: 6 }),
  ];
  return { body, links };
};
