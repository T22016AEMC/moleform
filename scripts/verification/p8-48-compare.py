"""任務 P8-48：三個公開代表配方與 p7-3 固定範例（4A、4B、補充案例 1、2）的新舊對照。
沿用 p8-42-compare.py 的同一批 21 筆請求，三組條件（150 °C／180 秒、250 °C／180 秒、150 °C／3600 秒）各跑 /tg/mixing、
/crosslink/analyze、/crosslink/cure；為了走到濃度修正與起始溫度（介面也會傳），每個小分子補每分子質量、每個成分補 massRel（該配方的 wt%）。
改前（HEAD 匯出）與改後各跑一次 dump，再用 compare 逐位比對；數值不得有差異，只允許說明文字（text、notes、items、clauses 等）不同。
執行：
  engine/.venv/Scripts/python scripts/verification/p8-48-compare.py dump <輸出 JSON>
  engine/.venv/Scripts/python scripts/verification/p8-48-compare.py compare <改前 JSON> <改後 JSON>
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
