# P11-2：1.2.1 塗佈預測表版面，溶液表面張力改用混合計算值

- 提出：使用者 2027-01-02 同意。決定見 DECISIONS D95（附件內）。
- 前提：P11-1 完成（1.2.0 已打包）。
- 範圍：
  1. 塗佈預測表：「溶液接觸角」獨立一列，「溶液鋪展」只寫判斷；軟烤時膜會不會流動改寫在表格上方；橫向捲動時項目名稱固定在左邊，右邊還有欄位時邊緣有陰影。
  2. 配方物性的「溶液表面張力」改為配方全部成分混合後的計算值，和塗佈預測同一個值。
  3. `verify:layout` 的配方①固定勾六種底材，並檢查最右欄能捲到、項目名稱有固定。
- 程式、測試與文件已由 Claude 寫好，放在 `docs/tasks/P11-2-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、本卡與附件。有其他未提交的修改就停下來回報。
2. `docs/PLAN.md` 和本卡跟本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P11-2-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P11-2-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後刪除附件資料夾，不提交。

附件的內容：

| 檔案 | 內容 |
|---|---|
| `src/ui/engine/CoatingBlock.tsx` | 新增「溶液接觸角」一列；軟烤說明移到表格上方 |
| `src/ui/results/results.css` | 塗佈預測表：固定第一欄、右側陰影、欄名可換行 |
| `src/ui/engine/ViscositySurfaceBlocks.tsx`、`src/ui/results/ResultsPage.tsx`、`selection.ts` | 「溶液表面張力」改取 `/surface-gradient` 回覆的混合值；只勾「表面張力與潤濕」、沒勾「表面張力梯度」時也會顯示 |
| `scripts/verification/layout-check.mjs` | 配方①勾六種底材；新增塗佈預測表的判定 |
| `src/data/method_catalog.json`、`src/ui/help/HelpPage.tsx`、`docs/MODELS.md`、`docs/DECISIONS.md`、`docs/verification/P8-使用者驗證清單.md` | 說明文字、D95、驗證清單第 17、18 項 |
| `tests/engine-ui/p8_41Gradient.test.ts`、`tests/workbench/p11_1Coating.test.ts` | 新增兩項測試；塗佈預測表的預期文字依新的列修改 |

引擎（`engine/`）沒有改動。

## 三、預期數值

PMMA `*CC(*)(C)C(=O)OC` 10 份（Solid，Mw 100000）、PGMEA `COCC(C)OC(C)=O` 90 份（Liquid），軟烤溫度 90，膜厚留空：

- 配方物性「溶液表面張力」：28.6 mN/m。塗佈預測表格上方的溶液表面張力也是 28.6 mN/m。
- 表格上方最後一段：「軟烤 90 °C 低於配方 Tg 105 °C，膜不流動，來不及回縮」。

| 底材 | 溶液鋪展 | 溶液接觸角 | 回縮與針孔 |
|---|---|---|---|
| 矽晶圓（原生氧化層） | 完全鋪展 | 0° | 穩定 |
| 矽晶圓＋HMDS | 部分潤濕 | 8.74° | 介穩 |
| 熱氧化 SiO2 | 完全鋪展 | 0° | 穩定 |
| 熱氧化 SiO2＋HMDS | 部分潤濕 | 8.74° | 介穩 |
| Al2O3（ALD） | 完全鋪展 | 0° | 穩定 |
| Cu（放在空氣中） | 完全鋪展 | 0° | — |

表面能與附著功的數值和 1.2.0 相同。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run build`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過介面測試 547 項通過，套用前後沒有新增失敗；也用瀏覽器接真的引擎看過 1024、1280、1920 寬。副本沒有 Electron，所以 `verify:layout` 與 `--scan-text` 沒跑過。
- 既有測試只准再改**比對程式版號**的預期值。其他測試失敗、`verify:layout` 有任何一格不通過，或黃金檔有任何不同，停下來回報，不要自行修改版面、判定條件或算法。

## 五、版號 1.2.1

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 歷史報告、舊任務卡、D92–D94 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.2.1.exe`。舊安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.2.1，提交編號就是打包用的提交。
   - 第三節的配方與六種底材，結果和第三節相同。
   - 再多勾幾種底材（共 12 種以上）：表格可以捲到最右欄，項目名稱固定在左邊；右邊還有欄位時有陰影，捲到底陰影消失。
   - 矽晶圓＋HMDS 的配方接觸角填 20：「溶液接觸角」是 20°，「溶液鋪展」是部分潤濕，兩格色點都是紫色。
   - 「要算哪些」取消「表面張力梯度」、保留「表面張力與潤濕」：溶液表面張力仍是 28.6 mN/m，兩列梯度不顯示。
4. 匯出 PDF、CSV：用 `scripts/verification/layout-main.cjs` 的做法檢查「溶液接觸角」那一列有在裡面。打包版的「另存新檔」視窗不操作。
5. 截圖兩張：12 種以上底材的塗佈預測表，捲到中間與捲到底各一張。只截自己啟動的視窗，放 `Desktop\程式\MoleForm\P11-2-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.2.1。
- `docs/PLAN.md`：第 27 列改為完成，寫日期與報告路徑。
- `docs/reports/P11-2-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不改底材數據、公式、判斷門檻；不改成分明細的「表面張力」欄。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不在結果頁加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不對整個桌面送鍵盤輸入，不截整個桌面。不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
