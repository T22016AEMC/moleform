# 黃金檔（凍結的比對資料）

TypeScript 計算模組已於 P8-33 退役，本資料夾的黃金檔凍結；要改只能由任務卡明確指示。

## 這些檔案是什麼

- 退役前由 TypeScript 計算模組（`src/core/properties/*`、`crosslink/analyze`、`layer1` 等）匯出的輸入與輸出（任務 M00～M05）。
- Python 引擎的測試（`engine/tests/test_golden_*.py`、`test_golden_m05.py`）照舊與它們逐字比對（規則見 `engine/tests/golden_compare.py`）。
- 它們**不再由 TypeScript 重新產生**：產生程式（`scripts/golden/`）已刪除。內容與 P8-32（`c17cf9f`）時逐位相同。
- `csv.json` 裡嵌入的資料表原文是退役時的內容，不會跟著 `src/data/*.csv` 改變；改 `src/data/*.csv` 不需要、也不可以改黃金檔。

## 防止被改動

- `SHA256SUMS` 記錄每個 `*.json` 的 SHA-256。CI 的 `golden-fresh` 工作會核對這份清單（檔案被改、少一個或多一個都會失敗），再跑 Python 與黃金檔的比對。
- 任務卡明確指示要改黃金檔時，同一個提交要一併更新 `SHA256SUMS`（在本資料夾執行 `sha256sum *.json > SHA256SUMS`），並在任務報告寫明原因。
- 黃金檔記錄的 RDKit.js 版本（`rdkitjs` 欄）必須與引擎的 RDKit 版本相同，否則 Python 測試拒絕比對（`golden_compare.py`）。升級 RDKit 時黃金檔無法重產，需要任務卡決定怎麼處理。

## 仍用黃金檔驗證的 TypeScript 函式

`tests/crosslink/layer1/keptFunctions.test.ts` 重播 `layer1.json` 裡介面仍使用的第 1 層函式（`groupTotals`、`buildSystem`、`splitFunctionality`、`groupMoles`、`defaultScanSettings`、`checkScanSettings`、`expressAmounts`、`describeAmounts`），證明它們的輸出與退役前逐位相同。
