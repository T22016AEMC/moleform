"""任務 P8-13 第 10 點：Bouteloup 2019 方法在小分子介電常數檢驗組上的檢驗（只跑一次，不調參數）。

檢驗組＝P8-12 的 59 筆（P8-9 檢驗組 10 筆＋P8-12 新增 49 筆實測值），與 p8_12_dielectric_bins.py 同一批；舊方法的估算值也由該腳本的 run() 取得。
Bouteloup 方法的 Vm、nD：MoleForm 已有的值，文獻值優先於估算值（property_methods.bouteloup_inputs）；T ＝ 298.15 K、t0 ＝ 1.7，不調任何參數。
另外在同一次執行中，用「Vm、nD 全部用估算值」再算一次，只當參考（採用規則不看它）。

事先定好的採用規則（卡片第 10 點）：Bouteloup 方法在「它算得出的分子」上的整體平均絕對誤差，比舊方法在同一批分子上的小，就採用；否則不採用。
採用時，結果頁的 ± 用 Bouteloup 方法的分段檢驗值：分段依 Bouteloup 估算值（< 4、4–10、≥ 10），某段少於 10 筆時併入相鄰段（規則同 P8-12，在看結果前決定）。
用法：python engine/scripts/p8_13_bouteloup_check.py <輸出 json> [--write]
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
sys.path.insert(0, HERE)

import p8_12_dielectric_bins as p12  # noqa: E402

from moleform_core import descriptors as ds  # noqa: E402
from moleform_core import dielectric_bouteloup as bt  # noqa: E402
from moleform_core import property_methods as pm  # noqa: E402


def estimated_inputs(smiles: str) -> dict:
    pu = pm.predict_unit(smiles)
    return {"vm": pu["vm"], "nD": pu["values"]["refractive_index"]}


def run() -> dict:
    base = p12.run()
    items = []
    for it in base["items"]:
        smi = it["smiles"]
        a = bt.analyze(smi)
        row = {"name": it["name"], "smiles": smi, "exp": it["exp"], "old": it["est"], "oldAbsErr": it["absErr"], "status": a["status"],
               "fragments": [f["name"] for f in a["fragments"]], "unmatched": a["unmatched"]}  # fmt: skip
        if a["status"] in ("ok", "nonpolar"):
            inp = pm.bouteloup_inputs(smi)
            r = bt.estimate(smi, inp["vm"], inp["nD"])
            row.update({"b": r["value"], "bAbsErr": abs(r["value"] - it["exp"]), "gmu2": r["gmu2"], "vm": inp["vm"], "nD": inp["nD"], "vmLiterature": inp["vmLiterature"],
                        "nDLiterature": inp["nDLiterature"]})  # fmt: skip
            est = estimated_inputs(smi)
            r2 = bt.estimate(smi, est["vm"], est["nD"])
            row.update({"bAllEst": r2["value"], "bAllEstAbsErr": abs(r2["value"] - it["exp"])})
        items.append(row)
    done = [i for i in items if "b" in i]
    undone = [i for i in items if "b" not in i]
    mae = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
    overall = {
        "nComputed": len(done), "nNotComputed": len(undone),
        "bMAE": mae([i["bAbsErr"] for i in done]), "oldMAE": mae([i["oldAbsErr"] for i in done]),
        "bAllEstMAE": mae([i["bAllEstAbsErr"] for i in done]),
        "oldMAEAll59": mae([i["oldAbsErr"] for i in items]),
        "nVmLiterature": sum(1 for i in done if i["vmLiterature"]), "nNdLiterature": sum(1 for i in done if i["nDLiterature"]),
    }  # fmt: skip
    overall["adopt"] = bool(done) and overall["bMAE"] < overall["oldMAE"]
    # 分段（依 Bouteloup 估算值）
    counts = {b: sum(1 for i in done if p12.bin_of(i["b"]) == b) for b in p12.BINS}
    group = p12.merge_groups(counts)
    stats = {}
    for b in p12.BINS:
        members = [i for i in done if group[p12.bin_of(i["b"])] == group[b]]
        stats[b] = {"group": group[b], "n": len(members), "mae": mae([i["bAbsErr"] for i in members]), "max": max((i["bAbsErr"] for i in members), default=None),
                    "oldMae": mae([i["oldAbsErr"] for i in members])}  # fmt: skip
    high = [i for i in done if i["exp"] > 15]
    return {"nTest": len(items), "overall": overall, "counts": counts, "groups": group, "stats": stats,
            "expOver15": {"n": len(high), "meanUnder": mae([i["exp"] - i["b"] for i in high]), "oldMeanUnder": mae([i["exp"] - i["old"] for i in high])},
            "items": items}  # fmt: skip


def write_errors(res: dict) -> None:
    path = os.path.join(ROOT, "src", "data", "descriptor_test_errors.csv")
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(io.StringIO(f.read())))
    head, body = rows[0], rows[1:]
    new = []
    for b in p12.BINS:
        s = res["stats"][b]
        if not s["n"]:
            continue
        merged = "" if s["group"] == b and res["counts"][b] >= p12.MIN_N else f"；該段只有 {res['counts'][b]} 筆（< {p12.MIN_N}），併入相鄰段，共 {s['n']} 筆"
        new.append(["small", "dielectric_constant", f"bouteloup2019@{b}", "dielectric_fragments_bouteloup2019.csv（Bouteloup 2019 補充資料 Table S2–S4）", str(s["n"]), f"{s['mae']:.3g}",
                    f"{s['max']:.3g}", "", "採用（P8-13）",
                    f"任務 P8-13 報告（docs/reports/P8-13-結果.md）；engine/scripts/p8_13_bouteloup_check.py：P8-12 的 59 筆檢驗組中 Bouteloup 方法算得出的 {res['overall']['nComputed']} 筆，依 Bouteloup 估算值分段（{b}）{merged}"])  # fmt: skip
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
    print(json.dumps({k: res[k] for k in ("nTest", "overall", "counts", "groups", "stats", "expOver15")}, ensure_ascii=False, indent=1))
    if a.write:
        if not res["overall"]["adopt"]:
            print("未採用：不寫 descriptor_test_errors.csv")
        else:
            write_errors(res)
            print("已寫入 descriptor_test_errors.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
