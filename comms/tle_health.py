#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tle_health.py — S11a：TLE 健檢（衛星通訊主軸 C1 的第一步）
 
問題：CelesTrak 的 oneweb / starlink 分組包含「所有」該星座的物件，
      其中有剛發射還在爬升的、正在降軌除役的、資料過期的。直接拿來算可見性會高估服務能力。
 
做法（不需要 SGP4，只解析 TLE 欄位）：
  1. 格式檢查：兩行的校驗碼（第 69 欄）與衛星編號一致
  2. 由平均運動 n（圈/天）求半長軸 a = (μ / n²)^(1/3)，平均高度 h = a − R⊕；近地點／遠地點高度
  3. 資料新鮮度：epoch 距下載時間超過 STALE_DAYS 天 → 過期
  4. 殼層判定（密度準則）：運作中的衛星密集排在同一殼層（同傾角、同高度），
     爬升或除役中的衛星沿高度零散分布。若一顆衛星的鄰居
     （|Δ傾角| < DI_DEG 且 |Δ高度| < DH_KM）不少於 MIN_NEIGHBORS 顆，判為「殼層內」
  5. 殼層彙整：殼層內衛星做密度分群（DBSCAN 概念）——|Δ傾角| < LINK_I_DEG 且 |Δ高度| < LINK_H_KM 為鄰居；
     鄰居數 ≥ MIN_CORE 的「核心衛星」才能往外擴展，邊緣稀疏的衛星只歸屬、不搭橋，
     避免兩個相近殼層（如 53.0°/550 km 與 53.2°/540 km）被少數邊緣衛星串成一群；
     再把「傾角中位數相差 < MERGE_I_DEG、高度範圍間隙 < MERGE_H_KM」的子層合併成同一殼層
     （真實 OneWeb 各軌道面高度每隔數公里一層，1,177–1,222 km 共約 12 層，每層約 50 顆）；
     合併後少於 MIN_SHELL 顆的群（例如同一批發射、尚在停泊軌道的 20–30 顆）不算殼層，改判殼層外
 
輸入：data/raw/tle/{oneweb,starlink}.tle、data/raw/tle/download_time.txt
輸出：out/comms/tle_health.json（每顆衛星的判定＋殼層表，S11b 只用「殼層內」的衛星）
     out/comms/tle_health_{en,zh}.png
 
執行：python3 comms/tle_health.py
"""
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sim"))
import figlang  # noqa: E402
 
TLE_DIR = os.path.join(ROOT, "data", "raw", "tle")
OUT = os.path.join(ROOT, "out", "comms")
CONSTELLATIONS = ("oneweb", "starlink")
 
MU = 398600.4418          # 地球重力參數 km³/s²（WGS-84）
R_EQ = 6378.137           # 地球赤道半徑 km（WGS-84）
STALE_DAYS = 7.0          # epoch 比下載時間早超過 7 天 → 過期（SGP4 誤差已達數十公里）
MAX_ECC = 0.005           # 偏心率上限：運作殼層為近圓軌道
DI_DEG, DH_KM, MIN_NEIGHBORS = 0.5, 5.0, 30
LINK_I_DEG, LINK_H_KM, MIN_CORE, MIN_SHELL = 0.05, 1.5, 10, 100
MERGE_I_DEG, MERGE_H_KM = 0.1, 10.0
 
 
def checksum_ok(line):
    """TLE 校驗碼：前 68 個字元中數字相加、負號算 1，取個位數，須等於第 69 字元。"""
    s = sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in line[:68])
    return len(line) >= 69 and line[68].isdigit() and s % 10 == int(line[68])
 
 
def parse_epoch(l1):
    yy, doy = int(l1[18:20]), float(l1[20:32])
    year = 2000 + yy if yy < 57 else 1900 + yy
    return datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(days=doy - 1)
 
 
def read_tle(path):
    lines = [ln.rstrip("\r\n") for ln in open(path, encoding="ascii", errors="replace") if ln.strip()]
    sats, bad = [], 0
    for k in range(0, len(lines) - 2, 3):
        name, l1, l2 = lines[k].strip(), lines[k + 1], lines[k + 2]
        if not (l1.startswith("1 ") and l2.startswith("2 ") and l1[2:7] == l2[2:7]
                and checksum_ok(l1) and checksum_ok(l2)):
            bad += 1
            continue
        n_rev_day = float(l2[52:63])
        ecc = float("0." + l2[26:33].strip())
        n = n_rev_day * 2 * math.pi / 86400.0
        a = (MU / n ** 2) ** (1.0 / 3.0)
        sats.append({"norad": int(l1[2:7]), "name": name, "epoch": parse_epoch(l1).isoformat(),
                     "incl_deg": float(l2[8:16]), "raan_deg": float(l2[17:25]), "ecc": ecc,
                     "n_rev_day": n_rev_day, "alt_km": a - R_EQ,
                     "perigee_km": a * (1 - ecc) - R_EQ, "apogee_km": a * (1 + ecc) - R_EQ})
    return sats, bad
 
 
def classify(sats, t_download):
    inc = np.array([s["incl_deg"] for s in sats])
    alt = np.array([s["alt_km"] for s in sats])
    for s in sats:
        age = (t_download - datetime.fromisoformat(s["epoch"])).total_seconds() / 86400.0
        s["epoch_age_day"] = round(age, 3)
        neigh = int(np.sum((np.abs(inc - s["incl_deg"]) < DI_DEG) & (np.abs(alt - s["alt_km"]) < DH_KM))) - 1
        if age > STALE_DAYS:
            s["status"] = "stale"
        elif s["ecc"] > MAX_ECC:
            s["status"] = "eccentric"
        elif neigh >= MIN_NEIGHBORS:
            s["status"] = "in_shell"
        else:
            s["status"] = "off_shell"      # 爬升、除役或孤立的衛星
    return sats
 
 
def linked_groups(items):
    """密度分群：只有核心點可擴展；非核心點歸入第一個觸及它的群。回傳由 items 組成的群列表。"""
    inc = np.array([s["incl_deg"] for s in items])
    alt = np.array([s["alt_km"] for s in items])
    near = lambda k: np.where((np.abs(inc - inc[k]) < LINK_I_DEG) & (np.abs(alt - alt[k]) < LINK_H_KM))[0]  # noqa: E731
    core = np.array([len(near(k)) - 1 >= MIN_CORE for k in range(len(items))])
    label = np.full(len(items), -1)
    groups = []
    for seed in np.where(core)[0]:
        if label[seed] >= 0:
            continue
        g = len(groups)
        label[seed] = g
        members, frontier = [seed], [seed]
        while frontier:
            nb = near(frontier.pop())
            nb = nb[label[nb] < 0]
            label[nb] = g
            members.extend(nb.tolist())
            frontier.extend(nb[core[nb]].tolist())
        groups.append([items[m] for m in members])
    groups += [[items[k]] for k in np.where(label < 0)[0]]      # 孤立點：各自成群（必小於 MIN_SHELL）
    return groups
 
 
def merge_layers(groups):
    """子層合併：傾角中位數相差 < MERGE_I_DEG 且高度範圍間隙 < MERGE_H_KM 者併為同一殼層（並查集）。"""
    st = [(float(np.median([s["incl_deg"] for s in g])), min(s["alt_km"] for s in g), max(s["alt_km"] for s in g))
          for g in groups]
    parent = list(range(len(groups)))
 
    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for a in range(len(groups)):
        for b in range(a + 1, len(groups)):
            gap = max(st[a][1], st[b][1]) - min(st[a][2], st[b][2])     # 兩段高度範圍的間隙（重疊為負）
            if abs(st[a][0] - st[b][0]) < MERGE_I_DEG and gap < MERGE_H_KM:
                parent[root(a)] = root(b)
    merged = {}
    for k, g in enumerate(groups):
        merged.setdefault(root(k), []).extend(g)
    return list(merged.values())
 
 
def shells(sats):
    """密度分群出子層 → 合併成殼層；未分入大殼層者，若傾角在殼層中位數 ±DI_DEG 且高度在殼層範圍 ±DH_KM 內則歸入，否則改判殼層外。"""
    dense = [g for g in linked_groups([s for s in sats if s["status"] == "in_shell"]) if len(g) > MIN_CORE]
    in_dense = {id(s) for g in dense for s in g}
    big, left = [], [[s] for s in sats if s["status"] == "in_shell" and id(s) not in in_dense]
    for g in merge_layers(dense):
        (big if len(g) >= MIN_SHELL else left).append(g)
    box = [(np.median([s["incl_deg"] for s in g]), min(s["alt_km"] for s in g), max(s["alt_km"] for s in g)) for g in big]
    for g in left:
        for s in g:
            hit = [k for k, (ci, lo, hi) in enumerate(box)
                   if abs(s["incl_deg"] - ci) < DI_DEG and lo - DH_KM < s["alt_km"] < hi + DH_KM]
            if hit:
                big[hit[0]].append(s)
            else:
                s["status"] = "off_shell"
    out = []
    for g in big:
        alt = [s["alt_km"] for s in g]
        out.append({"incl_deg": round(float(np.median([s["incl_deg"] for s in g])), 2),
                    "alt_km": round(float(np.median(alt)), 1),
                    "alt_range_km": [round(min(alt), 1), round(max(alt), 1)], "count": len(g)})
    return sorted(out, key=lambda x: -x["count"])
 
 
def main():
    t_dl = datetime.fromisoformat(open(os.path.join(TLE_DIR, "download_time.txt")).read().split()[1].replace("Z", "+00:00"))
    report = {"download_utc": t_dl.isoformat(), "criteria": {"stale_days": STALE_DAYS, "max_ecc": MAX_ECC,
              "shell_neighbor": {"d_incl_deg": DI_DEG, "d_alt_km": DH_KM, "min_neighbors": MIN_NEIGHBORS},
              "shell_dbscan": {"d_incl_deg": LINK_I_DEG, "d_alt_km": LINK_H_KM, "min_core": MIN_CORE, "min_shell": MIN_SHELL},
              "shell_merge": {"d_incl_deg": MERGE_I_DEG, "gap_alt_km": MERGE_H_KM}},
              "constellations": {}}
    print("TLE 下載時間 %s；過期門檻 %g 天；殼層準則：±%g° 且 ±%g km 內至少 %d 顆鄰居，且殼層至少 %d 顆"
          % (t_dl.strftime("%Y-%m-%d %H:%M UTC"), STALE_DAYS, DI_DEG, DH_KM, MIN_NEIGHBORS, MIN_SHELL))
    for c in CONSTELLATIONS:
        sats, bad = read_tle(os.path.join(TLE_DIR, c + ".tle"))
        classify(sats, t_dl)
        sh = shells(sats)
        cnt = {k: sum(s["status"] == k for s in sats) for k in ("in_shell", "off_shell", "eccentric", "stale")}
        ages = [s["epoch_age_day"] for s in sats]
        report["constellations"][c] = {"parsed": len(sats), "format_errors": bad, "status_counts": cnt,
                                       "epoch_age_day": {"median": round(float(np.median(ages)), 2),
                                                         "max": round(float(np.max(ages)), 2)},
                                       "shells": sh, "satellites": sats}
        print("\n[%s] 解析 %d 顆（格式錯誤 %d）；epoch 中位數 %.2f 天前、最舊 %.1f 天前"
              % (c, len(sats), bad, np.median(ages), np.max(ages)))
        print("  殼層內 %d ｜ 殼層外（爬升／除役） %d ｜ 偏心 %d ｜ 過期 %d"
              % (cnt["in_shell"], cnt["off_shell"], cnt["eccentric"], cnt["stale"]))
        for s in sh:
            print("  殼層：傾角 %6.2f°  高度 %6.1f km（%6.1f–%6.1f）  %5d 顆"
                  % (s["incl_deg"], s["alt_km"], s["alt_range_km"][0], s["alt_range_km"][1], s["count"]))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "tle_health.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, separators=(",", ":"))
    print("\n輸出：out/comms/tle_health.json")
    make_figure(report)
 
 
def make_figure(report):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#d9d8d3", "#fcfcfb"
    COL = {"in_shell": "#2a78d6", "off_shell": "#eb6834", "eccentric": "#52514e", "stale": "#b9b8b2"}
    for lang, L in figlang.languages(plt):
        LAB = {"in_shell": L("殼層內（運作中）", "In shell (operational)"),
               "off_shell": L("殼層外（爬升／除役）", "Off shell (raising / deorbiting)"),
               "eccentric": L("偏心軌道", "Eccentric"), "stale": L("資料過期", "Stale TLE")}
        fig, axes = plt.subplots(1, 2, figsize=(14, 5.8))
        fig.patch.set_facecolor(SURF)
        for ax, c in zip(axes, CONSTELLATIONS):
            R = report["constellations"][c]
            for st in ("stale", "eccentric", "off_shell", "in_shell"):
                ss = [s for s in R["satellites"] if s["status"] == st]
                if ss:
                    ax.scatter([s["incl_deg"] for s in ss], [s["alt_km"] for s in ss], s=9 if st == "in_shell" else 14,
                               color=COL[st], alpha=0.55 if st == "in_shell" else 0.9, lw=0,
                               label="%s %d" % (LAB[st], len(ss)))
            y0, y1 = ax.get_ylim()
            ax.set_ylim(y0, y1 + 0.45 * (y1 - y0))          # 上方留白放殼層表，避免遮住資料點
            rows = [L("殼層  傾角    高度    顆數", "Shell  incl.   alt.   sats")] + [
                "%d   %6.2f°  %5.0f km  %5d" % (j + 1, sh["incl_deg"], sh["alt_km"], sh["count"])
                for j, sh in enumerate(sorted(R["shells"], key=lambda x: (x["incl_deg"], x["alt_km"])))]
            ax.text(0.02, 0.97, "\n".join(rows), transform=ax.transAxes, va="top", ha="left", color=INK,
                    fontsize=8.5, family="monospace" if not L(1, 0) else None,
                    bbox={"facecolor": SURF, "edgecolor": GRID, "boxstyle": "round,pad=0.4"})
            ax.set_title("%s%s%s" % ("OneWeb" if c == "oneweb" else "Starlink", L("：", ": "),
                                     L("%d 顆中 %d 顆在運作殼層" % (R["parsed"], R["status_counts"]["in_shell"]),
                                       "%d of %d in operational shells" % (R["status_counts"]["in_shell"], R["parsed"]))),
                         color=INK, loc="left", fontsize=12)
            ax.set_xlabel(L("軌道傾角（°）", "Inclination (deg)"), color=INK2)
            ax.set_ylabel(L("平均高度（km）", "Mean altitude (km)"), color=INK2)
            ax.legend(loc="lower right", fontsize=8.5, frameon=False, markerscale=1.6)
            ax.set_facecolor(SURF)
            ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                ax.spines[s].set_color(GRID)
            ax.tick_params(colors=INK2, labelsize=8)
        fig.suptitle(L("S11a TLE 健檢：每個點是一顆衛星（TLE 下載 %s）" % report["download_utc"][:10],
                       "S11a TLE health check: one dot per satellite (TLE downloaded %s)" % report["download_utc"][:10]),
                     color=INK, fontsize=12, x=0.01, ha="left")
        fig.tight_layout(rect=(0, 0, 1, 0.95))
        dst = figlang.path(OUT, "tle_health", lang)
        fig.savefig(dst, dpi=150, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    main()