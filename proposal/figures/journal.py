# -*- coding: utf-8 -*-
"""
journal.py — 構想書與論文共用的期刊級出圖樣式

版面：以 Word 實際尺寸出圖（全寬 16 cm），字級即印刷字級：標籤 9 pt、刻度 8 pt、子圖代號 10 pt 粗體。
外框：四邊皆有框線、刻度朝內、上下左右皆有刻度與次刻度（物理期刊常見樣式）。
字型：英數 STIX（Times 系，matplotlib 內建）；中文 Noto Serif CJK TC（明體），找不到時依序退回其他 CJK 字型。
顏色：參考調色盤（已用驗證腳本檢查色盲安全）；實體固定配色，不隨圖改變：
      OneWeb 藍、Starlink 橘、手機直連 D2D 綠、地面網路灰；本平台（強調）藍、對照組灰。
輸出：proposal/figures/out/<名稱>.png（300 dpi，嵌入 Word）＋ .pdf（向量，論文投稿用）
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402
from matplotlib.ticker import AutoMinorLocator  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
CM = 1 / 2.54
FULL_W = 16.0 * CM            # Word 版面可用寬度 16.0 cm

# ---------------------------------------------------------------- 顏色（參考調色盤，白底驗證通過）
ONEWEB, STARLINK, D2D = "#2a78d6", "#eb6834", "#199e70"
GROUND = "#8c8c8c"
OURS, BASE, BASE2 = "#2a78d6", "#a6a6a6", "#d0d0d0"
INK, INK2, GRID = "#111111", "#4d4d4d", "#e3e3e3"
STATE = {"CONFIRMED": "#d62f2f", "SUSPECTED": "#eda100", "REJECTED": "#3d3d3d", "NONE": "#f2f2f2"}

_CJK_PREF = ["Noto Serif CJK TC", "Noto Serif TC", "Source Han Serif TC", "PMingLiU", "MingLiU",
             "Noto Sans CJK TC", "Noto Sans TC", "Noto Sans CJK HK", "Microsoft JhengHei", "PingFang TC",
             "Noto Serif CJK JP", "Noto Sans CJK JP", "Noto Serif CJK SC", "Noto Sans CJK SC", "AR PL UKai TW"]
# WSL／Windows：系統沒有 Noto 時，借用 Windows 內建的新細明體／微軟正黑體
_WIN_FONTS = ["/mnt/c/Windows/Fonts", "C:/Windows/Fonts"]
_WIN_FILES = ["mingliu.ttc", "msjh.ttc"]


def cjk_font():
    names = {f.name for f in fm.fontManager.ttflist}
    if not any(n in names for n in _CJK_PREF[:10]):
        for d in _WIN_FONTS:
            for fn in _WIN_FILES:
                fp = os.path.join(d, fn)
                if os.path.exists(fp):
                    try:
                        fm.fontManager.addfont(fp)
                    except Exception:  # noqa: BLE001
                        pass
        names = {f.name for f in fm.fontManager.ttflist}
    for n in _CJK_PREF:
        if n in names:
            return n
    raise SystemExit("找不到中文字型：請安裝 fonts-noto-cjk（sudo apt install fonts-noto-cjk）")


def setup():
    cjk = cjk_font()
    plt.rcParams.update({
        "font.family": ["STIXGeneral", cjk], "mathtext.fontset": "stix",
        "font.size": 9, "axes.labelsize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
        "axes.linewidth": 0.8, "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": INK, "ytick.color": INK, "xtick.direction": "in", "ytick.direction": "in",
        "xtick.top": True, "ytick.right": True, "xtick.major.size": 3.5, "ytick.major.size": 3.5,
        "xtick.minor.size": 2, "ytick.minor.size": 2, "xtick.major.width": 0.7, "ytick.major.width": 0.7,
        "xtick.minor.visible": True, "ytick.minor.visible": True,
        "lines.linewidth": 1.4, "lines.markersize": 4.5, "legend.frameon": False, "legend.handlelength": 1.8,
        "axes.grid": False, "savefig.dpi": 300, "figure.dpi": 100, "pdf.fonttype": 42, "axes.unicode_minus": False,
    })
    return cjk


def fig(h_cm, w_cm=16.0, **kw):
    return plt.figure(figsize=(w_cm * CM, h_cm * CM), **kw)


def panel(ax, letter, x=-0.02, y=1.02):
    ax.text(x, y, "(%s)" % letter, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


def minor(ax, x=True, y=True):
    if x and ax.get_xscale() == "linear":
        ax.xaxis.set_minor_locator(AutoMinorLocator())
    if y and ax.get_yscale() == "linear":
        ax.yaxis.set_minor_locator(AutoMinorLocator())


def clean_bars(ax):
    """長條圖：類別軸不需要次刻度與上方刻度。"""
    ax.tick_params(axis="x", which="both", top=False, bottom=False)
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())


def save(f, name, note=""):
    os.makedirs(OUT, exist_ok=True)
    png, pdf = os.path.join(OUT, name + ".png"), os.path.join(OUT, name + ".pdf")
    f.savefig(png, dpi=300, facecolor="white")
    f.savefig(pdf, facecolor="white")
    plt.close(f)
    print("  [圖] %-22s → proposal/figures/out/%s.png %s" % (name, name, note))
