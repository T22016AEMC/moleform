"""任務 P8-9 的檢驗（只跑一次，數字寫進報告與 src/data/descriptor_test_errors.csv）。

1. SP2008（hsp_sp2008.py）對 small_molecule_benchmark.csv 的 Hansen 2007 三分量（P8-8 謄錄的 79 個分子）：
   全部可算的分子，以及 P8-8 的同一檢驗組（22 筆，descriptor_models.split_rows），平均絕對誤差。
2. 書 Table 7.8 有 SMILES 的聚合物：SP2008、書的 Hoftyzer–Van Krevelen、δD 由折射率換算 三者的平均絕對誤差。
3. 小分子係數（descriptor_calibration_p8_8.csv 的 small-rdkit／small-xtb）在 P8-8 檢驗組的密度、折射率、介電常數誤差
   （xtb 只用本機快取裡已有的 xtb 描述值）。
4. δD 由折射率換算在 P8-8 小分子檢驗組的誤差（使用者 2026-12-11 指定也要報告聚合物的值）。

用法：engine\\.venv\\Scripts\\python engine/scripts/p8_9_sp2008_check.py <輸出 json>
"""

from __future__ import annotations

import json
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from rdkit import Chem  # noqa: E402

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptors as ds  # noqa: E402
from moleform_core import hsp, hsp_sp2008 as sp  # noqa: E402
from moleform_core import method_resolve as mr  # noqa: E402
from moleform_core import property_methods as pm  # noqa: E402
from moleform_core.csv_reader import parse_csv  # noqa: E402
from moleform_core.tables import read_data_file  # noqa: E402

COMP = (("d", "hsp_d"), ("p", "hsp_p"), ("hb", "hsp_h"))


def table(name: str) -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(name))
    return [dict(zip(recs[0], r)) for r in recs[1:] if len(r) == len(recs[0])]


def stats(pairs: list[tuple[float, float]]) -> dict:
    if not pairs:
        return {"n": 0}
    err = [abs(p - y) for y, p in pairs]
    return {"n": len(pairs), "mae": sum(err) / len(err), "max": max(err)}


def main() -> int:
    out_path = sys.argv[1]
    small = [r for r in table("small_molecule_benchmark.csv") if r["採用"] == "是"]
    by_smiles: dict[str, dict] = {}
    for r in small:
        if r["物性"] in ("hsp_d", "hsp_p", "hsp_h", "solubility_parameter"):
            by_smiles.setdefault(r["SMILES"], {"名稱": r["名稱"], "重複單元 SMILES": r["SMILES"]})[r["物性"]] = float(r["採用值"])
    hrows = [r for r in by_smiles.values() if all(k in r for k in ("hsp_d", "hsp_p", "hsp_h"))]
    _cal, htest = dm.split_rows(hrows)
    test_keys = {r["重複單元 SMILES"] for r in htest}

    res: dict = {"small": {}, "polymer": {}, "coef": {}}
    # ---- 1. SP2008 小分子
    detail = []
    pure = {c: [] for c, _ in COMP} | {"total": []}
    pure_test = {c: [] for c, _ in COMP} | {"total": []}
    rule = {c: [] for c, _ in COMP} | {"total": []}
    rule_test = {c: [] for c, _ in COMP} | {"total": []}
    not_cov = []
    for r in sorted(hrows, key=lambda x: x["名稱"]):
        smi = r["重複單元 SMILES"]
        exp = {"d": r["hsp_d"], "p": r["hsp_p"], "hb": r["hsp_h"]}
        exp["total"] = math.sqrt(sum(v * v for v in exp.values()))
        s = sp.compute(smi)
        u = mr.sp2008_unit(smi)
        intest = smi in test_keys
        for c in ("d", "p", "hb", "total"):
            if s["values"][c] is not None:
                pure[c].append((exp[c], s["values"][c]))
                if intest:
                    pure_test[c].append((exp[c], s["values"][c]))
            if u["status"] == "ok":
                rule[c].append((exp[c], u["values"][c]))
                if intest:
                    rule_test[c].append((exp[c], u["values"][c]))
        if s["status"] == "missing":
            not_cov.append({"名稱": r["名稱"], "smiles": smi, "reason": s["reason"]})
        detail.append({"名稱": r["名稱"], "smiles": smi, "test": intest, "exp": exp, "sp2008": s["values"], "rule": u["values"] if u["status"] == "ok" else None,
                       "dFromN": u["dFromN"] is not None if u["status"] == "ok" else None, "groups": s.get("groupsText")})
    res["small"]["n"] = len(hrows)
    res["small"]["sp2008"] = {c: stats(v) for c, v in pure.items()}
    res["small"]["sp2008Test22"] = {c: stats(v) for c, v in pure_test.items()}
    res["small"]["withDFromN"] = {c: stats(v) for c, v in rule.items()}
    res["small"]["withDFromNTest22"] = {c: stats(v) for c, v in rule_test.items()}
    res["small"]["notCovered"] = not_cov
    res["small"]["detail"] = detail

    # ---- 4. δD 由折射率換算（小分子檢驗組）
    dd_pairs = []
    for r in htest:
        dd_pairs.append((r["hsp_d"], pm.delta_d_from_n(r["重複單元 SMILES"])["value"]))
    res["small"]["dFromNTest22"] = stats(dd_pairs)

    # ---- 2. 聚合物（書 Table 7.8）
    pd = []
    sp_p = {c: [] for c, _ in COMP} | {"total": []}
    bk_p = {c: [] for c, _ in COMP} | {"total": []}
    dn_p = []
    for row in hsp.load_hsp_polymers():
        exp = {"d": row.delta_d, "p": row.delta_p, "hb": row.delta_h, "total": math.sqrt(row.delta_d ** 2 + row.delta_p ** 2 + row.delta_h ** 2)}
        s = mr.sp2008_unit(row.smiles)
        b = mr.book_hsp(row.smiles)
        dn = pm.delta_d_from_n(row.smiles)["value"]
        dn_p.append((exp["d"], dn))
        bv = {c: (b["quantities"][k]["value"] if b.get("quantities") else None) for c, k in (("d", "deltaD"), ("p", "deltaP"), ("hb", "deltaH"), ("total", "delta"))}
        for c in ("d", "p", "hb", "total"):
            if s["status"] == "ok":
                sp_p[c].append((exp[c], s["values"][c]))
            if mr.hsp_score(b) == 4:
                bk_p[c].append((exp[c], bv[c]))
        pd.append({"name": row.name, "smiles": row.smiles, "exp": exp, "sp2008": s["values"] if s["status"] == "ok" else s.get("reason"),
                   "book": bv if mr.hsp_score(b) == 4 else None, "dFromN": dn, "spDFromN": s.get("dFromN") is not None})
    res["polymer"] = {"n": len(pd), "sp2008": {c: stats(v) for c, v in sp_p.items()}, "bookHvK": {c: stats(v) for c, v in bk_p.items()},
                      "dFromN": stats(dn_p), "detail": pd}

    # ---- 3. 小分子係數
    cal = pm.calibration()
    for prop in ("density", "refractive_index", "dielectric_constant"):
        rows = [{**r, "重複單元 SMILES": r["SMILES"]} for r in small if r["物性"] == prop]
        _c, test = dm.split_rows(rows)
        for v in ("rdkit", "xtb"):
            pairs = []
            for r in test:
                smi = r["SMILES"]
                if v == "rdkit":
                    d = ds.compute_descriptors(smi, use_xtb=False, use_cache=True)
                else:
                    d = ds.cache_get(Chem.MolToSmiles(Chem.MolFromSmiles(smi)), "xtb", smi)
                    if d is None:
                        continue
                f = dm.base_features(d, v)
                pairs.append((float(r["採用值"]), dm.predict(prop, f, cal[f"small-{v}"])))
            res["coef"][f"{prop}/{v}"] = {**stats(pairs), "nTest": len(test)}

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=float)

    def show(label, st):
        print(label, {k: (v["n"], round(v["mae"], 3), round(v["max"], 2)) if v.get("n") else (0,) for k, v in st.items()})

    print("小分子筆數", res["small"]["n"], "SP2008 算不出", len(not_cov))
    show("SP2008 小分子（全部可算）", res["small"]["sp2008"])
    show("SP2008 小分子（P8-8 檢驗組 22）", res["small"]["sp2008Test22"])
    show("SP2008＋δD 退路 小分子", res["small"]["withDFromN"])
    show("SP2008＋δD 退路 檢驗組", res["small"]["withDFromNTest22"])
    print("δD 由折射率（小分子檢驗組）", res["small"]["dFromNTest22"])
    show("SP2008 聚合物", res["polymer"]["sp2008"])
    show("書 HvK 聚合物", res["polymer"]["bookHvK"])
    print("δD 由折射率（聚合物）", res["polymer"]["dFromN"])
    for k, v in res["coef"].items():
        print("小分子係數", k, v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
