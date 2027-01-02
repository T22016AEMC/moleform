# P11-4：1.2.3 完整檢查後的修正

- 提出：使用者 2027-01-02 同意。決定見 DECISIONS D97（附件內）；`docs/PLAN.md` 第 29 列。
- 前提：P11-3 完成（1.2.2 已打包）。
- 範圍：
  1. 塗佈預測的軟烤判斷：有成分沒算進配方 Tg、而且軟烤溫度低於它時，寫「無法判斷膜會不會流動」，不再寫「膜不流動」。
  2. 吸濕量：聚合物含書的表沒有、但會吸水的基團（醯亞胺、碸基、三級醯胺、含氮芳香環）時缺值，不再當成零；配方中這類成分超過 5 wt% 時配方值也缺值。
  3. 潤濕：液體表面張力和成分明細用同一個值（25 °C），溶劑資料表沒有的溶劑也算得出來。
  4. 小分子的線膨脹係數不再列成缺值，顯示「—」。
  5. 說明文字與反應位點名稱不再出現任務編號、欄位名稱、官能基代號、溶劑代號。
  6. `--scan-text` 讀畫面上全部的說明框（以前只讀第一個），加掃官能基代號與欄位名稱，配方由 4 個增為 6 個。
- 程式、測試與文件已由 Claude 寫好，放在 `docs/tasks/P11-4-attachments/changes.diff`。Claude Code 負責套用、跑完整測試、改版號、打包、寫報告，不改做法。

## 一、開始前

1. 執行 `git status`。未提交的應該只有 `docs/PLAN.md`、本卡與附件。有其他未提交的修改就停下來回報。
2. `docs/PLAN.md` 和本卡跟本卡的成果一起提交。

## 二、套用附件

在專案根目錄執行：

```
git apply --check --ignore-whitespace docs/tasks/P11-4-attachments/changes.diff
git apply --ignore-whitespace docs/tasks/P11-4-attachments/changes.diff
```

`--check` 失敗就停下來回報，不要手動改寫。套用後刪除附件資料夾，不提交。

附件的內容（30 個檔案）：

| 檔案 | 內容 |
|---|---|
| `engine/moleform_core/coating.py` | 新增選填欄位 `filmTgUpperOnly`；判斷不了時 `flows` 是 `null` |
| `engine/moleform_core/moisture.py` | 會吸水的基團沒有涵蓋時缺值；例外與 5 wt% 門檻 |
| `engine/moleform_core/interfacial.py` | `/wetting` 的液體給了密度時，表面張力改用 25 °C 的同一個值；沒給密度時結果不變 |
| `engine/moleform_core/site_activity.py` | 位點名稱補上羧酸等；光起始劑用總稱 |
| `engine/moleform_engine.py`、`cure_shrinkage.py`、`fill_p8_10.py`、`hsp.py`、`parachor.py`、`pka.py`、`property_methods.py`、`surface_gradient.py` | 只改給使用者看的文字，數值不變 |
| `src/ui/engine/`、`src/ui/results/` 共 6 個檔案 | 送出上面的新欄位；小分子不列線膨脹係數；說明文字拿掉任務編號與反應規則代號 |
| `scripts/verification/layout-check.mjs` | 範圍第 6 項 |
| `src/data/method_catalog.json`、`docs/MODELS.md`、`docs/DECISIONS.md`、`docs/verification/P8-使用者驗證清單.md` | 說明、D97、驗證清單第 20、21 項 |
| `engine/tests/test_p11_4.py`（新檔）、`test_p11_1.py`、`test_p7_4_shrinkage.py`、`test_p7_5_pka.py`；`tests/` 3 個檔案 | 新增測試；兩個舊測試的預期文字依新的說明修改 |

## 三、預期數值

**配方 A**：PMMA `*CC(*)(C)C(=O)OC` 10 份（Solid，Mw 100000）、TMPTA `C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C` 8 份（Solid）、PGMEA `COCC(C)OC(C)=O` 90 份（Liquid），底材勾矽晶圓，軟烤溫度 90：
- 表格上方最後一段：「軟烤 90 °C；配方 Tg 低於 105 °C，有成分未計入，無法判斷膜會不會流動」。
- 拿掉 TMPTA 再分析：「軟烤 90 °C 低於配方 Tg 105 °C，膜不流動，來不及回縮」（和 1.2.2 相同）。
- 線膨脹係數：PMMA 91 ± 13 ppm/K，TMPTA、PGMEA 是「—」。

**配方 B**：PMMA 10 份，溶劑為二乙二醇二甲醚 `COCCOCCOC`、γ-丁內酯 `O=C1CCCO1`、甲醇 `CO` 各 10 份：
- 潤濕：二乙二醇二甲醚、甲醇都是「完全潤濕（接觸角 0°）」，不是缺值；γ-丁內酯「部分潤濕（接觸角 19.8°）」（1.2.2 是 23.3°，差在溫度改成 25 °C）。

**吸濕量**（25 °C、相對濕度 70 %，g 水／100 g）：

| 結構 | 1.2.2 | 1.2.3 |
|---|---|---|
| PMDA–ODA 聚醯亞胺 `[*:1]c1ccc(Oc2ccc(N3C(=O)c4cc5C(=O)N([*:2])C(=O)c5cc4C3=O)cc2)cc1` | 0.0302 | 缺值 |
| 聚醚碸 `[*:1]Oc1ccc(S(=O)(=O)c2ccc([*:2])cc2)cc1` | 0.0446 | 缺值 |
| PMMA | 0.299 | 0.299 |
| DGEBA 100＋DDS 36.5（配方值） | 1.33 | 1.33 |

**位點名稱**：聚甲基丙烯酸 `[*:1]CC([*:2])(C)C(=O)O` 是「羧酸」；光起始劑 907 `CSc1ccc(C(=O)C(C)(C)N2CCOCC2)cc1` 是「光自由基起始劑」。

## 四、測試

- 全部跑完：pytest、vitest、`npm run typecheck`、`npm run build`、`npm run verify:layout`、`--scan-text`。
- Claude 在副本跑過：pytest 4199 項通過，11 項失敗是副本缺檔案，套用前就有；vitest 551 項通過，1 項失敗是副本缺 PDF。用瀏覽器模擬新的 `--scan-text`，6 個配方全部通過。副本沒有 Electron、沒有 xtb，也沒有電腦上的全部測試。
- `--scan-text` 若又找到內部字樣（例如 xtb 有執行時才出現的說明），把全部命中的前後文列出來，停下來回報。不要自行改文字，也不要放寬規則。
- 既有測試只准再改**比對程式版號**的預期值。其他測試失敗、`verify:layout` 有任何一格不通過，或黃金檔有任何不同，停下來回報。

## 五、版號 1.2.3

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json`：只改本專案自己的 `version`（lock 檔是最上層與 `packages[""]` 兩處），不更新任何套件。
- 歷史報告、舊任務卡、D92–D96 不改。

## 六、推送、打包、檢查

1. 提交、推送，三個 CI 工作全部通過後才打包；之後不再改程式碼。
2. `npm run build`、`npm run dist --prefix desktop`，產生 `MoleForm-Setup-1.2.3.exe`。舊安裝檔不刪。
3. 用 `win-unpacked` 與測試資料**副本**檢查，不要開啟使用者的「我的配方」和「資料庫」：
   - 「關於 MoleForm」是 1.2.3，提交編號就是打包用的提交。
   - 第三節的配方、吸濕量與位點名稱都符合。
   - 點開聚醯亞胺的吸濕量：說明寫書的表沒有會吸水的基團。
4. 匯出 CSV：用 `scripts/verification/layout-main.cjs` 的做法檢查配方 A，塗佈預測的標題有「無法判斷膜會不會流動」。
5. 截圖兩張：配方 A 的塗佈預測、配方 B 的潤濕表。只截自己啟動的視窗，放 `Desktop\程式\MoleForm\P11-4-畫面截圖\`。

## 七、文件（打包後更新、提交、推送，不動程式碼）

- `docs/verification/P8-使用者驗證清單.md`：開頭的版本、提交編號、打包時間與安裝檔路徑改成 1.2.3。
- `docs/PLAN.md`：第 29 列改為完成，寫日期與報告路徑。
- `docs/reports/P11-4-結果.md`：測試結果、改了哪些版號測試、提交編號、打包時間、檔案大小、SHA-256、需要使用者決定的事。

## 八、不做

- 不補 DDS、環丁碸、MTMS、TEOS 的表面張力；不改聚降冰片烯的分解溫度、PVDF 的介電常數、苯并㗁嗪的溶解度參數。這些在 `docs/PLAN.md` 第 30 列，要先查文獻。
- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表；不讀也不改 `moleform-handoff`；不新增套件。
- 不在結果頁加提醒句、旗標或標籤（D89）。
- 不執行安裝檔；只關閉自己啟動的程序。MoleForm 正在執行而擋住打包時，請使用者自己關閉。
- 不對整個桌面送鍵盤輸入，不截整個桌面。不用 PowerShell 寫文字檔。

## 九、完成條件

- [ ] 附件原樣套用，附件資料夾已刪除
- [ ] 第四節全部通過，黃金檔零變更
- [ ] CI 通過後打包，第六節檢查全部符合
- [ ] 文件更新並推送，`git status` 乾淨
