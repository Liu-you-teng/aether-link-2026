#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fqs.py — Fixed-Point Quantization Schema v2（定點數量化規格）
 
把預言機的浮點觀測（2D 誤差/變化向量、2x2 協方差、卡方門檻）轉為 Circom 有限域可用的整數，
並提供與電路逐位元相同的整數判定式，作為差分測試的參考實作。
 
設計原則
  1. 電路內不做三角函數、開根號、矩陣求逆；只驗證免除法的 Mahalanobis 判定式：
        d² = (R_yy·dx² − 2R_xy·dx·dy + R_xx·dy²) / det R
  2. 協方差取整「依檢定方向」做保守處理（v2 修正）：
        - EXCEED（物理變化，d² ≥ τ 才通過）：對角 ceil+1、非對角四捨五入 → R_q ⪰ R → d² 被低估 → 較難通過
        - WITHIN（位置一致，d² ≤ τ 才通過）：對角 floor−1、非對角四捨五入 → R_q ⪯ R → d² 被高估 → 較難通過
     證明：取整誤差矩陣的對角絕對值 ≥ 1、非對角絕對值 ≤ 0.5，為對角優勢矩陣（Gershgorin），故半正定。
  3. 門檻同樣往「較難通過」的方向收緊：WITHIN 減裕度、EXCEED 加裕度。
  4. 向量取整（四捨五入）無法保證方向，但其影響有理論上界（解析度灰區）：
        |d²(e+δ) − d²(e)| ≤ 2·√d²·s + s²，  s² = |δ|²/λ_min(R_q) ≤ 0.5 / λ_min(R_q)
     政策下限 covFloor 決定 λ_min 的量級，因此決定灰區寬度（見 resolution_gray_zone）。
  5. 所有大於 2^53 的整數以十進位字串輸出，避免 JavaScript 精度流失。
 
單位（v2）
  1 單位 = 1e-4（位置：0.1 mm；SAR 變化：0.0001 dB）；協方差為單位²；門檻 Q16（×65536）。
 
位元預算（電路 range check 寬度）
  |dx|,|dy| < 2^31（±214 km）  R_ii < 2^48（σ ≲ 1.67 km）  τ_q < 2^24（τ < 256）
  quad < 4·2^48·2^62 = 2^112 → 2^16·quad < 2^128；τ_q·det < 2^24·2^96 = 2^120 → 判定量 < 2^130
"""
from __future__ import annotations
 
import math
from dataclasses import dataclass
from typing import Dict, Sequence
 
VERSION = "FQS-v2"
GATE_VERSION = "Gate-v3"
POS_SCALE = 10_000          # 1 單位 = 1e-4
COV_SCALE = POS_SCALE ** 2
TAU_Q = 16
TAU_ONE = 1 << TAU_Q
 
POS_BITS = 31
COV_BITS = 48
TAU_BITS = 24
DET_BITS = 97
DIFF_BITS = 130
 
DEFAULT_MARGIN_Q16 = 64     # 門檻裕度 ≈ 0.001
 
WITHIN = 0
EXCEED = 1
 
 
class QuantizationError(ValueError):
    pass
 
 
# ---- 政策表（Gate v3：編譯進電路與驗證金鑰；修改政策 = 重新產生電路與信任設定）--------
# 門檻 τ = χ²₂(0.999)：誠實觀測被誤判的設計機率 0.1%
TAU_CHI2 = -2.0 * math.log(1.0 - 0.999)
 
POLICIES = {
    # 位置證明：合併協方差每軸 σ ∈ [1 cm, 10 m]
    "location_proof": {"mode": WITHIN, "var_floor": 0.01 ** 2, "var_cap": 10.0 ** 2},
    # SAR 雙極化變化證據（dB）：每軸 σ ∈ [0.1 dB, 2 dB]
    "change_evidence": {"mode": EXCEED, "var_floor": 0.1 ** 2, "var_cap": 2.0 ** 2},
}
 
 
def cov_units(var_m2: float) -> int:
    """把「m²（或 dB²）」換成協方差整數單位，用於政策參數 covFloor / covCap"""
    return int(round(var_m2 * COV_SCALE))
 
 
def q_pos(x: float) -> int:
    """四捨五入到 1e-4（floor(x+0.5)，與 JS/電路端定義一致）"""
    v = math.floor(x * POS_SCALE + 0.5)
    if abs(v) >= (1 << POS_BITS):
        raise QuantizationError("vector component out of range: %.4f" % x)
    return v
 
 
def q_cov(R: Sequence[Sequence[float]], mode: int) -> Dict[str, int]:
    """2x2 協方差 → 整數。EXCEED 向上膨脹（R_q ⪰ R），WITHIN 向下收縮（R_q ⪯ R）。"""
    a, c = R[0][0] * COV_SCALE, R[1][1] * COV_SCALE
    b = 0.5 * (R[0][1] + R[1][0]) * COV_SCALE
    if mode == EXCEED:
        rxx, ryy = math.ceil(a) + 1, math.ceil(c) + 1
    elif mode == WITHIN:
        rxx, ryy = math.floor(a) - 1, math.floor(c) - 1
    else:
        raise ValueError("mode must be WITHIN or EXCEED")
    rxy = math.floor(b + 0.5)
    if not (1 <= rxx < (1 << COV_BITS) and 1 <= ryy < (1 << COV_BITS) and abs(rxy) < (1 << COV_BITS)):
        raise QuantizationError("covariance out of range")
    if rxx * ryy - rxy * rxy < 1:
        raise QuantizationError("quantized covariance not positive definite")
    return {"rxx": rxx, "rxy": rxy, "ryy": ryy}
 
 
def q_tau(tau: float, mode: int, margin_q16: int = DEFAULT_MARGIN_Q16) -> int:
    if mode == WITHIN:
        t = math.floor(tau * TAU_ONE) - margin_q16
    elif mode == EXCEED:
        t = math.ceil(tau * TAU_ONE) + margin_q16
    else:
        raise ValueError("mode must be WITHIN or EXCEED")
    if not (0 < t < (1 << TAU_BITS)):
        raise QuantizationError("tau out of range")
    return t
 
 
def int_quad(dx: int, dy: int, rxx: int, rxy: int, ryy: int) -> int:
    """adj(R) 二次型：R_yy dx² − 2 R_xy dx dy + R_xx dy²（= d²·det R）"""
    return ryy * dx * dx - 2 * rxy * dx * dy + rxx * dy * dy
 
 
def int_diff(dx: int, dy: int, rxx: int, rxy: int, ryy: int, tau_q: int, mode: int) -> int:
    """與電路完全相同的整數判定量；0 ≤ diff < 2^DIFF_BITS 即通過"""
    det = rxx * ryy - rxy * rxy
    quad = int_quad(dx, dy, rxx, rxy, ryy)
    if mode == WITHIN:
        return tau_q * det - TAU_ONE * quad
    return TAU_ONE * quad - tau_q * det
 
 
def int_pass(diff: int) -> bool:
    return 0 <= diff < (1 << DIFF_BITS)
 
 
def float_d2(e: Sequence[float], R: Sequence[Sequence[float]]) -> float:
    a, b, c = R[0][0], 0.5 * (R[0][1] + R[1][0]), R[1][1]
    det = a * c - b * b
    return (c * e[0] ** 2 - 2 * b * e[0] * e[1] + a * e[1] ** 2) / det
 
 
def lambda_min_units(rxx: int, rxy: int, ryy: int) -> float:
    tr, det = rxx + ryy, rxx * ryy - rxy * rxy
    return tr / 2 - math.sqrt(max(tr * tr / 4 - det, 0.0))
 
 
def resolution_gray_zone(tau: float, rxx: int, rxy: int, ryy: int, margin_q16: int = DEFAULT_MARGIN_Q16) -> float:
    """向量取整造成的 d² 偏差上界（加上門檻裕度）；超出此寬度的判定差異即為錯誤"""
    s = math.sqrt(0.5 / lambda_min_units(rxx, rxy, ryy))
    return 2.0 * math.sqrt(tau) * s + s * s + (margin_q16 + 1) / TAU_ONE
 
 
@dataclass
class GateInput:
    dx: int
    dy: int
    rxx: int
    rxy: int
    ryy: int
    tau_q: int
    mode: int
 
    def circuit_json(self, salt: int, cell_key: int, epoch: int, policy: str) -> Dict[str, str]:
        """產生 Gate v3 電路輸入；政策參數已編譯進電路，這裡只檢查一致性"""
        c = policy_constants(policy)
        if self.mode != c["MODE"] or self.tau_q != c["TAU_Q"]:
            raise QuantizationError("gate input does not match policy %s" % policy)
        if not (c["COV_FLOOR"] <= min(self.rxx, self.ryy) and max(self.rxx, self.ryy) <= c["COV_CAP"]):
            raise QuantizationError("covariance outside policy interval [floor, cap]")
        if not (0 <= salt < (1 << 128) and 0 <= cell_key < (1 << 40) and 0 <= epoch < (1 << 64)):
            raise QuantizationError("salt / cellKey / epoch out of range")
        return {
            "dx": str(self.dx), "dy": str(self.dy),
            "rxx": str(self.rxx), "rxy": str(self.rxy), "ryy": str(self.ryy),
            "salt": str(salt), "cellKey": str(cell_key), "epoch": str(epoch),
        }
 
    def decide(self) -> bool:
        return int_pass(int_diff(self.dx, self.dy, self.rxx, self.rxy, self.ryy, self.tau_q, self.mode))
 
 
def quantize(e: Sequence[float], R: Sequence[Sequence[float]], tau: float, mode: int,
             margin_q16: int = DEFAULT_MARGIN_Q16) -> GateInput:
    c = q_cov(R, mode)
    return GateInput(q_pos(e[0]), q_pos(e[1]), c["rxx"], c["rxy"], c["ryy"],
                     q_tau(tau, mode, margin_q16), mode)
 
 
def policy_constants(name: str) -> Dict[str, int]:
    """政策 → 電路編譯期常數（gen_circuits.py 與 circuit_json 共用，唯一真理來源）"""
    p = POLICIES[name]
    return {"MODE": p["mode"], "TAU_Q": q_tau(TAU_CHI2, p["mode"]),
            "COV_FLOOR": cov_units(p["var_floor"]), "COV_CAP": cov_units(p["var_cap"])}
 
 
def quantize_for(policy: str, e: Sequence[float], R: Sequence[Sequence[float]]) -> GateInput:
    return quantize(e, R, TAU_CHI2, POLICIES[policy]["mode"])
 
 
# ---- 網格索引（0.01°）------------------------------------------------------
def cell_id(lat_deg: float, lon_deg: float) -> str:
    """TW-<floor(緯度×100) 補零 5 位>-<floor(經度×100) 補零 5 位>，約 1.11 km × 1.02 km"""
    return "TW-%05d-%05d" % (int(math.floor(lat_deg * 100)), int(math.floor(lon_deg * 100)))
 
 
def cell_key(cid: str) -> int:
    """cell_id → 電路用整數鍵：緯度索引 × 100000 + 經度索引（例 TW-02390-12156 → 239012156）"""
    _, a, b = cid.split("-")
    return int(a) * 100000 + int(b)
 
 
def chi2_2dof(p: float) -> float:
    """卡方 2 自由度分位數：χ²₂(p) = −2 ln(1−p)"""
    return -2.0 * math.log(1.0 - p)
 
 
if __name__ == "__main__":
    M = (1 << POS_BITS) - 1
    C = (1 << COV_BITS) - 1
    worst = max(TAU_ONE * 4 * C * M * M, ((1 << TAU_BITS) - 1) * C * C)
    print(VERSION, "| unit = 1e-4 | worst |diff| bits =", worst.bit_length(), "<=", DIFF_BITS)
    assert worst.bit_length() <= DIFF_BITS
    print("chi2_2dof(0.999) =", round(chi2_2dof(0.999), 4))
    for name in POLICIES:
        print(GATE_VERSION, name, policy_constants(name))
 