#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sar_change.py — S13／R1：丹娜絲真實 Sentinel-1 → 變化證據 → 與 S10 同一道整數判定（可直接送進零知識電路）

要回答的三個問題
  Q1 真實雜訊有多大？用「颱風前 vs 颱風前」的降軌對（06-28 S1A vs 07-04 S1C）量出沒有災害時的變化分布，
     由此定門檻與網格協方差；並以棋盤交叉驗證量測整數判定的實際誤報率（設計值 0.1%）。
  Q2 SAR 看到了什麼？升軌 07-08（登陸後 42 h，主要證據）與降軌 07-10（受 0709 豪雨干擾）的「變暗成水」像素與網格變化；
     升軌 07-20 用來分辨「暫時」與「持續」（持續者多為稻田灌水或魚塭操作，不是颱風淹水）。
  Q3 多源比對：SAR（面積式物理量測）與官方報告（人工通報的點位與件數）各自觀測什麼、彼此是否一致。
     不預設任何一方為真值；官方報告與衛星同列為一個來源，標明其觀測型態與涵蓋範圍。

方法（全部可解釋：閾值＋簡單分類器）
  前處理   線性後向散射 → 5×5 均值濾波（有效像素加權）→ dB
  地表分類 ESA WorldCover 2021（10 m）最近鄰取樣到 S1 網格：常態水體、建地、濕地不納入分析（建地淹水會變亮，C 波段 20 m 無法判讀）
  水體分類器：以颱風前影像中「WorldCover 常態水體」vs「分析地表」為訓練標籤，比較三種線性分類器
              （只用 VV、只用 VH、VV+VH 的 Fisher 線性判別），各自取最小錯誤率門檻（等先驗），選錯誤率最低者
              （真實資料：常態水體含被風吹粗的海面與開打水車的魚塭，單用 VV 錯誤率偏高）
  變化門檻 T_d：雜訊對（降軌前 vs 前）分析地表 ΔVV 的第 1 百分位
  變暗成水 颱風後判為水 且 颱風前判為非水 且 ΔVV < T_d
  網格證據 0.01° 網格內分析地表像素的平均 [ΔVV, ΔVH]（扣除全區中位數共模）；協方差 R 由雜訊對的網格平均量測（穩健估計）
           → fqs.quantize_for("change_evidence") → 與電路相同的整數判定；輸出零知識批次

輸入：data/raw/s1/s1_*、data/raw/worldcover/ESA_WorldCover_10m_2021_v200_N21E120_Map.tif、cases/danas/hazard_facts.json
輸出：out/cases/danas_sar_change.json、danas_sar_zk_batch.json、danas_sar_change_{en,zh}.png
執行：python3 cases/danas/sar_change.py
      python3 zk/run_batch.py change_evidence out/cases/danas_sar_zk_batch.json   # 真實衛星資料 → Groth16 證明
"""
import glob
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "zk"))
import figlang  # noqa: E402
import fqs  # noqa: E402
from inspect_s1 import read_band, scenes  # noqa: E402

OUT = os.path.join(ROOT, "out", "cases")
WC_PATH = os.path.join(ROOT, "data", "raw", "worldcover", "ESA_WorldCover_10m_2021_v200_N21E120_Map.tif")
BOX = 5                         # 均值濾波視窗（像素；20 m → 100 m）
T_D_PCT = 1.0                   # 變化門檻：雜訊對 ΔVV 的第 1 百分位
MIN_DOMAIN_FRAC = 0.5           # 網格內分析地表有效像素比例下限（太少則平均值不可靠）
ZK_N = 16                       # 零知識批次筆數（通過 8＋未通過 8）
WC_CLASS = {10: "樹林", 20: "灌叢", 30: "草地", 40: "農地", 50: "建地", 60: "裸地", 70: "冰雪",
            80: "常態水體", 90: "草本濕地", 95: "紅樹林", 100: "苔蘚"}
WC_EN = {10: "tree", 20: "shrub", 30: "grass", 40: "cropland", 50: "built-up", 60: "bare", 70: "snow",
         80: "perm. water", 90: "wetland", 95: "mangrove", 100: "moss"}
DOMAIN = (10, 20, 30, 40, 60)   # 分析地表
PAIRS = {                        # 名稱: (前, 後, 角色)
    "noise_desc": ("s1_20250628_desc", "s1_20250704_desc", "雜訊對（颱風前 vs 前，S1A vs S1C）"),
    "post_asc": ("s1_20250626_asc", "s1_20250708_asc", "主要證據：登陸後 42 h"),
    "post_desc": ("s1_20250628_desc", "s1_20250710_desc", "輔助：登陸後 3.5 天（含 0709 豪雨）"),
    "recov_asc": ("s1_20250626_asc", "s1_20250720_asc", "退水後 13.8 天（稻作／魚塭季節變化）"),
}


# ---------------------------------------------------------------- 讀取與前處理
def box_mean(lin, valid, k=BOX):
    """有效像素加權的 k×k 均值濾波（積分影像，O(N)）。"""
    v = np.where(valid, lin, 0.0)
    w = valid.astype(float)
    p = k // 2

    def csum(a):
        a = np.pad(a, ((p + 1, p), (p + 1, p)))
        c = a.cumsum(0).cumsum(1)
        return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    s, n = csum(v), csum(w)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = s / n
    return np.where(valid & (n > 0), m, np.nan)


def db(x):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(x > 0, 10.0 * np.log10(x), np.nan)


def load_scene(s):
    vv, mvv, bounds = read_band(s["files"]["VV"])
    vh, mvh, _ = read_band(s["files"]["VH"])
    ok = mvv & mvh & (vv > 0) & (vh > 0)
    return {"vv": db(box_mean(vv, ok)), "vh": db(box_mean(vh, ok)), "valid": ok, "bounds": bounds, "shape": vv.shape}


def pixel_grid(bounds, shape):
    w, s_, e, n = bounds
    H, W = shape
    lat = n - (np.arange(H) + 0.5) * (n - s_) / H
    lon = w + (np.arange(W) + 0.5) * (e - w) / W
    return lat, lon


def load_worldcover(bounds, shape):
    """只讀範圍視窗（整幅 36000×36000 會用掉 1.3 GB），再以最近鄰取樣到 S1 像素中心。"""
    import rasterio
    lat, lon = pixel_grid(bounds, shape)
    with rasterio.open(WC_PATH) as r:
        t = r.transform
        rows = np.floor((lat - t.f) / t.e).astype(int)
        cols = np.floor((lon - t.c) / t.a).astype(int)
        r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
        win = r.read(1, window=((r0, r1), (c0, c1)))
    return win[np.ix_(rows - r0, cols - c0)]


def pixel_area_km2(bounds, shape):
    w, s_, e, n = bounds
    H, W = shape
    lat_c = 0.5 * (s_ + n)
    return ((n - s_) / H * 111.32) * ((e - w) / W * 111.32 * math.cos(math.radians(lat_c)))


# ---------------------------------------------------------------- 門檻
def bayes_threshold(water, land, lo=-35.0, hi=5.0, step=0.1):
    """等先驗最小錯誤率門檻：argmin_T  P(land < T) + P(water ≥ T)。"""
    water, land = np.sort(water[np.isfinite(water)]), np.sort(land[np.isfinite(land)])
    grid = np.arange(lo, hi, step)
    err = np.searchsorted(land, grid) / len(land) + (1.0 - np.searchsorted(water, grid) / len(water))
    i = int(np.argmin(err))
    return float(grid[i]), float(err[i] / 2.0)


def score(sc, clf):
    """分類器分數 = w_VV·VV + w_VH·VH（權重和為 1，單位仍為 dB）；分數 < c 判為水。"""
    return clf["w"][0] * sc["vv"] + clf["w"][1] * sc["vh"]


def is_water(sc, clf):
    return score(sc, clf) < clf["c"]


def water_classifier(sc, wc, dom):
    """三種線性分類器（VV、VH、Fisher LDA）各取最小錯誤率門檻，回傳錯誤率最低者與全部比較。"""
    ok = sc["valid"] & np.isfinite(sc["vv"]) & np.isfinite(sc["vh"])
    Xw = np.stack([sc["vv"][ok & (wc == 80)], sc["vh"][ok & (wc == 80)]], axis=1)
    Xl = np.stack([sc["vv"][ok & dom], sc["vh"][ok & dom]], axis=1)
    Sw = 0.5 * (np.cov(Xw.T) + np.cov(Xl.T))
    w_lda = np.linalg.solve(Sw, Xl.mean(0) - Xw.mean(0))
    cands = {"VV": np.array([1.0, 0.0]), "VH": np.array([0.0, 1.0]), "LDA": w_lda / w_lda.sum()}
    out = {}
    for name, w in cands.items():
        c, err = bayes_threshold(Xw @ w, Xl @ w)
        out[name] = {"w": [round(float(x), 4) for x in w], "c": c, "err": err}
    best = min(out, key=lambda k: out[k]["err"])
    return dict(out[best], name=best), out


def dark_change(pre, post, dom, clf, t_d):
    d = post["vv"] - pre["vv"]
    ok = dom & pre["valid"] & post["valid"] & np.isfinite(d) & np.isfinite(score(pre, clf)) & np.isfinite(score(post, clf))
    return ok & is_water(post, clf) & ~is_water(pre, clf) & (d < t_d), ok


# ---------------------------------------------------------------- 網格（0.01°）
def cell_index(bounds, shape):
    lat, lon = pixel_grid(bounds, shape)
    ri = np.floor(lat * 100).astype(int); ci = np.floor(lon * 100).astype(int)
    rr, cc_ = np.meshgrid(ri, ci, indexing="ij")
    keys = rr * 100000 + cc_
    uniq, inv = np.unique(keys, return_inverse=True)
    return uniq, inv.reshape(shape)


def cell_means(pre, post, dom, uniq, inv):
    """回傳每格 (分析地表有效像素數, 該格總像素數, 平均 ΔVV, 平均 ΔVH)。"""
    dv, dh = post["vv"] - pre["vv"], post["vh"] - pre["vh"]
    ok = dom & pre["valid"] & post["valid"] & np.isfinite(dv) & np.isfinite(dh)
    K = len(uniq)
    tot = np.bincount(inv.ravel(), minlength=K)
    n = np.bincount(inv[ok], minlength=K)
    sv = np.bincount(inv[ok], weights=dv[ok], minlength=K)
    sh = np.bincount(inv[ok], weights=dh[ok], minlength=K)
    with np.errstate(invalid="ignore", divide="ignore"):
        return n, tot, sv / n, sh / n


def robust_cov(e):
    """先以中位數／MAD 剔除 |z| > 3 的格，再算樣本協方差（雜訊對中仍有少量真實地表變化，需排除）。"""
    med = np.median(e, axis=0)
    mad = 1.4826 * np.median(np.abs(e - med), axis=0)
    keep = (np.abs((e - med) / mad) <= 3.0).all(axis=1)
    return np.cov(e[keep].T), int(keep.sum())


def gate(e, R):
    """與電路相同的整數判定；協方差超出政策區間者回傳 None（不可證明）。"""
    pol = fqs.POLICIES["change_evidence"]
    lo, hi = pol["var_floor"], pol["var_cap"]
    if not (R[0][0] <= hi and R[1][1] <= hi):
        return None, None
    Rc = [[max(R[0][0], lo), R[0][1]], [R[1][0], max(R[1][1], lo)]]   # 下限只會讓判定更保守（EXCEED 模式）
    gi = fqs.quantize_for("change_evidence", e, Rc)
    return gi, fqs.float_d2(e, Rc)


# ---------------------------------------------------------------- 主程式
def main():
    facts = json.load(open(os.path.join(HERE, "hazard_facts.json"), encoding="utf-8"))
    sc = {s["name"]: s for s in scenes()}
    need = sorted({n for p in PAIRS.values() for n in p[:2]})
    miss = [n for n in need if n not in sc]
    if miss:
        sys.exit("缺少景：%s" % miss)
    S = {n: load_scene(sc[n]) for n in need}
    shapes = {S[n]["shape"] for n in need}; bnds = {tuple(np.round(S[n]["bounds"], 6)) for n in need}
    assert len(shapes) == 1 and len(bnds) == 1, "六景網格不一致：%s %s" % (shapes, bnds)
    bounds, shape = S[need[0]]["bounds"], S[need[0]]["shape"]
    wc = load_worldcover(bounds, shape)
    dom = np.isin(wc, DOMAIN)
    px_km2 = pixel_area_km2(bounds, shape)
    print("[S13] 網格 %d×%d，像素 %.0f m²；範圍 %.4f–%.4fE、%.4f–%.4fN"
          % (shape[0], shape[1], px_km2 * 1e6, bounds[0], bounds[2], bounds[1], bounds[3]))
    frac = {k: float((wc == k).mean()) for k in np.unique(wc)}
    print("      WorldCover：" + "、".join("%s %.1f%%" % (WC_CLASS.get(int(k), k), 100 * v)
                                       for k, v in sorted(frac.items(), key=lambda x: -x[1]) if v >= 0.005))

    # Q1 門檻：水體（每個軌道方向各一，入射角不同）、變化（雜訊對）
    clf, clf_all = {}, {}
    for orb, pre in (("asc", "s1_20250626_asc"), ("desc", "s1_20250628_desc")):
        clf[orb], clf_all[orb] = water_classifier(S[pre], wc, dom)
    pre_n, post_n = PAIRS["noise_desc"][:2]
    dn = S[post_n]["vv"] - S[pre_n]["vv"]
    okn = dom & S[pre_n]["valid"] & S[post_n]["valid"] & np.isfinite(dn)
    T_d = float(np.percentile(dn[okn], T_D_PCT))
    print("\n【Q1 雜訊與門檻】")
    for orb in ("asc", "desc"):
        a = clf_all[orb]
        print("  水體分類器（%s，常態水體 vs 分析地表）錯誤率：VV %.1f%%（門檻 %.1f dB）／VH %.1f%%（%.1f dB）／LDA %.1f%%"
              "（%.2f·VV + %.2f·VH < %.1f）→ 採用 %s"
              % ("升軌" if orb == "asc" else "降軌", 100 * a["VV"]["err"], a["VV"]["c"], 100 * a["VH"]["err"], a["VH"]["c"],
                 100 * a["LDA"]["err"], a["LDA"]["w"][0], a["LDA"]["w"][1], a["LDA"]["c"], clf[orb]["name"]))
    print("  雜訊對 ΔVV：中位數 %+.2f dB、標準差 %.2f dB；變化門檻 T_d = 第 %.0f 百分位 = %.2f dB"
          % (np.median(dn[okn]), np.std(dn[okn]), T_D_PCT, T_d))

    # Q2 像素層級：變暗成水
    res = {"thresholds": {"water_classifier": clf, "water_classifier_candidates": clf_all, "T_d_db": T_d, "box": BOX}, "pairs": {}}
    flood = {}
    print("\n【Q2 像素：變暗成水（分析地表，不含常態水體／建地／濕地）】")
    print("  %-12s %-34s %10s %12s %10s" % ("影像對", "角色", "有效 km²", "變暗成水 km²", "比例"))
    for key, (pre, post, role) in PAIRS.items():
        orb = "asc" if pre.endswith("asc") else "desc"
        f, ok = dark_change(S[pre], S[post], dom, clf[orb], T_d)
        flood[key] = (f, ok)
        by_cls = {WC_EN[k]: round(float((f & (wc == k)).sum() * px_km2), 3) for k in DOMAIN}
        res["pairs"][key] = {"pre": pre, "post": post, "role": role, "valid_km2": round(float(ok.sum() * px_km2), 2),
                             "dark_km2": round(float(f.sum() * px_km2), 3), "dark_frac": round(float(f.sum() / max(ok.sum(), 1)), 5),
                             "dark_km2_by_class": by_cls}
        r = res["pairs"][key]
        print("  %-12s %-34s %10.1f %12.2f %9.3f%%" % (key, role, r["valid_km2"], r["dark_km2"], 100 * r["dark_frac"]))
    fa = res["pairs"]["noise_desc"]["dark_frac"]
    for key in ("post_asc", "post_desc", "recov_asc"):
        res["pairs"][key]["ratio_to_noise"] = round(res["pairs"][key]["dark_frac"] / fa, 2) if fa > 0 else None
    # 升軌：07-08 變暗成水者，07-20 是否仍為水
    f08, ok08 = flood["post_asc"]
    w20 = is_water(S["s1_20250720_asc"], clf["asc"])
    persist = f08 & w20
    transient = f08 & ~w20
    res["asc_temporal"] = {"transient_km2": round(float(transient.sum() * px_km2), 3),
                           "persistent_km2": round(float(persist.sum() * px_km2), 3)}
    # 升軌 07-08 與降軌 07-10 的一致性（兩者都有效的區域）
    f10, ok10 = flood["post_desc"]
    both = ok08 & ok10
    inter = (f08 & f10 & both).sum(); union = ((f08 | f10) & both).sum()
    res["asc_desc_jaccard"] = round(float(inter / union), 4) if union else None
    print("  升軌 07-08 變暗成水：到 07-20 已恢復（暫時）%.2f km²、仍為水（持續）%.2f km²；升／降軌一致性 Jaccard %s"
          % (res["asc_temporal"]["transient_km2"], res["asc_temporal"]["persistent_km2"], res["asc_desc_jaccard"]))

    # Q2 網格層級：變化向量 → 整數判定
    uniq, inv = cell_index(bounds, shape)
    cid = ["TW-%05d-%05d" % (k // 100000, k % 100000) for k in uniq]
    Ecell = {}
    for key in ("noise_desc", "post_asc", "post_desc"):
        pre, post, _ = PAIRS[key]
        n, tot, mv, mh = cell_means(S[pre], S[post], dom, uniq, inv)
        use = (n >= MIN_DOMAIN_FRAC * tot) & np.isfinite(mv) & np.isfinite(mh)
        e = np.stack([mv, mh], axis=1)
        cm = np.median(e[use], axis=0)                     # 全區共模（濕土、校正差、S1A/S1C 差）
        Ecell[key] = {"n": n, "use": use, "e": e - cm, "cm": cm}
    R, n_keep = robust_cov(Ecell["noise_desc"]["e"][Ecell["noise_desc"]["use"]])
    # 棋盤交叉驗證：用一半網格估 R，在另一半量測誤報率
    rows, cols = uniq // 100000, uniq % 100000
    checker = ((rows + cols) % 2 == 0)
    fa_cv = []
    for half in (checker, ~checker):
        u_est = Ecell["noise_desc"]["use"] & half; u_tst = Ecell["noise_desc"]["use"] & ~half
        R_h, _ = robust_cov(Ecell["noise_desc"]["e"][u_est])
        dec = [gate(list(x), R_h.tolist())[0] for x in Ecell["noise_desc"]["e"][u_tst]]
        fa_cv.append((sum(1 for g in dec if g is not None and g.decide()), sum(1 for g in dec if g is not None)))
    fa_n, fa_d = sum(a for a, _ in fa_cv), sum(b for _, b in fa_cv)
    print("\n【Q1 續：網格雜訊與整數判定誤報率】")
    print("  雜訊對網格平均變化協方差（穩健，%d 格）：σ_VV %.2f dB、σ_VH %.2f dB、相關 %.2f；共模 %+.2f / %+.2f dB"
          % (n_keep, math.sqrt(R[0, 0]), math.sqrt(R[1, 1]), R[0, 1] / math.sqrt(R[0, 0] * R[1, 1]),
             *Ecell["noise_desc"]["cm"]))
    print("  棋盤交叉驗證誤報率：%d / %d = %.2f%%（設計值 0.1%%；高於設計值代表地表變化非高斯、有空間相關）"
          % (fa_n, fa_d, 100 * fa_n / max(fa_d, 1)))
    res["cells"] = {"R_noise": R.round(5).tolist(), "n_noise_cells": n_keep, "min_domain_frac": MIN_DOMAIN_FRAC,
                    "cv_false_alarm": [fa_n, fa_d], "common_mode_db": {k: v["cm"].round(3).tolist() for k, v in Ecell.items()}}
    print("\n【Q2 續：網格整數判定（同一個 R、同一道電路邏輯）】")
    t_scene = {k: datetime.fromisoformat(v.replace("Z", "+00:00")) for k, v in facts["s1_scenes_utc"].items()}
    cell_rows = []
    for key in ("noise_desc", "post_asc", "post_desc"):
        E = Ecell[key]
        idx = np.where(E["use"])[0]
        out = []
        for i in idx:
            g, d2 = gate(list(E["e"][i]), R.tolist())
            out.append((i, g, d2))
        npass = sum(1 for _, g, _ in out if g is not None and g.decide())
        dark = sum(1 for i, g, _ in out if g is not None and g.decide() and E["e"][i][0] < 0)
        res["cells"][key] = {"cells_used": len(out), "pass": npass, "pass_darkening": dark,
                             "pass_rate": round(npass / max(len(out), 1), 4)}
        print("  %-12s 可用網格 %4d；判定「顯著變化」%3d 格（%.2f%%），其中變暗 %d 格"
              % (key, len(out), npass, 100 * npass / max(len(out), 1), dark))
        if key == "post_asc":
            f08_frac = np.bincount(inv[f08], minlength=len(uniq)) / np.maximum(np.bincount(inv[ok08], minlength=len(uniq)), 1)
            for i, g, d2 in out:
                cell_rows.append({"cell_id": cid[i], "lat": (rows[i] + 0.5) / 100, "lon": (cols[i] + 0.5) / 100,
                                  "n_px": int(E["n"][i]), "e_db": [round(float(x), 4) for x in E["e"][i]],
                                  "d2": None if d2 is None else round(d2, 3), "pass": bool(g is not None and g.decide()),
                                  "dark_frac": round(float(f08_frac[i]), 4)})
    res["cells"]["post_asc_cells"] = cell_rows
    for k in ("post_asc", "post_desc"):
        res["cells"][k]["ratio_to_noise"] = round(res["cells"][k]["pass_rate"] / res["cells"]["noise_desc"]["pass_rate"], 2) \
            if res["cells"]["noise_desc"]["pass_rate"] > 0 else None

    # 零知識批次（升軌 07-08，真實資料）
    epoch = int(t_scene["s1_20250708_asc"].timestamp() // 3600)
    ranked = sorted([r for r in cell_rows if r["d2"] is not None], key=lambda r: -r["d2"])
    pick = [r for r in ranked if r["pass"]][: ZK_N // 2]
    rest = [r for r in ranked if not r["pass"]]
    pick += rest[:: max(1, len(rest) // (ZK_N - len(pick)))][: ZK_N - len(pick)] if rest else []
    batch = []
    for r in pick:
        gi, d2 = gate(r["e_db"], R.tolist())
        salt = int(hashlib.sha256(("danas-s1-%s" % r["cell_id"]).encode()).hexdigest(), 16) % (1 << 120) + 17
        batch.append({"id": "danas|asc0708|%s" % r["cell_id"], "expected_int_decision": gi.decide(), "float_d2": d2,
                      "input": gi.circuit_json(salt=salt, cell_key=fqs.cell_key(r["cell_id"]), epoch=epoch,
                                               policy="change_evidence")})
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "danas_sar_zk_batch.json"), "w", encoding="utf-8") as f:
        json.dump(batch, f, ensure_ascii=False)

    # Q3 多源比對：每個來源標明觀測型態與涵蓋範圍，不預設真值
    hrs = (t_scene["s1_20250708_asc"] - datetime(2025, 7, 7, 13, 0, tzinfo=timezone.utc)).total_seconds() / 3600
    pa, pd_, pr = res["pairs"]["post_asc"], res["pairs"]["post_desc"], res["pairs"]["recov_asc"]

    def x(v):
        return "—（雜訊對為 0）" if v is None else "%s 倍" % v
    ca, cd = res["cells"]["post_asc"], res["cells"]["post_desc"]
    print("\n【Q3 多源比對（各來源觀測的東西不同，不預設任何一方為真值）】")
    print("  %-26s %-22s %s" % ("來源", "觀測型態", "這次看到什麼"))
    print("  %-26s %-22s 變暗成水 %.2f km²（雜訊對的 %s）；其中到 07-20 仍為水 %.2f km²、已恢復 %.2f km²"
          % ("SAR 升軌 07-08（+42 h）", "面積式、物理量測", pa["dark_km2"], x(pa["ratio_to_noise"]),
             res["asc_temporal"]["persistent_km2"], res["asc_temporal"]["transient_km2"]))
    print("  %-26s %-22s 網格顯著變化 %d / %d（雜訊對的 %s），其中變暗 %d、變亮 %d"
          % ("", "", ca["pass"], ca["cells_used"], x(ca["ratio_to_noise"]), ca["pass_darkening"], ca["pass"] - ca["pass_darkening"]))
    print("  %-26s %-22s 變暗成水 %.2f km²（雜訊對的 %s）；網格顯著變化 %d / %d（雜訊對的 %s）"
          % ("SAR 降軌 07-10（+3.5 天）", "面積式；含 0709 豪雨", pd_["dark_km2"], x(pd_["ratio_to_noise"]),
             cd["pass"], cd["cells_used"], x(cd["ratio_to_noise"])))
    print("  %-26s %-22s 變暗成水 %.2f km²（雜訊對的 %s）→ 07-20 的季節性變暗（稻作／魚塭）是否大於 07-08，用來判斷 07-08 有多少屬季節性"
          % ("SAR 升軌 07-20（+13.8 天）", "面積式；季節對照", pr["dark_km2"], x(pr["ratio_to_noise"])))
    print("  %-26s %-22s 累計 210 件，7/7 21:00 已全數退水（SAR 過境前 %.0f 小時）；多為道路、社區，深 10–40 cm [R09, EY]"
          % ("官方淹水通報", "人工通報點位與件數", hrs))
    print("  %-26s %-22s 本區雨量非前 10 名（前 10 在屏東、臺東）[R09]；農漁損嘉義縣 6.04 億居首 [EY]" % ("官方雨量、農損", "測站點值；申報金額", ))
    print("  解讀：兩類來源量的不是同一件事——通報「已退水」指通報點位，不涵蓋農地、魚塭的面積式積水；"
          "\n        SAR 的變化需與季節對照（2024 同期）及光學影像交叉驗證後才能歸因。")
    res["official"] = {"hours_between_report_and_pass": round(hrs, 1), "facts": "cases/danas/hazard_facts.json",
                       "note": "官方通報與 SAR 為不同觀測型態的來源，並列比對，不作為彼此的真值"}
    res["zk_batch"] = {"file": "out/cases/danas_sar_zk_batch.json", "n": len(batch),
                       "expected_pass": sum(1 for b in batch if b["expected_int_decision"]), "epoch_hour": epoch}
    with open(os.path.join(OUT, "danas_sar_change.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("\n輸出：out/cases/danas_sar_change.json；零知識批次 %d 筆（預期通過 %d）→ out/cases/danas_sar_zk_batch.json"
          % (len(batch), res["zk_batch"]["expected_pass"]))
    save_figdata(S, wc, dom, flood, transient, persist, clf, T_d, dn, okn, bounds)
    make_figure(S, wc, dom, flood, transient, persist, clf, T_d, dn, okn, res, bounds)


def save_figdata(S, wc, dom, flood, transient, persist, clf, T_d, dn, okn, bounds, step=2):
    """構想書期刊級圖（proposal/figures）所需的中間資料：降採樣影像、遮罩、直方圖樣本。"""
    rng = np.random.default_rng(20261020)
    sub = lambda a: a[::step, ::step]  # noqa: E731
    pre, post = S["s1_20250626_asc"], S["s1_20250708_asc"]
    da = post["vv"] - pre["vv"]
    oka = dom & pre["valid"] & post["valid"] & np.isfinite(da)
    sc = score(pre, clf["asc"]); oks = pre["valid"] & np.isfinite(sc)
    pick = lambda m, n=200_000: np.flatnonzero(m.ravel())[rng.integers(0, max(int(m.sum()), 1), size=min(n, int(m.sum())))]  # noqa: E731
    out = {"bounds": np.array(bounds, dtype=float), "step": step, "T_d": T_d,
           "clf_c": clf["asc"]["c"], "clf_w": np.array(clf["asc"]["w"]), "clf_name": clf["asc"]["name"], "clf_err": clf["asc"]["err"],
           "wc": sub(wc).astype(np.uint8), "transient": sub(transient), "persist": sub(persist),
           "desc_dark": sub(flood["post_desc"][0]),
           "hist_noise": dn.ravel()[pick(okn)].astype(np.float32), "hist_post": da.ravel()[pick(oka)].astype(np.float32),
           "hist_water": sc.ravel()[pick(oks & (wc == 80))].astype(np.float32), "hist_land": sc.ravel()[pick(oks & dom)].astype(np.float32)}
    for name, s in S.items():
        out["vv_" + name] = sub(s["vv"]).astype(np.float16)
    np.savez_compressed(os.path.join(OUT, "danas_sar_figdata.npz"), **out)
    print("[圖資料] out/cases/danas_sar_figdata.npz（構想書期刊圖使用）")


def make_figure(S, wc, dom, flood, transient, persist, clf, T_d, dn, okn, res, bounds):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    ext = (bounds[0], bounds[2], bounds[1], bounds[3])
    aspect = 1.0 / math.cos(math.radians(0.5 * (bounds[1] + bounds[3])))

    def base(ax, name):
        g = np.clip((S[name]["vv"] + 25.0) / 25.0, 0, 1)
        ax.imshow(np.nan_to_num(g, nan=1.0), cmap="gray", extent=ext, aspect=aspect, vmin=0, vmax=1, interpolation="nearest")
        water = np.where(wc == 80, 1.0, np.nan)
        ax.imshow(water, cmap=ListedColormap(["#bcd7f0"]), extent=ext, aspect=aspect, alpha=0.55, interpolation="nearest")

    def overlay(ax, m, color):
        ax.imshow(np.where(m, 1.0, np.nan), cmap=ListedColormap([color]), extent=ext, aspect=aspect, interpolation="nearest")

    for lang, L in figlang.languages(plt):
        fig = plt.figure(figsize=(17, 10.5))
        fig.patch.set_facecolor(SURF)
        gs = fig.add_gridspec(2, 4, width_ratios=[1, 1, 1, 1.45])
        ax1 = fig.add_subplot(gs[:, 0]); ax2 = fig.add_subplot(gs[:, 1]); ax3 = fig.add_subplot(gs[:, 2])
        ax4 = fig.add_subplot(gs[0, 3]); ax5 = fig.add_subplot(gs[1, 3])
        base(ax1, "s1_20250708_asc")
        overlay(ax1, transient, "#e34948"); overlay(ax1, persist, "#eb6834")
        p = res["pairs"]["post_asc"]
        ax1.set_title(L("升軌 07-08（登陸後 42 h）\n變暗成水 %.2f km²（雜訊的 %s 倍）" % (p["dark_km2"], p["ratio_to_noise"]),
                        "Asc 07-08 (+42 h)\ndark-to-water %.2f km² (%sx noise)" % (p["dark_km2"], p["ratio_to_noise"])),
                      color=INK, fontsize=10.5, loc="left")
        base(ax2, "s1_20250710_desc")
        overlay(ax2, flood["post_desc"][0], "#7f56d9")
        p = res["pairs"]["post_desc"]
        ax2.set_title(L("降軌 07-10（+3.5 天，含 0709 豪雨）\n變暗成水 %.2f km²（雜訊的 %s 倍）" % (p["dark_km2"], p["ratio_to_noise"]),
                        "Desc 07-10 (+3.5 d, incl. 0709 rain)\ndark-to-water %.2f km² (%sx noise)" % (p["dark_km2"], p["ratio_to_noise"])),
                      color=INK, fontsize=10.5, loc="left")
        base(ax3, "s1_20250708_asc")
        cells = res["cells"]["post_asc_cells"]
        for c in cells:
            if c["pass"]:
                col = "#e34948" if c["e_db"][0] < 0 else "#2a78d6"
                ax3.add_patch(plt.Rectangle((c["lon"] - 0.005, c["lat"] - 0.005), 0.01, 0.01, fc=col, ec="none", alpha=0.8))
            else:
                ax3.add_patch(plt.Rectangle((c["lon"] - 0.005, c["lat"] - 0.005), 0.01, 0.01, fc="none", ec="#9a9893", lw=0.3))
        cr = res["cells"]["post_asc"]
        nz = res["cells"]["noise_desc"]
        ax3.set_title(L("網格整數判定（升軌 07-08）\n顯著變化 %d / %d 格；雜訊對 %d / %d 格" % (cr["pass"], cr["cells_used"], nz["pass"], nz["cells_used"]),
                        "Cell integer gate (asc 07-08)\nsignificant %d / %d; noise pair %d / %d" % (cr["pass"], cr["cells_used"], nz["pass"], nz["cells_used"])),
                      color=INK, fontsize=10.5, loc="left")
        for ax in (ax1, ax2, ax3):
            ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
            ax.tick_params(colors=INK2, labelsize=7.5)
            ax.plot(120.17, 23.38, marker="*", ms=12, color="#f2c94c", mec=INK, mew=0.6)
        ax1.text(120.175, 23.385, L("登陸點 布袋", "landfall Budai"), fontsize=8, color=INK,
                 bbox=dict(fc=SURF, ec="none", alpha=0.8, pad=1))
        handles = [plt.Rectangle((0, 0), 1, 1, fc=c) for c in ("#bcd7f0", "#e34948", "#eb6834", "#7f56d9", "#2a78d6")]
        labels = [L("常態水體（WorldCover）", "permanent water"), L("變暗成水：07-20 已恢復", "dark→water, recovered by 07-20"),
                  L("變暗成水：07-20 仍為水", "dark→water, still water 07-20"), L("降軌變暗成水", "desc dark→water"),
                  L("網格顯著變亮", "cell significant brightening")]
        fig.legend(handles, labels, loc="lower left", ncol=5, frameon=False, fontsize=8.5, bbox_to_anchor=(0.01, 0.0))
        sc0 = S["s1_20250626_asc"]; ca_ = clf["asc"]
        v = score(sc0, ca_); ok = sc0["valid"] & np.isfinite(v)
        bins = np.arange(-40, 2, 0.25)
        ax4.hist(v[ok & (wc == 80)], bins=bins, density=True, color="#2a78d6", alpha=0.55, label=L("常態水體", "permanent water"))
        ax4.hist(v[ok & dom], bins=bins, density=True, color="#9a9893", alpha=0.55, label=L("分析地表", "analysis land"))
        ax4.axvline(ca_["c"], color=INK, lw=1, ls="--")
        ax4.text(ca_["c"] + 0.3, ax4.get_ylim()[1] * 0.85, "%.1f dB" % ca_["c"], color=INK, fontsize=9)
        ax4.set_title(L("水體分類器（升軌 06-26）：%s，錯誤率 %.1f%%" % (ca_["name"], 100 * ca_["err"]),
                        "Water classifier (asc 06-26): %s, error %.1f%%" % (ca_["name"], 100 * ca_["err"])),
                      color=INK, fontsize=10.5, loc="left")
        ax4.set_xlabel("%.2f·VV + %.2f·VH (dB)" % tuple(ca_["w"]), color=INK2); ax4.legend(frameon=False, fontsize=8.5)
        bins = np.arange(-8, 8, 0.1)
        ax5.hist(dn[okn], bins=bins, density=True, color="#9a9893", alpha=0.6, label=L("雜訊對 07-04 − 06-28（降軌）", "noise pair 07-04 − 06-28 (desc)"))
        da = S["s1_20250708_asc"]["vv"] - S["s1_20250626_asc"]["vv"]
        oka = dom & S["s1_20250708_asc"]["valid"] & S["s1_20250626_asc"]["valid"] & np.isfinite(da)
        ax5.hist(da[oka], bins=bins, density=True, histtype="step", color="#e34948", lw=1.6, label=L("升軌 07-08 − 06-26", "asc 07-08 − 06-26"))
        ax5.axvline(T_d, color=INK, lw=1, ls="--")
        ax5.text(T_d - 0.2, ax5.get_ylim()[1] * 0.85, "T_d = %.2f dB" % T_d, color=INK, fontsize=9, ha="right")
        ax5.set_title(L("變化門檻（雜訊對第 1 百分位）", "Change threshold (1st pct of noise pair)"), color=INK, fontsize=10.5, loc="left")
        ax5.set_xlabel("ΔVV (dB)", color=INK2); ax5.legend(frameon=False, fontsize=8.5)
        for a in (ax4, ax5):
            a.set_facecolor(SURF); a.grid(color=GRID, lw=0.6); a.set_axisbelow(True)
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            a.tick_params(colors=INK2, labelsize=8)
        fig.suptitle(L("S13 丹娜絲真實 Sentinel-1：雜訊校準（颱風前雙景）與變化證據（升軌 +42 h、降軌 +3.5 天）",
                       "S13 Danas real Sentinel-1: noise calibration (pre/pre pair) and change evidence (asc +42 h, desc +3.5 d)"),
                     color=INK, fontsize=12, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0.04, 1, 0.95))
        dst = figlang.path(OUT, "danas_sar_change", lang)
        fig.savefig(dst, dpi=130, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))


if __name__ == "__main__":
    main()
