#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_fqs.py — 定點數量化器（FQS v2）的性質測試
 
驗證四件事：
  T1 位元預算：最壞情況的判定量不超過電路的 range check 寬度（不會溢位、不會域繞回）
  T2 協方差取整方向：EXCEED 時 R_q − R ⪰ 0（膨脹），WITHIN 時 R − R_q ⪰ 0（收縮）
     兩者都讓 d² 往「較難通過」的方向偏移
  T3 門檻方向：WITHIN 收緊（τ_q/2^16 < τ），EXCEED 也收緊（τ_q/2^16 > τ）
  T4 判定一致性：隨機 20,000 組刻意貼近門檻的情境，整數判定與浮點判定若不同，
     差異必須落在理論灰區 |d²−τ| ≤ 2√τ·s + s² + 裕度（s² = 0.5/λ_min）之內
 
執行：python3 zk/test_fqs.py
"""
import math
import os
import random
import sys
 
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fqs  # noqa: E402
 
SEED = 7
N = 20000
 
 
def rand_cov(rng):
    """隨機對稱正定 2x2（σ 從 1 cm 到 300 m，相關係數 −0.95~0.95）"""
    sx = 10 ** rng.uniform(-2, math.log10(300))
    sy = 10 ** rng.uniform(-2, math.log10(300))
    rho = rng.uniform(-0.95, 0.95)
    return [[sx * sx, rho * sx * sy], [rho * sx * sy, sy * sy]]
 
 
def t1_bit_budget():
    M = (1 << fqs.POS_BITS) - 1
    C = (1 << fqs.COV_BITS) - 1
    worst = max(fqs.TAU_ONE * 4 * C * M * M, ((1 << fqs.TAU_BITS) - 1) * C * C)
    ok = worst.bit_length() <= fqs.DIFF_BITS
    print("T1 bit budget        : worst |diff| = %d bits <= %d  %s" % (worst.bit_length(), fqs.DIFF_BITS, "PASS" if ok else "FAIL"))
    return ok
 
 
def t2_cov_conservative(rng):
    worst = {fqs.EXCEED: math.inf, fqs.WITHIN: math.inf}
    for i in range(N):
        mode = fqs.EXCEED if i % 2 == 0 else fqs.WITHIN
        R = rand_cov(rng)
        q = fqs.q_cov(R, mode)
        S = fqs.COV_SCALE
        sign = 1.0 if mode == fqs.EXCEED else -1.0       # 檢查 sign·(R_q − R) ⪰ 0
        a = sign * (q["rxx"] - R[0][0] * S)
        c = sign * (q["ryy"] - R[1][1] * S)
        b = sign * (q["rxy"] - R[0][1] * S)
        tr, det = a + c, a * c - b * b
        min_eig = tr / 2 - math.sqrt(max(tr * tr / 4 - det, 0.0))
        worst[mode] = min(worst[mode], min_eig)
    ok = min(worst.values()) >= -1e-6
    print("T2 cov rounding dir  : min eig EXCEED(R_q-R)=%.4f  WITHIN(R-R_q)=%.4f (units^2)  %s"
          % (worst[fqs.EXCEED], worst[fqs.WITHIN], "PASS" if ok else "FAIL"))
    return ok
 
 
def t3_tau_direction():
    tau = fqs.chi2_2dof(0.999)
    w = fqs.q_tau(tau, fqs.WITHIN) / fqs.TAU_ONE
    e = fqs.q_tau(tau, fqs.EXCEED) / fqs.TAU_ONE
    ok = w < tau < e
    print("T3 tau direction     : WITHIN %.5f < tau %.5f < EXCEED %.5f  %s" % (w, tau, e, "PASS" if ok else "FAIL"))
    return ok
 
 
def t4_decision_agreement(rng):
    tau = fqs.chi2_2dof(0.999)
    agree = gray = beyond = 0
    widest = 0.0
    for i in range(N):
        mode = fqs.WITHIN if i % 2 == 0 else fqs.EXCEED
        R = rand_cov(rng)
        # 讓 d² 均勻散佈在門檻兩側（0 ~ 3τ），刻意製造大量臨界樣本
        target = rng.uniform(0, 3 * tau)
        ang = rng.uniform(0, 2 * math.pi)
        u = [math.cos(ang), math.sin(ang)]
        k = math.sqrt(target / fqs.float_d2(u, R))
        e = [k * u[0], k * u[1]]
        if max(abs(e[0]), abs(e[1])) * fqs.POS_SCALE >= (1 << fqs.POS_BITS):
            continue
        d2 = fqs.float_d2(e, R)
        f_ok = d2 <= tau if mode == fqs.WITHIN else d2 >= tau
        g = fqs.quantize(e, R, tau, mode)
        if f_ok == g.decide():
            agree += 1
            continue
        width = fqs.resolution_gray_zone(tau, g.rxx, g.rxy, g.ryy)
        if abs(d2 - tau) <= width:
            gray += 1
            widest = max(widest, abs(d2 - tau))
        else:
            beyond += 1
    ok = beyond == 0
    print("T4 decision agreement: agree=%d  within-theoretical-gray=%d (max |d2-tau|=%.4f)  beyond-bound=%d  %s"
          % (agree, gray, widest, beyond, "PASS" if ok else "FAIL"))
    return ok
 
 
def main():
    rng = random.Random(SEED)
    results = [t1_bit_budget(), t2_cov_conservative(rng), t3_tau_direction(), t4_decision_agreement(rng)]
    if all(results):
        print("[ok] %s satisfies all 4 properties" % fqs.VERSION)
    else:
        print("[FAIL]")
        sys.exit(1)
 
 
if __name__ == "__main__":
    main()