# P11-3：1.2.2 成分明細的溶劑表面張力改用混合計算的值

- 提出：使用者 2027-01-02 同意。決定見 DECISIONS D96（附件內）；`docs/PLAN.md` 第 28 列。
- 前提：P11-2 完成（1.2.1 已打包）。
- 範圍：成分明細「表面張力（25 °C）」的溶劑欄，改成和溶液表面張力、塗佈預測用同一個值：溶劑資料表 → 單體文獻表 → Parachor 三組的平均；文獻值不是 25 °C 時換算到 25 °C。原本只用 Parachor，所以 PGMEA、PGME、2-庚酮顯示缺值。
- 程式、測試與文件已由 Claude 寫好，放在 `docs/tasks/P11-3-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、本卡與附件。有其他未提交的修改就停下來回報。
2. `docs/PLAN.md` 和本卡跟本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P11-3-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P11-3-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後刪除附件資料夾，不提交。

附件的內容：

| 檔案 | 內容 |
|---|---|
| `src/ui/engine/ViscositySurfaceBlocks.tsx`、`viscositySurfaceRequests.ts`、`src/ui/results/ResultsPage.tsx` | 溶劑改用 `/surface-gradient` 單獨問一個成分；刪掉不再使用的 Parachor 範圍顯示；聚合物照舊 |
| `src/data/method_catalog.json` | 新增「文獻值（溶劑與單體表）」「文獻值換算到 25 °C」兩筆；Parachor 改寫成取平均 |
| `docs/DECISIONS.md`、`docs/MODELS.md`、`docs/verification/P8-使用者驗證清單.md` | D96、做法、驗證清單第 17 項加一行 |
| `tests/engine-ui/p8_52Surface.test.ts` | 新增三項測試，原有的不改 |

引擎（`engine/`）沒有改動。

## 三、預期數值

兩個配方的固體都是 PMMA `*CC(*)(C)C(=O)OC` 10 份（Mw 100000）。

| 配方的溶劑 | 成分明細的表面張力 mN/m | 狀態 | 溶液表面張力 mN/m |
|---|---|---|---|
| A：PGMEA `COCC(C)OC(C)=O` 90 份 | 27.6 | 換算值 | 28.6 |
| B：MEK `CCC(C)=O` 30 份 | 24 | 文獻值 | 28.4（四種溶劑混合） |
| B：PGME `COCC(C)O` 30 份 | 28 | 文獻值 | 同上 |
| B：環己酮 `O=C1CCCCC1` 20 份 | 34.5 | 換算值 | 同上 |
| B：二乙二醇二甲醚 `COCCOCCOC` 10 份 | 26.1 | 估算值 | 同上 |

兩個配方的 PMMA 都是 41.1。溶液表面張力、塗佈預測、潤濕的結果和 1.2.1 相同。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run build`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過介面測試 550 項通過，唯一失敗的一項是副本缺 PDF 檔；也用瀏覽器接真的引擎看過第三節兩個配方。`verify:layout` 與 `--scan-text` 沒跑過。
- 既有測試只准再改**比對程式版號**的預期值。其他測試失敗、`verify:layout` 有任何一格不通過，或黃金檔有任何不同，停下來回報，不要自行修改版面、判定條件或算法。

## 五、版號 1.2.2

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 歷史報告、舊任務卡、D92–D95 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.2.2.exe`。舊安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.2.2，提交編號就是打包用的提交。
   - 第三節兩個配方，數值與狀態和表格相同。
   - 點開 PGMEA 那一格：說明寫出文獻值 28.2 mN/m、20 °C，已換算到 25 °C；「看算法」能跳到計算方法頁的「文獻值換算到 25 °C」。
4. 匯出 CSV：用 `scripts/verification/layout-main.cjs` 的做法檢查配方 A，PGMEA 的表面張力是 27.6，不是缺值。
5. 截圖一張：配方 B 成分明細的表面張力那一列，只截自己啟動的視窗，放 `Desktop\程式\MoleForm\P11-3-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.2.2。
- `docs/PLAN.md`：第 28 列改為完成，寫日期與報告路徑。
- `docs/reports/P11-3-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不改潤濕表的算法；它的液體表面張力直接取文獻值，沒有換算溫度（例如 PGMEA 是 20 °C 的 28.2），這次維持原樣。
- 不改溶劑資料表、單體文獻表的數值。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不在結果頁加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不對整個桌面送鍵盤輸入，不截整個桌面。不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
