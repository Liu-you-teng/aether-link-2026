# 概念圖（資訊圖）

這個資料夾的 8 張 PNG 由 `proposal/figures/diagrams/render.js` 產生（HTML/CSS 排版＋Tabler 向量圖示，
300 dpi；同名 .pdf 為向量版，論文投稿可用）。圖中數字全部取自 `proposal/build/numbers.json`，與正文同一來源。
`build_docx.js` 組版時自動嵌入，**實驗室不需要重新產生**。

| 檔名 | 章節 | 內容 |
|---|---|---|
| `system_overview.png` | 一、摘要 | 系統全景：太空（Sentinel-1、手機直連、OneWeb、Starlink）→ 災區現場 → 平台四步驟「觀測 → 證明 → 送出 → 上鏈」 |
| `pain_points.png` | 二-(2) | 颱風損害 → 四個痛點（信任為根源）→ 後果 |
| `architecture.png` | 三-1 | 四層架構：太空／現場／判定與調度／可驗證，標示對應步驟 S3–S14 |
| `swimlane.png` | 三-1 | 72 小時泳道圖：民眾／平台／電信／NCC，危害窗 → 黃燈 → 紅燈 → 結算 |
| `zk_analogy.png` | 三-2 | 零知識比喻：證明者（資料不離開現場）→ 公開的結論＋指紋 → 驗證者 |
| `validation_flow.png` | 三-3 | 真實資料 → S9–S14 模組 → 驗證結果，每列標示真實／實測／模擬 |
| `business_model.png` | 三-4 | 商業模式：電信、衛星業者、NCC、民眾、服務等級用戶；服務流與金流 |
| `benefits.png` | 四 | 六個廣域數字＋情境人物阿海的五個時刻 |

## 要換成自己畫的圖

用**同一個檔名**存成 PNG（寬 16 cm、300 dpi、白底）覆蓋即可；重新執行 `node proposal/build_docx.js` 就會換上。
注意：之後若有人再跑 `render.js`，會把手繪版覆蓋回程式版。

## 重新產生（數字改了才需要；需 playwright）

    python3 proposal/numbers.py && node proposal/figures/diagrams/render.js

配色與資料圖一致：OneWeb `#2a78d6`、Starlink `#eb6834`、手機直連 `#199e70`、地面 `#8c8c8c`、
遙測 `#7c5cd6`、定位 `#0e7490`、本平台 `#1f3a5f`；燈號 紅 `#d62f2f`、黃 `#eda100`。
