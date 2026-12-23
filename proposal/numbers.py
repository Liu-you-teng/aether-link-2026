#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
numbers.py — 構想書數字登錄表（唯一真理來源）

構想書內文以 {{key}} 引用此表，組版程式自動代入；任何數字都不手抄。
每一筆標明：顯示文字、數值、資料類型、來源步驟，以及（若有）實驗輸出檔與 JSON 路徑。

資料類型
  真實   官方報告、Sentinel-1、TLE、市場價格等外部真實資料
  實測   本隊程式在實驗室電腦上的實際執行結果（測試、證明、鏈上燃料）
  模擬   以真實資料校準之情境模擬的結果
  假設   參數假設（附敏感度分析）

執行
  python3 proposal/numbers.py            匯出 proposal/build/numbers.json（組版用）
  python3 proposal/numbers.py --check    在實驗室電腦上逐筆比對 out/ 的實驗輸出，找出不一致
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# (key, 顯示, 數值, 類型, 來源步驟, 檔案, JSON 路徑, 容差)
N = [
    # ---------------- 丹娜絲真實資料（cases/danas/telecom_timeline.json、hazard_facts.json）
    ("danas_landfall", "2025 年 7 月 6 日 23:40", None, "真實", "R06/EY", None, None, None),
    ("danas_bs_21h", "1,357", 1357, "真實", "R09", None, None, None),
    ("danas_bs_pending_21h", "826", 826, "真實", "R09", None, None, None),
    ("danas_bs_pending_21h_pct", "61%", 0.61, "真實", "R09", None, None, None),
    ("danas_bs_60h", "1,360", 1360, "真實", "EY", None, None, None),
    ("danas_bs_pending_60h", "373", 373, "真實", "EY", None, None, None),
    ("danas_bs_pending_60h_pct", "27%", 0.274, "真實", "EY", None, None, None),
    ("danas_power_pending_60h_pct", "9%", 0.09, "真實", "EY", None, None, None),
    ("danas_bs_half_life", "約 34 小時", 33.9, "真實", "inspect_telecom", None, None, None),
    ("danas_chianan_bs", "1,293", 1293, "真實", "iThome", None, None, None),
    ("danas_chianan_pct", "95%", 0.95, "真實", "iThome", None, None, None),
    ("danas_cow", "10", 10, "真實", "P0710", None, None, None),
    ("danas_oneweb_trucks", "22", 22, "真實", "P0710", None, None, None),
    ("danas_roaming_delay", "約一個月後（2025 年 8 月）", None, "真實", "iThome", None, None, None),
    ("danas_flood_points", "210", 210, "真實", "R09/EY", None, None, None),
    ("danas_agri_loss", "約 15.99 億元", 1598620000, "真實", "EY", None, None, None),
    ("danas_agri_chiayi", "6.04 億元", 603610000, "真實", "EY", None, None, None),
    ("ncc_rule", "單一鄉鎮內業者基地台受損 ≥ 20% 且超過 5 座，且 3 日內修復未達 90%", None, "真實", "CNA 2025-10-27", None, None, None),
    # ---------------- S9 情境與校準
    ("s9_cells", "775", 775, "模擬", "S9", None, None, None),
    ("s9_land", "585", 585, "模擬", "S9", None, None, None),
    ("s9_sites", "155", 155, "模擬", "S9", None, None, None),
    ("s9_obs", "1,927", 1927, "模擬", "S9", None, None, None),
    ("cal_power_floor", "0.6 小時", 0.6, "實測", "S9-cal", "out/scenario/restore_calibration.json", "power.floor_h", 1e-6),
    ("cal_power_tau", "17.5 小時", 17.5, "實測", "S9-cal", "out/scenario/restore_calibration.json", "power.tau_h", 1e-6),
    ("cal_site_lambda", "14.5 小時", 14.5, "實測", "S9-cal", "out/scenario/restore_calibration.json", "site.weibull_lambda_h", 1e-6),
    ("cal_site_k", "0.29", 0.29, "實測", "S9-cal", "out/scenario/restore_calibration.json", "site.weibull_shape", 1e-6),
    ("cal_r09_model", "60.7%", 0.607, "模擬", "S9-cal", None, None, None),
    ("cal_ey_model", "25.0%", 0.250, "模擬", "S9-cal", None, None, None),
    ("cal_poweronly_21h", "48.0%", 0.48, "模擬", "S9-cal", None, None, None),
    ("cal_poweronly_60h", "6.0%", 0.06, "模擬", "S9-cal", None, None, None),
    # ---------------- S10 判災
    ("p0_recall", "68.76%", 0.6876, "模擬", "S10", "out/dec/metrics.json", "policies.P0_manual.legit_recall", 1e-4),
    ("p0_latency", "22.94 小時", 22.94, "模擬", "S10", "out/dec/metrics.json", "policies.P0_manual.mean_authorization_latency_h", 0.01),
    ("p1_fraud", "100%", 1.0, "模擬", "S10", "out/dec/metrics.json", "policies.P1_self_report.fraud_acceptance", 1e-4),
    ("p2_recall", "95.37%", 0.9537, "模擬", "S10", "out/dec/metrics.json", "policies.P2_aether.legit_recall", 1e-4),
    ("p2_fraud", "1.12%", 0.0112, "模擬", "S10", "out/dec/metrics.json", "policies.P2_aether.fraud_acceptance", 1e-4),
    ("dmg_detected", "58", 58, "模擬", "S10", "out/dec/metrics.json", "damage_evidence.detected", 0),
    ("dmg_total", "66", 66, "模擬", "S10", "out/dec/metrics.json", "damage_evidence.landslide_cells_by_sar_pass", 0),
    # ---------------- S11 真實星座
    ("tle_oneweb", "651", 651, "真實", "D1", None, None, None),
    ("tle_starlink", "10,656", 10656, "真實", "D1", None, None, None),
    ("tle_date", "2026 年 10 月 11 日", None, "真實", "D1", None, None, None),
    ("ow_shell", "645", 645, "實測", "S11a", None, None, None),
    ("sl_shell", "10,092", 10092, "實測", "S11a", None, None, None),
    ("ow_gap55", "16.2%", 0.162, "實測", "S11b", None, None, None),
    ("ow_gap55_max", "20 分鐘", 20, "實測", "S11b", None, None, None),
    ("sl_gap55", "0.23%", 0.0023, "實測", "S11b", None, None, None),
    ("ow_vis40", "3.4", 3.38, "實測", "S11b", None, None, None),
    ("sl_vis25", "40.6", 40.55, "實測", "S11b", None, None, None),
    ("ow_avail", "80.3%", 0.8030, "模擬", "S11c", "out/comms/link_quality.json", "summary.oneweb_ku.availability", 1e-4),
    ("ow_rain_heavy", "28.0%", 0.2797, "模擬", "S11c", "out/comms/link_quality.json", "summary.oneweb_ku.rain_outage_given_sat_heavy", 1e-3),
    ("ow_rain_sens", "19.6%～35.6%", None, "模擬", "S11c", None, None, None),
    ("sl_avail", "100%", 1.0, "模擬", "S11c", "out/comms/link_quality.json", "summary.starlink_ku.availability", 1e-4),
    ("d2d_avail", "59.3%", 0.5926, "模擬", "S11c", "out/comms/link_quality.json", "summary.d2d.availability", 1e-3),
    ("ow_rate", "644 Mbps", 644.1, "模擬", "S11c", "out/comms/link_quality.json", "summary.oneweb_ku.median_rate_mbps_when_up", 1.0),
    ("sl_rate", "1,287 Mbps", 1287.4, "模擬", "S11c", "out/comms/link_quality.json", "summary.starlink_ku.median_rate_mbps_when_up", 1.0),
    ("d2d_rate", "4 Mbps", 4.0, "真實", "D2C 實測文獻", None, None, None),
    ("fspl_ow", "178.60 dB", 178.60, "實測", "S11c test", None, None, None),
    ("fspl_sl", "179.58 dB", 179.58, "實測", "S11c test", None, None, None),
    ("p838_err", "0.009%", 0.00009, "實測", "S11c test", None, None, None),
    # ---------------- S12
    ("s12_groups", "741", 741, "模擬", "S12", "out/comms/s12_results.json", "groups", 0),
    ("isolated", "62.7%", 0.627, "模擬", "S12", "out/comms/s12_results.json", "isolated_frac_of_affected", 1e-3),
    ("e1_l1", "36.6%", 0.3658, "模擬", "S12", "out/comms/s12_results.json", "E1.L1_roam.served_frac_affected", 1e-3),
    ("e1_l2", "71.4%", 0.7135, "模擬", "S12", "out/comms/s12_results.json", "E1.L2_d2d.served_frac_affected", 1e-3),
    ("e1_l3", "73.1%", 0.7314, "模擬", "S12", "out/comms/s12_results.json", "E1.L3_truck.served_frac_affected", 1e-3),
    ("e2_greedy", "1.29", 1.292, "模擬", "S12", "out/comms/s12_results.json", "E2.greedy.forced_per_needy_uh", 1e-3),
    ("e2_hyst", "1.44", 1.437, "模擬", "S12", "out/comms/s12_results.json", "E2.hysteresis.forced_per_needy_uh", 1e-3),
    ("e2_pred", "0.069", 0.069, "模擬", "S12", "out/comms/s12_results.json", "E2.predictive.forced_per_needy_uh", 1e-3),
    ("e2_cut", "94.7%", 0.947, "模擬", "S12", None, None, None),
    ("e2_served_greedy", "91.5%", 0.9151, "模擬", "S12", "out/comms/s12_results.json", "E2.greedy.served_frac_needy", 1e-3),
    ("e2_served_pred", "93.8%", 0.9377, "模擬", "S12", "out/comms/s12_results.json", "E2.predictive.served_frac_needy", 1e-3),
    ("e3_fcfs_imp", "57.4%", 0.5743, "模擬", "S12", "out/comms/s12_results.json", "E3.fcfs.d2d_impostor_share", 1e-3),
    ("e3_claim_imp", "75.0%", 0.7499, "模擬", "S12", "out/comms/s12_results.json", "E3.claimed.d2d_impostor_share", 1e-3),
    ("e3_ver_imp", "16.3%", 0.1626, "模擬", "S12", "out/comms/s12_results.json", "E3.verified.d2d_impostor_share", 1e-3),
    ("e3_nolp_imp", "55.9%", 0.5587, "模擬", "S12", "out/comms/s12_results.json", "E3.verified_noLP.d2d_impostor_share", 1e-3),
    ("e3_fcfs_waste", "16.4%", 0.1639, "模擬", "S12", "out/comms/s12_results.json", "E3.fcfs.truck_wasted_frac", 1e-3),
    ("e3_claim_waste", "39.8%", 0.3981, "模擬", "S12", "out/comms/s12_results.json", "E3.claimed.truck_wasted_frac", 1e-3),
    ("e3_ver_waste", "6.5%", 0.0654, "模擬", "S12", "out/comms/s12_results.json", "E3.verified.truck_wasted_frac", 1e-3),
    ("e3_nodec_waste", "41.2%", 0.4120, "模擬", "S12", "out/comms/s12_results.json", "E3.verified_noDEC.truck_wasted_frac", 1e-3),
    ("e3_fcfs_served", "58.3%", 0.5826, "模擬", "S12", "out/comms/s12_results.json", "E3.fcfs.served_frac_affected", 1e-3),
    ("e3_claim_served", "50.1%", 0.5008, "模擬", "S12", "out/comms/s12_results.json", "E3.claimed.served_frac_affected", 1e-3),
    ("e3_ver_served", "73.1%", 0.7314, "模擬", "S12", "out/comms/s12_results.json", "E3.verified.served_frac_affected", 1e-3),
    ("e3_jain_claim", "0.689", 0.689, "模擬", "S12", "out/comms/s12_results.json", "E3.claimed.jain_needy", 1e-3),
    ("e3_jain_ver", "0.986", 0.986, "模擬", "S12", "out/comms/s12_results.json", "E3.verified.jain_needy", 1e-3),
    ("aoi_pop", "20 萬人", 200000, "假設", "S12", "out/comms/s12_results.json", "params.aoi_pop", 0),
    # ---------------- 零知識核心（S3–S8）
    ("gate_v2", "1,066", 1066, "實測", "Gate v2", None, None, None),
    ("gate_v3", "804", 804, "實測", "Gate v3", None, None, None),
    ("gate_cut", "24.6%", 0.246, "實測", "Gate v3", None, None, None),
    ("gas_v2", "228,976", 228976, "實測", "S8", None, None, None),
    ("gas_v3", "208,779", 208779, "實測", "S8", None, None, None),
    ("lp_phone", "18.7 公尺", 18.73, "實測", "S6", "out/exp/location_proof_metrics.json", "min_spoof_m_for_99pct_detection.smartphone+fixed", 0.05),
    ("lp_node", "5.3 公尺", 5.32, "實測", "S6", "out/exp/location_proof_metrics.json", "min_spoof_m_for_99pct_detection.fixed_node+focused", 0.05),
    ("lp_honest_fr", "0.12%", 0.0012, "實測", "S6", None, None, None),
    ("s7_batch", "33/33", None, "實測", "S7", None, None, None),
    # ---------------- S13 丹娜絲真實 Sentinel-1
    ("s1_scenes", "6", 6, "真實", "D1", None, None, None),
    ("s13_noise_sd", "1.19 dB", 1.19, "實測", "S13", None, None, None),
    ("s13_td", "−3.18 dB", -3.18, "實測", "S13", "out/cases/danas_sar_change.json", "thresholds.T_d_db", 0.01),
    ("s13_vv_err", "19.2%", 0.192, "實測", "S13", "out/cases/danas_sar_change.json", "thresholds.water_classifier_candidates.asc.VV.err", 1e-3),
    ("s13_vh_err", "10.9%", 0.109, "實測", "S13", "out/cases/danas_sar_change.json", "thresholds.water_classifier_candidates.asc.VH.err", 1e-3),
    ("s13_dark", "1.67 平方公里", 1.67, "實測", "S13", "out/cases/danas_sar_change.json", "pairs.post_asc.dark_km2", 0.01),
    ("s13_dark_ratio", "7.0 倍", 7.02, "實測", "S13", "out/cases/danas_sar_change.json", "pairs.post_asc.ratio_to_noise", 0.02),
    ("s13_persist", "1.22 平方公里", 1.22, "實測", "S13", "out/cases/danas_sar_change.json", "asc_temporal.persistent_km2", 0.01),
    ("s13_transient", "0.46 平方公里", 0.46, "實測", "S13", "out/cases/danas_sar_change.json", "asc_temporal.transient_km2", 0.01),
    ("s13_recov", "2.25 平方公里", 2.25, "實測", "S13", "out/cases/danas_sar_change.json", "pairs.recov_asc.dark_km2", 0.01),
    ("s13_recov_ratio", "9.4 倍", 9.44, "實測", "S13", "out/cases/danas_sar_change.json", "pairs.recov_asc.ratio_to_noise", 0.02),
    ("s13_cells", "23", 23, "實測", "S13", "out/cases/danas_sar_change.json", "cells.post_asc.pass", 0),
    ("s13_cells_n", "197", 197, "實測", "S13", "out/cases/danas_sar_change.json", "cells.post_asc.cells_used", 0),
    ("s13_cells_ratio", "24 倍", 24.33, "實測", "S13", "out/cases/danas_sar_change.json", "cells.post_asc.ratio_to_noise", 0.05),
    ("s13_cv_fa", "0.48%", 0.0048, "實測", "S13", None, None, None),
    ("s13_zk", "16/16", None, "實測", "S13", None, None, None),
    ("s13_zk_ms", "約 0.8 秒", 0.8, "實測", "S13", None, None, None),
    # ---------------- S14 封包與鏈上
    ("pkt", "244 位元組", 244, "實測", "S14", None, None, None),
    ("pkt_raw", "372 位元組", 372, "實測", "S14", None, None, None),
    ("pkt_flips", "1,952", 1952, "實測", "S14", None, None, None),
    ("chain_tests", "21/21", None, "實測", "S14", None, None, None),   # 2026-10-23 加入閘道洪泛 2 項（實驗室 forge test 21/21 通過）
    ("gas_tamper_before", "約 10 億", 1.02e9, "實測", "S14", None, None, None),
    ("gas_tamper_after", "437,403", 437403, "實測", "S14", None, None, None),
    ("gas_mark", "96,612", 96612, "實測", "S14", None, None, None),
    ("gas_dmg", "291,575", 291575, "實測", "S14", None, None, None),
    ("gas_haz", "96,534", 96534, "實測", "S14", None, None, None),
    ("gas_rej", "116,716", 116716, "實測", "S14", None, None, None),
    ("up_n", "4,341", 4341, "模擬", "S14", "out/edge/s14_uplink.json", "n_events", 0),
    ("up_noground", "98.8%", 0.988, "模擬", "S14", None, None, None),
    ("up_ground_undeliv", "54.9%", 0.549, "模擬", "S14", "out/edge/s14_uplink.json", "configs.ground.location.undelivered_72h", 1e-3),
    ("up_ground_10", "0.7%", 0.007, "模擬", "S14", "out/edge/s14_uplink.json", "configs.ground.location.within_10min", 1e-3),
    ("up_d2d_10", "78.9%", 0.789, "模擬", "S14", "out/edge/s14_uplink.json", "configs.ground+d2d.location.within_10min", 1e-3),
    ("up_d2d_60", "100%", 1.0, "模擬", "S14", "out/edge/s14_uplink.json", "configs.ground+d2d.location.within_60min", 1e-3),
    ("up_d2d_median", "0.78 分鐘", 0.78, "模擬", "S14", "out/edge/s14_uplink.json", "configs.ground+d2d.location.median_min", 0.01),
    ("certs", "793", 793, "模擬", "S14", "out/edge/s14_uplink.json", "onchain.certificates", 0),
    ("gas_total", "1.04 億", 103577042, "實測", "S14", "out/edge/s14_uplink.json", "onchain.gas_total", 0),
    ("cost_mainnet", "約新臺幣 1,050 元", 1048, "實測", "S14＋市價", None, None, None),
    ("cost_l2", "約新臺幣 170 元", 166, "實測", "S14＋市價", None, None, None),
    ("cost_per_gwei", "約新臺幣 8,300 元", 8319, "實測", "S14＋市價", None, None, None),
    ("cost_per_cert", "約新臺幣 1.3 元", 1.32, "實測", "S14＋市價", None, None, None),
    ("eth_price", "2,504.20 美元", 2504.20, "真實", "Fortune 2026-10-14", None, None, None),
    ("gas_mainnet", "0.126 gwei", 0.126, "真實", "Etherscan 2026-10-14", None, None, None),
    ("gas_arb", "0.02 gwei", 0.02, "真實", "Arbiscan 2026-10-15", None, None, None),
    ("usd_twd", "32.073", 32.073, "真實", "中央社 2026-10-14", None, None, None),

    # ---------------- 2026-10-23 審查補強（s12b_review.py、dec_engine.py P2_by_reason）
    # R1 切換基準：步長 10 分鐘、切換耗時 60 秒為主設定（R1_switching 索引 4–7）
    ("r1_forced_react", "1.29", 1.292, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.6.forced_per_needy_uh", 1e-3),
    ("r1_sw_greedy", "1.45", 1.449, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.4.switch_per_needy_uh", 1e-3),
    ("r1_sw_hyst", "1.45", 1.449, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.5.switch_per_needy_uh", 1e-3),
    ("r1_sw_react", "1.45", 1.451, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.6.switch_per_needy_uh", 1e-3),
    ("r1_sw_pred", "1.46", 1.462, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.7.switch_per_needy_uh", 1e-3),
    ("r1_out_greedy", "4.51", 4.514, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.4.outage_min_per_needy_uh", 1e-3),
    ("r1_out_hyst", "4.66", 4.660, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.5.outage_min_per_needy_uh", 1e-3),
    ("r1_out_react", "4.22", 4.216, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.6.outage_min_per_needy_uh", 1e-3),
    ("r1_out_pred", "3.29", 3.291, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.7.outage_min_per_needy_uh", 1e-3),
    ("r1_out_cut", "22%", 0.219, "模擬", "S12b", None, None, None),
    ("r1_conn_greedy", "92.5%", 0.9248, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.4.connected_frac", 1e-3),
    ("r1_conn_hyst", "92.2%", 0.9223, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.5.connected_frac", 1e-3),
    ("r1_conn_react", "93.0%", 0.9297, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.6.connected_frac", 1e-3),
    ("r1_conn_pred", "94.5%", 0.9451, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.7.connected_frac", 1e-3),
    ("r1_structural", "約 3.2 分鐘", 3.22, "模擬", "S12b", None, None, None),
    ("r1_out_react_t30", "3.72", 3.720, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.2.outage_min_per_needy_uh", 1e-3),
    ("r1_out_pred_t30", "3.26", 3.258, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.3.outage_min_per_needy_uh", 1e-3),
    ("r1_cut_t30", "12%", 0.124, "模擬", "S12b", None, None, None),
    ("r1_out_react_t120", "5.21", 5.207, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.10.outage_min_per_needy_uh", 1e-3),
    ("r1_out_pred_t120", "3.36", 3.359, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.11.outage_min_per_needy_uh", 1e-3),
    ("r1_cut_t120", "35%", 0.355, "模擬", "S12b", None, None, None),
    ("r1_out_react_s20", "12.73", 12.732, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.18.outage_min_per_needy_uh", 1e-3),
    ("r1_out_pred_s20", "12.13", 12.127, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.19.outage_min_per_needy_uh", 1e-3),
    ("r1_cut_s20", "5%", 0.048, "模擬", "S12b", None, None, None),
    ("r1_out_react_s30", "23.21", 23.206, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.30.outage_min_per_needy_uh", 1e-3),
    ("r1_out_pred_s30", "22.90", 22.895, "模擬", "S12b", "out/comms/s12b_review.json", "R1_switching.31.outage_min_per_needy_uh", 1e-3),
    ("r1_cut_s30", "1%", 0.013, "模擬", "S12b", None, None, None),
    # R2 位置證據三情境（σ_net＝1 km 為主設定；偽造者距宣稱網格 1 km／10 km）
    ("r2_sigma", "1 公里", 1000, "假設", "S12b", None, None, None),
    ("r2_floor", "10%", 0.10, "假設", "S12b", "out/comms/s12b_review.json", "params.r_floor", 1e-9),
    ("r2_storm_imp_1k", "49.7%", 0.4969, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.storm.d2d_impostor_share", 1e-3),
    ("r2_storm_srv_1k", "54.2%", 0.5421, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.storm.served_frac_affected", 1e-3),
    ("r2_storm_imp_10k", "1.9%", 0.0188, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.4.storm.d2d_impostor_share", 1e-3),
    ("r2_storm_srv_10k", "66.8%", 0.6676, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.4.storm.served_frac_affected", 1e-3),
    ("r2_storm_imp_300", "36.6%", 0.3657, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.1.storm.d2d_impostor_share", 1e-3),
    ("r2_catch_300", "40.5%", 0.4053, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.1.net_spoof_catch", 1e-3),
    ("r2_fr_net", "0.10%", 0.0010, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.storm.legit_false_reject", 1e-4),
    ("r2_post_imp_uav", "20.6%", 0.2062, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.post.d2d_impostor_share", 1e-3),
    ("r2_post_srv_uav", "75.8%", 0.7579, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.post.served_frac_affected", 1e-3),
    ("r2_post_fr_uav", "0.12%", 0.0012, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.post.legit_false_reject", 1e-4),
    ("r2_post_imp_real", "54.1%", 0.5412, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.post.d2d_impostor_share", 1e-3),
    ("r2_post_srv_real", "64.7%", 0.6475, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.post.served_frac_affected", 1e-3),
    ("r2_wait_m_real", "約 818 分鐘", 818.4, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.wait_meter_level.mean_min", 0.5),
    ("r2_never_m_real", "95.5%", 0.9552, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.wait_meter_level.never_share", 1e-3),
    ("r2_wait_m_full", "約 734 分鐘", 733.7, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.wait_meter_level.mean_min", 0.5),
    ("r2_never_m_full", "42.3%", 0.4230, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.wait_meter_level.never_share", 1e-3),
    ("r2_none_imp", "58.1%", 0.5810, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.15.all.d2d_impostor_share", 1e-3),
    ("r2_none_srv", "59.4%", 0.5939, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.15.all.served_frac_affected", 1e-3),
    ("r2_none_storm_imp", "48.0%", 0.4800, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.15.storm.d2d_impostor_share", 1e-3),
    ("r2_none_post_imp", "61.1%", 0.6110, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.15.post.d2d_impostor_share", 1e-3),
    ("r2_tl_imp_1k", "53.1%", 0.5310, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.all.d2d_impostor_share", 1e-3),
    ("r2_tl_srv_1k", "61.7%", 0.6165, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.3.all.served_frac_affected", 1e-3),
    ("r2_full_imp_1k", "28.1%", 0.2810, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.all.d2d_impostor_share", 1e-3),
    ("r2_full_srv_1k", "69.5%", 0.6953, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.7.all.served_frac_affected", 1e-3),
    ("r2_ideal_storm", "1.9%", 0.0188, "模擬", "S12b", "out/comms/s12b_review.json", "R2_location.0.storm.d2d_impostor_share", 1e-3),
    # DEC 證據判定表（站·小時；P2 最終結算理由 × 真值）
    ("dec_dmg_legit", "615", 615, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.damage.legit_site_hours", 0),
    ("dec_haz_legit", "499", 499, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.hazard_window.legit_site_hours", 0),
    ("dec_pwout_legit", "51", 51, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.power_still_out.legit_site_hours", 0),
    ("dec_none_legit", "584", 584, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.no_decisive_evidence.legit_site_hours", 0),
    ("dec_none_fake", "5", 5, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.no_decisive_evidence.fake_site_hours", 0),
    ("dec_oow_fake", "420", 420, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.out_of_window.fake_site_hours", 0),
    ("dec_pr_legit", "85", 85, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.power_restored_no_damage.legit_site_hours", 0),
    ("dec_pr_fake", "20", 20, "模擬", "S10", "out/dec/metrics.json", "P2_by_reason.power_restored_no_damage.fake_site_hours", 0),
    ("dec_review", "105", 105, "模擬", "S10", "out/dec/metrics.json", "P2r_pending_review.review_queue_site_hours", 0),
    ("dec_review_pct", "4.6%", 0.0461, "模擬", "S10", "out/dec/metrics.json", "P2r_pending_review.review_queue_share_of_reported_down", 1e-3),
    ("dec_autorej_fake", "94.4%", 0.9438, "模擬", "S10", "out/dec/metrics.json", "P2r_pending_review.auto_reject_fake_share", 1e-3),
    ("dec_sar_first_h", "30 小時", 30.0, "模擬", "S10", "out/dec/metrics.json", "arbiter_first_seen_h", 1e-6),
    # 閘道與 2-of-3（contracts/test/DECRegistry.t.sol；2026-10-23 實驗室 forge test 21/21，燃料為實驗室數值）
    ("gw_prevalid_n", "50", 50, "實測", "S14b", None, None, None),
    ("gw_flood_n", "20", 20, "實測", "S14b", None, None, None),
    ("gw_bad_ntd", "約新臺幣 4.4 元", 4.43, "實測", "S14b＋市價", None, None, None),
    ("chain_dec_tests", "16/16", None, "實測", "S14b", None, None, None),
    ("gw_py_tests", "5/5", None, "實測", "S14b", None, None, None),
    ("gw_py_flood", "600", 600, "實測", "S14b", None, None, None),
    # 成本粗估（2026-10-23；外部價格 × 匯率 usd_twd；人力以 104 薪資報告軟體／工程類月薪中位數 6 萬元 × 1.3 雇主負擔）
    ("c_ow_term", "約 19 萬元", 189872, "真實", "OneWeb 終端 Intellian OW10HL US$5,920", None, None, None),
    ("c_ow_month", "約 2.2 萬元", 22130, "真實", "OneWeb 100/20 Mbps 月費 US$690", None, None, None),
    ("c_uav", "約 45 萬元", 448990, "真實", "DJI M30T US$13,999", None, None, None),
    ("c_payload", "約 5 萬元", 50000, "假設", "77 GHz 雷達酬載與機載運算（本隊估）", None, None, None),
    ("c_vm_month", "約 1,000 元", 974, "真實", "雲端主機 2 vCPU／4 GB US$30.37／月", None, None, None),
    ("c_vm_n", "9", 9, "假設", "閘道 2＋監聽節點 3＋聯盟鏈節點 4", None, None, None),
    ("c_vm_year", "約 11 萬元", 105192, "假設", "9 台 × 974 元 × 12", None, None, None),
    ("c_hour", "約 450 元", 443, "假設", "60,000 × 1.3 ／ 176 小時", None, None, None),
    ("c_ops_year", "約 47 萬元", 468000, "假設", "0.5 名工程師 × 7.8 萬 × 12", None, None, None),
    ("c_sms_unit", "1.5 元", 1.5, "假設", "國內簡訊每則", None, None, None),
    ("c_sms_typhoon", "約 1.3 萬元", 13023, "假設", "4,341 份 × 2 則 × 1.5 元", None, None, None),
    ("c_review_cases", "6", 6, "模擬", "S10", "out/dec/metrics.json", "P2r_pending_review.review_cases", 0),
    ("c_review_typhoon", "約 2,700 元", 2700, "假設", "6 件 × 1 小時 × 450 元", None, None, None),
    ("c_uav_hours", "約 9 小時", 8.8, "假設", "53 格 × 10 分鐘", None, None, None),
    ("c_uav_typhoon", "約 4,000 元", 3975, "假設", "8.8 小時 × 450 元", None, None, None),
    ("c_first_year", "約 107 萬元", 1073000, "假設", "設備 50 萬＋主機 11 萬＋維運 47 萬", None, None, None),
    ("c_per_typhoon", "約 2.1 萬元", 21000, "假設", "上鏈＋簡訊＋覆核＋巡檢", None, None, None),
    ("calldata_2sig", "約 772 位元組", 772, "實測", "S14b", None, None, None),
    ("sig_len", "65 位元組", 65, "實測", "S14", None, None, None),
]


def get(d, path):
    for part in path.split("."):
        if isinstance(d, dict) and part in d:
            d = d[part]
        else:
            # 允許鍵名本身含有點（如 "ground+d2d"）：逐步嘗試合併
            raise KeyError(path)
    return d


def get_flex(d, path):
    """JSON 路徑：以 '.' 分段，但若某段找不到，嘗試與下一段合併（處理鍵名含 '.' 的情況）。"""
    parts = path.split(".")
    i = 0
    while i < len(parts):
        key = parts[i]
        if isinstance(d, list):                      # 清單以數字索引：R2_location.3.storm…
            d = d[int(key)]
            i += 1
            continue
        j = i
        while key not in d and j + 1 < len(parts):
            j += 1
            key = key + "." + parts[j]
        if key not in d:
            raise KeyError(path)
        d = d[key]
        i = j + 1
    return d


def export():
    keys = [n[0] for n in N]
    dup = {k for k in keys if keys.count(k) > 1}
    assert not dup, "重複的 key：%s" % dup
    out = {k: {"display": disp, "value": v, "type": t, "step": step} for k, disp, v, t, step, *_ in N}
    os.makedirs(os.path.join(HERE, "build"), exist_ok=True)
    with open(os.path.join(HERE, "build", "numbers.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("匯出 %d 筆 → proposal/build/numbers.json" % len(out))


def check():
    ok = bad = skip = 0
    cache = {}
    for k, disp, v, t, step, fpath, jpath, tol in N:
        if not fpath:
            continue
        p = os.path.join(ROOT, fpath)
        if not os.path.exists(p):
            skip += 1
            print("[略過] %-22s 找不到 %s" % (k, fpath))
            continue
        if p not in cache:
            cache[p] = json.load(open(p, encoding="utf-8"))
        try:
            got = get_flex(cache[p], jpath)
        except KeyError:
            bad += 1
            print("[錯誤] %-22s %s 缺少 %s" % (k, fpath, jpath))
            continue
        if got is None or abs(float(got) - float(v)) > tol:
            bad += 1
            print("[不符] %-22s 構想書 %s（%s）≠ 實驗輸出 %s" % (k, disp, v, got))
        else:
            ok += 1
    print("\n比對 %d 筆一致、%d 筆不符、%d 筆略過（檔案不在本機）" % (ok, bad, skip))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check())
    export()
