"""任務 P8-21：三個公開代表配方（全是公開結構，D75）的反應判定（硬化溫度 150 °C）與熱膨脹（Tg 以下）改版前後。
改版前＝/cte 請求不帶成分採用的 Tg（引擎退回「書 ＞ 新方法」，就是 P8-20 以前的算法）；改版後＝帶 /tg/mixing 算出的成分採用 Tg（tgK）。
Mn：PDI 預設 2（Mn ＝ Mw ÷ 2）。執行：engine/.venv/Scripts/python scripts/verification/p8-21-recipes.py [輸出 JSON 路徑]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402
from moleform_core import crosslink as cl  # noqa: E402

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"
PAA_UNIT = "[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1"
ACENAPHTHYLENE_UNIT = "[*:1]C1C([*:2])c2cccc3cccc1c23"
MMA_UNIT = "[*:1]CC([*:2])(C)C(=O)OC"
CURE_TEMP_C = 150

RECIPES = {
    "①": {
        "name": "配方①環氧酚醛 MEK",
        "components": [
            {"id": "dgeba", "name": "DGEBA", "canonicalSmiles": DGEBA, "category": "Resin", "amount": 60},
            {"id": "novolac", "name": "苯酚酚醛（Mn 700）", "canonicalSmiles": NOVOLAC_UNIT, "category": "Crosslinker", "amount": 40, "polymer": {"mnInput": 700}},
            {"id": "mek", "name": "MEK", "canonicalSmiles": "CCC(C)=O", "category": "Solvent", "amount": 50},
        ],
        "mn": {"novolac": 700},
    },
    "②": {
        "name": "配方②聚醯胺酸 NMP",
        "components": [
            {"id": "paa", "name": "PMDA–ODA 聚醯胺酸（Mw 60000）", "canonicalSmiles": PAA_UNIT, "category": "Resin", "amount": 20, "polymer": {"mwInput": 60000}},
            {"id": "nmp", "name": "NMP", "canonicalSmiles": "CN1CCCC1=O", "category": "Solvent", "amount": 80},
        ],
        "mn": {"paa": 30000},
    },
    "③": {
        "name": "配方③苊烯 MMA 共聚物",
        "components": [
            {"id": "acm", "name": "苊烯–MMA 共聚物（30/70 mol%，Mw 30000）", "canonicalSmiles": ACENAPHTHYLENE_UNIT, "category": "Resin", "amount": 25,
             "polymer": {"mwInput": 30000, "units": [{"smiles": ACENAPHTHYLENE_UNIT, "fraction": 30}, {"smiles": MMA_UNIT, "fraction": 70}], "fractionBasis": "mol"}},
            {"id": "chx", "name": "環己酮", "canonicalSmiles": "O=C1CCCCC1", "category": "Solvent", "amount": 75},
        ],
        "mn": {"acm": 15000},
    },
}


def cte_values(body: dict) -> dict:
    code, r = eng.handle_cte(body)
    assert code == 200, r
    q = r["quantities"]
    gt = r.get("glassyFromTg") or {}
    return {
        "glassyAlpha_ppm": None if q["glassyAlpha"]["value"] is None else q["glassyAlpha"]["value"] * 1e6,
        "glassyFromTgAlpha_ppm": None if q["glassyFromTgAlpha"]["value"] is None else q["glassyFromTgAlpha"]["value"] * 1e6,
        "tgK": gt.get("tgK"),
        "note": gt.get("note"),
    }


def main() -> None:
    out: dict = {"cureTempC": CURE_TEMP_C, "recipes": {}}
    for label, r in RECIPES.items():
        comps = r["components"]
        analysis = cl.analyze_crosslink(comps, cure_temp_c=CURE_TEMP_C)
        blank = cl.analyze_crosslink(comps)
        solid = [c for c in comps if c["category"] != "Solvent"]
        total = sum(c["amount"] for c in solid)
        # 介面對聚合物成分一律送 tgChoice（沒選＝simple 簡易，propertyRequests.tgChoiceFields）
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
            before = cte_values(spec)
            after = cte_values({**spec, "tgK": tg["tgK"], "tgSourceLabel": tg.get("tgSourceLabel")})
            polymers[c["name"]] = {"adoptedTgK": tg["tgK"], "adoptedTgLabel": tg.get("tgSourceLabel"), "before": before, "after": after}
        out["recipes"][label] = {
            "name": r["name"],
            "reactionJudgement": analysis.get("reactionJudgement"),
            "reactionJudgementTempBlank": blank.get("reactionJudgement"),
            "pairs": [{"reaction": p["judgement"]["reactionName"], "text": p["judgement"]["text"], "catalyst": p["catalyst"]["status"]} for p in analysis["pairs"] if "judgement" in p],
            "polymers": polymers,
        }
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if path:
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print("wrote", path)
    for label, r in out["recipes"].items():
        print(label, r["name"])
        print("  判定（150 °C）:", (r["reactionJudgement"] or {}).get("text"))
        print("  判定（未設定）:", (r["reactionJudgementTempBlank"] or {}).get("text"))
        for name, p in r["polymers"].items():
            b, a = p["before"], p["after"]
            f = lambda v: "缺值" if v is None else f"{v:.2f}"  # noqa: E731
            print(f"  {name}: 採用 Tg {p['adoptedTgK']:.2f} K（{p['adoptedTgLabel']}）；改版前 Tg {f(b['tgK'])} K、由 Tg 的 α {f(b['glassyFromTgAlpha_ppm'])} ppm/K；改版後 Tg {f(a['tgK'])} K、{f(a['glassyFromTgAlpha_ppm'])} ppm/K；式 4.18 {f(a['glassyAlpha_ppm'])}（不變）")


if __name__ == "__main__":
    main()
