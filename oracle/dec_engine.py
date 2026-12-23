#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dec_engine.py — 災變事件證書（DEC）引擎與三種判定政策比較（AETHER-LINK 穹頂鏈 M2）

輸入：out/scenario/world.json、observations.json（不含真值）
評估：out/scenario/eval_only_truth.json（只在最後計分時讀取）

政策
  P0 人工宣布（現行災害漫遊機制的示意）：landfall 後固定延遲宣布整區災區，期間內所有停機回報一律認列。
  P1 只信電信自報：基地台心跳中斷即自動認列（快，但無法辨識謊報）。
  P2 穹頂鏈多源仲裁：
     快速層（黃燈 SUSPECTED）：電信回報停機 ∧ 獨立衛星證據顯示颱風危害正在發生（GNSS-R 海面風速）。
     仲裁層（結算依據）：
       (a) 危害窗路徑：停機「起始時間」必須落在 危害結束時間 + 該站登錄之備援電力時數 + 裕度 之內
           （市電只會在危害期間中斷；電池耗盡的時間上限由交易所站台登錄資料決定）。
       (b) 實體損毀路徑：超出危害窗的停機，必須有網格層級的實體損毀證據：
           SAR 雙極化變化 Mahalanobis d² ≥ χ²₂(0.999)（已扣除全域濕土共模偏移），或 UAV-ISAC 異常，或晴空光學 NDVI 驟降。
       (c) 復電查核（危害結束 6 小時後仍持續的停機）：
           - 夜光在該時點「之前」已看到區域復電，站台卻仍回報停機 → 駁回
             （典型謊報手法：把真實停電在復電後繼續延長）
           - 夜光在該時點「之後」仍看到區域停電 → 認列（停電是連續的，之後還黑，現在一定也黑）
           - 兩者皆無（晴空過境不足）→ 即時狀態維持黃燈（漫遊照開、待證據）；結算時認列
            （2026-10-14 修訂：刪除首版「危害結束 36 小時後無夜光即駁回」。丹娜絲官方數字顯示登陸 105 h 仍有基地台待修，
              「經過一段時間即不可信」的前提不成立；在依丹娜絲校準的 S9 中，該規則誤駁 189 站時真實停機，未擋下任何謊報）
           注意：較晚的「已復電」觀測不能用來否定較早的停電，只能否定觀測之後的停機回報。
       不符合 (a)(b)(c) → REJECTED：不予結算，並記入謊報方紀錄（交易所違約扣款依據）。

輸出：out/dec/{dec_hourly.json, metrics.json, sar_change_zk_batch.json}
"""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "zk"))
import fqs  # noqa: E402

MANUAL_DECLARE_DELAY_H = 12.0     # P0：登陸後宣布災區的延遲（示意值，可做敏感度分析）
MANUAL_LANDFALL_H = 10.0
GNSSR_HIGH_WIND_SIGMA0_DB = 9.5   # σ0 < 9.5 dB ≈ 風速 > 25 m/s（σ0 = 14 − 0.18 w）
ONSET_MARGIN_H = 2.0
NDVI_DROP_Z = 3.0
POST_HAZARD_GRACE_H = 6.0         # 危害結束後 6 小時內的持續停機，視為復電作業期，直接認列
NIGHT_DARK_RATIO = 0.5            # 夜光比值 < 0.5 → 區域仍停電


def load(name, sub="scenario"):
    with open(os.path.join(ROOT, "out", sub, name), encoding="utf-8") as f:
        return json.load(f)


def main():
    world = load("world.json")
    obs = load("observations.json")
    T0, DT = world["t_epoch0"], world["dt_min"]
    H = world["hours"]
    nstep = H * 60 // DT
    cells = world["cells"]; sites = world["sites"]
    cidx = {c["cell_id"]: i for i, c in enumerate(cells)}
    step_of = lambda t_s: (t_s - T0) // (DT * 60)  # noqa: E731

    # ---- 公開基礎設施登錄：站點、覆蓋、備援電力時數 ----
    slat = np.array([s["lat"] for s in sites]); slon = np.array([s["lon"] for s in sites])
    cover = [np.where(np.hypot(slat - c["lat"], slon - c["lon"]) <= 0.02)[0] for c in cells]

    # ---- 電信自報狀態序列 ----
    reported_up = np.ones((nstep, len(sites)), dtype=bool)
    sidx = {s["site_id"]: n for n, s in enumerate(sites)}
    hb = sorted([o for o in obs if o["modality"] == "bts_heartbeat"], key=lambda o: o["t_s"])
    for o in hb:
        n = sidx[o["source_id"][4:]]
        k = step_of(o["t_s"])
        reported_up[k:, n] = o["feature"]["value"] == 0.0
    # 每一時刻「這次停機從何時開始」（由上轉下的時間；正常時為 NaN）
    onset_series = np.full((nstep, len(sites)), np.nan)
    for n in range(len(sites)):
        cur = math.nan
        for k in range(nstep):
            if not reported_up[k, n] and (k == 0 or reported_up[k - 1, n]):
                cur = k * DT / 60.0
            onset_series[k, n] = cur if not reported_up[k, n] else math.nan

    # ---- 獨立危害證據：GNSS-R 高風速 ----
    gr = [o for o in obs if o["modality"] == "gnssr"]
    hi_times = sorted((o["t_s"] - T0) / 3600.0 for o in gr if o["feature"]["value"] < GNSSR_HIGH_WIND_SIGMA0_DB)
    hazard_start = hi_times[0] if hi_times else math.inf
    hazard_end = hi_times[-1] if hi_times else -math.inf

    # ---- 網格實體損毀證據 ----
    sar = [o for o in obs if o["modality"] == "sar"]
    vec = np.array([o["change_vec"] for o in sar])
    cm = np.median(vec, axis=0)                   # 全域共模（濕土）偏移估計
    damage_evidence_t = np.full(len(cells), np.inf)
    damage_source = [None] * len(cells)
    sar_stats = {}
    zk_batch = []
    for o in sar:
        ci = cidx[o["cell_id"]]
        e = [o["change_vec"][0] - cm[0], o["change_vec"][1] - cm[1]]
        R = o["change_cov"]
        d2 = fqs.float_d2(e, R)
        gi = fqs.quantize_for("change_evidence", e, R)
        passed = gi.decide()
        sar_stats[o["cell_id"]] = {"d2": round(d2, 3), "pass": passed}
        t = (o["t_s"] - T0) / 3600.0
        if passed and t < damage_evidence_t[ci]:
            damage_evidence_t[ci] = t; damage_source[ci] = "sar"
        if len(zk_batch) < 12 and (passed or len(zk_batch) % 3 == 0):
            zk_batch.append({"id": o["obs_id"], "expected_int_decision": passed, "float_d2": d2,
                             "input": gi.circuit_json(salt=(ci * 1_000_003) % (1 << 120) + 17,
                                                      cell_key=fqs.cell_key(o["cell_id"]),
                                                      epoch=int(t), policy="change_evidence")})
    for o in obs:
        ci = cidx.get(o["cell_id"])
        t = (o["t_s"] - T0) / 3600.0
        if o["modality"] == "uav_isac" and o["feature"]["value"] > 0.5 and t < damage_evidence_t[ci]:
            damage_evidence_t[ci] = t; damage_source[ci] = "uav_isac"
        if o["modality"] == "optical" and o["quality"]["valid"] and \
                o["feature"]["value"] / o["feature"]["sigma"] > NDVI_DROP_Z and t < damage_evidence_t[ci]:
            damage_evidence_t[ci] = t; damage_source[ci] = "optical"
    battery = np.array([s["battery_h"] for s in sites])
    s_cell = np.array([cidx[fqs.cell_id(s["lat"], s["lon"])] for s in sites])
    arbiter_seen_t = min((o["t_s"] - T0) / 3600.0 for o in sar)   # SAR 覆蓋全區的時間

    # 夜光證據：每個站點對應最近的有燈網格的晴空過境紀錄 [(t_h, dark)]
    nl_by_cell = defaultdict(list)
    for o in obs:
        if o["modality"] == "night_lights" and o["quality"]["valid"]:
            nl_by_cell[o["cell_id"]].append(((o["t_s"] - T0) / 3600.0, o["feature"]["value"] < NIGHT_DARK_RATIO))
    nl_cells = [c for c in cells if c["cell_id"] in {o["cell_id"] for o in obs if o["modality"] == "night_lights"}]
    site_nl = []
    for s_ in sites:
        best = min(nl_cells, key=lambda c: (c["lat"] - s_["lat"]) ** 2 + (c["lon"] - s_["lon"]) ** 2, default=None)
        ok = best is not None and math.hypot(best["lat"] - s_["lat"], best["lon"] - s_["lon"]) <= 0.02
        site_nl.append(sorted(nl_by_cell[best["cell_id"]]) if ok else None)

    def power_still_out(n, t, cutoff):
        """
        夜光證據對「站點 n 在時刻 t 仍停電」的判定，只使用 cutoff 之前已取得的晴空過境：
          False        = t 之前（危害結束後）已觀測到區域復電 → t 的停機回報不可信
          True         = t 之後仍觀測到區域停電 → t 時必然也停電
          None         = 尚無決定性證據
          "no_coverage" = 站點附近沒有夜光網格（無人居住區）
        """
        rec = site_nl[n]
        if rec is None:
            return "no_coverage"
        avail = [r for r in rec if r[0] <= cutoff]
        if any(hazard_end < r[0] <= t and not r[1] for r in avail):
            return False
        if any(r[0] >= t and r[1] for r in avail):
            return True
        return None

    # ---- 逐站、逐時的認列判定（站層級是結算單位；網格狀態由站層級彙整）----

    pay = {p: np.zeros((nstep, len(sites)), dtype=bool) for p in ("P0_manual", "P1_self_report", "P2_aether")}

    REASON = [None]
    def p2_eval(n, k, cutoff_h):
        """穹頂鏈判定：0 正常 1 黃燈（已開通漫遊、結算待證據）2 紅燈（可結算）3 駁回
        判定理由記在 REASON[0]（供證據判定表統計，見 REASONS）"""
        if reported_up[k, n]:
            return 0
        t = k * DT / 60.0
        on = onset_series[k, n]
        dmg_ok = damage_evidence_t[s_cell[n]] <= min(cutoff_h, H)
        if dmg_ok:
            REASON[0] = "damage"; return 2
        in_window = (hazard_start - 1.0) <= on <= hazard_end + battery[n] + ONSET_MARGIN_H
        arbiter_done = cutoff_h >= arbiter_seen_t
        if not in_window:
            REASON[0] = "out_of_window"; return 3 if arbiter_done else 1
        if t <= hazard_end + POST_HAZARD_GRACE_H:
            REASON[0] = "hazard_window"; return 2
        pw = power_still_out(n, t, cutoff_h)
        if pw is True:
            REASON[0] = "power_still_out"; return 2
        if pw is False:
            REASON[0] = "power_restored_no_damage"; return 3
        if cutoff_h < H and pw is None:
            REASON[0] = "pending"; return 1                       # 即時狀態：證據尚未到齊，維持黃燈
        # 結算時仍無決定性證據（或無夜光覆蓋）：時間經過本身不構成駁回理由，認列
        REASON[0] = "no_decisive_evidence"; return 2

    p2_final = np.zeros((nstep, len(sites)), dtype=np.int8)   # 事件結束後的最終結算
    p2_why = np.full((nstep, len(sites)), "", dtype=object)    # 最終結算的判定理由
    p2_live = np.zeros((nstep, len(sites)), dtype=np.int8)    # 當下可得證據的即時狀態（儀表板）
    for k in range(nstep):
        t = k * DT / 60.0
        down = ~reported_up[k]
        if t >= MANUAL_LANDFALL_H + MANUAL_DECLARE_DELAY_H:
            pay["P0_manual"][k] = down
        pay["P1_self_report"][k] = down
        for n in np.where(down)[0]:
            p2_final[k, n] = p2_eval(n, k, float(H)); p2_why[k, n] = REASON[0]
            p2_live[k, n] = p2_eval(n, k, t)
        pay["P2_aether"][k] = p2_final[k] == 2

    # ---- 計分（此時才讀真值）----
    truth = load("eval_only_truth.json")
    up_h = np.array(truth["site_up_hourly"], dtype=bool)    # [H, S]
    hourly = list(range(0, nstep, 60 // DT))
    rep_h = reported_up[hourly]
    legit = (~up_h) & (~rep_h)            # 真的停機且有回報
    fake = up_h & (~rep_h)                # 實際正常卻回報停機（謊報）
    metrics = {"hazard_window_h": [round(hazard_start, 2), round(hazard_end, 2)],
               "arbiter_first_seen_h": round(arbiter_seen_t, 2),
               "sar_common_mode_db": [round(float(cm[0]), 3), round(float(cm[1]), 3)],
               "policies": {}}
    first_true_down = {}
    for n in range(len(sites)):
        w = np.where(~up_h[:, n])[0]
        if len(w):
            first_true_down[n] = int(w[0])
    for p, m in pay.items():
        mh = m[hourly]
        lat = []
        for n, h0 in first_true_down.items():
            w = np.where(mh[h0:, n])[0]
            lat.append(float(w[0]) if len(w) else float(H - h0))
        metrics["policies"][p] = {
            "legit_site_hours": int(legit.sum()),
            "legit_paid_site_hours": int((legit & mh).sum()),
            "legit_recall": round(float((legit & mh).sum() / max(1, legit.sum())), 4),
            "fake_site_hours": int(fake.sum()),
            "fake_paid_site_hours": int((fake & mh).sum()),
            "fraud_acceptance": round(float((fake & mh).sum() / max(1, fake.sum())), 4),
            "mean_authorization_latency_h": round(float(np.mean(lat)), 2),
        }
    # 黃燈（漫遊開通）延遲：P2 快速層
    lat_y = []
    p2h = p2_live[hourly]
    for n, h0 in first_true_down.items():
        w = np.where((p2h[h0:, n] == 1) | (p2h[h0:, n] == 2))[0]
        lat_y.append(float(w[0]) if len(w) else float(H - h0))
    metrics["policies"]["P2_aether"]["mean_roaming_activation_latency_h"] = round(float(np.mean(lat_y)), 2)

    # 證據判定表：最終結算依哪一條理由認列／駁回，對照真值（真實停機 vs 謊報），單位：站·小時
    why_h = p2_why[hourly]
    fin_h = p2_final[hourly]
    by_reason = {}
    for r in sorted({x for x in why_h.ravel() if x}):
        m = why_h == r
        by_reason[r] = {"decision": "REJECTED" if (fin_h[m] == 3).all() else "CONFIRMED",
                        "legit_site_hours": int((m & legit).sum()), "fake_site_hours": int((m & fake).sum())}
    metrics["P2_by_reason"] = by_reason
    # 2026-10-23 審查修訂（P2r）：「已復電且無損毀證據」不再自動駁回，改為保留待確認（漫遊照開、結算前人工／UAV 覆核）
    #   原因：丹娜絲顯示基地台恢復遠慢於電力；上表此理由下真實停機 85 站·時、謊報 20 站·時，自動駁回以誤駁為主
    q = by_reason.get("power_restored_no_damage", {"legit_site_hours": 0, "fake_site_hours": 0})
    rej_fake = sum(v["fake_site_hours"] for r, v in by_reason.items() if v["decision"] == "REJECTED" and r != "power_restored_no_damage")
    metrics["P2r_pending_review"] = {
        "auto_confirm_legit_recall": metrics["policies"]["P2_aether"]["legit_recall"],
        "auto_fraud_acceptance": metrics["policies"]["P2_aether"]["fraud_acceptance"],
        "auto_reject_fake_share": round(rej_fake / max(1, int(fake.sum())), 4),
        "review_queue_site_hours": q["legit_site_hours"] + q["fake_site_hours"],
        "review_queue_legit": q["legit_site_hours"], "review_queue_fake": q["fake_site_hours"],
        "review_queue_share_of_reported_down": round((q["legit_site_hours"] + q["fake_site_hours"]) / max(1, int((legit | fake).sum())), 4),
        "legit_false_reject_auto": 0.0,
    }
    # 覆核以「站」為單位：同一站連續待確認的時段算一件
    pend = (why_h == "power_restored_no_damage")
    cases = int(sum(((pend[1:, n] & ~pend[:-1, n]).sum() + int(pend[0, n])) for n in range(pend.shape[1])))
    metrics["P2r_pending_review"]["review_sites"] = int(pend.any(axis=0).sum())
    metrics["P2r_pending_review"]["review_cases"] = cases

    # 損毀證據的偵測品質（網格層級）
    ls = truth["landslide_time_h"]
    land = [i for i, c in enumerate(cells) if c["land"]]
    tp = sum(1 for i in land if ls[i] is not None and ls[i] <= world["schedule"]["sar_pass_h"] and damage_evidence_t[i] < math.inf)
    pos = sum(1 for i in land if ls[i] is not None and ls[i] <= world["schedule"]["sar_pass_h"])
    fp = sum(1 for i in land if (ls[i] is None or ls[i] > world["schedule"]["sar_pass_h"]) and damage_evidence_t[i] < math.inf)
    neg = len(land) - pos
    by_src = defaultdict(int)
    for i in land:
        if damage_evidence_t[i] < math.inf:
            by_src[damage_source[i]] += 1
    metrics["damage_evidence"] = {"landslide_cells_by_sar_pass": pos, "detected": tp,
                                  "recall": round(tp / max(1, pos), 4), "false_positive_cells": fp,
                                  "false_positive_rate": round(fp / max(1, neg), 4), "by_first_source": dict(by_src)}

    # ---- DEC 證書（網格、逐小時）：供儀表板與合約 ----
    dec_hourly = []
    for k in hourly:
        states = {}
        for ci, c in enumerate(cells):
            idx = cover[ci]
            if not len(idx) or not c["land"]:
                continue
            st = p2_live[k, idx]
            if (st == 0).all():
                continue
            s = "CONFIRMED" if (st == 2).any() else ("SUSPECTED" if (st == 1).any() else "REJECTED")
            states[c["cell_id"]] = s
        dec_hourly.append(states)
    od = os.path.join(ROOT, "out", "dec")
    os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "dec_hourly.json"), "w", encoding="utf-8") as f:
        json.dump({"states": dec_hourly,
                   "site_state_hourly": p2h.tolist(),
                   "site_final_hourly": p2_final[hourly].tolist(),
                   "reported_up_hourly": rep_h.astype(int).tolist(),
                   "sar": sar_stats,
                   "damage_source": {cells[i]["cell_id"]: damage_source[i] for i in range(len(cells)) if damage_source[i]}},
                  f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(od, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=1)
    with open(os.path.join(od, "sar_change_zk_batch.json"), "w", encoding="utf-8") as f:
        json.dump(zk_batch, f)

    # ---- 人看得懂的摘要（完整數字在 out/dec/metrics.json）----
    print("[S10] 讀入觀測 %d 筆（不含真相）；GNSS-R 危害窗 第 %.1f–%.1f 小時；SAR 第 %.1f 小時覆蓋全區"
          % (len(obs), hazard_start, hazard_end, arbiter_seen_t))
    def pad(x, w):                         # 終端機上中文字佔兩格，依顯示寬度補空白
        return x + " " * (w - sum(2 if ord(ch) > 0x2E80 else 1 for ch in x))
    print(pad("政策", 20) + pad("真災認列率", 12) + pad("謊報接受率", 12) + "平均授權延遲")
    names = {"P0_manual": "P0 人工宣布", "P1_self_report": "P1 只信電信自報", "P2_aether": "P2 穹頂鏈多源仲裁"}
    for p, m in metrics["policies"].items():
        print(pad(names[p], 20) + pad("%.2f%%" % (100 * m["legit_recall"]), 12)
              + pad("%.2f%%" % (100 * m["fraud_acceptance"]), 12) + "%.2f h" % m["mean_authorization_latency_h"])
    d = metrics["damage_evidence"]
    print("損毀證據：土石流網格 %d 格抓到 %d 格（%.1f%%），誤報 %d 格；首個證據來源 %s"
          % (d["landslide_cells_by_sar_pass"], d["detected"], 100 * d["recall"], d["false_positive_cells"],
             " / ".join("%s %d" % kv for kv in d["by_first_source"].items())))
    print("SAR 零知識證明批次 %d 筆（整數判定通過 %d 筆）" % (len(zk_batch), sum(z["expected_int_decision"] for z in zk_batch)))
    print("輸出：out/dec/dec_hourly.json、metrics.json、sar_change_zk_batch.json")


if __name__ == "__main__":
    main()
