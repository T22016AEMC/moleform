"""任務 P8-36 第 9 點：用引擎的 `intrinsic_viscosity` 與 `solution_eta` 重算 src/data/solution_viscosity_literature.csv 的每一點。

做法（事先定）：
- 輸入用資料檔各列的值（KΘ、M、c、φ、ηs），不換成引擎現查的值；a 一律 0.7（資料檔的 delta_diff 欄保留但不使用）；ρ ＝ c ÷ φ；
- 每點的差距倍數 ＝ max(算值 ÷ 實測，實測 ÷ 算值)；counted ＝ yes 的 65 點算「平均差」（取對數平均，即幾何平均）、「2.5 倍內」點數與最大倍數；
- counted ＝ no 的 2 點（聚碳酸丙烯酯／丙酮，各列兩種 KΘ，共 4 列）照實列出，不計入。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_36_solution_viscosity_check.py [輸出.json]
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from moleform_core import viscosity as vis  # noqa: E402
from moleform_core.tables import read_data_file  # noqa: E402

FILE = "solution_viscosity_literature.csv"
FACTOR = vis.SOLUTION_FACTOR


def recompute() -> dict:
    rows = list(csv.DictReader(io.StringIO(read_data_file(FILE))))
    out_rows = []
    for r in rows:
        k_theta, m, c, phi = float(r["k_theta"]), float(r["m"]), float(r["c_g_cm3"]), float(r["phi"])
        eta_s, exp = float(r["eta_s_mpas"]), float(r["eta_exp_mpas"])
        iv = vis.intrinsic_viscosity(k_theta, m)
        res = vis.solution_eta(eta_s, [(c, iv["value"], c / phi)])
        calc = res["eta"]
        out_rows.append({
            "id": r["id"], "polymer": r["polymer"], "solvent": r["solvent"], "counted": r["counted"] == "yes", "kTheta": k_theta, "M": m,
            "intrinsic": iv["value"], "x": res["x"], "phi": res["phi"], "etaS": eta_s, "calc": calc, "exp": exp,
            "factor": max(calc / exp, exp / calc), "over": calc / exp,
        })  # fmt: skip
    counted = [x for x in out_rows if x["counted"]]
    factors = [x["factor"] for x in counted]
    return {
        "n": len(counted),
        "geoMean": math.exp(sum(math.log(f) for f in factors) / len(factors)),
        "within": sum(1 for f in factors if f <= FACTOR),
        "max": max(factors),
        "notCounted": [x for x in out_rows if not x["counted"]],
        "rows": out_rows,
    }


def main() -> int:
    res = recompute()
    for x in res["rows"]:
        tag = "" if x["counted"] else "（不計入）"
        print(f"{x['id']} {x['polymer']}／{x['solvent']} M={x['M']:g} [η]={x['intrinsic']:.3f} x={x['x']:.4f} φ={x['phi']:.4f} 算值 {x['calc']:.4g} 實測 {x['exp']:g} 差 {x['factor']:.2f} 倍{tag}")
    print(f"計入 {res['n']} 點：平均差（幾何平均）{res['geoMean']:.2f} 倍；{FACTOR} 倍內 {res['within']} 點；最大 {res['max']:.2f} 倍")
    for x in res["notCounted"]:
        print(f"未計入 {x['id']}（KΘ {x['kTheta']}）：算值 {x['calc']:.4g} 實測 {x['exp']:g}，算值為實測的 {x['over']:.3g} 倍")
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
