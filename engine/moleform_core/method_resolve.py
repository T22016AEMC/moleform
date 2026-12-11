"""書的方法與新方法的取捨（任務 P8-8；D07、D08、D74 補註，D76）。

- 介電常數：書（式 11.8；共聚物 ε ＝ (Σx·ΣP_V ÷ Σx·M)²，P_V 本來就可加成）算得出用書，算不出時小分子用文獻值，再不行用新方法。
- 折射率：新方法（D07 補註 2）；小分子有文獻值時用文獻值。
- Tg（簡易）：書的基團加成算得出用書（含 D54 校準基團；共聚物 Tg ＝ Σx·ΣYg ÷ Σx·ΣM，Yg 可加成），算不出用新方法補，標參考趨勢。
- 溶解度參數：書（Hoftyzer–Van Krevelen）三分量都算得出用書；否則小分子用文獻值，聚合物用新方法（不含 xtb）補齊四個量。
書的計算一律經 `book_writing.with_rewrites`（同一結構不同寫法結果相同）。回傳 {value, unit, source, status, method, note, reason?, book?}。
"""

from __future__ import annotations

import math
from typing import Any, Mapping

from . import book_writing as bw
from . import dielectric as de
from . import property_methods as pm
from . import tg as tgm

BOOK = "book"


def _smiles_of(spec: Mapping[str, Any]) -> str | None:
    s = spec.get("smiles")
    if isinstance(s, str) and s.strip() != "":
        return s
    units = spec.get("units")
    if isinstance(units, list) and len(units) == 1 and isinstance(units[0], Mapping):
        return units[0].get("smiles")
    return None


def _new(spec: Mapping[str, Any], prop: str, reason: str | None) -> dict[str, Any]:
    try:
        pred = pm.predict_spec(spec)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        return {"value": None, "unit": pm.UNITS[prop], "source": "—", "status": "missing", "method": None, "note": "", "reason": f"新方法無法計算：{e}"}
    q = pm.new_quantity(pred, prop)
    if reason:
        q["note"] = "；".join(x for x in (f"書的方法算不出（{reason}），改用新方法補", q["note"]) if x)
    return q


def book_dielectric(smiles: str) -> dict[str, Any]:
    return bw.with_rewrites(de.compute_dielectric, smiles)


def resolve_epsilon(spec: Mapping[str, Any]) -> dict[str, Any]:
    parts = pm.unit_parts(spec)
    if parts is not None:
        books = [book_dielectric(s) for s, _x in parts]
        if all(b["status"] == "ok" for b in books):
            sum_pv = sum(x * b["sumPV"] for (_s, x), b in zip(parts, books))
            mass = sum(x * b["unitMass"] for (_s, x), b in zip(parts, books))
            return {"value": (sum_pv / mass) ** 2, "unit": "", "source": de.DIELECTRIC_MODEL, "status": "predicted", "method": BOOK,
                    "note": "共聚物：書的 P_V 與單元質量依莫耳分率加成（式 11.8）"}
        return _new(spec, "dielectric_constant", "共聚物有單元缺極化基團")
    smiles = _smiles_of(spec)
    if smiles is None:
        return {"value": None, "unit": "", "source": "—", "status": "missing", "method": None, "note": "", "reason": "沒有提供介電常數（epsilon 或 smiles）"}
    b = book_dielectric(smiles)
    if b["status"] == "invalid":
        raise ValueError(b["message"])
    if b["status"] == "ok":
        note = b.get("bookWriting", {}).get("note", "") if isinstance(b.get("bookWriting"), dict) else ""
        return {"value": b["epsPrimary"], "unit": "", "source": de.DIELECTRIC_MODEL, "status": "predicted", "method": BOOK, "note": note, "book": b}
    if "*" not in smiles:
        lit = pm.small_literature(smiles, "dielectric_constant")
        if lit is not None:
            return pm.literature_quantity(lit[0], lit[1], "dielectric_constant")
    why = "極化表缺基團" if b["status"] == "missing" else "書的極化基團表只適用聚合物重複單元"
    return _new(spec, "dielectric_constant", why)


def resolve_refractive_index(spec: Mapping[str, Any]) -> dict[str, Any]:
    smiles = _smiles_of(spec)
    if pm.unit_parts(spec) is None and smiles is not None and "*" not in smiles:
        lit = pm.small_literature(smiles, "refractive_index")
        if lit is not None:
            return pm.literature_quantity(lit[0], lit[1], "refractive_index")
    return _new(spec, "refractive_index", None)


def book_tg(smiles: str) -> dict[str, Any]:
    return bw.with_rewrites(tgm.compute_tg, smiles)


def resolve_tg(spec: Mapping[str, Any]) -> dict[str, Any]:
    """聚合物的 Tg（簡易）：書 ＞ 新方法。小分子不計算（D56）。"""
    parts = pm.unit_parts(spec)
    if parts is not None:
        books = [book_tg(s) for s, _x in parts]
        if all(b["status"] == "ok" for b in books):
            yg = sum(x * b["sumYg"] for (_s, x), b in zip(parts, books))
            m = sum(x * b["sumM"] for (_s, x), b in zip(parts, books))
            return {"value": yg / m, "unit": "K", "source": tgm.TG_MODEL, "status": "predicted", "method": BOOK,
                    "note": "共聚物：書的 Yg 與 M 依莫耳分率加成（Tg ＝ Σx·ΣYg ÷ Σx·ΣM）", "containsCalibrated": any(b["containsCalibrated"] for b in books)}
        return _new(spec, "tg", "共聚物有單元缺 Yg 基團")
    smiles = _smiles_of(spec)
    if smiles is None:
        raise ValueError("沒有結構")
    b = book_tg(smiles)
    if b["status"] == "invalid":
        raise ValueError(b["message"])
    if b["status"] == "ok" and math.isfinite(b["tgK"]):
        return {"value": b["tgK"], "unit": "K", "source": tgm.TG_MODEL, "status": "predicted", "method": BOOK, "note": "",
                "containsCalibrated": b["containsCalibrated"], "book": b}
    return _new(spec, "tg", "Yg 基團表缺基團")


HSP_KEYS = ("deltaD", "deltaP", "deltaH", "delta")
PROP_OF = {"deltaD": "hsp_d", "deltaP": "hsp_p", "deltaH": "hsp_h", "delta": "solubility_parameter"}


def hsp_score(r: Any) -> int:
    q = (r or {}).get("quantities") or {} if isinstance(r, dict) else {}
    return sum(1 for k in HSP_KEYS if (q.get(k) or {}).get("value") is not None)


def book_hsp(smiles: str, volume: float | None = None, density: float | None = None) -> dict[str, Any]:
    from . import hsp

    return bw.with_rewrites(hsp.compute_hsp, smiles, volume, density, score=hsp_score)


def _book_copolymer_hsp(parts: list[tuple[str, float]]) -> dict[str, Any] | None:
    """共聚物的書 HSP：各單元 ΣFd、ΣFp²、ΣEh 與 V 依莫耳分率加成（式 7.22–7.24 的基團加成）；任一單元缺值時回傳 None。"""
    from . import hsp

    books = [book_hsp(s) for s, _x in parts]
    if any(hsp_score(b) < 4 or not b.get("volume") for b in books):
        return None
    v = sum(x * b["volume"]["value"] for (_s, x), b in zip(parts, books))
    fd = sum(x * b["sums"]["sumFd"] for (_s, x), b in zip(parts, books))
    fp2 = sum(x * b["sums"]["sumFp2"] for (_s, x), b in zip(parts, books))
    eh = sum(x * b["sums"]["sumEh"] for (_s, x), b in zip(parts, books))
    d, p, h = fd / v, math.sqrt(fp2) / v, math.sqrt(eh / v)
    src = hsp.HSP_MODEL + "；共聚物：各單元 ΣFd、ΣFp²、ΣEh 與 V 依莫耳分率加成"
    q = {"deltaD": d, "deltaP": p, "deltaH": h, "delta": hsp.total_delta(d, p, h)}
    return {"quantities": {k: {"value": val, "unit": hsp.HSP_UNIT, "source": src, "status": "predicted", "method": BOOK, "note": ""} for k, val in q.items()},
            "method": BOOK, "volume": v}


def fill_hsp(smiles: str, spec: Mapping[str, Any], book: Mapping[str, Any]) -> dict[str, Any] | None:
    """書的 HSP（book_hsp 結果）三分量齊全時回傳 None（照用書）；否則回傳替代的 quantities：
    共聚物書的加成 ＞ 小分子文獻值 ＞ 新方法（不含 xtb，四個量一起補）。"""
    parts = pm.unit_parts(spec)
    if parts is None and hsp_score(book) == 4:
        return None
    if parts is not None:
        cb = _book_copolymer_hsp(parts)
        if cb is not None:
            return cb
    small = "*" not in smiles and parts is None
    if small:
        lits = {k: pm.small_literature(smiles, PROP_OF[k]) for k in HSP_KEYS}
        if all(v is not None for v in lits.values()):
            return {"quantities": {k: pm.literature_quantity(lits[k][0], lits[k][1], PROP_OF[k]) for k in HSP_KEYS}, "method": "literature"}
    pred = pm.predict_spec(spec if parts is not None else {"smiles": smiles})
    out = {k: pm.new_quantity(pred, PROP_OF[k]) for k in HSP_KEYS}
    return {"quantities": out, "method": "newMethod", "volume": pred["vm"]}
