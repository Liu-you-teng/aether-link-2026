// 四個痛點的因果鏈：實體損害 → 痛點（信任為根源）→ 後果
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const head = (t, col) => `<div style="font-size:9px;font-weight:700;color:${col || C.ink2};letter-spacing:0.08em;margin-bottom:4px">${t}</div>`;
  const dmg = (id, ic, t, sub) => `
    <div data-id="${id}" style="display:flex;align-items:center;gap:5px;padding:4px 6px;border-radius:6px;background:${C.panel};border:1px solid ${C.line}">
      ${badge(ic, C.ground, 18)}<div style="line-height:1.2"><div style="font-size:9.8px;font-weight:600">${t}</div><div style="font-size:8.4px;color:${C.ink2}">${sub}</div></div></div>`;
  const pain = (id, no, t, sub, root) => `
    <div data-id="${id}" style="display:flex;align-items:center;gap:6px;height:33px;padding:0 7px;border-radius:6px;
        background:${root ? tint(C.red, 0.08) : "#fff"};border:${root ? 1.4 : 1}px solid ${root ? C.red : C.line};${root ? "" : "margin-left:20px"}">
      <span style="font-size:10.5px;font-weight:700;color:${root ? C.red : C.ink};white-space:nowrap">${no}${t}</span>
      <span style="font-size:8.5px;color:${C.ink2};line-height:1.25">${sub}</span>
      ${root ? `<span class="pill" style="background:${C.red};color:#fff;margin-left:auto">根源</span>` : ""}</div>`;
  const res = (id, t, sub) => `
    <div data-id="${id}" style="display:flex;align-items:center;gap:5px;height:33px;padding:0 6px">
      ${icon("alert", { size: 13, color: C.red, sw: 2 })}
      <div style="line-height:1.22"><div style="font-size:9.6px;font-weight:600">${t}</div><div style="font-size:8.4px;color:${C.ink2}">${sub}</div></div></div>`;

  const body = `
  <div style="display:grid;grid-template-columns:120px 1fr 146px;column-gap:26px;align-items:start">
    <div>${head("颱風造成")}
      <div data-id="dmgs" style="display:flex;flex-direction:column;gap:5px;margin-top:8px">
        ${dmg("d1", "towerOff", "基地台受損", "丹娜絲 " + N("danas_bs_60h") + " 座")}
        ${dmg("d2", "boltOff", "市電中斷", "站台備援電力耗盡")}
        ${dmg("d3", "road", "道路阻斷", "搶修與行動車難進入")}
      </div></div>
    <div>${head("四個痛點", C.red)}
      <div data-id="pains" style="display:flex;flex-direction:column;gap:4px">
        ${pain("p1", "一、", "信任", "停機數量由業者自報；<br>位置由手機自報", true)}
        ${pain("p2", "二、", "切換", "星座幾何與雨衰多變，<br>靠人工或固定規則")}
        ${pain("p3", "三、", "成本", "跨業者費用協商分攤，<br>談不攏由 NCC 協調")}
        ${pain("p4", "四、", "速度", "漫遊須等「3 日修復<br>未達 90%」門檻")}
      </div></div>
    <div>${head("後果")}
      <div style="display:flex;flex-direction:column;gap:4px">
        ${res("r1", "謊報轉嫁成本、冒用搶容量", "無法查證，作弊有利可圖")}
        ${res("r2", "換錯鏈路即斷線", "緊急通訊中斷")}
        ${res("r3", "事後對帳、爭議成本高", "人工稽核，結算慢")}
        ${res("r4", "受災者等不到漫遊", "丹娜絲" + N("danas_roaming_delay").replace(/（.*）/, "") + "才啟動")}
      </div></div>
  </div>`;
  const links = [
    { a: "dmgs", b: "pains", from: "r", to: "l", aligny: true, gap: 4, color: C.ground, w: 1.4, label: "加劇", lpos: 0.45, ldy: -8 },
    ...["2", "3", "4"].map((k) => ({ a: "p1", b: "p" + k, from: "b", to: "l", fa: 0.05, route: "vh", color: C.red, w: 1.1, gap: 0, radius: 6 })),
    ...["1", "2", "3", "4"].map((k) => ({ a: "p" + k, b: "r" + k, from: "r", to: "l", color: C.ink3, w: 1.1 })),
  ];
  return { body, links };
};
