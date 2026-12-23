// 72 小時使用流程（泳道圖）
module.exports = function ({ N, icon, C }) {
  const { tint, badge } = require("./_kit")({ icon, C });
  const cols = [["颱風接近", "登陸前"], ["停機當下", "T₀"], ["數分鐘內", "T₀ ＋ 分鐘"], ["數小時內", "T₀ ＋ 小時"], ["雷達過境", "登陸後約 42 h"], ["修復之後", "結算"]];
  const lanes = [
    ["u", "受災民眾", "users", C.d2d],
    ["p", "本平台", "shield", C.nav],
    ["t", "電信業者", "tower", C.ground],
    ["g", "NCC／應變中心", "govt", C.ink2],
  ];
  const light = { h: ["#5b7fa6", "危害窗"], y: [C.amber, "黃燈"], y2: [C.amber, "秒級黃燈"], r: [C.red, "紅燈"] };
  // [泳道, 欄(1–6), 文字, 燈號]
  const cells = [
    ["u", 2, "本網斷訊"],
    ["u", 3, "自動改連他網或<br>手機直連衛星"],
    ["u", 4, "求救附位置證明<br>中位 " + N("up_d2d_median") + "送出"],
    ["p", 1, "GNSS-R 偵測海面<br>強風，開啟危害窗", "h"],
    ["p", 2, "立即授權漫遊<br>啟動手機直連", "y2"],
    ["p", 3, "C1–C3 預測下一個<br>10 分鐘，先切換", "y"],
    ["p", 4, "C4 經驗證優先；<br>依需求派行動車", "y"],
    ["p", 5, "SAR／UAV 證據→<br>零知識證明→上鏈", "r"],
    ["p", 6, "每格每天一張證書<br>＝結算依據", "r"],
    ["t", 2, "基地台停機<br>心跳中斷即回報"],
    ["t", 3, "漫遊立即開放<br>不必等 3 日門檻"],
    ["t", 6, "漫遊費依證書<br>自動結算"],
    ["g", 4, "行動車派到<br>真正需要的地方"],
    ["g", 5, "紅燈確認或<br>駁回謊報（鏈上）"],
    ["g", 6, "公開稽核軌跡<br>免人工對帳"],
  ];
  const LW = 78, colW = (597 - LW) / 6;
  const head = cols.map(([t, s], i) => `
    <div style="position:absolute;left:${LW + i * colW}px;width:${colW}px;top:0;text-align:center;line-height:1.2">
      <div style="font-size:9.6px;font-weight:700">${t}</div><div style="font-size:8.3px;color:${C.ink2}">${s}</div></div>`).join("");
  const LH = 52, TOP = 34;
  const laneBg = lanes.map(([k, name, ic, col], i) => `
    <div style="position:absolute;left:0;top:${TOP + i * (LH + 5)}px;width:597px;height:${LH}px;border-radius:7px;
       background:${k === "p" ? tint(C.nav, 0.09) : C.panel};border:1px solid ${k === "p" ? tint(C.nav, 0.4) : "#e6eaee"}"></div>
    <div style="position:absolute;left:6px;top:${TOP + i * (LH + 5)}px;height:${LH}px;width:${LW - 10}px;display:flex;align-items:center;gap:5px">
      ${badge(ic, col, 19)}<span style="font-size:9.6px;font-weight:700;line-height:1.2;color:${k === "p" ? C.nav : C.ink}">${name.replace("／", "／<br>")}</span></div>`).join("");
  const grid = cols.map((_, i) => i ? `<div style="position:absolute;left:${LW + i * colW}px;top:${TOP - 4}px;height:${4 * LH + 3 * 5 + 6}px;border-left:1px dashed #d8dee4"></div>` : "").join("");
  // 時間軸
  const axis = `<div style="position:absolute;left:${LW}px;top:27px;width:${6 * colW}px;height:2px;background:linear-gradient(90deg,#c9d3dd,${C.nav})"></div>
    <div style="position:absolute;left:${LW + colW}px;top:21px;transform:translateX(-50%);font-size:8px;color:#fff;background:${C.red};border-radius:6px;padding:0 4px;line-height:12px">登陸</div>`;
  const li = lanes.map((l) => l[0]);
  const box = ([k, c, txt, lt]) => {
    const i = li.indexOf(k), x = LW + (c - 1) * colW + 4, y = TOP + i * (LH + 5) + 6;
    const isP = k === "p";
    const dot = lt ? `<span style="display:inline-flex;align-items:center;gap:2px;font-size:7.8px;font-weight:700;color:${light[lt][0]};margin-bottom:1px">
        <span style="width:6px;height:6px;border-radius:50%;background:${light[lt][0]}"></span>${light[lt][1]}</span><br>` : "";
    return `<div data-id="${k}${c}" style="position:absolute;left:${x}px;top:${y}px;width:${colW - 8}px;height:${LH - 12}px;display:flex;align-items:center;justify-content:center;text-align:center;
      background:#fff;border:1px solid ${isP ? tint(C.nav, 0.55) : C.line};border-radius:5px;font-size:8.5px;line-height:1.22;padding:1px 2px;
      ${isP ? `box-shadow:inset 3px 0 0 ${lt ? light[lt][0] : C.nav}` : ""}"><div>${dot}${txt}</div></div>`;
  };
  const H = TOP + 4 * LH + 3 * 5 + 2;
  const body = `<div style="position:relative;width:597px;height:${H}px">${laneBg}${grid}${axis}${head}${cells.map(box).join("")}</div>`;
  const v = (a, b, from, to, col, label, o = {}) => ({ a, b, from, to, color: col, w: 1.15, alignx: true, fa: o.fa ?? 0.5, label, lpos: 0.5, gap: 1, ...o });
  const links = [
    { a: "p1", b: "p2", from: "r", to: "l", color: C.nav, w: 1.15, gap: 1 },
    { a: "p2", b: "p3", from: "r", to: "l", color: C.nav, w: 1.15, gap: 1 },
    { a: "p3", b: "p4", from: "r", to: "l", color: C.nav, w: 1.15, gap: 1 },
    { a: "p4", b: "p5", from: "r", to: "l", color: C.nav, w: 1.15, gap: 1 },
    { a: "p5", b: "p6", from: "r", to: "l", color: C.nav, w: 1.15, gap: 1 },
    v("t2", "p2", "t", "b", C.ground, null, { fa: 0.3 }),
    { a: "p2", b: "t3", from: "r", to: "l", fa: 0.86, route: "hvh", mid: LW + 2 * colW, color: C.amber, w: 1.15, gap: 0, radius: 3 },
    v("p3", "u3", "t", "b", C.d2d, null),
    v("u4", "p4", "b", "t", C.d2d, null, { fa: 0.3 }),
    v("p4", "g4", "b", "t", C.nav, null, { fa: 0.7 }),
    v("p5", "g5", "b", "t", C.red, null),
    v("p6", "t6", "b", "t", C.red, null),
  ];
  return { body, links };
};
