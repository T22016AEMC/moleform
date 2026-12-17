"""任務 P8-23：三個公開代表配方（D75）的熱膨脹改版前後。改版前＝結果頁顯示體膨脹係數 α；改版後＝顯示線膨脹係數 β ＝ α ÷ 3（同一次 /cte 回覆的 Beta）。
成分採用的 Tg 與 P8-21 的做法相同（/tg/mixing，聚合物成分沒選 Tg 方法＝簡易）。
執行：engine/.venv/Scripts/python scripts/verification/p8-23-cte.py [輸出 JSON 路徑]
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402

_spec = importlib.util.spec_from_file_location("p8_21_recipes", HERE / "p8-21-recipes.py")
r21 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r21)  # type: ignore[union-attr]

NAMES = (("rubbery", "Tg 以上"), ("glassy", "Tg 以下（式 4.8b，不需 Tg）"), ("glassyFromTg", "Tg 以下（式 4.27，由 Tg）"))


def main() -> None:
    out: dict = {}
    for label, r in r21.RECIPES.items():
        comps = r["components"]
        solid = [c for c in comps if c["category"] != "Solvent"]
        total = sum(c["amount"] for c in solid)
        solid = [{**c, "tgChoice": "simple"} if "*" in c["canonicalSmiles"] else c for c in solid]
        code, tgm = eng.handle_tg_mixing({"components": solid, "wtPct": {c["id"]: 100 * c["amount"] / total for c in solid}, "mn": r["mn"]})
        assert code == 200, tgm
        polymers = {}
        for c in solid:
            if "*" not in c["canonicalSmiles"]:
                continue
            tg = next(x for x in tgm["components"] if x["id"] == c["id"])
            spec = {"smiles": c["canonicalSmiles"]}
            if c.get("polymer", {}).get("units"):
                spec = {"smiles": c["canonicalSmiles"], "units": c["polymer"]["units"], "fractionBasis": c["polymer"]["fractionBasis"]}
            code, reply = eng.handle_cte({**spec, "tgK": tg["tgK"], "tgSourceLabel": tg.get("tgSourceLabel")})
            assert code == 200, reply
            q = reply["quantities"]
            rows = {}
            for key, text in NAMES:
                a, b = q[f"{key}Alpha"], q[f"{key}Beta"]
                av = None if a["value"] is None else a["value"] * 1e6
                bv = None if b["value"] is None else b["value"] * 1e6
                au = (a.get("uncertainty") or {}).get("value")
                bu = (b.get("uncertainty") or {}).get("value")
                rows[text] = {
                    "改版前（體膨脹係數 α，ppm/K）": av,
                    "改版後（線膨脹係數 β，ppm/K）": bv,
                    "β ÷ α": None if av is None else bv / av,
                    "± 改版前": None if au is None else au * 1e6,
                    "± 改版後": None if bu is None else bu * 1e6,
                }
            polymers[c["name"]] = rows
        out[f"{label} {r['name']}"] = polymers
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if path:
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print("wrote", path)
    for rec, polys in out.items():
        print(rec)
        for pname, rows in polys.items():
            print(" ", pname)
            for text, v in rows.items():
                f = lambda x, d=2: "缺值" if x is None else f"{x:.{d}f}"  # noqa: E731
                print(f"    {text}: α {f(v['改版前（體膨脹係數 α，ppm/K）'])} → β {f(v['改版後（線膨脹係數 β，ppm/K）'])}（β÷α {f(v['β ÷ α'], 6)}）；± {f(v['± 改版前'])} → {f(v['± 改版後'])}")


if __name__ == "__main__":
    main()
