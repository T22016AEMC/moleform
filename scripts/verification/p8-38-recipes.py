"""任務 P8-38：三個公開代表配方（D75）的聚合物成分，換切點前後的各項結果（用於前後逐項比對）。
同一支腳本分別在「舊引擎（HEAD 匯出）」與「新引擎」執行，各輸出一份 JSON，再比對。
執行：engine/.venv/Scripts/python scripts/verification/p8-38-recipes.py 輸出.json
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


def call(name: str, request: dict) -> object:
    try:
        code, body = getattr(eng, name)(request)
    except Exception as e:  # noqa: BLE001
        return {"threw": f"{type(e).__name__}: {e}"}
    return {"code": code, "body": body}


def main() -> None:
    out: dict = {}
    for label, r in r21.RECIPES.items():
        solid = [c for c in r["components"] if c["category"] != "Solvent"]
        total = sum(c["amount"] for c in solid)
        solid = [{**c, "tgChoice": "simple"} if "*" in c["canonicalSmiles"] else c for c in solid]
        res: dict = {"tgMixing": call("handle_tg_mixing", {"components": solid, "wtPct": {c["id"]: 100 * c["amount"] / total for c in solid}, "mn": r["mn"]})}
        for c in solid:
            if "*" not in c["canonicalSmiles"]:
                continue
            spec = {"smiles": c["canonicalSmiles"]}
            if c.get("polymer", {}).get("units"):
                spec = {"smiles": c["canonicalSmiles"], "units": c["polymer"]["units"], "fractionBasis": c["polymer"]["fractionBasis"]}
            mn = float(r["mn"].get(c["id"], 20000))
            units = [spec] if "units" not in spec else [spec, *[{"smiles": u["smiles"]} for u in spec["units"]]]
            per: dict = {}
            for i, sp in enumerate(units):
                tag = "整體" if i == 0 else f"單元{i}"
                per[tag] = {
                    "tg": call("handle_tg", sp), "tm": call("handle_tm", {**sp, "crystallizable": True}), "td": call("handle_td", sp),
                    "moisture": call("handle_moisture", {**sp, "rh": 0.5}), "modulus": call("handle_modulus", sp), "vm": call("handle_vm", {"smiles": sp["smiles"]}),
                    "cte": call("handle_cte", sp), "dielectric": call("handle_dielectric", sp), "hsp": call("handle_hsp", sp),
                    "viscosity": call("handle_viscosity", {"polymer": {"smiles": sp["smiles"], "molarMass": mn}}),
                    "surfaceTension": call("handle_surface_tension", {"smiles": sp["smiles"]}), "freeVolume": call("handle_free_volume", sp),
                    "vw": call("handle_vw", {"smiles": sp["smiles"]}),
                }
            res[c["name"]] = per
        out[label] = res
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8", newline="\n")
    print("wrote", sys.argv[1])


if __name__ == "__main__":
    main()
