# 第三方授權聲明

本檔記錄專案資料表中轉錄自第三方軟體的內容及其授權。網站執行期相依套件（OpenChemLib、3Dmol.js、Ketcher 等）的聲明由建置腳本另外產生，見 `scripts/third-party-notices.mjs` 與 `packages/ketcher-frame/notices.mjs`。

## thermo 0.6.1（Joback 基團的 SMARTS）

- 用途：`src/data/joback_groups.csv` 的 41 條基團 SMARTS 取自 thermo 0.6.1 的 `thermo/group_contribution/joback.py`（`J_BIGGS_JOBACK_SMARTS`）。依該檔註解與 thermo 說明頁，SMARTS 原出自 RDKit 郵件列表 Jason Biggs 的貼文。其中 J26（醛）與 J33（>N–，非環）兩條依 Joback & Reid 1987 表 III 修正，修正處與原因寫在 `joback_groups.csv` 的備註欄與 `docs/reports/027-結果.md`。
- 數值（Tbi、Tfi）**不是**取自 thermo，而是由 Joback & Reid 1987 表 III 的頁面圖像讀取。
- 來源：https://github.com/CalebBell/thermo （標籤 0.6.1）
- 授權：MIT License

```
MIT License

Copyright (C) 2016, 2017, 2018, 2019, 2020, Caleb Bell <Caleb.Andrew.Bell@gmail.com>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## xtb 6.8.0（Windows 與 Linux 官方執行檔）

- 用途：本機半經驗量子計算（GFN2-xTB），用來算位點的 Fukui 指數（任務 P8-14）。安裝檔內放官方 6.8.0 正式版的 Windows 執行檔（`engine/xtb/bin/xtb.exe`），以**獨立子程序**呼叫，不連結、不修改。
- 來源：https://github.com/grimme-lab/xtb/releases/tag/v6.8.0 （原始碼同處下載；SHA-256 固定在 `engine/native-lock.json`）
- 授權：LGPL-3.0-or-later（xtb 本身）。官方執行檔靜態連結的函式庫另有：dftd4、s-dftd3、tblite、numsa、ddx（LGPL-3.0）、mctc-lib、multicharge、toml-f、jonquil（Apache-2.0 或 MIT）、OpenBLAS（BSD-3-Clause）、MinGW-w64 與 GCC 執行階段（GPL-3.0 加 GCC Runtime Library Exception 3.1）。`COPYING` 檔是 LGPL 所引用的 GPL-3.0 條文，不代表本程式是 GPL。
- 各授權全文：安裝目錄 `resources/engine/xtb/share/licenses/`，並併入 `THIRD-PARTY-LICENSES-ENGINE.txt`。
- 未收：官方壓縮檔內的 `cpx.exe`。

## pkasolver（commit 96db973）與 Dimorphite-DL

- 用途：pKa 預測（圖神經網路，pkasolver-lite 25 模型）。`pkasolver/` 資料夾（含預訓練模型）由 `engine/scripts/fetch_native.py` 依固定 commit 與逐檔 SHA-256 取得，放進內嵌 Python 的 site-packages；程式用包裝層（`engine/moleform_core/pkasolver_adapter.py`）修正模型結構、numpy 2 與 argv 問題，不改 pkasolver 的檔案。
- 來源：https://github.com/mayrf/pkasolver ；論文：Mayr, Wieder, Wieder & Langer, Frontiers in Chemistry 2022
- 授權：MIT License（Copyright (c) 2021 Fritz Mayr, Marcus Wieder, Oliver Wieder, Thierry Langer）。內附的 Dimorphite-DL：Apache-2.0。授權全文見 `THIRD-PARTY-LICENSES-ENGINE.txt`。
- 不安裝 pkasolver 宣告需要、但引擎用不到的 cairosvg（LGPL）、svgutils、matplotlib、molvs、click。

## PyTorch（CPU 版）、torch_geometric 及其相依套件

- PyTorch 2.15.0+cpu（BSD-style，附帶 Apache-2.0、MIT、BSL-1.0 等）、torch_geometric 2.8.1（MIT）、pandas 3.1.2（BSD-3-Clause）、networkx、sympy、mpmath、Jinja2、MarkupSafe、fsspec、filelock、aiohttp 與其相依（Apache-2.0／MIT／BSD）、requests、urllib3、idna、certifi（MPL-2.0）、tqdm（MPL-2.0 與 MIT）、psutil、xxhash、pyparsing、python-dateutil、tzdata、setuptools、typing_extensions（PSF-2.0）。版本與雜湊值見 `engine/requirements.txt`；授權全文由 `scripts/assemble-engine.mjs` 從安裝的套件取出，併入 `THIRD-PARTY-LICENSES-ENGINE.txt`。沒有 GPL 授權的套件。

## LAMALAB Curated Polymer Tg dataset

- 用途：聚合物 Tg 的相似結構預測（任務 P8-51）。只取結構與 Tg 兩欄，用來訓練模型（`tg_public_model.npz`）；原始資料另存 `tg_public_lamalab.csv`（只留這兩欄）。
- 來源：Kunchapu & Jablonka，LAMALAB Curated Polymer Tg dataset，https://doi.org/10.5281/zenodo.15210035
- 授權：CC BY 4.0（需標示來源；本程式對資料做了篩選與模型訓練）。
