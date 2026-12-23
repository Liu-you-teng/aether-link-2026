#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
s12_experiments.py — S12：C3 智慧切換＋C4 資源調度，對照實驗 E1–E3（全部在同一個 S9 校準世界，CRN）
 
輸入（全部是前面步驟的輸出，本程式不重算物理）
  out/scenario/world.json、eval_only_truth.json   S9 世界與真相（真相只用來「評分」與「用戶自己知道手機沒訊號」）
  out/dec/dec_hourly.json                          S10 穹頂鏈每站每小時判定（0 正常 1 黃 2 紅 3 駁回）與電信自報
  out/comms/link_quality.json、visibility.json     S11c／S11b：每格每 10 分鐘 OneWeb Ku 與 D2D 速率；星座幾何
  out/exp/location_proof_metrics.json              S6：位置證明的誠實通過率與 1 km 偽造被抓率
 
用戶群（group）：每個「電信 × 網格」一群；人數 = 區域人口 × 網格人口權重 × 電信市占（該格有覆蓋的電信重新正規化）
鏈路（偏好順序）：本網 → 他網漫遊（須穹頂鏈黃燈以上）→ 低軌終端（OneWeb Ku 行動車，只服務所在網格）→ D2D（一個波束，全區共享）
 
E1 衛星必要性：L0 只有本網（丹娜絲實況：災害漫遊 72 h 內未開）／L1 ＋漫遊／L2 ＋D2D／L3 ＋行動車
E2 切換策略：貪婪／遲滯／預測式（TLE 幾何＋雨量即時估計）；終端預置於每個曾受災網格，以隔離切換邏輯
E3 調度策略：先到先得／依宣稱優先等級／依「經驗證」優先等級（穹頂鏈 DEC × 位置證明）；另做兩個消融
   冒用者兩類：(a) 電信謊報停機的網格（用戶其實有本網訊號，S10 的 C 電信 15 站）；(b) 位置偽造者（遠端宣稱身在重災格）
 
輸出：out/comms/s12_results.json、out/comms/s12_overview_{en,zh}.png
執行：python3 comms/s12_experiments.py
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
import c3c4 as cc  # noqa: E402
import figlang  # noqa: E402
import link_quality as lq  # noqa: E402
import scenario_hualien as S9  # noqa: E402
 
OUT = os.path.join(ROOT, "out", "comms")
SEED = 20261015
 
# ---------------------------------------------------------------- 參數（全部集中；標註來源或「假設」）
P = {
    "aoi_pop": 200_000,            # 假設：花蓮市＋吉安＋新城概略人口（戶政量級），按 S9 網格人口權重分配
    "carrier_share": {"A": 0.37, "B": 0.33, "C": 0.30},   # 假設：三家電信市占量級
    "active": 0.05,                # 假設：同時需要緊急通訊的用戶比例
    "emerg_kbps": 8.0,             # 假設：每位緊急用戶最低速率（簡訊／低碼率語音）
    "spoof_frac": 0.05,            # 假設：有本網服務的活躍用戶中，嘗試偽造位置搶衛星容量的比例
    "n_truck": 4,                  # 假設：花蓮區可調度 OneWeb 行動車數（丹娜絲：中華 22 輛 OneWeb 車服務 1,293 站停機的嘉南）
    "truck_ready_h": 24.0,         # 與 S9 UAV 起飛同：風速降到安全值後才出車
    "truck_epoch_h": 6.0,          # 每 6 小時重新決定行動車位置
    "truck_move_steps": 6,         # 換位置期間離線 1 小時
    "truck_cap_mbps": 100.0,       # 假設：單車對外服務上限（取 Ku 鏈路速率與此值較小者）
    "t_fail_s": 60.0,              # 假設：鏈路無預警中斷時，偵測＋重新接上的損失秒數
    "h_up": 2,                     # 遲滯：更好的鏈路須連續 2 步（20 分）可用才升級
    "pp_win": 3,                   # 乒乓視窗：30 分內切回原鏈路
    "qpe_sigma": 0.3,              # 假設：雷達定量降雨估計（QPE）的對數誤差；預測式以「上一步 QPE」當本步雨量
    "best_effort_w": 0.1,          # 經驗證政策：DEC 綠燈／駁回者降為盡力而為（不是封鎖）
}
SENS = {"t_fail_s": (30.0, 60.0, 120.0), "qpe_sigma": (0.0, 0.3, 0.6), "h_up": (1, 2, 3),
        "spoof_frac": (0.02, 0.05, 0.10), "n_truck": (2, 4, 8), "emerg_kbps": (4.0, 8.0, 16.0)}
POLICIES = ("fcfs", "claimed", "verified", "verified_noLP", "verified_noDEC")
STRATEGIES = ("greedy", "hysteresis", "predictive")
 
 
def load(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)
 
 
# ---------------------------------------------------------------- 世界
def build():
    world = load("out/scenario/world.json")
    truth_h = load("out/scenario/eval_only_truth.json")
    dec = load("out/dec/dec_hourly.json")
    lqj = load("out/comms/link_quality.json")
    vis = load("out/comms/visibility.json")
    lp = load("out/exp/location_proof_metrics.json")
 
    cells, sites = S9.build_world()
    assert [c["cell_id"] for c in cells] == [c["cell_id"] for c in world["cells"]], "S9 世界與 world.json 不一致"
    truth = S9.simulate_truth(cells, sites)
    out10 = S9.carrier_outage(truth, sites, cells)                 # 每 10 分鐘真實斷訊 [T, C]
    T = S9.NSTEP
    for car in S9.CARRIERS:                                         # 自我檢查：與 S9 存檔的逐小時真相一致
        for h, k in enumerate(range(0, T, 6)):
            assert np.where(out10[car][k])[0].tolist() == truth_h["carrier_outage_hourly"][car][h]
    C = len(cells)
    car_of = np.array([s["carrier"] for s in sites])
    cover = truth["cover"]
    has_cov = {X: np.array([any(car_of[i] == X for i in cover[c]) and cells[c]["land"] for c in range(C)])
               for X in S9.CARRIERS}
 
    # 鏈路速率（S11c）對應到 S9 網格索引
    cidx = {c["cell_id"]: i for i, c in enumerate(cells)}
    land_idx = np.array([cidx[c] for c in lqj["cells"]])
    assert lqj["n_steps"] == T
    ku = np.zeros((T, C)); d2d = np.zeros((T, C)); rain = np.zeros((T, C))
    ku[:, land_idx] = np.array(lqj["rate_mbps"]["oneweb_ku"])
    d2d[:, land_idx] = np.array(lqj["rate_mbps"]["d2d"])
    rain[:, land_idx] = np.array(lqj["rain_mmh"])
 
    # 用戶群
    pop = np.array([c["pop"] if c["land"] else 0.0 for c in cells])
    pop_w = pop / pop.sum()
    groups = []                                                     # (carrier, cell, users)
    for c in range(C):
        cars = [X for X in S9.CARRIERS if has_cov[X][c]]
        tot = sum(P["carrier_share"][X] for X in cars)
        for X in cars:
            groups.append((X, c, P["aoi_pop"] * pop_w[c] * P["carrier_share"][X] / tot))
    uncovered_pop = float(P["aoi_pop"] * pop_w[[c for c in range(C) if not any(has_cov[X][c] for X in S9.CARRIERS)]].sum())
    G = len(groups)
    g_car = np.array([g[0] for g in groups]); g_cell = np.array([g[1] for g in groups])
    users = np.array([g[2] for g in groups])
 
    home_up = np.stack([~out10[X][:, c] for X, c, _ in groups], axis=1)          # [T, G]
    other_up = np.zeros((T, G), dtype=bool)                                       # 他網在此格有訊號（漫遊的物理前提）
    for j, (X, c, _) in enumerate(groups):
        for Y in S9.CARRIERS:
            if Y != X and has_cov[Y][c]:
                other_up[:, j] |= ~out10[Y][:, c]
 
    # 穹頂鏈（S10）判定 → 每群每小時：授權漫遊、DEC 嚴重度；電信自報停機
    st = np.array(dec["site_state_hourly"]); rep = np.array(dec["reported_up_hourly"]).astype(bool)
    H = st.shape[0]
    auth_h = np.zeros((H, G), dtype=bool); sev_h = np.zeros((H, G)); claim_h = np.zeros((H, G), dtype=bool)
    for j, (X, c, _) in enumerate(groups):
        idx = [i for i in cover[c] if car_of[i] == X]
        s = st[:, idx]
        auth_h[:, j] = ((s == 1) | (s == 2)).any(axis=1)
        sev_h[:, j] = np.where((s == 2).any(axis=1), 3.0, np.where((s == 1).any(axis=1), 1.0, 0.0))
        claim_h[:, j] = ~rep[:, idx].any(axis=1)
    red_cells_h = [np.array(sorted({cidx[k] for k, v in dec["states"][h].items() if v == "CONFIRMED"}), dtype=int)
                   for h in range(H)]
    hour = np.arange(T) // (60 // S9.DT_MIN)
    ls_time = truth["ls_time"]
    t_h = np.arange(T) * S9.DT_MIN / 60.0
    landslide = np.array([[ls_time[c] <= t for c in g_cell] for t in t_h])         # [T, G] 用戶親眼可見的實體損毀
 
    lp_cfg = lp_get(lp)
    return {"T": T, "C": C, "G": G, "groups": groups, "g_car": g_car, "g_cell": g_cell, "users": users,
            "home_up": home_up, "other_up": other_up, "auth": auth_h[hour], "sev": sev_h[hour], "claim": claim_h[hour],
            "red_cells": [red_cells_h[h] for h in hour], "landslide": landslide, "ku": ku, "d2d": d2d, "rain": rain,
            "vis": vis, "lq_cells": lqj["cells"], "land_idx": land_idx, "cells": cells, "hour": hour,
            "lp": lp_cfg, "uncovered_pop": uncovered_pop, "dt_h": S9.DT_MIN / 60.0}
 
 
def lp_get(lp):
    """S6 實測：智慧型手機＋聚焦雷達。誠實者通過率 = 1 − 偽造 0 m 被抓率；遠端偽造（≥ 1 km）被抓率。"""
    by = {(r["config"], r["spoof_offset_m"]): r["detect_rate"] for r in lp["results"]}
    key = "smartphone+focused"
    return {"config": key, "honest_pass": 1.0 - by[(key, 0.0)], "spoof_catch": by[(key, 1000.0)]}
 
 
# ---------------------------------------------------------------- 預測式需要的 Ku 可用性預測
def ku_forecast(W, sigma, seed=SEED):
    """C1 幾何（TLE 可精確預測）＋上一步雷達 QPE（乘上對數常態誤差）作為本步雨量 → 以 C2 模型算 OneWeb Ku 是否可用。"""
    lat = np.array([W["cells"][i]["lat"] for i in W["land_idx"]]); lon = np.array([W["cells"][i]["lon"] for i in W["land_idx"]])
    r_true = W["rain"][:, W["land_idx"]]
    r_prev = np.vstack([r_true[:1], r_true[:-1]])
    eps = np.random.default_rng(seed).standard_normal(r_prev.shape)
    r_hat = r_prev * np.exp(sigma * eps - 0.5 * sigma ** 2)
    vis = W["vis"]["regions"][lq.REGION]["constellations"]
    _, res = lq.evaluate(vis, lat, lon, W["T"], S9.DT_MIN, lq.H_RAIN_KM, rain=r_hat)
    up = np.zeros((W["T"], W["C"]), dtype=bool)
    up[:, W["land_idx"]] = res["oneweb_ku"]["up"]
    return up
 
 
# ---------------------------------------------------------------- 請求與權重（C4）
def needy(W):
    """真正需要衛星的用戶群：本網斷且（無漫遊授權或他網也斷）。用戶自己知道手機沒訊號，屬可觀測。"""
    return ~W["home_up"] & ~(W["auth"] & W["other_up"])
 
 
def weights(W, policy, k, p=P):
    """回傳 (w_gen [G], pass_gen, w_fake [G], pass_fake, w_spoof, pass_spoof)：權重與通過位置證明的需求比例。"""
    sev = W["sev"][k]; lp = W["lp"]
    claimed_gen = np.where(W["landslide"][k], 3.0, 1.0)
    dec_w = np.where(sev > 0, sev, p["best_effort_w"])
    if policy == "fcfs":
        return np.ones(W["G"]), 1.0, np.ones(W["G"]), 1.0, 1.0, 1.0
    if policy == "claimed":
        return claimed_gen, 1.0, np.full(W["G"], 3.0), 1.0, 3.0, 1.0
    use_lp = policy != "verified_noLP"
    hp, sp = (lp["honest_pass"], 1.0 - lp["spoof_catch"]) if use_lp else (1.0, 1.0)
    if policy == "verified_noDEC":
        return claimed_gen, hp, np.full(W["G"], 3.0), hp, 3.0, sp
    return dec_w, hp, dec_w, hp, 3.0, sp                           # 偽造者宣稱紅燈格：DEC 嚴重度 3，靠位置證明擋
 
 
def truck_schedule(W, policy, p, need):
    """行動車位置 → present [T, C]（換位置的 1 小時不可用）。fake 群會吸引行動車（白跑一趟）。"""
    T, C, n = W["T"], W["C"], p["n_truck"]
    present = np.zeros((T, C), dtype=bool)
    if n <= 0:
        return present
    rate = p["emerg_kbps"] / 1000.0 * p["active"]
    fake = W["claim"] & W["home_up"]
    onset = np.full(C, np.inf)
    pos = np.full(n, -1); busy_until = np.zeros(n, dtype=int)
    epochs = {int(round(h * 60 / S9.DT_MIN)) for h in np.arange(p["truck_ready_h"], 72.0, p["truck_epoch_h"])}
    for k in range(T):
        req = need[k] | fake[k]
        newly = np.zeros(C, dtype=bool); newly[W["g_cell"][req]] = True
        onset = np.where(newly & np.isinf(onset), k, onset)
        if k in epochs:
            w_g, p_g, w_f, p_f, w_s, p_s = weights(W, policy, k, p)
            dem = W["users"] * rate
            score = np.zeros(C)
            np.add.at(score, W["g_cell"][need[k]], (w_g * p_g * dem)[need[k]])
            np.add.at(score, W["g_cell"][fake[k]], (w_f * p_f * dem)[fake[k]])
            red = W["red_cells"][k]
            if len(red) and policy == "claimed":            # 未驗證時，偽造者的宣稱也會把分數灌進紅燈格
                spoof_dem = p["spoof_frac"] * (W["users"][W["home_up"][k]] * rate).sum()
                score[red] += w_s * p_s * spoof_dem / len(red)
            mode = "keep" if policy == "fcfs" else "top"
            new, moved = cc.place_trucks(score, pos, n, mode, onset=onset)
            busy_until = np.where(moved, k + p["truck_move_steps"], busy_until)
            pos = new
        for i in range(n):
            if pos[i] >= 0 and k >= busy_until[i]:
                present[k, pos[i]] = True
    return present
 
 
# ---------------------------------------------------------------- 一次完整模擬
def simulate(W, strategy="predictive", policy="verified", layers=("home", "roam", "term", "d2d"),
             term_mode="trucks", ku_pred=None, params=None):
    p = dict(P); p.update(params or {})
    T, G = W["T"], W["G"]
    need = needy(W)
    if "term" not in layers:
        present = np.zeros((T, W["C"]), dtype=bool)
    elif term_mode == "everywhere":                                 # E2：預置於每個曾受災網格
        ever = np.zeros(W["C"], dtype=bool); ever[W["g_cell"][(~W["home_up"]).any(axis=0)]] = True
        present = np.repeat(ever[None, :], T, axis=0)
    else:
        present = truck_schedule(W, policy, p, need)
    gc = W["g_cell"]
    a = np.zeros((T, G, 4), dtype=bool)
    a[:, :, cc.HOME] = W["home_up"]
    if "roam" in layers:
        a[:, :, cc.ROAM] = W["auth"] & W["other_up"]
    if "term" in layers:
        a[:, :, cc.TERM] = present[:, gc] & (W["ku"][:, gc] > 0)
    if "d2d" in layers:
        a[:, :, cc.D2D] = W["d2d"][:, gc] > 0
    info = np.empty_like(a)
    info[0] = a[0]; info[1:] = a[:-1]                               # 反應式：上一步量測
    if strategy == "predictive":
        info[:, :, cc.D2D] = a[:, :, cc.D2D]                        # 衛星幾何由 TLE 精確預測（2 GHz 雨衰可忽略）
        if "term" in layers:
            kp = ku_pred if ku_pred is not None else ku_forecast(W, p["qpe_sigma"])
            info[:, :, cc.TERM] = present[:, gc] & kp[:, gc]
    sw = cc.run_switching(a, info, strategy, h_up=p["h_up"], t_fail_s=p["t_fail_s"], pp_win=p["pp_win"])
    link = sw["link"]
 
    rate = p["emerg_kbps"] / 1000.0 * p["active"]                   # 每位用戶的平均緊急需求（Mbps）
    dem = W["users"] * rate
    fake = W["claim"] & W["home_up"]                                 # 電信謊報停機的群（用戶其實有本網）
    cap_frac = np.ones((T, G))
    x_gen_tot = x_fake_tot = x_spoof_tot = 0.0
    truck_steps = truck_wasted = 0
    for k in range(T):
        # 低軌終端：所在網格的需求（含被引來的 fake 群）共享 min(Ku 速率, 單車上限)
        on_term = link[k] == cc.TERM
        fake_term = fake[k] & present[k, gc]
        load = np.zeros(W["C"]); np.add.at(load, gc[on_term], dem[on_term]); np.add.at(load, gc[fake_term], dem[fake_term])
        cap = np.minimum(W["ku"][k], p["truck_cap_mbps"])
        with np.errstate(divide="ignore", invalid="ignore"):
            f_cell = np.where(load > 0, np.minimum(1.0, cap / load), 1.0)
        cap_frac[k, on_term] = f_cell[gc[on_term]]
        cells_now = np.where(present[k])[0]
        truck_steps += len(cells_now)
        genuine_cells = set(gc[need[k]].tolist())                   # 行動車所在格沒有任何真正需要衛星的人 = 白跑
        truck_wasted += sum(1 for c in cells_now if c not in genuine_cells)
        if "d2d" not in layers:
            continue
        # D2D 波束：真實需求＋冒用（fake 群、位置偽造者）依政策權重分享
        w_g, p_g, w_f, p_f, w_s, p_s = weights(W, policy, k, p)
        on_d = link[k] == cc.D2D
        fk = fake[k] & ~present[k, gc] & (W["d2d"][k, gc] > 0)       # 謊報群：沒有行動車時改佔 D2D
        red = W["red_cells"][k]
        spoof_dem = p["spoof_frac"] * (W["users"][W["home_up"][k]] * rate).sum() if len(red) else 0.0
        med = float(np.median(W["d2d"][k][W["d2d"][k] > 0])) if (W["d2d"][k] > 0).any() else 0.0
        d_all = np.concatenate([dem[on_d] * p_g, dem[fk] * p_f, [spoof_dem * p_s]])
        r_all = np.concatenate([W["d2d"][k, gc[on_d]], W["d2d"][k, gc[fk]], [med]])
        w_all = np.concatenate([np.broadcast_to(w_g, G)[on_d], np.broadcast_to(w_f, G)[fk], [w_s]])
        x = cc.waterfill(d_all, r_all, w_all)
        n_d = on_d.sum()
        with np.errstate(divide="ignore", invalid="ignore"):
            cap_frac[k, on_d] = np.where(dem[on_d] > 0, x[:n_d] / dem[on_d], 1.0)
        x_gen_tot += x[:n_d].sum(); x_fake_tot += x[n_d:-1].sum(); x_spoof_tot += x[-1]
    served = (1.0 - sw["lost_s"] / 600.0) * np.where(link == cc.NONE, 0.0, cap_frac)
    return metrics(W, need, link, served, sw, x_gen_tot, (x_fake_tot, x_spoof_tot), truck_steps, truck_wasted)
 
 
def metrics(W, need, link, served, sw, x_gen, x_imp2, truck_steps, truck_wasted):
    x_imp = sum(x_imp2)
    dt = W["dt_h"]
    out_mask = ~W["home_up"]                                        # 真實受災（本網斷）
    u = W["users"][None, :]
    aff_uh = float((u * out_mask).sum() * dt)
    uns_uh = float((u * out_mask * (1.0 - served)).sum() * dt)
    need_uh = float((u * need).sum() * dt)
    by_link = {cc.LINK_NAMES[L]: round(float((u * out_mask * (link == L) * served).sum() * dt) / aff_uh, 4) for L in range(5)}
    ev = lambda m: float((u * (m & need)).sum()) / max(need_uh, 1e-9)  # noqa: E731  每「需要衛星的用戶小時」事件數
    per_g = (served * need).sum(axis=0) / np.maximum(need.sum(axis=0), 1)
    long_need = need.sum(axis=0) >= 6
    lost_fail = float((u * need * np.where(link == cc.NONE, 0.0, sw["lost_s"])).sum() / 60.0) / max(need_uh, 1e-9)
    return {
        "affected_user_h": round(aff_uh, 1), "unserved_user_h": round(uns_uh, 1),
        "served_frac_affected": round(1.0 - uns_uh / aff_uh, 4),
        "needy_user_h": round(need_uh, 1),
        "served_frac_needy": round(float((u * need * served).sum() * dt) / max(need_uh, 1e-9), 4),
        "served_by_link": by_link,
        "switch_per_needy_uh": round(ev(sw["switch"]), 4),
        "forced_per_needy_uh": round(ev(sw["forced"]), 4),
        "pingpong_frac": round(float((u * (sw["pingpong"] & need)).sum()) / max(float((u * (sw["switch"] & need)).sum()), 1e-9), 4),
        "lost_min_per_needy_uh": round(lost_fail, 3),
        "d2d_impostor_share": round(x_imp / (x_gen + x_imp), 4) if x_gen + x_imp > 0 else 0.0,
        "d2d_share_fake_carrier": round(x_imp2[0] / (x_gen + x_imp), 4) if x_gen + x_imp > 0 else 0.0,
        "d2d_share_spoofer": round(x_imp2[1] / (x_gen + x_imp), 4) if x_gen + x_imp > 0 else 0.0,
        "truck_wasted_frac": round(truck_wasted / truck_steps, 4) if truck_steps else 0.0,
        "jain_needy": round(cc.jain(per_g[long_need]), 4),
    }
 
 
# ---------------------------------------------------------------- 實驗
def main():
    W = build()
    need = needy(W)
    dt = W["dt_h"]
    out_mask = ~W["home_up"]
    isolated = out_mask & ~W["other_up"]
    u = W["users"][None, :]
    print("[S12] 用戶群 %d（電信×網格）；區域人口 %d（無任何覆蓋 %.0f 人不計）；位置證明（S6 %s）：誠實通過 %.2f%%、1 km 偽造被抓 %.2f%%"
          % (W["G"], P["aoi_pop"], W["uncovered_pop"], W["lp"]["config"], 100 * W["lp"]["honest_pass"], 100 * W["lp"]["spoof_catch"]))
    print("      受災（本網斷）%.0f 用戶小時；其中他網也斷（漫遊物理上不可能、只剩衛星）%.1f%%"
          % ((u * out_mask).sum() * dt, 100 * (u * isolated).sum() / (u * out_mask).sum()))
    kp = {s: ku_forecast(W, s) for s in SENS["qpe_sigma"]}
    R = {"params": P, "location_proof": W["lp"], "groups": W["G"],
         "affected_user_h": round(float((u * out_mask).sum() * dt), 1),
         "isolated_frac_of_affected": round(float((u * isolated).sum() / (u * out_mask).sum()), 4)}
 
    # E1
    layers = {"L0_home": ("home",), "L1_roam": ("home", "roam"), "L2_d2d": ("home", "roam", "d2d"),
              "L3_truck": ("home", "roam", "d2d", "term")}
    R["E1"] = {k: simulate(W, layers=v, ku_pred=kp[P["qpe_sigma"]]) for k, v in layers.items()}
    R["E1_sens_n_truck"] = {str(n): simulate(W, ku_pred=kp[P["qpe_sigma"]], params={"n_truck": n})["served_frac_affected"]
                            for n in SENS["n_truck"]}
    R["E1_sens_emerg_kbps"] = {str(v): simulate(W, ku_pred=kp[P["qpe_sigma"]], params={"emerg_kbps": v})["served_frac_affected"]
                               for v in SENS["emerg_kbps"]}
    # E2
    R["E2"] = {s: simulate(W, strategy=s, term_mode="everywhere", ku_pred=kp[P["qpe_sigma"]]) for s in STRATEGIES}
    R["E2_sens"] = {
        "t_fail_s": {str(v): {s: simulate(W, strategy=s, term_mode="everywhere", ku_pred=kp[P["qpe_sigma"]],
                                          params={"t_fail_s": v})["lost_min_per_needy_uh"] for s in STRATEGIES}
                     for v in SENS["t_fail_s"]},
        "qpe_sigma": {str(v): simulate(W, strategy="predictive", term_mode="everywhere", ku_pred=kp[v])["forced_per_needy_uh"]
                      for v in SENS["qpe_sigma"]},
        "h_up": {str(v): {m: simulate(W, strategy="hysteresis", term_mode="everywhere", params={"h_up": v})[m]
                          for m in ("switch_per_needy_uh", "pingpong_frac", "served_frac_needy")} for v in SENS["h_up"]},
    }
    # E3
    R["E3"] = {pol: simulate(W, policy=pol, ku_pred=kp[P["qpe_sigma"]]) for pol in POLICIES}
    R["E3_sens_spoof"] = {str(v): {pol: simulate(W, policy=pol, ku_pred=kp[P["qpe_sigma"]], params={"spoof_frac": v})["d2d_impostor_share"]
                                   for pol in ("fcfs", "claimed", "verified")} for v in SENS["spoof_frac"]}
    report(R)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "s12_results.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    print("輸出：out/comms/s12_results.json")
    make_figure(W, R, need, kp[P["qpe_sigma"]])
 
 
def pct(v):
    return "%6.2f%%" % (100 * v)
 
 
def report(R):
    print("\n【E1 衛星必要性】受災用戶小時的服務比例（策略：預測式；調度：經驗證）")
    names = {"L0_home": "L0 只有本網（丹娜絲實況）", "L1_roam": "L1 ＋穹頂鏈授權漫遊", "L2_d2d": "L2 ＋手機直連 D2D",
             "L3_truck": "L3 ＋OneWeb 行動車 %d 輛" % P["n_truck"]}
    for k, m in R["E1"].items():
        print("  %-30s 服務 %s   未服務 %10.0f 用戶小時" % (names[k], pct(m["served_frac_affected"]), m["unserved_user_h"]))
    print("  敏感度 行動車 %s 輛 → %s" % ("/".join(R["E1_sens_n_truck"]), " / ".join(pct(v) for v in R["E1_sens_n_truck"].values())))
    print("  敏感度 每人緊急速率 %s kbps → %s" % ("/".join(R["E1_sens_emerg_kbps"]),
                                           " / ".join(pct(v) for v in R["E1_sens_emerg_kbps"].values())))
    print("\n【E2 切換策略】（終端預置於每個曾受災網格；指標以「需要衛星的用戶小時」正規化）")
    print("  %-12s %10s %10s %10s %14s %10s" % ("策略", "切換/人時", "強制中斷/人時", "乒乓比例", "中斷損失 分/人時", "服務比例"))
    for s, m in R["E2"].items():
        print("  %-12s %10.3f %10.3f %10s %14.3f %10s" % (s, m["switch_per_needy_uh"], m["forced_per_needy_uh"],
                                                         pct(m["pingpong_frac"]), m["lost_min_per_needy_uh"], pct(m["served_frac_needy"])))
    print("  敏感度 中斷損失秒數 %s：" % "/".join(R["E2_sens"]["t_fail_s"]) + "；".join(
        "%s s → 貪婪 %.2f／遲滯 %.2f／預測 %.2f 分" % (v, d["greedy"], d["hysteresis"], d["predictive"]) for v, d in R["E2_sens"]["t_fail_s"].items()))
    print("  敏感度 QPE 誤差 σ %s → 預測式強制中斷/人時 %s" % ("/".join(R["E2_sens"]["qpe_sigma"]),
                                                    " / ".join("%.3f" % v for v in R["E2_sens"]["qpe_sigma"].values())))
    print("\n【E3 調度策略】（含冒用者：電信謊報 + 位置偽造 %.0f%%）" % (100 * P["spoof_frac"]))
    pn = {"fcfs": "先到先得", "claimed": "依宣稱優先", "verified": "依經驗證優先（穹頂鏈）",
          "verified_noLP": "  消融：拿掉位置證明", "verified_noDEC": "  消融：拿掉 DEC 判定"}
    print("  %-26s %14s %14s %12s %10s" % ("政策", "D2D 被冒用占比", "行動車白跑比例", "受災服務比例", "公平(Jain)"))
    for pol, m in R["E3"].items():
        print("  %-26s %14s %14s %12s %10.3f" % (pn[pol], pct(m["d2d_impostor_share"]), pct(m["truck_wasted_frac"]),
                                               pct(m["served_frac_affected"]), m["jain_needy"]))
    print("  敏感度 位置偽造比例 %s → D2D 被冒用占比：" % "/".join(R["E3_sens_spoof"]) + "；".join(
        "%s：先到先得 %s／宣稱 %s／驗證 %s" % (v, pct(d["fcfs"]).strip(), pct(d["claimed"]).strip(), pct(d["verified"]).strip())
        for v, d in R["E3_sens_spoof"].items()))
 
 
def make_figure(W, R, need, kp):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    COL = {"home": "#9a9893", "roam": "#7f56d9", "term": "#2a78d6", "d2d": "#1baf7a", "none": "#e34948"}
    for lang, L in figlang.languages(plt):
        fig, axes = plt.subplots(2, 2, figsize=(15, 9.5))
        fig.patch.set_facecolor(SURF)
        ax = axes[0][0]
        keys = list(R["E1"].keys())
        labs = [L("只有本網\n（丹娜絲實況）", "home only\n(Danas reality)"), L("＋漫遊\n（DEC 授權）", "+roaming\n(DEC-gated)"),
                L("＋D2D", "+D2D"), L("＋行動車 %d 輛" % P["n_truck"], "+%d trucks" % P["n_truck"])]
        v = [100 * R["E1"][k]["served_frac_affected"] for k in keys]
        bars = ax.bar(range(4), v, color=["#9a9893", "#7f56d9", "#1baf7a", "#2a78d6"], width=0.6)
        for b, x in zip(bars, v):
            ax.text(b.get_x() + b.get_width() / 2, x + 1, "%.1f%%" % x, ha="center", color=INK, fontsize=10)
        ax.set_xticks(range(4)); ax.set_xticklabels(labs, color=INK2, fontsize=9)
        ax.set_ylim(0, 105); ax.set_ylabel("%", color=INK2)
        ax.set_title(L("E1 衛星必要性：受災用戶小時中有服務的比例", "E1 satellite necessity: served share of affected user-hours"),
                     color=INK, loc="left", fontsize=11.5)
        ax = axes[0][1]
        m = [R["E2"][s] for s in STRATEGIES]
        x = np.arange(3); wd = 0.26
        for i, (key, lab, c) in enumerate((("switch_per_needy_uh", L("切換", "handovers"), "#9a9893"),
                                           ("forced_per_needy_uh", L("強制中斷", "forced breaks"), "#e34948"),
                                           ("lost_min_per_needy_uh", L("損失分鐘", "lost minutes"), "#2a78d6"))):
            vals = [mm[key] for mm in m]
            bb = ax.bar(x + (i - 1) * wd, vals, wd, color=c, label=lab)
            for b, y in zip(bb, vals):
                ax.text(b.get_x() + b.get_width() / 2, y, "%.2f" % y, ha="center", va="bottom", fontsize=8, color=INK)
        ax.set_xticks(x); ax.set_xticklabels([L("貪婪", "greedy"), L("遲滯", "hysteresis"), L("預測式（TLE＋QPE）", "predictive (TLE+QPE)")], color=INK2)
        ax.set_ylabel(L("每「需要衛星的用戶小時」", "per needy user-hour"), color=INK2)
        ax.set_title(L("E2 切換策略：乒乓 %s / %s / %s" % tuple(pct(R["E2"][s]["pingpong_frac"]).strip() for s in STRATEGIES),
                       "E2 switching: ping-pong %s / %s / %s" % tuple(pct(R["E2"][s]["pingpong_frac"]).strip() for s in STRATEGIES)),
                     color=INK, loc="left", fontsize=11.5)
        ax.legend(frameon=False, fontsize=8.5)
        ax = axes[1][0]
        pols = ("fcfs", "claimed", "verified")
        x = np.arange(3)
        a1 = [100 * R["E3"][p]["d2d_impostor_share"] for p in pols]
        a2 = [100 * R["E3"][p]["truck_wasted_frac"] for p in pols]
        a3 = [100 * R["E3"][p]["served_frac_affected"] for p in pols]
        for i, (vals, lab, c) in enumerate(((a1, L("D2D 容量被冒用", "D2D capacity to impostors"), "#e34948"),
                                            (a2, L("行動車白跑", "truck time wasted"), "#eb6834"),
                                            (a3, L("受災用戶服務比例", "affected users served"), "#2a78d6"))):
            bb = ax.bar(x + (i - 1) * wd, vals, wd, color=c, label=lab)
            for b, y in zip(bb, vals):
                ax.text(b.get_x() + b.get_width() / 2, y + 1, "%.1f" % y, ha="center", fontsize=8, color=INK)
        ax.set_xticks(x); ax.set_xticklabels([L("先到先得", "FCFS"), L("依宣稱優先", "claimed priority"),
                                              L("依經驗證優先\n（DEC × 位置證明）", "verified priority\n(DEC x location proof)")], color=INK2)
        ax.set_ylim(0, 110); ax.set_ylabel("%", color=INK2)
        ax.set_title(L("E3 調度策略：驗證保護了多少衛星容量", "E3 scheduling: satellite capacity protected by verification"),
                     color=INK, loc="left", fontsize=11.5)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax = axes[1][1]
        sim = simulate_detail(W, kp)
        per_h = int(round(1 / W["dt_h"]))
        hrs = np.arange(W["T"] // per_h) + 0.5                         # 每小時平均，避免 10 分鐘閃爍
        stack = [sim[n][: len(hrs) * per_h].reshape(len(hrs), per_h).mean(axis=1) / 1000.0
                 for n in ("home", "roam", "term", "d2d", "none")]
        ax.stackplot(hrs, *stack, colors=[COL[n] for n in ("home", "roam", "term", "d2d", "none")], alpha=0.9,
                     labels=[L("本網（已修復）", "home (restored)"), L("漫遊", "roaming"), L("行動車", "truck"),
                             L("D2D", "D2D"), L("無任何鏈路", "no link")])
        ax.set_xlim(0, 72); ax.set_ylabel(L("受災用戶（千人）", "affected users (k)"), color=INK2)
        ax.set_xlabel(L("颱風情境小時（第 10 小時登陸）", "scenario hour (landfall h10)"), color=INK2)
        ax.set_title(L("曾受災用戶的服務來源（每小時平均；L3、預測式、經驗證）", "Who serves ever-affected users (hourly mean; L3, predictive, verified)"),
                     color=INK, loc="left", fontsize=11.5)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        for a in axes.flat:
            a.set_facecolor(SURF); a.grid(color=GRID, lw=0.6, axis="y"); a.set_axisbelow(True)
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                a.spines[s].set_color(GRID)
            a.tick_params(colors=INK2, labelsize=8.5)
        fig.suptitle(L("S12 C3 智慧切換＋C4 資源調度：同一個 S9 校準世界（CRN）上的對照實驗 E1–E3",
                       "S12 C3 switching + C4 scheduling: controlled experiments E1–E3 on the calibrated S9 world (CRN)"),
                     color=INK, fontsize=12.5, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.96))
        dst = figlang.path(OUT, "s12_overview", lang)
        fig.savefig(dst, dpi=140, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
def simulate_detail(W, kp):
    """時間序列：受災用戶（本網斷，含之後修復者以 home 計）依服務來源分類的人數。只重跑切換，不改任何指標。"""
    T, gc = W["T"], W["g_cell"]
    need = needy(W)
    present = truck_schedule(W, "verified", P, need)
    a = np.zeros((T, W["G"], 4), dtype=bool)
    a[:, :, cc.HOME] = W["home_up"]; a[:, :, cc.ROAM] = W["auth"] & W["other_up"]
    a[:, :, cc.TERM] = present[:, gc] & (W["ku"][:, gc] > 0); a[:, :, cc.D2D] = W["d2d"][:, gc] > 0
    info = np.empty_like(a); info[0] = a[0]; info[1:] = a[:-1]
    info[:, :, cc.D2D] = a[:, :, cc.D2D]; info[:, :, cc.TERM] = present[:, gc] & kp[:, gc]
    link = cc.run_switching(a, info, "predictive", h_up=P["h_up"], t_fail_s=P["t_fail_s"])["link"]
    ever = (~W["home_up"]).cumsum(axis=0) > 0                       # 曾經斷過（之後修復者顯示為本網）
    u = W["users"][None, :]
    return {cc.LINK_NAMES[L]: (u * ever * (link == L)).sum(axis=1) for L in range(5)}
 
 
if __name__ == "__main__":
    main()