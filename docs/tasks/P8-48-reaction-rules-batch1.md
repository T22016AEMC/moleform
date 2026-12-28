# P8-48：補反應規則第一批（環氧＋羧酸、丙烯酸、光起始劑）

- 提出：使用者 2026-12-24；2026-12-28 確認本卡範圍。
- 做：環氧＋羧酸、（甲基）丙烯酸、四類光起始劑、三種提醒文字。
- 環內雙鍵**不計入交聯**，只改提醒文字。光反應只判定「照光後會反應」，不算曝光後反應到幾 %。
- 前提：**黃金檔不變；既有配方原本算得出的數值不變。** 為此新規則放獨立檔案，不加進 `functional_groups.csv`、`reaction_rules.csv`。

## 一、資料

### 1. `src/data/reactive_motifs.csv`
新增一欄 `treat_as_group`（空白＝維持「尚未支援」）。

| id | 變更 |
|---|---|
| `acrylic.acid`（新增，放在 `double.ring` 之前） | 名稱「丙烯酸或甲基丙烯酸」；SMARTS `[CH2:1]=[C;$([CH1]),$([CH0]-[CH3]):2]-[CX3](=[OX1])[OX2H1]`；maps `1\|2`；all；reactant；treat_as_group `acrylic.acid` |
| `acid.carboxylic` | SMARTS 改為 `[$([CX3](=[OX1])[OX2H1]);!$([CX3](=[OX1])([OX2H1])c:c[CX3](=[OX1])[#7,#0]);!$([CX3](=[OX1])([OX2H1])[OX2,#7]):1][OX2H1:2]`（排除醯胺酸、碳酸、胺基甲酸）；maps 仍為 `2`；treat_as_group `acid.carboxylic` |
| `pi.acylphosphine`、`pi.oxime.ester`、`pi.benzil.ketal`、`pi.amino.ketone` | treat_as_group `initiator.photo` |
| `pi.benzophenone` | 不變；advice_zh 改「需要搭配胺類等供氫體，程式還沒支援」 |
| `double.ring` | advice_zh 改「後烤時可能進一步交聯，沒有計入」 |

（表中 `\|` 是 Markdown 跳脫，檔案裡寫 `|`。）

### 2. 新檔 `src/data/reaction_rules_extra.csv`
欄位與 `reaction_rules.csv` 相同，review_status 全部 `pending`：

| id | group_a | group_b | functionality a／b | 反應類型 | catalyst_required |
|---|---|---|---|---|---|
| `epoxy+carboxylic` | ether.epoxide | acid.carboxylic | 1／1 | 開環加成（酯化） | none |
| `acrylic.acid+initiator.thermal` | acrylic.acid | initiator.thermal | 2／1 | 同 `acrylate+initiator.thermal` | 同左 |
| `acrylic.acid+initiator.photo` | acrylic.acid | initiator.photo | 2／1 | 同 `acrylate+initiator.photo` | 同左 |

- `epoxy+carboxylic` 的 reaction_smarts：`[CX3:4](=[OX1:5])[OX2H1:1].[O:2]1[C:3][C:6]1>>[C:4](=[O:5])[O:1][C:3][C:6][O:2]`。體積變化欄空白，固化收縮沿用環氧開環的共用值（加入 `EPOXY_RING_OPENING_RULES`）。
- 丙烯酸兩條的 reaction_smarts 由 acrylate 對應規則改寫（酯改成酸），體積變化沿用 22.6。
- should_react、should_not_react 依現有格式各寫至少 2 組，並用現有的規則測試方式驗證。

### 3. `src/data/reaction_temperature.csv` 加三列

| 欄位 | `epoxy+carboxylic` |
|---|---|
| catalyst_role／class | 加速／三級胺、咪唑、膦或季銨鹽 |
| 未加催化劑 | 167 °C、DSC、10 K/min、51.7 kJ/mol |
| 加催化劑 | 110 °C、DSC、10 K/min、40.6 kJ/mol；cat_ref_mol_pct、cat_order 空白（不做用量修正） |
| source | 未加：環氧亞麻仁油／二硫代二丁酸，Macromolecules（doi:10.1021/acs.macromol.9b02700），起始 167、峰溫 184 °C；加：US 6,534,178 Table 6（羧基聚酯／雙酚 A 環氧，0.2% 氯化膽鹼，10 K/min），起始 108–111、峰溫 178–180 °C；活化能：Saad & Serag Eldin, J. Therm. Anal. Calorim.（doi:10.1007/s10973-011-2074-8） |
| notes | 未加催化劑的樣品不是雙酚 A 環氧，升溫速率未取得、以 10 K/min 計；估計值 |

丙烯酸兩列照 acrylate 對應列：必需；類別分別為熱自由基起始劑、光自由基起始劑（需照光）；溫度空白。

### 4. `src/data/catalyst_classes.csv`
- 新增 `季銨鹽或季鏻鹽`：smarts `[$([N+;X4;H0]),$([P+;X4])]([#6])([#6])([#6])[#6]`
- 新增 `三級胺、咪唑、膦或季銨鹽`：union，`三級胺、咪唑或膦|季銨鹽或季鏻鹽`
- 其他類別不改（環氧＋酚的判定不受影響）。

## 二、引擎

1. 只在有溫度資料的路徑生效。`temperature_table={}`（黃金比對）不載入 `reaction_rules_extra.csv`，也不套用 `treat_as_group`。
2. 有 `treat_as_group` 的 motif：把位點併入該成分的 `groups`，同時補 `unitGroupCounts`、端基、共聚物單元，讓官能度、當量、凝膠點走現有程式。名稱顯示 motif 的中文名（例如「光起始劑（肟酯）」），不顯示成 α-羥基烷基苯酮。
3. **`epoxy+carboxylic` 只在沒有其他環氧硬化配對時建立。** 配方的環氧已和酚、胺、酸酐、氰酸酯或苯并㗁嗪配對時不建立，羧酸維持現在的「另有未計入的反應基團」。原因：第 1 層只支援單一反應規則，多一條會讓原本算得出的凝膠與 Tg 變成不支援。
4. 硬化動力學、固化後 Tg、收縮等讀規則表的地方，都要讀得到新規則（`load_reaction_rules` 的呼叫端逐一檢查）。
5. `epoxy+carboxylic` 起始溫度的 ± 固定 40 °C（未加、加催化劑都是）；使用者填實測 DSC 時照舊 ± 10 °C。
6. P8-47 的濃度修正只限 `epoxy+phenol`，不套用到新規則。

## 三、判定與提醒文字

1. **單官能與多官能**：已有自由基配對時，說明依整個配方的參與成分決定（丙烯酸酯、甲基丙烯酸酯、丙烯醯胺、苯乙烯、丙烯酸的雙鍵合計）：
   - 每個成分每分子都只有 1 個：「只會變成長鏈，不會交聯；需要兩個以上雙鍵的成分。」
   - 有成分 ≥ 2 個：「會形成交聯網路。」
   - 聚合物成分不套用第一句。
2. **不加起始劑的自行聚合**：有丙烯酸酯、甲基丙烯酸酯或丙烯酸，沒有任何自由基起始劑，而且硬化溫度 ≥ 140 °C 時，判定文字後面加「；硬化溫度已達 140 °C，可能自行聚合（沒有計算反應程度）」。低於 140 °C 或沒填溫度時維持現有說明。
3. **肟酯**：配方有 `pi.oxime.ester` 時，說明加「肟酯加熱也會產生自由基，文獻的起始溫度約 70–198 °C（依結構與單體而異），烘烤時可能提前反應。」
4. **缺搭配文字**：羧酸寫「需要環氧」；丙烯酸寫「需要自由基起始劑（熱或光）」。同一成分兩者都有時都列。
5. 配方有四類光起始劑時，不得再出現「程式還沒支援這種起始劑」；二苯甲酮維持不支援。
6. 優化頁問題提示、成分詳細視窗、反應位置圖一致：已支援的 motif 用一般標記，不用虛線、不標「尚未支援」。

## 四、測試

新增 `engine/tests/test_p8_48.py`。未特別說明時硬化 150 °C、180 秒。

| # | 配方（重量比） | 預期 |
|---|---|---|
| 1 | 丙烯酸 `C=CC(=O)O` 99／AIBN 1 | 配對 `acrylic.acid+initiator.thermal`；說明有「只會變成長鏈」 |
| 2 | HDDA `C=CC(=O)OCCCCCCOC(=O)C=C` 99／TPO `Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1` 1 | 「照光後會反應」；說明有「會形成交聯網路」 |
| 3 | HDDA／OXE01 `CCCCCCC(=NOC(=O)c1ccccc1)C(=O)c1ccc(Sc2ccccc2)cc1` | 同 2，另有肟酯加熱提醒 |
| 4 | HDDA／651 `COC(OC)(c1ccccc1)C(=O)c1ccccc1`；HDDA／907 `CSc1ccc(cc1)C(=O)C(C)(C)N1CCOCC1` | 「照光後會反應」 |
| 5 | HDDA／二苯甲酮 | 仍為不支援 |
| 6 | HDDA 單獨，150 °C；再測 130 °C | 150 °C 有「可能自行聚合」；130 °C 沒有這句判定 |
| 7 | 環戊烯型 DCPA `C=CC(=O)OC1CC2CC1C1C=CCC21` 99／AIBN 1 | 原判定；環內雙鍵仍列「未計入」；說明有「後烤時可能進一步交聯」 |
| 8 | DGEBA 70／己二酸 `OC(=O)CCCCC(=O)O` 30，180 秒與 600 秒 | 配對 `epoxy+carboxylic`，官能度 2／2；起始溫度 168.18、133.44 °C，± 40；t95 溫度 347.3、280.7 °C |
| 9 | 案例 8 ＋ 2-甲基咪唑 `Cc1ncc[nH]1` 1；另測氯化膽鹼 `C[N+](C)(C)CCO.[Cl-]` | 都判定有催化劑；起始溫度 110.06 °C（180 秒）、76.98 °C（600 秒） |
| 10 | PN 50／DGEBA 45／己二酸 5 | 不建立 `epoxy+carboxylic`；除說明文字外與改版前相同 |
| 11 | 水楊酸 ＋ DGEBA | 只有環氧＋酚配對 |
| 12 | 聚醯胺酸單元 `*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1` | 不命中 `acid.carboxylic`，判定與改版前相同 |
| 13 | DGEBA ＋ 三羧酸 `OC(=O)CC(C(=O)O)CC(=O)O`（等當量） | 凝膠點轉化率算得出 |

容許差：溫度 ± 0.1 °C。PN 為 `[*:1]Cc1cc([*:2])ccc1O`（Mw 2000、PDI 2）；DGEBA 為 `CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1`。

- `reactive_motif_cases.csv`：丙烯酸、甲基丙烯酸兩列改為 `acrylic.acid:1|acid.carboxylic:1`；其他列不得改變，有變就停下來回報。
- 三個公開配方與固定範例新舊對照：數值全部不變，只允許說明文字改變，逐項列出。
- 既有測試因文字改變而更新的，逐條列在報告。

**預期值或 SMARTS 結果對不上時停下來回報，不自行改。**

## 五、文件

- 方法目錄：新增或更新環氧＋羧酸、自由基聚合的說明與限制，出處同第一節第 3 點；自行聚合出處 Drexel idea:3131 與 doi 對應論文（烷基丙烯酸酯 120–220 °C 不加起始劑可聚合）；肟酯加熱出處 PMC12787417、HAL hal-03745290。
- 限制照實寫：環氧＋羧酸未加催化劑的數據來自不同種類的環氧，± 40 °C；羧酸和環氧反應後生成的 OH 可能再酯化，沒有計入。
- `docs/DECISIONS.md` 新增一筆；報告 `docs/reports/P8-48-結果.md`；`docs/PLAN.md` 的 10x 改為完成並填報告路徑。
- 用台灣用詞（點兩下、預設、螢幕、儲存、使用者）。

## 六、不做

- 不改 `functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`、黃金檔。
- 不算曝光量、膜厚、氧氣影響；不算自由基聚合的反應程度與秒數。
- 不支援光酸、甘脲、氮丙啶、碳二亞胺、噁唑啉（後續任務）。
- 不加新頁面或輸入欄位。不讀、不改 `moleform-handoff`。

## 七、完成條件

- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 先提交，再 `npm run build` 與 `npm run dist --prefix desktop`（讓畫面上的版本號是本卡的提交；`assemble-engine` 不設時間限制）；新資料檔要確認有打包進去；**不執行安裝檔**，用 `win-unpacked` 檢查，只關自己啟動的程序。MoleForm 若正在執行，請使用者自己關閉
- [ ] 截圖：案例 2、6（150 °C）、8 的結果頁
- [ ] 推送，CI 通過；回報附 `win-unpacked` 執行檔與安裝檔的完整路徑
