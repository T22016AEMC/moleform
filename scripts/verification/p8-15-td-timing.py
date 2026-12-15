"""任務 P8-15 第 9 點：三個公開代表配方（p8-14-recipes.py 同一組，全是公開結構，D75）的聚合物單元，Td 新方法加斷鍵能多花的時間。
每個單元冷啟動（清快取）各量一次：不含斷鍵能（TD_BDE_ADOPTED = False）與含斷鍵能；同一結構第二次呼叫量快取。這台筆電計時會漂移，數字只供量級參考。
執行：engine/.venv/Scripts/python scripts/verification/p8-15-td-timing.py <輸出 JSON>
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from moleform_core import fill_p8_10 as fill  # noqa: E402
from moleform_core import xtb_bde  # noqa: E402


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "verification" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m


def main() -> None:
    rec = load("p8-14-recipes")
    rows = []
    for label, comps in rec.RECIPES.items():
        for c in comps:
            polymer = c.get("polymer")
            if not polymer:
                continue
            units = [u["smiles"] for u in polymer["units"]] if polymer.get("units") else [c["canonicalSmiles"]]
            for smi in units:
                spec = {"smiles": smi}
                row = {"recipe": label, "name": c["name"], "unit": smi}
                fill._new_feats(smi)  # 描述值（RDKit 3D）先算好：兩種都不含這一段，比較的是斷鍵能多花的時間
                for variant, flag in (("withoutBde", False), ("withBde", True)):
                    fill.TD_BDE_ADOPTED = flag
                    xtb_bde.clear_cache()
                    t = time.monotonic()
                    q = fill.resolve_temperature("td", spec)
                    row[variant] = {"seconds": time.monotonic() - t, "valueK": q["value"], "method": q["method"], "plusMinusK": (q.get("uncertainty") or {}).get("value")}
                fill.TD_BDE_ADOPTED = True
                t = time.monotonic()
                fill.resolve_temperature("td", spec)
                row["cachedSeconds"] = time.monotonic() - t
                b = xtb_bde.compute_unit_bde_min(smi)
                row["bde"] = {"bdeMin": b.get("bdeMin"), "nBonds": b.get("nBonds"), "seconds": b.get("seconds"), "status": b["status"], "optimized": False}
                rows.append(row)
                print(label, c["name"][:20], row["withoutBde"]["method"], round(row["withoutBde"]["seconds"], 2), round(row["withBde"]["seconds"], 2), row["withBde"]["valueK"], row["bde"]["nBonds"])
    Path(sys.argv[1]).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
