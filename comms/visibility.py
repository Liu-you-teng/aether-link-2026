#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
visibility.py — S11b／C1 衛星可見性：台灣兩個災區上空，每 10 分鐘看得到幾顆衛星？
 
輸入：out/comms/tle_health.json（S11a 判定「殼層內」的衛星）、data/raw/tle/{oneweb,starlink}.tle
方法：SGP4 推算 TEME 位置 → GMST 旋轉成 ECEF → 地面站 ENU → 仰角、斜距（comms/geo.py）
時間：自 TLE 下載時刻（取整到 10 分鐘）起 72 小時，每 10 分鐘一點（共 432 點）
地點：花蓮情境中心、丹娜絲嘉南範圍中心；兩區各加四個角落，用以檢查區內差異是否可忽略
仰角門檻：10° / 25° / 40° / 55° 掃描（終端規格各異，不預設單一值；C2 引用規格時再選定）
 
輸出：out/comms/visibility.json（每點：各門檻可見數、最高仰角、最高仰角衛星的斜距；統計與空窗）
     out/comms/visibility_{en,zh}.png
自我檢查：同一時刻以「球面地心角 < 覆蓋半角」獨立重算可見數，與仰角法比對
 
限制：TLE 為 2026-10-11 星座現況；結果是「同等級颱風若今天來襲」的幾何統計，不重建 2025-07 當時位置。
 
執行：python3 comms/visibility.py（需 pip install sgp4）
"""
import json
import os
import sys
from datetime import datetime, timedelta
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import geo  # noqa: E402
import figlang  # noqa: E402
 
TLE_DIR = os.path.join(ROOT, "data", "raw", "tle")
OUT = os.path.join(ROOT, "out", "comms")
CONSTELLATIONS = ("oneweb", "starlink")
HOURS, STEP_MIN = 72, 10
MASKS = (10, 25, 40, 55)
CHUNK = 2000                      # 每批推算的衛星數（控制記憶體）
# 地點：(緯度, 經度)；範圍與 S9 花蓮網格、S13 Sentinel-1 範圍一致
REGIONS = {
    "hualien": {"name": ("花蓮情境", "Hualien scenario"), "lat": (23.90, 24.21), "lon": (121.45, 121.70)},
    "danas": {"name": ("丹娜絲嘉南", "Danas Chiayi-Tainan"), "lat": (23.0368, 23.4733), "lon": (120.0339, 120.1973)},
}
 
 
def region_points(r):
    (la0, la1), (lo0, lo1) = r["lat"], r["lon"]
    return [((la0 + la1) / 2, (lo0 + lo1) / 2), (la0, lo0), (la0, lo1), (la1, lo0), (la1, lo1)]   # 中心＋四角
 
 
def load_satellites():
    with open(os.path.join(OUT, "tle_health.json"), encoding="utf-8") as f:
        health = json.load(f)
    out = {}
    for c in CONSTELLATIONS:
        keep = {s["norad"] for s in health["constellations"][c]["satellites"] if s["status"] == "in_shell"}
        lines = [ln.rstrip("\r\n") for ln in open(os.path.join(TLE_DIR, c + ".tle"), encoding="ascii", errors="replace") if ln.strip()]
        pairs = [(lines[k + 1], lines[k + 2]) for k in range(0, len(lines) - 2, 3)
                 if lines[k + 1].startswith("1 ") and int(lines[k + 1][2:7]) in keep]
        alt = {s["norad"]: s["alt_km"] for s in health["constellations"][c]["satellites"] if s["status"] == "in_shell"}
        out[c] = {"pairs": pairs, "alt_km": [alt[int(l1[2:7])] for l1, _ in pairs]}
    return health["download_utc"], out
 
 
def time_grid(download_utc):
    t_dl = datetime.fromisoformat(download_utc)
    t0 = t_dl.replace(minute=t_dl.minute - t_dl.minute % STEP_MIN, second=0, microsecond=0)
    n = HOURS * 60 // STEP_MIN
    times = [t0 + timedelta(minutes=STEP_MIN * k) for k in range(n)]
    jd_total = np.array([2440587.5 + t.timestamp() / 86400.0 for t in times])
    jd = np.floor(jd_total - 0.5) + 0.5
    return t0, times, jd, jd_total - jd
 
 
def propagate_and_look(pairs, jd, fr, points):
    """回傳 el[p] 形狀 (N, T)、rng[p] 形狀 (N, T)；SGP4 錯誤者設為 NaN。"""
    from sgp4.api import Satrec, SatrecArray
    els = [[] for _ in points]
    rngs = [[] for _ in points]
    for k in range(0, len(pairs), CHUNK):
        arr = SatrecArray([Satrec.twoline2rv(l1, l2) for l1, l2 in pairs[k:k + CHUNK]])
        err, r, _ = arr.sgp4(jd, fr)
        r = np.where((err != 0)[..., None], np.nan, r)
        r_ecef = geo.teme_to_ecef(r, jd + fr)
        for p, (la, lo) in enumerate(points):
            el, _, rng = geo.look_angles(r_ecef, la, lo)
            els[p].append(el)
            rngs[p].append(rng)
    return [np.concatenate(e) for e in els], [np.concatenate(x) for x in rngs]
 
 
def stats(counts):
    zero = counts == 0
    gap, best = 0, 0
    for z in zero:
        gap = gap + 1 if z else 0
        best = max(best, gap)
    return {"mean": round(float(counts.mean()), 2), "p5": int(np.percentile(counts, 5)), "min": int(counts.min()),
            "max": int(counts.max()), "outage_frac": round(float(zero.mean()), 4), "longest_gap_min": best * STEP_MIN}
 
 
def main():
    download_utc, sats = load_satellites()
    t0, times, jd, fr = time_grid(download_utc)
    report = {"t0_utc": t0.isoformat(), "step_min": STEP_MIN, "n_steps": len(times), "masks_deg": list(MASKS),
              "note": "TLE 為 2026-10-11 星座現況；為幾何統計，非 2025-07 當時位置之重建", "regions": {}}
    print("推算區間：%s 起 %d 小時，每 %d 分鐘（%d 點）" % (t0.strftime("%Y-%m-%d %H:%M UTC"), HOURS, STEP_MIN, len(times)))
    for c in CONSTELLATIONS:
        print("  %-8s 殼層內衛星 %d 顆" % (c, len(sats[c]["pairs"])))
    for rk, reg in REGIONS.items():
        pts = region_points(reg)
        R = report["regions"].setdefault(rk, {"center": list(pts[0]), "constellations": {}})
        for c in CONSTELLATIONS:
            el, rng = propagate_and_look(sats[c]["pairs"], jd, fr, pts)
            el0, rng0 = el[0], rng[0]
            vis = {m: (el0 >= m) for m in MASKS}
            counts = {m: vis[m].sum(axis=0) for m in MASKS}
            imax = np.nanargmax(np.where(np.isnan(el0), -99, el0), axis=0)
            max_el = el0[imax, np.arange(el0.shape[1])]
            slant = rng0[imax, np.arange(el0.shape[1])]
            corner = {m: max(abs(float((el[p] >= m).sum(axis=0).mean()) - float(counts[m].mean())) for p in range(1, 5))
                      for m in MASKS}
            # 自我檢查：第一個時刻，以地心角法（球形地球）獨立重算 25° 可見數
            alt = np.array(sats[c]["alt_km"])
            site_u = geo.geodetic_to_ecef(*pts[0]) / np.linalg.norm(geo.geodetic_to_ecef(*pts[0]))
            r0 = geo.teme_to_ecef(_first_positions(sats[c]["pairs"], jd[:1], fr[:1]), jd[:1] + fr[:1])[:, 0, :]
            cosang = (r0 @ site_u) / np.linalg.norm(r0, axis=1)
            lam = np.radians(geo.coverage_half_angle_deg(25.0, alt))
            n_geo = int(np.nansum(cosang >= np.cos(lam)))
            n_el = int(counts[25][0])
            R["constellations"][c] = {
                "n_sats": len(sats[c]["pairs"]),
                "count": {str(m): counts[m].astype(int).tolist() for m in MASKS},
                "max_el_deg": np.round(max_el, 2).tolist(),
                "slant_km_at_max_el": np.round(slant, 1).tolist(),
                "stats": {str(m): stats(counts[m]) for m in MASKS},
                "corner_max_mean_diff": {str(m): round(v, 2) for m, v in corner.items()},
                "self_check_t0_mask25": {"elevation_method": n_el, "central_angle_method": n_geo},
            }
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "visibility.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, separators=(",", ":"))
    print_summary(report)
    make_figure(report)
 
 
def _first_positions(pairs, jd, fr):
    from sgp4.api import Satrec, SatrecArray
    out = []
    for k in range(0, len(pairs), CHUNK):
        err, r, _ = SatrecArray([Satrec.twoline2rv(l1, l2) for l1, l2 in pairs[k:k + CHUNK]]).sgp4(jd, fr)
        out.append(np.where((err != 0)[..., None], np.nan, r))
    return np.concatenate(out)
 
 
def print_summary(report):
    for rk, R in report["regions"].items():
        print("\n[%s] 中心 %.4f°N %.4f°E" % (REGIONS[rk]["name"][0], R["center"][0], R["center"][1]))
        print("  %-8s %5s %7s %4s %4s %4s %9s %9s %9s" % ("星座", "門檻", "平均可見", "P5", "最少", "最多", "無衛星比例", "最長空窗", "四角差異"))
        for c, C in R["constellations"].items():
            for m in report["masks_deg"]:
                s = C["stats"][str(m)]
                print("  %-8s %4d° %8.2f %4d %4d %4d %8.2f%% %6d 分 %8.2f" % (c, m, s["mean"], s["p5"], s["min"], s["max"],
                      100 * s["outage_frac"], s["longest_gap_min"], C["corner_max_mean_diff"][str(m)]))
            sc = C["self_check_t0_mask25"]
            print("  %-8s 自我檢查（t0、25°）：仰角法 %d 顆 ／ 地心角法 %d 顆" % (c, sc["elevation_method"], sc["central_angle_method"]))
    print("\n輸出：out/comms/visibility.json")
 
 
def make_figure(report):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    COL = {"oneweb": "#2a78d6", "starlink": "#eb6834"}
    NAME = {"oneweb": "OneWeb", "starlink": "Starlink"}
    hrs = np.arange(report["n_steps"]) * report["step_min"] / 60.0
    D = report["regions"]["danas"]["constellations"]
    for lang, L in figlang.languages(plt):
        fig, axes = plt.subplots(2, 2, figsize=(14, 9))
        fig.patch.set_facecolor(SURF)
        for ax, c in zip(axes[0], CONSTELLATIONS):
            for m, lw, a in ((25, 1.6, 1.0), (55, 1.2, 0.6)):
                ax.step(hrs, D[c]["count"][str(m)], where="post", color=COL[c], lw=lw, alpha=a,
                        label=L("仰角 ≥ %d°" % m, "elevation ≥ %d°" % m))
            ax.set_title(L("%s：嘉南上空可見衛星數" % NAME[c], "%s: visible over Chiayi-Tainan" % NAME[c]),
                         color=INK, loc="left", fontsize=11.5)
            ax.set_xlabel(L("自 %s 起的小時數" % report["t0_utc"][:16].replace("T", " ") + " UTC",
                            "Hours since %s UTC" % report["t0_utc"][:16].replace("T", " ")), color=INK2)
            ax.set_ylabel(L("顆數", "Satellites"), color=INK2)
            ax.set_xlim(0, hrs[-1]); ax.set_ylim(bottom=0)
            ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=2, fontsize=8.5, frameon=False)
        ax = axes[1][0]
        for c in CONSTELLATIONS:
            for rk, ls in (("danas", "-"), ("hualien", "--")):
                C = report["regions"][rk]["constellations"][c]
                ax.plot(report["masks_deg"], [100 * C["stats"][str(m)]["outage_frac"] for m in report["masks_deg"]],
                        ls, marker="o", ms=7, color=COL[c], mec=SURF, mew=1.5,
                        label="%s · %s" % (NAME[c], L(*REGIONS[rk]["name"])))
        ax.set_xticks(report["masks_deg"])
        ax.set_xlabel(L("終端最低仰角門檻（°）", "Terminal minimum elevation (deg)"), color=INK2)
        ax.set_ylabel(L("頭頂一顆衛星都沒有的時間比例（%）", "Time with zero satellites (%)"), color=INK2)
        ax.set_title(L("仰角門檻越高，空窗越多", "Higher elevation mask, more coverage gaps"), color=INK, loc="left", fontsize=11.5)
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper left", fontsize=8.5, frameon=False)
        ax = axes[1][1]
        n24 = int(24 * 60 / report["step_min"])
        for c in CONSTELLATIONS:
            ax.plot(hrs[:n24], D[c]["max_el_deg"][:n24], color=COL[c], lw=1.6, label=NAME[c])
        for m in (25, 55):
            ax.axhline(m, color=INK2, lw=0.8, ls=":")
            ax.text(23.8, m + 1, "%d°" % m, color=INK2, fontsize=8, ha="right")
        ax.set_xlim(0, 24); ax.set_ylim(0, 90)
        ax.set_xlabel(L("小時（前 24 小時）", "Hours (first 24 h)"), color=INK2)
        ax.set_ylabel(L("最高仰角（°）", "Best elevation (deg)"), color=INK2)
        ax.set_title(L("嘉南上空「最好的那顆」衛星有多高", "Elevation of the best satellite over Chiayi-Tainan"),
                     color=INK, loc="left", fontsize=11.5)
        ax.legend(loc="lower right", fontsize=8.5, frameon=False)
        for a in axes.flat:
            a.set_facecolor(SURF)
            a.grid(color=GRID, lw=0.6); a.set_axisbelow(True)
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                a.spines[s].set_color(GRID)
            a.tick_params(colors=INK2, labelsize=8)
        fig.suptitle(L("S11b 衛星可見性（真實 TLE＋SGP4；星座為 2026-10 現況，屬幾何統計）",
                       "S11b satellite visibility (real TLE + SGP4; Oct-2026 constellation, geometric statistics)"),
                     color=INK, fontsize=12, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.96))
        dst = figlang.path(OUT, "visibility", lang)
        fig.savefig(dst, dpi=140, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    main()