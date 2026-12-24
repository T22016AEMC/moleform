"""任務 P8-42：三個公開代表配方與 p7-3 固定範例（4A、4B、補充案例 1、2）的新舊對照。
同一批請求（/tg/mixing、/crosslink/analyze、/crosslink/cure、/surface-gradient 不含）用引擎各跑一次，輸出完整回覆；
改前（HEAD 匯出）與改後各跑一次，再用 compare 子命令逐位比對。
執行：
  engine/.venv/Scripts/python scripts/verification/p8-42-compare.py dump <輸出 JSON>
  engine/.venv/Scripts/python scripts/verification/p8-42-compare.py compare <改前 JSON> <改後 JSON>
舊引擎：git archive HEAD engine src/data scripts/verification 到暫存資料夾，在那裡執行 dump。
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


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


r21 = load("p8-21-recipes")
r73 = load("p7-3-cure")


def cases() -> list[tuple[str, list[dict], dict, dict]]:
    out = []
    for label, r in r21.RECIPES.items():
        solid = [c for c in r["components"] if c["category"] != "Solvent"]
        total = sum(c["amount"] for c in solid)
        out.append((f"配方{label}", solid, {c["id"]: 100 * c["amount"] / total for c in solid}, dict(r["mn"])))
    for label, _desc, comps, wt in r73.CASES:
        mn = {}
        for c in comps:
            p = c.get("polymer") or {}
            if "mnInput" in p:
                mn[c["id"]] = p["mnInput"]
            elif "mwInput" in p:
                mn[c["id"]] = p["mwInput"] / (p.get("pdiInput") or 2.0)  # 介面預設 PDI 2（舊規則）；新規則只對酚醛類改用 Mw 估算，由介面補 PDI
        out.append((label, comps, wt, mn))
    return out


def dump(path: Path) -> None:
    result: dict = {}
    for label, comps, wt, mn in cases():
        comps = [{**c, "tgChoice": "simple"} if "*" in c["canonicalSmiles"] else c for c in comps]
        code, tgm = eng.handle_tg_mixing({"components": comps, "wtPct": wt, "mn": mn})
        result[f"{label}／/tg/mixing"] = {"code": code, "body": tgm}
        an_code, an = eng.handle_crosslink_analyze({"components": comps, "cureTempC": 150})
        result[f"{label}／/crosslink/analyze"] = {"code": an_code, "body": an}
        if an_code == 200:
            res = an.get("result", an)
            ccode, cure = eng.handle_crosslink_cure({"result": res, "solid": {"unit": "wt%", "components": [{**c, "amount": wt.get(c["id"], 0)} for c in comps]}, "wtPct": wt, "mn": mn, "cureTempC": 150})
            result[f"{label}／/crosslink/cure"] = {"code": ccode, "body": cure}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(f"{len(result)} 筆請求 → {path}")


def diff(a, b, where: str = "") -> list[str]:
    if type(a) is not type(b):
        return [f"{where}: {a!r} → {b!r}"]
    if isinstance(a, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append(f"{where}/{k}: （新增）{str(b[k])[:80]}")
            elif k not in b:
                out.append(f"{where}/{k}: （移除）")
            else:
                out += diff(a[k], b[k], f"{where}/{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{where}: 長度 {len(a)} → {len(b)}"]
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in diff(p, q, f"{where}[{i}]")]
    return [] if a == b else [f"{where}: {str(a)[:90]!r} → {str(b)[:90]!r}"]


def compare(p_before: Path, p_after: Path) -> None:
    a = json.loads(p_before.read_text(encoding="utf-8"))
    b = json.loads(p_after.read_text(encoding="utf-8"))
    changed = {k: diff(a[k], b[k]) for k in a}
    changed = {k: v for k, v in changed.items() if v}
    print(f"{len(a)} 筆請求，{len(changed)} 筆有差異")
    for k, d in changed.items():
        print(f"- {k}（{len(d)} 處）")
        for line in d:
            print("    " + line[:260])


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(Path(sys.argv[2]))
    else:
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
