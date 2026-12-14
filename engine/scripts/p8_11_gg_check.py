"""任務 P8-11 第 2 點：Girifalco–Good 的 ±（只跑一次，不依結果調整）。

組合：書 Table 8.6 的液體（有 SMILES）× Table 8.7 的聚合物（有 SMILES 且有 γd、γp）。每組各用 Owens–Wendt（式 8.21b、8.22、8.23）與
Girifalco–Good（式 8.7、8.8、8.10）算一次，比較四個量（γ12、θ、黏附張力、鋪展係數）的平均絕對差。
Girifalco–Good 的固體 γS：書 Table 8.2 實測值，沒有時用 Parachor；液體 γLV：Table 8.6；莫耳體積：書 Vm 模組＞新方法，液體為溶劑資料表＞小分子新方法密度。
用法：python engine/scripts/p8_11_gg_check.py <輸出 json> [--write]（--write 才寫入 src/data/descriptor_test_errors.csv）
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "engine"))

from moleform_core import interfacial as itf  # noqa: E402

DATA = os.path.join(ROOT, "src", "data")
KEYS = ("gamma12", "theta", "adhesionTension", "spreadingCoefficient")
UNITS = {"gamma12": "mN/m", "theta": "°", "adhesionTension": "mN/m", "spreadingCoefficient": "mN/m"}


def ow(cs, cl, g_sv, g_lv):
    g_sl = itf.interfacial_tension(cs["gd"], cs["gp"], cl["gd"], cl["gp"])
    c = itf.cos_theta(cs["gd"], cs["gp"], cl["gd"], cl["gp"], g_lv)
    out = {"gamma12": g_sl, "cosTheta": c, "adhesionTension": g_sv - g_sl, "spreadingCoefficient": g_lv + g_sl - g_sv}
    if c > 1:
        out["theta"] = 0.0
    elif c >= -1:
        out["theta"] = math.degrees(math.acos(c))
    return out


def run() -> dict:
    rows = itf.load_surface_energy()
    liquids = [r for r in rows if r.table == "8.6" and r.smiles != "" and r.has_components]
    polymers = [r for r in rows if r.table == "8.7" and r.smiles != "" and r.has_components]
    pairs, skipped = [], []
    for lq in liquids:
        for pl in polymers:
            solid = itf.resolve_material({"smiles": pl.smiles})
            liquid = itf.resolve_material({"smiles": lq.smiles})
            cs, cl = itf.components_of(solid), itf.components_of(liquid)
            g_sv, g_lv = itf._gamma_of(solid)["value"], itf._gamma_of(liquid)["value"]
            gi = itf.gg_inputs(solid, liquid)
            if gi["reasons"] or cs is None or cl is None or g_sv is None or g_lv is None:
                skipped.append({"liquid": lq.name_en, "polymer": pl.name_en, "reasons": gi["reasons"]})
                continue
            o = ow(cs, cl, g_sv, g_lv)
            g = itf.gg_outputs(gi["solid"]["gammaS"], g_lv, gi["solid"]["vs"], gi["vl"])
            pairs.append({"liquid": lq.name_en, "polymer": pl.name_en, "ow": o, "gg": g, "gammaS": gi["solid"]["gammaS"], "gammaSMethod": gi["solid"]["method"],
                          "vs": gi["solid"]["vs"], "vl": gi["vl"], "vlSource": gi["vlSource"]})
    stats = {}
    for k in KEYS:
        diffs = [abs(p["ow"][k] - p["gg"][k]) for p in pairs if k in p["ow"] and k in p["gg"]]
        stats[k] = {"n": len(diffs), "mae": sum(diffs) / len(diffs) if diffs else None, "max": max(diffs) if diffs else None}
    return {"nPairs": len(pairs), "nLiquids": len(liquids), "nPolymers": len(polymers), "skipped": skipped, "stats": stats, "pairs": pairs}


def write_errors(res: dict) -> None:
    path = os.path.join(DATA, "descriptor_test_errors.csv")
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(io.StringIO(f.read())))
    head, body = rows[0], rows[1:]
    new = []
    for k in KEYS:
        s = res["stats"][k]
        if not s["n"]:
            continue
        new.append(["interfacial", f"gg_{k}", "girifalco-good", "書的 Owens–Wendt（式 8.22、8.23）", str(s["n"]), f"{s['mae']:.3g}", f"{s['max']:.3g}", UNITS[k], "",
                    "任務 P8-11 報告（docs/reports/P8-11-結果.md）；engine/scripts/p8_11_gg_check.py：書 Table 8.6 液體 × Table 8.7 聚合物，Girifalco–Good 與 Owens–Wendt 的平均差異"])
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
    print("pairs", res["nPairs"], "of", res["nLiquids"], "x", res["nPolymers"], "skipped", len(res["skipped"]))
    for k, v in res["stats"].items():
        print(k, v)
    if a.write:
        write_errors(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
