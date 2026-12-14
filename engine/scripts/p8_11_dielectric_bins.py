"""任務 P8-11 第 7 點：小分子介電常數估算值的 ± 按「估算值大小」分段（只跑一次，不依結果調整）。

檢驗組＝P8-9 已有的檢驗組（small_molecule_benchmark.csv 的介電常數採用列，依 descriptor_models.split_rows 固定規則取出，10 筆）；不重新擬合，係數用 small-rdkit。
分三段（依估算值）：< 4；4 ≤ 估算值 < 10；≥ 10。分段與合併規則在看結果前決定：
- 某一段少於 5 筆時併入相鄰的段：最低段、最高段併入中段；中段不足 5 筆時併入筆數較多的相鄰段（相同時併入較低段）。
- 併入後各原分段共用合併後那一組的平均絕對誤差；descriptor_test_errors.csv 每個原分段寫一列（變體 rdkit@<4、rdkit@4-10、rdkit@>=10）。
用法：python engine/scripts/p8_11_dielectric_bins.py <輸出 json> [--write]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from rdkit import Chem  # noqa: E402

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptors as ds  # noqa: E402
from moleform_core import property_methods as pm  # noqa: E402
from moleform_core.csv_reader import parse_csv  # noqa: E402
from moleform_core.tables import read_data_file  # noqa: E402

BINS = ("<4", "4-10", ">=10")
MIN_N = 5


def bin_of(v: float) -> str:
    return "<4" if v < 4 else ("4-10" if v < 10 else ">=10")


def merge_groups(counts: dict[str, int]) -> dict[str, str]:
    """原分段 → 合併後的組名（組名取該組最低的原分段名）。"""
    group = {b: b for b in BINS}
    lo, mid, hi = BINS
    if counts[lo] < MIN_N:
        group[lo] = mid
    if counts[hi] < MIN_N:
        group[hi] = mid
    if counts[mid] < MIN_N:
        # 中段不足：併入筆數較多的相鄰段（相同併入較低段）
        target = lo if counts[lo] >= counts[hi] else hi
        for b in BINS:
            if group[b] == mid:
                group[b] = target
    return group


def run() -> dict:
    recs = parse_csv(read_data_file("small_molecule_benchmark.csv"))
    table = [dict(zip(recs[0], r)) for r in recs[1:] if len(r) == len(recs[0])]
    rows = [{**r, "重複單元 SMILES": r["SMILES"]} for r in table if r["採用"] == "是" and r["物性"] == "dielectric_constant"]
    _calib, test = dm.split_rows(rows)
    cal = pm.calibration()["small-rdkit"]
    items = []
    for r in test:
        d = ds.compute_descriptors(r["SMILES"], use_xtb=False, use_cache=True)
        est = dm.predict("dielectric_constant", dm.base_features(d, "rdkit"), cal)
        exp = float(r["採用值"])
        items.append({"name": r["名稱"], "smiles": r["SMILES"], "exp": exp, "est": est, "absErr": abs(est - exp), "bin": bin_of(est)})
    counts = {b: sum(1 for i in items if i["bin"] == b) for b in BINS}
    group = merge_groups(counts)
    stats = {}
    for b in BINS:
        members = [i for i in items if group[i["bin"]] == group[b]]
        stats[b] = {"group": group[b], "n": len(members), "mae": sum(i["absErr"] for i in members) / len(members) if members else None,
                    "max": max((i["absErr"] for i in members), default=None)}
    return {"nTest": len(items), "counts": counts, "groups": group, "stats": stats, "items": items}


def write_errors(res: dict) -> None:
    path = os.path.join(ROOT, "src", "data", "descriptor_test_errors.csv")
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(io.StringIO(f.read())))
    head, body = rows[0], rows[1:]
    new = []
    for b in BINS:
        s = res["stats"][b]
        if not s["n"]:
            continue
        merged = "" if s["group"] == b and res["counts"][b] >= MIN_N else f"；該段只有 {res['counts'][b]} 筆（< {MIN_N}），併入相鄰段，共 {s['n']} 筆"
        new.append(["small", "dielectric_constant", f"rdkit@{b}", "descriptor_calibration_p8_8.csv（small-rdkit 小分子係數）", str(s["n"]), f"{s['mae']:.3g}", f"{s['max']:.3g}", "", "採用（P8-9）",
                    f"任務 P8-11 報告（docs/reports/P8-11-結果.md）；engine/scripts/p8_11_dielectric_bins.py：P8-9 檢驗組依估算值分段（估算值 {b}）{merged}"])
    keys = {(r[0], r[1], r[2]) for r in new}
    body = [r for r in body if (r[0], r[1], r[2]) not in keys] + new
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(body)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    res = run()
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("test", res["nTest"], "counts", res["counts"], "groups", res["groups"])
    for b, s in res["stats"].items():
        print(b, s)
    if a.write:
        write_errors(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
