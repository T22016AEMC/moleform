"""任務 P8-7：描述值校準與新舊方法比對（全部完成後只跑一次）。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_7_benchmark.py 輸出.json [--write-calibration] [--workers 6]
xtb 路徑由環境變數 MOLEFORM_XTB 指定（見 moleform_core/descriptors.find_xtb）。

流程：讀 src/data/benchmark_polymers.csv → 每個不同結構算描述值（xtb 與 RDKit 退路值同時保留）→ 依固定規則分組
（descriptor_models.split_rows）→ 只用校準組擬合（xtb、rdkit 兩個變體）→ 檢驗組每筆算舊方法（現有引擎模組，只讀呼叫）與新方法 →
統計。實測值只在預測完成後拿來相減（D02：文獻值，不是使用者數據）。
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import math
import os
import sys
import time

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptors as ds  # noqa: E402

# 半導體常用材料代表結構（只做涵蓋率與時間；沒有實測值，不比誤差）。結構為一般教科書的代表寫法。
# 任務 P8-8：依 DECISIONS D75 移除非公開材料，補上公開的代表溶劑與硬化劑。
COVERAGE = [
    ("溶劑：環己酮", "O=C1CCCCC1"),
    ("溶劑：N-甲基吡咯烷酮", "CN1CCCC1=O"),
    ("硬化劑：4,4'-二胺基二苯碸", "Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1"),
    ("環氧：DGEBA", "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"),
    ("酚醛：苯酚酚醛單元", "*Cc1cc(*)ccc1O"),
    ("聚醯亞胺：PMDA–ODA", "*N1C(=O)c2cc3c(cc2C1=O)C(=O)N(c1ccc(Oc2ccc(*)cc2)cc1)C3=O"),
    ("SBI：四羥基螺二茚滿", "CC1(C)CC2(CC(C)(C)c3cc(O)c(O)cc32)c2cc(O)c(O)cc21"),
    ("茀類：雙酚茀", "Oc1ccc(C2(c3ccc(O)cc3)c3ccccc3-c3ccccc32)cc1"),
    ("聚矽氧：PDMS 單元", "*O[Si](C)(C)*"),
    ("丙烯酸：PMMA 單元", "*CC(*)(C)C(=O)OC"),
    ("丙烯酸：2-甲基-2-金剛烷基甲基丙烯酸酯單元", "*CC(*)(C)C(=O)OC1(C)C2CC3CC(C2)CC1C3"),
]

LABEL = {"tg": "Tg（K）", "density": "密度（g/cm³）", "refractive_index": "折射率", "dielectric_constant": "介電常數", "solubility_parameter": "溶解度參數（MPa½）"}


def _work(smiles: str) -> tuple[str, dict | None, str | None]:
    try:
        return smiles, ds.compute_descriptors(smiles, use_xtb=True, use_cache=True, xtb_threads=2), None
    except Exception as e:  # noqa: BLE001
        return smiles, None, f"{type(e).__name__}: {e}"


def old_method(prop: str, smiles: str) -> tuple[float | None, str]:
    """現有引擎模組（只讀呼叫，不改）。回傳（值, 說明）。任務 P8-8：書的基團比對改用固定寫法（book_writing），結果與輸入寫法無關。"""
    from moleform_core import book_writing as bw
    from moleform_core import dielectric as _dielectric
    from moleform_core import hsp as _hsp
    from moleform_core import tg as _tg
    from moleform_core import vm as _vm

    class _W:
        def __init__(self, mod, names):
            for n in names:
                setattr(self, n, (lambda f: lambda s, *a: bw.with_rewrites(f, s, *a))(getattr(mod, n)))

    tg = _W(_tg, ["compute_tg"])
    vm = _W(_vm, ["compute_molar_volume_density"])
    dielectric = _W(_dielectric, ["compute_refraction", "compute_dielectric"])
    from moleform_core import method_resolve as _mr

    class _H:
        compute_hsp = staticmethod(_mr.book_hsp)

    hsp = _H()

    try:
        if prop == "tg":
            r = tg.compute_tg(smiles)
            return (r["tgK"], "Yg 基團加成") if r["status"] not in ("missing", "invalid") and math.isfinite(r.get("tgK", float("nan"))) else (None, r["status"])
        if prop in ("density", "refractive_index"):
            r = vm.compute_molar_volume_density(smiles)
            am = r.get("amorphous") if r["status"] not in ("missing", "invalid", "unsupported") else None
            if am is None:
                return None, f"Vm：{r['status']}"
            if prop == "density":
                return am["density"], "Vm 基團加成"
            rr = dielectric.compute_refraction(smiles)
            if rr["status"] != "ok":
                return None, f"ΣR：{rr['status']}"
            x = rr["sumR"] / am["vm"]
            return math.sqrt((1 + 2 * x) / (1 - x)), "Lorentz–Lorenz：ΣR（Table 10.4）÷ Va（式 10.14）"
        if prop == "dielectric_constant":
            r = dielectric.compute_dielectric(smiles)
            return (r["epsPrimary"], "P_V 基團加成（式 11.8）") if r["status"] == "ok" else (None, r["status"])
        if prop == "solubility_parameter":
            r = hsp.compute_hsp(smiles)
            v = r["quantities"]["delta"]["value"] if r.get("quantities") else None
            return (v, "Hoftyzer–Van Krevelen") if v is not None else (None, r["status"])
    except Exception as e:  # noqa: BLE001
        return None, f"例外：{type(e).__name__}"
    return None, "?"


def stats(pairs: list[tuple[float, float]]) -> dict:
    if not pairs:
        return {"n": 0}
    err = [p - y for y, p in pairs]
    return {
        "n": len(pairs),
        "mae": sum(abs(e) for e in err) / len(err),
        "maxAbs": max(abs(e) for e in err),
        "bias": sum(err) / len(err),
        "r2": dm.r2([y for y, _ in pairs], [p for _, p in pairs]) if len(pairs) > 2 else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write-calibration", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--descriptors-only", action="store_true", help="只算描述值（寫入快取），不擬合、不比對")
    a = ap.parse_args()

    rows = dm.load_benchmark()
    props = list(dm.PROPERTIES)
    smiles_all = sorted({r["重複單元 SMILES"] for p in props for r in dm.accepted(rows, p)} | {s for _, s in COVERAGE})
    t0 = time.monotonic()
    desc: dict[str, dict] = {}
    errors: dict[str, str] = {}
    with cf.ProcessPoolExecutor(max_workers=a.workers) as ex:
        for smi, res, err in ex.map(_work, smiles_all):
            if res is not None:
                desc[smi] = res
            else:
                errors[smi] = err or "?"
    wall = time.monotonic() - t0
    print(f"描述值：{len(desc)}／{len(smiles_all)} 個結構，牆鐘 {wall:.0f} 秒；錯誤 {len(errors)}", flush=True)
    if a.descriptors_only:
        no_xtb = {s: desc[s]["xtb"]["reason"] for s in desc if not desc[s]["xtb"]["used"]}
        print(json.dumps({"errors": errors, "noXtb": no_xtb}, ensure_ascii=False, indent=1))
        return 0

    # 擬合（只用校準組；順序：密度 → 折射率 → 介電，Tg、δ 獨立）
    coefs: dict[str, dict[str, dict[str, float]]] = {v: {} for v in dm.VARIANTS}
    fitinfo: dict[str, dict[str, dict]] = {v: {} for v in dm.VARIANTS}
    split = {p: dm.split_rows(dm.accepted(rows, p)) for p in props}
    for v in dm.VARIANTS:
        for p in props:
            calib = [r for r in split[p][0] if r["重複單元 SMILES"] in desc and (v == "rdkit" or desc[r["重複單元 SMILES"]]["methods"]["polarizability"] == "xtb")]
            feats = [dm.base_features(desc[r["重複單元 SMILES"]], v) for r in calib]
            ys = [float(r["採用值"]) for r in calib]
            c, r2c = dm.fit(p, feats, ys, coefs[v])
            coefs[v][p] = c
            fitinfo[v][p] = {"n": len(calib), "r2": r2c}

    if a.write_calibration:
        path = os.path.join(ENGINE_DIR, "..", "src", "data", dm.CALIBRATION_FILE)
        src = "任務 P8-7：以 src/data/benchmark_polymers.csv 的校準組（van Krevelen & te Nijenhuis 2009 實測值表）最小平方法擬合；描述值見 docs/MODELS.md"
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(dm.CALIBRATION_COLUMNS)
            for v in dm.VARIANTS:
                for p in props:
                    for name, label in dm.TERMS[p]:
                        w.writerow([p, v, name, f"{coefs[v][p][name]:.6g}", label, fitinfo[v][p]["n"], f"{fitinfo[v][p]['r2']:.4f}", src, "pending"])

    # 檢驗
    results: dict[str, dict] = {}
    for p in props:
        test = split[p][1]
        both, only_new, only_old, details = {v: [] for v in dm.VARIANTS}, {v: [] for v in dm.VARIANTS}, [], []
        n_old = n_new = {v: 0 for v in dm.VARIANTS}
        n_old = 0
        n_new = {v: 0 for v in dm.VARIANTS}
        for r in test:
            smi, y = r["重複單元 SMILES"], float(r["採用值"])
            old, why = old_method(p, smi)
            row = {"名稱": r["名稱"], "smiles": smi, "實測": y, "舊": old, "舊說明": why}
            if old is not None:
                n_old += 1
            for v in dm.VARIANTS:
                new = None
                if smi in desc and (v == "rdkit" or desc[smi]["methods"]["polarizability"] == "xtb"):
                    new = dm.predict(p, dm.base_features(desc[smi], v), coefs[v])
                    n_new[v] += 1
                row[f"新_{v}"] = new
                if new is not None and old is not None:
                    both[v].append((y, new))
                elif new is not None:
                    only_new[v].append((y, new))
            if old is not None:
                only_old.append((y, old))
            details.append(row)
        old_pairs = [(d["實測"], d["舊"]) for d in details if d["舊"] is not None and d["新_xtb"] is not None]
        results[p] = {
            "nTest": len(test),
            "nCalib": len(split[p][0]),
            "oldCovered": n_old,
            "newCovered": n_new,
            "oldOnBoth": stats(old_pairs),
            "newOnBoth": {v: stats(both[v]) for v in dm.VARIANTS},
            "newOnlyNew": {v: stats(only_new[v]) for v in dm.VARIANTS},
            "newAll": {v: stats(both[v] + only_new[v]) for v in dm.VARIANTS},
            "details": details,
        }

    coverage = []
    for name, smi in COVERAGE:
        d = desc.get(smi)
        coverage.append({
            "名稱": name, "smiles": smi,
            "舊": {p: old_method(p, smi)[0] is not None for p in props},
            "新": d is not None,
            "xtb": d["xtb"]["used"] if d else None,
            "秒": d["timings"]["totalSeconds"] if d else None,
            "新值": dm.predict_all(d, coefs) if d else None,
        })  # fmt: skip

    timing = sorted(((s, desc[s]["timings"]["totalSeconds"], desc[s]["xtb"]["used"]) for s in desc), key=lambda t: -t[1])
    out = {
        "wallSeconds": wall, "errors": errors, "coefs": coefs, "fit": fitinfo, "results": results, "coverage": coverage,
        "timing": {"n": len(timing), "max": timing[:10], "median": timing[len(timing) // 2][1] if timing else None,
                   "xtbFailed": [s for s, _, u in timing if not u], "all": timing},
        "descriptors": {s: {k: q["value"] for k, q in desc[s]["descriptors"].items()} | {"methods": desc[s]["methods"], "xtbReason": desc[s]["xtb"]["reason"]} for s in desc},
    }  # fmt: skip
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)
    for p in props:
        rr = results[p]
        print(LABEL[p], "檢驗", rr["nTest"], "舊算得出", rr["oldCovered"], "新", rr["newCovered"], "舊", rr["oldOnBoth"], "新xtb(兩者都有)", rr["newOnBoth"]["xtb"], "新xtb(全部)", rr["newAll"]["xtb"], "新rdkit(全部)", rr["newAll"]["rdkit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
