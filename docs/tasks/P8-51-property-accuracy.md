# P8-51：物性改善，並清掉結果頁的多餘標註

- 提出：使用者 2026-12-28 同意範圍。
- 使用者定的原則：**能算準就改算法；算不準就不放在結果頁；不用標註帶過。** 本卡新增的任何限制、出處一律寫在計算方法頁，**不可以在結果頁加新的提醒句、旗標或標籤**。
- **黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、書的基團表不變；`tg.compute_tg`、`cte.compute_cte`、`moisture.compute_moisture`、`parachor.compute_surface_tension` 等核心函式的回傳值不變**，只改取捨層（`method_resolve.py`、`fill_p8_10.py`、`component_tg.py`、引擎端點）與介面。
- 不加輸入欄位、不加新頁面。數值、公式、參考程式都已給定，不要自己找資料或改數字。

## 附件（`docs/tasks/P8-51-attachments/`，已在公開結構上跑過）

| 檔案 | 移到 | 用途 |
|---|---|---|
| `tg_public.py` | `engine/moleform_core/` | 公開資料集的相似結構 Tg |
| `tg_public_model.npz` | `src/data/` | 上面的模型（0.5 MB，已建好，直接用） |
| `tg_public_lamalab.csv` | `src/data/` | 原始資料（7,367 筆，只留結構與 Tg） |
| `build_tg_public.py` | `engine/scripts/` | 更新資料時重建模型用；**程式啟動與 CI 都不執行** |
| `similar_structure.py`、`similar_structure_training.csv` | `engine/moleform_core/`、`src/data/` | 表面張力、溶解度參數、熱膨脹 |
| `cured_moisture.py`、`cured_moisture_reactions.csv` | `engine/moleform_core/`、`src/data/` | 固化後吸濕量 |

- 用 `git mv` 移過去，附件資料夾最後不留檔案。可以依專案慣例調整讀檔、檢查與型別，**公式與數字不改**。
- `scripts/assemble-engine.mjs` 目前只複製程式碼裡提到的 `.csv`、`.json`，要加上 `.npz`，並確認四個新資料檔都打包進 `win-unpacked/resources/engine/data`（`tg_public_lamalab.csv` 執行時用不到，可不打包）。
- `THIRD_PARTY_NOTICES.md` 加：LAMALAB Curated Polymer Tg dataset，Kunchapu & Jablonka，CC BY 4.0，https://doi.org/10.5281/zenodo.15210035 ，只取結構與 Tg 兩欄並用來訓練模型。

## 一、Tg

`method_resolve.resolve_tg` 的順序改為：**公開資料法（最相似度 ≥ 0.65）＞ 書的基團加成 ＞ 新方法**。

- 公開資料法用 `tg_public.predict`，`method` 填 `publicTg`；± 用它回傳的 `uncertaintyK`。相似度低於 0.65、或不是兩個連接點的單元，走原本順序。
- 共聚物：每個單元各自走上面的順序，再依質量分率以 Fox 式合併；全部單元都是書的方法時維持現在的 Yg 加成。
- `component_tg._simple_inner`：凡是寫 `tr["method"] == "book"` 的分支，`publicTg` 也比照處理，也就是：
  - 有 K 與 Mn 時，無限分子量 Tg 用新值，扣掉同一個 K/Mn 修正量；
  - 沒有 K 時照樣用通用 K 修正（Tg ≥ 300 K 才做，現有規則）；
  - ± 的合併規則不變。
- 不動的部分：k／Tg 表的值、相對 Tg 法、環氧系列式、甲酚平均式、完全固化 Tg（`cure_prediction`）、小分子。
- 苯酚酚醛、甲酚酚醛的相似度是 0.56、0.62，會自動維持原本的方法，**結果必須不變**。

公開測試（計算方法頁用）：不含檢驗結構的 5 折交叉驗證平均差 21.7 °C；另外 65 個檢驗聚合物 28.2 → 21.5 °C；隨機抽 157 個 49.5 → 20.5 °C，兩兩比高低排對 80 → 95 %。

## 二、聚合物表面張力、溶解度參數、熱膨脹

`feats` ＝ `fill_p8_10._new_feats(smiles)` 加 `rho`（`pm.predict_unit(smiles)["values"]["density"]`）。

1. **表面張力** `fill.polymer_surface`：Table 8.7 有值時不變。沒有時：
   - γ ＝ Parachor γ ＋ `similar_structure.predict("surface_tension", …)`；Parachor γ ＝ `compute_surface_tension(smiles, 25.0, density=rho)` 各組有值的 `gamma` 平均。
   - γd、γp 用現在的方法算，再乘同一個比例，使 γd ＋ γp ＝ γ。
   - ± 3.2 mN/m。Parachor 沒有任何一組有值時維持現在的方法。
2. **溶解度參數** `_resolve_hsp`：文獻值（Table 7.8、A.2）不變。均聚物走書或 SP2008 時，**總 δ** 改為（原本的總 δ ＋ `predict("solubility_parameter", …)`）÷ 2，± 1.4 MPa^½。δD、δP、δH 與溶解判定不變。原本算不出總 δ 時仍缺值。
3. **熱膨脹（Tg 以下）**：線膨脹 β（ppm/K）＝ `predict("alpha_glassy", …)` × 100 ÷ 3，只顯示這一個值，取代原本兩種算法的範圍。± ＝ 0.38 × 100 ÷ 3 ＝ 13 ppm/K。
4. 共聚物：γ 與 β 依體積分率加權；總 δ 照現有共聚物做法，由各單元的分量合併，不套用第 2 點。

公開測試（留一法）：表面張力 26 筆 4.1 → 3.2 mN/m，排對 80 → 88 %；總 δ 35 筆 1.76 → 1.40，76 → 83 %；α 32 筆平均差 0.38×10⁻⁴/K，49 → 75 %。

## 三、吸濕量

1. **書的吸濕量一律除以 4.52**（`cured_moisture.SCALE`），在引擎端點的出口做（`/moisture`、配方吸濕量），核心函式不變。
2. **配方吸濕量用固化後的結構**：
   - 官能基莫耳數 `group_moles`；反應取 `analyze_crosslink` 的配對，同一規則只算一次，依起始溫度由低到高（沒有起始溫度的排最後，同值依規則表順序）；`reaction_events` → `cured_value`。
   - 沒有設定硬化溫度或時間時也照樣算（視為完全固化），此時依規則表順序。
   - 沒有配對，或規則不在 `cured_moisture_reactions.csv` 時，吸濕基團視為不變。
   - 介面要把催化劑以外的 Solid 成分與配對需要的資料送到引擎；引擎內重用現有函式，不在 TypeScript 重寫。
3. 小分子成分的吸濕量不再顯示（未固化的小分子沒有意義）；聚合物成分照顯示。
4. 原本「以硬化前的結構計算…」「書中沒有誤差資料（參考趨勢）」這類說明刪掉。

公開測試：5 種熱塑性塑膠（25 °C、50 % RH）加 5 種固化樹脂（飽和吸水），平均差 0.83 g／100 g，差距 0.3 以上的 43 組排對 38 組。4.52 就是由這 10 筆得出，計算方法頁要寫明。

## 四、從結果頁拿掉

資料、端點與計算程式保留，只是不顯示，也不出現在「要算哪些」的勾選清單（只控制該列的勾選項才移除）：

| 列 | 規則 |
|---|---|
| 混合介電常數 | 只有「Solid 全部是聚合物、每個 ε 都來自書或文獻值、而且沒有任何反應配對」時才顯示；其他情況不顯示，也不算缺值 |
| 小分子介電常數 | 來自描述值估算（`newMethod`）時不顯示；文獻值與 Bouteloup 2019 照顯示 |
| 熱膨脹（Tg 以上） | 一律不顯示 |
| 體積模數 K | 一律不顯示；剪切模數、泊松比、楊氏模數照顯示 |

- 不顯示就是整列消失，**不要**顯示「—」「缺值」或原因，也不計入「另有 N 項目前算不出」。
- 優化頁的目標若用到上述列，該目標選項一併移除；已儲存的配方檔有舊欄位時忽略，不可報錯。

## 五、清掉點開數字後的多餘說明

1. `ExplainPanel` 不再顯示「限制」一欄（計算方法頁本來就有）。保留：狀態、方法（含「看算法」）、預估誤差、這個數字自己的說明、統一備註（AGENTS 鐵則 2）。
2. 交聯起始溫度的說明刪掉下列句子，內容併入計算方法頁的限制（已有的不重複）：`ONSET_NOT_FULL_CURE`、`ONSET_CONVERSION_NOTE`、`ONSET_PKA_NOTE`、`ONSET_SIMILAR_NOTE`、`ONSET_CONC_LIMIT_NOTE`、`ONSET_RADICAL_NOTE`、`sameAsLine`。`same_as` 欄留在資料表，介面不用。
3. 由起始劑計算的 9 條，完成後說明只剩：反應名稱與「由起始劑分解速率計算」、起始劑與用量、恆溫起始溫度、95 % 溫度、活化能、出處（縮成一行「IUPAC、Tefera 1997、Nouryon；逐項見計算方法頁」）。
4. 其他列用同一個標準檢查 `src/ui` 產生的 `details`、`notes`、`reason`：
   - **留**：這個數字的中間值、用了哪些成分、出處、缺值原因、會影響使用者判斷這個配方的提醒（例如未加催化劑、硬化溫度不夠、有成分沒計入）。
   - **刪**：換任何配方都一樣的句子（方法限制、「參考趨勢」、「待審」、程式任務編號、檔名、欄位名）。計算方法頁沒有的就搬過去。
   - 判定文字（反應判定那一列）不變。
5. 報告附一張表：刪掉的每一句、原本在哪一列、搬到哪個方法。

## 六、硫醇–烯恢復硬化動力學

`thiol+alkene.allyl`、`thiol+vinyl.ether`、`thiol+norbornene`：使用者填了兩種升溫速率、而且算得出活化能時，恢復 P8-49 以前的硬化動力學。沒填時仍不適用。其他 6 條（含 `thiol+acrylate`）維持不適用。

## 七、測試

新增 `engine/tests/test_p8_51.py` 與對應的 vitest。

**A. 公開資料法 Tg**（`tg_public.predict`，容許 ±0.5 °C；相似度 ±0.005）

| 結構 | Tg °C | 相似度 |
|---|---|---|
| 聚苯乙烯 `*CC(*)c1ccccc1` | 93.8 | 1.0 |
| PMMA `*CC(*)(C)C(=O)OC` | 106.6 | 1.0 |
| PC `*Oc1ccc(C(C)(C)c2ccc(OC(*)=O)cc2)cc1` | 135.4 | 1.0 |
| PC 另一寫法 `*C(=O)Oc1ccc(C(C)(C)c2ccc(O*)cc2)cc1` | 135.4（與上一列相同） | 1.0 |
| PET `*OCCOC(=O)c1ccc(C(*)=O)cc1` | 73.5 | 1.0 |
| PGMA `*CC(*)(C)C(=O)OCC1CO1` | 69.8 | 1.0 |
| PMAA `*CC(*)(C)C(=O)O` | 156.2 | 1.0 |
| 聚羥基苯乙烯 `*CC(*)c1ccc(O)cc1` | 153.0 | 1.0 |
| PBMA `*CC(*)(C)C(=O)OCCCC` | 24.5 | 1.0 |
| PDMS `*O[Si](*)(C)C` | −124.6 | 1.0 |
| Kapton `*c1ccc(Oc2ccc(N3C(=O)c4cc5C(=O)N(*)C(=O)c5cc4C3=O)cc2)cc1` | 371.4 | 1.0 |
| 苯酚酚醛 `*Cc1cccc(*)c1O` | 相似度 0.561 → `resolve_tg` 維持原方法與原值 | |
| 鄰甲酚酚醛 `*Cc1cc(C)c(O)c(*)c1` | 相似度 0.621 → 同上 | |

**B. 表面張力、總 δ、線膨脹**（容許 γ ±0.1、δ ±0.05、β ±0.5）

| 結構 | γ mN/m | 總 δ MPa^½ | β ppm/K |
|---|---|---|---|
| 聚(甲基丙烯酸異丙酯) `*CC(*)(C)C(=O)OC(C)C` | 35.45 | 19.42 | 88.1 |
| 聚(丙烯酸苄酯) `*CC(*)C(=O)OCc1ccccc1` | 41.08 | 21.06 | 79.1 |
| 聚(乙烯基環己烷) `*CC(*)C1CCCCC1` | 32.71 | 17.80 | 91.3 |
| PC（同上） | 42.34 | 19.35 | 77.6 |
| 聚羥基苯乙烯（同上） | 49.62 | 22.61 | 82.0 |
| PMMA（同上） | 41.1（Table 8.7，不變） | 23.1（Table 7.8，不變） | 90.7 |
| 聚苯乙烯（同上） | 40.6（不變） | 20.1（不變） | 78.1 |

PC 的 γd ＋ γp 必須等於 42.34，且 γd：γp 與改版前相同。

**C. 配方吸濕量**（重量比；g 水／100 g；容許 ±0.01）

| 配方 | 相對濕度 | 結果 |
|---|---|---|
| DGEBA 87／間苯二胺 13 | 70 % | 1.487 |
| DGEBA 60／雙酚 A 40 | 70 % | 1.111 |
| DGEBA 60／苯酚酚醛 40 | 70 % | 1.191 |
| DGEBA 53／甲基六氫苯酐 47 | 70 % | 0.198 |
| BA-a 100 | 70 % | 1.302 |
| DGEBA 50／BA-a 50 | 70 % | 0.701 |
| MDI 52／雙酚 A 48 | 70 % | 1.299 |
| 苯酚酚醛 85／HMMM 15 | 70 % | 1.732 |
| PMMA 100 | 70 % | 0.299 |
| BA-a 100 | 100 % | 3.461 |

聚醯胺 6 `*NCCCCCC(*)=O` 單獨：50 % 1.76、70 % 2.64。

- 結構：DGEBA `CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1`；間苯二胺 `Nc1cccc(N)c1`；雙酚 A `CC(C)(c1ccc(O)cc1)c1ccc(O)cc1`；甲基六氫苯酐 `CC1CCC2C(=O)OC(=O)C2C1`；BA-a `CC(C)(c1ccc2c(c1)CN(CO2)c1ccccc1)c1ccc2c(c1)CN(CO2)c1ccccc1`；MDI `O=C=Nc1ccc(Cc2ccc(N=C=O)cc2)cc1`；HMMM `COCN(COC)c1nc(N(COC)COC)nc(N(COC)COC)n1`；苯酚酚醛同 A。
- 上表用硬化溫度 180 °C、180 秒的起始溫度排序。

**D. 顯示**

- 1：EGDMA 99／AIBN 1、MDI 52／雙酚 A 48、DGEBA 50／BA-a 50：結果頁沒有「混合介電常數」，「算不出」的項數沒有因此增加。
- 2：PMMA 50／聚苯乙烯 50：有「混合介電常數」。
- 3：任何配方都沒有「線膨脹係數（Tg 以上）」「體積模數」；小分子成分沒有吸濕量。
- 4：交聯起始溫度的說明不含第五節第 2 點的任何一句；`ExplainPanel` 沒有「限制」。
- 5：結果頁所有說明不含「任務 P」「參考趨勢」「待審」「.csv」。
- 6：硫醇–烯填兩種升溫速率時，硬化動力學與 P8-49 版（`git show f4fcefb`）相同。

**E. 新舊對照**：沿用 P8-50 的 70 筆請求。只有 Tg（及由它算出的混合 Tg、流動相關值）、聚合物表面張力（及接觸角等衍生值）、總 δ、Tg 以下熱膨脹、吸濕量可以變。逐類列出變化最大的 5 筆；其他數值零差異。

- 既有測試因本卡更新的，逐條列在報告。
- **預期值對不上、或黃金檔需要改時，停下來回報。**

## 八、文件

- 方法目錄：新增 `tg.public`（名稱「公開資料的相似結構」）；更新表面張力、溶解度參數、熱膨脹、吸濕量、起始溫度的公式、公開測試結果、限制與出處。吸濕量的公開數據出處：Polymer 40 (1999) 5513（TGDDM/DDS 6.8、DGEBA/mPDA 3.35 wt%）；DGEBA/TETA 2.8（ResearchGate 235531059）；環氧／酸酐約 0.5（Archimer 00512/62319）；BA-a 約 1.9（一般文獻值，低於 2）。
- `docs/DECISIONS.md` 新增一筆，寫入使用者的原則「能算準就改算法，算不準就不放在結果頁，不用標註帶過」；`AGENTS.md` 的介面規則也加這一句，之後的任務都適用。
- `docs/PLAN.md` 的 10zc 改為完成；報告 `docs/reports/P8-51-結果.md`。

## 九、不做

- 不改 pKa、logP、分解溫度、黏度、密度、折射率、小分子的 HSP。
- 不改反應規則、起始溫度數值與判定文字。
- 不讀、不改 `moleform-handoff`。

## 十、完成條件

- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 先提交（連同 `docs/PLAN.md` 未提交的修改）再 `npm run build` 與 `npm run dist --prefix desktop`（`assemble-engine` 不設時間限制）；**不執行安裝檔**，用 `win-unpacked` 檢查，只關自己啟動的程序。MoleForm 若正在執行，請使用者自己關閉
- [ ] 開啟 `win-unpacked` 後第一次分析的時間與改版前相比，增加不超過 2 秒
- [ ] 截圖：EGDMA 99／AIBN 1 的結果頁與起始溫度說明、DGEBA 60／苯酚酚醛 40 的結果頁與吸濕量說明、PMMA 50／聚苯乙烯 50 的結果頁與成分明細
- [ ] 推送，CI 通過；回報附 `win-unpacked` 執行檔與安裝檔的完整路徑
