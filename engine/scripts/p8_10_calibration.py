"""任務 P8-10：新方法校準與預估誤差（全部只跑一次，不依結果調整方法）。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_10_calibration.py docs/verification/p8-10-檢驗.json --write

資料：src/data/polymer_measured_p8_10.csv（書 Table 4.12、6.15、8.2、9.4、13.5、13.6、21.1，看圖謄錄）與
src/data/surface_energy.csv 的 Table 8.7 聚合物列（γ、γd、γp）。
- 新方法（descriptor_models_p8_10.py）：每個物性的可採用列依（名稱小寫, SMILES）排序，第 4、8、12… 筆為檢驗組（同 P8-7）；
  只用校準組擬合，檢驗組平均絕對誤差 ＝ 結果頁的 ±。實測資料少於 12 筆的物性不做。
- 書的方法：所有算得出的列都比（書的方法沒有擬合，不分組），平均絕對誤差 ＝ 結果頁的 ±。
--write：寫 src/data/descriptor_calibration_p8_10.csv，並把本卡的列加到 src/data/descriptor_test_errors.csv（同一鍵先刪再加）。
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(ENGINE_DIR)
sys.path.insert(0, ENGINE_DIR)

from moleform_core import cte as _cte  # noqa: E402
from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptor_models_p8_10 as nm  # noqa: E402
from moleform_core import method_resolve as mr  # noqa: E402
from moleform_core import modulus as _mod  # noqa: E402
from moleform_core import parachor as _par  # noqa: E402
from moleform_core import property_methods as pm  # noqa: E402
from moleform_core import td as _td  # noqa: E402
from moleform_core import tm as _tm  # noqa: E402
from moleform_core import viscosity as _visc  # noqa: E402
from moleform_core import vw as _vw  # noqa: E402

DATA = os.path.join(ROOT, "src", "data")
MIN_ROWS = 12
A3 = dm.A3_TO_CM3_MOL


def load_measured() -> list[dict[str, str]]:
    with open(os.path.join(DATA, "polymer_measured_p8_10.csv"), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["採用"] == "是"]


def load_table87() -> list[dict[str, str]]:
    with open(os.path.join(DATA, "surface_energy.csv"), encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r["table"] == "8.7" and r["kind"] == "polymer" and r["smiles_or_polymer"] and r["gamma_d"] and r["gamma_p"]]


_desc_cache: dict[str, dict] = {}


def feats(smiles: str) -> dict[str, float]:
    if smiles not in _desc_cache:
        _desc_cache[smiles] = pm.descriptors_for(smiles)
    return nm.features(_desc_cache[smiles], smiles)


def stats(pairs: list[tuple[float, float]], rel: bool = False) -> dict:
    if not pairs:
        return {"n": 0}
    err = [(p - y) / y * 100 if rel else p - y for y, p in pairs]
    return {"n": len(pairs), "mae": sum(abs(e) for e in err) / len(err), "maxAbs": max(abs(e) for e in err), "bias": sum(err) / len(err)}


def by_prop(rows: list[dict[str, str]], prop: str) -> list[dict[str, str]]:
    return [r for r in rows if r["物性"] == prop]


# ---------------------------------------------------------------- 新方法


def new_methods(measured: list[dict[str, str]], t87: list[dict[str, str]]) -> tuple[dict, dict]:
    sets: dict[str, list[dict]] = {}
    for r in t87:
        for prop, col in (("gamma_d", "gamma_d"), ("gamma_p", "gamma_p")):
            sets.setdefault(prop, []).append({"名稱": r["name_en"], "重複單元 SMILES": r["smiles_or_polymer"], "y": float(r[col]), "id": r["id"]})
    for prop in ("bulk_modulus", "shear_modulus", "ktheta", "tm", "td"):
        sets[prop] = [{"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"], "y": float(r["採用值"]), "id": r["id"]} for r in by_prop(measured, prop)]
    coefs: dict[str, dict[str, float]] = {}
    report: dict[str, dict] = {}
    test_pred: dict[str, dict[str, float]] = {}
    for prop, rows in sets.items():
        if len(rows) < MIN_ROWS:
            report[prop] = {"skipped": f"實測資料 {len(rows)} 筆，少於 {MIN_ROWS} 筆"}
            continue
        calib, test = dm.split_rows(rows)
        fc = [feats(r["重複單元 SMILES"]) for r in calib]
        coefs[prop] = nm.fit(prop, fc, [r["y"] for r in calib])
        pairs, detail = [], []
        for r in test:
            p = nm.predict(prop, feats(r["重複單元 SMILES"]), coefs[prop])
            pairs.append((r["y"], p))
            detail.append({"id": r["id"], "name": r["名稱"], "exp": r["y"], "pred": p})
            test_pred.setdefault(prop, {})[r["id"]] = p
        calib_pairs = [(r["y"], nm.predict(prop, f, coefs[prop])) for r, f in zip(calib, fc)]
        report[prop] = {"calibN": len(calib), "test": stats(pairs), "calibFit": stats(calib_pairs), "testRows": detail,
                        "r2Calib": dm.r2([y for y, _ in calib_pairs], [p for _, p in calib_pairs])}
    # γ ＝ γd ＋ γp：同一組檢驗列（Table 8.7 的同一列，分組依名稱與 SMILES，兩個分量分組相同）
    if "gamma_d" in coefs and "gamma_p" in coefs:
        pairs = []
        for r in t87:
            rid = r["id"]
            if rid in test_pred.get("gamma_d", {}) and rid in test_pred.get("gamma_p", {}):
                pairs.append((float(r["gamma_d"]) + float(r["gamma_p"]), test_pred["gamma_d"][rid] + test_pred["gamma_p"][rid]))
        report["gamma"] = {"test": stats(pairs), "note": "γ ＝ γd ＋ γp；實測值為 Table 8.7 的 γd ＋ γp"}
    return coefs, report


# ---------------------------------------------------------------- 書的方法


def book_errors(measured: list[dict[str, str]]) -> dict:
    out: dict[str, dict] = {}
    # 表面張力（Parachor，Table 8.2）：比三組最小值與最大值的中點（結果頁顯示這兩個）
    pairs, rows_d = [], []
    for r in by_prop(measured, "surface_tension"):
        res = _par.compute_surface_tension(r["重複單元 SMILES"])
        q = res.get("quantities", {})
        if res.get("status") == "ok":
            mid = (q["gammaMin"]["value"] + q["gammaMax"]["value"]) / 2
            pairs.append((float(r["採用值"]), mid))
            rows_d.append({"name": r["名稱"], "exp": float(r["採用值"]), "min": q["gammaMin"]["value"], "max": q["gammaMax"]["value"]})
    out["surface_tension_parachor"] = {"stats": stats(pairs), "rows": rows_d, "compare": "三組 Parachor 最小值與最大值的中點"}

    # 凡德瓦體積：3D（RDKit）與書的 VW 模組 對 Table 4.12 的表列 VW
    p3d, pbook = [], []
    for r in by_prop(measured, "vw_table"):
        y = float(r["採用值"])
        try:
            v3 = feats(r["重複單元 SMILES"])["VwM"]
            p3d.append((y, v3))
        except Exception:  # noqa: BLE001
            pass
        b = _vw.compute_vdw_volume(r["重複單元 SMILES"])
        if b.get("status") == "ok":
            pbook.append((y, b["vw"]))
    out["vdw_3d"] = {"stats": stats(p3d), "statsRel": stats(p3d, rel=True)}
    out["vdw_book"] = {"stats": stats(pbook)}

    # 熱膨脹：E_g、E_l（書式 4.17、4.18，以書的 VW）對 Table 4.12；以相對誤差（%）表示，α ＝ E/V 的相對誤差與 E 相同
    eg_pairs, el_pairs = [], []
    for prop, pairs_ in (("cte_Eg", eg_pairs), ("cte_El", el_pairs)):
        for r in by_prop(measured, prop):
            b = _vw.compute_vdw_volume(r["重複單元 SMILES"])
            if b.get("status") != "ok":
                continue
            coef = _cte.CTE_EG if prop == "cte_Eg" else _cte.CTE_EL
            pairs_.append((float(r["採用值"]) * 1e-4, coef * b["vw"]))
    out["cte_glassy"] = {"stats": stats(eg_pairs, rel=True), "unit": "%", "compare": "E_g ＝ 0.45×10⁻³·VW（式 4.18）對 Eg exp."}
    out["cte_rubbery"] = {"stats": stats(el_pairs, rel=True), "unit": "%", "compare": "E_l ＝ 1.00×10⁻³·VW（式 4.17）對 El exp."}
    # 式 4.27（玻璃態 α 由 Tg）：α_g,exp ＝ Eg exp. × ρ ÷ M（ρ、Eg 皆 Table 4.12）
    rho = {r["重複單元 SMILES"]: float(r["採用值"]) for r in by_prop(measured, "density_412")}
    book_tg_pairs, d3_pairs = [], []
    for r in by_prop(measured, "cte_Eg"):
        smi = r["重複單元 SMILES"]
        if smi not in rho:
            continue
        f = feats(smi)
        a_exp = float(r["採用值"]) * 1e-4 * rho[smi] / f["M"]
        tg = mr.resolve_tg({"smiles": smi})
        if tg["value"] is None:
            continue
        b = _vw.compute_vdw_volume(smi)
        if b.get("status") == "ok":
            book_tg_pairs.append((a_exp, _cte.glass_alpha_from_tg(b["vw"], tg["value"])["alpha"]))
        d3_pairs.append((a_exp, _cte.glass_alpha_from_tg(f["VwM"], tg["value"])["alpha"]))
    out["cte_glassy_tg"] = {"stats": stats(book_tg_pairs, rel=True), "unit": "%", "compare": "式 4.27（書的 VW、成分 Tg）對 Eg exp.·ρ/M"}
    out["cte_glassy_tg_3d"] = {"stats": stats(d3_pairs, rel=True), "unit": "%", "compare": "式 4.27（3D 凡德瓦體積、成分 Tg）對 Eg exp.·ρ/M"}

    # Tm、Td（書的 Ym、Yd 基團加成，與引擎 /tm、/td 同一呼叫）
    for prop, fn, key in (("tm", _tm.compute_tm, "tmK"), ("td", _td.compute_td, "tdK")):
        pairs = []
        for r in by_prop(measured, prop):
            res = fn(r["重複單元 SMILES"])
            if res.get("status") == "ok" and math.isfinite(res[key]):
                pairs.append((float(r["採用值"]), res[key]))
        out[prop] = {"stats": stats(pairs)}

    # 模數（與引擎 /modulus 同：V 用新方法的密度）
    for prop, key in (("bulk_modulus", "bulkModulus"), ("shear_modulus", "shearModulus")):
        pairs = []
        for r in by_prop(measured, prop):
            smi = r["重複單元 SMILES"]
            dens = pm.new_quantity(pm.predict_unit(smi), "density")["value"]
            res = _mod.compute_modulus(smi, dens, None)
            v = res.get(key, {}).get("value") if res.get("status") != "invalid" else None
            if v is not None:
                pairs.append((float(r["採用值"]), v))
        out[prop] = {"stats": stats(pairs)}

    # KΘ（書式 9.42 與 Table 9.3）
    pairs = []
    for r in by_prop(measured, "ktheta"):
        res = _visc.compute_theta(r["重複單元 SMILES"])
        if res.get("status") == "ok":
            pairs.append((float(r["採用值"]), res["quantities"]["kTheta"]["value"]))
    out["ktheta"] = {"stats": stats(pairs)}
    return out


# ---------------------------------------------------------------- 輸出


SRC_NEW = "任務 P8-10：以 src/data/polymer_measured_p8_10.csv 或 surface_energy.csv（van Krevelen 2009 實測表）的校準組最小平方法擬合；關係式見 docs/MODELS.md"
TABLE_OF = {"gamma_d": "Table 8.7", "gamma_p": "Table 8.7", "gamma": "Table 8.7", "bulk_modulus": "Table 13.6", "shear_modulus": "Table 13.5",
            "ktheta": "Table 9.4", "tm": "Table 6.15", "td": "Table 21.1"}


def write_files(coefs: dict, new_rep: dict, book: dict) -> None:
    cal_path = os.path.join(DATA, nm.CAL_FILE)
    with open(cal_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(dm.CALIBRATION_COLUMNS)
        for prop, c in coefs.items():
            rep = new_rep[prop]
            for name, label in nm.TERMS[prop]:
                w.writerow([prop, nm.VARIANT, name, f"{c[name]:.6g}", label, rep["calibN"], f"{rep['r2Calib']:.4f}", SRC_NEW, "pending"])
    err_path = os.path.join(DATA, "descriptor_test_errors.csv")
    with open(err_path, encoding="utf-8-sig") as f:
        text = f.read()
    rows = list(csv.reader(io.StringIO(text)))
    head, body = rows[0], rows[1:]
    new_rows: list[list[str]] = []
    for prop in ("gamma_d", "gamma_p", "gamma", "bulk_modulus", "shear_modulus", "ktheta", "tm", "td"):
        rep = new_rep.get(prop)
        if not rep or "test" not in rep or not rep["test"].get("n"):
            continue
        s = rep["test"]
        new_rows.append(["polymer", prop, nm.VARIANT, nm.CAL_FILE, str(s["n"]), f"{s['mae']:.3g}", f"{s['maxAbs']:.3g}", nm.UNITS[prop], "",
                         f"任務 P8-10 報告（docs/reports/P8-10-結果.md）；engine/scripts/p8_10_calibration.py 檢驗組；van Krevelen 2009 {TABLE_OF[prop]}"])
    book_map = [
        ("surface_tension_parachor", "book", "mN/m", "Table 8.2（γS observed）"), ("cte_glassy", "book", "%", "Table 4.12（Eg exp.）"),
        ("cte_rubbery", "book", "%", "Table 4.12（El exp.）"), ("cte_glassy_tg", "book", "%", "Table 4.12（Eg exp.·ρ/M）"),
        ("cte_glassy_tg_3d", "rdkit", "%", "Table 4.12（Eg exp.·ρ/M）"), ("vdw_3d", "rdkit", "cm³/mol", "Table 4.12（VW 表列值）"),
        ("tm", "book", "K", "Table 6.15"), ("td", "book", "K", "Table 21.1"), ("bulk_modulus", "book", "GPa", "Table 13.6"),
        ("shear_modulus", "book", "GPa", "Table 13.5"), ("ktheta", "book", "cm³·mol^½/g^(3/2)", "Table 9.4"),
    ]
    for key, variant, unit, table in book_map:
        s = book[key]["stats"]
        if not s.get("n"):
            continue
        target = "polymer" if variant == "rdkit" else "book"
        new_rows.append([target, key, variant, "書的方法" if variant == "book" else "RDKit 3D", str(s["n"]), f"{s['mae']:.3g}", f"{s['maxAbs']:.3g}", unit, "",
                         f"任務 P8-10 報告（docs/reports/P8-10-結果.md）；engine/scripts/p8_10_calibration.py：書的方法算得出的全部列；van Krevelen 2009 {table}"])
    keys = {(r[0], r[1], r[2]) for r in new_rows}
    body = [r for r in body if (r[0], r[1], r[2]) not in keys] + new_rows
    with open(err_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(body)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    measured = load_measured()
    t87 = load_table87()
    coefs, new_rep = new_methods(measured, t87)
    book = book_errors(measured)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"newMethods": new_rep, "coefficients": coefs, "book": book}, f, ensure_ascii=False, indent=1)
    for k, v in new_rep.items():
        print("new", k, v.get("test", v.get("skipped")))
    for k, v in book.items():
        print("book", k, v["stats"], v.get("statsRel", ""))
    if a.write:
        write_files(coefs, new_rep, book)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
