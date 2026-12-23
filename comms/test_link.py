#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_link.py — 鏈路預算模型對照公開數值的驗證
 
  L1 自由空間損耗重現 del Portillo 2019 Table 6：OneWeb 178.6 dB、SpaceX 179.6 dB
  L2 P.838-3 迴歸式重現 ITU-R P.838-3 表列係數（12、20 GHz 的 kH、αH、kV、αV）
  L3 雨衰基本性質：無雨為 0；雨量越大越大；仰角越低越大；頻率越高越大
  L4 2 GHz（手機直連）在 50 mm/h 的比衰減 < 0.01 dB/km（雨幾乎無影響）
  L5 截斷 Shannon：SNR 很高時封頂 5.74 bps/Hz；SNR = 0 dB 時 = 0.75·log2(1.8) ≈ 0.64 bps/Hz
 
執行：python3 comms/test_link.py
"""
import math
import os
import sys
 
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import linkbudget as lb  # noqa: E402
 
 
def check(name, ok, detail):
    print("%s %-50s %s" % ("[ok]  " if ok else "[FAIL]", name, detail))
    return ok
 
 
def main():
    res = []
    ow, sx = float(lb.fspl_db(1504, 13.5)), float(lb.fspl_db(1684, 13.5))
    res.append(check("L1 FSPL 重現 del Portillo（178.6／179.6 dB）",
                     abs(ow - 178.6) < 0.05 and abs(sx - 179.6) < 0.05, "%.2f / %.2f dB" % (ow, sx)))
    # ITU-R P.838-3 表 5 的表列值（水平／垂直極化）
    table = {12: (0.02386, 1.1825, 0.02455, 1.1216), 20: (0.09164, 1.0568, 0.09611, 0.9847)}
    worst = 0.0
    for f, (kh, ah, kv, av) in table.items():
        k_h, a_h = lb.p838_k_alpha(f, 0.0, 0.0)      # τ=0、仰角 0 → 純水平
        k_v, a_v = lb.p838_k_alpha(f, 0.0, 90.0)     # τ=90 → 純垂直
        worst = max(worst, abs(k_h / kh - 1), abs(a_h / ah - 1), abs(k_v / kv - 1), abs(a_v / av - 1))
    res.append(check("L2 P.838-3 迴歸式 vs 表列（12、20 GHz）", worst < 0.01, "最大相對誤差 %.3f%%" % (100 * worst)))
    a0 = float(lb.rain_attenuation_db(0.0, 40, 13.5, 24.0, 5.0))
    a30, a60 = lb.rain_attenuation_db([30.0, 60.0], 40, 13.5, 24.0, 5.0)
    a60lo = float(lb.rain_attenuation_db(60.0, 25, 13.5, 24.0, 5.0))
    a60f = float(lb.rain_attenuation_db(60.0, 40, 20.0, 24.0, 5.0))
    res.append(check("L3 雨衰：0 → 0；雨↑ 衰↑；仰角↓ 衰↑；頻率↑ 衰↑",
                     a0 == 0.0 and a60 > a30 > 0 and a60lo > a60 and a60f > a60,
                     "30/60 mm/h@40°: %.1f/%.1f dB；60@25°: %.1f；60@20GHz: %.1f" % (a30, a60, a60lo, a60f)))
    k, a = lb.p838_k_alpha(1.99, 40)
    g2 = k * 50 ** a
    res.append(check("L4 2 GHz 比衰減 @50 mm/h < 0.01 dB/km", g2 < 0.01, "%.5f dB/km" % g2))
    e_hi, e_0 = float(lb.spectral_eff(40.0)), float(lb.spectral_eff(0.0))
    res.append(check("L5 截斷 Shannon 封頂 5.74；0 dB ≈ 0.64", abs(e_hi - 5.74) < 1e-9 and abs(e_0 - 0.75 * math.log2(1.8)) < 1e-9,
                     "%.2f / %.3f bps/Hz" % (e_hi, e_0)))
    print("\n%d/%d 通過" % (sum(res), len(res)))
    return 0 if all(res) else 1
 
 
if __name__ == "__main__":
    sys.exit(main())