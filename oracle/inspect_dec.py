#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inspect_dec.py — S10 判災引擎的結果圖 out/dec/dec_overview_en.png（＋有中文字型時 _zh.png）
 
三張子圖：
  左  第 MAP_H 小時的災變證書地圖（淺灰＝正常、黃＝疑似（已開漫遊）、紅＝確認、深灰＝駁回），
      黑圈＝真相中的謊報站點、×＝被誤駁的真實停電站（只用來對照，引擎本身看不到真相）
  中  每小時各狀態的網格數，看出「先黃燈、衛星證據到了再轉紅或駁回」的過程
  右  三種政策的成績：真災認列率越高越好、謊報接受率越低越好
 
執行：python3 oracle/inspect_dec.py（需先跑 python3 oracle/dec_engine.py）
"""
import json
import os
import sys
from collections import Counter
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import figlang  # noqa: E402
MAP_H = 42                       # 謊報進行中、SAR 已過境：四種狀態同時出現
 
 
def load(sub, name):
    with open(os.path.join(ROOT, "out", sub, name), encoding="utf-8") as f:
        return json.load(f)
 
 
def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
 
    world, truth = load("scenario", "world.json"), load("scenario", "eval_only_truth.json")
    dec, metrics = load("dec", "dec_hourly.json"), load("dec", "metrics.json")
    out_dir = os.path.join(ROOT, "out", "dec")
    for lang, L in figlang.languages(plt):
        fig = draw(plt, L, world, truth, dec, metrics)
        dst = figlang.path(out_dir, "dec_overview", lang)
        fig.savefig(dst, dpi=150, facecolor=fig.get_facecolor())
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
def draw(plt, L, world, truth, dec, metrics):
    INK, INK2, GRID, LAND, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#ecebe7", "#fcfcfb"
    ST = {"CONFIRMED": ("#d63c2f", L("紅燈：確認受災（可結算）", "Confirmed (settle)")),
          "SUSPECTED": ("#e8b02a", L("黃燈：疑似（漫遊已開，待證據）", "Suspected (roaming on)")),
          "REJECTED": ("#52514e", L("駁回：證據不支持", "Rejected"))}
 
    fig, (ax, tx, bx) = plt.subplots(1, 3, figsize=(18, 7.0), gridspec_kw={"width_ratios": [1, 1.25, 0.95]})
    fig.patch.set_facecolor(SURF)
 
    # ---------------- 左：證書地圖 ----------------
    g = world["grid_deg"]
    states = dec["states"][MAP_H]
    for c in world["cells"]:
        if not c["land"]:
            continue
        st = states.get(c["cell_id"])
        col = ST[st][0] if st else LAND
        ax.add_patch(plt.Rectangle((c["lon"] - g / 2, c["lat"] - g / 2), g, g, facecolor=col, edgecolor=SURF, lw=0.5))
    fraud = set(truth["fraud"]["sites"])
    fs = [s for s in world["sites"] if s["site_id"] in fraud]
    ax.scatter([s["lon"] for s in fs], [s["lat"] for s in fs], s=90, facecolor="none", edgecolor=INK, lw=1.4,
               zorder=4, label=L("真相：謊報站點（引擎看不到）", "Truth: fraud sites"))
    # 誤駁：真相是仍在停電，卻被即時判定駁回（夜光解析度 ~1 km，看到社區復電，看不到單站尚未接回市電）
    wr = [s for n, s in enumerate(world["sites"])
          if dec["site_state_hourly"][MAP_H][n] == 3 and not truth["site_up_hourly"][MAP_H][n]]
    ax.scatter([s["lon"] for s in wr], [s["lat"] for s in wr], s=70, marker="x", color=INK, lw=2.0, zorder=5,
               label=L("真相：誤駁的真實停電站（%d 座）" % len(wr), "Truth: wrongly rejected (%d)" % len(wr)))
    for k, (col, lab) in ST.items():
        n = sum(1 for v in states.values() if v == k)
        ax.add_patch(plt.Rectangle((0, 0), 0, 0, facecolor=col, label="%s %d" % (lab, n)))
    ax.add_patch(plt.Rectangle((0, 0), 0, 0, facecolor=LAND, label=L("正常／無基地台", "Normal / no coverage")))
    b = world["bbox"]
    ax.set_xlim(b[1], b[3]); ax.set_ylim(b[0], b[2]); ax.set_aspect(1 / 0.9135)
    ax.set_facecolor(SURF)
    ax.set_title(L("災變證書地圖：第 %d 小時" % MAP_H, "DEC map at hour %d" % MAP_H), color=INK, loc="left", fontsize=12)
    ax.set_xlabel(L("經度（°E）", "Longitude (°E)"), color=INK2); ax.set_ylabel(L("緯度（°N）", "Latitude (°N)"), color=INK2)
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.11), ncol=2, fontsize=8, frameon=False)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
 
    # ---------------- 中：狀態時間軸 ----------------
    hours = list(range(len(dec["states"])))
    for k, (col, lab) in ST.items():
        tx.plot(hours, [Counter(s.values()).get(k, 0) for s in dec["states"]], color=col, lw=2.2, label=lab)
    hz = metrics["hazard_window_h"]
    tx.axvspan(hz[0], hz[1], color="#2a78d6", alpha=0.10, lw=0)
    tx.text(hz[0] + 0.5, 352, L("GNSS-R 強風危害窗", "GNSS-R hazard"), color=INK2, fontsize=9)
    tx.axvspan(truth["fraud"]["start_h"], truth["fraud"]["end_h"], color=GRID, alpha=0.45, lw=0)
    tx.text(truth["fraud"]["start_h"] + 0.5, 325, L("C 謊報期間（真相）", "Fraud window (truth)"), color=INK2, fontsize=9)
    for x, lab in ((24.5, L("光學", "optical")), (metrics["arbiter_first_seen_h"], "SAR"), (MAP_H, L("左圖", "map"))):
        tx.axvline(x, color=INK2, lw=1, ls=":")
        tx.text(x + 0.4, 300, lab, color=INK2, fontsize=9)
    tx.set_xlim(0, hours[-1]); tx.set_ylim(0, 370)
    tx.set_xlabel(L("颱風開始後的小時數", "Hours since start"), color=INK2)
    tx.set_ylabel(L("網格數", "Cells"), color=INK2)
    tx.set_title(L("每小時各燈號網格數（即時判定）", "Cells per DEC state (live)"), color=INK, loc="left", fontsize=12)
    tx.grid(axis="y", color=GRID, lw=0.6); tx.set_axisbelow(True); tx.set_facecolor(SURF)
    tx.legend(loc="upper right", fontsize=8.5, frameon=False, bbox_to_anchor=(1.0, 0.80))
 
    # ---------------- 右：三政策比較 ----------------
    P = metrics["policies"]
    keys = ["P0_manual", "P1_self_report", "P2_aether"]
    names = [L("P0\n人工宣布", "P0\nmanual"), L("P1\n只信自報", "P1\nself-report"), L("P2\n穹頂鏈仲裁", "P2\nAETHER")]
    x = range(len(keys))
    w = 0.38
    rec = [100 * P[k]["legit_recall"] for k in keys]
    fra = [100 * P[k]["fraud_acceptance"] for k in keys]
    b1 = bx.bar([i - w / 2 for i in x], rec, w, color="#2a78d6", label=L("真災認列率（越高越好）", "Legit recall (higher better)"))
    b2 = bx.bar([i + w / 2 for i in x], fra, w, color="#eb6834", label=L("謊報接受率（越低越好）", "Fraud accepted (lower better)"))
    for bars in (b1, b2):
        for r in bars:
            bx.text(r.get_x() + r.get_width() / 2, r.get_height() + 1.5, "%.2f%%" % r.get_height(),
                    ha="center", color=INK, fontsize=9)
    bx.set_xticks(list(x)); bx.set_xticklabels(names, color=INK2)
    bx.set_ylim(0, 118); bx.set_ylabel("%", color=INK2)
    bx.set_title(L("三種判定政策（同一場颱風）", "Three policies, same storm"), color=INK, loc="left", fontsize=12)
    bx.grid(axis="y", color=GRID, lw=0.6); bx.set_axisbelow(True); bx.set_facecolor(SURF)
    bx.legend(loc="upper center", fontsize=8.5, frameon=False, ncol=1, bbox_to_anchor=(0.5, 1.0))
 
    for a in (tx, bx):
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a.spines[s].set_color(GRID)
        a.tick_params(colors=INK2, labelsize=8)
 
    fig.tight_layout()
    return fig
 
 
if __name__ == "__main__":
    main()