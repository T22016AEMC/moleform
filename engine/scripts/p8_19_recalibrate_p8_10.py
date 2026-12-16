"""任務 P8-19：描述值快取錯誤修正後，重新擬合 P8-10 受污染的係數（γd、γp、體積模數、剪切模數、Tm），並以正確描述值重算 P8-10 的 ±。

背景：P8-7 起描述值快取只用標準 SMILES 當鍵，同一結構的另一種寫法會讀到別的寫法算的值（3D 構象依輸入原子順序產生）。
P8-10 擬合時快取裡已有別的寫法，五組係數擬合到錯的描述值（kΘ、Td 不受影響，係數不變）。修法見 descriptors._cache_path。

規則（使用者 2026-12-16 決定）：擬合資料、式子、分組都不改（沿用 engine/scripts/p8_10_calibration.py 的 new_methods、book_errors）；
± 用原本的檢驗組重算。「變大」以超過比較基準 5 % 為準：新係數的檢驗誤差 > 1.05 ×（舊係數＋正確描述值的檢驗誤差）就停止、不寫檔。
書的方法沒有擬合，只重算 ±（有用到描述值的列：3D 凡德瓦體積、模數用的新方法密度、式 4.27 的單元質量）。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_19_recalibrate_p8_10.py docs/verification/p8-19-p8-10-重新校準.json [--write]
--write：只改 src/data/descriptor_calibration_p8_10.csv 中這五組的係數列（其他列原樣保留，含 td、td_bde），
以及 src/data/descriptor_test_errors.csv 中 P8-10 腳本與 P8-11 Girifalco–Good 腳本產生的列（數值有變的列在出處後加註）。
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import p8_10_calibration as c  # noqa: E402
import p8_11_gg_check as gg  # noqa: E402
from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptor_models_p8_10 as nm  # noqa: E402

PROPS = ("gamma_d", "gamma_p", "bulk_modulus", "shear_modulus", "tm")
WORSE_RATIO = 1.05
NOTE = "任務 P8-19：描述值快取錯誤修正後以正確描述值重新擬合（擬合資料、式子、分組不變；docs/reports/P8-19-結果.md）"
ERR_NOTE = "任務 P8-19：以正確描述值重算（快取錯誤修正；docs/reports/P8-19-結果.md）"
CAL_PATH = os.path.join(c.DATA, nm.CAL_FILE)
ERR_PATH = os.path.join(c.DATA, "descriptor_test_errors.csv")


def read_csv(path: str) -> tuple[str, list[list[str]]]:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    bom = "﻿" if text.startswith("﻿") else ""
    return bom, list(csv.reader(io.StringIO(text[len(bom):])))


def write_csv(path: str, bom: str, rows: list[list[str]]) -> None:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(bom + buf.getvalue())


def old_coefficients() -> dict[str, dict[str, float]]:
    _, rows = read_csv(CAL_PATH)
    out: dict[str, dict[str, float]] = {}
    for r in rows[1:]:
        if r[0] in PROPS and r[1] == nm.VARIANT:
            out.setdefault(r[0], {})[r[2]] = float(r[3])
    return out


def stored_errors() -> dict[tuple[str, str, str], list[str]]:
    _, rows = read_csv(ERR_PATH)
    return {(r[0], r[1], r[2]): r for r in rows[1:]}


def test_sets(measured, t87) -> dict[str, list[dict]]:
    sets: dict[str, list[dict]] = {}
    for r in t87:
        for prop in ("gamma_d", "gamma_p"):
            sets.setdefault(prop, []).append({"名稱": r["name_en"], "重複單元 SMILES": r["smiles_or_polymer"], "y": float(r[prop]), "id": r["id"]})
    for prop in ("bulk_modulus", "shear_modulus", "tm"):
        sets[prop] = [{"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"], "y": float(r["採用值"]), "id": r["id"]} for r in c.by_prop(measured, prop)]
    return sets


def test_stats(prop: str, rows: list[dict], coefs: dict[str, float]) -> dict:
    _, test = dm.split_rows(rows)
    return c.stats([(r["y"], nm.predict(prop, c.feats(r["重複單元 SMILES"]), coefs)) for r in test])


def error_rows(new_rep: dict, book: dict) -> dict[tuple[str, str, str], tuple[str, str, str]]:
    """P8-10 腳本 write_files 產生的列：鍵 →（筆數, 平均絕對誤差, 最大誤差），格式與該腳本相同。"""
    out = {}
    for prop in ("gamma_d", "gamma_p", "gamma", "bulk_modulus", "shear_modulus", "ktheta", "tm", "td"):
        s = new_rep.get(prop, {}).get("test", {})
        if s.get("n"):
            out[("polymer", prop, nm.VARIANT)] = (str(s["n"]), f"{s['mae']:.3g}", f"{s['maxAbs']:.3g}")
    for key, variant in (("surface_tension_parachor", "book"), ("cte_glassy", "book"), ("cte_rubbery", "book"), ("cte_glassy_tg", "book"),
                         ("cte_glassy_tg_3d", "rdkit"), ("vdw_3d", "rdkit"), ("tm", "book"), ("td", "book"), ("bulk_modulus", "book"),
                         ("shear_modulus", "book"), ("ktheta", "book")):
        s = book[key]["stats"]
        if s.get("n"):
            out[("polymer" if variant == "rdkit" else "book", key, variant)] = (str(s["n"]), f"{s['mae']:.3g}", f"{s['maxAbs']:.3g}")
    # P8-11 Girifalco–Good 的 ±（莫耳體積用到新方法密度，也受快取錯誤影響；格式同 p8_11_gg_check.write_errors）
    for k, s in gg.run()["stats"].items():
        if s["n"]:
            out[("interfacial", f"gg_{k}", "girifalco-good")] = (str(s["n"]), f"{s['mae']:.3g}", f"{s['max']:.3g}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    measured, t87 = c.load_measured(), c.load_table87()
    old = old_coefficients()
    stored = stored_errors()
    coefs, new_rep = c.new_methods(measured, t87)
    book = c.book_errors(measured)
    sets = test_sets(measured, t87)

    compare, worse = {}, []
    for prop in PROPS:
        st = stored[("polymer", prop, nm.VARIANT)]
        old_s = test_stats(prop, sets[prop], old[prop])
        new_s = new_rep[prop]["test"]
        compare[prop] = {"storedMae": float(st[5]), "storedMax": float(st[6]), "oldCoefCorrect": old_s, "newCoefCorrect": new_s,
                         "coefOld": old[prop], "coefNew": coefs[prop], "calibN": new_rep[prop]["calibN"], "r2Calib": new_rep[prop]["r2Calib"]}
        if new_s["mae"] > WORSE_RATIO * old_s["mae"]:
            worse.append(prop)
    rows_new = error_rows(new_rep, book)
    err_changes = {f"{k[0]}|{k[1]}|{k[2]}": {"before": stored[k][4:7] if k in stored else None, "after": list(v)} for k, v in rows_new.items()}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"compare": compare, "worse": worse, "errorRows": err_changes, "newMethods": new_rep, "book": book}, f, ensure_ascii=False, indent=1)
    for prop, v in compare.items():
        print(prop, "stored", v["storedMae"], "old+correct %.4g" % v["oldCoefCorrect"]["mae"], "new %.4g" % v["newCoefCorrect"]["mae"])
    for k, v in err_changes.items():
        if v["before"] != v["after"]:
            print("±", k, v["before"], "->", v["after"])
    if worse:
        print("檢驗誤差變大超過 5 %，不寫檔：", worse)
        return 1
    if a.write:
        bom, rows = read_csv(CAL_PATH)
        for r in rows[1:]:
            if r[0] in PROPS and r[1] == nm.VARIANT:
                rep = new_rep[r[0]]
                r[3], r[5], r[6] = f"{coefs[r[0]][r[2]]:.6g}", str(rep["calibN"]), f"{rep['r2Calib']:.4f}"
                if NOTE not in r[7]:
                    r[7] = f"{r[7]}；{NOTE}"
        write_csv(CAL_PATH, bom, rows)
        bom, rows = read_csv(ERR_PATH)
        for r in rows[1:]:
            k = (r[0], r[1], r[2])
            if k in rows_new and tuple(r[4:7]) != rows_new[k]:
                r[4], r[5], r[6] = rows_new[k]
                if ERR_NOTE not in r[9]:
                    r[9] = f"{r[9]}；{ERR_NOTE}"
        write_csv(ERR_PATH, bom, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
