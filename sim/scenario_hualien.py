#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scenario_hualien.py — 花蓮颱風韌性情境模擬器（AETHER-LINK 穹頂鏈 M1）
 
模擬 72 小時颱風事件中，三家匿名電信（A/B/C）基地台的停電、電池耗盡、土石流毀損與復原，
以及各物理觀測者（基地台心跳、SAR、光學、GNSS-R、UAV-ISAC、夜光）在何時、看到什麼。
 
設計原則（承襲 generate_dataset.py）
  1. CRN：每個隨機元件使用獨立且固定的亂數流（np.random.Generator(PCG64(seed, stream))），
     新增元件不會改變其他元件的抽樣序列；不同判定政策共用同一組世界。
  2. 真值隔離：eval_only_truth.json 僅供評估，預言機輸入檔（observations.json）不得含真值欄位。
  3. 所有輸出為嚴格 JSON（allow_nan=False），觀測紀錄符合 schemas/oracle_observation.v1.json。
 
模型層級說明（誠實標示）
  - 地形：以海岸線距離建構的高程/坡度代理模型（正式版改用內政部 20 m DEM）。
  - 颱風：移動 Rankine 渦旋風場 + 地形增強雨量（正式版改用中央氣象署格點資料）。
  - 基地台：依人口密度代理抽樣的合成站點；電信以 A/B/C 匿名，不代表任何真實業者。
  - SAR 變化：雙極化 [ΔVV, ΔVH] 後向散射變化，含多視 speckle 協方差與濕土全域偏移（常見混淆因子）。
  - 夜光：VIIRS DNB 類夜間燈光比值，用來查核「區域是否仍停電」，受雲遮影響。
  - 欺詐情境：電信 C 在無實體損毀的網格「假裝停機」，以詐領參數型補償（交易所必須能擋下）。
 
執行：python3 sim/scenario_hualien.py            （預設修復模型 danas2025）
      python3 sim/scenario_hualien.py --restore v1（重現首版 S9/S10 結果）
輸出：out/scenario/{world.json, observations.json, eval_only_truth.json}
"""
from __future__ import annotations
 
import json
import math
import os
import sys
from typing import Dict, List
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "zk"))
import fqs  # noqa: E402
 
# ---------------------------------------------------------------- 情境常數
MASTER_SEED = 20261009
T_EPOCH0 = 1_783_000_800          # 情境起點 UNIX 秒（示意）
DT_MIN = 10
HOURS = 72
NSTEP = HOURS * 60 // DT_MIN
 
# 網格範圍以「整數格號」定義（避免浮點等差數列多算一格）：0.01° 一格，約 1.11 km（南北）× 1.02 km（東西）
LAT_IDX = (2390, 2421)            # 北緯 23.90°–24.21°，31 列（花蓮市—新城—太魯閣口）
LON_IDX = (12145, 12170)          # 東經 121.45°–121.70°，25 行
GRID = 0.01
LAT0, LAT1 = LAT_IDX[0] * GRID, LAT_IDX[1] * GRID
LON0, LON1 = LON_IDX[0] * GRID, LON_IDX[1] * GRID
 
CARRIERS = ["A", "B", "C"]
SITES_PER_CARRIER = {"A": 60, "B": 45, "C": 50}           # 假設值
BATTERY_MEAN_H = {"A": 4.0, "B": 3.0, "C": 3.0}            # 假設值
HARDENED_FRACTION = {"A": 0.15, "B": 0.08, "C": 0.08}      # 強化站（72 h 備援電力）比例，假設值
COVER_RADIUS_DEG = 0.02
 
# 颱風（示意參數）
TY_VMAX = 48.0          # m/s
TY_RMAX_KM = 40.0
TY_LANDFALL_H = 10.0
TY_LANDFALL = (23.98, 121.62)
TY_SPEED_KMH = 20.0
TY_HEADING_DEG = 300.0  # 由東南往西北
 
# 觀測者排程（情境起點 h0 = 第 1 天當地時間 10:00）
SAR_PASS_H = 30.0       # 災後第一個 SAR 過境：第 2 天 16:00（示意；SAR 不需日照，晝夜皆可成像）
OPT_PASS_H = 24.5       # Sentinel-2 過境：第 2 天 10:30（光學需日照，只在上午過境；颱風後雲量高）
GNSSR_PERIOD_H = 1.5    # GNSS-R 海面鏡面反射點更新間隔
UAV_START_H = 24.0      # 風速降到安全值後才起飛
UAV_CELLS_PER_H = 12
UAV_BASE = (24.02, 121.62)  # 花蓮機場一帶
# 夜光衛星（VIIRS DNB 類）：每晚約 01:30 過境；情境起點為當地 10:00 → 過境於 h15.5、39.5、63.5
NIGHT_PASS_H = [15.5, 39.5, 63.5]
NIGHT_CLOUD_MEAN = [0.95, 0.45, 0.25]   # 颱風當晚幾乎全雲遮，之後逐漸放晴
NIGHT_MIN_POP = 0.03                     # 有人居住（有燈光）的網格才有夜光訊號
 
# 修復模型（2026-10-13 起預設 danas2025；v1 保留以重現 S9/S10 首版結果）
#   v1        市電：中斷後 U(14, 40) h 恢復；實體毀損：U(30, 60) h 修復；基地台隨市電恢復（首版假設）
#   danas2025 由 sim/calibrate_restoration.py 以丹娜絲官方數字校準（cases/danas/telecom_timeline.json）：
#             市電：中斷後 F_p + Exp(τ_p) h 恢復——以 4 個「停電戶」時點擬合（過度決定）
#             站台：停機後另需 Weibull(λ_s, k_s) h 的站台搶修（回程線路、設備、人力），恢復時刻 = max(市電恢復, 停機 + 搶修)
#                   ——以 2 個「基地台待修」時點＋2 個不等式約束擬合（105 h 仍有部分待修；約 228 h 修復逾九成）
#                   指數分布尾巴過短（擬合後 60 h 僅 14%，真實 27%），故改用可表達長尾的 Weibull
#             實體毀損：沿用 v1
#   證據：丹娜絲登陸後 60 h，電力剩 9% 未恢復、基地台剩 27% 待修——基地台不隨市電即時恢復，首版假設不成立。
#   CRN：市電與毀損沿用同一組均勻亂數（反函數轉換）；站台搶修使用新的獨立亂數流 rng(7)，不影響既有抽樣。
POWER_FLOOR_H, POWER_TAU_H = 0.6, 17.5            # danas2025 擬合值（見 calibrate_restoration.py 自我檢查）
SITE_LAMBDA_H, SITE_SHAPE = 14.5, 0.29
RESTORE_MODELS = {
    "v1": {"power": ("uniform", 14.0, 26.0), "repair": ("uniform", 30.0, 30.0), "site": None},
    "danas2025": {"power": ("floor_exp", POWER_FLOOR_H, POWER_TAU_H), "repair": ("uniform", 30.0, 30.0),
                  "site": ("weibull", SITE_LAMBDA_H, SITE_SHAPE)},
}
RESTORE_MODEL = "danas2025"
 
# 欺詐情境
FRAUD_CARRIER = "C"
FRAUD_START_H = 30.0
FRAUD_END_H = 60.0
FRAUD_SITES = 15
 
 
def rng(stream: int) -> np.random.Generator:
    """CRN：每個元件固定的獨立亂數流"""
    return np.random.Generator(np.random.PCG64([MASTER_SEED, stream]))
 
 
# ---------------------------------------------------------------- 地理代理模型
def coast_lon(lat):
    return 121.60 + 0.25 * (lat - 23.90)
 
 
def elevation_m(lat, lon):
    """海岸線以西為陸地：沿海平原約 5–20 m，平原以西山地陡升至約 2,800 m；海面回傳 −1"""
    d = coast_lon(lat) - lon                     # 往內陸的經度距離（> 0 為陸地）
    plain = 0.05 * np.exp(-((lat - 24.0) / 0.06) ** 2)   # 花蓮市一帶有較寬平原（最寬約 0.05° ≈ 5 km）
    x = np.clip(d - plain, 0, None)
    land_elev = 5.0 + 15.0 * np.clip(d, 0, None) / 0.05 + 2800.0 * (1 - np.exp(-x / 0.05))
    return np.where(d <= 0, -1.0, land_elev)
 
 
def slope_proxy(lat, lon):
    e = 1e-3
    gx = (elevation_m(lat, lon + e) - elevation_m(lat, lon - e)) / (2 * e * 101_000)
    gy = (elevation_m(lat + e, lon) - elevation_m(lat - e, lon)) / (2 * e * 111_000)
    return np.hypot(gx, gy)
 
 
def pop_density(lat, lon):
    city = np.exp(-(((lat - 23.99) / 0.03) ** 2 + ((lon - 121.60) / 0.025) ** 2))
    xc = 0.35 * np.exp(-(((lat - 24.13) / 0.02) ** 2 + ((lon - 121.652) / 0.008) ** 2))   # 新城（沿海狹長聚落）
    return city + xc + 0.02
 
 
def km_between(a_lat, a_lon, b_lat, b_lon):
    dy = (a_lat - b_lat) * 111.0
    dx = (a_lon - b_lon) * 111.0 * math.cos(math.radians(24.0))
    return np.hypot(dx, dy)
 
 
# ---------------------------------------------------------------- 颱風
def typhoon_center(t_h):
    d_km = (t_h - TY_LANDFALL_H) * TY_SPEED_KMH
    hd = math.radians(TY_HEADING_DEG)
    dlat = d_km * math.cos(hd) / 111.0
    dlon = d_km * math.sin(hd) / (111.0 * math.cos(math.radians(24.0)))
    return TY_LANDFALL[0] + dlat, TY_LANDFALL[1] + dlon
 
 
def wind_ms(lat, lon, t_h):
    c = typhoon_center(t_h)
    r = km_between(lat, lon, c[0], c[1]) + 1e-6
    v = np.where(r < TY_RMAX_KM, TY_VMAX * r / TY_RMAX_KM, TY_VMAX * (TY_RMAX_KM / r) ** 0.6)
    over_land = elevation_m(lat, lon) > 0
    return v * np.where(over_land, 0.8, 1.0)     # 陸地摩擦減弱
 
 
def rain_mm_h(lat, lon, t_h):
    w = wind_ms(lat, lon, t_h)
    oro = 1.0 + np.clip(elevation_m(lat, lon), 0, None) / 1200.0   # 地形抬升增強
    return np.clip(w - 12.0, 0, None) * 1.2 * oro
 
 
# ---------------------------------------------------------------- 世界建構
def build_world():
    lats = np.round((np.arange(*LAT_IDX) + 0.5) * GRID, 4)     # 每格中心點
    lons = np.round((np.arange(*LON_IDX) + 0.5) * GRID, 4)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    land = elevation_m(LA, LO) > 0
    cells = []
    for i in range(LA.shape[0]):
        for j in range(LA.shape[1]):
            cells.append({
                "cell_id": fqs.cell_id(LA[i, j], LO[i, j]),
                "lat": float(LA[i, j]), "lon": float(LO[i, j]),
                "land": bool(land[i, j]),
                "elev_m": round(float(max(elevation_m(LA[i, j], LO[i, j]), -1.0)), 1),
                "slope": round(float(slope_proxy(LA[i, j], LO[i, j])), 4),
                "pop": round(float(pop_density(LA[i, j], LO[i, j])), 4),
            })
    # 基地台：依人口密度抽樣於陸地
    g = rng(1)
    land_cells = [c for c in cells if c["land"]]
    w = np.array([c["pop"] for c in land_cells]); w = w / w.sum()
    sites = []
    for car in CARRIERS:
        idx = g.choice(len(land_cells), size=SITES_PER_CARRIER[car], replace=True, p=w)
        for k, ci in enumerate(idx):
            c = land_cells[ci]
            hardened = bool(g.random() < HARDENED_FRACTION[car])
            sites.append({
                "site_id": "%s-%03d" % (car, k), "carrier": car,
                "lat": round(c["lat"] + g.uniform(-0.004, 0.004), 5),
                "lon": round(c["lon"] + g.uniform(-0.004, 0.004), 5),
                "hardened": hardened,
                "battery_h": 72.0 if hardened else round(float(g.gamma(4.0, BATTERY_MEAN_H[car] / 4.0)), 2),
            })
    return cells, sites
 
 
# ---------------------------------------------------------------- 物理演化（真值）
def draw_duration(u, spec):
    """反函數轉換：uniform (a, b) → a + b·u；floor_exp (F, τ) → F − τ·ln(1 − u)；
    weibull (λ, k) → λ·(−ln(1 − u))^(1/k)（k < 1 為長尾，可靠度工程常用的修復時間分布）。"""
    kind, a, b = spec
    if kind == "uniform":
        return a + b * u
    if kind == "floor_exp":
        return a - b * np.log1p(-u)
    return a * (-np.log1p(-u)) ** (1.0 / b)
 
 
def site_events(cells, sites, W, ls_time, t_h):
    """每站的事件時刻（與修復模型無關）：市電中斷、電池耗盡、實體毀損，以及修復時間用的均勻亂數。"""
    g = rng(3)
    cell_index = {c["cell_id"]: n for n, c in enumerate(cells)}
    s_cell = np.array([cell_index[fqs.cell_id(s["lat"], s["lon"])] for s in sites])
    grid_fail_ws = g.uniform(30.0, 46.0, size=len(sites))          # 市電中斷風速門檻
    u_power = g.random(size=len(sites))                            # 市電恢復時間的均勻亂數（抽樣次數與首版相同）
    wind_destroy_ws = g.uniform(55.0, 75.0, size=len(sites))       # 強風直接毀損門檻
    u_repair = g.random(size=len(sites))                           # 實體修復時間的均勻亂數
 
    def first_time(mask):
        k = np.argmax(mask, axis=0)
        return np.where(mask.any(axis=0), t_h[k], np.inf)
    Ws = W[:, s_cell]                                              # [T, S] 各站所在網格風速
    t_grid = first_time(Ws > grid_fail_ws)
    t_destroy = np.minimum(ls_time[s_cell], first_time(Ws > wind_destroy_ws))
    battery = np.array([s["battery_h"] for s in sites])
    u_site = rng(7).random(size=len(sites))                       # 站台搶修時間（新獨立亂數流）
    return {"s_cell": s_cell, "t_grid": t_grid, "t_batt_out": t_grid + battery, "t_destroy": t_destroy,
            "u_power": u_power, "u_repair": u_repair, "u_site": u_site}
 
 
def site_status(ev, t_h, restore=RESTORE_MODEL, power_spec=None, site_spec=None, with_cause=True):
    """依修復模型回傳 (up, grid_down, cause)，形狀 [T, S]。
    power_spec／site_spec 可覆寫市電／站台搶修模型（校準用）；with_cause=False 時 cause 為 None。
    cause="power" 表示停機起因於停電（電池耗盡），其恢復可能還在等站台搶修。"""
    m = RESTORE_MODELS[restore]
    t_power_back = ev["t_grid"] + draw_duration(ev["u_power"], power_spec or m["power"])
    t_repaired = ev["t_destroy"] + draw_duration(ev["u_repair"], m["repair"])
    site = site_spec or m["site"]
    if site is None:
        t_site_back = t_power_back
    else:
        # 只有「電池真的耗盡（市電在電池撐完前沒回來）」的站才需要站台搶修；
        # 市電先回來的站從未停機（區間為空）。2026-10-14 修正：先前 max() 讓這類站在電池時刻仍被判停機。
        depleted = ev["t_batt_out"] < t_power_back
        t_site_back = np.where(depleted, np.maximum(t_power_back, ev["t_batt_out"] + draw_duration(ev["u_site"], site)),
                               ev["t_batt_out"])
    T = t_h[:, None]
    grid_down = (T >= ev["t_grid"]) & (T < t_power_back)
    destroyed = (T >= ev["t_destroy"]) & (T < t_repaired)
    power = ~destroyed & (T >= ev["t_batt_out"]) & (T < t_site_back)
    cause = np.where(destroyed, "destroyed", np.where(power, "power", "")).astype(object) if with_cause else None
    return ~(destroyed | power), grid_down, cause
 
 
def simulate_truth(cells, sites, restore=RESTORE_MODEL):
    t_h = np.arange(NSTEP) * DT_MIN / 60.0
    clat = np.array([c["lat"] for c in cells]); clon = np.array([c["lon"] for c in cells])
    land = np.array([c["land"] for c in cells]); slope = np.array([c["slope"] for c in cells])
 
    # 風雨場（每 10 分鐘）
    W = np.stack([wind_ms(clat, clon, t) for t in t_h])           # [T, C]
    Rr = np.stack([rain_mm_h(clat, clon, t) for t in t_h])
    cum_rain = np.cumsum(Rr * DT_MIN / 60.0, axis=0)
 
    # 土石流：累積雨量 × 坡度敏感度 超過網格門檻（CRN 抽樣）即發生
    g = rng(2)
    thr = g.lognormal(mean=math.log(520.0), sigma=0.30, size=len(cells))
    suscept = np.clip(slope / 0.35, 0, 1.6)
    ls_time = np.full(len(cells), np.inf)
    for k in range(NSTEP):
        hit = land & np.isinf(ls_time) & (cum_rain[k] * suscept > thr)
        ls_time[hit] = t_h[k]
 
    # 基地台狀態
    ev = site_events(cells, sites, W, ls_time, t_h)
    up, grid_down, cause = site_status(ev, t_h, restore)
 
    # 服務中斷（每電信、每網格）：涵蓋該網格的本家站全部停機 = 該電信用戶失聯
    cover = []  # cover[ci] = list of site idx
    for ci, c in enumerate(cells):
        d = np.hypot(np.array([s["lat"] for s in sites]) - c["lat"], np.array([s["lon"] for s in sites]) - c["lon"])
        cover.append(np.where(d <= COVER_RADIUS_DEG)[0])
    return {
        "t_h": t_h, "W": W, "R": Rr, "cum_rain": cum_rain, "ls_time": ls_time, "events": ev,
        "site_up": up, "site_cause": cause, "site_cell": ev["s_cell"], "cover": cover, "grid_down": grid_down,
    }
 
 
def carrier_outage(truth, sites, cells, site_up=None):
    """回傳 out[car]: [T, C] bool；該網格有本家覆蓋且全部停機"""
    up = truth["site_up"] if site_up is None else site_up
    car_of = np.array([s["carrier"] for s in sites])
    out = {}
    for car in CARRIERS:
        m = np.zeros((NSTEP, len(cells)), dtype=bool)
        for ci in range(len(cells)):
            idx = [i for i in truth["cover"][ci] if car_of[i] == car]
            if idx and cells[ci]["land"]:
                m[:, ci] = ~up[:, idx].any(axis=1)
        out[car] = m
    return out
 
 
# ---------------------------------------------------------------- 觀測者
def obs_record(**kw):
    r = {"schema": "oracle_observation.v1"}
    r.update(kw)
    return r
 
 
def observe(cells, sites, truth):
    t_h = truth["t_h"]
    obs: List[Dict] = []
    land = np.array([c["land"] for c in cells])
    damaged_at = lambda ci, t: truth["ls_time"][ci] <= t  # noqa: E731
 
    # (1) 基地台心跳：電信自報（含欺詐：C 電信在指定站點謊報停機）
    g = rng(4)
    reported_up = truth["site_up"].copy()
    fraud_pool = [n for n, s in enumerate(sites) if s["carrier"] == FRAUD_CARRIER]
    fraud_sites = list(g.choice(fraud_pool, size=FRAUD_SITES, replace=False))
    k0, k1 = int(FRAUD_START_H * 60 / DT_MIN), int(FRAUD_END_H * 60 / DT_MIN)
    for n in fraud_sites:
        reported_up[k0:k1, n] = False
    for n, s in enumerate(sites):
        prev = True
        for k in range(NSTEP):
            cur = bool(reported_up[k, n])
            if cur != prev:
                obs.append(obs_record(
                    obs_id="hb-%s-%d" % (s["site_id"], k), modality="bts_heartbeat", source_id="BTS-" + s["site_id"],
                    t_s=T_EPOCH0 + k * DT_MIN * 60, cell_id=fqs.cell_id(s["lat"], s["lon"]),
                    feature={"name": "heartbeat_gap_s", "value": 0.0 if cur else 900.0, "sigma": 60.0},
                    quality={"valid": True, "reason": "self_reported_by_carrier_" + s["carrier"]}))
            prev = cur
 
    # (2) SAR：災前參考 vs 災後過境的雙極化後向散射變化 [ΔVV, ΔVH]（dB）
    g = rng(5)
    S_speckle = np.array([[0.45 ** 2, 0.3 * 0.45 * 0.60], [0.3 * 0.45 * 0.60, 0.60 ** 2]])
    L = np.linalg.cholesky(S_speckle)
    wet_bias = np.array([0.35, 0.25])                 # 颱風後土壤濕度造成的全域 VV/VH 上升
    k_sar = int(SAR_PASS_H * 60 / DT_MIN)
    for ci, c in enumerate(cells):
        z = L @ g.standard_normal(2)
        u = g.random()
        if not c["land"]:
            continue
        mu = wet_bias.copy()
        if damaged_at(ci, SAR_PASS_H):
            # 植被崩落 → 體散射下降，VH 降幅大於 VV（並有個體差異）
            mu = mu + np.array([-1.6, -3.2]) * (0.6 + 0.8 * u)
        d = mu + z
        obs.append(obs_record(
            obs_id="s1-%s" % c["cell_id"], modality="sar", source_id="S1A",
            t_s=T_EPOCH0 + k_sar * DT_MIN * 60, cell_id=c["cell_id"],
            anchor_llh=[c["lat"], c["lon"], c["elev_m"]],
            change_vec=[round(float(d[0]), 4), round(float(d[1]), 4)],
            change_cov=[[round(float(S_speckle[0, 0]), 5), round(float(S_speckle[0, 1]), 5)],
                       [round(float(S_speckle[1, 0]), 5), round(float(S_speckle[1, 1]), 5)]],
            feature={"name": "sar_backscatter_change_db", "value": round(float(d[1]), 4), "baseline": 0.0, "sigma": 0.6},
            quality={"valid": True, "reason": "dual_pol_change_vector_vv_vh_db", "incidence_deg": 39.0}))
 
    # (3) 光學：颱風後雲量高，多數無效
    g = rng(6)
    k_opt = int(OPT_PASS_H * 60 / DT_MIN)
    for ci, c in enumerate(cells):
        cf = float(np.clip(g.normal(0.85, 0.12), 0, 1)); z = g.standard_normal()
        if not c["land"]:
            continue
        valid = cf < 0.6
        drop = (0.25 if damaged_at(ci, OPT_PASS_H) else 0.0) + 0.05 * z
        obs.append(obs_record(
            obs_id="s2-%s" % c["cell_id"], modality="optical", source_id="S2B",
            t_s=T_EPOCH0 + k_opt * DT_MIN * 60, cell_id=c["cell_id"],
            feature={"name": "optical_ndvi_drop", "value": round(float(drop), 4), "baseline": 0.0, "sigma": 0.05},
            quality={"valid": bool(valid), "reason": "clear" if valid else "cloud", "cloud_fraction": round(cf, 3)}))
 
    # (4) GNSS-R：近岸海面風速（以 σ0 代理）—提供颱風強度的獨立證據
    g = rng(7)
    sea = [c for c in cells if not c["land"]]
    for k in range(0, NSTEP, int(GNSSR_PERIOD_H * 60 / DT_MIN)):
        for c in g.choice(len(sea), size=6, replace=False):
            cc = sea[c]
            w = float(wind_ms(cc["lat"], cc["lon"], truth["t_h"][k]))
            sigma0 = 14.0 - 0.18 * w + g.normal(0, 0.6)      # 風越大，海面越粗糙，鏡面反射 σ0 越低
            obs.append(obs_record(
                obs_id="gr-%d-%s" % (k, cc["cell_id"]), modality="gnssr", source_id="TRITON",
                t_s=T_EPOCH0 + k * DT_MIN * 60, cell_id=cc["cell_id"],
                feature={"name": "gnssr_sigma0_db", "value": round(sigma0, 3), "baseline": 14.0, "sigma": 0.6},
                quality={"valid": True, "reason": "ocean_specular_point"}))
 
    # (5) UAV-ISAC：風速安全後起飛，依「有停機回報」的網格由近而遠巡檢
    g = rng(8)
    reported_cells = set()
    for o in obs:
        if o["modality"] == "bts_heartbeat" and o["feature"]["value"] > 0:
            reported_cells.add(o["cell_id"])
    order = sorted([c for c in cells if c["land"] and c["cell_id"] in reported_cells],
                   key=lambda c: km_between(c["lat"], c["lon"], *UAV_BASE))
    for n, c in enumerate(order):
        t_visit = UAV_START_H + n / UAV_CELLS_PER_H
        if t_visit >= HOURS:
            break
        ci = next(i for i, cc in enumerate(cells) if cc["cell_id"] == c["cell_id"])
        dmg = damaged_at(ci, t_visit)
        u = g.random()
        detected = (u < 0.92) if dmg else (u < 0.03)
        k = int(t_visit * 60 / DT_MIN)
        obs.append(obs_record(
            obs_id="uav-%s" % c["cell_id"], modality="uav_isac", source_id="UAV-07",
            t_s=T_EPOCH0 + k * DT_MIN * 60, cell_id=c["cell_id"],
            feature={"name": "uav_terrain_anomaly", "value": 1.0 if detected else 0.0, "sigma": 0.1},
            quality={"valid": True, "reason": "isac_terrain_and_site_scan"}))
 
    # (6) 夜光衛星：區域市電是否仍中斷（燈光相對災前基準的比值），受雲遮影響
    g = rng(9)
    slat = np.array([s["lat"] for s in sites]); slon = np.array([s["lon"] for s in sites])
    for p, th in enumerate(NIGHT_PASS_H):
        k = int(th * 60 / DT_MIN)
        for ci, c in enumerate(cells):
            cf = float(np.clip(g.normal(NIGHT_CLOUD_MEAN[p], 0.15), 0, 1)); z = g.standard_normal()
            if not c["land"] or c["pop"] < NIGHT_MIN_POP:
                continue
            near = np.argsort(np.hypot(slat - c["lat"], slon - c["lon"]))[:3]   # 區域電網以鄰近站點代理
            dark = truth["grid_down"][k, near].mean() >= 0.5
            ratio = (0.15 if dark else 1.0) + 0.08 * z
            obs.append(obs_record(
                obs_id="nl-%d-%s" % (p, c["cell_id"]), modality="night_lights", source_id="VIIRS-DNB",
                t_s=T_EPOCH0 + k * DT_MIN * 60, cell_id=c["cell_id"],
                feature={"name": "night_light_ratio", "value": round(float(ratio), 4), "baseline": 1.0, "sigma": 0.08},
                quality={"valid": bool(cf < 0.6), "reason": "clear" if cf < 0.6 else "cloud", "cloud_fraction": round(cf, 3)}))
 
    obs.sort(key=lambda o: (o["t_s"], o["obs_id"]))
    return obs, fraud_sites
 
 
def main():
    restore = sys.argv[sys.argv.index("--restore") + 1] if "--restore" in sys.argv else RESTORE_MODEL
    assert restore in RESTORE_MODELS, "未知的修復模型：%s" % restore
    cells, sites = build_world()
    truth = simulate_truth(cells, sites, restore)
    obs, fraud_sites = observe(cells, sites, truth)
    out_true = carrier_outage(truth, sites, cells)
 
    od = os.path.join(ROOT, "out", "scenario")
    os.makedirs(od, exist_ok=True)
 
    def dump(name, obj):
        txt = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        with open(os.path.join(od, name), "w", encoding="utf-8") as f:
            f.write(txt)
 
    hourly = list(range(0, NSTEP, 60 // DT_MIN))
    dump("world.json", {
        "t_epoch0": T_EPOCH0, "dt_min": DT_MIN, "hours": HOURS, "grid_deg": GRID,
        "bbox": [round(LAT0, 2), round(LON0, 2), round(LAT1, 2), round(LON1, 2)], "cells": cells, "sites": sites, "carriers": CARRIERS,
        "typhoon_track": [list(map(lambda v: round(v, 4), typhoon_center(t))) for t in range(HOURS + 1)],
        "schedule": {"sar_pass_h": SAR_PASS_H, "opt_pass_h": OPT_PASS_H, "uav_start_h": UAV_START_H},
        "wind_hourly": [[round(float(x), 1) for x in truth["W"][k]] for k in hourly],
        **({} if restore == "v1" else {"restore_model": {"name": restore, **RESTORE_MODELS[restore]}}),
    })
    dump("observations.json", obs)
    ls = truth["ls_time"]
    dump("eval_only_truth.json", {
        "landslide_time_h": [None if math.isinf(x) else round(float(x), 3) for x in ls],
        "fraud": {"carrier": FRAUD_CARRIER, "sites": [sites[n]["site_id"] for n in fraud_sites],
                  "start_h": FRAUD_START_H, "end_h": FRAUD_END_H},
        "carrier_outage_hourly": {car: [np.where(out_true[car][k])[0].tolist() for k in hourly] for car in CARRIERS},
        "site_up_hourly": [truth["site_up"][k].astype(int).tolist() for k in hourly],
        "site_cause_hourly": [list(truth["site_cause"][k]) for k in hourly],
        "site_grid_down_hourly": [truth["grid_down"][k].astype(int).tolist() for k in hourly],
    })
 
    # 摘要
    n_land = sum(c["land"] for c in cells)
    n_ls = int(np.isfinite(ls).sum())
    peak = {car: int(out_true[car].sum(axis=1).max()) for car in CARRIERS}
    down_peak = int((~truth["site_up"]).sum(axis=1).max())
    by_mod = {}
    for o in obs:
        by_mod[o["modality"]] = by_mod.get(o["modality"], 0) + 1
    print("grid %d x %d cells of 0.01 deg (~1.11 km N-S x 1.02 km E-W) = %d cells (land %d)  sites=%d  landslide cells=%d"
          % (LAT_IDX[1] - LAT_IDX[0], LON_IDX[1] - LON_IDX[0], len(cells), n_land, len(sites), n_ls))
    print("peak sites down=%d / %d ; peak outage cells per carrier=%s" % (down_peak, len(sites), peak))
    print("observations:", by_mod)
    print("fraud: carrier %s fakes %d sites from h%.0f to h%.0f" % (FRAUD_CARRIER, len(fraud_sites), FRAUD_START_H, FRAUD_END_H))
    print("restore model: %s power=%s site=%s" % (restore, RESTORE_MODELS[restore]["power"], RESTORE_MODELS[restore]["site"]))
    # 真值隔離檢查
    leak = {"landslide_time_h", "site_up_hourly", "fraud", "carrier_outage_hourly", "site_grid_down_hourly"}
    keys = set()
    for o in obs:
        keys |= set(o.keys())
    assert not (keys & leak), "truth leaked into observations"
    print("[self-check] observations contain no truth fields")
    try:
        from jsonschema import Draft202012Validator
        with open(os.path.join(ROOT, "schemas", "oracle_observation.v1.json"), encoding="utf-8") as f:
            v = Draft202012Validator(json.load(f))
        bad = sum(1 for o in obs if any(True for _ in v.iter_errors(o)))
        assert bad == 0, "%d observations violate oracle_observation.v1" % bad
        print("[self-check] all %d observations conform to oracle_observation.v1" % len(obs))
    except ImportError:
        print("[self-check] jsonschema not installed; schema check skipped")
 
 
if __name__ == "__main__":
    main()