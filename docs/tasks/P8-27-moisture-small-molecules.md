# 任務 P8-27：成分明細顯示小分子吸濕量，吸濕單位統一

編號：P8-27
建立日期：2026-12-17
指派給：Claude Code

## 目標

P8-26 之後，配方吸濕量已經用 Table 18.14 算小分子固體成分（例如 DGEBA 0.456 g 水／100 g），但成分明細的吸濕列對小分子仍顯示「不適用：只針對聚合物重複單元」。同一個 DGEBA，配方列的說明有值、成分列卻寫不適用，使用者會覺得矛盾。

1. **成分明細的吸濕列也算小分子。** 算法和 P8-26 配方加權用的完全相同（`compute_moisture`，以分子為單位），只是把值顯示在成分列。
2. **吸濕單位統一為「g 水／100 g」。** 目前成分列寫「g 水／100 g 聚合物」，配方列寫「g 水／100 g」；小分子不是聚合物，統一用後者。
3. **全部基團都未涵蓋的成分，成分列也顯示缺值。** P8-26 第 3 點已規定這種成分在配方值裡算不出，共聚物單元也是如此；但單一成分（均聚物或小分子）的 `/moisture` 仍回傳 `status: ok`、值 0。成分列改成缺值，原因「所有基團都不在 Table 18.14，算不出」，和配方列一致。

**授權**：本卡所有判斷已定好，照卡片執行；卡片沒寫到的選擇，停下來問，不要自行決定。

## 前置條件（先讀這些）

- `engine/moleform_core/moisture.py`（`compute_moisture` 的 `noGroups`、`WATER_UNIT`）、`engine/moleform_engine.py` 的 `/moisture` 路由
- `src/ui/engine/propertyRequests.ts`（`thermalRequests`：目前小分子 `return []`）
- `src/ui/engine/propertyRows.ts`（`p6bRows`：小分子的 `na('moisture', …)`；聚合物的 `rowFrom('moisture', …)`）
- `src/ui/results/propertyCatalog.ts` 第 186 行附近的吸濕列
- `docs/reports/P8-26-結果.md`、DECISIONS D77 的 P8-26 補註

## 要做的事

### 一、小分子的吸濕列

1. `thermalRequests`：小分子也送 `/moisture`（`{ smiles, rh }`）；Tm、Td、模數維持現狀，不送。
2. `p6bRows`：小分子的吸濕列改用和聚合物相同的 `rowFrom` 顯示，拿掉 `na('moisture', …)`。Tm、Td、模數的「不適用」列不動。
3. 小分子列的名稱不寫「非晶區」：名稱為「吸濕量（25 °C，RH X）」。聚合物列維持「吸濕量（25 °C，RH X，非晶區）」。
4. 確認 `/moisture` 路由對不含 `*` 的 SMILES 不會拒絕。`compute_moisture` 本身已支援，`polymer` 欄位會是 false。

### 二、單位統一

5. 成分列的單位改為「g 水／100 g」：包括 `propertyRows.ts` 的兩處，以及 `moisture.py` 的 `WATER_UNIT`。如果引擎有其他地方輸出「g 水／100 g 聚合物」，也一併改掉。
6. 方法目錄 `moisture.*` 的說明裡，公式本身可以保留「g 水／100 g 聚合物」的書中寫法（這是引用 van Krevelen 的公式），但要補一句「小分子以分子為單位，單位為 g 水／100 g」。

### 三、全部未涵蓋 → 缺值

7. `compute_moisture`（單一成分）遇到 `noGroups` 為真時，回傳 `status: "missing"`，`missingValues` 寫「所有基團都不在 Table 18.14，算不出」，`uncovered` 照列。
8. 處理完第 7 點後，`compute_moisture_units` 與 `compute_moisture_mixture` 原本另外判斷 `noGroups` 的分支會變成多餘。請一併整理掉，但輸出的原因文字不能變。
9. 這項改動會讓「全部基團都未涵蓋的單一均聚物」從 0 變成缺值。這是本卡刻意做的改動，不違反 P8-26 的「書算得出的均聚物值不變」：值 0 不是書算出來的，而是沒有資料。其他均聚物的值一律不能變。

## 預期結果（先寫給你核對）

- 配方①成分明細：DGEBA 的吸濕列顯示 0.456 g 水／100 g（RH 0.7），和 P8-26 配方列說明裡的值相同。
- 苯酚酚醛仍為 12.77（12.8）；配方① 5.38、配方② 8.99、配方③ 0.832 都不變。
- MEK（Liquid）沒有吸濕列，維持現狀。
- 全部未涵蓋的測試例（例如 `*C(F)(F)C(F)(F)*`）：成分列缺值，原因如第 7 點。

## 不可更動的檔案或規則

- 不改 `water_groups.csv` 的值與 SMARTS。
- 除第 9 點的情況之外，所有現有吸濕值不能變（成分與配方都一樣）。
- Liquid 區成分不算吸濕。
- 版面遵守 PLAN「共同完成標準」與方法目錄規則（D78）；跑 `npm run verify:layout`，80 種組合全部通過。只用公開代表結構（D75），不用使用者的實測值（D02）。
- 不要讀取或修改 `moleform-handoff`。

## 完成標準（可檢查）

- [ ] 小分子成分列顯示吸濕值。測試：DGEBA 在 RH 0.7 的成分值 ＝ P8-26 配方說明裡的值。
- [ ] 吸濕列單位全部是「g 水／100 g」。測試：介面與引擎輸出搜尋「100 g 聚合物」，只剩方法目錄裡引用書中公式的地方。
- [ ] 全部未涵蓋的單一成分回傳缺值。測試：`*C(F)(F)C(F)(F)*` 是 missing；其他現有吸濕的 golden 值不變。
- [ ] 型別檢查、pytest、TS 測試、建置、版面檢查都通過；CI 三個 job 通過；安裝檔重新打包。
- [ ] 截圖：配方①成分明細展開，要看得到 DGEBA 與酚醛的吸濕列。放在 `C:\Users\t22016\Desktop\程式\MoleForm\P8-27-畫面截圖\`。

## 完成後請做

1. `docs/DECISIONS.md` 的 D77 補註（小分子成分列顯示吸濕、單位統一、全部未涵蓋 → 缺值）、`docs/MODELS.md`、`docs/PLAN.md`。
2. 新增 `docs/reports/P8-27-結果.md`，要簡短；報告裡寫出 pytest 實際的總筆數（重數，不要估），最後寫出安裝檔位置。
3. **P8-26 的補正**：重數 P8-26 當時那次整套 pytest 的總筆數。如果和 `P8-26-結果.md` 寫的 9801 不同，就改正該報告。

## 需要先問使用者的情況

- 小分子的吸濕值和 P8-26 配方說明裡的成分值對不上。
- 除第 9 點的情況之外，有任何現有吸濕值改變。
- 卡片沒寫到、需要做選擇的地方。
