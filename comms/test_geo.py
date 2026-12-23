#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_geo.py — 座標轉換的解析驗證（有標準答案的題目）
 
執行：python3 comms/test_geo.py
"""
import math
import os
import sys
 
import numpy as np
 
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402
 
SITE = (23.38, 120.16)       # 嘉義布袋
 
 
def check(name, ok, detail):
    print("%s %-44s %s" % ("[ok]  " if ok else "[FAIL]", name, detail))
    return ok
 
 
def main():
    results = []
    # T1：衛星在正上方 550 km → 仰角 90°、斜距 550 km
    up = geo.geodetic_to_ecef(*SITE, 550.0)
    el, az, rng = geo.look_angles(up, *SITE)
    results.append(check("T1 正上方：仰角 90°、斜距 550 km", abs(el - 90) < 1e-6 and abs(rng - 550) < 1e-6,
                         "el=%.6f° r=%.6f km" % (el, rng)))
    # T2：正北方水平 1000 km（地面站切平面上）→ 仰角 0°、方位角 0°
    p = geo.geodetic_to_ecef(*SITE) + 1000.0 * geo.enu_matrix(*SITE)[1]
    el, az, rng = geo.look_angles(p, *SITE)
    results.append(check("T2 切平面正北：仰角 0°、方位 0°", abs(el) < 1e-6 and min(az, 360 - az) < 1e-6,
                         "el=%.2e° az=%.6f°" % (el, az)))
    # T3：正東方、仰角 30° 的方向 → 方位 90°、仰角 30°
    m = geo.enu_matrix(*SITE)
    d = math.cos(math.radians(30)) * m[0] + math.sin(math.radians(30)) * m[2]
    el, az, rng = geo.look_angles(geo.geodetic_to_ecef(*SITE) + 800.0 * d, *SITE)
    results.append(check("T3 正東仰角 30°", abs(el - 30) < 1e-6 and abs(az - 90) < 1e-6,
                         "el=%.6f° az=%.6f°" % (el, az)))
    # T4：WGS-84 地心距離：赤道 6378.137、極點 6356.752 km
    eq = np.linalg.norm(geo.geodetic_to_ecef(0.0, 0.0))
    po = np.linalg.norm(geo.geodetic_to_ecef(90.0, 0.0))
    results.append(check("T4 WGS-84 赤道／極半徑", abs(eq - 6378.137) < 1e-6 and abs(po - 6356.752314) < 1e-5,
                         "%.6f / %.6f km" % (eq, po)))
    # T5：GMST 於 J2000.0（2000-01-01 12:00 UT1）= 280.46061837°（Vallado 例）
    g = math.degrees(geo.gmst_rad(2451545.0))
    results.append(check("T5 GMST(J2000.0) = 280.46061837°", abs(g - 280.46061837) < 1e-6, "%.8f°" % g))
    # T6：Vallado 例 3-5：1992-08-20 12:14 UT1 → GMST = 152.578787810°
    g = math.degrees(geo.gmst_rad(2448855.009722))
    results.append(check("T6 GMST(1992-08-20 12:14) ≈ 152.5788°", abs(g - 152.578787810) < 1e-3, "%.6f°" % g))
    # T7：TEME→ECEF 只轉 z 軸：長度不變、z 不變
    r = np.array([[7000.0, 1000.0, 2000.0]])
    e = geo.teme_to_ecef(r[:, None, :], np.array([2460000.3]))[:, 0, :]
    results.append(check("T7 TEME→ECEF 保長度、z 不變",
                         abs(np.linalg.norm(e) - np.linalg.norm(r)) < 1e-9 and abs(e[0, 2] - 2000) < 1e-12, "ok"))
    # T8：解析斜距與數值計算一致（球形地球、地面站在赤道、衛星在東方任意仰角）
    errs = []
    for elv in (10, 25, 40, 55, 80):
        lam = math.radians(geo.coverage_half_angle_deg(elv, 550.0))
        R = 6371.0
        sat = np.array([(R + 550) * math.cos(lam), (R + 550) * math.sin(lam), 0.0])
        gnd = np.array([R, 0.0, 0.0])
        d = sat - gnd
        el_num = math.degrees(math.asin(d[0] / np.linalg.norm(d)))
        errs.append(max(abs(el_num - elv), abs(np.linalg.norm(d) - geo.slant_range_km(elv, 550.0))))
    results.append(check("T8 覆蓋半角 ↔ 斜距 ↔ 仰角 互相一致", max(errs) < 1e-6, "最大誤差 %.1e" % max(errs)))
    print("\n%d/%d 通過" % (sum(results), len(results)))
    return 0 if all(results) else 1
 
 
if __name__ == "__main__":
    sys.exit(main())