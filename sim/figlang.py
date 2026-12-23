# -*- coding: utf-8 -*-
"""
figlang.py — 出圖共用：中英雙語
 
每張圖固定輸出英文版 <name>_en.png；找得到中文字型時再多輸出中文版 <name>_zh.png。
用法：
    for lang, L in figlang.languages(plt):
        ...  畫圖，標籤寫成 L("中文", "English") ...
        fig.savefig(figlang.path(out_dir, "dec_overview", lang))
"""
import os
 
# 依序嘗試：繁中優先；Ubuntu 的 fonts-noto-cjk 在某些 matplotlib 版本只登記成 JP／SC 名稱，字形同樣涵蓋繁體
CJK_FONTS = ("Noto Sans CJK TC", "Noto Sans TC", "Noto Sans CJK HK", "Microsoft JhengHei", "PingFang TC",
             "Noto Sans CJK JP", "Noto Sans CJK SC")
 
 
def find_cjk_font():
    from matplotlib import font_manager
    names = {f.name for f in font_manager.fontManager.ttflist}
    return next((f for f in CJK_FONTS if f in names), None)
 
 
def languages(plt):
    """逐一產出 (lang, L)；L(zh, en) 回傳該語言的標籤，並同步切換字型。"""
    default_family = plt.rcParams["font.family"]
    yield "en", (lambda zh, en: en)
    cjk = find_cjk_font()
    if cjk is None:
        print("[圖] 找不到中文字型，只輸出英文版（sudo apt install -y fonts-noto-cjk && rm -rf ~/.cache/matplotlib）")
        return
    plt.rcParams["font.family"] = cjk
    yield "zh", (lambda zh, en: zh)
    plt.rcParams["font.family"] = default_family
 
 
def path(out_dir, name, lang):
    return os.path.join(out_dir, "%s_%s.png" % (name, lang))