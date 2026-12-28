# P8-50：補齊反應溫度資料，讓反應之間能比高低

- 提出：使用者 2026-12-28 同意範圍（現階段目標：所有反應都能比高低；數值只供參考）。
- 前提：**黃金檔、`functional_groups.csv`、`reaction_rules.csv` 不變；`temperature_table={}` 的路徑完全不變。**
- 不加輸入欄位、不加新頁面。數值、出處都已給定，照填，不要自己找資料或改數字。
- 完成後 60 條規則中：43 條表中有起始溫度、9 條由起始劑計算、7 條靠照光啟動、1 條（異氰酸酯＋酚）只說快慢。

## 一、由起始劑計算起始溫度（9 條）

適用規則：`acrylate`、`methacrylate`、`acrylamide`、`styrene`、`acrylic.acid` 各自的 `+initiator.thermal`，以及 `thiol+alkene.allyl`、`thiol+vinyl.ether`、`thiol+norbornene`、`thiol+acrylate`。

### 1. 公式（新模組 `engine/moleform_core/radical_onset.py`）

- k(T) ＝ Ap·e^(−Ep/RT) × √( f × Ad·e^(−Ed/RT) × [I] ÷ (At·e^(−Et/RT)) )，單位 1/秒
- 整理成 k(T) ＝ k₀·e^(−E/RT)：E ＝ Ep ＋ (Ed − Et)/2；k₀ ＝ Ap·√(f·Ad·[I]/At)
- 恆溫起始溫度（硬化時間 t 秒內反應 5 %）：T ＝ E ÷ { R·ln[ k₀·t ÷ ln(1/0.95) ] }，R ＝ 8.314，T 用 K
- 反應達 95 % 的溫度沿用 `catalyst_check.time_to_95_c(T, E)`
- ± 固定 20 °C
- [I]（mol/kg，視為 mol/L，即假設 1 kg/L）＝ 起始劑分子莫耳數 ÷ 固體質量。固體質量與 `epoxy_phenol_concentration` 同樣做法：加總全部成分的 `massRel`，不含標了 `liquid` 而且沒有本規則反應基團的成分。
- 缺質量或分子量時 [I] 用 0.06，說明加「起始劑用量未知，以 0.06 mol/kg 計」。[I] 是 0 時視同缺值。
- 有多個熱起始劑時各算一次，取起始溫度最低的那一個。

### 2. 單體常數（新檔 `src/data/radical_monomers.csv`，review_status `pending`）

| id | Ap（L/mol·s） | Ep（kJ/mol） | At（L/mol·s） | Et（kJ/mol） | f | 用於 |
|---|---|---|---|---|---|---|
| acrylate | 2.21e7 | 17.9 | 1.0e9 | 0 | 0.6 | 丙烯酸酯、丙烯醯胺、丙烯酸、四條硫醇–烯 |
| methacrylate | 4.9e5 | 18.21 | 9.8e7 | 2.93 | 0.43 | 甲基丙烯酸酯、甲基丙烯酸 |
| styrene | 4.27e7 | 32.5 | 9.8e7 | 2.93 | 0.43 | 苯乙烯 |

出處與說明（寫進檔案的 source、notes 欄）：
- acrylate、styrene 的 Ap、Ep：IUPAC 評估值（丙烯酸丁酯、苯乙烯），Pure Appl. Chem.，doi:10.1515/pac-2018-1108。
- acrylate 的 At 是**校正值**：用一個數值同時對上四個公開 DSC 量測。HDDA＋2 mol% AIBN、5 °C/min，約 57 °C 開始（doi:10.1007/s00706-020-02726-y）；PETMP／TEGDVE 加 1 wt% 起始劑、10 °C/min 的峰溫 AIBN 96、1,1'-偶氮雙(環己甲腈) 116、DCP 131 °C（Thermal polymerization of thiol–ene network-forming systems），計算值 95、114、139 °C。f 為假設值。
- methacrylate 四個常數：Tefera 等 1997（MMA，https://ris.utwente.nl/ws/files/6649377/Tefera97modeling1.pdf）。
- styrene 的 At、Et、f 沿用 methacrylate；丙烯醯胺、丙烯酸沿用 acrylate；四條硫醇–烯共用同一組，**彼此不能互比**，只反映起始劑的差別。
- `acrylic.acid` 規則：成分符合 `[CH2]=[C;H0]([CH3])C(=O)[OX2H1]` 用 methacrylate，否則用 acrylate。

### 3. 起始劑常數（新檔 `src/data/initiator_kinetics.csv`，review_status `pending`）

依表列順序比對 SMARTS，**第一個命中的為準**：

| id | 名稱 | SMARTS | Ad（1/s） | Ed（kJ/mol） | 代表化合物 |
|---|---|---|---|---|---|
| azo.cyclohexyl | 環己腈型偶氮 | `[NX2]=[NX2]-[C;R](C#N)` | 1.10e16 | 142.0 | 1,1'-偶氮雙(環己甲腈) |
| azo.nitrile | 腈型偶氮 | `[NX2]=[NX2]-[CX4]C#N` | 2.89e15 | 130.23 | AIBN |
| azo.other | 其他偶氮 | `[NX2]=[NX2]` | 2.89e15 | 130.23 | 沿用 AIBN |
| peroxydicarbonate | 過氧化二碳酸酯 | `[OX2]C(=O)[OX2][OX2]C(=O)[OX2]` | 7.44e15 | 126.39 | BCPC |
| peroxymonocarbonate | 過氧化單碳酸酯 | `[OX2;!$(OO)]C(=O)[OX2][OX2][CX4]` | 2.49e16 | 150.15 | 過氧化異丙基碳酸第三丁酯 |
| diacyl.aromatic | 芳香族二醯基過氧化物 | `cC(=O)[OX2][OX2]C(=O)` | 6.94e13 | 122.35 | BPO |
| diacyl.aliphatic | 脂肪族二醯基過氧化物 | `C(=O)[OX2][OX2]C(=O)` | 3.92e14 | 123.37 | 過氧化二月桂醯 |
| perester.aromatic | 過氧化苯甲酸酯 | `cC(=O)[OX2][OX2][CX4]` | 2.23e16 | 151.59 | 過氧化苯甲酸第三丁酯 |
| perester.quaternary | 過氧化酯（α 四級碳） | `[CX4;H0]C(=O)[OX2][OX2][CX4]` | 7.09e14 | 123.59 | 過氧化新戊酸第三丁酯 |
| perester.tertiary | 過氧化酯（α 三級碳） | `[CX4;H1]C(=O)[OX2][OX2][CX4]` | 1.54e14 | 124.90 | 過氧化-2-乙基己酸第三丁酯 |
| perester.other | 其他過氧化酯 | `C(=O)[OX2][OX2][CX4]` | 2.23e16 | 151.59 | 沿用過氧化苯甲酸第三丁酯 |
| peroxyketal | 過氧化縮酮 | `[CX4]([OX2][OX2])[OX2][OX2]` | 3.47e15 | 142.40 | 1,1-二(第三丁基過氧)環己烷 |
| hydroperoxide | 氫過氧化物 | `[OX2H1][OX2]` | 1.15e12 | 132.56 | 氫過氧化異丙苯 |
| dialkyl.cumyl | 異丙苯型二烷基過氧化物 | `c[CX4][OX2][OX2][CX4]` | 9.24e15 | 152.67 | DCP |
| dialkyl | 二烷基過氧化物 | `[CX4][OX2][OX2][CX4]` | 4.20e15 | 153.46 | DTBP |

- 出處：Nouryon, Initiators for Acrylics Manufacturing（https://www.nouryon.com/globalassets/inriver/resources/brochure-initiators-for-acrylics-manufacturing-en_us.pdf）。環己腈型的 Ed 原文小數被截斷，取 142.0。
- 都沒命中（但屬於 `initiator.thermal`）時不計算，維持現在的「未檢查硬化溫度」文字。

### 4. 接到現有判定

- 結果用和 `onset_estimate` 相同的欄位回傳，放進 `est_cat`（這 9 條的角色都是「必需」），走現有的 `judge_reaction`，文字格式不變。沒有對應的欄位填 None；`basisType` 填 `起始劑`；另加 `radical`：起始劑名稱與類別、[I]、E、是否用預設用量。
- 使用者填了實測 DSC 時以實測為準（現有規則），活化能用這裡算的 E，± 10 °C。
- 硫醇–烯只有光起始劑、沒有熱起始劑時，判定改為「照光後會反應」，不算溫度。兩種都有時照熱起始劑計算。
- 硬化動力學（反應程度、凝膠時間）**維持不適用**：連鎖聚合不在第 1 層範圍。這 9 條只給起始溫度與 95 % 溫度。
- 交聯起始溫度的詳細說明：這 9 條改顯示「由起始劑分解速率計算」、起始劑類別、用量、E；不要顯示空的 DSC 欄位。並加：「未計入阻聚劑、氧氣與自動加速，實際起始溫度可能較高。」

## 二、`src/data/reaction_temperature.csv` 填值

新增一欄 `same_as`（放最後一欄，沒有就留空）。**下表沒列的格子不動**；列出的都是 review_status `pending`。

未加催化劑（uncat 四欄；DSC 的升溫速率都填 10）：

| rule_id | 起始 °C | 基準 | 活化能 | ± | same_as |
|---|---|---|---|---|---|
| resol.methylol-methylene | 133 | DSC | 72.2 | 30 | |
| resol.methylol-ether | 133 | DSC | 72.2 | 30 | resol.methylol-methylene |
| resol.methylol+phenol_ring（原本 60 恆溫，改掉） | 133 | DSC | 72.2 | 30 | resol.methylol-methylene |
| melamine.alkoxymethyl+hydroxyl.phenolic | 123 | DSC | 77 | 40 | |
| melamine.methylol+hydroxyl.phenolic | 123 | DSC | 77 | 40 | melamine.alkoxymethyl+hydroxyl.phenolic |
| maleimide+propenyl.copolymerization | 150 | DSC | 78.2 | 30 | |
| epoxy+amine.secondary.aromatic | 155 | DSC | 58.8 | 40 | |
| maleimide+amine.secondary.aromatic | 188 | DSC | 108 | 30 | maleimide+amine.primary.aromatic |
| benzoxazine+epoxy | 203 | DSC | 81 | 30 | benzoxazine.ring_opening |
| epoxy+cyanate | 220 | DSC | 106.7 | 30 | cyanate.trimerization |
| silanol.condensation-water | 100 | 恆溫 | — | — | |
| silanol+silane.alkoxy | 100 | 恆溫 | — | — | silanol.condensation-water |
| epoxy+amine.secondary.aliphatic | 25 | 恆溫 | — | — | |
| maleimide+amine.primary.aliphatic | 25 | 恆溫 | — | — | |
| maleimide+amine.secondary.aliphatic | 25 | 恆溫 | — | — | |

加催化劑（cat 四欄；`cat_ref_mol_pct`、`cat_order` 留空）：

| rule_id | 起始 °C | 基準 | 活化能 | ± | same_as |
|---|---|---|---|---|---|
| hydrosilylation | 70 | DSC（10） | 90 | 30 | |
| epoxy+cyanate | 150 | DSC（10） | 92 | 20 | cyanate.trimerization |
| melamine.alkoxymethyl+hydroxyl.phenolic | 82 | 恆溫 | — | — | （加催化劑的值沿用醇，寫在 notes） |
| melamine.methylol+hydroxyl.phenolic | 82 | 恆溫 | — | — | |
| melamine.methylol+amide.nh | 82 | 恆溫 | — | — | melamine.methylol+hydroxyl.alcohol |
| melamine.alkoxymethyl+amide.nh | 82 | 恆溫 | — | — | melamine.alkoxymethyl+hydroxyl.alcohol |
| silane.hydrolysis | 25 | 恆溫 | — | — | |

- ± 與預設（未加 30、加 20）不同的，加進 `ONSET_PM_RULE_C`：`melamine.alkoxymethyl+hydroxyl.phenolic` 40、`melamine.methylol+hydroxyl.phenolic` 40、`epoxy+amine.secondary.aromatic` 40、`hydrosilylation` 30。恆溫基準的列不附 ±（現有規則）。
- `glycoluril+hydroxyl.alcohol` 的 `same_as` 填 `glycoluril+hydroxyl.phenolic`（數值不動）。

各列的 basis／source／notes：

| rule_id | 內容 |
|---|---|
| resol 三列 | DSC 固化範圍 133–220 °C、峰溫 178 °C，10 °C/min；Kissinger 活化能 72.23 kJ/mol（Hu 等 2022，doi:10.1177/09673911221102114，Ba(OH)₂ 合成的甲階酚醛）。原文沒有分開三種反應，三列視為相同 |
| melamine＋酚 | 由峰溫 173 °C（10 °C/min）與 120 °C、30 分鐘反應 57 % 以一級反應算出活化能 77 kJ/mol、5 % 轉化 123 °C（PMC6722651，間苯二酚／HMMM 1:1）。間苯二酚比一般酚醛活潑，實際可能較高 |
| maleimide＋丙烯基 | DSC 放熱 150–300 °C、活化能 78.2 kJ/mol（4,4'-bis[2-(1-propenyl)phenoxy]benzophenone／BMI，ResearchGate 287388313）；升溫速率以 10 °C/min 計 |
| epoxy＋二級芳香胺 | 由一級芳香胺（123 °C、58.8 kJ/mol）與二級／一級速率比 0.26 推算；速率比 130 °C 0.12、205 °C 0.26（DGEBA／DDS，Polymer 34 (1993) 4488）；苯胺模型 0.18–0.5 |
| benzoxazine＋epoxy | 苯并㗁𠯤先開環才與環氧反應（RSC Adv. 2020, 10, 25629，BA-a／DGEBA 峰溫 254 °C），沿用開環的值 |
| epoxy＋cyanate | 沿用氰酸酯三聚；加入 25 % 環氧時峰溫與純氰酸酯相同或略升（University of Dayton，Preparation, Cure, and Characterization of Cyanate Ester-Epoxy Blends）；其他體系無催化 148–215 °C |
| silanol 兩列 | 末端矽醇縮合主要在約 100 °C，約 250 °C 接近完成（Fire 2023, 6, 429）；另一篇 80–145 °C（Appl. Spectrosc. 70 (2016) 1328） |
| 脂肪胺＋馬來醯亞胺兩列 | 脂肪胺的 aza-Michael 加成在室溫、不加催化劑即可進行，芳香胺在室溫不反應（doi:10.3389/fchem.2019.00729）；沿用 α,β-不飽和羰基的一般行為，不是馬來醯亞胺的直接量測 |
| epoxy＋二級脂肪胺 | 沿用一級脂肪胺的常溫；羥基催化時一級與二級胺活化能 50、52 kJ/mol，相近（ResearchGate 228025270 頁面引用） |
| hydrosilylation | Karstedt 觸媒的 DSC 起始 60–80 °C 取 70（二手彙整頁 eureka.patsnap.com/materials/vinyl-terminated-polysiloxane）；活化能 80–100 kJ/mol 取 90（doi:10.1021/acsomega.4c09881）。含抑制劑的商品會更高 |
| silane.hydrolysis | 酸或鹼催化的溶膠–凝膠法在室溫附近進行；需要水。估計值，沒有直接量測 |
| melamine＋醯胺兩列 | 沿用醇的值；沒有直接量測 |

- 其他欄位不動。含抑制劑、需要水等限制寫在 notes。

## 三、畫面文字

1. `same_as` 有值時，交聯起始溫度的詳細說明加：「溫度沿用『○○』（反應名稱），兩者不能互相比較。」判定主文字不加。
2. 所有起始溫度的詳細說明最後加：「兩個反應的起始溫度相差小於 ± 值時，視為差不多。」
3. `isocyanate+phenol` 未加催化劑時，判定文字改為「請確認：未加錫化合物或三級胺；酚和異氰酸酯的反應比醇慢數百倍，通常需要催化劑」，等級不變（confirm）。加催化劑時維持「未檢查硬化溫度」。notes 填：25 °C 速率常數（甲苯，相對值）酚 0.005、一級醇 2–4（Virginia Tech 學位論文 Table 2.9）。

## 四、測試

新增 `engine/tests/test_p8_50.py`。數字為重量比；溫度容許 ±0.5 °C。

**A. 由起始劑計算**

| # | 配方 | 硬化時間 | 起始 | 95 % |
|---|---|---|---|---|
| 1 | HDDA 99／AIBN 1 | 180 秒 | 50.4 | 99.6 |
| 2 | HDDA 99／AIBN 1 | 60 秒 | 62.4 | 115.5 |
| 3 | HDDA 99／DCP 1 | 180 秒 | 90.3 | 144.8 |
| 4 | EGDMA 99／AIBN 1 | 180 秒 | 77.9 | 137.5 |
| 5 | EGDMA 98／AIBN 2 | 180 秒 | 73.7 | 131.7 |
| 6 | EGDMA 99／BPO 1 | 180 秒 | 87.5 | 154.5 |
| 7 | EGDMA 99／DCP 1 | 180 秒 | 121.4 | 187.4 |
| 8 | 苯乙烯 99／BPO 1 | 180 秒 | 91.1 | 147.2 |
| 9 | PETMP 54／TEGDVE 45／DCP 1 | 180 秒 | 90.3 | 144.8 |
| 10 | 丙烯酸 99／AIBN 1；甲基丙烯酸 99／AIBN 1 | 180 秒 | 50.4；77.9 | 99.6；137.5 |

- 11：案例 1 在 100 °C「會反應」、50 °C「接近起始溫度（約 50 ± 20 °C，180 秒），請確認」、25 °C「可能不反應：硬化 180 秒約需 50 ± 20 °C 以上才開始反應」。
- 12：PETMP 54／TEGDVE 45／184 1 →「照光後會反應」；HDDA 99／TPO 1 與改版前相同。
- 13：起始劑分類：表中 15 類各用一個代表結構測；另測 10 小時半衰期溫度（kd ＝ ln2/36000）：AIBN 64.0、BPO 71.3、DCP 112.5、DTBP 121.0、過氧化苯甲酸第三丁酯 102.8 °C，容許 ±0.3。
- 14：順序：同單體、同用量（1 wt%）、180 秒，AIBN ＜ BPO ＜ DCP；同起始劑，丙烯酸酯 ＜ 甲基丙烯酸酯。
- 15：缺質量時用 0.06 mol/kg 並有說明文字。

**B. 表中填值（180 秒、未加催化劑，另註明者除外）**

| 規則 | 起始 | 95 % |
|---|---|---|
| resol.methylol-methylene | 124.5 | 215.5 |
| melamine.alkoxymethyl+hydroxyl.phenolic | 113.6 | 192.7 |
| maleimide+propenyl.copolymerization | 141.5 | 232.1 |
| epoxy+cyanate | 211.4 | 299.4 |
| epoxy+cyanate（加催化劑） | 140.2 | 214.3 |
| epoxy+amine.secondary.aromatic | 151.2 | 288.3 |
| maleimide+amine.secondary.aromatic | 178.3 | 252.6 |
| benzoxazine+epoxy | 197.2 | 312.1 |
| hydrosilylation（加催化劑） | 59.3 | 106.8 |

- 16：DGEBA 60／N,N'-二甲基-MDA 40，100 °C：「可能不反應：硬化 180 秒約需 151 ± 40 °C 以上才開始反應」。
- 17：DGEBA 50／BA-a 50，180 °C：兩個配對都是「接近起始溫度（約 197 ± 30 °C，180 秒），請確認（未加酸）」；詳細說明有「溫度沿用」文字。
- 18：DGEBA 80／哌𠯤 20，100 °C：「會反應」。
- 19：MDI 52／雙酚 A 48：文字如第三節 3。
- 20：60 條規則的分類數：43 條表中有起始溫度、9 條由起始劑計算、7 條照光、1 條只說快慢。`same_as` 指到的規則必須存在而且不指向自己。

結構：
- HDDA `C=CC(=O)OCCCCCCOC(=O)C=C`；EGDMA `C=C(C)C(=O)OCCOC(=O)C(=C)C`；苯乙烯 `C=Cc1ccccc1`；丙烯酸 `C=CC(=O)O`；甲基丙烯酸 `C=C(C)C(=O)O`
- PETMP `SCCC(=O)OCC(COC(=O)CCS)(COC(=O)CCS)COC(=O)CCS`；TEGDVE `C=COCCOCCOCCOC=C`；184 `O=C(c1ccccc1)C1(O)CCCCC1`
- AIBN `CC(C)(C#N)N=NC(C)(C)C#N`；BPO `O=C(OOC(=O)c1ccccc1)c1ccccc1`；DCP `CC(C)(OOC(C)(C)c1ccccc1)c1ccccc1`；DTBP `CC(C)(C)OOC(C)(C)C`；過氧化苯甲酸第三丁酯 `CC(C)(C)OOC(=O)c1ccccc1`
- DGEBA `CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1`；BA-a `CC(C)(c1ccc2c(c1)CN(CO2)c1ccccc1)c1ccc2c(c1)CN(CO2)c1ccccc1`
- N,N'-二甲基-MDA `CNc1ccc(Cc2ccc(NC)cc2)cc1`；哌𠯤 `C1CNCCN1`；MDI `O=C=Nc1ccc(Cc2ccc(N=C=O)cc2)cc1`；雙酚 A `CC(C)(c1ccc(O)cc1)c1ccc(O)cc1`

**C. 新舊對照**：三個公開配方與固定範例，除了命中本卡列出規則的反應判定、起始溫度與其硬化動力學之外，數值全部不變。有改變的逐條列在報告。

- 既有測試因本卡更新的（表的欄位數、有起始溫度的筆數、「未檢查硬化溫度」文字、resol 的 60 °C、PN 85／HMMM 15 的「沒有無催化時的起始溫度資料」等），逐條列在報告。
- **預期值或 SMARTS 對不上時停下來回報，不自行改數字。**

## 五、文件

- 方法目錄：`reaction.onset_temperature` 補「由起始劑計算」的公式、常數出處與限制；`reaction.temperature_check` 補沿用值的說明。方法目錄測試釘住的欄位不改，出處放 `source`。
- `docs/DECISIONS.md` 新增一筆；`docs/PLAN.md` 的 10zb 改為完成並填報告路徑；報告 `docs/reports/P8-50-結果.md`。
- `docs/references/` 不上傳 GitHub，裡面的 Tg 資料檔本卡不處理。
- 用台灣用詞（點兩下、預設、螢幕、儲存、使用者）。

## 六、不做

- 不算連鎖聚合的反應程度、凝膠點；不加阻聚劑、氧氣、自動加速的模型。
- 不做跨配方比較頁；不改既有有值規則的數值（`resol.methylol+phenol_ring` 除外）。
- 不讀、不改 `moleform-handoff`。

## 七、完成條件

- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 先提交（連同目前 `docs/PLAN.md` 未提交的修改）再 `npm run build` 與 `npm run dist --prefix desktop`（`assemble-engine` 不設時間限制）；**不執行安裝檔**，用 `win-unpacked` 檢查，只關自己啟動的程序。MoleForm 若正在執行，請使用者自己關閉
- [ ] 確認兩個新 CSV 有打包進 `win-unpacked/resources/engine/data`
- [ ] 截圖：案例 4 的起始溫度詳細說明、案例 17 的詳細說明、案例 19 的判定
- [ ] 推送，CI 通過；回報附 `win-unpacked` 執行檔與安裝檔的完整路徑
