# 任務 P8-34：分子動力學實測（只量，不改程式）

編號：P8-34
建立日期：2026-12-21
指派給：Claude Code

## 目標

排程第 11 項「強力計算（分子動力學）」。Claude 已評估：
- OpenMM 有 Windows 的 Python 3.12 安裝包，MIT／LGPL 授權，可用。
- GAFF 要 AmberTools（GPL，Windows 要 WSL），**不能用**。
- 改用 OpenFF 力場（Sage）＋OpenFF 工具組。工具組官方在 Windows 上建議用 WSL，**原生 Windows 能不能跑只能實測**。
- 只用 CPU 時，速度可能太慢。

本卡只回答兩件事，**不改專案程式、不接畫面、不進安裝檔**：
1. 這些套件能不能在使用者這台電腦的**原生 Windows**（不用 WSL、不用 conda）裝好，並替一個聚合物配好力場參數。
2. 這台電腦每天能跑多少奈秒的模擬（CPU 與 OpenCL 各量一次）。

結果出來後由 Claude 判斷第 11 項做不做。

**授權**：Phase 8A 的做法由 Claude 決定。本卡所有判斷已定好，照卡片執行；卡片沒寫到的選擇，停下來問，不要自行決定。

## 前置條件

- 使用者電腦已有 Python 3.12.7（python.org 版，D 補註 2026-11-13）。
- 全部在專案外的暫存資料夾做：`C:\Users\t22016\Desktop\程式\MoleForm\md-spike\`。專案資料夾 `MoleForm_V0` 只新增本卡的報告。

## 要做的事

### 一、安裝（獨立虛擬環境）

1. 在 `md-spike\` 用 Python 3.12.7 建虛擬環境 `venv`，只用 pip 安裝：
   - `openmm`
   - `openff-toolkit`、`openff-interchange`、`openff-forcefields`、`openff-units`
   - `openff-nagl`、`openff-nagl-models`（電荷用；會連帶裝 PyTorch CPU 版）
   - `rdkit`
2. 每個套件記錄：是否裝成功、版本、授權（看套件的 LICENSE 或 PyPI 頁）。**有任何 GPL 授權的套件被裝進來（含連帶安裝的），停下來回報。**
3. 記錄整個 `venv` 的大小（MB）。
4. 某個套件 pip 裝不起來：照實記錄錯誤訊息，不改用 conda、不改用 WSL、不自行找替代套件，繼續做其他能做的步驟。

### 二、配參數

5. 用 RDKit 建 PMMA 20 聚體（兩端以甲基封端），加氫、產生一個 3D 構象。
6. 用 OpenFF 工具組讀入，力場用 `openff-2.2.0.offxml`（沒有就用 openff-forcefields 內最新的 2.x 版，報告寫明版本）。
7. 電荷依序嘗試，第一個成功就用，報告寫用了哪一個：
   - ① NAGL 的 AM1-BCC 模型（`openff-gnn-am1bcc` 系列，openff-nagl-models 內最新的那個）；
   - ② OpenFF 工具組用 RDKit 算 `mmff94` 電荷；
   - ③ 都失敗：停在這一步，報告錯誤，第三段只用 OpenMM 內建的範例系統量速度（見第 11 點）。
8. 用 OpenFF Interchange 轉成 OpenMM 的 System，記錄每一步花的時間（讀入、電荷、配參數、轉換）。

### 三、量速度

9. **測試盒**：把 10 條第 5 點的 PMMA 20 聚體（每條約 300 個原子，共約 3,000 個原子；報告寫實際原子數）放進一個大立方盒：
   - 每條鏈各自隨機旋轉，中心放在 3 × 3 × 3 格點中隨機挑的 10 格；
   - 盒邊長取「最長鏈尺寸 × 3.5」；
   - 不需要達到實際密度，本卡只量速度。
10. 設定：PME 靜電、截斷 1.0 nm、HBonds 約束、時間步長 2 fs、LangevinMiddleIntegrator 300 K、MonteCarloBarostat 1 bar；先做能量最小化，再跑：
    - **CPU 平台**：預熱 5,000 步後計時 20,000 步；
    - **OpenCL 平台**（有的話）：同上；沒有 OpenCL 或建立失敗，照實記錄。
    - 兩個平台都換算成「每天幾奈秒（ns/day）」。
    - 另外記錄 CPU 型號、核心數、記憶體、顯示卡型號（`wmic` 或 PowerShell 唯讀查詢即可）。
11. 第 7 點走到 ③ 時：用 OpenMM 內建的範例（`openmm.app` 的 PDB 範例檔，例如 `input.pdb` 配 amber14 力場）在同樣條件下量 ns/day，報告註明「不是聚合物系統」。

### 四、換算成實際時間（照下表算，寫進報告）

12. 用第 10 點量到的最快平台速度，換算下列三種計算需要的時間（小時）：

    | 計算 | 模擬量 |
    |---|---|
    | 密度（建盒後壓縮＋平衡＋取樣） | 5 ns |
    | Tg（從 500 K 到 250 K 每 25 K 一點，共 11 點，每點 2 ns） | 22 ns |
    | 交聯網路的密度（以 3 倍原子數估算，速度依原子數線性變慢） | 5 ns × 3 |

## 不可更動的檔案或規則

- 不修改 `MoleForm_V0` 內任何程式、資料表、文件（本卡報告除外）；不進安裝檔；不更動內嵌 Python。
- 不安裝 conda、WSL、AmberTools；不使用任何 GPL 套件。
- 不要讀取或修改 `moleform-handoff`。
- 不需要跑 CI、不需要重新打包安裝檔。

## 完成標準（可檢查）

- [ ] 報告有套件表：名稱、版本、授權、是否裝成功；`venv` 大小。
- [ ] 第 8 點每一步的時間，以及電荷用的是 ①、② 還是 ③。
- [ ] CPU 與 OpenCL 的 ns/day 與硬體資訊。
- [ ] 第 12 點三種計算的換算時間。
- [ ] `md-spike\` 內留下可重跑的腳本 `spike.py`，報告寫出執行方式。

## 完成後請做

1. 新增 `docs/reports/P8-34-結果.md`，要簡短；只提交這份報告並推送。
2. 不更新 PLAN、DECISIONS（由 Claude 依結果更新）。

## 需要先問使用者的情況

- 有 GPL 套件被裝進來。
- 卡片沒寫到、需要做選擇的地方。
