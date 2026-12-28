# P8-49：補反應規則第二批（非鎓鹽光酸、甘脲、三聚氰胺＋光酸）與四個小修正

- 提出：使用者 2026-12-28 同意範圍。這是目前規劃的最後一批反應規則。
- 前提：**黃金檔、`functional_groups.csv`、`reaction_rules.csv` 不變；除了「三聚氰胺＋光酸」的判定外，既有配方的數值與判定不變。**
- 做法沿用 P8-48：新規則放 `reaction_rules_extra.csv`，motif 用 `treat_as_group` 併入，只在有溫度資料的路徑生效。
- 不加新頁面、不加輸入欄位、不算曝光量。

## 一、資料

### 1. `src/data/reactive_motifs.csv`

| id | 變更 |
|---|---|
| `pag.triazine`、`pag.nonionic.sulfonate` | treat_as_group `pag.onium`；顯示名稱仍用 motif 的中文名 |
| `nalkoxymethyl.amide` | treat_as_group `nalkoxymethyl.amide` |

### 2. `src/data/reaction_rules_extra.csv` 加兩條（review_status `pending`）

| id | group_a | group_b | 官能度 | reaction_smarts |
|---|---|---|---|---|
| `glycoluril+hydroxyl.phenolic` | nalkoxymethyl.amide | hydroxyl.phenolic | 1／1 | `[NX3;$(N-C=O):1][CH2:2][OX2:3][#6;!$(C=O):4].[OX2H1:5][cX3:6]>>[N:1][C:2][O:5][c:6].[O:3][#6:4]` |
| `glycoluril+hydroxyl.alcohol` | nalkoxymethyl.amide | hydroxyl.alcohol | 1／1 | `[NX3;$(N-C=O):1][CH2:2][OX2:3][#6;!$(C=O):4].[OX2H1:5][CX4:6]>>[N:1][C:2][O:5][C:6].[O:3][#6:4]` |

- 反應類型：縮合（醚，放出醇，隨烷基而定）；catalyst_required「酸」；副產物與體積變化的寫法照 `melamine.alkoxymethyl+…` 對應規則。
- should_react、should_not_react 各至少 2 組。已確認：四甲氧甲基甘脲＋苯酚只走酚規則，＋乙醇只走醇規則；HMMM 兩條都不命中。

### 3. 甲基丙烯酸（P8-48 漏寫）
兩條 `acrylic.acid+…` 的 reaction_smarts 都改為：
`[CH2:1]=[C;$([CH1]),$([CH0]-[CH3]):2]-[CX3:3](=[OX1:4])-[OX2H1:5].[C;v3;+0:6]>>[C:6]-[C:1]-[C:2]-[C:3](=[O:4])-[O:5]`
- 熱起始劑那條的 should_react 加 `CC(=C)C(=O)O+C[C](C)C#N`，光起始劑那條加 `CC(=C)C(=O)O+O=[C]c1ccccc1`。
- 產物不標自由基，notes 註明「只用於配對、計量與標記」。

### 4. `src/data/reaction_temperature.csv`
- 新增一欄 `photo_catalyst_class`：六條三聚氰胺規則與兩條甘脲規則填 `光酸產生劑（需照光）`，其他留空。
- 加兩列甘脲規則：

| 欄位 | 內容 |
|---|---|
| catalyst_role／class | 必需／強酸（磺酸或磷酸） |
| onset_catalyzed_c／cat_basis | 95／恆溫；升溫速率與活化能留空 |
| basis | 有酸時 95 °C、1 分鐘可形成負型圖案（聚羥基苯乙烯＋甘脲＋光酸，曝光後烘烤） |
| source | TW419615B 實例 III；實例 I 曝光前 110 °C、1 分鐘的軟烤後仍可正常顯影，表示沒有酸時幾乎不交聯 |
| notes | 95 °C 是專利實例的烘烤溫度，不是量測的起始溫度；估計值。醇的那列註明沿用酚的值 |

## 二、判定

1. **熱的酸優先：** 配方有 `catalyst_class`（強酸）時照現有流程。
2. **只有光酸時：** 沒有強酸，但命中 `photo_catalyst_class`，視為照光後有酸。用加催化劑的起始溫度判定，文字前面加「照光後」，等級照原判定：
   - 有起始溫度：「照光後會反應」；「照光後可能不反應：硬化溫度低於約 95 °C」
   - 沒有起始溫度：「照光後會反應（未檢查硬化溫度：缺起始溫度資料）」
   - 沒填硬化溫度：「照光後」加現有的未設定溫度文字
3. 兩者都沒有：甘脲為「可能不反應：缺少強酸（磺酸或磷酸）」，說明加「也可以用光酸產生劑」；三聚氰胺維持現在的「請確認：未加強酸…」。
4. **甘脲規則不得讓原本算得出的配方變成算不出：**
   - 配方的酚 OH 或醇 OH 已和其他交聯劑（環氧、異氰酸酯、三聚氰胺等）配對時，不建立甘脲配對，維持「另有未計入的反應基團」。
   - 配方有酚 OH 時只建立酚規則；沒有酚 OH 才建立醇規則。標了 `liquid: true` 的溶劑醇不建立配對。
5. 只有光酸、沒有強酸時，硬化動力學標不適用，原因「需要照光，沒有計算曝光後的反應程度」。凝膠點、當量、完全固化 Tg 照常計算。
6. **光酸與起始劑分子自己帶的其他反應基團**（例如降冰片烯醯亞胺磺酸酯的降冰片烯、噻吩型肟磺酸酯的雙鍵）不列入「缺少搭配」「尚未支援」，也不觸發自行聚合提醒。適用於命中 `pag.*`、`pi.*` motif 或 `pag.onium`、`initiator.*` 官能基的**小分子**；聚合物不適用。該成分的詳細視窗仍可看到這些基團。
7. 缺搭配文字：酚羥基與醇的搭配加「甘脲」；N-烷氧甲基寫「需要含 OH 的成分與酸催化劑」。

## 三、提醒

- 有 `pag.nonionic.sulfonate` 時說明加：「這類光酸受熱也可能產生酸，文獻的熱分解起始約 135–227 °C（依結構而異），高溫烘烤時可能提前反應。」出處 RadTech 2008 論文 055（非離子型 i-line 光酸，TGA，N₂，10 °C/min）。
- 硬化溫度 ≥ 135 °C 時，這句接到判定文字後面，縮短為「；硬化溫度已達 135 °C，光酸可能受熱產生酸」。

## 四、畫面文字的兩個修正

1. 「殘留官能基— X」改為「完全反應後殘留— X」。包含結果頁、點開的說明與方法目錄；引擎 `layer1.py` 的目標名稱屬於黃金檔範圍，不改。優化頁若顯示同一個值，介面上用同樣名稱。
2. 固化後 Td 標題：凝膠判定為「理論上不會凝膠」時，「固化後（環氧網路）」改為「固化後（環氧）」。數值不變。

## 五、文件修正

- 自行聚合的出處改為：Experimental study of the spontaneous thermal homopolymerization of methyl and n-butyl acrylate, J. Appl. Polym. Sci. 118 (2010) 1898–1909，doi:10.1002/app.32313（120 與 140 °C，不加起始劑）。換掉方法目錄與 D86 的「Drexel idea:3131」「對應論文的 doi 尚未取得」。

## 六、測試

新增 `engine/tests/test_p8_49.py`。硬化 60 秒，溫度見表；聚合物 Mw 2000、PDI 2；數字為重量比。

| # | 配方 | 硬化溫度 | 預期 |
|---|---|---|---|
| 1 | DGEBA 98／NIT 2；DGEBA 98／TRZ 2 | 110 | 配對 `epoxy+pag.cationic`，「照光後會反應」；起始劑名稱不顯示成鎓鹽 |
| 2 | DGEBA 98／MDT 2；DGEBA 98／OXS 2 | 110 | 同 1，而且沒有降冰片烯、雙鍵、環內雙鍵、自行聚合的文字 |
| 3 | PHS 83／TMMGU 15／MDT 2 | 110 | 配對 `glycoluril+hydroxyl.phenolic`，TMMGU 官能度 4，「照光後會反應」，凝膠點算得出 |
| 4 | 同 3 | 80 | 「照光後可能不反應：硬化溫度低於約 95 °C」 |
| 5 | 同 3 | 150 | 「照光後會反應；硬化溫度已達 135 °C，光酸可能受熱產生酸」 |
| 6 | PHS 85／TMMGU 15 | 110 | 「可能不反應：缺少強酸（磺酸或磷酸）」 |
| 7 | PHS 83／TMMGU 15／PTSA 2 | 110 | 「會反應」 |
| 8 | PN 83／HMMM 15／TPS 2 | 110 | 「照光後會反應（未檢查硬化溫度：缺起始溫度資料）」；凝膠點與改版前相同 |
| 9 | PN 85／HMMM 15；PN 83／HMMM 15／PTSA 2 | 110 | 判定與數值都和改版前相同 |
| 10 | PN 45／DGEBA 45／TMMGU 10 | 180 | 不建立甘脲配對；數值與改版前相同 |
| 11 | PHS 83／TMMGU 15／MDT 2，加 PGME（`COCC(C)O`，溶劑區） | 110 | 只有酚規則，凝膠點與案例 3 相同 |
| 12 | 甲基丙烯酸 99／AIBN 1 | 110 | 配對 `acrylic.acid+initiator.thermal`，反應式測試通過 |
| 13 | HDDA 99／TPO 1、DCPA 99／AIBN 1 | 110 | 與改版前相同（單體自己的環內雙鍵提醒要保留） |

結構：
- PN `[*:1]Cc1cc([*:2])ccc1O`；PHS `[*:1]CC([*:2])c1ccc(O)cc1`
- TMMGU `COCN1C(=O)N(COC)C2C1N(COC)C(=O)N2COC`；HMMM `COCN(COC)c1nc(N(COC)COC)nc(N(COC)COC)n1`
- TPS `c1ccc(cc1)[S+](c1ccccc1)c1ccccc1.O=S(=O)([O-])C(F)(F)F`；PTSA `Cc1ccc(cc1)S(=O)(=O)O`
- MDT `O=C1C2C3CC(C=C3)C2C(=O)N1OS(=O)(=O)C(F)(F)F`；NIT `O=C1c2cccc3cccc(c23)C(=O)N1OS(=O)(=O)C(F)(F)F`
- OXS `Cc1ccccc1C(C#N)=C1C=CC(=NOS(=O)(=O)CCC)S1`；TRZ `COc1ccc(cc1)-c1nc(nc(n1)C(Cl)(Cl)Cl)C(Cl)(Cl)Cl`
- DGEBA、HDDA、TPO、DCPA、AIBN 同 P8-48。

- `reactive_motif_cases.csv` 的命中結果不得改變；有變就停下來回報。
- 三個公開配方與固定範例新舊對照：引擎數值與判定全部不變；介面只有第四節兩處名稱改變。
- 既有測試因本卡更新的，逐條列在報告。

**預期值或反應式對不上時停下來回報，不自行改。**

## 七、文件

- 方法目錄補甘脲交聯、光酸的說明與限制：95 °C 是估計值；不算曝光量與酸的擴散；三聚氰胺＋光酸沒有起始溫度資料。
- `docs/DECISIONS.md` 新增一筆；報告 `docs/reports/P8-49-結果.md`；`docs/PLAN.md` 的 10y 改為完成並填報告路徑。
- 用台灣用詞（點兩下、預設、螢幕、儲存、使用者）。

## 八、不做

- 不改黃金檔、`functional_groups.csv`、`reaction_rules.csv`、`tg_flory_k.csv`。
- 不做羥甲基甘脲、酚環上的烷氧甲基、甘脲自身縮合、光阻脫保護。
- 不讀、不改 `moleform-handoff`。

## 九、完成條件

- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 先提交再 `npm run build` 與 `npm run dist --prefix desktop`（`assemble-engine` 不設時間限制）；**不執行安裝檔**，用 `win-unpacked` 檢查，只關自己啟動的程序。MoleForm 若正在執行，請使用者自己關閉
- [ ] 截圖：案例 3、案例 8、P8-48 的案例 8（DGEBA 70／己二酸 30，看兩處名稱）
- [ ] 推送，CI 通過；回報附 `win-unpacked` 執行檔與安裝檔的完整路徑
