# P9-1：發布 1.0.0（匯出、使用說明、精簡說明、版號、授權）

- 提出：Claude 2026-12-29，使用者同意。
- 前提：P8-53 完成（3537661）。
- **不改任何計算**：引擎的公式、係數、資料檔、黃金檔都不動。
- 不新增任何 npm 或 Python 套件。

## 一、最先做：留下舊版的測試資料

`desktop/release/win-unpacked` 還是 0.0.0 時先做，重新打包後就做不到了。

1. 設 `MOLEFORM_USER_DATA` 為一個新的暫存資料夾，啟動目前的 `win-unpacked/MoleForm.exe`。
2. 匯入配方①②③（`scripts/verification/layout-check.mjs` 內的公開配方），在資料庫存一筆 DGEBA，字體改 90 %，正常關閉。
3. 留著這個資料夾給第八節用。

**不可改的識別**（改了會讓使用者看不到舊資料）：`desktop/package.json` 的 `name`、`build.appId`、`build.productName`；`protocol.cjs` 的 `SCHEME`、`HOST`、`BASE`；三個儲存名稱 `moleform-formulations`、`moleform-library`、`moleform.ui.zoom`。加一個測試把這些值固定住。

## 二、匯出 PDF 與 CSV

### 按鈕
結果頁狀態列右側放「匯出 PDF」「匯出 CSV」。只有分析完成而且配方沒有改過時可以按；其他時候停用，滑鼠移上去說明「分析完成後才能匯出」或「配方改過，請重新分析再匯出」。

檔名：`MoleForm_配方名稱_YYYYMMDD-HHmm`。配方名稱的 `\ / : * ? " < > |` 與控制字元換成 `_`，去掉結尾的點與空白，最多 60 字；沒有名稱時用「未命名配方」。

### 共用資料
新檔 `src/ui/results/report.ts`（純函式）：輸入這次分析的快照與結果頁已發布的列，輸出報告資料。一定要用結果頁同一組函式：`withCuredDensity`、`formulaModel`、`labelTdBeforeCure`、`detailTables`、`cellText`、`methodOf`。**報告上的數字文字必須和畫面逐字相同**，不另外取位數。

報告內容依序是：
1. 標題「MoleForm 配方報告」、配方名稱、分析時間（年月日時分）、程式版本。
2. 統一備註（`UNIFIED_NOTE`）。
3. 配方組成：區（固體／溶劑）、名稱、結構圖、SMILES、用量與單位、wt%（同一區內）、使用者填的分子量（有填才寫，註明 Mw 或 Mn）。共聚物列出各單元與比例。
4. 分析條件：硬化溫度（沒填寫「未設定」）、硬化時間、反應完成度、使用環境濕度、分解溫度定義。
5. 配方物性：照結果頁的小段與順序（含「反應細節」），欄位是物性、數值、方法名稱；`subText` 放在數值下方。段落最後一行「目前算不出：甲、乙」，沒有就不寫。
6. 成分明細：四組全部列出；空表不列；成分超過 5 個時每 5 個一張表。

報告不放點開的說明、不放圖、不放優化頁。

### PDF
- 按下時把報告以 `createPortal` 掛到 `document.body` 的 `.print-report`，螢幕上不顯示。等結構圖都畫完（最多 10 秒，逾時的圖寫「無法繪圖」）再輸出，完成後移除。
- 列印樣式：`@media print` 隱藏 React 根節點、只顯示 `.print-report`；`html { zoom: 1 !important }`；A4 直式；白底；內文 10 pt 以上；表頭跨頁重複（`thead`）；列與結構圖不跨頁切開；SMILES 可斷行。顏色用 `theme.css` 變數。
- `preload.cjs` 另外暴露 `window.moleformReport = { savePdf(fileName) }`，`window.moleformEngine` 不變。
- 主程式 `ipcMain.handle('moleform-report:save-pdf')`：
  - 先過 `isTrustedSender`；檔名必須是字串，主程式端再清理一次、只取檔名部分。
  - `dialog.showSaveDialog`（篩選 PDF）→ `event.sender.printToPDF`：A4、`printBackground`、頁尾「第 X／Y 頁」、頁首空白、邊界上 0.5、下 0.6、左右 0.5 英吋 → 寫檔。
  - 回傳 `{ status: 'saved' | 'canceled' | 'failed', fileName?, message? }`，不把完整路徑傳回網頁。
  - 檔案被占用（EBUSY、EPERM）時，訊息是「檔案正在被其他程式使用，請關閉後再試」。
  - 同一時間只處理一個。
- 沒有 `window.moleformReport` 時（瀏覽器開發環境）改呼叫 `window.print()`。
- 完成後在狀態列寫「已匯出 檔名」；取消不顯示訊息；失敗顯示原因。

### CSV
- 用既有的 `downloadText`，開頭加 BOM（U+FEFF），換行 CRLF，Excel 點兩下開啟不亂碼。
- 欄位：`區段,物性,成分,顯示,數值,誤差,單位,狀態,方法`。
- 「顯示」是畫面文字。「數值」「誤差」「單位」取 `formatValue` 轉換後的值；不是單一數字時（範圍、文字、倍數誤差）「數值」「誤差」留空。
- 前面幾列是報告資訊、分析條件與配方組成（含 SMILES），後面是配方物性、成分明細。
- 一般 CSV 跳脫（逗號、引號、換行）。配方名稱、成分名稱、SMILES 若以 `=`、`+`、`-`、`@`、Tab 開頭，前面加半形單引號，避免 Excel 當成公式。計算結果不加。

## 三、使用說明

- 上方導覽右側加「使用說明」，放在「計算方法」後面；新檔 `src/ui/help/HelpPage.tsx`。
- 內容照附錄 A 的文字，不要增刪改寫。小標題用 `h2`、`h3`，步驟用編號清單，全部展開，不收合。
- 配方兩區都沒有成分時，配方頁最上方顯示一行：「第一次使用？可以先載入示範配方，或看使用說明。」加兩個按鈕「載入示範配方」「使用說明」。只要有任何一個成分就不顯示，所以不會蓋掉使用者的內容。
- 示範配方＝配方①：DGEBA 60 g、苯酚酚醛（Mn 700）40 g、MEK 50 g，硬化溫度 150 °C、硬化時間 3600 秒。走既有的 `loadFormulation`，id 為 `null`（不寫進「我的配方」）。名稱「示範：環氧酚醛」。
- 頁面最下方「關於 MoleForm」：版本、建置時間、提交編號、RDKit 版本；「第三方授權」按了才載入 `THIRD-PARTY-NOTICES.txt` 並顯示在可捲動的區塊，載入失敗時寫「找不到授權檔」；另寫一行「計算引擎的授權全文在安裝資料夾的 resources\engine\THIRD-PARTY-LICENSES-ENGINE.txt」。

## 四、精簡點開的說明

1. `ResultItem` 加選填欄位 `brief?: string[]`（要直接顯示的重點）與 `pmBasis?: string`（這個數值的 ± 依據）。
2. `ExplainPanel`：
   - 有 `brief`：直接顯示 `brief`，其餘說明收進「計算過程」（`details`，預設收合）。
   - 沒有 `brief`：說明 4 行以內全部顯示；超過 4 行時顯示前 3 行，其餘收進「計算過程」。
   - 缺值時全部直接顯示，不收合。
   - 「預估誤差」：有 `pm` 而且有 `pmBasis` 時寫「± 15 °C（依 10 個公開環氧網路檢驗）」這種格式；否則照舊用目錄的文字。
3. 完全固化 Tg（`CureCard.tsx`）：
   - `pmBasis` 取 `tgInf.uncertainty.basis`（有給時）。
   - `brief` 三行（數字用 `sig`，沒有的那行省略）：
     - 有 `segments`：「環氧與硬化劑接成的鏈段 Tg 為 131 °C，交聯後再提高 42–56 °C」；沒有 `segments`：「交聯前的基準 Tg 為 X °C，交聯後再提高 A–B °C」
     - 「轉化率 50 %、80 %、90 % 時的 Tg 約 52–56、116–124、142–153 °C」
     - 「要完全固化，硬化溫度需達 173–187 °C」
   - 「計算過程」只留：下限、上限兩行；`networkBaseLines`；λ 的數值；M_crl 的數值。每行只寫數值與出處，不帶 `notes.*`。
   - 從結果頁刪掉：`notes.tgInf`、`notes.kUnit`、`notes.mCrl`、`notes.lambda`、`notes.fullCure`、DiBenedetto 對照值、固化前 Tg 的算法說明。完全固化 Tg 缺值時也不列 DiBenedetto。引擎回覆的欄位不動。
   - `method_catalog.json` 的 `cure.tg_full`：limit 補「兩個 K_crl 算出的範圍不是誤差範圍；書中環氧以二胺或酸酐硬化時 ΔTg 約 80 K」；scope 補「書式 6.14（DiBenedetto）需要網路的主鏈原子數，書沒有說明環氧、酚環怎麼算，因此不提供對照值」。刪掉的其他內容目錄已經有，不重複加。
4. 其他結果不另寫 `brief`，用第 2 點的規則。

## 五、小修正

1. 固化曲線圖（`CureCurve`）的縱軸改用 `niceTicks`。`niceTicks` 移到 `src/ui/results/ticks.ts`，兩張圖共用。上下限不變，溫度可以是負的。
2. `plainText`：「Solid 區」「Liquid 區」連同前後空白一起換成「固體區」「溶劑區」，不留空格。
3. 欄位說明的「預設 留空＝…」改成「留空＝…」；預設是數值的照舊寫「預設 100」。

## 六、版號 1.0.0

- 根目錄與 `desktop` 的 `package.json`、`package-lock.json` 都改 `1.0.0`。`package-lock.json` 只改本專案的版號，不升級任何套件。
- `vite.config.ts` 加 `__APP_VERSION__`，讀根目錄 `package.json`。
- 頁首的「建置 時間 · 提交」改成「版本 1.0.0」，建置時間與提交移到「關於 MoleForm」。用到頁首文字的腳本一併改。
- 加測試：兩個 `package.json` 版號相同。
- 安裝檔為 `MoleForm-Setup-1.0.0.exe`。`desktop/release` 內的舊檔不要刪。

## 七、授權

- `scripts/third-party-notices.mjs` 的 `roots` 補上 `@rdkit/rdkit`、`react`、`react-dom`（目前漏列）。建置後檢查補上這三個名稱與 `LAMALAB`。
- Claude 已查過：`@rdkit/rdkit` 2026.9.1 套件內沒有授權檔（`package.json` 寫 BSD-3-Clause）。做法：把 `desktop/engine-runtime` 內 Python RDKit 2026.9.1 自帶的 `rdkit/license.txt` 原樣複製成 `scripts/licenses/rdkit-license.txt` 並提交（同一個專案、同一版本），聲明檔用這份全文並寫明取自哪裡。不要用同處的 `LICENSE.md`，那是另一位作者的 MIT 授權。建置後檢查加 `Rational Discovery LLC`。
- 確認 `win-unpacked` 內有：Electron 與 Chromium 的授權檔、`resources/app-dist/THIRD-PARTY-NOTICES.txt`、Ketcher 的聲明檔、`resources/engine/THIRD-PARTY-LICENSES-ENGINE.txt`、xtb 的 `share/licenses/`。報告列出實際路徑。
- Claude 已查過引擎授權檔（0.0.0 版）：Python 套件沒有單獨以 GPL 或 AGPL 授權的。檔內出現的 GPL 全文來自 numpy、scipy 附的 GCC 執行階段程式庫（有 GCC 例外條款）與 Pillow 附的 FreeType（可選 FTL 或 GPL，採 FTL），以及獨立執行的 xtb。只要確認 1.0.0 的套件清單與版本和 0.0.0 相同；不同就停下來回報。

## 八、測試

自動測試（vitest）：
- `report.ts`：用配方①②③與 DGEBA 100＋DDS 36.5 的假資料，報告每一格文字等於 `cellText`；固化後密度正確；6 個成分會分成兩張表。
- CSV：BOM、CRLF、跳脫、公式字元、中文、範圍值的「數值」欄留空。
- 檔名清理：`A/B:C*?.` → `A_B_C__`；空白 → `未命名配方`；超長截斷。
- 主程式的檔名清理與狀態回傳（抽成純函式測試）；不受信任的來源被拒絕。
- `brief` 與收合規則、`pmBasis` 文字、`plainText` 不留空格、`niceTicks` 含負值。
- 示範配方按鈕只在兩區都空的時候出現。
- 第一節的識別值、兩個版號相同。

實際執行（全部用公開配方；只關閉自己啟動的程序）：
1. `verify:layout` 補上「使用說明」頁，80 種組合照舊，不得溢出。`--scan-text` 補掃「使用說明」頁，並把「計算過程」展開後再掃。
2. 用 `layout-main.cjs` 在測試程序內改寫 `dialog.showSaveDialog` 指定存檔路徑，對四個公開配方各輸出一份 PDF 與 CSV。檢查：
   - PDF 為 A4、可選取中文文字、頁碼正確、結構圖有出來、沒有被切斷的列。
   - 介面大小在 80 % 與 150 % 時，PDF 內容與頁數相同。
   - CSV 用 Python `csv` 以 `utf-8-sig` 讀回，列數與欄數正確。
   - 抽查 10 個數字，和結果頁相同。
3. 存檔時按取消、目標檔被占用，各試一次，程式不會卡住，之後還能再匯出。
4. **資料保留**：重新打包後，用第一節的暫存資料夾啟動新的 `win-unpacked`。三個配方、那筆 DGEBA、90 % 字體都要還在，而且配方①能載入並分析。
5. 清單 A～D 不用整份重跑。只確認四個公開配方的結果頁數字與 3537661 相同；有任何不同就停下來回報。

## 九、文件

- `docs/DECISIONS.md` 補 D92（使用者 2026-12-29 同意）：匯出格式為 PDF 與 CSV，不做 Excel 專用格式；說明超過 4 行收進「計算過程」；1.0.0 起修正錯誤加第三碼、加功能加第二碼。
- `docs/PLAN.md`：9.1、9.2、9.3、9.4 與排程表第 23 列改完成。9.1 註明 MOL、SDF 已在 2.4 完成，圖片匯出不做；9.2 由「計算方法」頁完成。
- `docs/DESIGN.md` 補列印樣式與說明頁。
- `docs/verification/P8-使用者驗證清單.md` 的版本改 1.0.0，並在 E 前面加附錄 B 的三項。

## 十、不做

- 不執行安裝檔、不處理 `/S` 靜默安裝、不做程式簽章。
- 不加自動更新、不連外網。
- 不做強力計算；不補 DETA、TETA、酸酐（PLAN 10zf）。

## 十一、完成條件

- [ ] pytest、vitest、typecheck、`verify:layout`、`--scan-text` 全過，黃金檔與資料檔（`method_catalog.json` 除外）零變更
- [ ] 先提交程式碼，再 `npm run build`、`npm run dist --prefix desktop`；安裝檔由最後一次改到程式碼的提交打包，報告寫出提交編號、打包時間、檔案大小、SHA-256
- [ ] 截圖與四份 PDF、CSV 放 `Desktop\程式\MoleForm\P9-1-畫面截圖\`：使用說明頁、空白配方頁、DGEBA＋DDS 結果頁（點開完全固化 Tg，收合與展開各一張）
- [ ] 推送，CI 通過；報告 `docs/reports/P9-1-結果.md`
- [ ] MoleForm 正在執行時，請使用者自己關閉

---

## 附錄 A：使用說明全文

### 這個程式做什麼

輸入化學結構和配方用量，MoleForm 會估算配方的物性和交聯結果，例如 Tg、黏度、溶解性、起始溫度、固化後密度。它是做實驗之前的參考工具，主要用來比較「哪一個比較高、哪一個比較低」，不能取代實測。

所有計算都在這台電腦上完成，不會連上網路，也不會把資料傳出去。

### 五分鐘上手

1. 到「配方」頁。兩區都沒有成分時，按「載入示範配方」。
2. 看一下內容：Solid（固體區）是環氧樹脂 DGEBA 60 g 和苯酚酚醛 40 g，Liquid（溶劑區）是 MEK 50 g，硬化條件是 150 °C、3600 秒。
3. 按左下角的「分析」，等「結果」頁顯示「分析完成」。
4. 看「配方物性」。溶液黏度約 13 mPa·s；交聯起始溫度約 175 ± 30 °C，所以 150 °C 會顯示「接近起始溫度，請確認」。
5. 點任何一個數字，可以看它怎麼算出來、誤差多大。
6. 回「配方」頁，把硬化溫度改成 220 °C 再分析一次，判定會變成會反應。

### 怎麼輸入自己的配方

- **結構**：按「＋加入成分」，可以貼 SMILES、從資料庫選、用畫圖工具畫，或匯入 MOL、SDF 檔。
- **聚合物**：輸入重複單元，兩端各放一個 `*`。例如聚苯乙烯是 `*CC(*)c1ccccc1`。
- **共聚物**：在成分設定加入各個單元和比例。
- **分子量**：聚合物請填 Mw 或 Mn。沒填時，溶液黏度算不出來。
- **固體區和溶劑區**：會揮發的溶劑放 Liquid（溶劑區），其他放 Solid（固體區）。
- **硬化溫度**：沒填時，硬化後反應程度、凝膠時間和烤完 Tg 不會計算。

### 怎麼看結果

- 比較兩個配方時，差距比 ± 大才算有差別；差距比 ± 小，就當作差不多。
- 結構相近的材料互相比較最可靠；結構差很多時，請把 ± 看得更寬。
- 「缺值」是算不出來，點開可以看原因。「—」是這一項不適用。
- 數字前面的色點表示來源：綠色是文獻值，藍綠色是估算值，灰色是換算值，橘色是預設值，紫色是你輸入的值。

誤差比較大的幾項：

- 交聯起始溫度：約 ± 30 °C
- 固化後的分解溫度：約 ± 50 °C
- 小分子環氧體系的完全固化 Tg：約 ± 15 °C，少數體系會差到 37 °C
- 溶液黏度：大約在算出值的 1／2.5 到 2.5 倍之間
- 溶解性：只能當參考，請先做小量試溶

### 比較與優化

- 要比較不同硬化劑或不同比例，改完配方再按一次「分析」即可。想留下舊結果，可以先匯出。
- 「優化」頁會列出可能的問題、建議溶劑，也可以找出最佳配比。

### 匯出和備份

- 在「結果」頁按「匯出 PDF」可以得到完整報告；按「匯出 CSV」可以用 Excel 開啟。
- 「我的配方」和「資料庫」只存在這台電腦。請定期備份：配方在「我的配方」按「匯出全部 JSON（備份）」，成分在「資料庫」按「匯出 JSON（備份）」。換電腦時，再各自匯入。
- 安裝新版之前請先備份。安裝新版不會刪除這些資料。

### 目前算不出來的

- 環氧加 DETA、TETA 這類同時有一級胺和二級胺的硬化劑，以及環氧加酸酐：凝膠點和完全固化 Tg 算不出來。
- 聚氨酯、雙馬來醯亞胺、硫醇–烯：不提供完全固化 Tg。

### 遇到問題

回報時請附上版本號（在本頁最下方）和畫面截圖。如果內容涉及機密，請改用示範配方重現一次再截圖。

---

## 附錄 B：驗證清單新增

- [ ] 13c. 空白的配方頁按「載入示範配方」再按「分析」：溶液黏度約 13 mPa·s，起始溫度約 175 ± 30 °C。
- [ ] 13d. 結果頁按「匯出 PDF」「匯出 CSV」：兩個檔案都打得開，中文正常，數字和畫面相同。
- [ ] 13e. 裝新版之後，原本存的配方和資料庫都還在。
