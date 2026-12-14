# 任務 P8-13：小分子介電常數改為文獻值優先、查不到時改用 Bouteloup 2019 方法，修正 PGME 表面張力

編號：P8-13
建立日期：2026-12-14
指派給：Claude Code

## 目標

小分子只要有實測介電常數，就直接用實測值；查不到時，改用論文方法（Bouteloup & Mathieu 2019 的片段式 Kirkwood–Fröhlich 模型），取代現在誤差很大的描述值估算。表面張力換掉一個用錯條件的值。

**授權**：
- 使用者 2026-12-14 委託 Claude 審核資料。
- Phase 8A 的做法由 Claude 決定（使用者 2026-12-11 授權）。
- 本卡的決定直接寫進 DECISIONS.md 的 D77 補註，不必再問。

## 前置條件（先讀這些）

- `AGENTS.md`、`docs/DECISIONS.md`（D17 補註、D39 補註 2、D72、D77 與補註）、`docs/DATA.md`
- `docs/reports/P8-12-結果.md`
- `docs/references/bouteloup2019.pdf`（正文：式 1–7，t0 ＝ 1.7）與 `docs/references/bouteloup2019_suppl.pdf`（Table S2、S3、S4 的片段參數；表格是結構圖，要看圖謄錄）

## 要做的事

### 一、審核結果

1. **P8-12 新增的 49 筆小分子介電常數**：改為 `approved`，備註加「Claude 2026-12-14 審核（使用者委託）」。
   - 理由：兩份彙編資料互相核對，差 5% 以內才收。使用者接受次級來源，見 MoleForm 的資料來源規則。
2. **PGMEA 表面張力**（28.2 mN/m，20 °C，BASF）：保留並改為 `approved`。
   - 出處網址改成 BASF 技術資料表 `https://www.basf.com/global/documents/en/products-and-industries/alcohols-and-solvents/detergents/BASF_E-CPI_1028e_Methoxypropyl_Acetate.pdf`。
   - 備註加第二來源：Dow 電子級溶劑型錄 `https://corporate.dow.com/content/dam/corp/documents/science-sustainability/elecpure-electronics-brochure.pdf` 寫 28.9 mN/m（20 °C），兩者差 2.5%。
3. **PGME 表面張力**（27.7 mN/m，Dow）：**刪除這個值**。Dow 產品頁標明這是「1% actives, 25 °C」，也就是 1% 水溶液的值，不是純溶劑。
   - 改用 Claude 查到的純 PGME 值：**28.0 mN/m，25 °C**。
     - 出處：NCMS SOLV-DB，經 Cheméo 轉載 `https://www.chemeo.com/cid/62-289-3/2-Propanol-1-methoxy`（γ = 0.0280 N/m，298.15 K）。
     - 第二來源：Parchem 產品規格表 `https://www.parchem.com/api/get-pdf/1-methoxy-2-propanol-016236`，寫 20 °C 時 28 mN/m。
     - 兩者都是次級來源，沒有找到原始論文；備註寫明。
     - `review_status` 設 `approved`，備註加「Claude 2026-12-14 審核（使用者委託）」。

### 二、小分子介電常數：文獻值優先

4. 小分子成分的介電常數，使用順序改為：
   1. 溶劑資料表的實測值；
   2. 小分子介電常數實測表的值（P8-12 的 59 筆加上原有資料，`approved` 與 `pending` 都可用；pending 的在說明欄標「文獻值，待審」）；
   3. 都沒有時，用第四段的 Bouteloup 2019 方法；
   4. 分子含有該方法沒有的極性片段時，才用原本的描述值估算，並沿用 P8-12 的分段 ±。
   - 用 InChIKey 或正規化 SMILES 比對，不要用名稱比對。
   - 有溫度的取最接近 25 °C 的值；說明欄寫溫度與出處。
5. 結果頁說明欄寫明用的是「文獻值」還是「估算值」。文獻值不顯示 ±。
6. 混合介電常數照現有的誤差傳遞：文獻值成分的 ± 算 0。

### 三、檢驗組與查表要分開

7. 這 59 筆同時當查表來源與 P8-12 的檢驗組。報告要寫明：P8-12 的分段誤差只代表「查不到文獻值、只能估算」的分子，不是查得到的分子。分段誤差數字不重算。

### 四、Bouteloup 2019 方法（查不到實測值時用）

8. **謄錄參數**：把補充資料 Table S2（片段的 gµ²，單位 D²）、Table S3（A、B 參數）、Table S4（交互作用參數 Ti）謄錄成 `src/data/dielectric_fragments_bouteloup2019.csv`。
   - 每列標表號、補充資料頁碼；`review_status` 設 pending。
   - 每個片段寫 SMARTS：補充資料 Figure S1 有寫的照用，其餘依 D22 自己寫，附正例與反例。
   - 看不清的值留空列出，不要猜。
9. **實作**：照正文式 1–7（全域參數 t0 ＝ 1.7）。
   - 莫耳體積 Vm 與折射率 nD：用 MoleForm 已有的值，文獻值優先於估算值。說明欄寫明用了哪個來源。
   - 沒有極性片段的分子：依論文，εr ＝ nD²。
   - 多個極性片段：照式 5–7 加上片段間交互作用修正。
10. **檢驗（只跑一次，不調參數）**：
    - 用 P8-12 的 59 筆小分子實測值，算 Bouteloup 方法的平均絕對誤差，分段方式同 P8-12，並和舊方法並列。
    - 列出 Bouteloup 方法算不出（含未涵蓋片段）的分子。
    - 採用規則（事先定好）：Bouteloup 方法在「它算得出的分子」上的整體平均絕對誤差，比舊方法在同一批分子上的小，就採用；否則不採用，報告寫明數字。
    - 採用後，結果頁的 ± 用 Bouteloup 方法的分段檢驗值。
11. **INDEX.md**：在 `docs/references/INDEX.md` 補三列：
    - `bouteloup2019.pdf`、`bouteloup2019_suppl.pdf`：小分子介電常數用（P8-13）。補充資料的 Table S1 是 Excel 檔，沒有下載，不影響本方法。
    - `Rueben_2024_J_Chem_Eng_Data_permittivity_group_contribution.pdf`：讀過，暫不採用。原因：只處理分子中只有一個極性基團的情況；基團表沒有醯胺、硫、鹵素；密度要用另一套 PC-SAFT 方法算。

## 不可更動的檔案或規則

- 不得更動書的基團參數表、反應規則表、固化收縮規則（D71）、使用者的自由體積係數表與 k 表。
- 書本來算得出的值不能變。
- 不得重新加入 AGENTS.md 已取消的項目；只用公開代表結構（D75）。
- 不要讀取或修改 `moleform-handoff`。

## 完成標準（可檢查）

- [ ] 49 筆介電常數、PGMEA 表面張力為 `approved`；PGME 的 27.7 已刪除，換成 28.0 mN/m（25 °C，approved）。
- [ ] Bouteloup 方法的 59 筆檢驗結果、採用與否寫在報告裡；片段參數表已謄錄。
- [ ] 三個公開配方中，有實測值的小分子成分（溶劑、DGEBA 若有）的介電常數顯示「文獻值」；報告列出每個小分子成分用了哪一個來源。
- [ ] 型別檢查、pytest、TS 測試、建置通過；CI 三個 job 通過（golden 檔過期的話先重產）。
- [ ] 安裝檔重新打包。

## 完成後請做

1. 更新 `docs/DECISIONS.md`（D77 補註：第 4、10 點）、`docs/MODELS.md`。
2. 新增 `docs/reports/P8-13-結果.md`，要簡短。

## 需要先問使用者的情況

- 補充資料 Table S2–S4 整頁看不清，無法謄錄。
- 做法會讓書本來算得出的值改變。
- 與 DECISIONS.md 衝突，但本卡沒有涵蓋到。
