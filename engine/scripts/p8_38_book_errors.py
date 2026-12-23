"""任務 P8-38：換切點後，重算書方法的「±」（基準聚合物的檢驗誤差），寫回 src/data/descriptor_test_errors.csv 既有的 book 列。

不重新校準任何係數、不動其他列。沿用既有腳本的算法，只換成現在的引擎（每張基團表自動選最佳切點）：
- P8-10 的書方法列（表面張力、CTE、Tm、Td、模數、KΘ）：`p8_10_calibration.book_errors`（模數的 V 用新方法的密度，與引擎 /modulus 同）；
- P8-7／P8-8 的 Tg、密度、介電常數（P8-7 的檢驗組 `descriptor_models.split_rows`，只比書的方法算得出者）：`p8_7_benchmark.old_method`；
- P8-9 的 HSP（書 Table 7.8 有 SMILES、書的 Hoftyzer–Van Krevelen 三分量都算得出的聚合物）。

用法（專案根目錄）：
    engine/.venv/Scripts/python.exe engine/scripts/p8_38_book_errors.py 輸出.json [--write]
沒有 --write 只列出「改前、改後」。
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ENGINE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import p8_7_benchmark as b7  # noqa: E402
import p8_10_calibration as c10  # noqa: E402

from moleform_core import descriptor_models as dm  # noqa: E402
from moleform_core import hsp  # noqa: E402
from moleform_core import method_resolve as mr  # noqa: E402

ERR_PATH = os.path.join(c10.DATA, "descriptor_test_errors.csv")
NOTE = "任務 P8-38：每張基團表自動選最佳切點後重算（係數不變）"


def stats(pairs: list[tuple[float, float]]) -> dict:
    if not pairs:
        return {"n": 0}
    err = [abs(p - y) for y, p in pairs]
    return {"n": len(pairs), "mae": sum(err) / len(err), "maxAbs": max(err)}


def same(before: tuple[str, str, str], s: dict) -> bool:
    """筆數相同，且平均絕對誤差、最大誤差在舊值的小數位數下相同（舊列有些只寫兩位有效數字、沒有最大誤差）。"""
    if int(before[0]) != s["n"]:
        return False
    for text, value in ((before[1], s["mae"]), (before[2], s["maxAbs"])):
        if text == "":
            continue
        digits = len(text.split(".")[1]) if "." in text else 0
        if round(value, digits) != round(float(text), digits):
            return False
    return True


def compute() -> dict[tuple[str, str, str], dict]:
    """鍵（對象, 物性, 變體）→ {n, mae, maxAbs}。"""
    out: dict[tuple[str, str, str], dict] = {}
    # P8-10 的書方法列
    book = c10.book_errors(c10.load_measured())
    for key in ("surface_tension_parachor", "cte_glassy", "cte_rubbery", "cte_glassy_tg", "tm", "td", "bulk_modulus", "shear_modulus", "ktheta"):
        s = book[key]["stats"]
        if s.get("n"):
            out[("book", key, "book")] = s
    # P8-7 檢驗組的 Tg、密度、介電常數（書的方法）
    rows = dm.load_benchmark()
    for prop in ("tg", "density", "dielectric_constant"):
        _calib, test = dm.split_rows(dm.accepted(rows, prop))
        pairs = []
        for r in test:
            v, _why = b7.old_method(prop, r["重複單元 SMILES"])
            if v is not None:
                pairs.append((float(r["採用值"]), v))
        out[("book", prop, "book")] = stats(pairs)
    # P8-9：書 Table 7.8 的 HSP（書的方法三分量都算得出者）
    comps = {"hsp_d": "d", "hsp_p": "p", "hsp_h": "hb", "hsp_total": "total"}
    cols = {"d": "deltaD", "p": "deltaP", "hb": "deltaH", "total": "delta"}
    acc: dict[str, list[tuple[float, float]]] = {c: [] for c in cols}
    for row in hsp.load_hsp_polymers():
        b = mr.book_hsp(row.smiles)
        if mr.hsp_score(b) != 4:
            continue
        exp = {"d": row.delta_d, "p": row.delta_p, "hb": row.delta_h, "total": math.sqrt(row.delta_d**2 + row.delta_p**2 + row.delta_h**2)}
        for c, k in cols.items():
            acc[c].append((exp[c], b["quantities"][k]["value"]))
    for name, c in comps.items():
        out[("polymer", name, "book_hvk")] = stats(acc[c])
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    write = "--write" in sys.argv
    new = compute()
    with open(ERR_PATH, "rb") as f:
        raw = f.read()
    bom = "\ufeff" if raw.startswith(b"\xef\xbb\xbf") else ""
    crlf = b"\r\n" in raw
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    head, body = rows[0], rows[1:]
    report = []
    for r in body:
        key = (r[0], r[1], r[2])
        s = new.get(key)
        if s is None:
            continue
        before = (r[4], r[5], r[6])
        if not s.get("n"):
            report.append({"key": list(key), "before": before, "after": None})
            continue
        after = (str(s["n"]), f"{s['mae']:.3g}", f"{s['maxAbs']:.3g}")
        changed = not same(before, s)
        report.append({"key": list(key), "before": before, "after": after, "changed": changed})
        if write and changed:
            r[4], r[5], r[6] = after
            if NOTE not in r[9]:
                r[9] = f"{r[9]}；{NOTE}"
    for x in report:
        flag = "  ← 改變" if x["changed"] else ""
        print(x["key"], x["before"], "→", x["after"], flag)
    if args:
        with open(args[0], "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
    if write:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n" if crlf else "\n")
        w.writerow(head)
        w.writerows(body)
        with open(ERR_PATH, "w", encoding="utf-8", newline="") as f:
            f.write(bom + buf.getvalue())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
