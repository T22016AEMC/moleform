# 資料表說明（DATA）

MoleForm 的化學資料放在 `src/data/` 的四個 CSV。**目前 `functional_groups.csv` 有 39 列、`reaction_rules.csv` 有 55 列**（任務 016 的 `hydroxyl.phenolic`、`ether.epoxide`、`epoxy+phenol`；任務 P7-1A 的反應規則 A 批 11 個官能基與 13 條規則，環氧與酚醛體系；任務 P7-1B 的 B 批 15 個官能基與 25 條規則，縮合與加成體系；任務 P7-1C 的 C 批 9 個官能基與 12 條規則，自由基體系；任務 P7-2 的 D 批 2 個官能基與 4 條規則（馬來醯亞胺自聚、ene 後續共聚、苯并㗁嗪＋環氧、肟封端異氰酸酯解封端），並依 D67 由公開文獻補入部分規則的 `temp_min_c`／`temp_max_c` 與 `bond_volume_change`；D65、D67，新列皆 `pending`，命中列表見 `docs/verification/phase7-反應規則A-命中列表.md`、`B`、`C`、`D`（D 列表末尾有本卡填入數值的總表））；其餘表只有標題列（任務 009、016）；資料由使用者提供的書籍、論文或成熟套件的內建值轉錄（AGENTS.md 鐵則 3、DECISIONS D18），不得憑記憶填寫。

| 檔案 | 用途 | 每一列是 |
|---|---|---|
| `functional_groups.csv` | 官能基 SMARTS | 一個官能基 |
| `reaction_rules.csv` | 反應規則（D35） | 一條反應規則 |
| `group_contributions.csv` | 基團貢獻參數 | 一個基團的一個參數值（長表） |
| `solvents.csv` | 溶劑物性 | 一個溶劑的一個物性值（長表） |

## 檔案格式

- CSV，編碼 **UTF-8 含 BOM**（Excel 才能正確顯示中文）。
- 清單型欄位內有多個值時用 **`|`** 分隔，例如 `CCO|CCCO`。值本身不可含 `|`。
- 欄位內有逗號或換行時，整個欄位要用雙引號包起來（Excel 存檔時會自動處理）。
- 標題列必須與下面的欄位**完全一致（名稱與順序）**，否則檢查失敗。
- 數字欄位只放數字（可為小數、負數、科學記號）；沒有值就留空。
- 錯誤訊息中的「第 N 列」：標題列是第 1 列，第一筆資料是第 2 列。

## 共用欄位（四個表的最後六欄）

| 欄位 | 說明 | 規則 |
|---|---|---|
| `source_type` | 出處類型 | 只能是 `book`、`paper`、`package`、`self`、`user`（使用者提供，D43） |
| `source` | 書名、論文、或套件名稱 | 必填；`source_type=user` 時須為「使用者提供」 |
| `source_detail` | 頁碼、表格編號；`package` 時為套件版本；`user` 時為提供日期 | 必填；`source_type=user` 時須為日期（YYYY-MM-DD） |
| `source_original` | `package` 時，套件引用的原始文獻 | `source_type=package` 時必填 |
| `review_status` | 使用者審核狀態 | 只能是 `pending`、`approved`（D17） |
| `notes` | 備註 | `source_type=self` 時必填，說明為何自行撰寫（D22） |

## functional_groups.csv

| 欄位 | 說明 |
|---|---|
| `id` | 階層式名稱，例如 `amine.primary.aliphatic`；唯一 |
| `name_zh` | 中文名稱 |
| `smarts` | SMARTS；必須能被 RDKit 解析 |
| `reactive_atom_maps` | SMARTS 中代表反應原子的原子映射編號，`\|` 分隔；可空；有值時每一項都必須是整數 |
| `should_match` | 應命中的測試分子 SMILES，`\|` 分隔；至少 1 個 |
| `should_not_match` | 不應命中的測試分子 SMILES，`\|` 分隔；至少 1 個 |

## reaction_rules.csv

| 欄位 | 說明 |
|---|---|
| `id` | 唯一，例如 `epoxy+phenol` |
| `reaction_type` | 反應類型（加成、縮合、開環…），自由文字 |
| `group_a` | 官能基 id，須存在於 `functional_groups.csv` |
| `group_b` | 另一個官能基 id；自反應時留空 |
| `reaction_smarts` | 反應 SMARTS；必須能被 RDKit 解析為反應 |
| `catalyst_required` | 所需催化劑描述；不需要時填 `none` |
| `temp_min_c`、`temp_max_c` | 文獻典型溫度範圍（°C）；可空，空時兩者都要空；`temp_min_c ≤ temp_max_c` |
| `functionality_a`、`functionality_b` | 官能度（正整數）；`group_b` 空時 `functionality_b` 也要空 |
| `byproduct` | 副產物 SMILES（縮合型）；無則空 |
| `bond_volume_change` | 單位鍵體積變化；可空。D67（P7-2）填入的值是文獻原文的「收縮量」，正值＝體積減少，單位欄寫明（例如 `cm3/mol（每莫耳反應 C=C 的收縮量…）`），不做換算 |
| `bond_volume_change_unit` | 上欄的單位；上欄有值時必填 |
| `should_react` | 應反應的測試分子組合，格式 `SMILES_A+SMILES_B`，`\|` 分隔；至少 1 個 |
| `should_not_react` | 不應反應的組合，同上；至少 1 個 |

組合中的 `+` 以方括號外的為分隔（`[NH4+]` 的 `+` 是電荷，不是分隔）。

## group_contributions.csv（長表）

| 欄位 | 說明 |
|---|---|
| `method` | 方法名稱，例如 `van_krevelen`、`bicerano`、`hoftyzer_van_krevelen`、`joback` |
| `group_id` | 基團代號 |
| `group_name` | 基團名稱（照出處寫法）；同一 `method` 內同一個 `group_id` 只能有一個名稱 |
| `property` | 參數名稱，例如 `Vw`、`Yg`（照出處符號） |
| `value` | 數值（必填） |
| `unit` | 單位（必填） |

`(method, group_id, property)` 必須唯一。

## solvents.csv（長表）

| 欄位 | 說明 |
|---|---|
| `solvent_id` | 唯一代號 |
| `name_en`、`name_zh` | 名稱 |
| `cas` | CAS 號（選填） |
| `smiles` | SMILES（**必填**） |
| `property` | 物性名稱，例如 `density`、`viscosity`、`surface_tension`、`hsp_d` |
| `value` | 數值（必填）；**只有 `property` ＝ `water_miscibility` 時是文字**（`miscible`、`partial`、`immiscible`），其他物性仍必須是數字（P8-32） |
| `unit` | 單位（必填） |
| `temperature_c` | 數值對應的溫度（°C）；與溫度無關時留空 |

`(solvent_id, property, temperature_c)` 必須唯一；同一 `solvent_id` 的 `name_en`、`name_zh`、`cas`、`smiles` 每一列都要一致。

### 與水互溶 `water_miscibility`（任務 P8-32）

每個溶劑恰好一列（共 23 列，`unit` ＝「分類」、`temperature_c` 留空），`value` 只能是三種文字：`miscible`（與水任意比例互溶）、`partial`（部分互溶）、`immiscible`（幾乎不互溶）。格式檢查（TS 與 Python 兩邊一致）：每個溶劑恰好一列、值只能是這三種；讀取器只對這個物性放寬為文字，其他物性的值不是數字仍報錯。
分類：`miscible`＝NMP、DMAc、DMF、DMSO、γ-丁內酯、丙酮、乙醇、異丙醇、THF、PGME、乳酸乙酯、水；`partial`＝環己酮、環戊酮、MEK、PGMEA、乙酸乙酯；`immiscible`＝甲苯、二甲苯、苯甲醚、乙酸丁酯、MIBK、2-庚酮。
出處：「Claude 依常用溶劑手冊的一般分類整理，2026-12-21」（`source_type` ＝ `self`），不是逐條查書頁的數值；`review_status` ＝ `approved`，備註「Claude 2026-12-21 審核（使用者委託）」（D17 補註）。用途：優化頁 B 溶劑建議的含水雙溶劑互溶檢查（D77 補註）；資料庫溶劑分頁顯示「與水互溶」欄（互溶／部分互溶／不互溶）。

### 溶劑黏度補列與溶液黏度比對資料（任務 P8-36）

`solvents.csv` 補 5 列 `viscosity`（`source_type` ＝ `book`、`review_status` ＝ `pending`，既有列不動；共 264 列資料）：PGMEA 1.1（25 °C）、PGME 1.7（25 °C）、環戊酮 1.084（25 °C）、MIBK 0.58（20 °C）、乳酸乙酯 2.78（25 °C，由 2.7 cSt × 1.03 換算，備註寫明）。2-庚酮仍為 Joback 估算。

`src/data/solution_viscosity_literature.csv`：65 個公開型錄的樹脂溶液黏度點（另有 4 列聚碳酸丙烯酯不計入誤差），原樣收錄自任務附件；`delta_diff` 欄保留但不使用。用途只是 `engine/scripts/p8_36_solution_viscosity_check.py` 重算誤差（幾何平均 1.35 倍、2.5 倍內 64 點、最大 3.03 倍），不在執行時讀取。

### 單體文獻表 monomer_literature.csv（任務 P8-41）

`src/data/monomer_literature.csv`（51 列，任務附件原樣複製，不改值，`review_status` 全部 `pending`）：（甲基）丙烯酸酯單體的 25 °C 黏度 40 列（`used_in_fit` 為 yes 的 37 列是校準式的擬合資料，另 3 列不用於擬合）、密度 8 列（20 或 25 °C）、表面張力 3 列（25 °C）。欄位：`name, smiles, property, value, unit, temperature_c, used_in_fit, source, review_status, notes`；出處逐列寫在 `source`（公開型錄或供應商規格；黏度取型錄單值，或規格範圍／多家牌號取中間值）。結構以「不含立體的 canonical SMILES」對應（雙鍵位置異構物是另一個結構，各一列）；每個結構每個物性最多一列，格式有問題時引擎拒絕載入（`monomer_literature.py`）。用途：單體黏度（使用者填的值 ＞ 溶劑資料表 ＞ 這張表 ＞ 校準式）、密度的文獻來源（排在溶劑資料表之後、小分子實測表之前，現行順序文獻先於使用者填的值，不改）、表面張力梯度的 γ。測試 `engine/tests/test_p8_41.py` 核對這份檔與附件逐位元組相同。

### 溶劑資料表的內容（任務 P8-1，D72）

`src/data/solvents.csv`（UTF-8 BOM，197 列）：D72 清單的 23 個溶劑（PGMEA、PGME、乳酸乙酯、環己酮、環戊酮、2-庚酮、γ-丁內酯、苯甲醚、NMP、DMAc、DMF、DMSO、丙酮、異丙醇、乙醇、MEK、MIBK、乙酸乙酯、乙酸丁酯、甲苯、二甲苯、THF、水）。現有欄位（每個值一列、各自帶 `temperature_c` 與共用出處欄）已足夠，**沒有擴充欄位**，載入與驗證程式不變。每個值的 `review_status` 一律 `pending`。

任務 P8-26：DMSO 的黏度列由 2.47 mPa·s（20 °C，Merck Index 經 PubChem 轉引）改為 1.99 mPa·s（25 °C，Anton Paar Viscopedia「Viscosity of Dimethyl Sulfoxide」，資料來源標 Dynesonline，pending；原值偏高，Wikipedia 資料頁 20 °C 為 2.14、主頁 1.996）；`source_type` 維持 `book`（資料庫轉引），其他列不動。

| `property` | 單位 | 來源 |
|---|---|---|
| `molecular_weight` | g/mol | **computed**（`source_type = self`）：由 SMILES 以 RDKit 平均原子量計算；測試核對每個溶劑的 SMILES 與分子量 |
| `density` | g/cm³ | PubChem（NIH／NLM）各化合物「Density」節的 HSDB 條目轉引（原始文獻在 `source_original`，例如 CRC Handbook、Merck Index、Hawley）；溫度為來源標示（多數是 20 °C，部分 25 °C；水另有最大密度溫度 3.98 °C 的一列）。標「比重」者是相對 4 °C 水（或 NMP 的 25 °C/25 °C），未換算 |
| `molar_volume` | cm³/mol | **computed**：分子量 ÷ 密度（同一溫度，取最接近 25 °C 的密度） |
| `hsp_d`、`hsp_p`、`hsp_h` | MPa^0.5 | Hansen, *Hansen Solubility Parameters: A User's Handbook* 2nd ed. (2007) Appendix A Table A.1（`source_detail` 寫條目編號與書頁、PDF 頁）；25 °C |
| `viscosity` | mPa·s | PubChem「Viscosity」節（來源單位 cP，1 cP = 1 mPa·s）；溫度為來源標示 |
| `surface_tension` | mN/m | PubChem「Surface Tension」節（來源單位 dyn/cm，數值相同；GBL 的 N/cm 寫法換算成 mN/m 並註明）；溫度為來源標示 |
| `boiling_point` | °C | PubChem「Boiling Point」節，常壓（760 mmHg），`temperature_c` 留空 |

同一個值有多個來源值不一致時取單一來源，其他值寫進 `notes`（例如 PGME 的密度、乳酸乙酯、苯甲醚、甲苯的 PAC 條目）。**空欄**（找不到可引用且標明溫度的值就不填，不內插、不換算）：黏度缺 PGMEA、乳酸乙酯、環戊酮、2-庚酮、MIBK；表面張力缺 PGMEA、PGME、環戊酮、NMP、DMSO、乙酸丁酯（PubChem 值與同類差距大，疑為錄入錯誤）；原因寫在各溶劑 `molecular_weight` 列的 `notes`。二甲苯以對二甲苯代表（Hansen 表列「Xylene」的 ACD 名稱為 p-Xylene；工業二甲苯是混合異構物，待使用者確認）。程式：`engine/moleform_core/solvents.py`（讀取與驗證、依「最接近 25 °C」取值）、`src/core/data/solventOptions.ts`（加入成分彈窗的下拉選單）。

## HSP 基團表 hsp_groups.csv 與 Table 7.8 聚合物表 hsp_polymers.csv（任務 P8-1，D22）

`src/data/hsp_groups.csv`（UTF-8 BOM，33 列）：van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009) Table 7.10（Hoftyzer–Van Krevelen 法，書頁 215，PDF 第 242 頁）逐列看圖謄錄：Fdi、Fpi（(MJ/m³)^½·cm³/mol）、Ehi（J/mol）。欄位：`id`（H01–H33）、`基團名稱`、`SMARTS`、`Fdi`、`Fpi`、`Ehi`、`表格區段`、`出處`、`稽核狀態`（皆「待使用者審」）、`正例 SMILES`、`反例 SMILES`、`備註`。書中括號值（–F、–Br 的 Fdi）稽核狀態註明「書中標為暫定」；書中印「–」（無值）的欄位留空並註明「無值」（含此基團的分子，對應的 δp 或 δh 回報 missing）。**只有謄錄、沒有 SMARTS 的列**：H30 Ring（書中沒有說明套用方式）與 H31–H33 對稱因子（引擎不套用）。「(o, m, p)」一列為了用 SMARTS 區分位置拆成 H10／H11／H12，數值相同。SMARTS 自行撰寫（D22；–O–、–CO–、–COO–、–S– 沿用 Yg 表同名基團的寫法），每條有正反例（單元測試核對）。

`src/data/hsp_polymers.csv`（8 列）：Table 7.8（書頁 207，引 Hansen 1971）的 δ、δd、δp、δH 與 2R 欄（書欄名「交互作用直徑」），另加「重複單元 SMILES」供引擎對應聚合物；R0 取該欄印的數字（書欄名標 2R，但數據引自 Hansen 1971，該欄實為 Hansen 的半徑 R，P8-37 起不除以 2；備註欄已註明）；聚丁二烯的 2R 書中印「–」，欄位留空、備註「沒有 R0」；書的註腳說該表有些值看起來可疑。聚丁二烯與聚異戊二烯的重複單元以 1,4 加成解讀（詮釋，待使用者審）。程式：`engine/moleform_core/hsp.py`；測試 `engine/tests/test_p8_1_hsp.py`。

## 各表必填欄位與額外規則（任務 009、010，使用者 2026-10-29 同意）

除各表說明中的規則外，檢查程式還會檢查：

- `functional_groups.csv`：`id`、`name_zh`、`smarts` 必填；`reactive_atom_maps` 每一項須為整數。
- `reaction_rules.csv`：`id`、`reaction_type`、`group_a`、`reaction_smarts`、`catalyst_required` 必填；`functionality_a`、`functionality_b` 有值時須為正整數；`temp_min_c`、`temp_max_c` 須同時填寫或同時留空。
- `group_contributions.csv`：`method`、`group_id`、`group_name`、`property`、`value`、`unit` 必填；同一 `method` 內同一 `group_id` 只能有一個 `group_name`。
- `solvents.csv`：`solvent_id`、`name_en`、`smiles`、`property`、`value`、`unit` 必填；**`smiles` 為必填（任務 010 起）**；`cas`、`name_zh`、`temperature_c` 選填。
## 用 Excel 開啟與存檔

1. 開啟：Excel → 資料 → 從文字／CSV → 檔案原點選 **UTF-8**；或直接雙擊（含 BOM 的檔案通常能直接正確顯示）。
2. 存檔：**另存新檔 → 檔案類型選「CSV UTF-8（逗號分隔）」**。不要選一般的「CSV（逗號分隔）」，那會用 Big5／ANSI 編碼，中文會變亂碼。
3. 不要增刪欄位、不要改標題列；CAS 號（如 `64-17-5`）與 `1e-3` 這類內容，Excel 可能自動轉成日期或科學記號，存檔前請確認。

## 新增一列資料的流程

1. 從使用者提供的書籍、論文或資料表（或套件內建值）取得資料，填入一列；**出處欄位必填**，找不到出處就留空並回報，不要猜。
2. SMARTS 類資料同時填測試分子（`should_match`／`should_not_match`，反應規則為 `should_react`／`should_not_react`）。
3. 執行 `npm test`。缺出處、缺測試分子、SMARTS 寫錯、鍵重複、跨表參照不存在等都會使測試失敗，訊息會指出檔案、第幾列、哪個欄位。
4. 測試通過後，由使用者審核化學正確性（D17），審核完成才把該列 `review_status` 從 `pending` 改成 `approved`。

這些測試只確認「格式符合規則、程式照規則運作」，**不判斷化學正確性**。

## 測試用示範資料

`tests/fixtures/data/valid/` 是格式正確的示範資料，`tests/fixtures/data/invalid/` 是刻意寫錯的資料，用來證明檢查有效。兩者都標明「測試用示範資料，非化學資料」，不在 `src/data/`，也不會出現在網站上。

## 均聚物重複單元的分子量 M_unit（任務 015，D42）

- 重複單元以 SMILES 或 Molfile 輸入（連接點規則見 D48），恰好兩個連接點：`[*:1]`、`[*:2]`，或兩個未編號的 `*`（依出現順序視為 1、2）。
- **M_unit 的計算方式**：RDKit 的平均分子量（`amw`）。RDKit 把虛原子 `*` 的質量視為 0，且各原子的氫數照重複單元的原樣計算，所以結果等於「把 `*` 移除、不補氫」的重複單元平均分子量（例如 `*CC*` 為 C₂H₄）。分子式同樣是不含 `*`、不補氫的組成。
- `DP_n = (Mn − M_ends) / M̄_unit`、輸入 DP 時 `Mn = DP × M̄_unit + M_ends`（M̄_unit 為平均重複單元質量，均聚物即 M_unit；M_ends 為已填端基質量合計，沒填為 0，任務 022，D50）；換算結果附註：兩端都沒填 → 「未計入端基」，只填一端 → 「端基 N 未填，未計入」。
- M_unit 與 Mn 依 D09 不在結果區顯示；Mn 與 DP 是使用者的輸入，可顯示在輸入欄旁當輸入輔助。
- **Mw＋PDI**（任務 019，D47）：`mwInput`、`mnInput`、`dpInput` 擇一，`pdiInput` 選填（預設 2）；舊檔只有 `mnInput` 或 `dpInput`，仍可讀入。
- **Random 共聚物**（任務 020，D04）：聚合物設定（`PolymerSpec`，存在化合物庫與配方檔的 `polymer` 欄）可再有 `units: [{ smiles, fraction }]`（所有重複單元，含第一種；第一種的 smiles 等於成分的 `canonicalSmiles`）與 `fractionBasis: 'mol' | 'wt'`。沒有 `units` 就是均聚物（一種單元、100 mol%）；`schemaVersion` 不變，舊檔可直接讀。SDF 另附 `MoleForm_Units`（單行 JSON）。
- 重複單元的兩個連接點**可以連在同一個原子上**（例如次甲基 -CH(Ar)-；見 D48，使用者 2026-10-30 決定放寬，取消任務 015 的「連在同一原子」錯誤）。
- 程式位置：`src/core/polymer/`（`copolymer.ts` 為平均重複單元）；測試：`tests/polymer/`。

## 端基資料表 end_groups.csv（任務 022，D50）

`src/data/end_groups.csv`（UTF-8 BOM，27 列，順序與編號固定 EG01–EG27）。欄位：

| 欄位 | 說明 |
|---|---|
| `id` | 端基編號（EG01…），唯一 |
| `名稱` | 中文名稱 |
| `SMILES` | 端基結構，恰好一個 `*`（不需要原子映射編號）；`*` 連到鏈 |
| `常見於` | 常見的樹脂或聚合方式 |
| `出處` | 「Claude 依一般化學知識整理，使用者 2026-10-30 審核保留」 |

格式檢查（`src/core/data/endGroups.ts`，測試 `tests/polymer/endGroups.test.ts`）：標題列、必填（含出處）、id 唯一、`*` 恰好一個、RDKit 可解析且連接點恰好一個。只確認格式，不判斷化學（D17）。聚合物的端基存在 `polymer.endGroups`（`{ end1?, end2? }`，每個為 `{ smiles, presetId? }`；舊檔沒有此欄位＝兩端都不填，`schemaVersion` 不變）；SDF 另附 `MoleForm_EndGroups`（單行 JSON）。

## 骨架範本資料表 backbone_templates.csv（任務 023，D51）

`src/data/backbone_templates.csv`（UTF-8 BOM，6 列，順序與編號固定 BT01–BT06）。選範本一次填入重複單元與兩端端基。欄位：

| 欄位 | 說明 |
|---|---|
| `id` | 範本編號（BT01…），唯一 |
| `名稱` | 中文名稱 |
| `單元 SMILES` | 重複單元，恰好 `[*:1]`、`[*:2]` 各一個 |
| `端基 1 SMILES`、`端基 2 SMILES` | 端基，各恰好一個 `*` |
| `端基 1 對應端基 id`、`端基 2 對應端基 id` | 端基 SMILES 與 `end_groups.csv` 某一列相同時填該 id（例如 EG01），否則留空（畫面以自訂 SMILES 填入） |
| `每條鏈的反應官能基（說明）` | 說明文字，不參與計算 |
| `出處` | 「Claude 依一般化學知識整理，使用者 2026-10-30 同意」 |

格式檢查（`src/core/data/backboneTemplates.ts`，測試 `tests/data/backbone-templates.test.ts`）：標題列、必填（含出處）、id 唯一、單元連接點、端基 `*` 數量、對應端基 id 存在且 SMILES 相同、RDKit 可解析且連接點數量正確。只確認格式，不判斷化學（D17）。範本只在選的當下填入，填入後的狀態和使用者自己輸入的完全一樣；配方檔與化合物庫不另外記錄用了哪個範本。

## Yg 基團表 yg_groups.csv（任務 026，D08、D22）

`src/data/yg_groups.csv`（UTF-8 BOM）。van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009) Table 6.1（A 非共軛、B 雙鍵系統與芳香環系統）與 Table 6.3（組合基團）中本專案需要的基團，數值逐頁看圖讀取。欄位：

| 欄位 | 說明 |
|---|---|
| `id` | 唯一。有共軛狀態或條件的列，id 以 `.n`、`.c`、`.cc` 或 `.gen`、`.hb`、`.free`、`.hindered` 結尾；去掉後綴就是「家族」，同家族的 SMARTS 與 Mi 必須相同 |
| `基團名稱`、`SMARTS`、`Ygi`（K·kg/mol）、`Mi`（g/mol） | Ygi 若書中以括號標示（暫定值）就去掉括號照抄，稽核狀態須註明「書中標為暫定」 |
| `共軛狀態` | n／c／cc，依書中 Table 6.1 B；沒有的留空 |
| `表格區段` | A 非共軛、B 雙鍵系統、B 芳香環系統、6.3 組合基團（程式用「B 雙鍵系統」「B 芳香環系統」判定共軛） |
| `類型` | 單一基團或組合基團 |
| `條件` | gen／hb（–CH2– 一般或氫鍵鏈）、free／hindered（–C(CH3)2– 自由或夾在兩個芳香環之間） |
| `出處` | 書名、表號、區段、書頁碼（缺表號或頁碼報錯） |
| `稽核狀態` | 目前全部「待使用者審」 |
| `正例 SMILES`、`反例 SMILES` | 以 `|` 分隔；正例必須命中、反例不得命中 |

格式與 RDKit 檢查（`src/core/data/ygGroups.ts`，測試 `tests/properties/ygGroups.test.ts`）：缺出處、SMARTS 不合法、正例沒命中、反例命中、Mi 與 SMARTS 描述的基團質量差超過 0.1 g/mol 都報錯。切分與 Tg 計算在 `src/core/properties/tgGroupContribution.ts`（規則寫在檔頭），輸出文件見 `docs/verification/phase6-Tg-輸出.md`。

## Ym、Yd,1/2 基團表 ym_groups.csv、yd_groups.csv 與 Tm 輔助表（任務 P6B，D08、D22）

`src/data/ym_groups.csv`（UTF-8 BOM，98 列）：書 Table 6.8（書頁 154–155，A 非共軛、B 共軛）與 Table 6.14（書頁 163–164，組合基團）的 Ymi 與 Mi。`src/data/yd_groups.csv`（62 列；含 1 列詮釋列 B.CONH.eg = 32.5，依書 Table 21.3 算例，使用者 2026-11-17 決定，書的數字未改）：書 Table 21.2（書頁 768–769）的 Yd,1/2,i（書中沒有 Mi 欄）。欄位與 `yg_groups.csv` 相同（Ygi 換成 Ymi 或 Yd,1/2,i；Yd 表沒有 Mi）：`id` 以 `.n`／`.c`／`.cc`（共軛狀態）或 `.free`／`.s`／`.ss`／`.cis`／`.trans`／`.al`／`.ar`／`.v1`／`.v2`（條件）結尾，去掉後綴為家族；書中同一基團的多個數值全部收錄並以共軛狀態或條件區分（與 Yg 表相同）。括號數字是書中暫定值，稽核狀態註明「書中標為暫定」；書中無值的基團（Ymi 欄印「–」或空白）仍有一列、數值留空；沒有 SMARTS 的列只是謄錄（`備註` 寫明），引擎遇到這些基團回報缺基團。SMARTS：與 Yg 表同名家族的列直接沿用 Yg 表的 SMARTS（Appendix II：重疊基團沿用既有切分，測試核對相同）；Yg 表沒有的基團自行撰寫（D22，出處欄註明），每條都有正反例。書中 Mi 與結構式質量差超過 0.1 的兩列（Table 6.14 的 –C6H4–C(C6H5)2–C6H4– 316.4、–C6H4–C(CH3)2–C6H4–C(CH3)2–C6H4– 312.3）照書謄錄，備註說明。

`src/data/ym_side_chain.csv`（5 列）：書 Table 6.9（書頁 157）的長側鏈基礎聚合物 Ymo、Ym5、Mo、M5，加「基礎單元 SMILES」供引擎判定系列。`src/data/ym_ch2_sequence.csv`（25 列）：書頁 157 的 Ym(CH2) 位置值（α、β、γ、δ、>δ）與 Table 6.10（書頁 159）的 20 列。測試以位置值重算 Table 6.10 逐列核對謄錄。Table 6.12（奇偶效應）與 Table 6.11（可由 Table 6.10 逐列相加得到）沒有收錄。

格式與正反例檢查：`engine/moleform_core/y_tables.py`（缺出處、缺正反例、id 與狀態後綴不符、括號值缺註明一律拋出 `YTableError`），測試 `engine/tests/test_p6b_unit.py`。

## 彈性模數基團表 rao_hartmann_groups.csv、ecoh_groups.csv、hm_groups.csv（任務 P6E，D08、D22）

`src/data/rao_hartmann_groups.csv`（UTF-8 BOM，42 列）：書 Table 14.4（書頁 515，PDF 第 542 頁）Rao 函數 U_R 與 Hartmann 函數 U_H 的基團值（單位 (cm³/mol)(cm/s)^(1/3)）。表中環狀基團（對伸苯基、間伸苯基、2,6-二甲基對伸苯基、雙酚 A 單元、苯基、環己基、三取代與四取代苯環、喹㗁啉環）在文字抽取中是圖，已將頁面轉成圖片目視對照後謄錄，環上取代位置依結構式判讀（出處與稽核狀態欄註明）；三取代、四取代苯環（U_R 3700、3300）兩列標「詮釋」（依據：書的 Table 14.4 圖示的鍵位，使用者 2026-11-17 同意維持），其他位置的環以 CHar＋Car 計；U_H 整欄是書中暫定值（表標題），稽核狀態逐列註明；括號值（–S–、–F、–Br 的 U_R；–S–、–F、–Cl、–Br 的 U_H）是書中不確定值，稽核狀態註明「書中標為暫定」；–Si(CH3)2– 書中 U_H 印「–」，U_H 欄留空，含此基團的分子 G、ν、E 回報 missing；Cross-link 列只是謄錄（無 SMARTS）。SMARTS：與 Yg 表同名基團沿用 Yg 的寫法，其餘自行撰寫（D22，出處欄註明），每條有正反例（單元測試核對）。切分沿用 Tm／Td 的 `tg.compute_tg_book`（大基團優先於小基團）。

`src/data/ecoh_groups.csv`（6 列）：書 Table 7.1（書頁 192–193）的 Ecoh（J/mol），選 Hoftyzer and Van Krevelen 欄（詮釋：Example 13.1 的 8380 J/mol = 2 × 4190 只有這一欄對得上，待使用者審）；`src/data/hm_groups.csv`（6 列）：書 Table 5.7（書頁 122）的 ΔHm,i（kJ/mol，書中標為暫定值）。兩張表只收錄兩者都有值、基團定義可對應的列（–CH2– 主鏈、–CH(CH3)–、–O–、–COO–、–CONH–、–S–），其餘列未收錄，方法三對含其他基團的分子回報 missing。Table 7.1 的 –COO– 在該欄印 3410（同列 Fedors 18,000、Bunn 12,150），與同列其他欄差異大，已把該格轉成圖片目視確認書中確實印 3410（使用者 2026-11-17 要求），照書謄錄；–CH(CH3)– 的 Ecoh 是書中括號值。

## 吸濕性基團表 water_groups.csv（任務 P6B，D08、D22）

`src/data/water_groups.csv`（13 列）：書 Table 18.14（書頁 690，引 Barrie 1968）每結構基團的莫耳含水量，25 °C、非晶聚合物，相對濕度 0.3／0.5／0.7／0.9／1.0 五欄。儲存格寫書中的數字；括號數字是書中括號值（不確定）；空白是書中此格空白（–NH3⁺ 在 0.3、0.5、1.0，–COO⁻ 在 0.9、1.0）。「計數方式」欄說明每個基團怎麼數。SMARTS 自行撰寫（D22），每條有正反例；原書以 (1.5 × 10⁻⁵) 寫的值存為 (1.5e-5)。

## Joback 基團表 joback_groups.csv（任務 027，D08、D22、D52）

`src/data/joback_groups.csv`（UTF-8 BOM，41 列）。Joback & Reid 1987, Chem. Eng. Commun. 57, 233–243 表 III 的 41 個基團，Tbi、Tfi 兩欄逐列看圖讀取（書頁 235–236）；任務 P8-25 起另收 Tc（書頁 235）、ηA、ηB（書頁 237–238）三欄，同樣逐列看圖讀取，並以論文 Table IV（對二氯苯，書頁 239）的加總核對（Σ(ηA) 1798.0、Σ(ηB) −4.612、Σ(tc) 0.0824）；SMARTS 取自 thermo 0.6.1（MIT，授權聲明見根目錄 `THIRD_PARTY_NOTICES.md`），與表 III 不一致處（J26 醛、J33 >N–）已修正。欄位：

| 欄位 | 說明 |
|---|---|
| `id` | J01–J41，依表 III 的順序 |
| `基團名稱`、`SMARTS` | 名稱依表 III；SMARTS 描述整個基團（含 =O、–OH 等原子） |
| `原子數` | 基團含幾個重原子（1–3）；切分時大的基團先配對 |
| `Tbi`、`Tfi` | K。表 III 的 Tf 欄為「—」時 Tfi 留空（只有 J34 –N=（非環）），備註須說明 |
| `eta_a`、`eta_b` | 液體黏度式 12 的 ηA（K）與 ηB（無因次）。表 III 該格為「—」的 19 個基團（J07–J10、J13、J16、J25、J30–J41）兩欄都留空，備註須寫「ηA、ηB 表 III 該格為「—」」；只填一個報錯 |
| `tc` | 臨界溫度式 4 的 Tc 增量。只有 J36 =NH 為「—」，留空，備註須寫「Tc 表 III 該格為「—」」 |
| `出處` | SMARTS 與數值各自的來源、表號與頁碼（缺表號或頁碼報錯） |
| `稽核狀態` | 目前全部「待使用者審」 |
| `備註` | 表 III 其他欄位（Pc、Vc、ΔHf°、ΔGf°、Cp、ΔHvb、ΔHfus）本任務未使用，未收錄；Tc 與 ηA、ηB 的頁碼；與 thermo 不同處的說明 |

任務 P8-25 與 thermo 的比對：`docs/references/thermo_0.6.1_group_contribution.joback.html` 是說明頁，**沒有逐基團的數值表**，只有丙酮（mul_coeffs ＝ [839.11, −14.99]、Tc ＝ 500.559）與 2-甲酚（Tc ＝ 692.64）兩個算例；三欄數值以論文為準，兩個算例已寫成測試（`engine/tests/test_p8_25.py`），全部相符。

正例與反例放在 `tests/properties/jobackCases.ts`（每個基團至少各一）。格式與 RDKit 檢查在 `src/core/data/jobackGroups.ts`，測試 `tests/properties/jobackGroups.test.ts`；切分與計算在 `src/core/properties/jobackTbTf.ts`（規則寫在檔頭），輸出文件見 `docs/verification/phase6-TbTf-輸出.md`。

## VW 基團表 vw_groups.csv（任務 028，D08、D22）

`src/data/vw_groups.csv`（UTF-8 BOM，43 列；V42 Cl（ar.）、V43 >C=O（ar.）為任務 037a 補收）。van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), Table 4.2（書頁 74–75，PDF 第 101–102 頁）的 VW 與 Mi，逐列看圖讀取；只收錄本專案結構（聚合物單元、環氧單元、小分子、骨架範本 BT01–BT06）需要的基團，以及書中 Table 4.7 對照要用的基團。SMARTS 自行撰寫。欄位：

| 欄位 | 說明 |
|---|---|
| `id` | V01–V26，依 Table 4.2 的順序（二價在前，非二價在後） |
| `基團名稱`、`SMARTS` | 名稱依書；SMARTS 描述整個基團（含基團內的 CH3、=O 等原子）；連接點 `*` 不屬於任何基團 |
| `原子數` | 基團含幾個重原子（1–10）；切分時大的基團先配對 |
| `VW` | cm³/mol。書中數值有疑義時留空（目前只有 V10 –O–），備註須說明並寫「留空」 |
| `Mi` | g/mol。與命中原子（含各自的氫）的質量核對 |
| `二價／非二價` | 書中分表（二價基團表、非二價基團表） |
| `出處` | 書名、節、Table 4.2、書頁碼（缺表號或頁碼報錯） |
| `稽核狀態` | 目前全部「待使用者審」 |
| `備註` | 與 Bondi 1964 的對照（相符或差異，以書為準）；組合基團拆成原子基團的相加值；括號值、留空原因等 |

正例與反例放在 `tests/properties/vwCases.ts`（每個基團至少各一）。格式與 RDKit 檢查在 `src/core/data/vwGroups.ts`，Mi 核對與切分、計算在 `src/core/properties/vanDerWaalsVolume.ts`（規則寫在檔頭），測試 `tests/properties/vwGroups.test.ts`、`vanDerWaalsVolume.test.ts`；TPSA 與 Crippen LogP 直接用 RDKit 描述子（`src/core/properties/tpsaLogp.ts`，測試 `tests/properties/tpsaLogp.test.ts`）。輸出文件見 `docs/verification/phase6-VW-TPSA-LogP-輸出.md`。

## VW 補充基團表 vw_groups_bondi.csv（任務 037，D59）

`src/data/vw_groups_bondi.csv`（UTF-8 BOM，18 列）。Bondi, J. Phys. Chem. 68, 441 (1964) 的 Table XV（p.449）、Table XVI、Table XVII（p.450），看圖讀取。欄位沿用 `vw_groups.csv`，另加 `來源等級`、`修正量`。`BG01–BG13` 是基團增量（書沒有、Bondi 有明確值）；`BC01–BC05` 是 Table XVII 的修正（VW 與 Mi 填 0，`修正量` 為負值，只計次、不佔原子）。書的基團先配對，書配不到的原子才用本表；補充結果標「含 Bondi 補充基團（非書值）」，稽核狀態「待使用者審」，含詮釋者標「待使用者審（詮釋）」。格式檢查在 `src/core/data/vwGroupsBondi.ts`，正反例在 `tests/properties/vwBondiCases.ts`。


## 聚合物莫耳體積基團表 molar_volume_polymer_groups.csv（任務 029，D08、D22）

`src/data/molar_volume_polymer_groups.csv`（UTF-8 BOM，15 列）。van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), Table 4.10（書頁 88，PDF 第 115 頁）的 Va,i(298) 與 Vc,i(298)，逐列看圖讀取；只收錄本專案結構與驗證用聚合物需要的基團。SMARTS 自行撰寫。Table 4.10 沒有基團質量欄，所以沒有 Mi。

| 欄位 | 說明 |
|---|---|
| `id` | M01–M15，依 Table 4.10 的順序 |
| `基團名稱`、`SMARTS` | 名稱依書；SMARTS 描述整個基團；連接點 `*` 不屬於任何基團 |
| `原子數` | 基團含幾個重原子（1–10）；切分時大的基團先配對 |
| `Va` | Va,i(298)，cm³/mol：非晶態（玻璃態與橡膠態共用）的莫耳體積增量（Example 4.1 標「Vg(298)」的欄） |
| `Vc` | Vc,i(298)，cm³/mol：結晶態的莫耳體積增量 |
| `出處` | 書名、節、Table 4.10、書頁碼（缺表號或頁碼報錯） |
| `稽核狀態` | 目前全部「待使用者審」 |
| `備註` | 括號值（書中標為暫定）、al./ar.、general 的解讀；書中沒有的情況不配對 |

程式：`src/core/data/molarVolumeGroups.ts`（格式與 RDKit 檢查）、`src/core/properties/molarVolumeDensity.ts`（切分、計算、298 K 狀態判斷）；正例與反例在 `tests/properties/molarVolumeCases.ts`。小分子液體（Table 4.5）未實作，見 KNOWN_ISSUES M21。

## 莫耳介電極化基團表 polarization_groups.csv（任務 032，D08、D22）

`src/data/polarization_groups.csv`（20 列）。van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), Table 11.1（書頁 321，PDF 第 348 頁）的 P_LL 與 P_V，放大逐列看圖讀取。欄位：`id`（P01–P20）、`基團名稱`、`SMARTS`、`原子數`、`P_LL`（cm³/mol，式 11.7）、`P_V`（g/mol，式 11.8）、`出處`、`稽核狀態`（全部「待使用者審」）、`備註`。書中括號內與 `~` 的值照數值收錄，備註以 `[暫定:LL]`、`[暫定:V]`、`[暫定:LL,V]` 標明欄位並寫「書中標為暫定」。程式：`src/core/data/polarizationGroups.ts`、`src/core/properties/dielectricRefraction.ts`；正例與反例在 `tests/properties/dielectricCases.ts`。

## 莫耳折射基團表 molar_refraction_groups.csv（任務 032，D08、D22；不做折射率 n，D07）

`src/data/molar_refraction_groups.csv`（47 列）。Table 10.4（書頁 293–294，PDF 第 320–321 頁）的 R_LL 欄（λ = 589 nm，10⁻⁶ m³/mol ＝ cm³/mol，不換算）；R_GD、R_V 欄只用於折射率，不收。欄位：`id`（R01–R47）、`基團名稱`、`SMARTS`、`原子數`、`R`、`出處`、`稽核狀態`（全部「待使用者審」）、`備註`。書中 General／Attached to benzene ring 等變體的判斷條件書中沒有定義，取字面並寫在備註；Δ 構成增量、Br、I、–SH、–SS–、–NO2、–CHO 未收（結構不需要或書中沒說套用方式）。程式：`src/core/data/molarRefractionGroups.ts`、`src/core/properties/dielectricRefraction.ts`。

## Hammett／Taft 取代基常數表 hammett_sigma.csv 與 pKa 式子表 pka_equations.csv（任務 P7-5，D22、D38、D66）

資料來源只有 Perrin, Dempsey & Serjeant, *pKa Prediction for Organic Acids and Bases*（Chapman & Hall, 1981）；每列 `source_type = book`、`review_status = pending`，數值逐列看頁面圖像謄錄、再以 PDF 文字層第二次比對。只收本卡用得到的取代基與可解離基團類別，不整張表照抄。

`src/data/hammett_sigma.csv`（UTF-8 BOM，46 列）。每列一個取代基：

| 欄位 | 說明 |
|---|---|
| `id`、`name_zh` | `sub.` 開頭的代號與中文名稱 |
| `smarts`、`match_mode` | 取代基的 SMARTS，`[#0]` 是連接點（與環或中心原子相連的虛原子）；`exact` ＝ 取代基片段必須與 SMARTS **整個**相同（片段原子數也要相等，避免 −CH3 配到 −CH2CH3）；`generic` ＝ Table A.1 的 Cn 通式列（−OR、−SR、−NHR、−COOR），只在所有 `exact` 列都不命中時使用。H 的 SMARTS 是單獨的 `[#0]` |
| `sigma_meta`、`sigma_para`、`sigma_star` | Table A.1 的 σmeta、σpara、Taft σ\*；書中空白留空 |
| `a1_marks` | A.1 σpara 旁印的註腳記號（† 酚、‡ 苯胺、§ 吡啶：該位置請改查 Table A.4） |
| `approx_columns` | 書以 `~` 標示近似值的欄位名稱（數值欄只放數字，`~` 記在這裡） |
| `sigma_para_phenol`、`sigma_para_aniline` | Table A.4（書頁 136）的 para 特殊 σ（酚欄、苯胺欄；吡啶欄不收） |
| `sigma_ortho_acid`、`sigma_ortho_phenol`、`sigma_ortho_aniline` | Table A.5（書頁 137–138）的 apparent σortho（羧酸、酚、苯胺；吡啶欄不收） |
| `should_match`、`should_not_match` | 取代基片段的 SMILES（`*` 是連接點），正例必須配到這一列、反例不得配到（D22） |
| 共用六欄 | `source_detail` 寫 A.1／A.4／A.5 的書頁；`source_original` 寫書頁 44 說明的 A.1 原始來源（Hansch et al. 1973、Exner 1978） |

`src/data/pka_equations.csv`（UTF-8 BOM，18 列）。每列一個可解離基團類別的一條式子：`role`（`nucleophile` 親核位點／`acid` 酸性位點）、`kind`（`hammett`、`hammett_ring`、`taft`）、`center_smarts`（可解離基團，映射編號 `key_map` ＝ 可解離原子、`center_map` ＝ 環上或 α 的中心原子）、`intercept` 與 `rho`（pKa = 截距 − ρ·Σσ，ρ 保留書的正負號寫法）、`sigma_set`（`sigma`／`sigma_star`）、`para_source`（`A1`、`A4_phenol`、`A4_aniline`）、`ortho_source`（`A5_acid`、`A5_phenol`、`A5_aniline`、`none`）、`roots`（Taft 取代基根的取法）、`priority`（同一可解離原子配到多列時，數字小的優先）、`position_rule`（位置判定與適用範圍）、`original_ref`（Perrin 原文引用的文獻）、正反例（完整分子的 SMILES）與共用六欄（`source_detail` 寫 Table A.2／A.3 的書頁）。脂肪硫醇兩列的式取自正文 §6.3.3（書頁 60），不在 A.2／A.3，已在 `notes` 註明。

程式：`engine/moleform_core/pka.py`（載入、取代基片段比對、Hammett／Taft、`validate_tables` 檢查正反例）、`site_activity.py`（位點排序與 SASA）；測試 `engine/tests/test_p7_5_pka.py`；輸出文件 `docs/verification/phase7-pKa-輸出.md`。模型、σ 加總規則與限制見 `docs/MODELS.md`。

## 程式位置
## 自由體積（使用者定義經驗法）基團表與係數表（任務 036a，D22、D55、D57）

`src/data/free_volume_groups.csv`（21 列；任務 036d 起芳香 C 拆為 FV01 C–H、FV20 取代、FV21 縮合）、`src/data/free_volume_coefficients.csv`（5 列）與 `src/data/free_volume_corrections.csv`（6 列，任務 036d，Bondi Table XVII 修正）。來源是使用者 2026-11-06 依論文整理的 Excel（`docs/references/自由體積算法_使用者表.xlsx`；論文清單待補），來源等級依 D55 為「使用者定義」，未經獨立驗證，稽核狀態全部「待使用者審」。這是使用者定義的經驗法，不是書中的自由體積分率，不用於 CTE。芳香族 H 欄（3.17）已由使用者刪除，不收錄。

| 欄位 | 說明 |
|---|---|
| `id` | 基團 FV01–FV19（依 xlsx 第 4 列的欄序，扣掉芳香族 H）；係數 FC01–FC05 |
| `基團名稱`、`SMARTS` | 基團表；SMARTS 自行撰寫（D22），正反例在 `tests/properties/freeVolumeCases.ts` |
| `原子數`、`情境原子` | 基團佔用的重原子數；情境原子是 SMARTS 中只作條件、不佔用的原子（從 0 起算，目前 19 列都沒有情境原子，機制保留），沒有時留空 |
| `Vω` | cm³/mol，xlsx 第 4 列的值，不得修改 |
| `類別`、`係數`、`辨識方式`、`優先順序` | 係數表；辨識方式為 SMARTS、橋環偵測（程式判斷）或其餘；優先順序 SBI(1) ＞ 橋環脂環(2) ＞ 芳香環(3) ＞ 其餘(4) |
| `出處` | 「使用者定義（依論文整理，論文清單待補）」、xlsx 檔名與儲存格位置；缺任一項報錯（D22） |
| `稽核狀態` | 目前只能是「待使用者審」 |
| `備註` | 與 Bondi／書的對照、歸類規則與推論、待使用者確認事項 |

任務 036b：酮 C=O（FV11，10.8，佔 2 個原子）、醛 C=O（FV12，11.5，佔 2 個）、酯基 –C(=O)–O–（FV13，佔 3 個；任務 036c 起數值為書的 –COO– 15.2，取代使用者表的 23，D58）都把羰基碳一併吃掉，羰基碳不另計為脂肪族 C（FV02、FV03、FV06 不再收羰基碳），酯基單鍵 O 不另計為醚 O；酮、醛數值不變。依據：Bondi (1964) Table XVI（p.450）的 >C=O 11.70 含羰基碳，使用者 2026-11-06 授權改用論文敘述；酯基＝C=O＋單鍵 O 為使用者 2026-11-06 的說明，使用者表的 23 來源未註明，已由 036c 取代。

任務 036d（D60）：芳香 C 依 Bondi (1964) Table XV（p.449）分三類：C–H 8.11（FV01，使用者值，Bondi 8.06）、取代 5.54（FV20）、縮合 4.74（FV21）；配對規則：兩個芳香環共用（三個芳香鄰居）→ 縮合，否則有氫 → C–H，否則 → 取代；茚滿與茀的稠合碳歸取代（詮釋，待使用者審）。FV20、FV21 的出處是 Bondi Table XV 與頁碼（非使用者表）。修正表 `free_volume_corrections.csv`（FX01–FX06，出處 Bondi Table XVII p.450，欄位：id、修正名稱、SMARTS、修正量（從 Vω 減）、出處、稽核狀態、備註）；環己基與環戊基 1.14 不套用、cis-稠合環 2.50 與共軛雙鍵間單鍵 0.25 不實作。

程式：`src/core/data/freeVolumeTables.ts`（格式與 RDKit 檢查）、`src/core/properties/freeVolume.ts`（切分、係數選擇、共聚物加權、Vf／Va）；測試 `tests/properties/freeVolume.test.ts`；輸出 `docs/verification/phase6-自由體積-經驗係數-輸出.md`（`npm run verify:phase6-fv`）。

## 堆積係數 k 與純聚物 Tg 表（任務 038，D22、D43、D61）

`src/data/packing_coefficient_k.csv`（50 列，UTF-8 含 BOM）：使用者 2026-11-07 提供的 k／Tg 表，由任務卡 `docs/tasks/038-relative-tg-ffv.md` 的表格以程式逐字轉錄。小寫 k＝堆積係數（Vω／V，無單位，0 到 1；程式稱 `packingK`），與大寫 K（Δα 覆寫值，K = 1／Δα，程式稱 `alphaOverride`）是不同的量。表中沒有 SMILES，不得自行補。表中的 Tg 是各材料的初始 Tg，不拿來互相運算或互相驗證。k 的溫度基準與定義、Tg 的來源論文與量測方法使用者未註明（待補）。

| 欄位 | 說明 |
|---|---|
| `id` | PK01–PK50，依使用者表的順序 |
| `結構類別` | 使用者表的類別（逐字）；任務 038 用來判斷 A、B 是否同一結構家族 |
| `材料名稱` | 逐字；查表用精確比對，不重複 |
| `k` | 堆積係數（逐字，保留末位的 0）；必須在 0 與 1 之間 |
| `Tg原文` | 使用者的寫法（逐字）：數值、「下限–上限」（en dash）、前面加「約」、或「—」（沒有） |
| `Tg下限`、`Tg上限` | °C；單一數值兩者相同，範圍取兩端，「—」留空；必須與 `Tg原文` 一致 |
| `Tg近似` | true／false（`Tg原文` 有「約」為 true） |
| `出處` | 「使用者提供的 k／Tg 表（來源論文待補），2026-11-07」；缺出處報錯（D22） |
| `稽核狀態` | 目前只能是「待使用者審」 |
| `備註` | 只放材料名稱本身帶的條件（未固化、250°C、加成型…），沒有其他說明或數值；可留空 |

程式：`src/core/data/packingCoefficientK.ts`（讀取、格式檢查、查表 `resolvePackingK`、Tg 解析 `parseTgText`、表內 Tg `tableTgOf`）、`src/core/properties/relativeTg.ts`（簡易 Tg 相對估算）；測試 `tests/properties/packingK.test.ts`、`relativeTg.test.ts`；輸出 `docs/verification/phase6-相對Tg-輸出.md`（`npm run verify:phase6-relative-tg`）。


- 讀取程式與檢查：`src/core/data/`（`csv.ts`、`readers.ts`、`validate.ts`、`chemcheck.ts`、`load.ts`）
- 測試：`tests/data/`


## 黏度、表面張力與界面能資料表（任務 P8-2，D22；PLAN 8.4–8.7）

四張新資料表，資料只抄書（van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009)），逐列看圖謄錄，每列有表號與書頁碼，`review_status` 一律 `pending`；括號值（書標為估計或不確定）保留並標示。看不清的值回報而不猜（本卡沒有看不清的值）。

| 檔案 | 內容 | 列數 | 備註 |
|---|---|---|---|
| `src/data/parachor_groups.csv` | Table 8.1（書頁 231）：Parachor 的原子與結構貢獻，三欄 Sugden、Mumford–Phillips、Quayle（雙鍵 Quayle 有低高兩端 16.3–19.1） | 18 | 單位 (mN/m)^(1/4)·cm³/mol；七員環 Sugden 欄書中空白，Mumford–Phillips 印 −4.0、Quayle 印 4.0（照書，未判斷哪個正確）；–CH2– 列與 >C< 加 2 個 –H 相同，程式以原子加總不重複計 |
| `src/data/viscosity_j_groups.csv` | Table 9.3（書頁 253）：莫耳極限黏度函數的基團貢獻 Ji（含 SMARTS 與正反例，D22） | 29 | 括號值（書標為不確定）寫成 `(11)` 等並於 j 欄保留括號；J18（acrylic）沒有 SMARTS，判定規則寫在備註；吡啶、吡咯烷酮、咔唑環（J27–J29）書只有圖，連接位置無法判定，未撰寫 SMARTS，遇到回報缺基團 |
| `src/data/surface_energy.csv` | Table 8.6（14 種液體：γL、γd、γp，書頁 240）、Table 8.7（**27** 個聚合物：γc、γs、γd、γp、極性、−dγs/dT，書頁 240）、Table 8.8（14 列 Van Oss 分量：γ、γLW、γAB、γ+、γ−，20 °C，書頁 242） | 55 | 欄位含物質名稱、SMILES（或只有名稱）、種類（liquid／polymer）、γ、γd、γp、`gc`（臨界表面張力，另列一欄）、單位、溫度、出處、`review_status`、`note`；Table 8.6、8.7 書未標溫度（溫度欄空白）；括號值於 `note` 標「書中括號值」，± 與 ≈ 值取中心值並於 `note` 說明；Table 8.8 的 γ− 在聚乙烯醇書印範圍 17–57，欄位留空；**Table 8.8 的 LW／AB 與 γd、γp 是不同分解，γd、γp 欄留空** |
| `src/data/surface_tension_temperature.csv` | Table 8.3（書頁 237）：γ(0)、Tc、γ∞、ks、ke | 11 | 書印「–」的欄位留空；只用於 Guggenheim 式（式 8.13）的文獻對照，不用來外推其他聚合物 |

SMILES 欄（重複單元與液體結構）是依書的名稱撰寫的結構，不是書的數值；書沒有說明結構的物質（二甲基矽氧烷液體、磷酸三甲苯酯與三氯聯苯〔異構物混合〕、纖維素類）不填 SMILES。

## Bouteloup 2019 片段參數表 dielectric_fragments_bouteloup2019.csv（任務 P8-13，D22、D39 補註 2、D77 補註）

來源：Bouteloup & Mathieu, Phys. Chem. Chem. Phys. 2019（DOI 10.1039/C9CP01704F）補充資料 Table S2、S3、S4（表格是結構圖，逐列看圖謄錄；docs/references/bouteloup2019_suppl.pdf 第 3–5 頁，補充資料頁碼同）。Table S1 是 Excel 檔，沒有下載。85 列：Table S2 的 68 個固定值（g0）、Table S3 的 6 組 A、B、Table S4 的 11 個 Ti；全部 `review_status = pending`。看不清而留空的值：沒有。

| 欄位 | 說明 |
|---|---|
| `id`、`片段` | 片段編號（BF01–BF74）與補充資料的名稱；T 列用同一個 id（Ketone*、Acid* 是表中的寫法） |
| `參數`、`表號`、`頁` | g0（S2，頁 3–4）、AB（S3，頁 5）、T（S4，頁 5） |
| `g0（D²）`、`A（D²）`、`B（D²）`、`Ti` | 原表數值（Ti 無單位）；`TR`、`TE` 是原表的訓練集、測試集化合物數（S4 只有 TR） |
| `環` | 空＝不檢查（含芳香環的片段）；否＝片段不可在環內；是＝在環內；五員環＝在環內且核心原子同在一個五員環 |
| `SMARTS` | 整個片段的 SMARTS（`[CX4]` ＝ 圖中的 R，sp3 碳）；AB 列的第一個原子是 R1。片段的原子範圍必須與命中範圍完全相同 |
| `Figure S1 寫法`、`SMARTS 出處` | 補充資料 Figure S1 有寫的 SMARTS 原文，與本表「Figure S1 的寫法加上整個片段比對所需的條件」或「自行撰寫（D22）」 |
| `正例`、`反例` | 切片結果必須含／不得含這個片段的 SMILES（測試用） |

程式：`engine/moleform_core/dielectric_bouteloup.py`（載入與格式檢查、切片段、式 1–7）；測試 `engine/tests/test_p8_13.py`。

## 反應溫度表 reaction_temperature.csv 與催化劑類別表 catalyst_classes.csv（任務 P8-21，D26 補註）

兩張表由 Claude 依公開文獻整理（D75：只用公開的代表結構），**全部 `review_status = pending`**，待使用者核對；檔案不含 BOM，由 `docs/tasks/P8-21-附件/` 原樣複製。`engine/scripts/assemble-engine.mjs` 掃描 `moleform_core/*.py` 內的 `"xxx.csv"` 字串，打包時自動複製進內嵌引擎（`catalyst_check.py` 內有兩個檔名）。

**reaction_temperature.csv**（55 列，與 `reaction_rules.csv` 的 `id` 一對一，測試檢查）

| 欄位 | 說明 |
|---|---|
| `rule_id` | 對應 `reaction_rules.csv` 的規則 id |
| `catalyst_role` | 必需（沒有催化劑幾乎不反應）／加速（不加也會反應，只是慢）／不需 |
| `catalyst_class` | 催化劑類別名稱，須在 `catalyst_classes.csv` 的 `class` 有定義；角色為「不需」時留空 |
| `onset_uncatalyzed_c`、`onset_catalyzed_c` | 無催化、有催化時的反應起始溫度（°C）；沒有可用數值就留空，程式改說「缺起始溫度資料」，不推算 |
| `uncat_basis`、`cat_basis` | 任務 P8-39：該起始溫度的基準，「DSC」或「恆溫」；有起始溫度就一定有值（載入時檢查） |
| `uncat_rate_k_min`、`cat_rate_k_min` | 任務 P8-39：DSC 升溫速率（K/min） |
| `uncat_ea_kj_mol`、`cat_ea_kj_mol` | 任務 P8-39：活化能（kJ/mol） |
| `cat_ref_mol_pct`、`cat_order` | 任務 P8-39：有催化起始溫度對應的催化劑用量（mol%，以環氧基為基準，本專案假設）與反應級數；只有環氧＋酚、環氧＋酸酐有值 |
| `basis`、`source` | 起始溫度的依據（例如 DSC 起始溫度）與文獻出處 |
| `review_status`、`notes` | 全部 pending；備註 |

**catalyst_classes.csv**（17 類）

| 欄位 | 說明 |
|---|---|
| `class` | 類別名稱（顯示在判定句中，例如「三級胺、咪唑或膦」） |
| `detect` | 判定方式：`smarts`（成分結構命中 SMARTS）、`element`（含指定元素）、`group`（命中 `functional_groups.csv` 的官能基 id）、`union`（列出的類別任一成立）、`smarts_or_element` |
| `pattern` | 對應的 SMARTS、元素符號、官能基 id 或類別名稱清單 |
| `notes` | 說明 |

判定一律看**所有成分的結構**，不看成分的分類（Catalyst／Initiator）；SMARTS 命中若碰到聚合物的 `*` 虛擬原子則不算。不修改 `reaction_rules.csv`、`functional_groups.csv`。

程式：`engine/moleform_core/catalyst_check.py`（載入與格式檢查、`mol_in_class`、`judge_reaction`）、`crosslink.py`；測試 `engine/tests/test_p8_21.py`、`tests/crosslink/p8-21.test.ts`。

任務 P8-39：`reaction_temperature.csv` 由 `docs/tasks/P8-39-附件/` 原樣取代（55 列，內容不改，全部 pending）；55 個反應中 22 個有起始溫度，其中 8 個（基準 DSC 且有升溫速率與活化能）可換算成恆溫值，其餘維持原值（不附 ±）或沒有資料。換算方法見 `docs/MODELS.md`「交聯起始溫度」一節。

## FAA 報告的聚合物分解溫度 td_tga_literature.csv（任務 P8-40，D80）

`src/data/td_tga_literature.csv`（25 列）：Lyon & Janssens, Polymer Flammability, DOT/FAA/AR-05/14, Table A-1（https://www.fire.tc.faa.gov/pdf/05-14.pdf）。氮氣、升溫 10 K/min；`td5_c` ＝ 起始分解溫度 Td（約失重 5 %）、`td50_c` ＝ 最大失重速率溫度 Tp（約失重 50 %），單位 °C，原表平均值 ±10 °C。欄位：`id`、`polymer`、`smiles`（重複單元，公開代表結構，D75）、`td5_c`、`td50_c`、`heating_rate_k_min`、`atmosphere`、`source`、`review_status`（全部 pending）、`notes`。只用在 `engine/scripts/p8_40_td_check.py` 與測試，計算時不讀；不是使用者的量測值（D02）。內容由 `docs/tasks/P8-40-附件/` 原樣複製。

## P11-5 的三張補充表（D98）

既有的表要和任務附件逐位元組相同，所以新資料另外放。全部 `pending`，出處逐列寫在 `source`。

- `src/data/small_molecule_supplement.csv`（5 列）：TEOS 的表面張力與密度、MTMS 的密度、環丁碸的表面張力與密度。欄位同 `monomer_literature.csv`；兩張表不可有同一個結構的同一個物性。由 `monomer_literature.lookup` 讀取。
- `src/data/td_tga_supplement.csv`（4 列）：丁基、己基、辛基、癸基取代的加成型聚降冰片烯，失重 5 % 的溫度。欄位同 `td_tga_literature.csv`，`td50_c` 空白（文獻沒有）。
- `src/data/parachor_supplement.csv`（1 列）：矽的 Parachor 增量。書 Table 8.1 的表（`parachor_groups.csv`）不動。
