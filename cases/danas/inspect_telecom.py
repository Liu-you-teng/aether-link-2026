#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inspect_telecom.py — 丹娜絲颱風真實通訊災情時間序列（cases/danas/telecom_timeline.json）的摘要與圖
 
做三件事：
  1. 換算「登陸後第幾小時」，算出基地台與電力的待修比例
  2. 以兩個有數字的時點擬合基地台修復的指數衰減（半衰期），並與 S9 模擬的修復速度比較
  3. 出圖 out/cases/danas_telecom_{en,zh}.png：左＝待修比例曲線；右＝從登陸到開通跨業者漫遊的時間
 
執行：python3 cases/danas/inspect_telecom.py
"""
import json
import math
import os
import sys
from datetime import datetime
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import figlang  # noqa: E402
 
with open(os.path.join(HERE, "telecom_timeline.json"), encoding="utf-8") as f:
    D = json.load(f)
T0 = datetime.fromisoformat(D["event"]["landfall"])
P0_ASSUMED_DELAY_H = 12.0          # S10 的 P0 假設：登陸後 12 小時人工宣布（見 oracle/dec_engine.py）
S9_LANDFALL_H = 10.0               # S9 花蓮情境的登陸時刻（sim/scenario_hualien.py）
ROAMING_EARLIEST = "2025-08-01T00:00:00+08:00"   # 報導僅寫「8 月」，取最早可能時刻作為下限
 
 
def hours(t):
    return (datetime.fromisoformat(t) - T0).total_seconds() / 3600.0
 
 
def base_station_series():
    pts = [(hours(r["t"]), r["pending"] / r["damaged"] if r["damaged"] else 0.0, r)
           for r in D["national_base_stations"] if r["pending"] is not None]
    return pts
 
 
def power_series():
    out = []
    for r in D["national_power_households"]:
        if hours(r["t"]) < 0:           # 登陸前的累計戶數基數太小，比例不具可比性
            continue
        if "restored_rate" in r:
            frac = 1.0 - r["restored_rate"]
        elif r.get("out"):
            frac = r["pending"] / r["out"]
        else:
            continue
        out.append((hours(r["t"]), frac, r))
    return out
 
 
def s9_series():
    """S9 模擬中「停機站數 ÷ 尖峰停機站數」對登陸後小時；沒有 S9 輸出就略過。"""
    p = os.path.join(ROOT, "out", "scenario", "eval_only_truth.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        truth = json.load(f)
    down = [sum(1 for u in row if not u) for row in truth["site_up_hourly"]]
    peak = max(down)
    return [(h - S9_LANDFALL_H, d / peak) for h, d in enumerate(down)]
 
 
def main():
    bs, pw, s9 = base_station_series(), power_series(), s9_series()
    print("[丹娜絲] 登陸 %s（%s）" % (D["event"]["landfall"], D["event"]["landfall_place"]))
    print("全國基地台待修比例（待修 ÷ 累計受損）：")
    for h, frac, r in bs:
        print("  登陸後 %+6.1f h  受損 %5s  待修 %4s  → %5.1f%%   [%s]" % (h, r["damaged"], r["pending"], 100 * frac, r["src"]))
    print("全國停電待復電比例：")
    for h, frac, r in pw:
        print("  登陸後 %+6.1f h  → %5.1f%%   [%s]" % (h, 100 * frac, r["src"]))
 
    (h1, f1, _), (h2, f2, _) = [p for p in bs if p[1] > 0][:2]
    k = math.log(f1 / f2) / (h2 - h1)
    print("基地台修復指數擬合（%s→%s 兩點）：k = %.4f /h，半衰期 %.1f h" % (bs[1][2]["src"], bs[2][2]["src"], k, math.log(2) / k))
    eta = hours(D["national_base_stations"][2]["eta"])
    print("官方預估全數修復：登陸後 %.0f h；第 16 次會報（登陸後 %.0f h）仍「部分待修」"
          % (eta, hours(D["national_base_stations"][3]["t"])))
    if s9:
        look = {round(h1): None, round(h2): None}
        for h, frac in s9:
            if round(h) in look:
                look[round(h)] = frac
        print("與 S9 模擬比較（停機 ÷ 尖峰）：" + "；".join(
            "登陸後 %d h 真實 %.0f%% / 模擬 %.0f%%" % (hh, 100 * ff, 100 * look[round(hh)])
            for hh, ff in ((h1, f1), (h2, f2)) if look.get(round(hh)) is not None))
    roam = D["disaster_roaming"][0]
    roam_lb_d = int(hours(ROAMING_EARLIEST) // 24)
    print("跨業者災害漫遊：%s 於 %s 首次啟動先導 → 距登陸至少 %d 天" % (roam["t"], roam["area"], roam_lb_d))
    a = D["satellite_and_mobile_assets"][0]
    print("衛星與行動資產（%s）：行動基地臺車 %d 輛、OneWeb 衛星行動車 %d 輛 → %s"
          % (a["t"][:10], a["mobile_bts_trucks"], a["satellite_trucks_oneweb"], a["area"]))
    make_figure(bs, pw, s9, k, eta, roam_lb_d)
 
 
def make_figure(bs, pw, s9, k, eta, roam_lb_d):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[圖] 沒有安裝 matplotlib，略過")
        return
    out_dir = os.path.join(ROOT, "out", "cases")
    os.makedirs(out_dir, exist_ok=True)
    for lang, L in figlang.languages(plt):
        fig = draw(plt, L, bs, pw, s9, k, eta, roam_lb_d)
        dst = figlang.path(out_dir, "danas_telecom", lang)
        fig.savefig(dst, dpi=150, facecolor=fig.get_facecolor())
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
def draw(plt, L, bs, pw, s9, k, eta, roam_lb_d):
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    BS, PW = "#2a78d6", "#eb6834"
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(15, 5.6), gridspec_kw={"width_ratios": [1.6, 1]})
    fig.patch.set_facecolor(SURF)
 
    # ---------------- 左：待修比例 ----------------
    if s9:
        ax.plot([h for h, _ in s9], [100 * f for _, f in s9], color=GRID, lw=2,
                label=L("S9 模擬：停機站 ÷ 尖峰", "S9 sim: sites down / peak"))
    h0 = bs[1][0]
    xs = [h0 + i for i in range(int(eta - h0) + 1)]
    ax.plot(xs, [100 * bs[1][1] * math.exp(-k * (x - h0)) for x in xs], color=BS, lw=1.5, ls="--",
            label=L("基地台指數擬合（半衰期 %.0f h；60 h 後為外推）" % (math.log(2) / k), "Base-station fit (half-life %.0f h; extrapolated after 60 h)" % (math.log(2) / k)))
    ax.plot([h for h, _, _ in bs], [100 * f for _, f, _ in bs], "o", color=BS, ms=8, mec=SURF, mew=2,
            label=L("基地台待修 ÷ 受損（真實）", "Base stations pending / damaged (real)"))
    ax.plot([h for h, _, _ in pw], [100 * f for _, f, _ in pw], "s", color=PW, ms=8, mec=SURF, mew=2,
            label=L("停電待復電比例（真實）", "Power pending (real)"))
    for h, f, r in bs[1:]:
        ax.annotate("%d / %d" % (r["pending"], r["damaged"]), (h, 100 * f), xytext=(8, 6),
                    textcoords="offset points", color=INK2, fontsize=9)
    ax.axvline(0, color=INK2, lw=1, ls=":")
    ax.text(1.5, 92, L("登陸 7/6 23:40", "landfall"), color=INK2, fontsize=9)
    ax.axvline(eta, color=INK2, lw=1, ls=":")
    ax.text(eta - 1.5, 92, L("官方預估\n全數修復", "official ETA\nfull repair"), color=INK2, fontsize=9, ha="right")
    ax.set_xlim(-12, 120); ax.set_ylim(0, 100)
    ax.set_xlabel(L("登陸後小時數", "Hours since landfall"), color=INK2)
    ax.set_ylabel(L("仍待修復的比例（%）", "Still pending (%)"), color=INK2)
    ax.set_title(L("丹娜絲：基地台修復比電力慢（全國，官方報告）", "Danas: base stations recover slower than power"),
                 color=INK, loc="left", fontsize=12)
    ax.legend(loc="upper right", fontsize=8.5, frameon=False, bbox_to_anchor=(1.0, 0.86))
 
    # ---------------- 右：漫遊開通時間 ----------------
    rows = [(L("2025 實際：災害漫遊先導", "2025 actual: roaming pilot"), roam_lb_d, L("≥ %d 天（8 月）" % roam_lb_d, "≥ %d days (Aug)" % roam_lb_d)),
            (L("S10 P0：人工宣布（假設）", "S10 P0: manual (assumed)"), P0_ASSUMED_DELAY_H / 24, L("0.5 天", "0.5 day")),
            (L("S10 P2：穹頂鏈黃燈", "S10 P2: AETHER yellow"), 0.0, L("0 天（停機當下）", "0 (at outage)"))]
    y = list(range(len(rows)))[::-1]
    bx.barh(y, [r[1] for r in rows], height=0.5, color=[INK2, GRID, BS])
    for yy, r in zip(y, rows):
        bx.text(max(r[1], 0) + 0.4, yy, r[2], va="center", color=INK, fontsize=9.5)
    bx.set_yticks(y); bx.set_yticklabels([r[0] for r in rows], color=INK2, fontsize=9.5)
    bx.set_xlim(0, roam_lb_d * 1.35)
    bx.set_xlabel(L("從登陸到開通跨業者漫遊（天）", "Landfall to cross-carrier roaming (days)"), color=INK2)
    bx.set_title(L("跨業者漫遊：等一個月 vs 停機當下", "Cross-carrier roaming: a month vs. instantly"),
                 color=INK, loc="left", fontsize=12)
 
    for a in (ax, bx):
        a.set_facecolor(SURF)
        a.grid(axis="x" if a is bx else "y", color=GRID, lw=0.6); a.set_axisbelow(True)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a.spines[s].set_color(GRID)
        a.tick_params(colors=INK2, labelsize=8)
    fig.text(0.01, 0.01, L("資料：中央災害應變中心第 6、9 報、第 16 次工作會報、7/10 新聞稿；行政院懶人包；iThome；公視。"
                           "真實數字為全國層級；S9 為花蓮模擬情境，僅比較修復速度。",
                           "Sources: Central EOC reports 6 & 9, 16th meeting, 7/10 press release; Executive Yuan; iThome; PTS. "
                           "Real numbers are national; S9 is the simulated Hualien scenario, compared for recovery speed only."),
             color=INK2, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return fig
 
 
if __name__ == "__main__":
    main()