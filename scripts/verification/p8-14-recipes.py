"""任務 P8-14：三個公開代表配方（全是公開結構，D75）的位點活性與計算時間（引擎直接呼叫，與介面同一條路徑 `/crosslink/analyze` → `/crosslink/site-activity`）。
執行：engine/.venv/Scripts/python scripts/verification/p8-14-recipes.py [輸出 JSON 路徑]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402
from moleform_core import crosslink as cl  # noqa: E402
from moleform_core import site_activity as sa  # noqa: E402

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"
PAA_UNIT = "[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1"
ACENAPHTHYLENE_UNIT = "[*:1]C1C([*:2])c2cccc3cccc1c23"
MMA_UNIT = "[*:1]CC([*:2])(C)C(=O)OC"

RECIPES = {
    "①": [
        {"id": "dgeba", "name": "DGEBA", "canonicalSmiles": DGEBA, "category": "Resin", "amount": 60},
        {"id": "novolac", "name": "苯酚酚醛（Mn 700）", "canonicalSmiles": NOVOLAC_UNIT, "category": "Crosslinker", "amount": 40, "polymer": {"mnInput": 700}},
        {"id": "mek", "name": "MEK", "canonicalSmiles": "CCC(C)=O", "category": "Solvent", "amount": 50},
    ],
    "②": [
        {"id": "paa", "name": "PMDA–ODA 聚醯胺酸（Mw 60000）", "canonicalSmiles": PAA_UNIT, "category": "Resin", "amount": 20, "polymer": {"mwInput": 60000}},
        {"id": "nmp", "name": "NMP", "canonicalSmiles": "CN1CCCC1=O", "category": "Solvent", "amount": 80},
    ],
    "③": [
        {"id": "acm", "name": "苊烯–MMA 共聚物（30/70 mol%，Mw 30000）", "canonicalSmiles": ACENAPHTHYLENE_UNIT, "category": "Resin", "amount": 25,
         "polymer": {"mwInput": 30000, "units": [{"smiles": ACENAPHTHYLENE_UNIT, "fraction": 30}, {"smiles": MMA_UNIT, "fraction": 70}], "fractionBasis": "mol"}},
        {"id": "chx", "name": "環己酮", "canonicalSmiles": "O=C1CCCCC1", "category": "Solvent", "amount": 75},
    ],
}


def main() -> None:
    out = {}
    for label, comps in RECIPES.items():
        t0 = time.monotonic()
        analysis = cl.analyze_crosslink(comps)
        t_an = time.monotonic() - t0
        per_comp = {}
        for c in analysis["components"]:
            t1 = time.monotonic()
            code, body = eng.handle_crosslink_site_activity({"components": [c]})
            dt = time.monotonic() - t1
            assert code == 200, body
            per_comp[c["id"]] = {"seconds": dt, "body": body}
        out[label] = {"analyzeSeconds": t_an, "components": per_comp}
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if path:
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print("wrote", path)
    for label, r in out.items():
        print(label, "analyze", round(r["analyzeSeconds"], 2))
        for cid, v in r["components"].items():
            comp = v["body"]["components"][0]
            print(" ", cid, round(v["seconds"], 2), "s", comp["status"], comp["reason"], "timings", {k: (round(x, 2) if isinstance(x, float) else x) for k, x in v["body"]["timings"].items()})
            for s in comp["sites"]:
                p = s["pka"]
                pk = None if p["quantity"]["value"] is None else round(p["quantity"]["value"], 2)
                print("    ", s["groupId"], s["unitIndex"], s["atoms"], "pKa", pk, p.get("method"),
                      [(e["role"], e["index"], None if e["value"] is None else round(e["value"], 3), e["rank"], e["of"], (e["reason"] or "")[:50]) for e in s["electronic"]],
                      "sasa", None if s["sasa"]["relative"] is None else round(s["sasa"]["relative"], 2), s["steric"]["rank"])


if __name__ == "__main__":
    main()
