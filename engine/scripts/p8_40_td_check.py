"""任務 P8-40：分解溫度 TdX 換算與 FAA 報告（Lyon & Janssens, DOT/FAA/AR-05/14, Table A-1）25 個聚合物的比較。

資料：src/data/td_tga_literature.csv（氮氣、10 K/min；td5_c ＝ 起始分解溫度 Td，約失重 5 %；td50_c ＝ 最大失重速率溫度 Tp，約失重 50 %）。
計算：每個聚合物用引擎的起點 Td,1/2（書的基團加成；書算不出才用新方法，`fill_p8_10.resolve_temperature("td")`），
依 `td.td_levels` 換算成 10 K/min 的 Td50 與 Td95，與文獻值比較（差 ＝ 計算 − 文獻，單位 °C）。

另算「只看 Td50 換成 Td95 這一步」：用文獻的 Td50（10 K/min）當 T50，活化能 E ＝ T50 − 423（kJ/mol，最小 60），
只做換算的第二步（剩餘重量），與文獻 Td95 比較。這一步不經過 Td,1/2 的估算誤差。

用法（專案根目錄）：engine/.venv/Scripts/python.exe engine/scripts/p8_40_td_check.py
"""

from __future__ import annotations

import csv
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from moleform_core import fill_p8_10 as fill  # noqa: E402
from moleform_core import td as td_mod  # noqa: E402

DATA = os.path.join(os.path.dirname(ENGINE_DIR), "src", "data", "td_tga_literature.csv")


def stats(diffs: list[float]) -> dict[str, float]:
    return {
        "n": len(diffs),
        "meanAbs": sum(abs(d) for d in diffs) / len(diffs),
        "rms": math.sqrt(sum(d * d for d in diffs) / len(diffs)),
        "maxAbs": max(abs(d) for d in diffs),
        "meanSigned": sum(diffs) / len(diffs),
    }


def load_rows() -> list[dict[str, str]]:
    with open(DATA, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def compute() -> dict:
    rows = load_rows()
    td50_diff: list[float] = []
    td95_diff: list[float] = []
    step_diff: list[float] = []
    detail = []
    for r in rows:
        q = fill.resolve_temperature("td", {"smiles": r["smiles"]})
        t0 = q["value"]
        p50 = td_mod.td_at_level(t0, 50) - 273.15
        p95 = td_mod.td_at_level(t0, 95) - 273.15
        m50, m95 = float(r["td50_c"]), float(r["td5_c"])
        td50_diff.append(p50 - m50)
        td95_diff.append(p95 - m95)
        # 只看 Td50 → Td95 這一步：T50 用文獻值，E ＝ T50 − 423
        t50 = m50 + 273.15
        e = td_mod.activation_energy(t50)
        x = 1.0 - 95 / 100.0
        step = td_mod._solve(t50, e, math.log(-math.log(1.0 - x) / math.log(2.0))) - 273.15
        step_diff.append(step - m95)
        detail.append({"polymer": r["polymer"], "t0K": t0, "method": q["method"], "td50": p50, "td95": p95, "measuredTd50": m50, "measuredTd95": m95, "stepTd95": step})
    return {"td50": stats(td50_diff), "td95": stats(td95_diff), "step": stats(step_diff), "detail": detail}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    out = compute()
    print(f"{'聚合物':8s} {'T0 (K)':>8s} {'方法':>9s} {'Td50':>6s} {'文獻':>5s} {'Td95':>6s} {'文獻':>5s} {'由文獻 Td50 推 Td95':>18s}")
    for d in out["detail"]:
        print(f"{d['polymer']:8s} {d['t0K']:8.2f} {d['method']:>9s} {d['td50']:6.0f} {d['measuredTd50']:5.0f} {d['td95']:6.0f} {d['measuredTd95']:5.0f} {d['stepTd95']:18.0f}")
    for key, title in (("td50", "Td50（計算 − 文獻）"), ("td95", "Td95（計算 − 文獻）"), ("step", "由文獻 Td50 推算 Td95（計算 − 文獻）")):
        s = out[key]
        print(f"{title}：{s['n']} 筆，平均絕對差 {s['meanAbs']:.1f}、均方根 {s['rms']:.1f}、最大 {s['maxAbs']:.0f}、平均（含正負）{s['meanSigned']:+.1f} °C")


if __name__ == "__main__":
    main()
