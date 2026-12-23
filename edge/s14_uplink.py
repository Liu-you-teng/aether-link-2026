#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
s14_uplink.py — S14／V1：災區現場產生的證明，多久能離開災區並上鏈？整場颱風上鏈要多少燃料？
 
現場證明（在斷網區內產生，必須自己找路出去；SAR 證明在地面站產生，不需要這一步）
  (a) UAV-ISAC 損毀證據：S9 觀測中的 uav_isac 紀錄（時刻、網格）
  (b) 位置證明：C4「經驗證優先」要求需要衛星的用戶群附位置證明；每群每小時一份（S12 的 needy）
  每份證明 = 一個 244 B 封包（edge/proof_packet.py）= 2 則串接簡訊
 
出路（每格每 10 分鐘可用性，全部取自前面步驟）
  地面   該格任一電信有訊號（現場節點為多 SIM 閘道，假設）
  D2D    S11c 手機直連速率 > 0
  行動車 S12 經驗證政策下行動車在該格且 OneWeb Ku 可用
  三種配置：只有地面／地面＋D2D／地面＋D2D＋行動車
 
延遲 = 等到出路可用 + 傳送（簡訊每段成功率 p_seg、失敗 30 秒後重送；行動車走 IP 為 1 秒）+ 鏈上出塊 2 秒
  限制：可用性解析度為 10 分鐘，一步內視為全程可用
 
上鏈燃料：S10 穹頂鏈每格每天（結算時段）證書的狀態轉換次數 × DECRegistry 實測燃料（contracts/test/DECRegistry.t.sol）
         SAR 損毀證據走零知識證明（confirmByDamage）；UAV、光學損毀與危害窗走觀測者簽章（confirmByHazard）
 
輸出：out/edge/s14_uplink.json、out/edge/s14_uplink_{en,zh}.png
執行：python3 edge/s14_uplink.py
"""
import json
import os
import sys
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "comms"))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import figlang  # noqa: E402
import proof_packet as pp  # noqa: E402
import s12_experiments as s12  # noqa: E402
 
OUT = os.path.join(ROOT, "out", "edge")
SEED = 20261015
P = {
    "p_seg": 0.9,            # 假設：D2D 簡訊每段一次送達機率（敏感度 0.7／0.9／0.99）
    "t_seg_s": 5.0,          # 假設：每段簡訊衛星端傳送時間
    "t_retry_s": 30.0,       # 失敗後重送間隔
    "t_ip_s": 1.0,           # 行動車 IP 鏈路
    "t_block_s": 2.0,        # L2 出塊時間（假設）
}
# DECRegistry 燃料：讀取本機 forge 實測紀錄（不寫死，避免不同 forge 版本的計量差異）
#   產生方式：cd contracts && forge test --match-test GasPerAction -vv > ../out/edge/gas.log
GAS_LOG = os.path.join(OUT, "gas.log")
GAS_FALLBACK = {"markSuspected": 67028, "confirmByDamage": 250579, "confirmByHazard": 61010, "reject": 81052}
 
 
def load_gas():
    import re
    if not os.path.exists(GAS_LOG):
        print("[警告] 找不到 out/edge/gas.log，改用雲端參考值（請先跑 forge test --match-test GasPerAction -vv）")
        return dict(GAS_FALLBACK), "fallback (cloud forge)"
    txt = open(GAS_LOG, encoding="utf-8", errors="replace").read()
    gas = {k: int(m.group(1)) for k in GAS_FALLBACK
           for m in [re.search(r"gas %s \(.*?\):\s*(\d+)" % k, txt)] if m}
    missing = set(GAS_FALLBACK) - set(gas)
    if missing:
        raise SystemExit("gas.log 缺少：%s" % sorted(missing))
    ver = re.search(r"forge Version:\s*(\S+)", txt)
    return gas, "out/edge/gas.log" + (" (forge %s)" % ver.group(1) if ver else "")
 
 
GAS, GAS_SRC = load_gas()
EPOCH_H = 24              # 結算時段：每格每天一張證書（同一格不同天可有不同結論）
CONFIGS = {"ground": ("ground",), "ground+d2d": ("ground", "d2d"), "ground+d2d+truck": ("ground", "d2d", "truck")}
STEP_S = 600.0
 
 
def channels(W, present):
    """每格每步各出路是否可用 [T, C]。"""
    T, C = W["T"], W["C"]
    ground = np.zeros((T, C), dtype=bool)
    up_any = W["home_up"] | W["other_up"]
    for g in range(W["G"]):
        ground[:, W["g_cell"][g]] |= up_any[:, g]
    return {"ground": ground, "d2d": W["d2d"] > 0, "truck": present & (W["ku"] > 0)}
 
 
def events(W, rng):
    """回傳 [(類型, 步, 網格, 步內秒數)]。"""
    ev = []
    obs = json.load(open(os.path.join(ROOT, "out", "scenario", "observations.json"), encoding="utf-8"))
    world = json.load(open(os.path.join(ROOT, "out", "scenario", "world.json"), encoding="utf-8"))
    cidx = {c["cell_id"]: i for i, c in enumerate(W["cells"])}
    for o in obs:
        if o["modality"] == "uav_isac":
            t = o["t_s"] - world["t_epoch0"]
            ev.append(("uav", int(t // STEP_S), cidx[o["cell_id"]], float(t % STEP_S)))
    need = s12.needy(W)
    per_h = int(3600 / STEP_S)
    for k in range(0, W["T"], per_h):
        for g in np.where(need[k])[0]:
            ev.append(("location", k, int(W["g_cell"][g]), float(rng.uniform(0, STEP_S))))
    return ev
 
 
def delay(ch, k, c, off, cfg, rng, p):
    """回傳 (送達秒數 或 None, 使用的出路)。"""
    T = ch["ground"].shape[0]
    for kk in range(k, T):
        avail = [n for n in CONFIGS[cfg] if ch[n][kk, c]]
        if not avail:
            continue
        t0 = (off if kk == k else 0.0)
        wait = (kk - k) * STEP_S + t0 - off
        if "ground" in avail or "truck" in avail:
            return wait + p["t_ip_s"] + p["t_block_s"], ("ground" if "ground" in avail else "truck")
        tx = 0.0                                                    # D2D 簡訊：兩段各自重送到成功
        for _ in range(pp.sms_segments()):
            n_try = rng.geometric(p["p_seg"])
            tx += n_try * p["t_seg_s"] + (n_try - 1) * p["t_retry_s"]
        return wait + tx + p["t_block_s"], "d2d"
    return None, None
 
 
def run(W, ch, ev, cfg, p, seed=SEED):
    rng = np.random.default_rng(seed)
    out = []
    for kind, k, c, off in ev:
        d, via = delay(ch, k, c, off, cfg, rng, p)
        out.append((kind, k, c, d, via))
    return out
 
 
def summarize(rows, kind=None):
    rows = [r for r in rows if kind is None or r[0] == kind]
    d = np.array([np.inf if r[3] is None else r[3] for r in rows]) / 60.0
    fin = d[np.isfinite(d)]
    via = {}
    for r in rows:
        via[r[4] or "none"] = via.get(r[4] or "none", 0) + 1
    q = lambda x: None if not len(d) or not np.isfinite(x) else round(float(x), 2)  # noqa: E731  None = 72 h 內送不到
    return {"n": len(rows), "median_min": q(np.percentile(d, 50, method="higher")),
            "p90_min": q(np.percentile(d, 90, method="higher")),
            "within_10min": round(float((d <= 10).mean()), 4), "within_60min": round(float((d <= 60).mean()), 4),
            "undelivered_72h": round(float((~np.isfinite(d)).mean()), 4),
            "mean_delivered_min": round(float(fin.mean()), 2) if len(fin) else None, "via": via}
 
 
def onchain_cost():
    """S10 每格每天證書的狀態序列 → DECRegistry 交易次數與燃料。"""
    dec = json.load(open(os.path.join(ROOT, "out", "dec", "dec_hourly.json"), encoding="utf-8"))
    sar_dmg = {c for c, src in dec["damage_source"].items() if src == "sar"}
    seq = {}
    for h, states in enumerate(dec["states"]):
        for cid, s in states.items():
            seq.setdefault((cid, h // EPOCH_H), []).append(s)
    n = {"markSuspected": 0, "confirmByDamage": 0, "confirmByHazard": 0, "reject": 0}
    blocked = 0
    final = {"SUSPECTED": 0, "CONFIRMED": 0, "REJECTED": 0}
    for (cid, _), ss in seq.items():
        st, was_blocked = "NONE", False
        for s in ss:
            if s == "SUSPECTED" and st == "NONE":
                n["markSuspected"] += 1; st = "SUSPECTED"
            elif s == "CONFIRMED" and st != "CONFIRMED":
                n["confirmByDamage" if cid in sar_dmg else "confirmByHazard"] += 1; st = "CONFIRMED"
            elif s == "REJECTED" and st in ("NONE", "SUSPECTED"):
                n["reject"] += 1; st = "REJECTED"
            elif s == "REJECTED" and st == "CONFIRMED":
                was_blocked = True                                   # 合約規則：同一時段已確認的災情不可被推翻
        blocked += was_blocked
        final[st] = final.get(st, 0) + 1
    gas = {k: v * GAS[k] for k, v in n.items()}
    return {"epoch_h": EPOCH_H, "certificates": len(seq), "cells": len({c for c, _ in seq}), "tx": n, "gas": gas,
            "gas_total": int(sum(gas.values())), "final_state": final,
            "certs_with_reject_after_confirm": blocked, "gas_per_action": GAS, "gas_source": GAS_SRC}
 
 
def main():
    W = s12.build()
    need = s12.needy(W)
    present = s12.truck_schedule(W, "verified", s12.P, need)
    ch = channels(W, present)
    ev = events(W, np.random.default_rng(SEED))
    n_uav = sum(1 for e in ev if e[0] == "uav")
    no_ground = sum(1 for kind, k, c, _ in ev if not ch["ground"][k, c])
    print("[S14] 現場證明 %d 份（UAV-ISAC %d、位置證明 %d）；產生當下該格沒有地面網路：%d 份（%.1f%%）"
          % (len(ev), n_uav, len(ev) - n_uav, no_ground, 100 * no_ground / len(ev)))
    print("      封包 %d B = %d 則串接簡訊（未壓縮 372 B 需 3 則）" % (pp.SIZE, pp.sms_segments()))
    R = {"params": P, "n_events": len(ev), "n_uav": n_uav, "no_ground_at_creation": no_ground, "configs": {}}
    print("\n%-20s %-10s %8s %8s %10s %10s %12s" % ("出路配置", "證明類型", "中位(分)", "P90(分)", "10 分內", "60 分內", "72 h 內未送達"))
    fmt = lambda v: "∞" if v is None else "%.2f" % v  # noqa: E731
    for cfg in CONFIGS:
        rows = run(W, ch, ev, cfg, P)
        R["configs"][cfg] = {k: summarize(rows, None if k == "all" else k) for k in ("all", "uav", "location")}
        for k in ("uav", "location"):
            s = R["configs"][cfg][k]
            print("%-20s %-10s %8s %8s %9.1f%% %9.1f%% %11.1f%%" % (
                cfg, k, fmt(s["median_min"]), fmt(s["p90_min"]), 100 * s["within_10min"], 100 * s["within_60min"], 100 * s["undelivered_72h"]))
    R["sens_p_seg"] = {}
    for v in (0.7, 0.9, 0.99):
        q = dict(P, p_seg=v)
        R["sens_p_seg"][str(v)] = summarize(run(W, ch, ev, "ground+d2d", q))["median_min"]
    print("敏感度 簡訊每段成功率 0.7/0.9/0.99 → 地面＋D2D 中位延遲 %s 分" % " / ".join(str(x) for x in R["sens_p_seg"].values()))
    C = onchain_cost()
    R["onchain"] = C
    print("\n【上鏈成本】結算時段 %d 小時；證書 %d 張（%d 格）；交易：%s" % (C["epoch_h"], C["certificates"], C["cells"],
          "、".join("%s %d" % (k, v) for k, v in C["tx"].items())))
    print("  最終狀態：%s；同一時段「已確認後又出現駁回」的證書 %d 張（合約保持已確認）"
          % ("、".join("%s %d" % kv for kv in C["final_state"].items()), C["certs_with_reject_after_confirm"]))
    print("  總燃料 %s gas（每筆：%s；來源 %s）" % (format(C["gas_total"], ","),
          "、".join("%s %s" % (k, format(v, ",")) for k, v in GAS.items()), GAS_SRC))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "s14_uplink.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    print("輸出：out/edge/s14_uplink.json")
    make_figure(W, ch, ev, R)
 
 
def make_figure(W, ch, ev, R):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    COL = {"ground": "#9a9893", "ground+d2d": "#1baf7a", "ground+d2d+truck": "#2a78d6"}
    for lang, L in figlang.languages(plt):
        names = {"ground": L("只有地面", "ground only"), "ground+d2d": L("地面＋D2D", "ground + D2D"),
                 "ground+d2d+truck": L("地面＋D2D＋行動車", "ground + D2D + truck")}
        fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), gridspec_kw={"width_ratios": [1.3, 1, 1]})
        fig.patch.set_facecolor(SURF)
        ax = axes[0]
        for cfg in CONFIGS:
            rows = run(W, ch, ev, cfg, P)
            d = np.sort(np.array([np.inf if r[3] is None else r[3] / 60.0 for r in rows]))
            y = np.arange(1, len(d) + 1) / len(d)
            fin = np.isfinite(d)
            ax.step(np.maximum(d[fin], 0.05), y[fin], where="post", color=COL[cfg], lw=2, label=names[cfg])
        ax.set_xscale("log"); ax.set_xlim(0.05, 72 * 60); ax.set_ylim(0, 1.02)
        for x, lab in ((10, L("10 分", "10 min")), (60, L("1 小時", "1 h")), (1440, L("1 天", "1 day"))):
            ax.axvline(x, color=GRID, lw=1); ax.text(x * 1.08, 0.03, lab, color=INK2, fontsize=8)
        ax.set_xlabel(L("證明從產生到上鏈的時間（分鐘，對數軸）", "time from proof creation to on-chain (min, log)"), color=INK2)
        ax.set_ylabel(L("累積比例", "cumulative fraction"), color=INK2)
        ax.set_title(L("現場證明離開災區的時間（%d 份）" % len(ev), "Time for field proofs to leave the disaster zone (%d)" % len(ev)),
                     color=INK, loc="left", fontsize=11.5)
        ax.legend(frameon=False, fontsize=9, loc="upper left")
        ax = axes[1]
        x = np.arange(3); wd = 0.36
        a10 = [100 * R["configs"][c]["all"]["within_10min"] for c in CONFIGS]
        un = [100 * R["configs"][c]["all"]["undelivered_72h"] for c in CONFIGS]
        b1 = ax.bar(x - wd / 2, a10, wd, color="#1baf7a", label=L("10 分鐘內上鏈", "on-chain within 10 min"))
        b2 = ax.bar(x + wd / 2, un, wd, color="#e34948", label=L("72 小時內送不出去", "undelivered in 72 h"))
        for bars in (b1, b2):
            for b in bars:
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, "%.1f%%" % b.get_height(), ha="center", fontsize=9, color=INK)
        ax.set_xticks(x); ax.set_xticklabels([names[c] for c in CONFIGS], color=INK2, fontsize=8.5)
        ax.set_ylim(0, 110); ax.set_ylabel("%", color=INK2)
        ax.set_title(L("衛星讓證明送得出去", "Satellites get proofs out"), color=INK, loc="left", fontsize=11.5)
        ax.legend(frameon=False, fontsize=8.5, loc="upper center")
        ax = axes[2]
        C = R["onchain"]
        keys = list(C["tx"].keys())
        lab = {"markSuspected": L("標記黃燈", "mark yellow"), "confirmByDamage": L("確認：零知識損毀證明", "confirm: ZK damage"),
               "confirmByHazard": L("確認：危害窗簽章", "confirm: hazard sigs"), "reject": L("駁回（記錄謊報方）", "reject (culprit)")}
        vals = [C["gas"][k] / 1e6 for k in keys]
        bb = ax.barh(range(len(keys)), vals, color=["#eda100", "#e34948", "#eb6834", "#52514e"])
        for i, (b, k) in enumerate(zip(bb, keys)):
            ax.text(b.get_width(), i, "  %d × %s" % (C["tx"][k], format(GAS[k], ",")), va="center", fontsize=8.5, color=INK)
        ax.set_yticks(range(len(keys))); ax.set_yticklabels([lab[k] for k in keys], color=INK2, fontsize=9)
        ax.set_xlabel(L("百萬 gas", "million gas"), color=INK2); ax.set_xlim(0, max(vals) * 1.7)
        ax.set_title(L("整場颱風上鏈燃料：%.1f 百萬 gas（%d 張證書）" % (C["gas_total"] / 1e6, C["certificates"]),
                       "On-chain gas for the whole typhoon: %.1f M (%d certificates)" % (C["gas_total"] / 1e6, C["certificates"])),
                     color=INK, loc="left", fontsize=11.5)
        for a in axes:
            a.set_facecolor(SURF); a.grid(color=GRID, lw=0.6, axis="y" if a is not axes[2] else "x"); a.set_axisbelow(True)
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            a.tick_params(colors=INK2, labelsize=8.5)
        fig.suptitle(L("S14 證明封包經衛星回傳＋災變證書上鏈（244 B 封包、DECRegistry 實測燃料）",
                       "S14 proof packets over satellite + certificates on-chain (244 B packet, measured DECRegistry gas)"),
                     color=INK, fontsize=12.5, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.93))
        dst = figlang.path(OUT, "s14_uplink", lang)
        fig.savefig(dst, dpi=140, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    main()