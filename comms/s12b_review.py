#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
s12b_review.py — 2026-10-23 依指導教授審查意見補做的兩組實驗（與 S12 同一個世界、同一組 CRN 亂數）

R1 切換策略的比較基準（審查意見六）
   加入「當下量測的反應式」（reactive_now）作為較強基準；比較時間步長 10／20／30 分鐘與切換耗時 30／60／120 秒；
   除無預警中斷次數外，另報總斷線時間、切換次數與連線時間比例。
   粗時間步長：一條鏈路在粗步內「全程可用」才算可用（保守彙整）。

R2 位置證明的三種情境（審查意見四）
   位置證據分級：
     公尺級 UAV-ISAC（S6 實測：誠實通過 99.88%、1 km 偽造被抓 100%）——只在 UAV 已巡檢的網格、巡檢時刻之後
     公里級 網路端量測（3GPP Rel-18 NTN 網路驗證終端位置；精度 σ 為假設：300／1,000／3,000 m）
     無外部證據
   最低緊急服務：手機直連波束保留 r_floor（假設 10%）給「沒有外部位置證據」的請求，等權分享；
     保留額度沒用完時回給優先層，優先層分完後剩下的再全部回給這一層。
     外部證據與自報位置矛盾（未通過）者不進此層；撥打 112 等緊急電話由電信網路另行保障，不受本平台調度影響。
   情境：
     storm   強風期（登陸前後 0–24 h），沒有 UAV，只有網路端公里級
     post    風後（24–72 h），UAV 已巡檢的網格用公尺級，其餘仍是公里級
     none    外部位置證據不足（全程只有最低緊急服務層）
     timeline 整場颱風（storm → post 依時間銜接）——取代原表 3-18「全程公尺級」的 16.3%
     ideal   原 S12 假設：全程、全區公尺級（對照用）
   指標：手機直連容量被冒用占比、合法用戶誤拒率、受災用戶服務比例、取得位置證明的等待時間

輸出：out/comms/s12b_review.json
執行：python3 comms/s12b_review.py
"""
import json
import os
import sys

import numpy as np


# 自由度 2 的卡方分布有封閉解，不需要 scipy（實驗室電腦未安裝 scipy）
def chi2_2_ppf(q):
    return -2.0 * np.log(1.0 - q)


def chi2_2_cdf(x):
    return 1.0 - np.exp(-x / 2.0)


def ncx2_2_sf(x, lam, n=20001):
    """非中心卡方（自由度 2）存活函數 P(|Z+μ|² > x)，|μ|² = lam；以 Rice 分布密度在對數域數值積分。"""
    a, b = np.sqrt(lam), np.sqrt(x)
    hi = max(a, b) + 40.0
    r = np.linspace(b, hi, n)
    z = r * a
    log_i0 = np.where(z < 500, np.log(np.i0(np.minimum(z, 500))), z - 0.5 * np.log(2 * np.pi * np.maximum(z, 1e-300))
                      + np.log1p(1 / (8 * np.maximum(z, 1)) + 9 / (128 * np.maximum(z, 1) ** 2)))
    f = np.exp(np.log(np.maximum(r, 1e-300)) - (r * r + lam) / 2.0 + log_i0)
    return float(min(1.0, np.trapezoid(f, r) if hasattr(np, "trapezoid") else np.trapz(f, r)))


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import c3c4 as cc  # noqa: E402
import s12_experiments as s12  # noqa: E402

P = s12.P
TAU = chi2_2_ppf(0.999)                       # 與電路相同的判定門檻 χ²₂(0.999) ≈ 13.82
UAV_START_STEP = int(24 * 60 / 10)
R_FLOOR = 0.10                                 # 假設：最低緊急服務保留的波束時間比例
SIGMAS = (300.0, 1000.0, 3000.0)               # 假設：網路端定位標準差（每軸，公尺）
SPOOF_D = (1000.0, 10000.0)                    # 偽造者實際所在位置與宣稱網格的距離：1 km（鄰近，最難抓）／10 km（遠端）


def net_rates(sigma, d):
    """網路端公里級：誠實通過率與偽造被抓率（d² = 偏移² / σ²，二維非中心卡方）。"""
    return float(chi2_2_cdf(TAU)), ncx2_2_sf(TAU, (d / sigma) ** 2)


# ======================================================================== R1 切換策略
def switching_inputs(W):
    need = s12.needy(W)
    T, G = W["T"], W["G"]
    gc = W["g_cell"]
    ever = np.zeros(W["C"], dtype=bool); ever[gc[(~W["home_up"]).any(axis=0)]] = True
    present = np.repeat(ever[None, :], T, axis=0)
    a = np.zeros((T, G, 4), dtype=bool)
    a[:, :, cc.HOME] = W["home_up"]
    a[:, :, cc.ROAM] = W["auth"] & W["other_up"]
    a[:, :, cc.TERM] = present[:, gc] & (W["ku"][:, gc] > 0)
    a[:, :, cc.D2D] = W["d2d"][:, gc] > 0
    kp = s12.ku_forecast(W, P["qpe_sigma"])
    pred = a.copy()
    pred[:, :, cc.HOME] = np.vstack([a[:1, :, cc.HOME], a[:-1, :, cc.HOME]])
    pred[:, :, cc.ROAM] = np.vstack([a[:1, :, cc.ROAM], a[:-1, :, cc.ROAM]])
    pred[:, :, cc.TERM] = present[:, gc] & kp[:, gc]
    return need, a, pred


def coarsen(x, m, how):
    if m == 1:
        return x
    T = (x.shape[0] // m) * m
    y = x[:T].reshape((T // m, m) + x.shape[1:])
    return y.all(axis=1) if how == "all" else y.any(axis=1)


def run_r1(W):
    need0, a0, pred0 = switching_inputs(W)
    users = W["users"][None, :]
    rows = []
    for m in (1, 2, 3):
        a = coarsen(a0, m, "all"); pred = coarsen(pred0, m, "all"); need = coarsen(need0, m, "any")
        lag = np.empty_like(a); lag[0] = a[0]; lag[1:] = a[:-1]
        step_s = 600.0 * m
        need_uh = float((users * need).sum() * step_s / 3600.0)
        for tf in (30.0, 60.0, 120.0):
            for strat, info in (("greedy", lag), ("hysteresis", lag), ("reactive_now", a), ("predictive", pred)):
                sw = cc.run_switching(a, info, strat, h_up=P["h_up"], t_fail_s=tf, step_s=step_s, pp_win=P["pp_win"])
                lost = sw["lost_s"] * need
                rows.append({
                    "step_min": 10 * m, "t_fail_s": tf, "strategy": strat,
                    "forced_per_needy_uh": float((users * (sw["forced"] & need)).sum()) / need_uh,
                    "switch_per_needy_uh": float((users * (sw["switch"] & need)).sum()) / need_uh,
                    "outage_min_per_needy_uh": float((users * lost).sum() / 60.0) / need_uh,
                    "connected_frac": 1.0 - float((users * lost).sum()) / float((users * need).sum() * step_s),
                })
    return rows


# ======================================================================== R2 位置證明三情境
def uav_steps(W):
    world = s12.load("out/scenario/world.json")
    obs = s12.load("out/scenario/observations.json")
    cidx = {c["cell_id"]: i for i, c in enumerate(W["cells"])}
    st = np.full(W["C"], np.inf)
    for o in obs:
        if o["modality"] == "uav_isac":
            k = int((o["t_s"] - world["t_epoch0"]) // 600)
            c = cidx[o["cell_id"]]
            st[c] = min(st[c], k)
    return st


def run_r2(W, regime, sigma=1000.0, spoof_d=1000.0, r_floor=R_FLOOR):
    p = dict(P)
    T, G, C = W["T"], W["G"], W["C"]
    gc = W["g_cell"]
    need = s12.needy(W)
    present = s12.truck_schedule(W, "verified", p, need)
    a = np.zeros((T, G, 4), dtype=bool)
    a[:, :, cc.HOME] = W["home_up"]; a[:, :, cc.ROAM] = W["auth"] & W["other_up"]
    a[:, :, cc.TERM] = present[:, gc] & (W["ku"][:, gc] > 0); a[:, :, cc.D2D] = W["d2d"][:, gc] > 0
    info = np.empty_like(a); info[0] = a[0]; info[1:] = a[:-1]
    info[:, :, cc.D2D] = a[:, :, cc.D2D]
    info[:, :, cc.TERM] = present[:, gc] & s12.ku_forecast(W, p["qpe_sigma"])[:, gc]
    sw = cc.run_switching(a, info, "predictive", h_up=p["h_up"], t_fail_s=p["t_fail_s"], pp_win=p["pp_win"])
    link = sw["link"]

    hp_u, sc_u = W["lp"]["honest_pass"], W["lp"]["spoof_catch"]
    hp_n, sc_n = net_rates(sigma, spoof_d)
    ust = uav_steps(W)
    rate = p["emerg_kbps"] / 1000.0 * p["active"]
    dem = W["users"] * rate
    fake = W["claim"] & W["home_up"]
    cap_frac = np.ones((T, G))
    acc = {per: {"gen": 0.0, "imp": 0.0, "gen_dem": 0.0, "gen_rej": 0.0, "gen_floor": 0.0} for per in ("storm", "post", "all")}
    onset = np.full(G, np.inf); ver_any = np.full(G, np.inf); ver_m = np.full(G, np.inf)

    def evidence(cell_idx, k):
        """回傳 (有外部證據的比例, 誠實通過率, 偽造被抓率, 公尺級旗標) — 依情境與該格是否已被 UAV 巡檢。"""
        uav = (ust[cell_idx] <= k)
        if regime == "ideal":
            return np.ones_like(uav, float), np.full(uav.shape, hp_u), np.full(uav.shape, sc_u), np.ones_like(uav)
        if regime == "none":
            return np.zeros_like(uav, float), np.ones(uav.shape), np.zeros(uav.shape), np.zeros_like(uav)
        if regime == "timeline_fullUAV":           # 若風後 UAV 或固定式 ISAC 雷達能涵蓋所有網格（改善方向，作對照）
            post = np.full(uav.shape, k >= UAV_START_STEP)
            return (np.ones_like(uav, float), np.where(post, hp_u, hp_n), np.where(post, sc_u, sc_n), post)
        if regime == "storm_only":                 # 全程只有網路端（強風期條件延伸到整場，作對照）
            return np.ones_like(uav, float), np.full(uav.shape, hp_n), np.full(uav.shape, sc_n), np.zeros_like(uav)
        # timeline：已巡檢的網格用 UAV 公尺級，其餘網路端公里級
        return (np.ones_like(uav, float), np.where(uav, hp_u, hp_n), np.where(uav, sc_u, sc_n), uav)

    for k in range(T):
        on_term = link[k] == cc.TERM
        fake_term = fake[k] & present[k, gc]
        load = np.zeros(C); np.add.at(load, gc[on_term], dem[on_term]); np.add.at(load, gc[fake_term], dem[fake_term])
        capk = np.minimum(W["ku"][k], p["truck_cap_mbps"])
        with np.errstate(divide="ignore", invalid="ignore"):
            f_cell = np.where(load > 0, np.minimum(1.0, capk / load), 1.0)
        cap_frac[k, on_term] = f_cell[gc[on_term]]

        sev = W["sev"][k]
        w_dec = np.where(sev > 0, sev, p["best_effort_w"])
        on_d = (link[k] == cc.D2D)
        fk = fake[k] & ~present[k, gc] & (W["d2d"][k, gc] > 0)
        red = W["red_cells"][k]
        spoof_dem = p["spoof_frac"] * (W["users"][W["home_up"][k]] * rate).sum() if len(red) else 0.0
        med = float(np.median(W["d2d"][k][W["d2d"][k] > 0])) if (W["d2d"][k] > 0).any() else 0.0

        e_g, hp_g, _, m_g = evidence(gc[on_d], k)
        e_f, hp_f, _, _ = evidence(gc[fk], k)
        if len(red):
            e_s, _, sc_s, _ = evidence(red, k)
            e_s, sc_s = float(e_s.mean()), float(sc_s.mean())
        else:
            e_s, sc_s = 0.0, 0.0
        dg, df = dem[on_d], dem[fk]
        rg, rf = W["d2d"][k, gc[on_d]], W["d2d"][k, gc[fk]]
        # 最低緊急服務層：給「沒有外部位置證據」的請求（證據與自報位置矛盾者＝未通過，不進此層；112 緊急電話另由電信網路保障）
        #   先保留 r_floor；優先層分完後若還有剩，再全部回給最低緊急服務層
        fl_d = np.concatenate([dg * (1 - e_g), df * (1 - e_f), [spoof_dem * (1 - e_s)]])
        fl_r = np.concatenate([rg, rf, [med]])
        x_fl = cc.waterfill(fl_d, fl_r, np.ones_like(fl_d), capacity=r_floor)
        tm = lambda x: float(np.where(fl_r > 0, x / np.where(fl_r > 0, fl_r, 1), 0.0).sum())  # noqa: E731
        used_fl = tm(x_fl)
        # 優先層：通過位置證明者依 DEC 權重；逃過檢查的偽造者以紅燈權重 3 參與
        pr_d = np.concatenate([dg * e_g * hp_g, df * e_f * hp_f, [spoof_dem * e_s * (1 - sc_s)]])
        pr_w = np.concatenate([w_dec[on_d], w_dec[fk], [3.0]])
        x_pr = cc.waterfill(pr_d, fl_r, pr_w, capacity=max(1.0 - used_fl, 0.0))
        left = 1.0 - used_fl - tm(x_pr)
        if left > 1e-9:
            x_fl = x_fl + cc.waterfill(np.maximum(fl_d - x_fl, 0.0), fl_r, np.ones_like(fl_d), capacity=left)
        n_g, n_f = int(on_d.sum()), int(fk.sum())
        xg = x_pr[:n_g] + x_fl[:n_g]
        ximp = float(x_pr[n_g:].sum() + x_fl[n_g:].sum())
        with np.errstate(divide="ignore", invalid="ignore"):
            cap_frac[k, on_d] = np.where(dg > 0, xg / dg, 1.0)
        for per in ("all", "storm" if k < UAV_START_STEP else "post"):
            A = acc[per]
            A["gen"] += float(xg.sum()); A["imp"] += ximp
            A["gen_dem"] += float(dg.sum()); A["gen_rej"] += float((dg * e_g * (1 - hp_g)).sum())
            A["gen_floor"] += float((dg * (1 - e_g)).sum())
        # 等待時間（只看真正需要衛星、且在手機直連上的用戶群）
        idx = np.where(on_d & need[k])[0]
        newly = idx[np.isinf(onset[idx])]; onset[newly] = k
        has = idx[(e_g[np.isin(np.where(on_d)[0], idx)] > 0)] if len(idx) else idx
        ver_any[has[np.isinf(ver_any[has])]] = k
        if regime in ("timeline", "ideal", "timeline_fullUAV"):
            mm = idx[(m_g[np.isin(np.where(on_d)[0], idx)] > 0)] if len(idx) else idx
            ver_m[mm[np.isinf(ver_m[mm])]] = k

    served = (1.0 - sw["lost_s"] / 600.0) * np.where(link == cc.NONE, 0.0, cap_frac)
    out_mask = ~W["home_up"]
    u = W["users"][None, :]
    t_idx = np.arange(T)[:, None]
    res = {"regime": regime, "sigma_m": sigma, "spoof_offset_m": spoof_d, "r_floor": r_floor,
           "net_honest_pass": hp_n, "net_spoof_catch": sc_n}
    for per, sel in (("all", np.ones((T, 1), bool)), ("storm", t_idx < UAV_START_STEP), ("post", t_idx >= UAV_START_STEP)):
        A = acc[per]
        m = out_mask & sel
        res[per] = {
            "d2d_impostor_share": A["imp"] / (A["gen"] + A["imp"]) if A["gen"] + A["imp"] > 0 else 0.0,
            "legit_false_reject": A["gen_rej"] / A["gen_dem"] if A["gen_dem"] > 0 else 0.0,
            "legit_no_evidence": A["gen_floor"] / A["gen_dem"] if A["gen_dem"] > 0 else 0.0,
            "served_frac_affected": float((u * m * served).sum()) / float((u * m).sum()),
        }
    w = W["users"]
    ok = np.isfinite(onset)
    def wait(v):
        got = ok & np.isfinite(v)
        return {"mean_min": float((np.maximum(v[got] - onset[got], 0) * 10 * w[got]).sum() / max(w[got].sum(), 1e-9)) if got.any() else None,
                "never_share": float(w[ok & ~np.isfinite(v)].sum() / max(w[ok].sum(), 1e-9))}
    res["wait_any_evidence"] = wait(ver_any)
    res["wait_meter_level"] = wait(ver_m) if regime in ("timeline", "ideal", "timeline_fullUAV") else None
    return res


def main():
    W = s12.build()
    print("[R1] 切換策略比較基準（每「需要衛星的用戶小時」）")
    r1 = run_r1(W)
    print("%-6s %-6s %-13s %10s %10s %12s %10s" % ("步長", "切換耗時", "策略", "無預警中斷", "切換次數", "斷線分鐘", "連線比例"))
    for r in r1:
        print("%-6d %-8.0f %-13s %10.3f %10.3f %12.3f %9.2f%%" % (r["step_min"], r["t_fail_s"], r["strategy"],
              r["forced_per_needy_uh"], r["switch_per_needy_uh"], r["outage_min_per_needy_uh"], 100 * r["connected_frac"]))

    print("\n[R2] 位置證明情境（σ＝網路端定位標準差；偽造者距宣稱網格 1 km）")
    r2 = []
    for regime in ("ideal", "timeline", "timeline_fullUAV", "storm_only", "none"):
        for sigma in (SIGMAS if regime in ("timeline", "storm_only") else (1000.0,)):
            for d in (SPOOF_D if regime in ("timeline", "storm_only", "timeline_fullUAV") else (1000.0,)):
                r = run_r2(W, regime, sigma, d)
                r2.append(r)
                print("%-10s σ=%5.0f d=%6.0f | 網路端 誠實通過 %.2f%% 抓到 %.1f%% | 冒用 全程 %5.1f%% 強風 %5.1f%% 風後 %5.1f%% | 誤拒 %.2f%% 無證據 %.1f%% | 服務 %5.1f%% 強風 %5.1f%% 風後 %5.1f%% | 等待 任一 %s 公尺級 %s" % (
                    regime, sigma, d, 100 * r["net_honest_pass"], 100 * r["net_spoof_catch"],
                    100 * r["all"]["d2d_impostor_share"], 100 * r["storm"]["d2d_impostor_share"], 100 * r["post"]["d2d_impostor_share"],
                    100 * r["all"]["legit_false_reject"], 100 * r["all"]["legit_no_evidence"],
                    100 * r["all"]["served_frac_affected"], 100 * r["storm"]["served_frac_affected"], 100 * r["post"]["served_frac_affected"],
                    r["wait_any_evidence"], r["wait_meter_level"]))
    os.makedirs(s12.OUT, exist_ok=True)
    with open(os.path.join(s12.OUT, "s12b_review.json"), "w", encoding="utf-8") as f:
        json.dump({"R1_switching": r1, "R2_location": r2, "params": {"r_floor": R_FLOOR, "sigmas_m": SIGMAS, "spoof_offsets_m": SPOOF_D,
                   "tau": TAU, "uav_start_h": 24}}, f, ensure_ascii=False, indent=1)
    print("輸出：out/comms/s12b_review.json")


if __name__ == "__main__":
    main()
