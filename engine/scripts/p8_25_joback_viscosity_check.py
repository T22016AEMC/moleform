"""任務 P8-25 第 8 點：Joback 式 12（液體黏度）對溶劑資料表 18 筆有黏度的溶劑做一次檢驗，取平均絕對百分比誤差當「資料表沒有的溶劑」的 ±。只跑一次。

做法（事先定）：
- 對 solvents.csv 每個有 viscosity 的溶劑，在它自己的資料表溫度用 Joback 式 12（Σ(ηA)、Σ(ηB) 取 joback_groups.csv 的 Table III 值，MW 取 RDKit 平均分子量）算黏度；
- 誤差百分比 ＝ |估算 − 資料表值| ÷ 資料表值 × 100；平均絕對百分比誤差（MAPE）＝ 所有算得出的溶劑的平均；
- Joback 算不出的（基團表沒有涵蓋的原子，或基團的 ηA、ηB 在 Table III 為「—」）照實列出，不計入平均；
- 不論誤差多大都採用（使用者 2026-12-10 決定：目標是不能缺值），照實寫進報告。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_25_joback_viscosity_check.py 輸出.json [--write]
--write 才把結果加進 src/data/descriptor_test_errors.csv（solvent,viscosity,joback 一列；已存在就停止，不覆蓋）。
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from moleform_core import solvents as sv  # noqa: E402
from moleform_core import viscosity as vis  # noqa: E402

DATA = os.path.join(ENGINE_DIR, "..", "src", "data")
SOURCE = (
    "任務 P8-25 報告（docs/reports/P8-25-結果.md）；engine/scripts/p8_25_joback_viscosity_check.py："
    "Joback 式 12 對溶劑資料表有黏度的溶劑，在各自資料表溫度的平均絕對百分比誤差（只跑一次，不論大小都採用）"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    rows = []
    for sid, s in sv.load_solvents().items():
        r = s.pick("viscosity")
        if r is None or r.temperature_c is None:
            continue
        basis = vis.joback_viscosity_basis(s.smiles)
        rec = {"id": sid, "名稱": s.name_en, "smiles": s.smiles, "溫度C": r.temperature_c, "實測": r.value}
        if basis["status"] != "ok":
            rec.update({"估算": None, "誤差百分比": None, "算不出的原因": basis["reason"]})
        else:
            est = vis.joback_eta_mpas(basis, r.temperature_c + 273.15)
            rec.update({"估算": est, "誤差百分比": abs(est - r.value) / r.value * 100.0, "有正負的誤差百分比": (est - r.value) / r.value * 100.0, "算不出的原因": None})
        rows.append(rec)
    done = [x for x in rows if x["估算"] is not None]
    mape = sum(x["誤差百分比"] for x in done) / len(done)
    mx = max(x["誤差百分比"] for x in done)
    out = {"有黏度的溶劑": len(rows), "算得出": len(done), "算不出": len(rows) - len(done), "平均絕對百分比誤差": mape, "最大誤差百分比": mx, "明細": rows}
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"有黏度的溶劑 {len(rows)} 筆；Joback 算得出 {len(done)} 筆、算不出 {len(rows) - len(done)} 筆")
    for x in rows:
        if x["估算"] is None:
            print(f"  {x['id']:14s} {x['溫度C']:>4g} °C 實測 {x['實測']:<7g} 算不出：{x['算不出的原因']}")
        else:
            print(f"  {x['id']:14s} {x['溫度C']:>4g} °C 實測 {x['實測']:<7g} 估算 {x['估算']:<9.4g} 誤差 {x['有正負的誤差百分比']:+7.1f}%")
    print(f"平均絕對百分比誤差 {mape:.1f}%（最大 {mx:.1f}%，依 {len(done)} 筆）")

    if a.write:
        path = os.path.join(DATA, "descriptor_test_errors.csv")
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        recs = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
        if any(r[:3] == ["solvent", "viscosity", "joback"] for r in recs[1:]):
            raise SystemExit("descriptor_test_errors.csv 已有 solvent,viscosity,joback 列，停止（只跑一次，不覆蓋）")
        recs.append(["solvent", "viscosity", "joback", "joback_groups.csv（Table III 的 ηA、ηB）", str(len(done)), f"{mape:.3g}", f"{mx:.3g}", "%", "", SOURCE])
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(recs)
        bom = "﻿" if text.startswith("﻿") else ""
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(bom + buf.getvalue())
        print("已寫入", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
