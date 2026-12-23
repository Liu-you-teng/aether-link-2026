# -*- coding: utf-8 -*-
"""
geo.py — 衛星通訊用的座標轉換（向量化，numpy）
 
座標鏈：TLE ─SGP4→ TEME ─繞 z 軸轉 GMST→ ECEF ─減地面站、轉 ENU→ (仰角, 方位角, 斜距)
 
- 仰角定義與 sim/generate_dataset.py 的 Radar3DForwardProjector 相同：el = asin(u / r)，u 為「上」分量。
  雷達地基處理的是 ENU 局部座標；本模組補上 WGS-84 地理座標 ↔ ECEF ↔ ENU 與 TEME → ECEF 這一層。
- TEME → ECEF 只做地球自轉（GMST），忽略極移與章動差（誤差 < 數十公尺，對可見性無影響）。
- 時間以 UTC 近似 UT1（差 < 1 秒，地面位置誤差 < 0.5 km）。
"""
import math
 
import numpy as np
 
A_WGS84 = 6378.137                    # km
F_WGS84 = 1.0 / 298.257223563
E2_WGS84 = F_WGS84 * (2.0 - F_WGS84)
 
 
def geodetic_to_ecef(lat_deg, lon_deg, h_km=0.0):
    """WGS-84 大地座標 → ECEF（km）。可接受陣列。"""
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    n = A_WGS84 / np.sqrt(1.0 - E2_WGS84 * np.sin(lat) ** 2)
    return np.stack([(n + h_km) * np.cos(lat) * np.cos(lon),
                     (n + h_km) * np.cos(lat) * np.sin(lon),
                     (n * (1.0 - E2_WGS84) + h_km) * np.sin(lat)], axis=-1)
 
 
def enu_matrix(lat_deg, lon_deg):
    """ECEF 差向量 → 地面站 ENU 的旋轉矩陣（列：東、北、上）。"""
    lat, lon = math.radians(lat_deg), math.radians(lon_deg)
    return np.array([[-math.sin(lon), math.cos(lon), 0.0],
                     [-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)],
                     [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]])
 
 
def gmst_rad(jd_ut1):
    """格林威治平恆星時（IAU-82，Vallado GSTIME），輸入 Julian Date（UT1）。"""
    t = (np.asarray(jd_ut1) - 2451545.0) / 36525.0
    sec = 67310.54841 + (876600.0 * 3600.0 + 8640184.812866) * t + 0.093104 * t ** 2 - 6.2e-6 * t ** 3
    return np.mod(np.mod(sec, 86400.0) / 86400.0 * 2.0 * math.pi, 2.0 * math.pi)
 
 
def teme_to_ecef(r_teme, jd_ut1):
    """r_teme 形狀 (..., T, 3)，jd_ut1 形狀 (T,)：逐時刻繞 z 軸旋轉 GMST。"""
    th = gmst_rad(jd_ut1)
    c, s = np.cos(th), np.sin(th)
    x, y, z = r_teme[..., 0], r_teme[..., 1], r_teme[..., 2]
    return np.stack([c * x + s * y, -s * x + c * y, z], axis=-1)
 
 
def look_angles(r_ecef, site_lat, site_lon, site_h_km=0.0):
    """衛星 ECEF (..., 3) 相對地面站的 (仰角°, 方位角°, 斜距 km)。方位角自北向東。"""
    d = r_ecef - geodetic_to_ecef(site_lat, site_lon, site_h_km)
    enu = d @ enu_matrix(site_lat, site_lon).T
    rng = np.linalg.norm(enu, axis=-1)
    el = np.degrees(np.arcsin(np.clip(enu[..., 2] / rng, -1.0, 1.0)))
    az = np.mod(np.degrees(np.arctan2(enu[..., 0], enu[..., 1])), 360.0)
    return el, az, rng
 
 
def slant_range_km(elev_deg, alt_km, earth_r=6371.0):
    """球形地球下，給定仰角與衛星高度的斜距（解析式，供測試與鏈路預算使用）。"""
    e = np.radians(elev_deg)
    return np.sqrt((earth_r + alt_km) ** 2 - (earth_r * np.cos(e)) ** 2) - earth_r * np.sin(e)
 
 
def coverage_half_angle_deg(elev_deg, alt_km, earth_r=6371.0):
    """覆蓋地心半角 λ = arccos(R cos ε / (R + h)) − ε（度）。"""
    e = np.radians(elev_deg)
    return np.degrees(np.arccos(earth_r * np.cos(e) / (earth_r + alt_km)) - e)