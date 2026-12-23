#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inspect_s1.py — 把 Sentinel-1 的 32-bit 浮點 GeoTIFF 轉成看得見的圖，並列出每景的數值摘要
 
為什麼需要：原始 TIFF 存的是雷達後向散射係數（線性物理量，多在 0.001–1 之間），
一般看圖軟體與 VS Code 無法顯示。這支程式把它換成 dB（10·log10），固定色階 −25～0 dB 輸出 PNG。
 
輸入：data/raw/s1/s1_YYYYMMDD_{asc,desc}/ 內的 *_VV_(Raw).tiff、*_VH_(Raw).tiff（波段 1＝數值、波段 2＝dataMask）
     以及 *_RGB_ratio.tiff（參考彩色圖）
輸出：out/cases/s1_quicklook/<景>_VV.png、<景>_VH.png、<景>_RGB.png（原解析度，可直接在 VS Code 點開）
     out/cases/s1_overview_{en,zh}.png（六景 VV 並排總覽）
 
執行：python3 cases/danas/inspect_s1.py
"""
import glob
import math
import os
import sys
 
import numpy as np
 
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import figlang  # noqa: E402
 
S1_DIR = os.path.join(ROOT, "data", "raw", "s1")
OUT = os.path.join(ROOT, "out", "cases")
DB_MIN, DB_MAX = -25.0, 0.0         # 固定色階：所有景用同一把尺，才能互相比較
ROLE = {"20250626": ("颱風前", "pre"), "20250708": ("颱風後 42 h", "post +42 h"), "20250720": ("退水後", "recovery"),
        "20250628": ("颱風前", "pre"), "20250704": ("颱風前（雜訊基準）", "pre (noise baseline)"),
        "20250710": ("颱風後 3.5 天", "post +3.5 d")}
 
 
def read_band(path):
    """回傳 (數值, 有效遮罩, 範圍 bounds)。"""
    import rasterio
    with rasterio.open(path) as r:
        a = r.read().astype("float64")
        bounds = tuple(r.bounds)
    mask = (a[-1] > 0) if a.shape[0] > 1 else np.isfinite(a[0])
    return a[0], mask & np.isfinite(a[0]), bounds
 
 
def to_db(v, mask):
    db = np.full(v.shape, np.nan)
    ok = mask & (v > 0)
    db[ok] = 10.0 * np.log10(v[ok])
    return db
 
 
def scenes():
    out = []
    for d in sorted(glob.glob(os.path.join(S1_DIR, "s1_*_*"))):
        if not os.path.isdir(d):
            continue
        name = os.path.basename(d)
        date, orbit = name.split("_")[1], name.split("_")[2]
        files = {}
        for key, pat in (("VV", "*_VV_(Raw).tiff"), ("VH", "*_VH_(Raw).tiff"), ("RGB", "*_RGB_ratio.tiff")):
            hit = glob.glob(os.path.join(d, pat))
            files[key] = hit[0] if hit else None
        out.append({"name": name, "date": date, "orbit": orbit, "files": files})
    return sorted(out, key=lambda s: (s["orbit"], s["date"]))
 
 
def save_gray_png(db, path):
    import matplotlib.pyplot as plt
    img = np.clip((db - DB_MIN) / (DB_MAX - DB_MIN), 0, 1)
    rgba = plt.get_cmap("gray")(np.nan_to_num(img))
    rgba[np.isnan(db)] = (1.0, 1.0, 1.0, 1.0)        # 無資料＝白色
    plt.imsave(path, rgba)
 
 
def save_rgb_png(path_in, path_out):
    import matplotlib.pyplot as plt
    import rasterio
    with rasterio.open(path_in) as r:
        a = r.read().astype("float64")
    rgb = np.moveaxis(a[:3], 0, -1)
    hi = np.nanpercentile(rgb, 99) if np.nanmax(rgb) > 1.0 else 1.0
    plt.imsave(path_out, np.clip(np.nan_to_num(rgb / hi), 0, 1))
 
 
def main():
    import matplotlib
    matplotlib.use("Agg")
    sc = scenes()
    if not sc:
        print("找不到 data/raw/s1/s1_*_* 資料夾")
        return
    qdir = os.path.join(OUT, "s1_quicklook")
    os.makedirs(qdir, exist_ok=True)
    print("%-18s %7s %10s %10s   %s" % ("scene", "valid", "VV med dB", "VH med dB", "quicklook"))
    for s in sc:
        vv, mvv, bounds = read_band(s["files"]["VV"])
        vh, mvh, _ = read_band(s["files"]["VH"])
        s["vv_db"], s["bounds"] = to_db(vv, mvv), bounds
        vh_db = to_db(vh, mvh)
        save_gray_png(s["vv_db"], os.path.join(qdir, s["name"] + "_VV.png"))
        save_gray_png(vh_db, os.path.join(qdir, s["name"] + "_VH.png"))
        if s["files"]["RGB"]:
            save_rgb_png(s["files"]["RGB"], os.path.join(qdir, s["name"] + "_RGB.png"))
        print("%-18s %6.1f%% %10.2f %10.2f   out/cases/s1_quicklook/%s_{VV,VH,RGB}.png"
              % (s["name"], 100 * mvv.mean(), np.nanmedian(s["vv_db"]), np.nanmedian(vh_db), s["name"]))
    print("（中位數含海面，海面亮度隨風浪變化，尚不可解讀為淹水；S13 會先扣除常態水體）")
    make_overview(sc)
 
 
def make_overview(sc):
    import matplotlib.pyplot as plt
    INK, INK2, SURF = "#0b0b0b", "#52514e", "#fcfcfb"
    asc = [s for s in sc if s["orbit"] == "asc"]
    desc = [s for s in sc if s["orbit"] == "desc"]
    ncol = max(len(asc), len(desc))
    for lang, L in figlang.languages(plt):
        fig, axes = plt.subplots(2, ncol, figsize=(3.4 * ncol + 2.6, 11), squeeze=False)
        fig.patch.set_facecolor(SURF)
        im = None
        for row, group, lab in ((0, asc, L("升軌（傍晚 18 時）", "Ascending (18:00 local)")),
                                (1, desc, L("降軌（清晨 6 時）", "Descending (06:00 local)"))):
            for j in range(ncol):
                ax = axes[row][j]
                ax.set_facecolor("white")
                if j >= len(group):
                    ax.axis("off")
                    continue
                s = group[j]
                b = s["bounds"]
                im = ax.imshow(s["vv_db"], cmap="gray", vmin=DB_MIN, vmax=DB_MAX, extent=(b[0], b[2], b[1], b[3]),
                               interpolation="nearest")
                ax.set_aspect(1 / math.cos(math.radians((b[1] + b[3]) / 2)))
                d = s["date"]
                ax.set_title("%s-%s-%s  %s" % (d[:4], d[4:6], d[6:], L(*ROLE.get(d, ("", "")))),
                             color=INK, fontsize=9.5, loc="left")
                ax.tick_params(colors=INK2, labelsize=7)
                if j == 0:
                    ax.set_ylabel(lab, color=INK, fontsize=11)
        cb = fig.colorbar(im, ax=axes, shrink=0.6, pad=0.06)
        cb.set_label(L("VV 後向散射（dB）：暗＝平滑水面，亮＝建物、粗糙地表", "VV backscatter (dB): dark = smooth water, bright = buildings"),
                     color=INK2)
        fig.suptitle(L("丹娜絲颱風 Sentinel-1 六景（白色＝拍攝帶外無資料；登陸 2025-07-06 23:40 布袋）",
                       "Typhoon Danas, six Sentinel-1 scenes (white = outside swath; landfall 2025-07-06 23:40, Budai)"),
                     color=INK, fontsize=12, x=0.02, ha="left")
        dst = figlang.path(OUT, "s1_overview", lang)
        fig.savefig(dst, dpi=130, facecolor=SURF)
        plt.close(fig)
        print("[圖] 已存檔：%s" % os.path.relpath(dst, ROOT))
 
 
if __name__ == "__main__":
    main()