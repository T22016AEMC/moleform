"""任務 P8-50：三個公開代表配方與 p7-3 固定範例（4A、4B、補充案例 1、2）的新舊對照。
沿用 p8-42-compare.py 的同一批 21 筆請求，三組條件（150 °C／180 秒、250 °C／180 秒、150 °C／3600 秒）各跑 /tg/mixing、
/crosslink/analyze、/crosslink/cure；為了走到濃度修正與起始溫度（介面也會傳），每個小分子補每分子質量、每個成分補 massRel（該配方的 wt%）。
改前（HEAD 匯出）與改後各跑一次 dump，再用 compare 逐位比對；數值不得有差異，只允許說明文字（text、notes、items、clauses 等）不同。
執行：
  engine/.venv/Scripts/python scripts/verification/p8-50-compare.py dump <輸出 JSON>
  engine/.venv/Scripts/python scripts/verification/p8-50-compare.py compare <改前 JSON> <改後 JSON>
舊引擎：git archive HEAD engine src/data scripts/verification 到暫存資料夾，在那裡執行 dump。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import Descriptors

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402

CONDITIONS = [(150, 180), (250, 180), (150, 3600)]  # （硬化溫度 °C，硬化時間 秒）

# 任務 P8-49 第六節（P8-50 沿用）：判定與數值要和改版前相同的既有配方（案例 9、10、12、13），另加案例 8（只有判定文字允許不同）。硬化 60 秒。
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
PN = "[*:1]Cc1cc([*:2])ccc1O"
HMMM = "COCN(COC)c1nc(N(COC)COC)nc(N(COC)COC)n1"
TMMGU = "COCN1C(=O)N(COC)C2C1N(COC)C(=O)N2COC"
TPS = "c1ccc(cc1)[S+](c1ccccc1)c1ccccc1.O=S(=O)([O-])C(F)(F)F"
PTSA = "Cc1ccc(cc1)S(=O)(=O)O"
HDDA = "C=CC(=O)OCCCCCCOC(=O)C=C"
TPO = "Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1"
DCPA = "C=CC(=O)OC1CC2CC1C1C=CCC21"
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
MAA = "CC(=C)C(=O)O"


def _poly(i: str, smi: str) -> dict:
    return {"id": i, "name": i, "category": "Resin", "canonicalSmiles": smi, "polymer": {"mwInput": 2000.0, "pdiInput": 2.0}}


def _small(i: str, smi: str, cat: str = "Monomer") -> dict:
    return {"id": i, "name": i, "category": cat, "canonicalSmiles": smi}


EXTRA = [
    ("卡片9a PN85-HMMM15", [_poly("pn", PN), _small("h", HMMM, "Resin")], {"pn": 85, "h": 15}, (110, 60)),
    ("卡片9b PN83-HMMM15-PTSA2", [_poly("pn", PN), _small("h", HMMM, "Resin"), _small("t", PTSA, "Catalyst/Initiator")], {"pn": 83, "h": 15, "t": 2}, (110, 60)),
    ("卡片8 PN83-HMMM15-TPS2", [_poly("pn", PN), _small("h", HMMM, "Resin"), _small("t", TPS, "Catalyst/Initiator")], {"pn": 83, "h": 15, "t": 2}, (110, 60)),
    ("卡片10 PN45-DGEBA45-TMMGU10", [_poly("pn", PN), _small("e", DGEBA, "Resin"), _small("g", TMMGU, "Resin")], {"pn": 45, "e": 45, "g": 10}, (180, 60)),
    ("卡片12 MAA99-AIBN1", [_small("m", MAA), _small("i", AIBN, "Catalyst/Initiator")], {"m": 99, "i": 1}, (110, 60)),
    ("卡片13a HDDA99-TPO1", [_small("h", HDDA), _small("i", TPO, "Catalyst/Initiator")], {"h": 99, "i": 1}, (110, 60)),
    ("卡片13b DCPA99-AIBN1", [_small("d", DCPA), _small("i", AIBN, "Catalyst/Initiator")], {"d": 99, "i": 1}, (110, 60)),
]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


cmp42 = load("p8-42-compare")


def supplement(comps: list[dict], wt: dict) -> list[dict]:
    out = []
    for c in comps:
        d = {**c, "massRel": wt.get(c["id"], 0)}
        if "*" not in c["canonicalSmiles"] and "molarMass" not in d:
            mol = Chem.MolFromSmiles(c["canonicalSmiles"])
            if mol is not None:
                d["molarMass"] = Descriptors.MolWt(mol)
        out.append(d)
    return out


def dump(path: Path) -> None:
    result: dict = {}
    for label, comps, wt, mn in cmp42.cases():
        comps = [{**c, "tgChoice": "simple"} if "*" in c["canonicalSmiles"] else c for c in comps]
        comps = supplement(comps, wt)
        code, tgm = eng.handle_tg_mixing({"components": comps, "wtPct": wt, "mn": mn})
        result[f"{label}／/tg/mixing"] = {"code": code, "body": tgm}
        for temp, sec in CONDITIONS:
            tag = f"{label}／{temp}°C／{sec}秒"
            an_code, an = eng.handle_crosslink_analyze({"components": comps, "cureTempC": temp, "cureTimeMin": sec / 60.0})
            result[f"{tag}／/crosslink/analyze"] = {"code": an_code, "body": an}
            if an_code == 200:
                res = an.get("result", an)
                solid = {"unit": "wt%", "components": [{**c, "amount": wt.get(c["id"], 0)} for c in comps]}
                ccode, cure = eng.handle_crosslink_cure({"result": res, "solid": solid, "wtPct": wt, "mn": mn, "cureTempC": temp})
                result[f"{tag}／/crosslink/cure"] = {"code": ccode, "body": cure}
    for label, comps, wt, (temp, sec) in EXTRA:
        comps = supplement(comps, wt)
        mn = {c["id"]: 1000.0 for c in comps if "*" in c["canonicalSmiles"]}
        comps = [{**c, "tgChoice": "simple"} if "*" in c["canonicalSmiles"] else c for c in comps]
        code, tgm = eng.handle_tg_mixing({"components": comps, "wtPct": wt, "mn": mn})
        result[f"{label}／/tg/mixing"] = {"code": code, "body": tgm}
        an_code, an = eng.handle_crosslink_analyze({"components": comps, "cureTempC": temp, "cureTimeMin": sec / 60.0})
        result[f"{label}／{temp}°C／{sec}秒／/crosslink/analyze"] = {"code": an_code, "body": an}
        if an_code == 200:
            res = an.get("result", an)
            solid = {"unit": "wt%", "components": [{**c, "amount": wt.get(c["id"], 0)} for c in comps]}
            ccode, cure = eng.handle_crosslink_cure({"result": res, "solid": solid, "wtPct": wt, "mn": mn, "cureTempC": temp})
            result[f"{label}／{temp}°C／{sec}秒／/crosslink/cure"] = {"code": ccode, "body": cure}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(f"{len(result)} 筆請求 → {path}")


# 只允許說明文字改變的鍵（任務卡第四節：三個公開配方與固定範例的數值全部不變，只允許說明文字改變）
TEXT_KEYS = {"text", "notes", "items", "clauses", "reasons", "message"}


def compare(p_before: Path, p_after: Path) -> None:
    a = json.loads(p_before.read_text(encoding="utf-8"))
    b = json.loads(p_after.read_text(encoding="utf-8"))
    changed = {k: cmp42.diff(a[k], b[k]) for k in a}
    changed = {k: v for k, v in changed.items() if v}
    print(f"{len(a)} 筆請求，{len(changed)} 筆有差異")
    for k, d in changed.items():
        print(f"- {k}（{len(d)} 處）")
        for line in d:
            print("    " + line[:300])


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
