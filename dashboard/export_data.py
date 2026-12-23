#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_data.py — 把實驗輸出（out/）整理成指揮艙網頁用的資料（dashboard/site/data/）

輸出
  site/data/bundle.js      window.AL = {...}：網頁所有數字與圖層（可直接以 file:// 開啟，也可放 GitHub Pages）
  site/data/sar_0626.png、sar_0708.png   丹娜絲 Sentinel-1 升軌 VV 灰階底圖（颱風前／登陸後 42 小時＋變化遮罩）

資料來源（皆為本專案既有輸出，數字與構想書同一來源 proposal/numbers.py）
  out/cases/danas_sar_change.json、danas_sar_figdata.npz、danas_sar_zk_batch*.json
  out/edge/packet_example.hex、out/comms/visibility.json、s12_results.json、s12b_review.json
  out/dec/metrics.json、cases/danas/telecom_timeline.json、hazard_facts.json
  proposal/figures/diagrams/icons.json（Tabler 圖示，MIT）

執行：python3 dashboard/export_data.py
"""
import json
import os
import struct
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "site", "data")
import importlib.util  # noqa: E402  （proposal/numbers.py 與標準庫同名，以檔案路徑載入）

spec = importlib.util.spec_from_file_location("al_numbers", os.path.join(ROOT, "proposal", "numbers.py"))
NUMS = importlib.util.module_from_spec(spec); spec.loader.exec_module(NUMS)
N = {k: {"d": disp, "v": v, "t": t} for k, disp, v, t, *_ in NUMS.N}


def load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def sar_image():
    """Sentinel-1 升軌 VV 灰階底圖兩張：颱風前 06-26（純影像）與登陸後 07-08（加上變暗成水遮罩）。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = np.load(os.path.join(ROOT, "out", "cases", "danas_sar_figdata.npz"), allow_pickle=True)
    water = d["wc"] == 80

    def render(key, fname, overlay):
        vv = d[key].astype(np.float32)
        g = np.clip((vv + 22.0) / 24.0, 0, 1)
        rgb = 0.18 + 0.78 * np.dstack([g, g, g])                 # 提亮，配淺色版面
        rgb[water] = rgb[water] * 0.22 + np.array([0.66, 0.78, 0.89]) * 0.78   # 常態水體（海、魚塭）近似地圖色，保留少量雷達紋理
        nan = ~np.isfinite(vv)
        rgb[nan] = np.array([0.93, 0.95, 0.97])
        if overlay:
            rgb[d["persist"]] = np.array([0.93, 0.55, 0.13])
            rgb[d["transient"]] = np.array([0.84, 0.18, 0.18])
        plt.imsave(os.path.join(OUT, fname), np.dstack([np.clip(rgb, 0, 1), np.where(nan, 0.0, 1.0)]))
        return vv.shape

    render("vv_s1_20250626_asc", "sar_0626.png", False)
    h, w = render("vv_s1_20250708_asc", "sar_0708.png", True)
    b = d["bounds"].tolist()                                  # [lon0, lat0, lon1, lat1]
    return {"lon0": b[0], "lat0": b[1], "lon1": b[2], "lat1": b[3], "w": int(w), "h": int(h)}


def packet():
    hexs = open(os.path.join(ROOT, "out", "edge", "packet_example.hex")).read().strip()
    b = bytes.fromhex(hexs)
    assert len(b) == 244 and zlib.crc32(b[:-4]) & 0xFFFFFFFF == struct.unpack(">I", b[-4:])[0]
    return {"hex": hexs, "cellKey": int.from_bytes(b[2:7], "big"), "epoch": struct.unpack(">Q", b[7:15])[0],
            "commitment": b[15:47].hex(),
            "fields": [["標頭", 0, 2], ["網格鍵、結算時段", 2, 15], ["承諾值", 15, 47], ["證明 A", 47, 79],
                       ["證明 B", 79, 143], ["證明 C", 143, 175], ["觀測者簽章", 175, 240], ["檢查碼", 240, 244]],
            "sms_payload": 134}


def cell_id(key):
    s = str(key)
    return "TW-%s-%s" % (s[:-5].zfill(5), s[-5:])


def main():
    os.makedirs(OUT, exist_ok=True)
    sar = load("out/cases/danas_sar_change.json")
    cells = [{"id": c["cell_id"], "lat": c["lat"], "lon": c["lon"], "d2": round(c["d2"], 2), "pass": bool(c["pass"]),
              "dark": c.get("dark_frac", 0), "e": c.get("e_db")} for c in sar["cells"]["post_asc_cells"]]
    batch = load("out/cases/danas_sar_zk_batch.json")
    res = load("out/cases/danas_sar_zk_batch.results.json")
    zk = [{"id": b["id"].split("|")[-1], "pair": b["id"].split("|")[1], "d2": round(b["float_d2"], 2),
           "expect": bool(b["expected_int_decision"]), "ok": bool(r["accepted"]), "ms": r.get("ms")}
          for b, r in zip(batch, res)]
    vis = load("out/comms/visibility.json")
    dv = vis["regions"]["danas"]["constellations"]
    e3 = load("out/comms/s12_results.json")["E3"]
    dec = load("out/dec/metrics.json")
    tl = load("cases/danas/telecom_timeline.json")
    icons = load("proposal/figures/diagrams/icons.json")
    want = ["sat", "tower", "towerOff", "radar", "drone", "sms", "packet", "cert", "chain", "shield", "gavel", "truck", "check", "x",
            "alert", "clock", "map", "users", "file", "key", "lock", "eye", "flag", "route", "router", "hourglass", "scale",
            "receipt", "search", "bolt", "storm", "rain", "phone", "phoneOff", "govt", "db", "exchange", "gauge", "hurricane"]
    data = {
        "generated": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M"),
        "num": N,
        "event": {"name": tl["event"]["name"], "landfall": tl["event"]["landfall"], "place": tl["event"]["landfall_place"],
                  "landfall_lonlat": [120.17, 23.38]},
        # 業者公告的六個重災區（[6]）；座標為區公所附近的約略位置，只作地圖標示
        "districts": [["東石", 23.459, 120.154], ["布袋", 23.378, 120.167], ["北門", 23.268, 120.130], ["學甲", 23.232, 120.180],
                      ["將軍", 23.199, 120.160], ["七股", 23.140, 120.140]],
        "focus": {"name": "臺南市七股區", "lat0": 23.04, "lat1": 23.20, "lon0": 120.04, "lon1": 120.20},
        "sar": {"img": "data/sar_0708.png", "img_pre": "data/sar_0626.png", "bounds": sar_image(), "cells": cells, "tau": 13.82,
                "pre": "2025-06-26 升軌", "post": "2025-07-08 升軌（登陸後 42 小時）",
                "cells_used": sar["cells"]["post_asc"]["cells_used"], "cells_pass": sar["cells"]["post_asc"]["pass"]},
        "zk": zk,
        "packet": packet(),
        "vis": {"t0": vis["t0_utc"], "step": vis["step_min"],
                "ow55": dv["oneweb"]["count"]["55"], "ow40": dv["oneweb"]["count"]["40"], "sl25": dv["starlink"]["count"]["25"],
                "ow_stats": dv["oneweb"]["stats"], "sl_stats": dv["starlink"]["stats"]},
        "e3": {k: e3[k] for k in ("fcfs", "claimed", "verified") if k in e3},
        "dec": {"policies": dec["policies"], "by_reason": dec.get("P2_by_reason", {}), "review": dec.get("P2r_pending_review", {})},
        "icons": {k: icons[k] for k in want if k in icons},
    }
    data["packet"]["cellId"] = cell_id(data["packet"]["cellKey"])
    with open(os.path.join(OUT, "bundle.js"), "w", encoding="utf-8") as f:
        f.write("// 自動產生：python3 dashboard/export_data.py（%s）— 請勿手改\n" % data["generated"])
        f.write("window.AL = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    kb = os.path.getsize(os.path.join(OUT, "bundle.js")) / 1024
    print("輸出 dashboard/site/data/bundle.js（%.0f KB）、sar_0626.png、sar_0708.png；網格 %d、證明 %d、封包網格 %s"
          % (kb, len(cells), len(zk), data["packet"]["cellId"]))


if __name__ == "__main__":
    main()
