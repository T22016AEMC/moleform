"""任務 P8-51：新舊對照。沿用 p8-50-compare.py 的同一批 70 筆請求（/tg/mixing、/crosslink/analyze、/crosslink/cure），
再對每個成分結構補送各物性端點（/tg、/cte、/moisture、/modulus、/dielectric、/hsp、/surface-tension、/wetting、/tm、/td、/free-volume、/vm、/vw）
與每個配方的 /mixture-moisture、/mixture-density、/mixture-dielectric（吸濕量另跑沒有與有硬化條件的兩種）。
改前（git archive HEAD）與改後各跑一次 dump，再 compare：數值差異依端點分類，任務卡第七節 E 允許改變的類別各列變化最大的 5 筆，
其餘類別（以及允許類別中不該動的欄位）必須是 0 筆。
執行：
  engine/.venv/Scripts/python scripts/verification/p8-51-compare.py dump <輸出 JSON>
  engine/.venv/Scripts/python scripts/verification/p8-51-compare.py compare <改前 JSON> <改後 JSON>
舊引擎：git archive HEAD engine src/data scripts/verification 到暫存資料夾，把本檔複製進去，在那裡執行 dump。
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


base = load("p8-50-compare")
cmp42 = base.cmp42

UNIT_PATHS = ["/tg", "/vw", "/vm", "/cte", "/modulus", "/dielectric", "/hsp", "/surface-tension", "/tm", "/td", "/free-volume"]


def dump(path: Path) -> None:
    tmp = path.with_suffix(".base.json")
    base.dump(tmp)
    result: dict = json.loads(tmp.read_text(encoding="utf-8"))
    tmp.unlink()
    seen: set[str] = set()
    recipes = [(label, comps, wt) for label, comps, wt, _mn in cmp42.cases()] + [(label, comps, wt) for label, comps, wt, _t in base.EXTRA]
    for _label, comps, _wt in recipes:
        for c in comps:
            smi = c["canonicalSmiles"]
            if smi in seen:
                continue
            seen.add(smi)
            polymer = "*" in smi
            for p in UNIT_PATHS:
                if not polymer and p in ("/tg", "/tm", "/td", "/free-volume", "/modulus"):
                    continue
                body = {"smiles": smi, **({"rh": 0.7} if p == "/moisture" else {})}
                code, out = eng.POST_ROUTES[p](body)
                result[f"成分 {smi}／{p}"] = {"code": code, "body": out}
            code, out = eng.handle_moisture({"smiles": smi, "rh": 0.7})
            result[f"成分 {smi}／/moisture"] = {"code": code, "body": out}
            if polymer:
                for liquid in ("O", "c1ccccc1"):
                    code, out = eng.handle_wetting({"solid": {"smiles": smi}, "liquid": {"smiles": liquid}})
                    result[f"成分 {smi}／/wetting {liquid}"] = {"code": code, "body": out}
    for label, comps, wt, _mn in [(a, b, c, d) for a, b, c, d in cmp42.cases()] + [(a, b, c, {}) for a, b, c, _t in base.EXTRA]:
        total = sum(wt.get(c["id"], 0) for c in comps)
        mix = [{"name": c["name"], "w": wt.get(c["id"], 0) / total, "smiles": c["canonicalSmiles"]} for c in comps if wt.get(c["id"], 0) > 0 and c.get("category") != "Catalyst/Initiator"]
        if not mix:
            continue
        tot2 = sum(m["w"] for m in mix)
        mix = [{**m, "w": m["w"] / tot2} for m in mix]
        for p, body in (("/mixture-density", {"components": mix}), ("/mixture-dielectric", {"basis": "mass", "components": mix}), ("/mixture-moisture", {"rh": 0.7, "components": mix})):
            code, out = eng.POST_ROUTES[p](body)
            result[f"配方 {label}／{p}"] = {"code": code, "body": out}
        cure = {"components": [{"id": c["id"], "name": c["name"], "category": c.get("category", "Resin"), "canonicalSmiles": c["canonicalSmiles"]} for c in comps if wt.get(c["id"], 0) > 0 and c.get("category") != "Catalyst/Initiator"]}
        code, out = eng.handle_mixture_moisture({"rh": 0.7, "components": mix, "cure": {**cure, "cureTempC": 180, "cureTimeMin": 3}}) if _supports_cure() else (0, {})
        result[f"配方 {label}／/mixture-moisture 180°C／180秒"] = {"code": code, "body": out}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(f"{len(result)} 筆請求 → {path}")


def _supports_cure() -> bool:
    return hasattr(eng, "_cured_mixture_value")


# ---- 比對：數值差異依端點分類 ----
CATEGORIES = [
    ("Tg、混合 Tg 與相關（流動、固化預測）", re.compile(r"／(/tg|/tg/mixing|/crosslink/cure|/viscosity)(\s|$)")),
    ("聚合物表面張力與接觸角相關", re.compile(r"／(/surface-tension|/wetting|/interfacial)")),
    ("總 δ", re.compile(r"／/hsp")),
    ("Tg 以下熱膨脹", re.compile(r"／/cte")),
    ("吸濕量", re.compile(r"／(/moisture|/mixture-moisture)")),
]
NUM = re.compile(r"^(?P<where>.*): (?P<a>-?[\d.eE+-]+) → (?P<b>-?[\d.eE+-]+)$")
TEXTY = re.compile(r"/(text|notes?|items|clauses|reasons?|message|source|basis|label|tgNote|methodNote|tgSourceLabel|flags|warnings|hint|reason|missingReason|tgModel|disclaimer|judgement|_text)\b")


def diffs(a, b, where=""):
    out = []
    if type(a) is not type(b):
        return [(where, a, b)]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append((f"{where}/{k}", a.get(k, "（無）"), b.get(k, "（無）")))
            else:
                out += diffs(a[k], b[k], f"{where}/{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [(where, f"長度{len(a)}", f"長度{len(b)}")]
        for i, (p, q) in enumerate(zip(a, b)):
            out += diffs(p, q, f"{where}[{i}]")
        return out
    return [] if a == b else [(where, a, b)]


def compare(p_before: Path, p_after: Path) -> None:
    a = json.loads(p_before.read_text(encoding="utf-8"))
    b = json.loads(p_after.read_text(encoding="utf-8"))
    keys = sorted(set(a) | set(b))
    cat_rows: dict[str, list] = {name: [] for name, _ in CATEGORIES}
    other: list = []
    text_only = 0
    for k in keys:
        if k not in a or k not in b:
            other.append((k, "（新增或移除的請求）", "", ""))
            continue
        for where, x, y in diffs(a[k], b[k]):
            numeric = isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool)
            if not numeric:
                if TEXTY.search(where) or isinstance(x, str):
                    text_only += 1
                    continue
            rel = abs(y - x) / abs(x) if numeric and x else float("inf")
            for name, rx in CATEGORIES:
                if rx.search(k):
                    cat_rows[name].append((rel, k, where, x, y))
                    break
            else:
                other.append((k, where, x, y))
    print(f"請求 {len(keys)} 筆；只有說明文字不同的欄位 {text_only} 處（不列）")
    for name, rows in cat_rows.items():
        keys_changed = {r[1] for r in rows}
        print(f"\n## {name}：{len(keys_changed)} 筆請求、{len(rows)} 個欄位改變")
        # 欄位種類（去掉索引與請求名稱）：確認只有該類別預期的欄位在變
        kinds: dict[str, int] = {}
        for _rel, k, where, _x, _y in rows:
            kind = re.sub(r"\[\d+\]", "[]", f"{k.split('／')[-1].split(' ')[0]}{where}")
            kinds[kind] = kinds.get(kind, 0) + 1
        for kind, n in sorted(kinds.items()):
            print(f"    欄位 {kind}（{n}）")
        valued = [r for r in rows if isinstance(r[3], (int, float)) and isinstance(r[4], (int, float)) and "/uncertainty/" not in r[2] and not r[2].endswith("/code") and r[0] != float("inf") and "curve[" not in r[2]]
        for rel, k, where, x, y in sorted(valued, key=lambda r: -(r[0] if r[0] != float("inf") else 1e9))[:5]:
            print(f"  最大變化：{k}{where}: {str(x)[:40]} → {str(y)[:40]}" + (f"（{rel * 100:+.1f} %）" if rel != float("inf") else ""))
    print(f"\n## 其他類別：{len(other)} 個欄位改變（應為 0）")
    for k, where, x, y in other[:40]:
        print(f"  {k}{where}: {str(x)[:60]} → {str(y)[:60]}")


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
