# P11-1：1.2.0 塗佈預測，併入 26a 的四個小項

- 提出：使用者 2026-12-30；範圍與預設值已同意。決定見 DECISIONS D94（附件內）。
- 前提：P10-1 完成（1.1.0 已打包）。
- 範圍：配方頁勾選多種底材，結果頁並排列出底材表面能、溶液鋪展、回縮與針孔、乾燥與水中附著功；部分項目可選填實測值；版號 1.2.0 並打包。
- 程式、資料、測試與大部分文件已由 Claude 寫好，放在 `docs/tasks/P11-1-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、本卡與附件。有其他未提交的修改就停下來回報。
2. `docs/PLAN.md` 和本卡跟本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P11-1-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P11-1-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後刪除附件資料夾，不提交。

附件的內容：

| 檔案 | 內容 |
|---|---|
| `engine/moleform_core/coating.py`（新）、`engine/moleform_engine.py`、`desktop/bridge.cjs` | 塗佈預測的計算與端點 `/coating` |
| `src/data/substrates.csv`（新，48 列） | 底材數據，每列有出處；沒有公開數據的列留空 |
| `src/core/data/substrates.ts`、`src/ui/workbench/coatingSettings.ts`、`CoatingSection.tsx`、`FieldNote.tsx`（新）、`AnalysisSettingsPanel.tsx`、`fieldRules.ts`、`workbench.css`、`src/ui/results/analysis.ts`、`selection.ts` | 配方頁「塗佈底材」的勾選與欄位；設定跟著配方存檔；`FieldNote` 只是搬到自己的檔案 |
| `src/ui/engine/CoatingBlock.tsx`（新）、`viscositySurfaceRequests.ts`、`ViscositySurfaceBlocks.tsx`、`src/ui/results/ResultsPage.tsx`、`ResultsLayout.tsx`、`layout.ts`、`results.css` | 結果頁「塗佈預測」表；匯出 PDF、CSV 會一起帶出 |
| `src/data/method_catalog.json`、`src/ui/help/HelpPage.tsx` | 計算方法新增 5 筆；使用說明新增一節 |
| `src/ui/results/propertyCatalog.ts` | 26a①：小分子熔點只顯示文獻值，沒有就不顯示 |
| `src/data/packing_coefficient_k.csv`、`src/core/data/packingCoefficientK.ts` | 26a②：k 的出處改「使用者經驗係數」，數值不變 |
| `src/data/reaction_temperature.csv` | 26a③：馬來醯亞胺自聚的期刊名改為 Molecules，數值不變 |
| `AGENTS.md` | 26a④：不得對整個桌面送鍵盤輸入、不得截整個桌面；選填實測欄位的例外加上塗佈預測 |
| `docs/DECISIONS.md`、`docs/MODELS.md`、`docs/verification/P8-使用者驗證清單.md` | D94、方法段落、驗證清單第 17–19 項 |
| `engine/tests/test_p11_1.py`、`tests/workbench/p11_1Coating.test.ts`（新）；`p8_16Layout`、`p8_28Selection`、`packingK` 三個既有測試 | 既有測試的預期值因新增設定欄位、新增一個勾選項目、k 的出處文字而改 |

自由體積係數（`free_volume_coefficients.csv`、`free_volume_groups.csv`）的出處文字**不改**：黃金檔逐字比對這些文字，黃金檔不能動。畫面上的計算方法已寫「使用者定義的經驗法」。

## 三、預期數值（測試已包含）

PMMA `*CC(*)(C)C(=O)OC` 10 份、PGMEA `COCC(C)OC(C)=O` 90 份，膜厚留空（100 nm）：

| 底材 | 表面能 mN/m | 溶液鋪展 | 回縮與針孔 | 乾燥附著功 | 水中附著功 |
|---|---|---|---|---|---|
| 矽晶圓（原生氧化層） | 76.0 | 完全鋪展 | 穩定 | 109 | 10.1 |
| 矽晶圓＋HMDS | 29.0 | 部分潤濕，約 9° | 介穩 | 68.5 | 37.2 |
| 熱氧化 SiO2 | 73.1 | 完全鋪展 | 穩定 | 107 | 12.0 |
| 熱氧化 SiO2＋HMDS | 29.0 | 部分潤濕，約 9° | 介穩 | 68.5 | 37.2 |
| Al2O3（ALD） | 59.3 | 完全鋪展 | 穩定 | 98.7 | 26.2 |
| Cu（放在空氣中） | 42.8 | 完全鋪展 | —（不適用） | 82.6 | 37.3 |

GaAs 這類沒有公開數據的底材顯示「缺值」，填水與二碘甲烷接觸角後才有值。這是預期結果。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run build`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過：引擎 4043 項、介面 545 項通過，套用前後沒有新增失敗；並用瀏覽器接真的引擎看過配方頁與結果頁。副本缺檔，所以 `test_p6c_unit.py`、`test_p8_40.py`、部分介面測試與 `verify:layout`、`--scan-text` 沒跑過。
- 既有測試只准再改**比對程式版號**的預期值。其他既有測試失敗、`verify:layout` 有任何一格不通過，或黃金檔有任何不同，停下來回報，不要自行修改版面或算法。

## 五、版號 1.2.0

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 歷史報告、舊任務卡、D92、D93 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.2.0.exe`。舊安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.2.0，提交編號就是打包用的提交。
   - 第三節的配方與六種底材，結果和表格相同。
   - 軟烤溫度填 90：回縮與針孔加註「軟烤時膜不流動」。
   - 只填水接觸角：出現紅字，「分析」停用；補上二碘甲烷後恢復。
   - 舊版測試資料副本：配方①載入後，「塗佈底材」只勾矽晶圓，能分析。
4. 匯出 PDF、CSV：用 `scripts/verification/layout-main.cjs` 的做法檢查「塗佈預測」有在裡面。打包版的「另存新檔」視窗不操作，寫進報告請使用者按一次。
5. 截圖三張：配方頁的「塗佈底材」、結果頁的「塗佈預測」、點開一格回縮與針孔的說明。只截自己啟動的視窗，放 `Desktop\程式\MoleForm\P11-1-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.2.0。
- `docs/PLAN.md`：第 26、26a 列改為完成，寫日期與報告路徑。
- `docs/reports/P11-1-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不調整底材數據、公式或判斷門檻；不補沒有數據的底材。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不在結果頁加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不對整個桌面送鍵盤輸入，不截整個桌面。不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
