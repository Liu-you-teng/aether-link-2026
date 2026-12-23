# 實作構想書（S15）

| 檔案 | 用途 |
|---|---|
| `chapters/*.md` | 各章文字原始檔（**所有修改都改這裡**，不要直接改 Word 檔） |
| `numbers.py` | 數字登錄表：每個數字的顯示文字、類型（真實／實測／模擬／假設）、來源步驟與實驗輸出路徑 |
| `figures/make_figures.py` | 12 張資料圖（期刊風格），讀 `out/` 實驗輸出，寫到 `figures/out/` |
| `figures/manual/` | 9 張概念圖由團隊美編放這裡，檔名與尺寸見該資料夾 README |
| `build_docx.js` | 組版程式：A4、標楷體 14 pt、單行、段距 3 pt；`figures/out` 或 `figures/manual` 有同名 PNG 就嵌入，否則留虛線框 |
| `build/AETHER-LINK_實作構想書.docx` | 產出（在 Windows Word 開啟 → 更新目錄 → 另存 PDF） |

邊界：預設為電子送件版，左右各 2.5 cm、無裝訂邊，版心置中（文字寬 16 cm）。
要印刷裝訂時把 `build_docx.js` 的 `BINDING` 改成 `true`，變成上下左右 2 cm＋左側裝訂邊 1 cm。

## 實驗室產生流程（在專案根目錄執行）

    cd proposal && npm install && cd ..          # 第一次才需要，安裝 docx 9.7.1
    python3 cases/danas/sar_change.py            # 產生 out/cases/danas_sar_figdata.npz（雷達圖用）
    python3 proposal/figures/make_figures.py     # 12 張資料圖；缺輸入的圖會列出並略過
    python3 proposal/numbers.py --check          # 逐筆比對構想書數字與 out/ 實驗輸出
    python3 proposal/numbers.py && node proposal/build_docx.js

只重畫某幾張圖：`python3 proposal/figures/make_figures.py e1_necessity uplink_cdf`

章節原始檔語法見 `build_docx.js` 檔頭。
