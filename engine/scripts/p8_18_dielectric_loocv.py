"""任務 P8-18 第 6 點：聚合物介電常數新方法（RDKit 3D 描述值＋文獻資料校準，P8-8 係數）的 ± 改用留一交叉驗證。只跑一次。

做法（事先定）：
- 資料與分組照 P8-8（engine/scripts/p8_8_calibration.py）：van Krevelen 2009 的列（benchmark_polymers.csv）＋ polymer_dielectric_literature.csv 的採用列
  （同一結構兩邊都有時取書），依 descriptor_models.split_rows 分組，取「校準組」的全部聚合物。
- 每次留一筆不擬合，用其餘的照 P8-8 同一式子（descriptor_models.fit，基準係數 load_calibration）擬合 g，再預測留下的那一筆；
  取所有留下的那一筆的平均絕對誤差當 ±。
- 只改 ±：不改 descriptor_calibration_p8_8.csv 的 g（估算值不變）。另用全部校準組重算一次 g 與表內的 g 對照（只記錄，不改 g）。
- 只算 rdkit 變體（介面只用 RDKit 描述值，D77（6））。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_18_dielectric_loocv.py 輸出.json [--write]
--write 才把結果寫進 src/data/descriptor_test_errors.csv 的 polymer,dielectric_constant,rdkit 列。

任務 P8-19：描述值快取錯誤修正後重跑（P8-18 當時用到快取裡別的寫法算的描述值，重算 g 才會是 3.227）。
另依估算值（留一預測）分成低介電（< 4）與高介電（≥ 4）兩組各算平均絕對誤差；任一組少於 6 筆時維持單一 ±（事先定的規則）。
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

from rdkit import Chem  # noqa: E402

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptors as ds  # noqa: E402
from moleform_core.csv_reader import parse_csv  # noqa: E402
from moleform_core.tables import read_data_file  # noqa: E402

DATA = os.path.join(ENGINE_DIR, "..", "src", "data")
VARIANT = "rdkit"
SPLIT_AT = 4.0
MIN_GROUP = 6
P88_G = 3.05804  # descriptor_calibration_p8_8.csv 的 dielectric_constant,rdkit,g（6 位有效數字）
SOURCE = (
    "任務 P8-18 報告（docs/reports/P8-18-結果.md）；engine/scripts/p8_18_dielectric_loocv.py：P8-8 校準組的留一交叉驗證"
    "（每次留一筆、其餘照 P8-8 同一式子擬合 g 再預測它，取平均絕對誤差；只跑一次）；取代 P8-8 檢驗組 6 筆的 0.167"
    "；任務 P8-19：描述值快取錯誤修正後重跑（docs/reports/P8-19-結果.md）"
)


def table(name: str) -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(name))
    return [dict(zip(recs[0], r)) for r in recs[1:] if len(r) == len(recs[0])]


def canon(s: str) -> str:
    m = Chem.MolFromSmiles(s)
    return Chem.MolToSmiles(m) if m is not None else s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    lit = [r for r in table("polymer_dielectric_literature.csv") if r["採用"] == "是"]
    vk_eps = dm.accepted(dm.load_benchmark(), "dielectric_constant")
    vk_keys = {canon(r["重複單元 SMILES"]) for r in vk_eps}
    eps_rows = vk_eps + [r for r in lit if canon(r["重複單元 SMILES"]) not in vk_keys]
    calib, _test = dm.split_rows(eps_rows)

    base = dm.load_calibration()
    rows = []
    for r in calib:
        desc = ds.compute_descriptors(r["重複單元 SMILES"], use_xtb=False, use_cache=True)
        rows.append({"名稱": r["名稱"], "smiles": r["重複單元 SMILES"], "y": float(r["採用值"]), "f": dm.base_features(desc, VARIANT)})

    full, _ = dm.fit("dielectric_constant", [x["f"] for x in rows], [x["y"] for x in rows], base[VARIANT])
    # 只記錄、不停止。P8-18 第一次執行時重算 g = 3.227，原因是描述值快取錯誤（任務 P8-19 已修正，修正後重算 g ＝ P8-8 的值）。
    g_note = None if abs(full["g"] - P88_G) <= 5e-5 else f"全部校準組重算 g = {full['g']:.6g}，與 P8-8 表內 {P88_G} 不同；g 不改"

    details = []
    for i, x in enumerate(rows):
        rest = [r for j, r in enumerate(rows) if j != i]
        c, _ = dm.fit("dielectric_constant", [r["f"] for r in rest], [r["y"] for r in rest], base[VARIANT])
        p = dm.predict("dielectric_constant", x["f"], {**base[VARIANT], "dielectric_constant": c})
        details.append({"名稱": x["名稱"], "smiles": x["smiles"], "實測": x["y"], "留一預測": p, "g": c["g"], "誤差": abs(p - x["y"])})
    mae = sum(d["誤差"] for d in details) / len(details)
    mx = max(d["誤差"] for d in details)
    groups = {}
    for name, sel in (("<4", lambda v: v < SPLIT_AT), (">=4", lambda v: v >= SPLIT_AT)):
        errs = [d["誤差"] for d in details if sel(d["留一預測"])]
        groups[name] = {"n": len(errs), "mae": sum(errs) / len(errs) if errs else None, "max": max(errs) if errs else None}
    split = all(g["n"] >= MIN_GROUP for g in groups.values())
    out = {"variant": VARIANT, "n": len(details), "mae": mae, "max": mx, "gFull": full["g"], "gP88": P88_G, "gNote": g_note,
           "groups": groups, "split": split, "splitRule": f"依留一預測分 < {SPLIT_AT:g} 與 ≥ {SPLIT_AT:g}；任一組少於 {MIN_GROUP} 筆維持單一 ±", "details": details}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"留一交叉驗證（{VARIANT}）：n = {len(details)}，平均絕對誤差 {mae:.4f}，最大 {mx:.4f}；全部校準組 g = {full['g']:.6g}")
    print("分組", groups, "分開" if split else "維持單一 ±")
    if split:
        raise SystemExit("兩組都有 6 筆以上：需在 descriptor_test_errors.csv 加分組列並接到結果頁（本腳本尚未實作），停止")

    if a.write:
        path = os.path.join(DATA, "descriptor_test_errors.csv")
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        recs = list(csv.reader(io.StringIO(text)))
        hit = 0
        for r in recs[1:]:
            if r[:3] == ["polymer", "dielectric_constant", VARIANT]:
                r[4], r[5], r[6], r[9] = str(len(details)), f"{mae:.3g}", f"{mx:.3g}", SOURCE
                hit += 1
        if hit != 1:
            raise SystemExit(f"descriptor_test_errors.csv 的 polymer,dielectric_constant,{VARIANT} 列數為 {hit}，停止")
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(recs)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(buf.getvalue())
        print("已寫入", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
