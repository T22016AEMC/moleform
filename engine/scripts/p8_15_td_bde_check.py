"""任務 P8-15：Td 新方法加入最弱鍵斷鍵能 BDE_min 的校準與採用判斷（事先定好規則，**只跑一次**）。

用法（專案根目錄）：
    步驟 A（只算 BDE_min 這個描述值並存檔，不擬合、不比較）：
        engine/.venv/Scripts/python.exe engine/scripts/p8_15_td_bde_check.py bde docs/verification/p8-15-td-bde.json
    步驟 B（擬合、比較、決定；--write 時只在「採用」時才寫校準檔與誤差表）：
        engine/.venv/Scripts/python.exe engine/scripts/p8_15_td_bde_check.py fit docs/verification/p8-15-td-bde.json docs/verification/p8-15-td-bde-結果.json --write

事先定好的規則（卡片第 8 點）：
- 資料與分組同 P8-10 的 Td 新方法：src/data/polymer_measured_p8_10.csv 的 td 列（書 Table 21.1，採用 = 是），依（名稱小寫, SMILES）排序，
  第 4、8、12… 筆為檢驗組（descriptor_models.split_rows），其餘為校準組。
- 原本的新方法：b0 ＋ b1·芳香比例 ＋ b2·（環＋稠環）/重原子 ＋ b3·可轉動鍵/重原子 ＋ b4·雜原子/重原子（P8-10；檢驗組 MAE 54.7 K）。
- 新的新方法：再加 b5·BDE_min（kcal/mol；xtb GFN2-xTB 單點，RDKit MMFF94 幾何、不做 xtb 最佳化，聚合物用重複單元、連接點換成甲基）。
- **採用規則**：新式在同一檢驗組的平均絕對誤差 < 原式的（重新計算，應為 54.7 K）→ 採用，結果頁 Td 新方法的 ± 改用新的檢驗誤差；否則不採用、不改任何資料表。
- 只算書 Table 21.1 的 td 列；不調整特徵、不換分組、不調整方法。
"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import time

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(ENGINE_DIR)
sys.path.insert(0, ENGINE_DIR)

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import descriptor_models_p8_10 as nm  # noqa: E402
from moleform_core import property_methods as pm  # noqa: E402
from moleform_core import xtb_bde  # noqa: E402

DATA = os.path.join(ROOT, "src", "data")


def td_rows() -> list[dict]:
    with open(os.path.join(DATA, "polymer_measured_p8_10.csv"), encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["採用"] == "是" and r["物性"] == "td"]
    return [{"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"], "y": float(r["採用值"]), "id": r["id"]} for r in rows]


def step_bde(out: str) -> int:
    res = {}
    t_all = time.monotonic()
    for r in td_rows():
        t = time.monotonic()
        b = xtb_bde.compute_unit_bde_min(r["重複單元 SMILES"])
        res[r["id"]] = {"name": r["名稱"], "smiles": r["重複單元 SMILES"], "status": b["status"], "bdeMin": b.get("bdeMin"), "nBonds": b.get("nBonds"),
                        "weakestBond": b.get("weakestBond"), "seconds": time.monotonic() - t, "reason": b.get("reason")}
        print(r["id"], r["名稱"], res[r["id"]]["bdeMin"], res[r["id"]]["nBonds"], f"{res[r['id']]['seconds']:.1f}s", flush=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"xtbVersion": b.get("version"), "optimized": False, "totalSeconds": time.monotonic() - t_all, "rows": res}, f, ensure_ascii=False, indent=1)
    return 0


def step_fit(bde_path: str, out: str, write: bool) -> int:
    with open(bde_path, encoding="utf-8") as f:
        bde = json.load(f)["rows"]
    rows = td_rows()
    missing = [r["id"] for r in rows if bde[r["id"]]["bdeMin"] is None]
    if missing:
        raise SystemExit(f"BDE_min 算不出的列：{missing}（先處理後再擬合）")
    calib, test = dm.split_rows(rows)
    cache: dict[str, dict] = {}

    def feats(r: dict) -> dict:
        smi = r["重複單元 SMILES"]
        if smi not in cache:
            cache[smi] = nm.features(pm.descriptors_for(smi), smi)
        return {**cache[smi], "bde": bde[r["id"]]["bdeMin"]}

    report: dict = {"nCalib": len(calib), "nTest": len(test)}
    for prop in ("td", nm.TD_BDE):
        c = nm.fit(prop, [feats(r) for r in calib], [r["y"] for r in calib])
        pairs_test = [(r["y"], nm.predict(prop, feats(r), c)) for r in test]
        pairs_cal = [(r["y"], nm.predict(prop, feats(r), c)) for r in calib]
        errs = [abs(p - y) for y, p in pairs_test]
        report[prop] = {"coefs": c, "testMae": sum(errs) / len(errs), "testMax": max(errs), "r2Calib": dm.r2([y for y, _ in pairs_cal], [p for _, p in pairs_cal]),
                        "calibMae": sum(abs(p - y) for y, p in pairs_cal) / len(pairs_cal),
                        "testRows": [{"id": r["id"], "name": r["名稱"], "exp": y, "pred": p, "bde": bde[r["id"]]["bdeMin"]} for r, (y, p) in zip(test, pairs_test)]}
    old, new = report["td"]["testMae"], report[nm.TD_BDE]["testMae"]
    report["adopted"] = new < old
    report["rule"] = "新式的檢驗組平均絕對誤差 < 原式的 → 採用"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"原式 MAE {old:.2f} K，加 BDE_min 後 {new:.2f} K → {'採用' if report['adopted'] else '不採用'}")
    if write and report["adopted"]:
        write_files(report)
    return 0


SRC = "任務 P8-15：Td 新方法加最弱鍵斷鍵能 BDE_min（xtb GFN2-xTB 單點）；以 src/data/polymer_measured_p8_10.csv 的 td 列（書 Table 21.1）同一分組的校準組最小平方法擬合；engine/scripts/p8_15_td_bde_check.py"


def write_files(report: dict) -> None:
    cal = os.path.join(DATA, nm.CAL_FILE)
    with open(cal, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    head, body = rows[0], [r for r in rows[1:] if r[0] != nm.TD_BDE]
    rep = report[nm.TD_BDE]
    for name, label in nm.TERMS[nm.TD_BDE]:
        body.append([nm.TD_BDE, "p8_15", name, f"{rep['coefs'][name]:.6g}", label, str(report["nCalib"]), f"{rep['r2Calib']:.4f}", SRC, "pending"])
    with open(cal, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(body)
    err = os.path.join(DATA, "descriptor_test_errors.csv")
    with open(err, encoding="utf-8-sig") as f:
        rows = list(csv.reader(io.StringIO(f.read())))
    head, body = rows[0], [r for r in rows[1:] if (r[0], r[1], r[2]) != ("polymer", "td", "p8_15")]
    body.append(["polymer", "td", "p8_15", nm.CAL_FILE, str(report["nTest"]), f"{rep['testMae']:.3g}", f"{rep['testMax']:.3g}", "K", "",
                 "任務 P8-15 報告（docs/reports/P8-15-結果.md）；engine/scripts/p8_15_td_bde_check.py 檢驗組（同 P8-10 的分組）；van Krevelen 2009 Table 21.1"])
    with open(err, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(body)


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "bde":
        return step_bde(sys.argv[2])
    if mode == "fit":
        return step_fit(sys.argv[2], sys.argv[3], "--write" in sys.argv)
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
