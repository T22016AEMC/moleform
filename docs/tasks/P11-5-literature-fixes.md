# P11-5：1.2.4 表面張力、分解溫度、介電常數與 δD 的修正

- 提出：使用者 2027-01-02 同意。決定見 DECISIONS D98（附件內）；`docs/PLAN.md` 第 30 列。
- 前提：P11-4 完成（1.2.3 已打包）。
- 範圍：
  1. 表面張力：TEOS、環丁碸用文獻值；含矽或硫氧雙鍵的小分子有實測密度（文獻值或使用者填的）才計算，沒有就缺值並寫明要填密度。
  2. 分解溫度：四種烷基取代的加成型聚降冰片烯用文獻 Td95；主鏈含橋環、書又算不出的聚合物缺值。
  3. 介電常數：重複單元與公開文獻表相同的聚合物直接用文獻值，不附 ±；主鏈同時有 C–F 與 C–H 又沒有文獻值的缺值。
  4. 小分子 δD 算出超過 22.6 時，改由折射率換算。
  5. `layout-check.mjs --export` 補上第 5、6 個配方的檔名。
- 程式、測試與文件已由 Claude 寫好，放在 `docs/tasks/P11-5-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、`docs/references/MoleForm_文獻清單.xlsx`、本卡與附件。有其他未提交的修改就停下來回報。
2. `docs/PLAN.md`、文獻清單和本卡跟本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P11-5-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P11-5-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後刪除附件資料夾，不提交。

附件的內容（27 個檔案）：

| 檔案 | 內容 |
|---|---|
| `src/data/small_molecule_supplement.csv`、`td_tga_supplement.csv`、`parachor_supplement.csv`（新檔） | 補充的文獻值與增量。既有資料表不改 |
| `engine/moleform_core/parachor.py`、`surface_gradient.py`、`monomer_literature.py`、`interfacial.py` | 範圍第 1 項 |
| `engine/moleform_core/td_public.py`、`fill_p8_10.py`、`cure_prediction.py`、`engine/moleform_engine.py` | 範圍第 2 項 |
| `engine/moleform_core/method_resolve.py`、`mixing.py` | 範圍第 3、4 項 |
| `src/ui/engine/viscositySurfaceRequests.ts` | 四種請求多送使用者填的密度 |
| `scripts/verification/layout-check.mjs` | 範圍第 5 項 |
| `src/data/method_catalog.json`、`docs/MODELS.md`、`docs/DATA.md`、`docs/DECISIONS.md`、`docs/verification/P8-使用者驗證清單.md` | 說明、D98、驗證清單第 22–24 項 |
| `engine/tests/test_p11_5.py`（新檔）、`test_engine.py`、`test_p8_8_methods.py`、`test_p8_13.py`、`test_p8_30_copolymer_eps_hsp.py`；`tests/` 2 個檔案 | 新增測試；四個舊測試的預期改成新的做法 |

## 三、預期數值

**表面張力（25 °C，mN/m）**

| 結構 | 1.2.3 | 1.2.4 |
|---|---|---|
| TEOS `CCO[Si](OCC)(OCC)OCC` | 缺值 | 21.2 |
| MTMS `CO[Si](C)(OC)OC` | 缺值 | 23.0 |
| 環丁碸 `O=S1(=O)CCCC1` | 缺值 | 48.5 |
| DDS `Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1`，沒填密度 | 缺值 | 缺值，原因寫「填寫此成分的密度」 |
| DDS，密度填 1.33 | 缺值 | 64.3 |

**塗佈預測**：DGEBA `CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1` 100 份＋DDS 36.5 份（都在 Solid），底材勾矽晶圓：沒填 DDS 密度時缺值，原因提到 DDS；填 1.33 後有值，乾膜表面能約 48 mN/m。

**其他**

| 結構 | 項目 | 1.2.3 | 1.2.4 |
|---|---|---|---|
| 聚（5-丁基降冰片烯）`*C1C(*)C2CC1CC2CCCC` | Td95 | 534 °C | 380 °C |
| 聚降冰片烯 `*C1C(*)C2CC1CC2` | Td95 | 有值（偏高） | 缺值，原因寫主鏈含橋環 |
| PVDF `*CC(*)(F)F` | 介電常數 | 2.00 | 10 |
| PMMA `*CC(*)(C)C(=O)OC` | 介電常數 | 3.14 | 4.5 |
| 聚氟乙烯 `*CC(*)F` | 介電常數 | 1.94 | 缺值 |
| BA-a `CC(C)(c1ccc2OCN(c3ccccc3)Cc2c1)c1ccc2OCN(c3ccccc3)Cc2c1` | δD | 29.6 | 19.6 |
| DGEBA | δD | 22.9 | 18.3 |

配方③（苊烯–MMA 共聚物）的介電常數由約 3.0 變成約 3.8，不附 ±。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run build`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過：pytest 4232 項通過，11 項失敗是副本缺檔案，套用前就有；vitest 599 項通過，1 項失敗是副本缺 PDF。用瀏覽器模擬 `--scan-text`，6 個配方沒有內部字樣。副本沒有 Electron、沒有 xtb，也沒有電腦上的全部測試。
- `--scan-text` 若又找到內部字樣，把全部命中的前後文列出來，停下來回報。不要自行改文字，也不要放寬規則。
- 既有測試只准再改**比對程式版號**的預期值。其他測試失敗、`verify:layout` 有任何一格不通過，或黃金檔有任何不同，停下來回報。

## 五、版號 1.2.4

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 歷史報告、舊任務卡、D92–D97 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.2.4.exe`。舊安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.2.4，提交編號就是打包用的提交。
   - 第三節的數值都符合，包括 DDS 填密度前後的塗佈預測。
   - 點開 PVDF 的介電常數：寫文獻值與 1 kHz，沒有決定編號或任務編號。
4. 執行 `layout-check.mjs --export <暫存資料夾>`：6 個配方的 PDF、CSV 檔名都正確，沒有 `undefined`。看完刪掉暫存資料夾。
5. 截圖兩張：DGEBA＋DDS 填密度後的塗佈預測、PVDF 的介電常數說明。只截自己啟動的視窗，放 `Desktop\程式\MoleForm\P11-5-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.2.4。
- `docs/PLAN.md`：第 30 列改為完成，寫日期與報告路徑。
- `docs/reports/P11-5-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不自行補 DDS 或其他矽烷的密度，不改任何文獻數值。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不在結果頁加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不對整個桌面送鍵盤輸入，不截整個桌面。不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
