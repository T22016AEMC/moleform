"""任務 P8-8：小分子校準、HSP 三分量校準、聚合物介電常數補資料後重新校準（各只比一次）。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_8_calibration.py 輸出.json [--write] [--workers 6]
xtb 路徑由環境變數 MOLEFORM_XTB 指定。--write 才寫入 src/data/descriptor_calibration_p8_8.csv 與 descriptor_test_errors.csv。

分組規則（事先固定，與 P8-7 相同）：每個物性的可採用列依（名稱小寫, SMILES）排序，第 4、8、12… 筆為檢驗組。
- 小分子（src/data/small_molecule_benchmark.csv）：密度、總 δ 用 Hansen 2007；折射率、介電常數用 Burdick & Jackson 表。
  變體 small-xtb、small-rdkit；關係式與聚合物相同（descriptor_models），只用小分子校準組擬合。
- HSP 三分量（只用不含 xtb 的描述值，D74 補註）：用 Hansen 小分子的校準組擬合
  δD² ＝ c0 ＋ c1·(n²−1)/(n²+2)（n 為新方法的折射率）；δP ＝ s·37.4·μ/V^½（Hansen 2007 式 1.13，s 校正 RDKit 偶極矩的尺度）；
  δH ＝ √max(0, δ² − δD² − δP²)。
- 介電常數（聚合物）：van Krevelen 2009 的列（P8-7）＋ src/data/polymer_dielectric_literature.csv 的採用列；
  同一結構兩邊都有時取書（事先定的順序），合併後依同一規則分組，重新擬合 g。
判定（事先定）：小分子某物性的檢驗平均絕對誤差 ≤ P8-7 聚合物檢驗誤差（同變體）時，該物性改標「小分子校準」。
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from rdkit import Chem  # noqa: E402

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptors as ds  # noqa: E402
from moleform_core.csv_reader import parse_csv  # noqa: E402
from moleform_core.tables import read_data_file  # noqa: E402

DATA = os.path.join(ENGINE_DIR, "..", "src", "data")
SMALL_PROPS = ("density", "refractive_index", "dielectric_constant", "solubility_parameter")
P87_TEST_MAE = {  # P8-7 報告的聚合物檢驗平均絕對誤差（判定標準，事先定）
    ("density", "xtb"): 0.022, ("density", "rdkit"): 0.022, ("refractive_index", "xtb"): 0.012, ("refractive_index", "rdkit"): 0.011,
    ("dielectric_constant", "xtb"): 0.37, ("dielectric_constant", "rdkit"): 0.38, ("solubility_parameter", "xtb"): 2.6, ("solubility_parameter", "rdkit"): 2.0,
}


def table(name: str) -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(name))
    return [dict(zip(recs[0], r)) for r in recs[1:] if len(r) == len(recs[0])]


def _work(smiles: str):
    try:
        return smiles, ds.compute_descriptors(smiles, use_xtb=True, use_cache=True, xtb_threads=2), None
    except Exception as e:  # noqa: BLE001
        return smiles, None, f"{type(e).__name__}: {e}"


def stats(pairs):
    if not pairs:
        return {"n": 0}
    err = [p - y for y, p in pairs]
    return {"n": len(pairs), "mae": sum(abs(e) for e in err) / len(err), "maxAbs": max(abs(e) for e in err), "bias": sum(err) / len(err),
            "r2": dm.r2([y for y, _ in pairs], [p for _, p in pairs]) if len(pairs) > 2 else None}


def key_rows(rows, smiles_key="SMILES"):
    return [{**r, "重複單元 SMILES": r[smiles_key]} for r in rows]


def canon(s: str) -> str:
    return Chem.MolToSmiles(Chem.MolFromSmiles(s))


def hsp_features(f, n, rho, mu2):
    vm = f["M"] / rho
    r = (n * n - 1) / (n * n + 2)
    return r, 37.4 * math.sqrt(max(mu2, 0.0)) / math.sqrt(vm)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()

    small = [r for r in table("small_molecule_benchmark.csv") if r["採用"] == "是"]
    lit = [r for r in table("polymer_dielectric_literature.csv") if r["採用"] == "是"]
    bench = dm.load_benchmark()
    vk_eps = dm.accepted(bench, "dielectric_constant")
    vk_keys = {canon(r["重複單元 SMILES"]) for r in vk_eps}
    lit_rows = []
    lit_dup = []
    for r in lit:
        (lit_dup if canon(r["重複單元 SMILES"]) in vk_keys else lit_rows).append(r)
    eps_rows = vk_eps + lit_rows

    smiles_all = sorted({r["SMILES"] for r in small} | {r["重複單元 SMILES"] for r in eps_rows})
    desc, errors = {}, {}
    with cf.ProcessPoolExecutor(max_workers=a.workers) as ex:
        for smi, res, err in ex.map(_work, smiles_all):
            if res is not None:
                desc[smi] = res
            else:
                errors[smi] = err
    print(f"描述值 {len(desc)}／{len(smiles_all)}，錯誤 {len(errors)}", flush=True)

    base = dm.load_calibration()
    coefs: dict[str, dict[str, dict[str, float]]] = {}
    fitinfo: dict[str, dict[str, dict]] = {}
    results: dict[str, dict] = {}
    by_prop = {p: key_rows([r for r in small if r["物性"] == p]) for p in SMALL_PROPS}
    split = {p: dm.split_rows(by_prop[p]) for p in SMALL_PROPS}

    def usable(rows, v):
        return [r for r in rows if r["重複單元 SMILES"] in desc and (v == "rdkit" or desc[r["重複單元 SMILES"]]["methods"]["polarizability"] == "xtb")]

    # ---- 小分子變體
    for v in dm.VARIANTS:
        name = f"small-{v}"
        coefs[name], fitinfo[name] = {}, {}
        for p in SMALL_PROPS:
            calib = usable(split[p][0], v)
            feats = [dm.base_features(desc[r["重複單元 SMILES"]], v) for r in calib]
            c, r2c = dm.fit(p, feats, [float(r["採用值"]) for r in calib], coefs[name])
            coefs[name][p] = c
            fitinfo[name][p] = {"n": len(calib), "r2": r2c}
        for p in SMALL_PROPS:
            test = usable(split[p][1], v)
            pairs_new, pairs_poly, rows_out = [], [], []
            for r in test:
                f = dm.base_features(desc[r["重複單元 SMILES"]], v)
                y = float(r["採用值"])
                new = dm.predict(p, f, coefs[name])
                poly = dm.predict(p, f, base[v])  # 只用聚合物校準（P8-7）的值，供對照
                pairs_new.append((y, new))
                pairs_poly.append((y, poly))
                rows_out.append({"名稱": r["名稱"], "smiles": r["重複單元 SMILES"], "實測": y, "聚合物校準": poly, "小分子校準": new})
            st = stats(pairs_new)
            results.setdefault("small", {}).setdefault(p, {})[v] = {
                "nCalib": fitinfo[name][p]["n"], "nTest": len(test), "polymerCalibrated": stats(pairs_poly), "smallCalibrated": st,
                "pass": st.get("n", 0) > 0 and st["mae"] <= P87_TEST_MAE[(p, v)], "threshold": P87_TEST_MAE[(p, v)], "details": rows_out,
            }

    # ---- HSP 三分量（rdkit，小分子 Hansen）
    comp_rows = {p: key_rows([r for r in small if r["物性"] == p]) for p in ("hsp_d", "hsp_p", "hsp_h")}
    by_smiles = {}
    for p, rows in comp_rows.items():
        for r in rows:
            by_smiles.setdefault(r["重複單元 SMILES"], {"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"]})[p] = float(r["採用值"])
    total = {r["重複單元 SMILES"]: float(r["採用值"]) for r in by_prop["solubility_parameter"]}
    hrows = [r for r in by_smiles.values() if all(k in r for k in ("hsp_d", "hsp_p", "hsp_h")) and r["重複單元 SMILES"] in desc]
    hcal, htest = dm.split_rows(hrows)
    sm = coefs["small-rdkit"]

    def hsp_inputs(smi):
        f = dm.base_features(desc[smi], "rdkit")
        n = dm.predict("refractive_index", f, sm)
        rho = dm.predict("density", f, sm)
        d = dm.predict("solubility_parameter", f, sm)
        return hsp_features(f, n, rho, f["mu2"]) + (d,)

    import numpy as np

    X = np.array([[1.0, hsp_inputs(r["重複單元 SMILES"])[0]] for r in hcal])
    T = np.array([r["hsp_d"] ** 2 for r in hcal])
    (c0, c1), *_ = np.linalg.lstsq(X, T, rcond=None)
    bp = np.array([hsp_inputs(r["重複單元 SMILES"])[1] for r in hcal])
    yp = np.array([r["hsp_p"] for r in hcal])
    s = float((bp * yp).sum() / (bp * bp).sum())
    hcoef = {"dD_c0": float(c0), "dD_c1": float(c1), "dP_s": s}

    def hsp_predict(smi):
        rr, beer, d = hsp_inputs(smi)
        dd = math.sqrt(max(hcoef["dD_c0"] + hcoef["dD_c1"] * rr, 0.0))
        dp = hcoef["dP_s"] * beer
        dh2 = d * d - dd * dd - dp * dp
        return dd, dp, math.sqrt(max(dh2, 0.0)), d, dh2 < 0

    hdet, comp_pairs, ra_list, neg = [], {"hsp_d": [], "hsp_p": [], "hsp_h": []}, [], 0
    for r in htest:
        dd, dp, dh, d, clipped = hsp_predict(r["重複單元 SMILES"])
        neg += clipped
        comp_pairs["hsp_d"].append((r["hsp_d"], dd))
        comp_pairs["hsp_p"].append((r["hsp_p"], dp))
        comp_pairs["hsp_h"].append((r["hsp_h"], dh))
        ra = math.sqrt(4 * (dd - r["hsp_d"]) ** 2 + (dp - r["hsp_p"]) ** 2 + (dh - r["hsp_h"]) ** 2)
        ra_list.append(ra)
        hdet.append({"名稱": r["名稱"], "smiles": r["重複單元 SMILES"], "實測": [r["hsp_d"], r["hsp_p"], r["hsp_h"]], "新方法": [dd, dp, dh], "Ra": ra, "δH 取 0": clipped})
    results["hspComponents"] = {
        "nCalib": len(hcal), "nTest": len(htest), "coefs": hcoef, "stats": {k: stats(v) for k, v in comp_pairs.items()},
        "raMean": sum(ra_list) / len(ra_list), "raMax": max(ra_list), "clippedH": neg, "details": hdet,
    }

    # ---- 介電常數（聚合物）重新校準
    eps_calib, eps_test = dm.split_rows(eps_rows)
    coefs_eps = {}
    for v in dm.VARIANTS:
        calib = usable(eps_calib, v)
        feats = [dm.base_features(desc[r["重複單元 SMILES"]], v) for r in calib]
        c, r2c = dm.fit("dielectric_constant", feats, [float(r["採用值"]) for r in calib], base[v])
        coefs_eps[v] = c
        fitinfo.setdefault(v, {})["dielectric_constant"] = {"n": len(calib), "r2": r2c}
        test = usable(eps_test, v)
        new_c = {**base[v], "dielectric_constant": c}
        pairs_new, pairs_old, det = [], [], []
        for r in test:
            f = dm.base_features(desc[r["重複單元 SMILES"]], v)
            y = float(r["採用值"])
            pn, po = dm.predict("dielectric_constant", f, new_c), dm.predict("dielectric_constant", f, base[v])
            pairs_new.append((y, pn))
            pairs_old.append((y, po))
            det.append({"名稱": r["名稱"], "smiles": r["重複單元 SMILES"], "實測": y, "P8-7 係數": po, "重新校準": pn, "來源": "書" if r in vk_eps else "文獻"})
        results.setdefault("dielectric", {})[v] = {"nCalib": len(calib), "nTest": len(test), "g": c["g"], "oldG": base[v]["dielectric_constant"]["g"],
                                                   "p87Coef": stats(pairs_old), "refit": stats(pairs_new), "details": det}
    results["dielectricData"] = {"vk": len(vk_eps), "literatureAccepted": len(lit_rows), "literatureDuplicateOfBook": [r["名稱"] for r in lit_dup],
                                 "split": [len(eps_calib), len(eps_test)]}

    out = {"errors": errors, "coefs": {**coefs, "hsp-rdkit": hcoef, "dielectric": coefs_eps}, "fit": fitinfo, "results": results}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)

    if a.write:
        src_s = "任務 P8-8：以 src/data/small_molecule_benchmark.csv 的校準組（Hansen 2007 Table A.1；Burdick & Jackson 溶劑表）最小平方法擬合；關係式見 docs/MODELS.md"
        src_h = "任務 P8-8：以 small_molecule_benchmark.csv 的 Hansen 2007 Table A.1 校準組擬合 δD² ＝ c0 ＋ c1·r、δP ＝ s·37.4·μ/V^½（Hansen 2007 式 1.13）"
        src_e = "任務 P8-8：以 benchmark_polymers.csv（van Krevelen 2009）＋ polymer_dielectric_literature.csv 的校準組重新擬合；取代 descriptor_calibration.csv 的同一列"
        with open(os.path.join(DATA, "descriptor_calibration_p8_8.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(dm.CALIBRATION_COLUMNS)
            for v in dm.VARIANTS:
                for p in SMALL_PROPS:
                    for nm, label in dm.TERMS[p]:
                        w.writerow([p, f"small-{v}", nm, f"{coefs[f'small-{v}'][p][nm]:.6g}", label, fitinfo[f"small-{v}"][p]["n"], f"{fitinfo[f'small-{v}'][p]['r2']:.4f}", src_s, "pending"])
            for nm, label in (("dD_c0", "δD² 的截距（MPa）"), ("dD_c1", "δD² 對 (n²−1)/(n²+2) 的斜率（MPa）"), ("dP_s", "37.4·μ/V^½ 的尺度")):
                w.writerow(["hsp_components", "rdkit", nm, f"{hcoef[nm]:.6g}", label, len(hcal), "", src_h, "pending"])
            for v in dm.VARIANTS:
                w.writerow(["dielectric_constant", v, "g", f"{coefs_eps[v]['g']:.6g}", dm.TERMS["dielectric_constant"][0][1], fitinfo[v]["dielectric_constant"]["n"], f"{fitinfo[v]['dielectric_constant']['r2']:.4f}", src_e, "pending"])
        print("已寫入 descriptor_calibration_p8_8.csv")

    for p in SMALL_PROPS:
        for v in dm.VARIANTS:
            rr = results["small"][p][v]
            print("小分子", p, v, "校準", rr["nCalib"], "檢驗", rr["nTest"], "聚合物係數 MAE", round(rr["polymerCalibrated"].get("mae", float("nan")), 4), "小分子係數 MAE", round(rr["smallCalibrated"].get("mae", float("nan")), 4), "通過" if rr["pass"] else "未通過")
    hc = results["hspComponents"]
    print("HSP 三分量", hc["coefs"], {k: round(v["mae"], 3) for k, v in hc["stats"].items()}, "Ra 平均", round(hc["raMean"], 3), "δH 取 0", hc["clippedH"])
    for v in dm.VARIANTS:
        d = results["dielectric"][v]
        print("介電", v, "校準", d["nCalib"], "檢驗", d["nTest"], "g", round(d["oldG"], 4), "→", round(d["g"], 4), "MAE", round(d["p87Coef"]["mae"], 3), "→", round(d["refit"]["mae"], 3))
    print(results["dielectricData"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
