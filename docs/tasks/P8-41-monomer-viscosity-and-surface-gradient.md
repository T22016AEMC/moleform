# 任務 P8-41：液態單體的溶液黏度；表面張力梯度

編號：P8-41
建立日期：2026-12-23
指派給：Claude Code
前置：P8-40 已提交、CI 通過

## 目標

使用者 2026-12-23 提出：

1. 二環戊烯基丙烯酸酯（DCPA）40 wt% 溶在 PGMEA，溶液黏度算不出。原因：單體放 Liquid 區時沒有「固體成分」，回缺值；放 Solid 區時被當成懸浮顆粒（Einstein），算得 5.4 mPa·s，偏高。液態單體應該當「液體混合」算，而且放哪一區結果都一樣。
2. 新增表面張力梯度。

**授權**：做法由 Claude 決定，判斷已全部寫在本卡。卡片沒寫到的選擇一律停下來問。

## 前置條件（先讀這些）

- `engine/moleform_core/viscosity.py`（`solvent_viscosity`、`mixture_viscosity`、`solution_viscosity`）、`parachor.py`、`interfacial.py`（`_solid_gamma_gg`）、`component_density.py`、`property_methods.small_literature`
- `src/ui/engine/viscositySurfaceRequests.ts`、`ViscositySurfaceBlocks.tsx`、`src/ui/results/layout.ts`、`selection.ts`、`src/data/method_catalog.json`
- `docs/reports/P8-36-結果.md`

## 要做的事

### 一、單體文獻表

1. 附件 `docs/tasks/P8-41-附件/monomer_literature.csv` 複製到 `src/data/`（51 列，不改值，全部 pending）。以不含立體的 canonical SMILES 對應結構。
2. 黏度、密度、表面張力：查到就用，狀態「文獻值」。順序：使用者填的值 ＞ 溶劑資料表 ＞ 這張表 ＞ 估算。（密度現行順序是文獻先於使用者填的值，**不改**密度的順序，只把這張表加進文獻來源。）

### 二、單體本身的黏度（25 °C）

3. 表裡沒有、且結構含丙烯酸酯或甲基丙烯酸酯（SMARTS `[CH2]=[C;$([CH1]),$(C[CH3])]C(=O)O`）的小分子，用校準式，取代 Joback：
   ln η ＝ −2.2754 ＋ 1.0803·環數 ＋ 0.9551·芳香環數 ＋ 1.5110·酯基數 ＋ 1.0878·（氫鍵給體數 × M ÷ 100）＋ 3.2332·（可旋轉鍵數 ÷ 重原子數）
   - RDKit：`CalcNumRings`、`CalcNumAromaticRings`、SMARTS `C(=O)O[#6]` 的匹配數、`CalcNumHBD`、`CalcNumRotatableBonds`、`GetNumHeavyAtoms`；M 用 `Descriptors.MolWt`。
   - 誤差是倍數：× ÷ 2.5。依據：37 個型錄單體，留一驗證平均差 1.55 倍、90 % 在 2.5 倍內、最大 4.0 倍。係數存成資料或常數，附來源。
4. 其他小分子維持現在的方法。

### 三、溶液黏度改成兩步

5. **液體混合物** ＝ Liquid 區全部有結構的成分，加上 Solid 區中下列小分子：含（甲基）丙烯酸酯者、單體文獻表有黏度者、使用者填了 Andrade 參數者。
   - 各成分黏度依第 2、3 點與現有順序取得。
   - 混合黏度 η液 ＝ 現有的 Grunberg–Nissan（莫耳分率、Gij ＝ 0）。
6. **其餘固體**（聚合物、其他小分子固體、沒有結構的填料）照 P8-36 的式子，ηs 改用 η液。c 與 φ 的溶液體積仍是全部成分；x 與 φ 只算「其餘固體」。
7. 沒有「其餘固體」時，溶液黏度 ＝ η液，不再回缺值。Liquid 區只有溶劑、Solid 區沒有成分時，不顯示溶液黏度（只有純溶劑黏度）。
8. 「純溶劑黏度」只算 Liquid 區中不含（甲基）丙烯酸酯的成分。
9. 範圍（倍數 F）：ln F ＝ √[ Σ(xi·ln fi)² ＋ (ln 1.1)² ＋（有「其餘固體」時）(ln 2.5)² ]
   - xi 為莫耳分率。fi：使用者填的值與溶劑表文獻值 1.0；單體文獻表 1.3；Joback 1.2；校準式 2.5。
   - 顯示「約 η÷F – η×F」。
10. 點開的說明列出各成分的莫耳分率、黏度與來源。混合公式的依據寫進方法目錄：對 PGMEA ＋ 甲基丙烯酸苄酯、PGMEA ＋ 甲基丙烯酸羥乙酯共 18 個實測點（NIST，25 °C），平均差 7 %、最大 10 %。

### 四、表面張力梯度（新增，放「溶液與塗佈」）

11. 各液體成分的 γ（25 °C）：溶劑資料表或單體表的文獻值；沒有時用 Parachor 三組的平均。文獻溫度不是 25 °C 時用第 12 點的係數換算。聚合物用現有的 γSV。
12. 各成分的溫度係數（mN/m·K）：
    - 不含 OH：dγ/dT ＝ −(11/9)·γ ÷ (Tc − 298.15)，Tc 用現有 `joback_critical_temperature`。
    - 含 OH：−0.083（異丙醇、甲醇、乙二醇乙醚三個實測值的平均）。
    - Tc 算不出、或是聚合物：−0.11；聚合物若書 Table 8.7 有 −dγ/dT 就用書值。
    - 誤差 ± 20 %。依據：丁酮、異丙苯、癸烷實測對照差 6–9 %（surface-tension.de）；二氯乙烷差 36 %。
13. 混合液：
    - γ混 ＝ (Σ φi·γi^¼)⁴，φi 為體積分率（Macleod–Sugden 理想混合）。
    - dγ/dT混 ＝ Σ φi·(dγi/dT)。
14. 溶劑揮發的影響：保持非溶劑成分互相比例不變，減少溶劑，算 γ混 在「現在的配方」、非溶劑 60、80、100 wt%（只列大於現在的）的值。溶劑 ＝ Liquid 區中不含（甲基）丙烯酸酯的成分。
    - 濃度梯度 ＝ 非溶劑增加 1 wt% 時 γ混 的變化（用現在的 wt% ＋ 1 算差）。
15. 結果頁兩列：
    - 「表面張力溫度梯度（dγ/dT）」：例如「−0.105 ± 0.021 mN/m·K」。
    - 「表面張力濃度梯度」：例如「＋0.08 mN/m（非溶劑每增加 1 wt%）」，下方一行：「溶劑揮發後 31 → 36 mN/m」。
16. 判斷文字，D ＝ γ混(100 %) − γ混(現在)：
    - D ≥ 4：「乾得快的地方表面張力變高，會把周圍液體拉過去，邊緣容易變厚」。
    - D ≤ −4：「乾得快的地方表面張力變低，液體會往周圍流，邊緣容易變薄」。
    - |D| ＜ 4：「差異在誤差內，方向無法判斷」。
    - 一律附：「有加界面活性劑（流平劑）時，表面張力由它主導，這裡沒有計入」。
17. 「要算哪些」加「表面張力梯度」一項；方法目錄加 `surface.gradient_temperature`、`surface.gradient_concentration`、`viscosity.monomer_fit`。

## 預期結果

結構：DCPA `C=CC(=O)OC1CC2CC1C1C=CCC21`；PGMEA `COCC(C)OC(C)=O`；HDDA `C=CC(=O)OCCCCCCOC(=O)C=C`。

**單元測試**（直接用列出的數字當函式輸入，容許 0.5 %）

| 測試 | 輸入 | 結果 |
|---|---|---|
| 甲 | DCPA 40 g（M 204.269、13 mPa·s）＋ PGMEA 60 g（M 132.159、1.1） | 2.315 mPa·s，範圍 2.05 – 2.62 |
| 乙 | DCPA 20 g ＋ HDDA 20 g（M 226.27、6.5）＋ PGMEA 60 g | 2.051 mPa·s |
| 丙 | PMMA 20 g（KΘ 0.0587、M 20,000、ρ 1.17）＋ DCPA 20 g（ρ 1.07）＋ PGMEA 60 g（ρ 0.967） | η液 1.705，[η] 8.815，溶液 9.95 mPa·s |
| 丁 | 校準式：HDDA、TMPTA `C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C`、DCPA | 13.0、44.6、18.3 mPa·s |
| 戊 | γ混：DCPA（γ 35.9、ρ 1.07）40 wt% ＋ PGMEA（γ 27.63、ρ 0.967） | 30.55；60、80、100 wt% 為 32.19、33.97、35.90；濃度梯度 ＋0.079 |
| 己 | dγ/dT：DCPA（Tc 780.9 K）、PGMEA（Tc 594.8 K）、混合 | −0.0909、−0.1138、−0.1052 |

**端到端**

- DCPA 40 wt% ＋ PGMEA 60 wt%：單體放 Solid 區或 Liquid 區，溶液黏度都是約 2.3 mPa·s（約 2.0 – 2.6），表面張力梯度也相同，判斷為「邊緣容易變厚」。引擎的 γ、ρ、Tc 與單元測試的輸入不同時，γ 容許差 1 mN/m。
- 三個公開配方的溶液黏度不變（①14、②1800、③48）；配方①的 DGEBA 不含丙烯酸酯，照舊算。三個配方都有表面張力梯度。
- 任一項不同就停下來回報，不要調數值。

## 不可更動的檔案或規則

- 不改書的基團表、`reaction_rules.csv`、使用者的自由體積與 k 表、溶劑表既有列；描述值模型的係數不重新校準。
- 因單體表的密度而改變的其他物性是預期的，報告列出即可；三個公開配方沒有這些單體，不應改變。
- 只用公開結構與公開數據（D75、D02）。DCPA 是市售單體，可以當測試。
- 不要讀取或修改 `moleform-handoff`。不要用 PowerShell 的 Set-Content、Out-File、Add-Content 或重導向寫文字檔。

## 完成標準（可檢查）

- [ ] 六個單元測試與端到端符合。
- [ ] `npm run verify:layout` 80 種組合、型別檢查、pytest、TS 測試、建置、CI 通過；安裝檔重新打包，並實際安裝開啟一次。
- [ ] 截圖：DCPA ＋ PGMEA 的「溶液與塗佈」，放 `C:\Users\t22016\Desktop\程式\MoleForm\P8-41-畫面截圖\`。

## 完成後請做

1. 更新 `docs/DECISIONS.md`、`docs/MODELS.md`、`docs/DATA.md`、方法目錄、`docs/PLAN.md` 第 10q 列。
2. 新增 `docs/reports/P8-41-結果.md`，要簡短；最後寫出安裝檔完整路徑。

## 需要先問使用者的情況

- 預期結果對不上；卡片沒寫到、需要選擇的地方。
