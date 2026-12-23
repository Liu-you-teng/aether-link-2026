#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
calibrate_restoration.py — 以丹娜絲颱風官方數字校準 S9 的修復速度（兩階段）
 
資料（cases/danas/telecom_timeline.json，皆為全國、登陸 2025-07-06 23:40 起算）
  停電「待復電 ÷ 累計停電」4 個時點；基地台「待修 ÷ 累計受損」2 個時點
 
階段 1  市電恢復 = F_p + Exp(τ_p)，擬合 4 個停電時點（2 參數 × 4 點，過度決定）
        → 以此「只有市電」模型預測基地台，作為首版假設「基地台隨市電恢復」的檢驗（結果：被證偽）
階段 2  站台搶修 = Weibull(λ_s, k_s)（停機起算），基地台恢復 = max(市電恢復, 停機 + 搶修)，擬合 2 個基地台時點
        （先試過指數分布：尾巴過短，60 h 僅 14% vs 真實 27%；Weibull 的 k < 1 可表達長尾）
        只用 2 點時長尾不受約束（曾得 k = 0.24、105–111 h 仍 24% 待修，與官方說法矛盾），故加入兩個不等式約束：
          登陸後 105.3 h 待修 > 1%（第 16 次會報「仍有部分待修」）
          登陸後約 228 h 待修 ≤ 10%（台灣大哥大 7/16「修復逾九成」；單一業者，屬近似上限）
        違反約束以平方罰分（權重 PENALTY）計入目標函數。
        （2 參數 × 2 點，剛好決定，無剩餘自由度）；定性檢查：登陸後 105 h 仍「部分待修」、官方預估 111 h 修畢
搜尋：先粗後細的格點搜尋。每站事件時刻於登陸前後即確定，狀態可延伸至 130 h 比對，不需重算風雨場。
自我檢查：scenario_hualien 的 POWER_FLOOR_H、POWER_TAU_H、SITE_LAMBDA_H、SITE_SHAPE 必須等於本次擬合值。
 
輸出：out/scenario/restore_calibration.json、out/scenario/restore_calibration_{en,zh}.png
執行：python3 sim/calibrate_restoration.py
"""
import json
import os
import sys
from datetime import datetime
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import figlang  # noqa: E402
import scenario_hualien as S  # noqa: E402
 
OUT = os.path.join(ROOT, "out", "scenario")
T_EXT_H = 240.0
LOWER_BOUNDS = [(105.3, 0.01, "M16 仍有部分待修")]          # (登陸後 h, 下限, 依據)
UPPER_BOUNDS = [(228.3, 0.10, "TWM0716 修復逾九成")]         # (登陸後 h, 上限, 依據)；7/16 取中午
PENALTY = 10.0
 
 
def series(key, fields):
    with open(os.path.join(ROOT, "cases", "danas", "telecom_timeline.json"), encoding="utf-8") as f:
        D = json.load(f)
    t0 = datetime.fromisoformat(D["event"]["landfall"])
    out = []
    for r in D[key]:
        h = (datetime.fromisoformat(r["t"]) - t0).total_seconds() / 3600.0
        if h <= 0:
            continue
        if "restored_rate" in r:
            y = 1.0 - r["restored_rate"]
        elif r.get(fields[1]) and r.get(fields[0]) is not None:
            y = r[fields[0]] / r[fields[1]]
        else:
            continue
        out.append((h, y, r["src"]))
    return out
 
 
def model_curves(ev, t_ext, power_spec, site_spec=None):
    up, grid_down, _ = S.site_status(ev, t_ext, "danas2025", power_spec, site_spec or ("floor_exp", 0.0, 0.0), with_cause=False)
    g = grid_down.sum(axis=1); d = (~up).sum(axis=1)
    return t_ext - S.TY_LANDFALL_H, g / max(g.max(), 1), d / max(d.max(), 1)
 
 
def v1_curves(ev, t_ext):
    up, grid_down, _ = S.site_status(ev, t_ext, "v1", with_cause=False)
    g = grid_down.sum(axis=1); d = (~up).sum(axis=1)
    return t_ext - S.TY_LANDFALL_H, g / max(g.max(), 1), d / max(d.max(), 1)
 
 
def grid_search(err_fn, a_rng, b_rng, fine=10):
    """先粗後細：粗格點 (start, stop, step) → 最佳點 ±1 個粗間距內，以粗間距 / fine 細搜。回傳 (誤差, a, b)。"""
    def search(A, B):
        return min((err_fn(float(a), float(b)), round(float(a), 4), round(float(b), 4)) for a in A for b in B)
    _, a0, b0 = search(np.arange(*a_rng), np.arange(*b_rng))
    da, db = a_rng[2], b_rng[2]
    return search(np.arange(max(a0 - da, a_rng[0]), a0 + da + 1e-9, da / fine),
                  np.arange(max(b0 - db, b_rng[0]), b0 + db + 1e-9, db / fine))
 
 
def sse(curve, pts):
    h, y = curve
    return sum((np.interp(t, h, y) - v) ** 2 for t, v, _ in pts)
 
 
def main():
    cells, sites = S.build_world()
    ev = S.simulate_truth(cells, sites, "v1")["events"]
    t_ext = np.arange(0.0, T_EXT_H + 1e-9, S.DT_MIN / 60.0)
    power_pts = series("national_power_households", ("pending", "out"))
    bs_pts = series("national_base_stations", ("pending", "damaged"))
 
    def e_power(F, tau):
        h, g, _ = model_curves(ev, t_ext, ("floor_exp", F, tau))
        return sse((h, g), power_pts)
    err_p, Fp, tp = grid_search(e_power, (0.0, 30.01, 2.0), (5.0, 150.01, 5.0))    # (F_p, τ_p)
    P = ("floor_exp", Fp, tp)
 
    def e_site(lam, k):
        h, _, d = model_curves(ev, t_ext, P, ("weibull", lam, k))
        viol = sum(max(lo - np.interp(t, h, d), 0) ** 2 for t, lo, _ in LOWER_BOUNDS) + \
            sum(max(np.interp(t, h, d) - hi, 0) ** 2 for t, hi, _ in UPPER_BOUNDS)
        return sse((h, d), bs_pts) + PENALTY * viol
    err_s, Fs, ts = grid_search(e_site, (5.0, 300.01, 5.0), (0.2, 3.01, 0.1))    # (λ_s, k_s)
    Sp = ("weibull", Fs, ts)
 
    h1, g1, d1 = v1_curves(ev, t_ext)
    hp, gp, dp = model_curves(ev, t_ext, P)                 # 只有市電（階段 1）
    hf, gf, df = model_curves(ev, t_ext, P, Sp)             # 市電＋站台搶修（階段 2）
    at = lambda h, y, t: float(np.interp(t, h, y))          # noqa: E731
    rows = {"power_fit": [], "base_station": []}
    print("【階段 1】市電恢復 = F_p + Exp(τ_p)，擬合 4 個停電時點 → F_p = %.2f h，τ_p = %.2f h（平方誤差和 %.5f）" % (Fp, tp, err_p))
    for t, y, src in power_pts:
        rows["power_fit"].append({"h": round(t, 2), "real": round(y, 4), "v1": round(at(h1, g1, t), 4), "calibrated": round(at(hf, gf, t), 4), "src": src})
        print("  登陸後 %+6.1f h  停電  真實 %5.1f%%  v1 %5.1f%%  校準 %5.1f%%  [%s]" % (t, 100 * y, 100 * at(h1, g1, t), 100 * at(hf, gf, t), src))
    print("【檢驗首版假設】只有市電、無站台搶修時的基地台待修（未擬合）：")
    for t, y, src in bs_pts:
        print("  登陸後 %+6.1f h  基地台  真實 %5.1f%%  只有市電 %5.1f%%  [%s]" % (t, 100 * y, 100 * at(hp, dp, t), src))
    print("  → 基地台恢復遠慢於市電，「基地台隨市電恢復」不成立")
    print("【階段 2】站台搶修 = Weibull(λ_s, k_s)，擬合 2 個基地台時點＋2 個不等式約束→ λ_s = %.2f h，k_s = %.3f（平方誤差和 %.6f）" % (Fs, ts, err_s))
    for t, y, src in bs_pts:
        rows["base_station"].append({"h": round(t, 2), "real": round(y, 4), "v1": round(at(h1, d1, t), 4),
                                     "power_only": round(at(hp, dp, t), 4), "calibrated": round(at(hf, df, t), 4), "src": src})
        print("  登陸後 %+6.1f h  基地台  真實 %5.1f%%  v1 %5.1f%%  校準 %5.1f%%  [%s]" % (t, 100 * y, 100 * at(h1, d1, t), 100 * at(hf, df, t), src))
    late, eta = at(hf, df, 105.3), at(hf, df, 111.3)
    for t, b, why in LOWER_BOUNDS + UPPER_BOUNDS:
        v = at(hf, df, t)
        ok_b = v > b if (t, b, why) in LOWER_BOUNDS else v <= b
        print("  約束：登陸後 %.0f h 待修 %.1f%% %s %.0f%%（%s）%s" % (t, 100 * v, ">" if (t, b, why) in LOWER_BOUNDS else "≤",
              100 * b, why, "✓" if ok_b else "✗ 違反"))
    print("  參考：官方預估 111 h 全數修復，模型 111 h 待修 %.1f%%（官方預估未達成，第 16 次會報仍要求「本週完成」）" % (100 * eta))
 
    ok = (S.POWER_FLOOR_H, S.POWER_TAU_H, S.SITE_LAMBDA_H, S.SITE_SHAPE) == (Fp, tp, Fs, ts)
    print("[self-check] scenario_hualien 參數 = %s %s" % ((S.POWER_FLOOR_H, S.POWER_TAU_H, S.SITE_LAMBDA_H, S.SITE_SHAPE),
          "（一致）" if ok else "→ 請更新為 POWER_FLOOR_H, POWER_TAU_H = %s, %s；SITE_LAMBDA_H, SITE_SHAPE = %s, %s" % (Fp, tp, Fs, ts)))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "restore_calibration.json"), "w", encoding="utf-8") as f:
        json.dump({"power": {"floor_h": Fp, "tau_h": tp, "sse": round(err_p, 6)}, "site": {"weibull_lambda_h": Fs, "weibull_shape": ts, "sse": round(err_s, 8)},
                   **rows, "bs_pending_105h": round(late, 4), "bs_pending_111h": round(eta, 4), "consistent_with_scenario": ok},
                  f, ensure_ascii=False, indent=1)
    make_figure(power_pts, bs_pts, (h1, g1, d1), (hp, gp, dp), (hf, gf, df), (Fp, tp, Fs, ts))
    return 0 if ok else 1
 
 
def make_figure(power_pts, bs_pts, v1, pw, full, par):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    Fp, tp, Fs, ts = par
    for lang, L in figlang.languages(plt):
        fig, axes = plt.subplots(1, 2, figsize=(14, 5.4))
        fig.patch.set_facecolor(SURF)
        panels = (
            (axes[0], 1, power_pts, L("階段 1：市電恢復（4 點擬合）", "Stage 1: grid power (fit to 4 points)"),
             [(v1, "#b9b8b2", "-", L("S9 首版 v1", "S9 v1")),
              (full, "#2a78d6", "-", L("校準：F_p = %.2f h、τ_p = %.2f h" % (Fp, tp), "calibrated: F_p = %.2f h, tau_p = %.2f h" % (Fp, tp)))]),
            (axes[1], 2, bs_pts, L("階段 2：基地台（只有市電不夠 → 加上站台搶修）", "Stage 2: base stations (power only fails, add site repair)"),
             [(v1, "#b9b8b2", "-", L("S9 首版 v1", "S9 v1")),
              (pw, "#2a78d6", "--", L("只有市電（首版假設，被證偽）", "power only (v1 assumption, falsified)")),
              (full, "#2a78d6", "-", L("市電＋站台搶修 Weibull(λ = %.1f h, k = %.2f)" % (Fs, ts), "power + site repair Weibull(lambda = %.1f h, k = %.2f)" % (Fs, ts)))]))
        for ax, idx, pts, title, lines in panels:
            for cur, col, ls, lab in lines:
                ax.plot(cur[0], 100 * cur[idx], color=col, ls=ls, lw=2.1, label=lab)
            ax.plot([t for t, _, _ in pts], [100 * y for _, y, _ in pts], "o", color="#eb6834", ms=9, mec=SURF, mew=2,
                    label=L("丹娜絲官方數字", "Danas official"))
            for j, (t, y, src) in enumerate(pts):
                ax.annotate("%s %.1f%%" % (src, 100 * y), (t, 100 * y), xytext=(8, 6 if j % 2 == 0 else -16),
                            textcoords="offset points", color=INK2, fontsize=9)
            ax.axvline(0, color=INK2, lw=1, ls=":")
            ax.set_xlim(-10, 240); ax.set_ylim(0, 105)
            ax.set_xlabel(L("登陸後小時數", "Hours since landfall"), color=INK2)
            ax.set_ylabel(L("尚未恢復的比例（%）", "Not yet restored (%)"), color=INK2)
            ax.set_title(title, color=INK, loc="left", fontsize=12)
            ax.legend(loc="upper right", fontsize=8.5, frameon=False)
            ax.set_facecolor(SURF); ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                ax.spines[s].set_color(GRID)
            ax.tick_params(colors=INK2, labelsize=8)
        fig.suptitle(L("S9 修復速度校準：丹娜絲官方數字顯示「基地台比電力恢復得慢」",
                       "S9 recovery calibration: Danas data show base stations recover slower than power"),
                     color=INK, fontsize=12, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.94))
        dst = figlang.path(OUT, "restore_calibration", lang)
        fig.savefig(dst, dpi=150, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    sys.exit(main())