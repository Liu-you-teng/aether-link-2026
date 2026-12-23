# -*- coding: utf-8 -*-
"""
linkbudget.py — C2 鏈路預算的物理模型（每個函式對應一份公開來源）
 
  fspl_db               自由空間損耗 20·log10(4π d f / c)
  p838_k_alpha          ITU-R P.838-3 雨衰係數 k、α（迴歸式；係數同 ITU-Rpy 實作）
  rain_attenuation_db   ITU-R P.618-13 §2.2.1.1 斜路徑雨衰步驟 1–10
                        （原為長期統計 R0.01 用；此處代入「瞬時」雨量，屬常見近似，論文須註明）
  cn_db                 C/N = EIRP + Gr − FSPL − L_atm − A_rain − 10·log10(k·T·B)
  spectral_eff          截斷 Shannon：η = min{0.75·log2(1 + SNR/1.25), 5.74} bps/Hz
                        （arXiv 2506.00283 用於 Starlink Direct-to-Cell 的模型；此處 Ku 亦沿用，屬近似）
 
來源
  [P838]  ITU-R P.838-3 (03/2005)；係數表引自 ITU-Rpy itur/models/itu838.py
  [P618]  ITU-R P.618-13 (12/2017) §2.2.1.1
  [DP19]  del Portillo, Cameron, Crawley, Acta Astronautica 159 (2019) 123–135, Table 6（用戶下行）
  [D2C]   arXiv 2506.00283（Starlink Direct-to-Cell 群眾外包實測）
  [S2]    ETSI EN 302 307-1：DVB-S2 最低 MODCOD QPSK 1/4 之 Es/N0 = −2.35 dB
"""
import math
 
import numpy as np
 
C_LIGHT = 299792458.0
BOLTZ_DB = -228.6                  # 10·log10(1.380649e-23) dBW/K/Hz
 
# ---------------------------------------------------------------- [P838] 係數
_KH = ([-5.33980, -0.35351, -0.23789, -0.94158], [-0.10008, 1.26970, 0.86036, 0.64552],
       [1.13098, 0.45400, 0.15354, 0.16817], -0.18961, 0.71147)
_KV = ([-3.80595, -3.44965, -0.39902, 0.50167], [0.56934, -0.22911, 0.73042, 1.07319],
       [0.81061, 0.51059, 0.11899, 0.27195], -0.16398, 0.63297)
_AH = ([-0.14318, 0.29591, 0.32177, -5.37610, 16.1721], [1.82442, 0.77564, 0.63773, -0.96230, -3.29980],
       [-0.55187, 0.19822, 0.13164, 1.47828, 3.43990], 0.67849, -1.95537)
_AV = ([-0.07771, 0.56727, -0.20238, -48.2991, 48.5833], [2.33840, 0.95545, 1.14520, 0.791669, 0.791459],
       [-0.76284, 0.54039, 0.26809, 0.116226, 0.116479], -0.053739, 0.83433)
 
 
def _gauss_sum(f_ghz, coef):
    a, b, c, m, cc = coef
    x = math.log10(f_ghz)
    return sum(aj * math.exp(-((x - bj) / cj) ** 2) for aj, bj, cj in zip(a, b, c)) + m * x + cc
 
 
def p838_k_alpha(f_ghz, elev_deg, tau_deg=45.0):
    """回傳 (k, α)。tau=45° 為圓極化；elev 為路徑仰角。"""
    kh, kv = 10 ** _gauss_sum(f_ghz, _KH), 10 ** _gauss_sum(f_ghz, _KV)
    ah, av = _gauss_sum(f_ghz, _AH), _gauss_sum(f_ghz, _AV)
    t = math.cos(math.radians(elev_deg)) ** 2 * math.cos(math.radians(2 * tau_deg))
    k = (kh + kv + (kh - kv) * t) / 2.0
    alpha = (kh * ah + kv * av + (kh * ah - kv * av) * t) / (2.0 * k)
    return k, alpha
 
 
def fspl_db(d_km, f_ghz):
    return 20.0 * np.log10(4.0 * math.pi * np.asarray(d_km) * 1e3 * f_ghz * 1e9 / C_LIGHT)
 
 
def rain_attenuation_db(rain_mmh, elev_deg, f_ghz, lat_deg, h_rain_km, h_station_km=0.0, tau_deg=45.0):
    """[P618] §2.2.1.1 步驟 2–10，代入瞬時雨量 R（mm/h）。可接受 R 陣列（仰角為純量）。"""
    R = np.asarray(rain_mmh, dtype=float)
    th = math.radians(max(elev_deg, 5.0))
    dh = max(h_rain_km - h_station_km, 0.0)
    if dh == 0.0:
        return np.zeros_like(R)
    k, a = p838_k_alpha(f_ghz, elev_deg, tau_deg)
    gamma = k * np.power(R, a)                                       # 步驟 5：比衰減 dB/km
    Ls = dh / math.sin(th)                                           # 步驟 2：雨層下斜路徑長
    LG = Ls * math.cos(th)                                           # 步驟 3：水平投影
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 1.0 / (1.0 + 0.78 * np.sqrt(LG * gamma / f_ghz) - 0.38 * (1.0 - math.exp(-2.0 * LG)))   # 步驟 6
        zeta = np.degrees(np.arctan(dh / (LG * r)))                  # 步驟 7
        LR = np.where(zeta > math.degrees(th), LG * r / math.cos(th), dh / math.sin(th))
        chi = 36.0 - abs(lat_deg) if abs(lat_deg) < 36.0 else 0.0
        nu = 1.0 / (1.0 + math.sqrt(math.sin(th)) * (31.0 * (1.0 - np.exp(-(math.degrees(th) / (1.0 + chi))))
                                                      * np.sqrt(LR * gamma) / f_ghz ** 2 - 0.45))  # 步驟 8
        A = gamma * LR * nu                                          # 步驟 9–10
    return np.where(R > 0, np.nan_to_num(A), 0.0)
 
 
def cn_db(eirp_dbw, g_rx_dbi, t_sys_k, bw_hz, fspl, l_atm_db=0.0, a_rain_db=0.0):
    return eirp_dbw + g_rx_dbi - fspl - l_atm_db - a_rain_db - (BOLTZ_DB + 10 * math.log10(t_sys_k) + 10 * math.log10(bw_hz))
 
 
def spectral_eff(snr_db, a=0.75, b=1.25, eta_max=5.74):
    snr = 10.0 ** (np.asarray(snr_db) / 10.0)
    return np.minimum(a * np.log2(1.0 + snr / b), eta_max)