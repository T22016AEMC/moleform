# P8-53：發布前修正（完全固化 Tg、小分子密度與折射率、極性聚合物表面張力、畫面）

- 提出：Claude 2026-12-29 操作安裝版逐頁檢查後提出，使用者同意。
- 前提：P8-52 完成（110192b）。
- 計算部分 Claude 已寫好並在引擎副本跑過，附件在 `docs/tasks/P8-53-attachments/`，**照套即可，不要自己改寫或另調係數**。
- 黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表都不動。

## 一、套用附件

1. `cured_segment.py`、`small_liquid.py` → `engine/moleform_core/`
2. `build_small_liquid.py` → `engine/scripts/`；`small_liquid_coefficients.csv` → `src/data/`
3. `similar_structure_training.csv` → 覆蓋 `src/data/` 的同名檔（只有 surface_tension 的 target 改成實測值）
4. `epoxy_network_tg_validation.csv` → `engine/tests/data/`
5. `engine-changes.diff`：在專案根目錄執行 `git apply --ignore-whitespace docs/tasks/P8-53-attachments/engine-changes.diff`。套不上時，照 diff 內容用編輯工具逐段改，結果必須相同。
6. 引擎若有固定的模組清單或打包清單（自我檢查、`desktop` 打包設定、資料檔清單），把兩個新模組和一個新資料檔加進去。
7. 全部完成後刪掉附件資料夾。

## 二、計算內容（給審核用，程式已在附件）

### A. 完全固化 Tg

現況：網路基準只看環氧（DGEBA 用苯氧樹脂 96 °C），硬化劑沒有計入，換硬化劑幾乎比不出高低；DGEBA 以外的小分子環氧整個算不出。

新做法：環氧＋胺、酚、羧酸，而且參與反應的成分都不含連接點時，把環氧與硬化劑接成反應後的重複單元，用公開資料的相似結構法（`tg_public`）算基準 Tg，再加原本的 K_crl／Mc。最相似結構的相似度低於 0.65 時缺值，寫原因。多個環氧或硬化劑時以 Fox 式合併；不參與反應的聚合物依質量分率用 Fox 式併入。含連接點的成分（酚醛等）參與反應時照原本的方法，數值不變。

- `/crosslink/cure` 回覆多一個 `networkBase`（最外層），新做法時含 `segments`。
- 固化前 Tg 缺值時，完全固化 Tg 仍可算出；固化曲線、烤完 Tg 維持缺值。
- 預估誤差 ± 15 °C（10 個公開環氧網路：平均差 15.4、最大 37 °C；文獻值相差 5 °C 以上的 44 組中，40 組高低排對）。

### B. 小分子密度與折射率

沒有文獻值、也沒有使用者輸入時改用新式子：密度＝原子與環的體積加成（用專案已收錄的 110 筆小分子實測密度擬合），折射率＝Crippen 莫耳折射＋這個密度。含 H、C、N、O、F、S、Cl 以外元素的照舊。留一法誤差：密度 0.045 g/cm³、折射率 0.016。聚合物不變。

### C. 聚合物表面張力

書 Table 8.7 查不到時，直接由 26 個聚合物的實測值用相似結構法預測，不再以 Parachor 為起點（Parachor 對含氫鍵的聚合物嚴重偏高）。λ 由 0.3 改 0.1。誤差 ± 3.6 → **± 3.2 mN/m**，排對高低 87 %。Table 8.7 查得到的、溶劑、溶液都不變。

## 三、計算的測試（新檔 `engine/tests/test_p8_53.py`）

A 表：當量配比、100 % 反應，走 `/crosslink/analyze` → `/crosslink/cure`，下限–上限 °C，容許 ±0.5。結構用 `epoxy_network_tg_validation.csv`。

| 體系 | 預期 | 體系 | 預期 |
|---|---|---|---|
| DGEBA＋4,4′-DDS | 173.4–187.4 | DGEBA＋D400 | 38.5–50.9 |
| DGEBA＋DDM | 152.4–167.2 | DGEBF＋D230 | 86.5–102.5 |
| DGEBA＋IPDA | 165.9–181.1 | DGEBF＋D400 | 41.6–54.7 |
| DGEBA＋乙二胺 | 128.3–145.8 | TGMAP＋D400 | 76.0–105.5 |
| DGEBA＋D230 | 81.4–96.4 | TGDDM＋4,4′-DDS | 241.7–280.5 |

另測：
- 同一份資料：預測中點與文獻中點的平均差 ≤ 16 °C；文獻中點差 ≥ 5 °C 的配對中，排對的至少 40 組。
- DGEBA 換另一種 SMILES 寫法 `C1OC1COc1ccc(cc1)C(C)(C)c1ccc(cc1)OCC1CO1`：結果逐位相同。
- DGEBA 50＋DGEBF 50＋4,4′-DDS 38.1（質量份）：182.8–197.2。
- DGEBA 100＋IPDA 12.5＋D230 18.2：104.6–117.0。
- DGEBA 100＋4,4′-DDS 36.5＋PMMA 20（Mn 25000）：164.7–176.9。
- 1,4-丁二醇二縮水甘油醚 `C1OC1COCCCCOCC1CO1`＋IPDA：缺值，原因是公開資料中沒有夠相似的結構。
- 配方①（DGEBA＋苯酚酚醛）的完全固化 Tg 與改版前逐位相同。

B 表：`predict_unit`，密度 ±0.002、折射率 ±0.001（只用 2D 結構，各平台應相同）。

| 結構 | 密度 | 折射率 | 公開值（折射率） |
|---|---|---|---|
| DGEBA | 1.125 | 1.5435 | 1.573（Sigma-Aldrich 405493） |
| DGEBF | 1.160 | 1.5532 | — |
| HDDA `C=CC(=O)OCCCCCCOC(=O)C=C` | 1.025 | 1.4629 | 1.456（Sigma-Aldrich 246816） |
| 丙烯酸異莰酯 `C=CC(=O)OC1CC2CCC1(C)C2(C)C` | 1.006 | 1.4845 | 1.476（Sigma-Aldrich 392103） |
| IPDA `CC1(C)CC(N)CC(C)(CN)C1` | 0.922 | 1.4830 | — |
| 溴苯 `Brc1ccccc1` | 與改版前相同 | 與改版前相同 | — |

- `scripts/build_small_liquid.py` 重跑後，係數檔與附件相同（±1e-5）。跑完若檔案有變動就還原。

C 表：`polymer_surface` 的 γ。Claude 在 Linux 算出，3D 描述值在 Windows 會有小差異：Windows 與下表差 ≤ 1.0 mN/m 就採用 **Windows 實算值**寫進測試（容許 ±0.1，其他平台 ±1.0），並在報告列出；差超過 1.0 才停下來回報。

| 結構 | γ mN/m | 結構 | γ mN/m |
|---|---|---|---|
| PC `*Oc1ccc(C(C)(C)c2ccc(OC(*)=O)cc2)cc1` | 41.2 | 聚(乙烯基環己烷) `*CC(*)C1CCCCC1` | 37.3 |
| 聚羥基苯乙烯 `*CC(*)c1ccc(O)cc1` | 40.5 | 聚乙烯醇 `*CC(*)O` | 39.4 |
| 聚醯胺 6（兩種寫法逐位相同） | 44.4 | 聚丙烯酸 `*CC(*)C(=O)O` | 43.7 |
| 聚(甲基丙烯酸異丙酯) `*CC(*)(C)C(=O)OC(C)C` | 34.6 | 配方②的聚醯胺酸 | 42.1 |
| 聚(丙烯酸苄酯) `*CC(*)C(=O)OCc1ccccc1` | 41.8 | PET、PMMA、聚苯乙烯 | 44.6、41.1、40.6（文獻值不變） |

**要跟著改的舊測試**（Claude 已在副本跑過，引擎端只有這些會變，其他測試變動要先找原因）：
- `test_p8_51.py::test_b_gamma_delta_beta`、`test_p8_52.py::test_gamma_and_delta_values`：只改 γ 與它的 ±；δ、β 不變。
- `test_p8_8_methods.py::test_new_method_fill_is_labelled`：小分子密度的方法名稱與筆數（110 筆）。
- Claude 這邊缺資料檔而沒跑到的：`test_p6c_unit.py`、`test_p8_40.py`、`test_p8_41.py::test_http_endpoints`，以及需要 `docs/` 附件的幾項。它們若因小分子密度、折射率或由此算出的收縮率、混合密度、濃度、小分子 ε 而變，可以改預期值，報告列出「原值 → 新值」。
- 黃金檔比對若有任何一項不同，停下來回報。

## 四、畫面

1. **完全固化 Tg 的說明**（`CureCard.tsx`）：`networkBaseLines` 改讀回覆最外層的 `networkBase`。有 `segments` 時列出「環氧＋硬化劑：鏈段 Tg X °C」，多組時加占比；`components` 照原本的寫法。沒有 `segments` 時與現在相同。
2. **固化後密度**：`FormulaProperties` 顯示前處理：同時有 `mix-density` 與 `shrinkage`，而且兩者都有值時，那一列改成「固化後密度」，值＝混合密度 ÷（1 − 收縮率/100），± 依同一倍數換算；說明最前面加一行「固化前混合密度 X g/cm³；固化收縮 Y %」。其他情況照舊顯示「混合密度」。只改顯示，已發布的 `mix-density` 列不變（優化頁還在用）。DGEBA 100＋DDS 36.5 應為約 1.257 g/cm³。
3. **沒填硬化溫度**：引擎回 `needs: "cureTemp"` 時，硬化後反應程度、凝膠時間、烤完 Tg、反應到 95 % 約需四列標成 `optional: true`，不再算進「目前算不出」。配方物性下方那句改成「另有 N 項填了硬化溫度或材料數值就會算（配方頁的分析設定、成分設定的「進階」區）。」
4. **沒有溶劑時的表面張力梯度**：Liquid 區沒有成分時，不送請求、不列出這兩列。
5. **找最佳配比的圖**（`Layer1Cards.tsx`）：
   - `niceTicks` 改成整齊刻度：間距取 1、2、2.5、5 × 10ⁿ 中最接近且不小於 (上限−下限)/(count−1) 的，刻度為間距的整數倍並落在範圍內，用 `Number(v.toPrecision(12))` 去掉浮點尾數。
   - 全部數值 ≥ 0 時，縱軸下限不得小於 0。
   - 「目前」標在虛線下端（圖框內靠底），「最佳」維持在圓點上方，兩者不重疊。
   - DGEBA＋DDS 的縱軸應出現 0、0.5、1 或 0.2、0.4 這類刻度，不得出現 -0.0256、0.566。
6. **內部字樣**：
   - `Workbench.tsx`「整區使用同一種單位（D36）」去掉「（D36）」；`propertyRows.ts` 兩處「（D56）」「D57」去掉。
   - `CrosslinkPage.tsx` 說明的「審核狀態：…」「反應規則：…」與 `CureCard.tsx` 的「審核狀態：…」三行刪掉。
   - `plainText` 加一條：去掉「（規則 英數代號）」，例如「（規則 polyamic.imidization）」。引擎的文字不改。優化頁顯示引擎原因的地方若沒有經過 `plainText`，補上。
   - 做完後把配方①②③與 DGEBA＋DDS 的配方、結果（全部展開、逐格點開說明）、優化頁的文字掃一遍：不得出現 `D` 加數字的決定編號、`P8-` 編號、`待審`、`pending`、反應規則代號。做成自動測試；`verify:layout` 做得到就放在那裡。
7. **溶劑建議**：標題改「單一溶劑」「雙溶劑」；開頭說明的「列出 RED 小於 1（可能可溶（參考））的前 10 名」改「列出可能可溶的前 10 名（RED 小於 1；含羧酸的聚合物另依酸鹼作用判定）」；沒有候選時寫「沒有可能可溶的候選。」；刪掉「審核狀態」欄與 `reviewText`。測試或腳本用標題文字找元素的一併改。
8. **成分明細重複列**：用量單位是 g 時不列「目前用量（g）」（與「質量（g）」相同）；其他單位照列。
9. **對齊**：`.formula-table`、`.detail-table` 的 `th`、`td` 改 `vertical-align: top`；多行數值時，列名與第一行數值對齊。
10. **計算方法頁**：Claude 在背景操作時點各分類標題，沒有展開。請用滑鼠事件與鍵盤（Enter、空白鍵）各試一次；能展開就在報告寫「正常」，不能就修好。

## 五、計算方法頁（`method_catalog.json`）

- `cure.tg_full`：formula 補「環氧＋胺、酚、羧酸且參與反應的成分都是小分子時：網路基準＝環氧與硬化劑接成的重複單元，用公開資料的相似結構法算 Tg」；limit 補「10 個公開環氧網路檢驗：平均差 15 °C、最大 37 °C；環狀脂肪胺（IPDA）偏高約 20 °C，三官能環氧＋長鏈聚醚胺偏高約 37 °C；酚、羧酸沒有公開值檢驗」；scope 補相似度低於 0.65 缺值；pm 的 note 補「小分子環氧體系固定用 ± 15 °C」；source 補公開資料集（與 `publicTg` 同一筆）。
- 新增 `density.small_liquid`、`ri.small_liquid` 兩筆，內容照第二節 B，pm 指向 `descriptor_test_errors.csv` 的 `small_liquid`；`density.descriptor`、`ri.descriptor` 的小分子只剩含其他元素時使用，scope 註明。折射率的 ref 寫 Wildman & Crippen 1999, J. Chem. Inf. Comput. Sci. 39, 868（RDKit 內建）。結果頁點開小分子的密度、折射率要連到新的兩筆。
- `surface.solid_descriptor`：formula、source、limit、pm 照第二節 C 改寫，刪掉 Parachor 起點的描述。
- 說明文字若寫到舊誤差值（折射率 ±0.0215、密度 ±0.075、表面張力 ±3.6），一併更新。

## 六、文件

- `docs/DECISIONS.md` 補 D91（使用者 2026-12-29 同意）：第二節 A、B、C 三項做法，與「固化後密度」的顯示規則。
- `docs/MODELS.md` 補對應段落。
- `docs/PLAN.md` 10ze 改為完成。
- `docs/verification/P8-使用者驗證清單.md` 已由 Claude 更新。用新的 `win-unpacked` 把 A～D 實際跑一次；數字不同時改成實際值，報告逐項列「清單原值 → 實際值 → 原因」。第三節以外的原因，或結果變成缺值、判定相反時，停下來回報。

## 七、不做

- DETA、TETA（同時有一級與二級胺）與酸酐的固化後 Tg（PLAN 10zf）。
- 聚氨酯、雙馬來醯亞胺、硫醇–烯的完全固化 Tg：沒有公開值可以檢驗，維持缺值。
- 不加任何提醒句、旗標或標籤（D89）。
- 不執行安裝檔。

## 八、完成條件

- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 先提交（連同 `docs/PLAN.md` 與驗證清單未提交的修改）再 `npm run build`、`npm run dist --prefix desktop`；安裝檔由最後一次改到程式碼的提交打包，報告寫出提交編號與打包時間
- [ ] 用 `win-unpacked` 檢查，只關自己啟動的程序；MoleForm 正在執行時，請使用者自己關閉
- [ ] 截圖：DGEBA 100＋DDS 36.5 的結果頁（含完全固化 Tg 的說明）與優化頁、配方②的結果頁與優化頁
- [ ] 推送，CI 通過；報告 `docs/reports/P8-53-結果.md`
