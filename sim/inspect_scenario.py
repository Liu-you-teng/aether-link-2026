#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inspect_scenario.py — 把 S9 的三個輸出檔「翻成人看得懂的樣子」
 
S9 的輸出是給程式讀的壓縮 JSON（一整行），直接打開很難看。這支程式會：
  1. 印出三個檔案各自的內容摘要與範例紀錄
  2. 產生總覽圖 out/scenario/scenario_overview_en.png（＋有中文字型時 _zh.png；地圖＋時間軸），需要 matplotlib
 
執行：python3 sim/inspect_scenario.py
"""
import json
import os
from collections import Counter
 
import figlang
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCN = os.path.join(ROOT, "out", "scenario")
 
 
def load(name):
    with open(os.path.join(SCN, name), encoding="utf-8") as f:
        return json.load(f)
 
 
def show(title, obj):
    print("  " + title)
    for line in json.dumps(obj, ensure_ascii=False, indent=2).splitlines():
        print("    " + line)
 
 
def main():
    world, obs, truth = load("world.json"), load("observations.json"), load("eval_only_truth.json")
    for n in ("world.json", "observations.json", "eval_only_truth.json"):
        print("%-24s %8.1f KB" % ("out/scenario/" + n, os.path.getsize(os.path.join(SCN, n)) / 1024))
 
    # ---------------- world.json ----------------
    cells, sites = world["cells"], world["sites"]
    print("\n[1] world.json — 公開的世界設定（網格、基地台、颱風路徑）")
    print("  網格 %d 格（陸地 %d、海洋 %d），範圍 %s" % (len(cells), sum(c["land"] for c in cells),
                                                 sum(not c["land"] for c in cells), world["bbox"]))
    for car in world["carriers"]:
        ss = [s for s in sites if s["carrier"] == car]
        print("  電信 %s：%d 座基地台，強化站 %d 座" % (car, len(ss), sum(s["hardened"] for s in ss)))
    show("範例：人口最密的網格（花蓮市）", max((c for c in cells if c["land"]), key=lambda c: c["pop"]))
    show("範例：一座基地台", sites[0])
 
    # ---------------- observations.json ----------------
    print("\n[2] observations.json — 六位證人的紀錄（S10 判官只能讀這個檔）")
    for m, n in Counter(o["modality"] for o in obs).most_common():
        valid = sum(o["quality"]["valid"] for o in obs if o["modality"] == m)
        print("  %-14s %4d 筆（有效 %d）" % (m, n, valid))
    for m in ("bts_heartbeat", "sar", "optical", "night_lights"):
        show("範例：%s" % m, next(o for o in obs if o["modality"] == m))
 
    # ---------------- eval_only_truth.json ----------------
    print("\n[3] eval_only_truth.json — 上帝視角的真相（只在最後計分時讀）")
    ls = [t for t in truth["landslide_time_h"] if t is not None]
    print("  土石流網格 %d 格，發生於第 %.1f 到 %.1f 小時" % (len(ls), min(ls), max(ls)))
    print("  謊報者：電信 %s，第 %g 到 %g 小時，站點 %s" % (truth["fraud"]["carrier"], truth["fraud"]["start_h"],
                                                   truth["fraud"]["end_h"], ", ".join(truth["fraud"]["sites"])))
    print("  每 6 小時的基地台狀態（真相）：")
    for h in range(0, len(truth["site_cause_hourly"]), 6):
        c = Counter(truth["site_cause_hourly"][h])
        print("    第 %2d 小時：停電型 %3d 座、毀損型 %3d 座" % (h, c.get("power", 0), c.get("destroyed", 0)))
 
    make_figure(world, obs, truth)
 
 
def make_figure(world, obs, truth):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("\n[圖] 沒有安裝 matplotlib，略過總覽圖（pip install matplotlib 後重跑即可）")
        return
    print()
    for lang, L in figlang.languages(plt):
        fig = draw(plt, L, world, obs, truth)
        dst = figlang.path(SCN, "scenario_overview", lang)
        fig.savefig(dst, dpi=150, facecolor=fig.get_facecolor())
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
def draw(plt, L, world, obs, truth):
    INK, INK2, GRID, LAND, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#ecebe7", "#fcfcfb"
    CAR = {"A": "#2a78d6", "B": "#eb6834", "C": "#1baf7a"}          # 類別色固定順序 1-3
    POWER, DESTROY, FAKE = "#2a78d6", "#eb6834", "#1baf7a"
 
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(14, 6.2), gridspec_kw={"width_ratios": [1, 1.35]})
    fig.patch.set_facecolor(SURF)
 
    # ---------------- 左：地圖 ----------------
    g = world["grid_deg"]
    ls_time = truth["landslide_time_h"]
    for c, t in zip(world["cells"], ls_time):
        x0, y0 = c["lon"] - g / 2, c["lat"] - g / 2
        if c["land"]:
            ax.add_patch(plt.Rectangle((x0, y0), g, g, facecolor=LAND, edgecolor=SURF, lw=0.6))
        if t is not None:
            ax.add_patch(plt.Rectangle((x0, y0), g, g, facecolor="none", edgecolor=INK2, hatch="////", lw=0))
    fraud = set(truth["fraud"]["sites"])
    for car, col in CAR.items():
        ss = [s for s in world["sites"] if s["carrier"] == car]
        ax.scatter([s["lon"] for s in ss], [s["lat"] for s in ss], s=28, color=col, edgecolor=SURF, lw=1.2,
                   zorder=3, label=L("電信 %s（%d 座）" % (car, len(ss)), "Carrier %s (%d)" % (car, len(ss))))
    fs = [s for s in world["sites"] if s["site_id"] in fraud]
    ax.scatter([s["lon"] for s in fs], [s["lat"] for s in fs], s=110, facecolor="none", edgecolor=INK, lw=1.4,
               zorder=4, label=L("謊報站點（%d 座）" % len(fs), "Fraud sites (%d)" % len(fs)))
    trk = world["typhoon_track"]
    ax.plot([p[1] for p in trk], [p[0] for p in trk], color=INK2, lw=2, ls="--", zorder=2,
            label=L("颱風中心路徑（每小時）", "Typhoon track"))
    n_ls = sum(t is not None for t in ls_time)
    ax.add_patch(plt.Rectangle((0, 0), 0, 0, facecolor="none", edgecolor=INK2, hatch="////",
                               label=L("土石流網格（%d 格）" % n_ls, "Landslide cells (%d)" % n_ls)))
    b = world["bbox"]
    ax.set_xlim(b[1], b[3]); ax.set_ylim(b[0], b[2]); ax.set_aspect(1 / 0.9135)   # cos(24°) 校正經緯比例
    ax.set_facecolor(SURF)
    ax.set_xlabel(L("經度（°E）", "Longitude (°E)"), color=INK2); ax.set_ylabel(L("緯度（°N）", "Latitude (°N)"), color=INK2)
    ax.set_title(L("花蓮模擬區：775 格（0.01°，約 1.11 × 1.02 km）", "Hualien grid: 775 cells of 0.01°"),
                 color=INK, loc="left", fontsize=12)
    ax.text(121.66, 23.93, L("海", "Sea"), color=INK2, fontsize=11)
    ax.text(121.47, 24.17, L("中央山脈", "Mountains"), color=INK2, fontsize=11)
    ax.legend(loc="lower left", fontsize=8.5, frameon=True, facecolor=SURF, edgecolor=GRID)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
 
    # ---------------- 右：時間軸 ----------------
    hours = list(range(len(truth["site_cause_hourly"])))
    power = [sum(1 for c in row if c == "power") for row in truth["site_cause_hourly"]]
    destroyed = [sum(1 for c in row if c == "destroyed") for row in truth["site_cause_hourly"]]
    # 謊報：回報停機但實際正常（由心跳紀錄重建回報狀態）
    sid = [s["site_id"] for s in world["sites"]]
    reported = [[1] * len(sid) for _ in hours]
    events = sorted(((o["t_s"] - world["t_epoch0"]) / 3600, o["source_id"][4:], o["feature"]["value"] == 0)
                    for o in obs if o["modality"] == "bts_heartbeat")
    state = {s: True for s in sid}
    ei = 0
    for h in hours:
        while ei < len(events) and events[ei][0] <= h:
            state[events[ei][1]] = events[ei][2]
            ei += 1
        reported[h] = [state[s] for s in sid]
    fake = [sum(1 for i in range(len(sid)) if truth["site_up_hourly"][h][i] and not reported[h][i]) for h in hours]
 
    bx.axvspan(truth["fraud"]["start_h"], truth["fraud"]["end_h"], color=GRID, alpha=0.45, lw=0)
    bx.text(truth["fraud"]["start_h"] + 0.8, 79, L("C 謊報期間", "Fraud window"), color=INK2, fontsize=9)
    for x, lab in ((10, L("登陸", "landfall")), (24.5, L("光學", "optical")), (30, "SAR")):
        bx.axvline(x, color=INK2, lw=1, ls=":")
        bx.text(x + 0.4, 84, lab, color=INK2, fontsize=9)
    bx.plot(hours, power, color=POWER, lw=2, label=L("停電型停機（真相）", "Down: power (truth)"))
    bx.plot(hours, destroyed, color=DESTROY, lw=2, label=L("毀損型停機（真相）", "Down: destroyed (truth)"))
    bx.plot(hours, fake, color=FAKE, lw=2, label=L("謊報：回報停機但實際正常", "Fake: reported down, actually up"))
    bx.set_xlim(0, hours[-1]); bx.set_ylim(0, 90)
    bx.set_xlabel(L("颱風開始後的小時數（h0 = 第 1 天 10:00）", "Hours since start (h0 = day 1 10:00)"), color=INK2)
    bx.set_ylabel(L("基地台數（座，共 155）", "Sites (of 155)"), color=INK2)
    bx.set_title(L("基地台停機時間軸：真相 vs 謊報", "Site outages over time: truth vs fraud"),
                 color=INK, loc="left", fontsize=12)
    bx.grid(axis="y", color=GRID, lw=0.6); bx.set_axisbelow(True)
    bx.set_facecolor(SURF)
    for s in ("top", "right"):
        bx.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        bx.spines[s].set_color(GRID)
    bx.tick_params(colors=INK2, labelsize=8)
    bx.legend(loc="upper right", fontsize=9, frameon=False, bbox_to_anchor=(1.0, 0.93))
 
    fig.tight_layout()
    return fig
 
 
if __name__ == "__main__":
    main()