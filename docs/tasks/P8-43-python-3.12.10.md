# P8-43：Python 升級到 3.12.10

- 提出：使用者 2026-12-23（公司 IT 要求）
- 順序：P8-41 完成之後、P8-42 之前。
- 範圍：只換 Python 的修訂版號（3.12.7 → 3.12.10）。**不改任何演算法、資料表、黃金檔、套件版本。**

## 一、為什麼要改程式

電腦上的 Python 有兩份：

| 哪一份 | 位置 | 誰升級 |
|---|---|---|
| 開發用（`engine\.venv` 的來源） | `%LOCALAPPDATA%\Programs\Python\Python312` | 使用者用官方安裝檔升級（本卡開始前已做） |
| 隨 MoleForm 安裝檔附帶的內嵌版 | `scripts/embed-python.lock.json` 鎖定 3.12.7 | 本卡 |

`scripts/assemble-engine.mjs` 第 1 步要求兩份版本相同，只升級其中一份就無法打包。

3.12.7 與 3.12.10 同屬 cp312，套件檔案相容：`engine/requirements.txt`、`requirements-dev.txt`、`native-lock.json` 都不用動，也不用重裝套件。

## 二、步驟

### 0. 先檢查，不符合就停下來回報

1. P8-41 已提交，`git status` 沒有程式碼變更。Claude 新增或更新的文件（`docs/PLAN.md`、`docs/tasks/P8-42*`、本卡）允許未提交，請先單獨提交再開始；P8-42 只提交、不執行。
2. `engine\.venv\Scripts\python.exe -c "import platform,sys;print(platform.python_version(),sys.base_prefix)"` 印出 **3.12.10**。
   - 印出 3.12.7：代表使用者還沒升級。停下來告訴使用者，**不要自己下載或安裝 Python**。
   - 無法執行：貼出錯誤訊息後停下來，不要刪除或重建 `.venv`。

### 1. 更新虛擬環境的版本記錄

用基底的 python.exe（上一步印出的 `sys.base_prefix` 底下）執行 `python.exe -m venv --upgrade engine\.venv`，讓 `pyvenv.cfg` 的 `version` 變成 3.12.10。執行後確認 `pip check` 沒有新增的問題（先在升級前跑一次留作對照），RDKit、torch、pkasolver 都能匯入。

### 2. 更新內嵌版鎖定檔 `scripts/embed-python.lock.json`

- `version`：`3.12.10`
- `url`：`https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip`
- `sha256`：從上面的網址下載後自行計算。
- 下載檔的 **MD5 必須是 `fe8ef205f2e9c3ba44d0cf9954e1abd3`**（python.org 3.12.10 發佈頁公布的值）。不符就停下來回報，不寫入鎖定檔。
- `note`：改寫日期與任務編號，並註明 MD5 已與發佈頁核對。

用 Write／Edit 工具改檔，不用 PowerShell 寫文字檔。

### 3. CI

`.github/workflows/deploy.yml` 兩處 `python-version: '3.12'` **不改**：CI 在 Linux 上跑，`3.12` 會取該系列可用的版本。

### 4. 測試

1. 引擎 pytest 全部、vitest 全部、`npm run typecheck`、`npm run verify:layout`。
2. 黃金比對必須逐字相同。**任何一個數字改變都停下來回報，不得更新黃金檔。**

### 5. 打包與安裝檢查

1. 先 `npm run build`，再 `npm run dist --prefix desktop`；`assemble-engine` 不設時間限制。
2. 刪除 `desktop/engine-runtime-cache/python-3.12.7-embed-amd64.zip`（只刪這一個檔；它不在 git 裡）。
3. 安裝前確認 MoleForm 沒有在執行；若在執行，請使用者存檔後自行關閉，**不要代為關閉**。
4. 安裝並啟動一次，等首次解壓完成，確認：
   - 引擎實際使用的 python.exe 是 3.12.10（在解壓資料夾裡執行 `python.exe -V`）。
   - 舊的 3.12.7 解壓資料夾已被程式自動刪除（`desktop/engine-prepare.cjs` 的 `cleanupOthers`，背景進行，等它結束再看）。沒刪掉就回報路徑，不要手動刪。
   - 配方①的結果與升級前相同。
5. 檢查完**不要解除安裝**。

### 6. 文件

- `docs/DECISIONS.md` 的 D63 加補註：2026-12-23 依公司 IT 要求升級為 3.12.10（任務 P8-43），套件版本與計算結果不變。
- `docs/PLAN.md` 在 10q 列下面加一列（完成後填 ✅ 與報告路徑），文字如下：

  `| 10r | **Python 升級到 3.12.10**（公司 IT 要求）：開發環境與安裝檔內附的 Python 同步升級；套件版本與計算結果不變 | P8-43 | ✅ 完成（報告 docs/reports/P8-43-結果.md） | 無（使用者 2026-12-23 提出） |`

- 歷史報告與舊任務卡裡的「3.12.7」是當時的記錄，不改。

## 三、不做

- 不升級到 3.13 或 3.14，不升級任何套件。
- 不修改 `md-spike` 資料夾；只需在報告記錄 `md-spike\venv\Scripts\python.exe -c "import openmm,platform;print(platform.python_version(),openmm.version.version)"` 能不能執行（唯讀檢查；資料夾找不到就寫「未檢查」）。
- 不讀、不改 `moleform-handoff`。

## 四、完成條件

- [ ] `.venv` 與內嵌版都是 3.12.10；`pyvenv.cfg` 已更新
- [ ] MD5 與發佈頁相符，SHA-256 已寫入鎖定檔
- [ ] pytest、vitest、typecheck、verify:layout 全過，黃金檔零變更
- [ ] 安裝檔已重新產生並實際安裝啟動，舊版解壓資料夾已消失
- [ ] 報告 `docs/reports/P8-43-結果.md`、D63 補註、PLAN 10r
- [ ] 提交並推送，CI 通過；回報附上安裝檔完整路徑
