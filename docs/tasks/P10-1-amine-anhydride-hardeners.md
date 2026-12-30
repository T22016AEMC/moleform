# P10-1：1.1.0 補上 DETA、TETA 類硬化劑，清掉舊的「已匯出」訊息

- 提出：Claude 2026-12-30（使用者同意）。決定見 DECISIONS D93（附件內）。
- 前提：P9-2 完成（1.0.0 已發布）。
- 範圍：環氧同時配一級與二級脂肪胺時，補上凝膠點、交聯密度、完全固化 Tg；重新分析後不再顯示上次的匯出訊息；版號 1.1.0 並打包。
- 檔名有「anhydride」是沿用交接文件；酸酐驗證沒過，本卡**不做**酸酐。
- 程式、測試與大部分文件已由 Claude 寫好，放在 `docs/tasks/P10-1-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、`docs/plans/`（交接文件與 `1.1.0-prototype.py`）、本卡與附件。有其他未提交的修改就停下來回報。
2. 上述檔案（附件資料夾除外）和本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P10-1-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P10-1-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後，附件資料夾刪除，不提交。

附件改到的檔案：

| 檔案 | 內容 |
|---|---|
| `engine/moleform_core/layer1.py` | 規則剛好是一級、二級脂肪胺兩條時合成一側；其他多規則組合照舊不支援 |
| `engine/moleform_core/cured_segment.py` | 一級與二級的 N 都是反應位點（原本一次只取其中一種） |
| `engine/moleform_core/cure_prediction.py`、`engine/moleform_engine.py` | 起始溫度、反應程度、凝膠時間、烤完 Tg 接上合併後的凝膠點；合併時回覆多 `ruleIds` |
| `src/ui/results/ExportBar.tsx`、`exportFlow.ts` | 匯出訊息記住當時的分析編號，重新分析後不顯示 |
| `src/ui/help/HelpPage.tsx` | 「目前算不出來的」第一條改成兩條 |
| `src/data/method_catalog.json` | `reaction.miller_macosko`、`cure.tg_full` 的適用範圍與限制 |
| `docs/DECISIONS.md`、`docs/MODELS.md`、`docs/verification/P8-使用者驗證清單.md` | D93、方法段落、DETA 與匯出訊息兩項檢查 |
| `engine/tests/test_p10_1.py`、`tests/workbench/p10_1ExportMessage.test.ts`、`tests/workbench/p9_1Help.test.ts` | 新測試 17 項與 4 項；使用說明的測試改認新文字 |

## 三、預期數值（`test_p10_1.py` 已包含）

DGEBA `CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1`，沒有填硬化溫度。

| 配方（質量份） | 完全固化 Tg °C | 理想凝膠轉化率 | Mc g/mol |
|---|---|---|---|
| DGEBA＋DETA `NCCNCCN`，當量 | 119.6–140.0 | 0.500 | 636 |
| DGEBA＋TETA `NCCNCCNCCN`，當量 | 114.5–136.7 | 0.447 | 584 |
| DGEBA＋TEPA `NCCNCCNCCNCCN`，當量 | 110.0–133.5 | 0.408 | 552 |
| DGEBA＋胺乙基哌嗪 `NCCN1CCNCC1`，當量 | 107.6–117.8 | 0.707 | 1280 |
| DGEBA 100＋乙二胺 `NCCN` 4.4＋哌嗪 `C1CNCCN1` 12.6 | 111.8–119.8 | 0.708 | 1621 |
| DGEBA 100＋乙二胺 8.83（和 1.0.0 相同） | 128.3–145.8 | 0.577 | 741 |

- DGEBA＋DETA 填硬化溫度、沒填實測 DSC：反應程度、凝膠時間、烤完 Tg 維持缺值，原因是缺活化能。這是預期結果。
- 維持不支援：DETA＋4,4′-DDM、DETA＋雙酚 A、環氧＋酸酐。畫面只寫原因，不加註記。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過引擎測試，沒有新增失敗；副本缺檔，所以 `test_p8_40.py`、`test_p8_53.py::test_b_coefficients_rebuild_matches`、完整的 vitest 與 `verify:layout` 還沒跑過。
- 既有測試只准改**比對程式版號**的預期值。其他既有測試失敗，或黃金檔有任何一項不同，停下來回報。

## 五、版號 1.1.0

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 其他寫死 1.0.0 當作「目前版本」的程式或測試一併改；歷史報告、舊任務卡、D92 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.1.0.exe`。1.0.0 的安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.1.0，提交編號就是打包用的提交。
   - DGEBA 100＋DETA 12.1：完全固化 Tg 約 120–140 °C，凝膠點有值。
   - 示範配方匯出 CSV 後看到「已匯出」；按「分析」重算後訊息消失；再匯出一次又會出現。
   - P9-1 留下的舊版測試資料副本：配方與資料都還在，配方①能分析。
4. 截圖兩張：DGEBA＋DETA 的結果頁（點開完全固化 Tg）、使用說明的「目前算不出來的」。放 `Desktop\程式\MoleForm\P10-1-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.1.0。
- `docs/PLAN.md`：10zf 與第 25 列改為完成，寫日期與報告路徑；酸酐沒通過的紀錄保留。
- `docs/reports/P10-1-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不做酸酐、芳香胺＋脂肪胺、胺＋酚；不調整任何係數。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
