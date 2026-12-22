# 任務 P8-36：溶液黏度依結構與固含量計算

編號：P8-36
建立日期：2026-12-22
指派給：Claude Code

## 目標

PLAN 第 10l 項。結果頁只有「溶劑黏度」（純溶劑），使用者把它當成溶液黏度看，差了一個數量級以上。真正的溶液黏度要使用者自己填 Mark–Houwink 的 K、a 或濃溶液 K 才算得出，等於缺值。

本卡讓含樹脂的溶液在 25 °C 一律算得出黏度，只用結構、分子量、固含量與溶劑，不需要使用者提供材料常數。

**授權**：做法由 Claude 決定，判斷已全部寫在本卡。卡片沒寫到的選擇一律停下來問，不要自行決定。

## 前置條件（先讀這些）

- `engine/moleform_core/viscosity.py`、`fill_p8_10.py`（`resolve_ktheta`）、`hsp.py`、`solvents.py`
- `src/ui/engine/viscositySurfaceRequests.ts`、`src/ui/results/layout.ts`、`src/data/method_catalog.json`（D78 規則）
- `docs/DECISIONS.md` D73 與補註

## 要做的事

### 一、溶劑表補文獻值（`src/data/solvents.csv`，property ＝ viscosity，review_status 一律 pending）

只新增列，不改既有列（PGME 既有的 20 °C 1.81 保留，`pick` 會自動取較接近 25 °C 的新列）。`source_type` 用既有允許值中的 book；若檢查不接受，停下來問。

| solvent_id | 值（mPa·s） | 溫度 °C | 出處 |
|---|---|---|---|
| pgmea | 1.1 | 25 | Dow ELECPURE 型錄（DOWANOL PMA）https://corporate.dow.com/content/dam/corp/documents/science-sustainability/elecpure-electronics-brochure.pdf |
| pgme | 1.7 | 25 | 同上（DOWANOL PM） |
| cyclopentanone | 1.084 | 25 | J. Chem. Eng. Data，DOI 10.1021/je300085z；數值由 https://www.chemeo.com/cid/59-485-9/Cyclopentanone.pdf 轉引 |
| mibk | 0.58 | 20 | Burdick & Jackson 溶劑性質表 https://macro.lsu.edu/HowTo/solvents/viscosity.htm |
| ethyl_lactate | 2.78 | 25 | Merck 822100：運動黏度 2.7 cSt（25 °C）× 密度 1.03 g/cm³（20 °C），備註寫明是換算 https://www.merckmillipore.com/IL/en/product/mm/822100 |

2-heptanone 沒找到可引用的值，維持 Joback。

### 二、計算式（引擎新函式 `solution_viscosity`，放 `viscosity.py`）

對溶液中每個固體成分 i：

1. 濃度 cᵢ ＝ 成分質量 ÷ 溶液體積（g/cm³）；溶液體積 ＝ 全部成分 Σ(質量 ÷ 密度)。和現有 `solutionConcentration` 同一算法。
2. 本質黏度 [η]ᵢ（cm³/g）：
   - **聚合物**（重複單元含兩個 `*`，且有分子量）：
     - KΘ 用現有 `compute_theta` ＋ `_fill_theta` 的結果（書算不出時自動用描述值，共聚物依單元加成）。
     - M：Mw 優先，沒有才用 Mn（沿用 `polymerMolarMass`）。
     - a ＝ 0.7（固定值，2026-12-22 修訂：不用 Δδ，書式 9.43 不採用；程式的 HSP 平方和與書的 δ 不是同一套尺度，不能代入）。溶劑好壞只用溶解性提醒表示，不改 a。
     - Mcr ＝ (13 ÷ KΘ)²（式 9.45）。
     - [η] ＝ 下列兩者取大：KΘ·M^½；13 × 10^(13·(a − 0.5)³) × (M ÷ Mcr)^a（式 9.49、9.52）。
   - **非聚合物固體**（交聯劑、光起始劑等，以及沒有結構但有密度的固體）：[η] ＝ 2.5 ÷ 密度（Einstein 稀懸浮式）。
3. x ＝ Σ cᵢ·[η]ᵢ；φ ＝ Σ cᵢ ÷ ρᵢ。
4. **η ＝ ηs × { 1 ＋ x·(1 ＋ 0.3·x ÷ 4)⁴ × (1 − φ)^(−2.5) }**
   - ηs ＝ 25 °C 溶劑黏度（單一溶劑或 Grunberg–Nissan 混合值，P8-25 的結果）。
   - 0.3 是良溶劑的 Huggins 常數；4 次方讓 x 大時 η ∝ x⁵，對應書式 16.21 的濃度指數約 5.1 與式 16.32 的 φ⁵；(1 − φ)^(−2.5) 是濃懸浮液的擁擠修正（Brinkman–Roscoe 形式）。
5. 說明要加的提醒：φ ＞ 0.6 →「固含量很高，為外插值」；溶解性判定為不溶 →「此溶劑可能溶不了這個樹脂，數值僅供參考」；聚合物含碳酸酯 –O–CO–O– →「含碳酸酯的樹脂可能明顯高估」。
6. 缺值只有三種，原因要寫清楚：沒有溶劑（這一列不顯示）；某成分缺用量或密度；聚合物沒有任何分子量（寫「請在〔成分名〕填分子量」）。

### 三、誤差

7. 誤差是倍數，不是 ±：顯示「約 a – b mPa·s」，a ＝ η ÷ 2.5，b ＝ η × 2.5，兩位有效數字；主值也取兩位有效數字。狀態詞「估算值」。
8. 2.5 倍的依據寫進方法目錄：公開型錄 65 點中 64 點落在 2.5 倍內，平均差 1.35 倍，最大 3.0 倍（PMMA 58 點：Allresist AR-P 630–670；環氧樹脂 3 點：EPON 1001F／1002F／1004F，40 % MEK；苯氧樹脂 4 點：PKHA／HB／HJ／FE，20 % 環己酮）。**同時寫明**：式子的形式與 a ＝ 0.7 是看過這些數據後選定的，所以不是獨立檢驗；聚碳酸丙烯酯／丙酮 2 點（78 與 1,734 mPa·s）高估約 1.1 到 138 倍，未計入。
9. 把這 65 ＋ 2 點（後 2 點各列兩種 KΘ，共 69 列）存成 `src/data/solution_viscosity_literature.csv`（資料見附件 `docs/tasks/P8-36-附件/solution_viscosity_literature.csv`，直接複製，不改值），並寫 `engine/scripts/p8_36_solution_viscosity_check.py` 用引擎重算一次。附件已附各點使用的 KΘ、ηs，**重算用附件的輸入值**；附件的 `delta_diff` 欄保留但不使用，a 一律 0.7。

### 四、請求與結果頁

10. `viscosityRequest` 多送全部固體成分：結構、單元、分子量、質量、密度。不再只送一個聚合物。
11. 「溶液與塗佈」的「溶液黏度」改標「溶液黏度（25 °C）」，排在「溶劑黏度」**前面**，並作為這一類最顯眼的物性。
12. 「溶劑黏度（25 °C）」改標「純溶劑黏度（25 °C）」，避免誤會。
13. 使用者有填 Mark–Houwink K、a 時，該聚合物的 [η] 改用填的值（其餘照算）；有填濃溶液 K 時沿用現在的結果。兩者都維持選填。
14. 優化頁的黏度目標改讀配方層級的新溶液黏度（不再選對象聚合物；CTE 目標照舊），同步改 `goals.ts`、GoalSeek 說明字與 `p8_31Goals` 測試。濃溶液黏度留在配方物性（選填列）與成分明細。
15. 方法目錄新增 `viscosity.solution`，出處寫書的式號與頁碼：式 9.42、9.45、9.49、9.52（第 9 章）、式 16.21、16.32（第 16 章）。

## 不可更動的檔案或規則

- 不改書的基團表、`reaction_rules.csv`、使用者的自由體積與 k 表；不改溶劑表既有列。
- 除溶液黏度、純溶劑黏度兩列外，三個配方的其他結果必須不變。（溶劑表補值會讓用到 PGMEA、PGME、環戊酮、MIBK、乳酸乙酯的純溶劑黏度改變，這是預期的。）
- 只用公開代表結構（D75），不使用使用者的量測值（D02）。版面遵守共同完成標準，`npm run verify:layout` 80 種組合全過。
- 不要讀取或修改 `moleform-handoff`。不要用 PowerShell 的 Set-Content、Out-File、Add-Content 或重導向寫文字檔。

## 預期結果（單元測試，直接用這些數字當函式輸入；容許相對誤差 0.1 %）

| 測試 | 輸入 | 結果 |
|---|---|---|
| [η] 甲 | KΘ 0.0587、M 200,000 | [η] 44.181 |
| [η] 乙 | KΘ 0.1567、M 3,500 | [η] 10.289 |
| [η] 丙 | KΘ 0.0587、M 10,000 | [η] 5.870 |
| η 甲 | ηs 0.92；c 0.12、[η] 59.550、ρ 1.17 | x 7.1460，φ 0.10256，η 48.88 |
| η 乙 | ηs 0.40；c 0.37、[η] 9.2705、ρ 1.19 | x 3.4301，φ 0.31092，η 9.097 |
| η 丙（樹脂＋小分子） | ηs 0.40；c 0.25、[η] 9.2705、ρ 1.19 ＋ c 0.12、[η] 2.0833、ρ 1.20 | x 2.5676，φ 0.31008，η 5.655 |

- 引擎的 KΘ：PMMA `*CC(*)(C)C(=O)OC` 0.05867；苯氧 `*Oc1ccc(C(C)(C)c2ccc(OCC(O)C*)cc2)cc1` 0.15666。
- 附件重算：65 點平均差 1.35 倍、2.5 倍內 64 點、最大 3.03 倍。
- PGMEA 的純溶劑黏度顯示 1.1 mPa·s（原 0.86）。
- 任一項不同就停下來回報，不要調公式去湊。

## 完成標準（可檢查）

- [ ] 上表六個測試、KΘ、附件重算、PGMEA 都符合。
- [ ] 三個配方都顯示溶液黏度與範圍；報告列出三者的主值、範圍、x、φ、[η]、ηs。
- [ ] 沒填 K、a 也算得出；拿掉分子量時顯示指定的缺值原因。
- [ ] 版面檢查、型別檢查、pytest、TS 測試、建置、CI 通過；安裝檔重新打包。
- [ ] 截圖：配方①的「溶液與塗佈」與點開的說明，放 `C:\Users\t22016\Desktop\程式\MoleForm\P8-36-畫面截圖\`。

## 完成後請做

1. 更新 `docs/DECISIONS.md`（D73 補註）、`docs/MODELS.md`、`docs/DATA.md`、`docs/PLAN.md` 第 10l 列。
2. 新增 `docs/reports/P8-36-結果.md`，要簡短；最後寫出安裝檔完整路徑。

## 需要先問使用者的情況

- 書的公式和本卡寫的不同；預期結果對不上；卡片沒寫到、需要選擇的地方。
