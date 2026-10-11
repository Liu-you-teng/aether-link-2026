#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
location_proof_experiment.py — S6 外部觀測位置證明（反位置偽造）蒙地卡羅實驗
 
問題
  終端自報 GNSS 位置可被竄改（GPS spoofing、直接改 App 回報）。交易所的服務收據與理賠
  若只信任自報位置，任何人都能「假裝在災區」領取緊急頻寬或觸發理賠。
 
方法
  以獨立觀測者（UAV-ISAC 雷達）量得終端位置 p_ext 與協方差 R_ext，
  沿用已驗證的 Radar3DForwardProjector.project_with_covariance（雅可比協方差傳播）。
  檢定：e = p_gnss − p_ext，d² = eᵀ (R_gnss + R_ext)⁻¹ e ≤ χ²₂(0.999) → 通過。
  判定使用 FQS v2 整數閘門（與 Gate v3 電路逐位元相同），並與浮點檢定做差分比對。
 
實驗設計（CRN：所有設定共用同一張預抽亂數表，差異只來自設定本身）
  終端 2 種 × 雷達策略 2 種 × 偽造距離 10 種，每格 2,000 個樣本
  另以二分搜尋求出「被抓率 ≥ 99%」的最小偽造距離
 
輸出
  out/exp/location_proof_metrics.json   完整統計
  out/exp/location_proof_zk_batch.json  抽樣 24 筆，供 S7 逐筆產生零知識證明
"""
import json
import math
import os
import random
import sys
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "zk"))
 
import generate_dataset as base  # noqa: E402  已驗證的雷達數學物件與情境常數
import fqs  # noqa: E402
 
POLICY = "location_proof"
SEED = 20261009
N_PER_CONFIG = 2000
TAU = fqs.TAU_CHI2                              # χ²₂(0.999) = 13.8155，設計誤報率 0.1%
SPOOF_OFFSETS_M = [0.0, 2.0, 5.0, 10.0, 15.0, 20.0, 30.0, 50.0, 100.0, 1000.0]
DETECT_TARGET = 0.99
 
TERMINALS = {
    "smartphone": 3.0,       # 一般手機：單頻 GNSS，水平每軸 σ ≈ 3 m
    "fixed_node": 0.05,      # 交易所登錄之固定節點（銀行備援中心、強化基地台）：測量級座標，σ ≈ 5 cm
}
RADAR_POLICIES = {
    "fixed": base.SIGMA_R_NOMINAL_M,             # σ_r = 0.8 m
    "focused": base.SIGMA_R_FOCUSED_M,           # σ_r = 0.25 m（視覺中斷時的高解析聚焦模式）
}
 
 
def make_projector():
    return base.Radar3DForwardProjector(
        uav_pos_w=base.UAV_POS_W, uav_rpy=base.UAV_RPY_RAD,
        mount_offset_b=base.RADAR_MOUNT_OFFSET_B, mount_rpy=base.RADAR_MOUNT_RPY_RAD,
        fov_az_rad=base.RADAR_FOV_AZ_EL_RAD[0], fov_el_rad=base.RADAR_FOV_AZ_EL_RAD[1])
 
 
def presample(n, seed):
    """CRN：每個樣本固定抽 8 個數，順序永不改變"""
    rng = random.Random(seed)
    return [{
        "u_track": rng.random(),                            # 目標沿軌跡的位置
        "z_r": rng.gauss(0, 1), "z_az": rng.gauss(0, 1), "z_el": rng.gauss(0, 1),
        "z_gx": rng.gauss(0, 1), "z_gy": rng.gauss(0, 1),
        "u_dir": rng.random(),                              # 偽造方向
        "u_pd": rng.random(),                               # 雷達是否偵測到
    } for _ in range(n)]
 
 
def truth_at(u):
    """沿 generate_dataset 的目標軌跡（x: 100→150 m）取樣，涵蓋雷達視野內外"""
    t_ms = u * (base.NUM_STEPS - 1) * base.DT_MS
    pos, _ = base.true_target_state(int(t_ms))
    return pos
 
 
def observe(proj, z, sigma_r):
    """雷達觀測；視野外或漏偵測回傳 None"""
    truth = truth_at(z["u_track"])
    r_t, az_t, el_t, ok, _ = proj.world_to_sensor_spherical(truth)
    if not ok or z["u_pd"] >= base.RADAR_PD:
        return None
    pr = proj.project_with_covariance(
        r_t + sigma_r * z["z_r"], az_t + base.SIGMA_AZ_RAD * z["z_az"], el_t + base.SIGMA_EL_RAD * z["z_el"],
        sigma_r, base.SIGMA_AZ_RAD, base.SIGMA_EL_RAD)
    return None if pr is None else (truth, pr)
 
 
def build_cache(proj, tab, sigma_r):
    """雷達觀測只與雷達策略有關，先算好給所有終端與偽造距離共用"""
    return [observe(proj, z, sigma_r) for z in tab]
 
 
def run_config(cache, tab, sigma_gnss, offset_m, keep=0):
    acc = rej = gray = mismatch = 0
    samples = []
    for z, obs in zip(tab, cache):
        if obs is None:
            continue
        truth, pr = obs
        ang = 2 * math.pi * z["u_dir"]
        gx = truth[0] + sigma_gnss * z["z_gx"] + offset_m * math.cos(ang)
        gy = truth[1] + sigma_gnss * z["z_gy"] + offset_m * math.sin(ang)
        e = [gx - pr["pos_xy_m"][0], gy - pr["pos_xy_m"][1]]
        Rx = pr["meas_cov_R_xy_m2"]
        R = [[Rx[0][0] + sigma_gnss ** 2, Rx[0][1]], [Rx[1][0], Rx[1][1] + sigma_gnss ** 2]]
        d2 = fqs.float_d2(e, R)
        g = fqs.quantize_for(POLICY, e, R)
        int_ok = g.decide()
        acc += int_ok
        rej += not int_ok
        if (d2 <= TAU) != int_ok:
            # 整數與浮點判定不同時，差異必須落在理論灰區之內（見 fqs.resolution_gray_zone）
            if abs(d2 - TAU) <= fqs.resolution_gray_zone(TAU, g.rxx, g.rxy, g.ryy):
                gray += 1
            else:
                mismatch += 1
        if len(samples) < keep:
            samples.append({"d2": d2, "gate": g})
    n = acc + rej
    return {"n_valid": n, "accept": acc, "accept_rate": acc / n, "detect_rate": rej / n,
            "gray_zone": gray, "unexpected_mismatch": mismatch}, samples
 
 
def min_offset_for_detection(cache, tab, sigma_gnss, target=DETECT_TARGET, hi=200.0, iters=24):
    """二分搜尋：被抓率 ≥ target 的最小偽造距離（CRN 下被抓率隨距離單調上升）"""
    lo = 0.0
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if run_config(cache, tab, sigma_gnss, mid)[0]["detect_rate"] >= target:
            hi = mid
        else:
            lo = mid
    return hi
 
 
def main():
    proj = make_projector()
    tab = presample(N_PER_CONFIG, SEED)
    caches = {pol: build_cache(proj, tab, sr) for pol, sr in RADAR_POLICIES.items()}
 
    results, thresholds, zk_batch = [], {}, []
    cell = fqs.cell_key("TW-02397-12160")                  # 花蓮市一帶的示範網格
    for term, sg in TERMINALS.items():
        for pol in RADAR_POLICIES:
            key = "%s+%s" % (term, pol)
            for off in SPOOF_OFFSETS_M:
                keep = 4 if (pol == "focused" and off in (0.0, 15.0, 1000.0)) else 0
                m, samples = run_config(caches[pol], tab, sg, off, keep)
                m.update({"config": key, "terminal": term, "sigma_gnss_m": sg, "radar_policy": pol,
                          "sigma_r_m": RADAR_POLICIES[pol], "spoof_offset_m": off})
                results.append(m)
                for j, s in enumerate(samples):
                    zk_batch.append({
                        "id": "%s|off=%g|#%d" % (key, off, j),
                        "expected_int_decision": s["gate"].decide(),
                        "float_d2": s["d2"],
                        "input": s["gate"].circuit_json(salt=random.Random(j * 7919 + int(off)).getrandbits(128),
                                                        cell_key=cell, epoch=490000 + j, policy=POLICY),
                    })
            thresholds[key] = min_offset_for_detection(caches[pol], tab, sg)
 
    out_dir = os.path.join(ROOT, "out", "exp")
    os.makedirs(out_dir, exist_ok=True)
    meta = {"seed": SEED, "n_per_config": N_PER_CONFIG, "tau_chi2_2dof": TAU,
            "policy": POLICY, "policy_constants": fqs.policy_constants(POLICY),
            "radar_geometry": "generate_dataset.py scene01",
            "min_spoof_m_for_99pct_detection": thresholds, "results": results}
    with open(os.path.join(out_dir, "location_proof_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "location_proof_zk_batch.json"), "w", encoding="utf-8") as f:
        json.dump(zk_batch, f, ensure_ascii=False)
 
    # ---- 摘要表：每格為「被抓率」（偽造 0 m 那一列為誠實者被誤判的比例）----
    keys = ["%s+%s" % (t, p) for t in TERMINALS for p in RADAR_POLICIES]
    by = {(r["config"], r["spoof_offset_m"]): r for r in results}
    n_valid = by[(keys[0], 0.0)]["n_valid"]
    print("S6 anti-spoofing Monte Carlo | tau=%.4f | %d valid radar samples per cell (CRN seed %d)"
          % (TAU, n_valid, SEED))
    print("%-10s" % "spoof(m)" + "".join("%20s" % k for k in keys))
    for off in SPOOF_OFFSETS_M:
        label = "0 (honest)" if off == 0 else "%g" % off
        print("%-10s" % label + "".join("%19.2f%%" % (100 * by[(k, off)]["detect_rate"]) for k in keys))
    print("%-10s" % ">=99% at" + "".join("%18.2f m" % thresholds[k] for k in keys))
 
    bad = sum(r["unexpected_mismatch"] for r in results)
    gray = sum(r["gray_zone"] for r in results)
    print("integer-vs-float: %d gray-zone differences, %d unexpected mismatches" % (gray, bad))
    print("zk batch for S7: %d samples" % len(zk_batch))
    assert bad == 0, "integer/float decision mismatch outside the theoretical gray zone"
    print("[ok] S6 complete")
 
 
if __name__ == "__main__":
    main()