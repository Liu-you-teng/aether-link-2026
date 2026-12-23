// 概念圖共用元件
module.exports = function kit({ icon, C }) {
  const tint = (hex, a) => {             // 與白色混合的淡色
    const n = parseInt(hex.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    const m = (v) => Math.round(v + (255 - v) * (1 - a));
    return `rgb(${m(r)},${m(g)},${m(b)})`;
  };
  const badge = (ic, color, size = 20, isz) =>
    `<span class="badge" style="width:${size}px;height:${size}px;background:${tint(color, 0.13)}">${icon(ic, { size: isz || Math.round(size * 0.62), color, sw: 1.9 })}</span>`;
  // 節點：圖示徽章＋標題＋副標
  const node = (id, ic, color, title, sub, o = {}) => `
    <div class="node" data-id="${id}" style="display:flex;align-items:center;gap:6px;padding:${o.pad || "4px 7px 4px 5px"};
      border:1px solid ${o.border || C.line};border-radius:6px;background:${o.bg || "#fff"};${o.style || ""}">
      ${badge(ic, color, o.bs || 20)}
      <span style="display:flex;flex-direction:column;min-width:0;line-height:1.22">
        <span style="font-size:${o.fs || 10}px;font-weight:600;white-space:nowrap">${title}</span>
        ${sub ? `<span style="font-size:${o.sfs || 8.6}px;color:${C.ink2};white-space:nowrap">${sub}</span>` : ""}
      </span>${o.tag ? `<span style="margin-left:auto;padding-left:4px;white-space:nowrap;font-size:8.2px;color:${C.ink3};font-weight:500">${o.tag}</span>` : ""}
    </div>`;
  const pill = (txt, color, solid) => `<span class="pill" style="${solid ? `background:${color};color:#fff` : `border:1px solid ${color};color:${color};line-height:11px`}">${txt}</span>`;
  return { tint, badge, node, pill };
};
