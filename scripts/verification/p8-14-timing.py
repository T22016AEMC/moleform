"""任務 P8-14 第 9 點：三個公開配方的每個結構、Perrin 檢驗組每個結構的 xtb 與 pkasolver 計算時間，以及完整分析多花的時間。
pkasolver 時間＝模型載入後單一結構的推論（載入另計）；xtb 時間＝最佳化加 Fukui（含 RDKit 3D 與子程序啟動）。這台筆電計時會漂移，數字只供量級參考。
執行：engine/.venv/Scripts/python scripts/verification/p8-14-timing.py <輸出 JSON>
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from rdkit import Chem  # noqa: E402

from moleform_core import pka, pkasolver_adapter as ad, xtb_fukui  # noqa: E402


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "verification" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(m)  # type: ignore[union-attr]
    return m


def main() -> None:
    rec = load("p8-14-recipes")
    p75 = load("p7-5-pka")
    t = time.monotonic()
    ad.load_model()
    load_s = time.monotonic() - t
    structs: list[tuple[str, str, str]] = []
    for label, comps in rec.RECIPES.items():
        for c in comps:
            structs.append((f"配方{label}", c["name"], c["canonicalSmiles"]))
    seen = set()
    for table in (p75.TABLE_1_2, p75.TABLE_3_1, p75.TABLE_3_2):
        for name, smi, _ in table:
            if smi not in seen:
                seen.add(smi)
                structs.append(("Perrin 檢驗組", name, smi))
    for name, smi, *_ in p75.WORKED:
        if smi not in seen:
            seen.add(smi)
            structs.append(("Perrin 檢驗組", name, smi))
    rows = []
    for group, name, smi in structs:
        mol = pka.cap_attachments(Chem.MolFromSmiles(smi))
        ad.clear_cache()
        t = time.monotonic()
        r = ad.predict_states_local(mol)
        pk_s = time.monotonic() - t
        xtb_fukui.clear_cache()
        t = time.monotonic()
        f = xtb_fukui.compute_fukui(mol)
        x_s = time.monotonic() - t
        rows.append({"group": group, "name": name, "smiles": smi, "heavyAtoms": mol.GetNumHeavyAtoms(), "pkasolverSeconds": pk_s, "pkasolverStatus": r["status"], "xtbSeconds": x_s, "xtbStatus": f["status"]})
    Path(sys.argv[1]).write_text(json.dumps({"modelLoadSeconds": load_s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for g in ("配方①", "配方②", "配方③", "Perrin 檢驗組"):
        sub = [r for r in rows if r["group"] == g]
        print(g, len(sub), "pk max/mean", round(max(r["pkasolverSeconds"] for r in sub), 2), round(sum(r["pkasolverSeconds"] for r in sub) / len(sub), 2),
              "xtb max/mean", round(max(r["xtbSeconds"] for r in sub), 2), round(sum(r["xtbSeconds"] for r in sub) / len(sub), 2), "xtb failures", [r["name"] for r in sub if r["xtbStatus"] != "ok"])
    print("load", round(load_s, 1))


if __name__ == "__main__":
    main()
