# AETHER-LINK 穹頂鏈｜指揮艙展示頁

丹娜絲颱風「臺南七股」案例的指揮艙：指揮官六個步驟（選取七股 → 衛星鏈路可用率 → 讀取災變證書 → 比較派遣方案 → 核准調度 → 可稽核紀錄），加上三種驗證情境（正常通過、竄改與重放被拒、證據不足保留待確認）。

純靜態網頁，不需要伺服器、不需要安裝任何套件；可直接雙擊開啟，也可放上 GitHub Pages。

## 資料夾

```
dashboard/
  export_data.py        從 out/ 產生網頁資料（數字與構想書同一來源 proposal/numbers.py）
  README.md
  site/                 ← 整個資料夾就是網站
    index.html
    .nojekyll
    assets/style.css
    assets/app.js
    data/bundle.js      export_data.py 產生，請勿手改
    data/sar_0626.png   Sentinel-1 颱風前底圖
    data/sar_0708.png   Sentinel-1 登陸後 42 小時底圖＋變化遮罩
```

## 使用

```bash
cd ~/aether-link-2026
python3 dashboard/export_data.py          # 實驗結果有更新時重跑；需要 numpy、matplotlib
```

開啟方式擇一：

- 直接在檔案總管雙擊 `dashboard/site/index.html`（Chrome 或 Edge）
- 本機伺服器：`python3 -m http.server 8000 -d dashboard/site`，瀏覽 http://localhost:8000

## 錄影

畫面固定為 1920 × 1080，會等比縮放到視窗大小。錄影前按 F 進入全螢幕。

| 按鍵 | 功能 |
|---|---|
| → 或 Space ／ ← | 下一步／上一步 |
| 0–6 | 跳到該步驟 |
| V | 驗證情境 |
| P | 自動播放全流程（約 2 分鐘，含橘色游標） |
| R | 重設 |
| H | 操作說明 |

網址加上 `?autoplay=1` 開啟即自動播放；加上 `#3` 直接開到步驟 3。

## 放上 GitHub Pages

1. 在 GitHub 建立新的公開儲存庫（例如 `aether-link-dashboard`）。
2. 把 `dashboard/site/` 裡的**所有檔案**（含 `.nojekyll`）上傳到儲存庫根目錄。
3. Settings → Pages → Source 選 `Deploy from a branch`，Branch 選 `main`、資料夾 `/ (root)`，按 Save。
4. 約一分鐘後網址為 `https://<你的帳號>.github.io/aether-link-dashboard/`。

## 資料類型標示

每張卡片右上角都有標籤：真實（官方紀錄、衛星影像、星座軌道）、實測（實驗室電腦實際執行）、模擬（以真實資料校準的情境）、本地測試鏈（Foundry）。七股三家業者的停機回報與派遣方案的「宣稱」為模擬；雷達影像、網格判定、16 份零知識證明、244 位元組封包與合約燃料為真實資料或實測紀錄。
