"""任務 P8-14 第 10 點：含 2 個以上極性片段的分子，介電常數 ± 改用「P8-13 檢驗組中 2 個以上極性片段那群分子」的平均絕對誤差。
規則（卡片事先定好）：該群少於 5 筆時，改用 29 筆有極性片段分子的平均絕對誤差（2.47，P8-13 報告）。只算一次，不調參數。
檢驗組與 p8_13_bouteloup_check.py 同一批（P8-12 的 59 筆中 Bouteloup 算得出的 43 筆）。
用法：python engine/scripts/p8_14_dielectric_multifragment.py [--write]
"""

from __future__ import annotations

import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, HERE)

import p8_13_bouteloup_check as p13  # noqa: E402

MIN_N = 5
FALLBACK_MAE = 2.47  # P8-13 報告：29 筆有極性片段分子的平均絕對誤差
FALLBACK_N = 29


def main() -> int:
    res = p13.run()
    done = [i for i in res["items"] if "b" in i]
    polar = [i for i in done if len(i["fragments"]) >= 1]
    multi = [i for i in done if len(i["fragments"]) >= 2]
    mae = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
    mae_polar = mae([i["bAbsErr"] for i in polar])
    mae_multi = mae([i["bAbsErr"] for i in multi])
    print(f"算得出 {len(done)} 筆；有極性片段 {len(polar)} 筆（MAE {mae_polar:.3f}）；2 個以上極性片段 {len(multi)} 筆（MAE {mae_multi if mae_multi is None else round(mae_multi, 3)}）")
    for i in multi:
        print(f"  {i['name']}\t{i['smiles']}\t片段 {len(i['fragments'])}\t實測 {i['exp']:.2f}\t估算 {i['b']:.2f}\t誤差 {i['bAbsErr']:.2f}")
    use_multi = len(multi) >= MIN_N
    value, n = (mae_multi, len(multi)) if use_multi else (FALLBACK_MAE, FALLBACK_N)
    mx = max((i["bAbsErr"] for i in (multi if use_multi else polar)), default=0.0)
    print(f"採用：{'2 個以上極性片段那群' if use_multi else f'少於 {MIN_N} 筆，改用 29 筆有極性片段分子的平均絕對誤差'}：± {value:.3g}（n = {n}）")
    if "--write" in sys.argv:
        path = os.path.join(ROOT, "src", "data", "descriptor_test_errors.csv")
        with open(path, encoding="utf-8-sig") as f:
            rows = list(csv.reader(io.StringIO(f.read())))
        head, body = rows[0], rows[1:]
        why = (f"2 個以上極性片段那群 {len(multi)} 筆" if use_multi else f"2 個以上極性片段那群只有 {len(multi)} 筆（< {MIN_N}），改用 {FALLBACK_N} 筆有極性片段分子的平均絕對誤差 {FALLBACK_MAE}（P8-13 報告）")
        new = ["small", "dielectric_constant", "bouteloup2019@multi-fragment", "dielectric_fragments_bouteloup2019.csv（Bouteloup 2019 補充資料 Table S2–S4）", str(n), f"{value:.3g}", f"{mx:.3g}", "", "採用（P8-14）",
               f"任務 P8-14 報告（docs/reports/P8-14-結果.md）；engine/scripts/p8_14_dielectric_multifragment.py 只跑一次：{why}；用於含 2 個以上極性片段的分子（例如 DGEBA），取代依估算值分段的 ±"]
        body = [r for r in body if (r[0], r[1], r[2]) != (new[0], new[1], new[2])] + [new]
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            w.writerows(body)
        print("已寫入 descriptor_test_errors.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
