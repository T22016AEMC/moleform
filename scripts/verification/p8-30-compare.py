"""任務 P8-30：改版前後逐筆比對。同一批請求（公開代表配方①②③、k／Tg 表全部聚合物結構、常見小分子）用引擎各跑一次，
輸出每筆請求的完整回覆；改前（HEAD）與改後各跑一次，再用 `compare` 子命令逐位比對、列出有差異的請求。
執行：
  engine/.venv/Scripts/python scripts/verification/p8-30-compare.py dump <輸出 JSON>
  engine/.venv/Scripts/python scripts/verification/p8-30-compare.py compare <改前 JSON> <改後 JSON>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402
from moleform_core.packing_k_smiles import load_packing_k_smiles_rows  # noqa: E402

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"
PAA_UNIT = "[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1"
ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23"
MMA = "[*:1]CC([*:2])(C)C(=O)OC"
COMMON = ["*CC(*)c1ccccc1", "*CC(*)C", "*CC(*)C(=O)OC", "*CC(*)(C)C(=O)OC", "*CC(*)Cl", "*CC(*)O", "*OCC*", "*CC(*)C#N"]
SMALL = ["CCC(C)=O", "CN1CCCC1=O", "O=C1CCCCC1", "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1", "O"]
COP_UNITS = [{"smiles": ACE, "fraction": 30}, {"smiles": MMA, "fraction": 70}]

RECIPES = {
    "①": [
        ("DGEBA", DGEBA, None, None),
        ("苯酚酚醛", NOVOLAC_UNIT, None, None),
        ("MEK", "CCC(C)=O", None, None),
    ],
    "②": [("PAA", PAA_UNIT, None, None), ("NMP", "CN1CCCC1=O", None, None)],
    "③": [("苊烯－MMA 共聚物", ACE, COP_UNITS, "mol"), ("環己酮", "O=C1CCCCC1", None, None)],
}


def run(path: str, body: dict) -> dict:
    code, reply = eng.POST_ROUTES[path](body)
    return {"code": code, "body": reply}


def spec(smiles: str, units: list | None, basis: str | None) -> dict:
    s: dict = {"smiles": smiles}
    if units:
        s["units"] = units
        s["fractionBasis"] = basis or "mol"
    return s


def requests() -> list[tuple[str, str, dict]]:
    out: list[tuple[str, str, dict]] = []

    def add(label: str, path: str, body: dict) -> None:
        out.append((label, path, body))

    for rk, comps in RECIPES.items():
        for name, smiles, units, basis in comps:
            sp = spec(smiles, units, basis)
            lab = f"配方{rk}／{name}"
            for path in ("/dielectric", "/hsp", "/free-volume", "/vm", "/cte"):
                if "*" in smiles or path in ("/dielectric", "/hsp"):
                    add(f"{lab}／{path}", path, sp)
            add(f"{lab}／/mixture-density", "/mixture-density", {"components": [{"name": name, "w": 1, **({"units": units, "fractionBasis": basis} if units else {"smiles": smiles})}]})
            add(f"{lab}／/mixture-dielectric", "/mixture-dielectric", {"components": [{"name": name, "phi": 1, **sp}]})
            if "*" in smiles:
                add(f"{lab}／/moisture", "/moisture", {**sp, "rh": 0.7})
                add(f"{lab}／/td", "/td", sp)
                add(f"{lab}／/solubility", "/solubility", {**sp, "solvents": [{"solventId": "acetone", "amount": 1}]})
                add(f"{lab}／/wetting", "/wetting", {"solid": sp, "liquid": {"smiles": "O"}})
        solids = [(n, s, u, b) for n, s, u, b in comps if "*" in s]
        if solids:
            tg_comps = []
            for i, (n, s, u, b) in enumerate(solids):
                tg_comps.append({"id": f"c{i}", "name": n, "category": "Resin", "canonicalSmiles": s, "polymer": {"mwInput": 30000, **({"units": u, "fractionBasis": b} if u else {})}})
            for choice in ("simple", "relative", None):
                comps_c = [{**c, **({"tgChoice": choice} if choice else {})} for c in tg_comps]
                add(f"配方{rk}／/tg/mixing（{choice}）", "/tg/mixing", {"components": comps_c, "wtPct": {c["id"]: 100 / len(comps_c) for c in comps_c}, "mn": {c["id"]: 15000 for c in comps_c}})
    for row in load_packing_k_smiles_rows():
        if row.smiles and "*" in row.smiles:
            add(f"k/Tg 表 {row.id}／/dielectric", "/dielectric", {"smiles": row.smiles})
            add(f"k/Tg 表 {row.id}／/hsp", "/hsp", {"smiles": row.smiles})
    for s in COMMON:
        add(f"常見 {s}／/dielectric", "/dielectric", {"smiles": s})
        add(f"常見 {s}／/hsp", "/hsp", {"smiles": s})
    for s in SMALL:
        add(f"小分子 {s}／/dielectric", "/dielectric", {"smiles": s})
        add(f"小分子 {s}／/hsp", "/hsp", {"smiles": s})
    return out


def dump(out_path: Path) -> None:
    result = {}
    for label, path, body in requests():
        r = run(path, body)
        result[label] = {"path": path, "body": body, **r}
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{len(result)} 筆請求 → {out_path}")


def diff(a, b, where: str = "") -> list[str]:
    if type(a) is not type(b):
        return [f"{where}: {a!r} → {b!r}"]
    if isinstance(a, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append(f"{where}/{k}: （新增）")
            elif k not in b:
                out.append(f"{where}/{k}: （移除）")
            else:
                out += diff(a[k], b[k], f"{where}/{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{where}: 長度 {len(a)} → {len(b)}"]
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in diff(p, q, f"{where}[{i}]")]
    return [] if a == b else [f"{where}: {a!r} → {b!r}"]


def compare(p_before: Path, p_after: Path) -> None:
    a = json.loads(p_before.read_text(encoding="utf-8"))
    b = json.loads(p_after.read_text(encoding="utf-8"))
    changed = {k: diff(a[k], b[k]) for k in a if diff(a[k], b[k])}
    print(f"{len(a)} 筆請求，{len(changed)} 筆有差異")
    for k, d in changed.items():
        print(f"- {k}（{len(d)} 處）")
        for line in d[:6]:
            print("    " + line[:200])


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
