// 效益總覽：廣域數字（左）＋情境人物阿海的一夜（右）
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const STEP = C.d2d;
  const tag = (n) => `<span class="badge" style="width:14px;height:14px;background:${STEP};color:#fff;font-size:8.4px;font-weight:700">${n}</span>`;
  const card = (id, ic, col, label, big, cmp, steps) => `
    <div data-id="${id}" style="border:1px solid ${C.line};border-radius:7px;padding:5px 8px 6px;background:#fff;position:relative">
      <div style="display:flex;align-items:center;gap:4px;font-size:8.6px;color:${C.ink2};font-weight:600">${icon(ic, { size: 11, color: col, sw: 2.1 })}${label}
        <span style="margin-left:auto;display:flex;gap:2px">${steps.map(tag).join("")}</span></div>
      <div style="font-size:18px;font-weight:800;letter-spacing:-0.02em;line-height:1.15;margin-top:1px;color:${C.ink}">${big}</div>
      <div style="font-size:8.4px;color:${C.ink2};line-height:1.2">${cmp}</div></div>`;
  const cost = N("cost_mainnet").replace("約新臺幣 ", "").replace(" 元", "");
  const cards = [
    card("c1", "users", C.d2d, "受災用戶時間的服務比例", N("e1_l3"), "只有本網：0%", ["1"]),
    card("c2", "exchange", C.ow, "無預警斷線", "−" + N("e2_cut"), `每用戶小時 ${N("e2_greedy")} → ${N("e2_pred")} 次`, ["1"]),
    card("c3", "finger", C.pos, "手機直連容量被冒用", N("e3_ver_imp"), "依宣稱優先：" + N("e3_claim_imp"), ["2"]),
    card("c4", "sms", C.d2d, "現場證明 60 分鐘內上鏈", N("up_d2d_60"), "只有地面：" + N("up_ground_undeliv") + " 送不出", ["3"]),
    card("c5", "gavel", C.rs, "謊報被接受", N("p2_fraud"), "只信業者自報：" + N("p1_fraud"), ["4"]),
    card("c6", "coins", "#b8621b", "一場颱風的上鏈成本", `<span style="font-size:11px;font-weight:700">約新臺幣 </span>${cost}<span style="font-size:11px;font-weight:700"> 元</span>`,
      N("certs") + " 張證書・公開可稽核", ["5"]),
  ];
  const steps = [
    ["1", "颱風夜，三家基地台都斷了", "手機在本網斷訊的同一刻，改連手機直連衛星"],
    ["2", "求援訊息附上位置證明", "證明他在這一格，頻寬不被冒用者搶走"],
    ["3", "不到一分鐘送出災區", "證明只有兩則簡訊大小"],
    ["4", "隔天雷達衛星過境", "證實魚塭旁堤岸變化，證書轉為紅燈"],
    ["5", "費用依證書自動結算", "業者之間不必人工對帳"],
  ];
  const tl = steps.map(([n, t, s], i) => `
    <div style="display:flex;gap:7px;position:relative">
      <div style="display:flex;flex-direction:column;align-items:center;flex:none">
        <span class="badge" style="width:16px;height:16px;background:${STEP};color:#fff;font-size:9px;font-weight:700">${n}</span>
        ${i < 4 ? `<span style="flex:1;width:1.4px;background:${tint(STEP, 0.45)};margin:2px 0 -1px"></span>` : ""}</div>
      <div style="line-height:1.25;padding-top:1px;padding-bottom:${i < 4 ? 11 : 0}px"><div style="font-size:9.4px;font-weight:700">${t}</div><div style="font-size:8.3px;color:${C.ink2}">${s}</div></div>
    </div>`).join("");
  const body = `
  <div style="display:grid;grid-template-columns:minmax(0,1fr) 206px;column-gap:16px">
    <div>
      <div style="font-size:9px;font-weight:700;color:${C.ink2};letter-spacing:0.08em;margin-bottom:4px">廣域：同一颱風世界的對照數字</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">${cards.join("")}</div></div>
    <div style="border-left:1px dashed ${C.line};padding-left:12px">
      <div style="display:flex;align-items:baseline;gap:5px;margin-bottom:6px">
        <span style="font-size:9px;font-weight:700;color:${STEP};letter-spacing:0.08em">個人：阿海的颱風夜</span>
        <span style="font-size:7.8px;color:${C.ink3}">情境人物，非真實個案</span></div>
      ${tl}</div>
  </div>`;
  return { body, links: [] };
};
