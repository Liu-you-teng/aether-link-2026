#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
link_quality.py — S11c／C2 鏈路品質預測：颱風雨中，每格、每 10 分鐘，三種衛星鏈路還剩多少？
 
輸入
  out/comms/visibility.json   S11b：花蓮區每 10 分鐘「最高仰角那顆衛星」的仰角與斜距（OneWeb、Starlink）
  out/scenario/world.json     S9：花蓮陸地網格
  sim/scenario_hualien.py     S9：雨量場 rain_mm_h(lat, lon, t_h)（確定性函式，直接匯入）
 
時間對齊：S9 颱風的 72 小時（每 10 分鐘）逐點疊加在 S11b 的 72 小時衛星幾何上。
         意義是「若同等級颱風在這 72 小時發生」；兩者時間起點不同，屬情境疊加，非歷史重建。
 
三種鏈路（參數與出處見 LINKS、D2D；全部集中於此，便於審查與敏感度分析）
  OneWeb Ku   用戶終端   [DP19] Table 6；最低仰角 55°（[DP19] §2）
  Starlink Ku 用戶終端   [DP19] Table 6；最低仰角 40°（[DP19] §2；後續申請已放寬，此處取原設計值）
  手機直連 D2D（約 2 GHz）[D2C] 實測每波束約 4 Mbps；以此反推晴空 SINR，再扣雨衰
                         D2D 衛星只占 Starlink 約 6%（[D2C]：約 400 / 7,000+）。每個時刻仰角 ≥ 40° 的 Starlink 有 n 顆，
                         視為隨機子集：至少一顆 D2D 可用的機率 1 − (1 − 0.06)^n，以固定種子逐時刻抽樣（CRN）
 
判定：仰角 < 最低仰角 → 幾何中斷；C/N < −2.35 dB（DVB-S2 最低 MODCOD，[S2]）→ 雨衰中斷
輸出：out/comms/link_quality.json、out/comms/link_quality_{en,zh}.png
執行：python3 comms/link_quality.py
"""
import json
import math
import os
import sys
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import linkbudget as lb  # noqa: E402
import figlang  # noqa: E402
from scenario_hualien import rain_mm_h  # noqa: E402
 
OUT = os.path.join(ROOT, "out", "comms")
REGION = "hualien"
H_RAIN_KM = 5.0              # 雨層高度 h_R = h0 + 0.36 km；h0 取副熱帶典型值約 4.6 km（假設，待以 ITU-R P.839 數位圖校正）
H_RAIN_SENS = (4.5, 5.5)     # 敏感度分析
SNR_MIN_DB = -2.35           # [S2] DVB-S2 QPSK 1/4
HEAVY_RAIN = 30.0            # 豪雨門檻 mm/h（中央氣象署「豪雨」為 24 h 200 mm；此處取瞬時 30 mm/h 作分組，屬分析用定義）
# [DP19] Table 6 全部欄位；ref_* 用來校準「其他損耗」（論文未逐項列出的指向、干擾、實作損耗等）
LINKS = {
    "oneweb_ku": {"const": "oneweb", "f_ghz": 13.5, "eirp_dbw": 34.6, "g_rx_dbi": 38.3, "t_sys_k": 350.1,
                  "bw_hz": 250e6, "l_atm_db": 0.41, "min_el_deg": 55.0,
                  "ref_path_km": 1504, "ref_req_ebn0_db": 5.2, "ref_margin_db": 0.76, "ref_rate_mbps": 599.4,
                  "src": "DP19 Table 6 (OneWeb)"},
    "starlink_ku": {"const": "starlink", "f_ghz": 13.5, "eirp_dbw": 36.7, "g_rx_dbi": 37.7, "t_sys_k": 362.9,
                    "bw_hz": 250e6, "l_atm_db": 0.53, "min_el_deg": 40.0,
                    "ref_path_km": 1684, "ref_req_ebn0_db": 5.9, "ref_margin_db": 0.82, "ref_rate_mbps": 674.3,
                    "src": "DP19 Table 6 (SpaceX)"},
}
 
 
def other_loss_db(p):
    """校準：使參考斜距下的 C/N 等於論文達成值 = (Eb/N0 需求 + 餘裕) + 10·log10(Rb / B)。"""
    paper_cn = p["ref_req_ebn0_db"] + p["ref_margin_db"] + 10 * math.log10(p["ref_rate_mbps"] * 1e6 / p["bw_hz"])
    ours = lb.cn_db(p["eirp_dbw"], p["g_rx_dbi"], p["t_sys_k"], p["bw_hz"], lb.fspl_db(p["ref_path_km"], p["f_ghz"]), p["l_atm_db"])
    return float(ours - paper_cn)
D2D = {"const": "starlink", "f_ghz": 1.99, "bw_hz": 5e6, "rate_ref_mbps": 4.0, "min_el_deg": 40.0,
       "fraction_of_starlink": 0.06, "seed": 20261013,
       "src": "D2C arXiv 2506.00283（~4 Mbps/beam、~400/7,000+ 顆）；最低仰角 40° 與隨機子集模型為假設"}
NAME = {"oneweb_ku": ("OneWeb Ku 終端", "OneWeb Ku terminal"), "starlink_ku": ("Starlink Ku 終端", "Starlink Ku terminal"),
        "d2d": ("手機直連 D2D", "Direct-to-cell D2D")}
 
 
def d2d_sinr_ref():
    """反解晴空 SINR：使 η(SINR)·B = 實測速率。"""
    eta = D2D["rate_ref_mbps"] * 1e6 / D2D["bw_hz"]
    lin = 1.25 * (2 ** (eta / 0.75) - 1.0)
    return 10 * math.log10(lin)
 
 
def evaluate(vis, lats, lons, n_steps, step_min, h_rain, rain=None):
    """回傳每條鏈路 {snr, rate, up, cause}，形狀 [T, C]；以及雨量 [T, C]。
    rain 可傳入外部雨量場 [T, C]（例如 S12 預測式切換用的雨量預報）；預設為 S9 真實雨量。"""
    if rain is None:
        rain = np.stack([rain_mm_h(lats, lons, k * step_min / 60.0) for k in range(n_steps)])
    lat_c = float(np.mean(lats))
    out = {}
    for name, p in LINKS.items():
        el = np.array(vis[p["const"]]["max_el_deg"])
        d = np.array(vis[p["const"]]["slant_km_at_max_el"])
        snr = np.full(rain.shape, np.nan)
        l_other = other_loss_db(p)
        for k in range(n_steps):
            if el[k] < p["min_el_deg"]:
                continue
            a = lb.rain_attenuation_db(rain[k], el[k], p["f_ghz"], lat_c, h_rain)
            snr[k] = lb.cn_db(p["eirp_dbw"], p["g_rx_dbi"], p["t_sys_k"], p["bw_hz"], lb.fspl_db(d[k], p["f_ghz"]),
                              p["l_atm_db"] + l_other, a)
        geo_down = np.isnan(snr)
        up = ~geo_down & (snr >= SNR_MIN_DB)
        rate = np.where(up, lb.spectral_eff(np.nan_to_num(snr, nan=-99)) * p["bw_hz"] / 1e6, 0.0)
        out[name] = {"snr": snr, "rate": rate, "up": up, "geo_down": geo_down}
    el = np.array(vis[D2D["const"]]["max_el_deg"])
    n_vis = np.array(vis[D2D["const"]]["count"][str(int(D2D["min_el_deg"]))])
    p_any = 1.0 - (1.0 - D2D["fraction_of_starlink"]) ** n_vis
    d2d_vis = np.random.default_rng(D2D["seed"]).random(n_steps) < p_any
    sinr0 = d2d_sinr_ref()
    snr = np.full(rain.shape, np.nan)
    for k in range(n_steps):
        if d2d_vis[k]:     # 雨徑以最高仰角 Starlink 近似（2 GHz 雨衰本就可忽略）
            snr[k] = sinr0 - lb.rain_attenuation_db(rain[k], el[k], D2D["f_ghz"], lat_c, h_rain)
    geo_down = np.isnan(snr)
    up = ~geo_down & (snr >= SNR_MIN_DB)
    out["d2d"] = {"snr": snr, "up": up, "geo_down": geo_down,
                  "rate": np.where(up, lb.spectral_eff(np.nan_to_num(snr, nan=-99)) * D2D["bw_hz"] / 1e6, 0.0)}
    return rain, out
 
 
def cond(event, given):
    """條件比例 P(event | given)；given 為空時回傳 None。"""
    return round(float(event[given].mean()), 4) if given.any() else None
 
 
def summarize(rain, res):
    heavy = rain >= HEAVY_RAIN
    s = {}
    for name, r in res.items():
        rain_down = ~r["geo_down"] & ~r["up"]
        s[name] = {"availability": round(float(r["up"].mean()), 4),
                   "availability_heavy_rain": round(float(r["up"][heavy].mean()), 4) if heavy.any() else None,
                   "geo_outage": round(float(r["geo_down"].mean()), 4),
                   "rain_outage": round(float(rain_down.mean()), 4),
                   "rain_outage_heavy_rain": round(float(rain_down[heavy].mean()), 4) if heavy.any() else None,
                   "rain_outage_given_sat_heavy": cond(rain_down, ~r["geo_down"] & heavy),
                   "rain_outage_given_sat_dry": cond(rain_down, ~r["geo_down"] & (rain < 1.0)),
                   "median_rate_mbps_when_up": round(float(np.median(r["rate"][r["up"]])), 1) if r["up"].any() else 0.0,
                   "min_snr_db": round(float(np.nanmin(r["snr"])), 2)}
    return s
 
 
def main():
    with open(os.path.join(OUT, "visibility.json"), encoding="utf-8") as f:
        V = json.load(f)
    with open(os.path.join(ROOT, "out", "scenario", "world.json"), encoding="utf-8") as f:
        W = json.load(f)
    cells = [c for c in W["cells"] if c["land"]]
    lats, lons = np.array([c["lat"] for c in cells]), np.array([c["lon"] for c in cells])
    vis = V["regions"][REGION]["constellations"]
    T, dt = V["n_steps"], V["step_min"]
    rain, res = evaluate(vis, lats, lons, T, dt, H_RAIN_KM)
    S = summarize(rain, res)
    sens = {str(h): summarize(*evaluate(vis, lats, lons, T, dt, h))["oneweb_ku"]["rain_outage_given_sat_heavy"]
            for h in H_RAIN_SENS}
    heavy = rain >= HEAVY_RAIN
    print("C2 鏈路品質：花蓮陸地 %d 格 × %d 時刻（每 %d 分鐘）；雨層高度 %.1f km" % (len(cells), T, dt, H_RAIN_KM))
    print("雨量：最大 %.1f mm/h；≥ %.0f mm/h 的格點時刻占 %.1f%%" % (rain.max(), HEAVY_RAIN, 100 * heavy.mean()))
    print("D2D 晴空 SINR（由實測 4 Mbps 反推）= %.2f dB" % d2d_sinr_ref())
    for n, p in LINKS.items():
        print("%s 校準「其他損耗」= %.2f dB（使參考斜距 %d km 下重現論文 C/N）" % (n, other_loss_db(p), p["ref_path_km"]))
    print("\n%-12s %8s %9s %18s %18s %11s %9s" % ("鏈路", "整體可用", "幾何中斷", "雨衰中斷｜有衛星·無雨", "雨衰中斷｜有衛星·豪雨", "可用時中位速率", "最低SNR"))
    for name, s in S.items():
        f = lambda v: "   —  " if v is None else "%6.2f%%" % (100 * v)  # noqa: E731
        print("%-12s %7.2f%% %8.2f%% %18s %18s %8.1f Mbps %7.2f dB" % (
            name, 100 * s["availability"], 100 * s["geo_outage"], f(s["rain_outage_given_sat_dry"]),
            f(s["rain_outage_given_sat_heavy"]), s["median_rate_mbps_when_up"], s["min_snr_db"]))
    print("\n敏感度：OneWeb Ku「有衛星·豪雨」雨衰中斷率 — 雨層 %s km：%s" % (
        " / ".join(str(h) for h in (H_RAIN_SENS[0], H_RAIN_KM, H_RAIN_SENS[1])),
        " / ".join("%.1f%%" % (100 * v) for v in (sens[str(H_RAIN_SENS[0])], S["oneweb_ku"]["rain_outage_given_sat_heavy"], sens[str(H_RAIN_SENS[1])]))))
    report = {"region": REGION, "t0_geometry_utc": V["t0_utc"], "step_min": dt, "n_steps": T,
              "note": "S9 颱風雨場疊加於 S11b 星座幾何（情境疊加，非歷史重建）",
              "params": {"links": LINKS, "d2d": D2D, "h_rain_km": H_RAIN_KM, "snr_min_db": SNR_MIN_DB,
                         "heavy_rain_mmh": HEAVY_RAIN, "d2d_sinr_ref_db": round(d2d_sinr_ref(), 3),
                         "other_loss_db": {n: round(other_loss_db(p), 3) for n, p in LINKS.items()}},
              "summary": S, "sensitivity_oneweb_rain_outage_given_sat_heavy_by_h_rain": sens,
              "cells": [c["cell_id"] for c in cells],
              "rain_mmh": np.round(rain, 1).tolist(),
              "rate_mbps": {n: np.round(r["rate"], 1).tolist() for n, r in res.items()}}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "link_quality.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, separators=(",", ":"))
    print("輸出：out/comms/link_quality.json")
    make_figure(rain, res, S, dt)
 
 
def make_figure(rain, res, S, dt):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    COL = {"oneweb_ku": "#2a78d6", "starlink_ku": "#eb6834", "d2d": "#1baf7a"}
    hrs = np.arange(rain.shape[0]) * dt / 60.0
    for lang, L in figlang.languages(plt):
        fig, axes = plt.subplots(2, 2, figsize=(14, 9))
        fig.patch.set_facecolor(SURF)
        ax = axes[0][0]
        ax.fill_between(hrs, np.percentile(rain, 5, axis=1), np.percentile(rain, 95, axis=1), color="#2a78d6", alpha=0.15, lw=0,
                        label=L("5–95% 網格", "5–95% of cells"))
        ax.plot(hrs, np.median(rain, axis=1), color="#2a78d6", lw=1.8, label=L("中位數", "median"))
        ax.axhline(HEAVY_RAIN, color=INK2, lw=0.8, ls=":")
        ax.text(35.5, HEAVY_RAIN + 1, L("豪雨分組門檻 %d mm/h" % HEAVY_RAIN, "heavy-rain bin %d mm/h" % HEAVY_RAIN),
                color=INK2, fontsize=8, ha="right")
        ax.set_title(L("S9 颱風：花蓮陸地網格雨量", "S9 typhoon: rain over Hualien land cells"), color=INK, loc="left", fontsize=11.5)
        ax.set_ylabel("mm/h", color=INK2)
        per_h = int(60 / dt)
        hh = np.arange(rain.shape[0] // per_h)
 
        def hourly(x):
            return x[: len(hh) * per_h].reshape(len(hh), per_h, -1)
        ax = axes[0][1]
        for n in ("oneweb_ku", "starlink_ku", "d2d"):
            r = res[n]
            sat = hourly(~r["geo_down"]); rd = hourly(~r["geo_down"] & ~r["up"])
            with np.errstate(invalid="ignore"):
                frac = 100 * rd.sum(axis=(1, 2)) / sat.sum(axis=(1, 2))
            ax.plot(hh + 0.5, frac, color=COL[n], lw=1.8, marker="o", ms=3, label=L(*NAME[n]))
        ax.set_title(L("雨衰中斷率（只看頭頂有衛星的時刻，每小時）", "Rain-fade outage given a satellite overhead (hourly)"),
                     color=INK, loc="left", fontsize=11.5)
        ax.set_ylabel("%", color=INK2); ax.set_ylim(bottom=0)
        ax = axes[1][0]
        for n in ("oneweb_ku", "starlink_ku", "d2d"):
            ax.plot(hh + 0.5, np.maximum(hourly(res[n]["rate"]).mean(axis=(1, 2)), 0.1), color=COL[n], lw=1.8, label=L(*NAME[n]))
        ax.set_yscale("log"); ax.set_ylim(0.08, 3000)
        ax.set_title(L("每小時平均可得速率（每波束，含中斷為 0，對數軸）", "Hourly mean achievable beam rate (outage = 0, log)"),
                     color=INK, loc="left", fontsize=11.5)
        ax.set_ylabel("Mbps", color=INK2)
        ax = axes[1][1]
        names = ["oneweb_ku", "starlink_ku", "d2d"]
        x = np.arange(len(names))
        dry = [100 * (S[n]["rain_outage_given_sat_dry"] or 0) for n in names]
        hvy = [100 * (S[n]["rain_outage_given_sat_heavy"] or 0) for n in names]
        b1 = ax.bar(x - 0.19, dry, 0.36, color=[COL[n] for n in names], alpha=0.45, label=L("無雨（< 1 mm/h）", "no rain (< 1 mm/h)"))
        b2 = ax.bar(x + 0.19, hvy, 0.36, color=[COL[n] for n in names], label=L("豪雨（≥ %d mm/h）" % HEAVY_RAIN, "heavy (≥ %d mm/h)" % HEAVY_RAIN))
        for bars in (b1, b2):
            for r in bars:
                ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 0.5, "%.1f%%" % r.get_height(), ha="center", color=INK, fontsize=9)
        ax.set_xticks(x); ax.set_xticklabels([L(*NAME[n]) for n in names], color=INK2)
        ax.set_ylim(0, max(hvy + dry + [5]) * 1.25)
        ax.set_title(L("雨衰中斷率：無雨 vs 豪雨（頭頂有衛星時）", "Rain-fade outage: dry vs heavy (satellite overhead)"),
                     color=INK, loc="left", fontsize=11.5)
        ax.set_ylabel("%", color=INK2)
        for i, a in enumerate(axes.flat):
            a.set_facecolor(SURF)
            a.grid(color=GRID, lw=0.6); a.set_axisbelow(True)
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                a.spines[s].set_color(GRID)
            a.tick_params(colors=INK2, labelsize=8)
            if i < 3:
                a.set_xlim(0, 36)
                a.set_xlabel(L("颱風情境小時（S9：第 10 小時登陸）", "Scenario hour (S9 landfall at h10)"), color=INK2)
                a.legend(loc="upper right", fontsize=8.5, frameon=False)
        fig.suptitle(L("S11c 鏈路品質：S9 颱風雨場 × 真實星座幾何（ITU-R P.838/P.618；參數 del Portillo 2019、D2D 實測；時間軸取前 36 小時）",
                       "S11c link quality: S9 typhoon rain x real constellation geometry (ITU-R P.838/P.618)"),
                     color=INK, fontsize=12, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.96))
        dst = figlang.path(OUT, "link_quality", lang)
        fig.savefig(dst, dpi=140, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    main()