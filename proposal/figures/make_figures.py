#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_figures.py — 構想書（與論文）的期刊級數據圖：全部由實驗輸出重新繪製，不手繪、不手填數字

在實驗室電腦執行（真實 TLE、丹娜絲 Sentinel-1 都在那台電腦上）：
    python3 proposal/figures/make_figures.py            # 全部
    python3 proposal/figures/make_figures.py e1 uplink  # 只畫指定的圖
輸出：proposal/figures/out/<名稱>.png（300 dpi，組版程式自動嵌入 Word）＋ .pdf（向量）

| 名稱 | 構想書位置 | 資料類型 | 來源 |
|---|---|---|---|
| danas_timeline     | 三-1 | 真實 | cases/danas/telecom_timeline.json |
| s1_scenes          | 三-1 | 真實 | out/cases/danas_sar_figdata.npz（S13） |
| e1_necessity       | 三-2 | 模擬 | out/comms/s12_results.json |
| uplink_cdf         | 三-2 | 模擬 | edge/s14_uplink.py（重算） |
| restore_calibration| 三-3 | 真實＋模擬 | sim/calibrate_restoration.py（重算） |
| constellation      | 二-2 | 實測（真實 TLE） | out/comms/visibility.json、link_quality.json |
| rain_fade          | 三-3 | 模擬（真實 TLE＋颱風雨場） | comms/link_quality.py（重算） |
| dec_map            | 三-3 | 模擬 | out/dec/、out/scenario/ |
| sar_change         | 三-3 | 真實 | out/cases/danas_sar_figdata.npz、danas_sar_change.json |
| packet             | 三-3 | 實測 | edge/proof_packet.py（欄位規格） |
| gantt              | 三-3 | 規劃 | 本檔 GANTT |
| e3_capacity        | 三-4 | 模擬 | out/comms/s12_results.json |
"""
import json
import math
import os
import sys
from datetime import date

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, "sim"), os.path.join(ROOT, "comms"), os.path.join(ROOT, "edge"), os.path.join(ROOT, "cases", "danas")):
    sys.path.insert(0, p)
import journal as J  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402


def load(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        raise FileNotFoundError(rel)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def pct(ax, axis="y"):
    fmt = plt.FuncFormatter(lambda v, _: "%g%%" % (100 * v))
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


# ======================================================================== 三-1 丹娜絲真實數據
def danas_timeline():
    import calibrate_restoration as CR
    bs = CR.series("national_base_stations", ("pending", "damaged"))
    pw = CR.series("national_power_households", ("pending", "out"))
    f = J.fig(7.2)
    ax = f.add_axes([0.08, 0.15, 0.62, 0.78])
    hb, yb = [p[0] for p in bs], [p[1] for p in bs]
    hp, yp = [p[0] for p in pw], [p[1] for p in pw]
    k = math.log(yb[0] / yb[1]) / (hb[1] - hb[0])
    hh = np.linspace(hb[0], 130, 200)
    ax.plot(hh, yb[0] * np.exp(-k * (hh - hb[0])), color=J.STARLINK, lw=1.0, ls="--", zorder=2)
    ax.plot(hp, yp, color=J.GROUND, lw=1.0, zorder=2)
    ax.fill_between(np.linspace(hb[0], hb[1], 50), np.interp(np.linspace(hb[0], hb[1], 50), hp, yp),
                    yb[0] * np.exp(-k * (np.linspace(hb[0], hb[1], 50) - hb[0])), color=J.STARLINK, alpha=0.12, lw=0, zorder=1)
    ax.plot(hb, yb, "o", color=J.STARLINK, ms=5.5, zorder=3)
    ax.plot(hp, yp, "s", color=J.GROUND, ms=4.5, zorder=3)
    for h, y, src in bs:
        ax.annotate("%s %.0f%%" % ({"R09": "第 9 報", "EY": "行政院"}.get(src, src), 100 * y), (h, y), xytext=(6, 4),
                    textcoords="offset points", fontsize=7.5, color=J.INK)
    ax.annotate("第 16 次會報：\n仍「部分待修」", (105.3, 0.11), xytext=(117, 0.24), fontsize=7.5, ha="center",
                arrowprops=dict(arrowstyle="-|>", lw=0.6, color=J.INK2))
    ax.axvline(66.3, color=J.INK2, lw=0.6, ls=":")
    ax.text(67.5, 0.47, "行動基地臺車 10 輛\n＋OneWeb 衛星車 22 輛到位", fontsize=7.5, color=J.INK2, va="top")
    ax.text(40, 0.17, "落差：電已復、\n基地台仍待修", fontsize=7.5, color=J.STARLINK, ha="center")
    ax.set_xlim(0, 130); ax.set_ylim(0, 0.7); pct(ax)
    ax.set_xlabel("登陸後時間（小時）"); ax.set_ylabel("尚未恢復的比例")
    J.minor(ax)
    ax.legend([Line2D([], [], color=J.STARLINK, marker="o", ls="--"), Line2D([], [], color=J.GROUND, marker="s")],
              ["基地台待修（半衰期 %.0f 小時）" % (math.log(2) / k), "停電待復電"], loc="upper right", fontsize=7.5)
    # 右側：漫遊時間軸（同一時間尺度放不下，改用說明欄）
    ax2 = f.add_axes([0.75, 0.15, 0.23, 0.78]); ax2.axis("off")
    rows = [("登陸", "7/6 23:40 嘉義布袋"), ("+21 h", "受損 1,357、待修 826 座"), ("+60 h", "受損 1,360、待修 373 座"),
            ("+66 h", "行動車與衛星車到位"), ("約 1 個月", "首次災害漫遊（七股、布袋）")]
    for i, (t, s) in enumerate(rows):
        y = 0.95 - i * 0.2
        ax2.plot([0.04], [y], "o", color=J.STARLINK if i == 4 else J.INK2, ms=4, transform=ax2.transAxes, clip_on=False)
        ax2.text(0.12, y, t, fontsize=8, fontweight="bold", va="center", transform=ax2.transAxes)
        ax2.text(0.12, y - 0.075, s, fontsize=7.5, va="top", color=J.INK2, transform=ax2.transAxes)
    ax2.plot([0.04, 0.04], [0.95, 0.15], color=J.GRID, lw=1.2, transform=ax2.transAxes, zorder=0)
    J.save(f, "danas_timeline", "（真實）")


# ======================================================================== 三-1 Sentinel-1 六景
def s1_scenes():
    d = np.load(os.path.join(ROOT, "out", "cases", "danas_sar_figdata.npz"))
    order = [("s1_20250626_asc", "06-26", "升軌", "颱風前"), ("s1_20250708_asc", "07-08", "升軌", "+42 h"), ("s1_20250720_asc", "07-20", "升軌", "季節對照"),
             ("s1_20250628_desc", "06-28", "降軌", "颱風前"), ("s1_20250704_desc", "07-04", "降軌", "雜訊基準"), ("s1_20250710_desc", "07-10", "降軌", "+3.5 天")]
    w, s, e, n = d["bounds"]
    ext = (w, e, s, n)
    f = J.fig(10.6)
    axt = f.add_axes([0.04, 0.86, 0.76, 0.1])
    days = lambda md: (date(2025, int(md[:2]), int(md[3:])) - date(2025, 6, 26)).days  # noqa: E731
    axt.axhline(0, color=J.INK2, lw=0.8)
    for key, md, orb, role in order:
        x = days(md)
        axt.plot(x, 0, "^" if orb == "升軌" else "v", color=J.ONEWEB if orb == "升軌" else J.STARLINK, ms=6, zorder=3)
        axt.text(x, 0.5 if orb == "升軌" else -0.5, md, ha="center", va="bottom" if orb == "升軌" else "top", fontsize=7.5)
    axt.axvline(days("07-06") + 0.98, color="#d62f2f", lw=1.0)
    axt.text(days("07-06") + 0.7, 0.55, "登陸 7/6 23:40", color="#d62f2f", fontsize=7.5, va="bottom", ha="right")
    axt.set_xlim(-1, 25); axt.set_ylim(-1.3, 1.3); axt.axis("off")
    axt.legend([Line2D([], [], marker="^", color=J.ONEWEB, ls=""), Line2D([], [], marker="v", color=J.STARLINK, ls="")],
               ["升軌（傍晚）", "降軌（清晨）"], loc="center left", bbox_to_anchor=(1.02, 0.5), ncol=1, fontsize=7.5)
    for i, (key, md, orb, role) in enumerate(order):
        ax = f.add_axes([0.02 + i * 0.163, 0.06, 0.15, 0.72])
        img = np.clip((d["vv_" + key].astype(float) + 25) / 25, 0, 1)
        ax.imshow(np.nan_to_num(img, nan=1.0), cmap="gray", extent=ext, aspect=1 / math.cos(math.radians((s + n) / 2)),
                  vmin=0, vmax=1, interpolation="bilinear")
        ax.plot(120.17, 23.38, marker="*", color="#f2c94c", mec=J.INK, mew=0.5, ms=8)
        ax.set_xticks([]); ax.set_yticks([]); ax.minorticks_off()
        ax.set_title("%s %s\n%s" % (orb, md, role), fontsize=8, pad=3)
    f.text(0.5, 0.01, "VV 後向散射（−25 至 0 dB，灰階固定）；★ 布袋登陸點；範圍 %.2f–%.2f°E、%.2f–%.2f°N" % (w, e, s, n),
           ha="center", fontsize=7.5, color=J.INK2)
    J.save(f, "s1_scenes", "（真實）")


# ======================================================================== 三-2 衛星必要性
def e1_necessity():
    R = load("out/comms/s12_results.json")
    E = R["E1"]
    keys = ["L0_home", "L1_roam", "L2_d2d", "L3_truck"]
    labels = ["只有本網\n（丹娜絲實況）", "＋經驗證的\n他網漫遊", "＋手機直連\n衛星", "＋OneWeb\n衛星行動車"]
    vals = [E[k]["served_frac_affected"] for k in keys]
    cols = [J.BASE2, J.BASE, J.D2D, J.ONEWEB]
    f = J.fig(6.4)
    ax = f.add_axes([0.09, 0.2, 0.6, 0.72])
    x = np.arange(4)
    ax.bar(x, vals, 0.58, color=cols, edgecolor="white", linewidth=1.2, zorder=2)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, "%.1f%%" % (100 * v), ha="center", fontsize=8.5, fontweight="bold")
    gain = vals[2] - vals[1]
    ax.plot([1.29, 2.29], [vals[1], vals[1]], color=J.INK2, lw=0.7, ls=":")
    ax.annotate("", xy=(1.8, vals[2] - 0.01), xytext=(1.8, vals[1] + 0.01), arrowprops=dict(arrowstyle="<->", lw=0.9, color="white"))
    ax.text(2.07, (vals[1] + vals[2]) / 2, "+%.1f\n百分點" % (100 * gain), fontsize=7.5, va="center", ha="center", color="white", fontweight="bold")
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7.8); J.clean_bars(ax)
    ax.set_ylim(0, 1); pct(ax); J.minor(ax, x=False)
    ax.set_ylabel("受災用戶時間中有服務的比例")
    ax2 = f.add_axes([0.73, 0.16, 0.25, 0.62])
    iso = R["isolated_frac_of_affected"]
    ax2.pie([iso, 1 - iso], colors=["#d62f2f", J.BASE2], startangle=90, counterclock=False,
            wedgeprops=dict(width=0.38, edgecolor="white", linewidth=1.5))
    ax2.text(0, 0, "%.1f%%" % (100 * iso), ha="center", va="center", fontsize=11, fontweight="bold")
    ax2.set_title("受災時間中三家電信\n同時中斷的比例", fontsize=8, pad=2)
    ax2.text(0, -1.45, "漫遊在物理上不可能，\n只剩衛星", ha="center", fontsize=7.5, color=J.INK2)
    J.panel(ax, "a", x=-0.08); J.panel(ax2, "b", x=0.05, y=1.12)
    J.save(f, "e1_necessity", "（模擬）")


def uplink_cdf():
    import s14_uplink as U
    import s12_experiments as s12
    W = s12.build()
    need = s12.needy(W)
    present = s12.truck_schedule(W, "verified", s12.P, need)
    ch = U.channels(W, present)
    ev = U.events(W, np.random.default_rng(U.SEED))
    f = J.fig(6.4)
    ax = f.add_axes([0.09, 0.17, 0.66, 0.76])
    style = {"ground": (J.GROUND, "-", "只有地面網路"), "ground+d2d": (J.D2D, "-", "地面＋手機直連衛星"),
             "ground+d2d+truck": (J.ONEWEB, "--", "地面＋手機直連＋衛星行動車")}
    stats = {}
    for cfg, (c, ls, lab) in style.items():
        rows = [r for r in U.run(W, ch, ev, cfg, U.P) if r[0] == "location"]   # 與正文一致：位置證明（S14 configs.*.location）
        dmin = np.sort(np.array([np.inf if r[3] is None else r[3] / 60.0 for r in rows]))
        y = np.arange(1, len(dmin) + 1) / len(dmin)
        fin = np.isfinite(dmin)
        ax.step(np.maximum(dmin[fin], 0.05), y[fin], where="post", color=c, ls=ls, lw=1.5, label=lab)
        stats[cfg] = (float((dmin <= 10).mean()), float((~fin).mean()))
    try:   # 與 S14 輸出逐項核對，避免圖與正文數字不一致
        S = load("out/edge/s14_uplink.json")["configs"]
        for cfg, key, i in (("ground", "undelivered_72h", 1), ("ground+d2d", "within_10min", 0)):
            if abs(S[cfg]["location"][key] - stats[cfg][i]) > 1e-3:
                print("  [警告] uplink_cdf %s.%s 圖 %.4f ≠ S14 輸出 %.4f" % (cfg, key, stats[cfg][i], S[cfg]["location"][key]))
    except FileNotFoundError:
        pass
    ax.set_xscale("log"); ax.set_xlim(0.05, 72 * 60); ax.set_ylim(0, 1.02); pct(ax); J.minor(ax, x=False)
    for xv, lab in ((10, "10 分"), (60, "1 小時"), (1440, "1 天")):
        ax.axvline(xv, color=J.GRID, lw=0.8, zorder=0)
        ax.text(xv * 1.1, 0.3, lab, fontsize=7.5, color=J.INK2)
    ax.set_xlabel("證明從產生到上鏈的時間（分鐘，對數軸）"); ax.set_ylabel("位置證明已上鏈的累積比例")
    ax.legend(loc="upper left", fontsize=7.5)
    ax2 = f.add_axes([0.79, 0.17, 0.19, 0.76]); ax2.axis("off")
    g10, gun = stats["ground"]; d10, dun = stats["ground+d2d"]
    for i, (big, small, col) in enumerate([("%.1f%%" % (100 * gun), "只有地面：\n72 小時內\n仍送不出去", J.GROUND),
                                           ("%.1f%%" % (100 * d10), "加手機直連衛星：\n10 分鐘內上鏈", J.D2D)]):
        ax2.text(0.0, 0.92 - i * 0.5, big, fontsize=14, fontweight="bold", color=J.INK, va="top")
        ax2.add_patch(Rectangle((-0.08, 0.6 - i * 0.5), 0.03, 0.32, color=col, transform=ax2.transAxes, clip_on=False))
        ax2.text(0.0, 0.76 - i * 0.5, small, fontsize=7.5, color=J.INK2, va="top")
    J.save(f, "uplink_cdf", "（模擬）")


# ======================================================================== 三-3 技術可行性
def restore_calibration():
    import calibrate_restoration as CR
    S = CR.S
    cells, sites = S.build_world()
    ev = S.simulate_truth(cells, sites, "v1")["events"]
    t_ext = np.arange(0.0, CR.T_EXT_H + 1e-9, S.DT_MIN / 60.0)
    P = ("floor_exp", S.POWER_FLOOR_H, S.POWER_TAU_H)
    Sp = ("weibull", S.SITE_LAMBDA_H, S.SITE_SHAPE)
    hp, gp, dp = CR.model_curves(ev, t_ext, P)
    hf, gf, df = CR.model_curves(ev, t_ext, P, Sp)
    pw = CR.series("national_power_households", ("pending", "out"))
    bs = CR.series("national_base_stations", ("pending", "damaged"))
    f = J.fig(6.6)
    axes = [f.add_axes([0.08, 0.17, 0.4, 0.74]), f.add_axes([0.58, 0.17, 0.4, 0.74])]
    ax = axes[0]
    ax.plot(hf, gf, color=J.GROUND, lw=1.5, label="模型：底限＋指數分布")
    ax.plot([p[0] for p in pw], [p[1] for p in pw], "s", color=J.INK, ms=4.5, label="丹娜絲官方")
    ax.set_title("市電恢復（擬合 4 點）", fontsize=8.5, pad=3)
    ax = axes[1]
    ax.plot(hp, dp, color=J.BASE, lw=1.3, ls="--", label="只有市電（被證偽）")
    ax.plot(hf, df, color=J.STARLINK, lw=1.6, label="市電＋站台搶修 Weibull")
    ax.plot([p[0] for p in bs], [p[1] for p in bs], "o", color=J.INK, ms=5, label="丹娜絲官方")
    for t, lo, _ in CR.LOWER_BOUNDS:
        ax.plot(t, lo, marker="^", color=J.INK2, ms=5, ls="", mfc="white")
    for t, hi, _ in CR.UPPER_BOUNDS:
        ax.plot(t, hi, marker="v", color=J.INK2, ms=5, ls="", mfc="white")
    ax.text(110, 0.34, "△ 第 16 次會報「仍待修」\n▽ 業者「修復逾九成」", fontsize=7, color=J.INK2)
    ax.set_title("基地台待修（擬合 2 點＋2 約束）", fontsize=8.5, pad=3)
    for i, ax in enumerate(axes):
        ax.set_xlim(0, 240); ax.set_ylim(0, 1.02); pct(ax); J.minor(ax)
        ax.set_xlabel("登陸後時間（小時）")
        ax.legend(loc="upper right", fontsize=7.2)
        J.panel(ax, "ab"[i], x=-0.03)
    axes[0].set_ylabel("尚未恢復的比例")
    J.save(f, "restore_calibration", "（真實＋模擬）")


def constellation():
    V = load("out/comms/visibility.json")
    L = load("out/comms/link_quality.json")
    reg = V["regions"]["danas"]["constellations"]
    T, dt = V["n_steps"], V["step_min"]
    t = np.arange(T) * dt / 60.0
    f = J.fig(10.2)
    ax = f.add_axes([0.09, 0.6, 0.89, 0.35])
    show = t < 24
    ow, sl = np.array(reg["oneweb"]["count"]["55"]), np.array(reg["starlink"]["count"]["55"])
    gap = ow == 0
    for i in np.where(gap & show)[0]:
        ax.axvspan(t[i], t[i] + dt / 60, color="#d62f2f", alpha=0.22, lw=0)
    ax.step(t[show], sl[show], where="post", color=J.STARLINK, lw=1.0, label="Starlink")
    ax.step(t[show], ow[show], where="post", color=J.ONEWEB, lw=1.3, label="OneWeb（臺灣現用）")
    ax.set_xlim(0, 24); ax.set_ylim(0, max(sl.max(), 1) * 1.3); J.minor(ax)
    ax.set_xlabel("時間（小時，2026-10-11 08:00 UTC 起，每 10 分鐘；完整 72 小時統計見 (b)）"); ax.set_ylabel("可見衛星數（≥ 55°）")
    ax.legend(handles=[Line2D([], [], color=J.STARLINK), Line2D([], [], color=J.ONEWEB), Patch(color="#d62f2f", alpha=0.25)],
              labels=["Starlink", "OneWeb（臺灣現用）", "OneWeb 頭頂無衛星"], loc="upper right", ncol=3, fontsize=7.5)
    J.panel(ax, "a", x=-0.02)
    ax = f.add_axes([0.08, 0.1, 0.42, 0.36])
    masks = [25, 40, 55]
    for c, col, mk, lab in (("oneweb", J.ONEWEB, "o", "OneWeb"), ("starlink", J.STARLINK, "s", "Starlink")):
        ys = [reg[c]["stats"][str(m)]["outage_frac"] for m in masks]
        ax.plot(masks, ys, marker=mk, color=col, label=lab)
        ax.annotate("%.1f%%" % (100 * ys[-1]), (55, ys[-1]), xytext=(5, 5 if c == "oneweb" else 7), textcoords="offset points", fontsize=7.5, va="bottom")
    ax.set_xticks(masks); ax.set_xlim(20, 64); pct(ax); ax.set_ylim(bottom=0); J.minor(ax, x=False)
    ax.set_xlabel("最低仰角（°）"); ax.set_ylabel("頭頂無衛星的時間比例"); ax.legend(loc="upper left", fontsize=7.5)
    J.panel(ax, "b", x=-0.03)
    ax = f.add_axes([0.62, 0.1, 0.36, 0.36])
    S = L["summary"]
    names = [("oneweb_ku", "OneWeb\nKu 終端", J.ONEWEB), ("starlink_ku", "Starlink\nKu 終端", J.STARLINK), ("d2d", "手機直連\nD2D", J.D2D)]
    vals = [S[k]["rain_outage_given_sat_heavy"] or 0 for k, _, _ in names]
    ax.bar(range(3), vals, 0.55, color=[c for _, _, c in names], edgecolor="white", lw=1.2)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.008, "%.1f%%" % (100 * v), ha="center", fontsize=8)
    ax.set_xticks(range(3)); ax.set_xticklabels([n for _, n, _ in names], fontsize=7.8); J.clean_bars(ax)
    pct(ax); ax.set_ylim(0, max(vals + [0.05]) * 1.3); J.minor(ax, x=False)
    ax.set_ylabel("豪雨時雨衰中斷率"); ax.set_title("頭頂有衛星且雨量 ≥ 30 mm/h", fontsize=8, pad=3)
    J.panel(ax, "c", x=-0.03)
    J.save(f, "constellation", "（真實 TLE＋模擬雨場）")


def rain_fade():
    import link_quality as lq
    V = load("out/comms/visibility.json")
    W = load("out/scenario/world.json")
    cells = [c for c in W["cells"] if c["land"]]
    lats, lons = np.array([c["lat"] for c in cells]), np.array([c["lon"] for c in cells])
    vis = V["regions"][lq.REGION]["constellations"]
    T, dt = V["n_steps"], V["step_min"]
    rain, res = lq.evaluate(vis, lats, lons, T, dt, lq.H_RAIN_KM)
    per_h = int(60 / dt); nh = 36
    hh = np.arange(nh) + 0.5
    hourly = lambda x: x[: nh * per_h].reshape(nh, per_h, -1)  # noqa: E731
    f = J.fig(11.0)
    ax1 = f.add_axes([0.11, 0.71, 0.86, 0.25]); ax2 = f.add_axes([0.11, 0.41, 0.86, 0.25], sharex=ax1)
    ax3 = f.add_axes([0.11, 0.09, 0.86, 0.27], sharex=ax1)
    th = np.arange(T) * dt / 60
    m = th < nh
    ax1.fill_between(th[m], np.percentile(rain, 5, axis=1)[m], np.percentile(rain, 95, axis=1)[m], color=J.ONEWEB, alpha=0.18, lw=0, label="5–95% 網格")
    ax1.plot(th[m], np.median(rain, axis=1)[m], color=J.ONEWEB, lw=1.2, label="中位數")
    ax1.axhline(lq.HEAVY_RAIN, color=J.INK2, lw=0.7, ls=":"); ax1.text(35.6, lq.HEAVY_RAIN + 1, "豪雨分組 %d mm/h" % lq.HEAVY_RAIN, fontsize=7, ha="right", color=J.INK2)
    ax1.set_ylabel("雨量（mm/h）"); ax1.legend(loc="upper left", fontsize=7.5); ax1.set_ylim(bottom=0)
    col = {"oneweb_ku": (J.ONEWEB, "OneWeb Ku"), "starlink_ku": (J.STARLINK, "Starlink Ku"), "d2d": (J.D2D, "手機直連 D2D")}
    for n, (c, lab) in col.items():
        r = res[n]
        sat = hourly(~r["geo_down"]); rd = hourly(~r["geo_down"] & ~r["up"])
        with np.errstate(invalid="ignore"):
            frac = rd.sum(axis=(1, 2)) / sat.sum(axis=(1, 2))
        ax2.plot(hh, frac, color=c, marker="o", ms=2.8, lw=1.2, label=lab)
        ax3.plot(hh, np.maximum(hourly(r["rate"]).mean(axis=(1, 2)), 0.1), color=c, lw=1.4, label=lab)
    ax2.set_ylabel("雨衰中斷率"); pct(ax2); ax2.set_ylim(bottom=0); ax2.legend(loc="upper right", fontsize=7.5, ncol=3)
    ax3.set_yscale("log"); ax3.set_ylim(0.5, 3000); ax3.set_ylabel("平均速率（Mbps）")
    ax3.set_xlabel("颱風情境時間（小時，第 10 小時登陸）"); ax3.legend(loc="center right", bbox_to_anchor=(1.0, 0.42), fontsize=7.5, ncol=3)
    ax3.set_xlim(0, nh)
    for a, l in zip((ax1, ax2, ax3), "abc"):
        J.minor(a, y=a is not ax3); J.panel(a, l, x=-0.03)
        if a is not ax3:
            plt.setp(a.get_xticklabels(), visible=False)
    J.save(f, "rain_fade", "（真實 TLE＋模擬雨場）")


def dec_map(hour=42):
    W = load("out/scenario/world.json")
    D = load("out/dec/dec_hourly.json")
    M = load("out/dec/metrics.json")["policies"]
    T = load("out/scenario/eval_only_truth.json")
    st = D["states"][hour]
    f = J.fig(8.4)
    ax = f.add_axes([0.07, 0.22, 0.4, 0.72])
    g = W["grid_deg"]
    for c in W["cells"]:
        if not c["land"]:
            continue
        s = st.get(c["cell_id"], "NONE")
        ax.add_patch(Rectangle((c["lon"] - g / 2, c["lat"] - g / 2), g, g, fc=J.STATE[s], ec="white", lw=0.25))
    fraud = set(T["fraud"]["sites"])
    fx = [s["lon"] for s in W["sites"] if s["site_id"] in fraud]; fy = [s["lat"] for s in W["sites"] if s["site_id"] in fraud]
    ax.plot(fx, fy, "o", mfc="none", mec=J.INK, mew=0.9, ms=5)
    b = W["bbox"]
    ax.set_xlim(b[1], b[3]); ax.set_ylim(b[0], b[2]); ax.set_aspect(1 / math.cos(math.radians((b[0] + b[2]) / 2)))
    ax.set_xticks([121.5, 121.6, 121.7])
    ax.set_xlabel("經度（°E）"); ax.set_ylabel("緯度（°N）"); J.minor(ax)
    ax.legend(handles=[Patch(color=J.STATE["CONFIRMED"]), Patch(color=J.STATE["SUSPECTED"]), Patch(color=J.STATE["REJECTED"]),
                       Line2D([], [], marker="o", mfc="none", mec=J.INK, ls="")],
              labels=["紅燈：確認受災", "黃燈：待證據", "駁回", "謊報站點（真相）"], loc="upper left", bbox_to_anchor=(-0.08, -0.14), fontsize=7, ncol=2)
    ax.set_title("第 %d 小時（登陸後 %d 小時）" % (hour, hour - 10), fontsize=8.5, pad=3)
    J.panel(ax, "a", x=-0.05)
    pols = [("P0_manual", "P0\n人工宣布"), ("P1_self_report", "P1\n只信自報"), ("P2_aether", "P2\n本平台")]
    for i, (key, lab, ylab) in enumerate([("legit_recall", "b", "真實災情認列率"), ("fraud_acceptance", "c", "謊報接受率")]):
        ax2 = f.add_axes([0.62, 0.6 - i * 0.44, 0.36, 0.34])
        vals = [M[p][key] for p, _ in pols]
        ax2.bar(range(3), vals, 0.55, color=[J.BASE2, J.BASE, J.OURS], edgecolor="white", lw=1.2)
        for j, v in enumerate(vals):
            ax2.text(j, v + 0.03, "%.2f%%" % (100 * v), ha="center", fontsize=7.8)
        ax2.set_xticks(range(3)); ax2.set_xticklabels([p[1].replace("\n", " ") for p in pols] if i else [], fontsize=7.6); J.clean_bars(ax2)
        ax2.set_ylim(0, 1.18); pct(ax2); ax2.set_ylabel(ylab); J.minor(ax2, x=False)
        J.panel(ax2, lab, x=-0.05)
    J.save(f, "dec_map", "（模擬）")


def sar_change():
    d = np.load(os.path.join(ROOT, "out", "cases", "danas_sar_figdata.npz"))
    R = load("out/cases/danas_sar_change.json")
    w, s, e, n = d["bounds"]
    ext = (w, e, s, n); asp = 1 / math.cos(math.radians((s + n) / 2))
    f = J.fig(11.5)

    def base(ax):
        img = np.clip((d["vv_s1_20250708_asc"].astype(float) + 25) / 25, 0, 1)
        ax.imshow(np.nan_to_num(img, nan=1.0), cmap="gray", extent=ext, aspect=asp, vmin=0, vmax=1, interpolation="bilinear")
        ax.imshow(np.where(d["wc"] == 80, 1.0, np.nan), cmap=plt.matplotlib.colors.ListedColormap(["#bcd7f0"]), extent=ext, aspect=asp, alpha=0.6)
        ax.plot(120.17, 23.38, marker="*", color="#f2c94c", mec=J.INK, mew=0.5, ms=9)
        ax.set_xlim(w, e); ax.set_ylim(s, n); ax.tick_params(labelsize=7); J.minor(ax)
        ax.set_xticks([120.05, 120.10, 120.15]); ax.set_xlabel("經度（°E）", fontsize=8)
    ax = f.add_axes([0.07, 0.08, 0.2, 0.86]); base(ax)
    lc = plt.matplotlib.colors.ListedColormap
    ax.imshow(np.where(d["transient"], 1.0, np.nan), cmap=lc(["#d62f2f"]), extent=ext, aspect=asp, interpolation="nearest")
    ax.imshow(np.where(d["persist"], 1.0, np.nan), cmap=lc(["#eda100"]), extent=ext, aspect=asp, interpolation="nearest")
    ax.set_ylabel("緯度（°N）", fontsize=8); ax.set_title("升軌 07-08 變暗成水", fontsize=8.5, pad=3); J.panel(ax, "a", x=-0.1)
    ax = f.add_axes([0.33, 0.08, 0.2, 0.86]); base(ax); ax.set_yticklabels([])
    for c in R["cells"]["post_asc_cells"]:
        if c["pass"]:
            ax.add_patch(Rectangle((c["lon"] - 0.005, c["lat"] - 0.005), 0.01, 0.01,
                                   fc="#d62f2f" if c["e_db"][0] < 0 else J.ONEWEB, ec="white", lw=0.4, alpha=0.9))
    ax.set_title("0.01° 網格整數判定", fontsize=8.5, pad=3); J.panel(ax, "b", x=-0.03)
    f.legend(handles=[Patch(color="#bcd7f0"), Patch(color="#d62f2f"), Patch(color="#eda100"), Patch(color=J.ONEWEB)],
             labels=["常態水體", "變暗／07-20 已恢復\n（網格：顯著變暗）", "變暗／07-20 仍為水", "網格：顯著變亮"],
             loc="lower left", bbox_to_anchor=(0.6, 0.0), fontsize=7, ncol=2)
    ax = f.add_axes([0.63, 0.66, 0.35, 0.27])
    bins = np.arange(-38, 0, 0.5)
    ax.hist(d["hist_water"], bins=bins, density=True, color=J.ONEWEB, alpha=0.55, label="常態水體")
    ax.hist(d["hist_land"], bins=bins, density=True, color=J.GROUND, alpha=0.55, label="分析地表")
    ax.axvline(float(d["clf_c"]), color=J.INK, lw=0.9, ls="--")
    ax.text(float(d["clf_c"]) - 0.6, ax.get_ylim()[1] * 0.55, "門檻\n%.1f dB" % float(d["clf_c"]), fontsize=7, ha="right")
    wv = d["clf_w"]
    ax.set_xlabel("%s 分數（%.2f·VV＋%.2f·VH，dB）" % (str(d["clf_name"]), wv[0], wv[1]), fontsize=7.5); ax.set_ylabel("機率密度", fontsize=8)
    ax.legend(loc="upper left", fontsize=7); J.minor(ax); J.panel(ax, "c", x=-0.05)
    ax.set_title("水體分類器（錯誤率 %.1f%%）" % (100 * float(d["clf_err"])), fontsize=8.5, pad=3)
    ax = f.add_axes([0.63, 0.25, 0.35, 0.27])
    bins = np.arange(-6, 6, 0.1)
    ax.hist(d["hist_noise"], bins=bins, density=True, color=J.GROUND, alpha=0.55, label="雜訊對")
    ax.hist(d["hist_post"], bins=bins, density=True, histtype="step", color="#d62f2f", lw=1.2, label="颱風後（升軌）")
    ax.axvline(float(d["T_d"]), color=J.INK, lw=0.9, ls="--")
    ax.text(float(d["T_d"]) - 0.3, ax.get_ylim()[1] * 0.6, "$T_d$\n%.2f dB" % float(d["T_d"]), fontsize=7, ha="right")
    ax.set_xlabel("ΔVV（dB）", fontsize=8); ax.set_ylabel("機率密度", fontsize=8)
    ax.set_xlim(-6, 6); ax.legend(loc="upper right", fontsize=6.8); J.minor(ax); J.panel(ax, "d", x=-0.05)
    ax.set_title("變化門檻（雜訊對第 1 百分位）", fontsize=8.5, pad=3)
    J.save(f, "sar_change", "（真實）")


def packet():
    import proof_packet as pp
    fields = [("標頭", 2, "#bdbdbd"), ("網格鍵＋時段", 13, "#9ecae1"), ("承諾值", 32, "#6baed6"),
              ("證明 A", 32, J.STARLINK), ("證明 B（G2）", 64, "#f39c6b"), ("證明 C", 32, J.STARLINK),
              ("觀測者簽章", 65, J.D2D), ("CRC", 4, "#7f7f7f")]
    assert sum(b for _, b, _ in fields) == pp.SIZE
    f = J.fig(5.0)
    ax = f.add_axes([0.03, 0.12, 0.94, 0.78])
    x = 0
    for name, b, c in fields:
        ax.add_patch(Rectangle((x, 1.1), b, 0.8, fc=c, ec="white", lw=1.2))
        if b >= 30:
            ax.text(x + b / 2, 1.5, "%s\n%d B" % (name, b), ha="center", va="center", fontsize=7, color=J.INK)
        x += b
    ax.annotate("標頭 2 B", (1, 1.1), xytext=(0, 0.82), fontsize=6.5, color=J.INK2, arrowprops=dict(arrowstyle="-", lw=0.5, color=J.INK2))
    ax.annotate("網格鍵＋時段 13 B", (8.5, 1.9), xytext=(2, 2.1), fontsize=6.5, color=J.INK2, arrowprops=dict(arrowstyle="-", lw=0.5, color=J.INK2))
    ax.annotate("CRC 4 B", (242, 1.1), xytext=(226, 0.82), fontsize=6.5, color=J.INK2, arrowprops=dict(arrowstyle="-", lw=0.5, color=J.INK2))
    raw = 2 + 5 + 8 + 32 + 256 + 65 + 4
    ax.add_patch(Rectangle((0, 0.1), raw, 0.55, fc="#e6e6e6", ec="white"))
    ax.text(raw / 2, 0.37, "未壓縮：%d B（3 則簡訊）" % raw, ha="center", va="center", fontsize=7.5)
    for k in (1, 2):
        ax.axvline(k * pp.SMS_PAYLOAD, ymin=0.0, ymax=0.95, color="#d62f2f", lw=0.9, ls="--")
        ax.text(k * pp.SMS_PAYLOAD + 2, 2.35, "第 %d 則簡訊（%d B）" % (k, k * pp.SMS_PAYLOAD), fontsize=7, color="#d62f2f")
    ax.text(pp.SIZE + 30, 1.5, "壓縮後 %d B\n＝ 2 則簡訊" % pp.SIZE, va="center", fontsize=8, fontweight="bold")
    ax.set_xlim(0, raw + 2); ax.set_ylim(0, 2.6); ax.axis("off")
    J.save(f, "packet", "（實測規格）")


GANTT = [  # (工作, 開始, 結束, 狀態)
    ("系統實作 S0–S14", "2026-10-08", "2026-10-16", "done"),
    ("S15 構想書", "2026-10-19", "2026-10-30", "now"),
    ("初審送件（10/30 17:00）", "2026-10-30", "2026-10-30", "milestone"),
    ("S16 指揮艙展示頁、影片", "2026-10-22", "2026-10-30", "now"),
    ("2024 同期影像季節對照、UAV 複核", "2026-11-02", "2026-11-27", "plan"),
    ("決審實體展示", "2026-12-07", "2026-12-18", "plan"),
    ("概念驗證 PoV（場域試行）", "2027-01-04", "2027-06-30", "plan"),
    ("服務驗證 PoS（監理沙盒）", "2027-07-01", "2027-12-31", "plan"),
    ("論文投稿", "2027-02-01", "2027-06-30", "plan"),
]


def gantt():
    from datetime import date as D_
    d0 = D_(2026, 10, 1)
    day = lambda s: (D_.fromisoformat(s) - d0).days  # noqa: E731
    f = J.fig(6.2)
    ax = f.add_axes([0.32, 0.14, 0.66, 0.8])
    col = {"done": J.GROUND, "now": J.OURS, "plan": "#bcd7f0", "milestone": "#d62f2f"}
    for i, (name, a, b, s) in enumerate(GANTT):
        y = len(GANTT) - 1 - i
        if s == "milestone":
            ax.plot(day(a), y, marker="D", color=col[s], ms=6)
        else:
            ax.barh(y, max(day(b) - day(a), 3), left=day(a), height=0.55, color=col[s], edgecolor="white")
        f.text(0.31, 0.14 + (y + 0.6) / (len(GANTT) + 0.2) * 0.8, name, ha="right", va="center", fontsize=7.5)
    months = [D_(2026, m, 1) for m in (10, 12)] + [D_(2027, m, 1) for m in range(2, 13, 2)]
    ax.set_xticks([(m - d0).days for m in months])
    ax.set_xticklabels(["%d/%d" % (m.year % 100, m.month) for m in months], fontsize=7)
    ax.set_yticks([]); ax.minorticks_off(); ax.tick_params(axis="y", which="both", left=False, right=False)
    ax.set_xlim(-3, (D_(2027, 12, 31) - d0).days + 3); ax.set_ylim(-0.6, len(GANTT) - 0.4)
    ax.axvline((D_(2026, 10, 20) - d0).days, color="#d62f2f", lw=0.6, ls=":")
    ax.legend(handles=[Patch(color=col["done"]), Patch(color=col["now"]), Patch(color=col["plan"]), Line2D([], [], marker="D", color=col["milestone"], ls="")],
              labels=["已完成", "進行中", "規劃", "里程碑"], loc="upper right", fontsize=7, ncol=2)
    ax.set_xlabel("年／月")
    J.save(f, "gantt", "（規劃）")


# ======================================================================== 三-4 產品發展性
def e3_capacity():
    R = load("out/comms/s12_results.json")["E3"]
    pols = [("fcfs", "先到\n先得"), ("claimed", "依宣稱\n優先"), ("verified", "經驗證\n本平台"),
            ("verified_noLP", "－位置\n證明"), ("verified_noDEC", "－災變\n證書")]
    cols = [J.BASE2, J.BASE, J.OURS, "#a9c8ef", "#a9c8ef"]
    hatch = ["", "", "", "////", "\\\\\\\\"]
    metrics = [("d2d_impostor_share", "手機直連容量被冒用", "a"), ("truck_wasted_frac", "衛星行動車白跑", "b"),
               ("served_frac_affected", "受災用戶時間服務比例", "c")]
    f = J.fig(6.6)
    for i, (key, ylab, letter) in enumerate(metrics):
        ax = f.add_axes([0.07 + i * 0.325, 0.24, 0.26, 0.68])
        vals = [R[p][key] for p, _ in pols]
        ax.bar(range(5), vals, 0.62, color=cols, hatch=hatch, edgecolor="white", lw=1.0)
        for j, v in enumerate(vals):
            ax.text(j, v + 0.02, "%.1f" % (100 * v), ha="center", fontsize=7)
        ax.set_xticks(range(5)); ax.set_xticklabels([p[1] for p in pols], fontsize=6.6); J.clean_bars(ax)
        ax.set_ylim(0, 1); pct(ax); J.minor(ax, x=False); ax.set_title(ylab, fontsize=8.5, pad=3)
        J.panel(ax, letter, x=-0.05)
    f.text(0.5, 0.02, "斜線：消融實驗（本平台拿掉其中一道驗證）；長條上數字單位為 %", ha="center", fontsize=7.5, color=J.INK2)
    J.save(f, "e3_capacity", "（模擬）")


ALL = {"danas_timeline": danas_timeline, "s1_scenes": s1_scenes, "e1_necessity": e1_necessity, "uplink_cdf": uplink_cdf,
       "restore_calibration": restore_calibration, "constellation": constellation, "rain_fade": rain_fade, "dec_map": dec_map,
       "sar_change": sar_change, "packet": packet, "gantt": gantt, "e3_capacity": e3_capacity}


def main():
    cjk = J.setup()
    want = [a for a in sys.argv[1:] if not a.startswith("-")] or list(ALL)
    print("構想書期刊級數據圖（中文字型：%s）" % cjk)
    ok, skipped = [], []
    for name in want:
        if name not in ALL:
            sys.exit("未知的圖：%s（可用：%s）" % (name, ", ".join(ALL)))
        try:
            ALL[name]()
            ok.append(name)
        except FileNotFoundError as e:
            skipped.append((name, str(e)))
            print("  [略過] %-20s 缺少輸入檔 %s（先跑對應步驟）" % (name, e))
    print("\n完成 %d 張；略過 %d 張" % (len(ok), len(skipped)))
    return 0 if not skipped else 1


if __name__ == "__main__":
    sys.exit(main())
