"""書的方法與新方法的取捨（任務 P8-8；D07、D08、D74 補註，D76）。

- 介電常數：書（式 11.8；共聚物 ε ＝ (Σx·ΣP_V ÷ Σx·M)²，P_V 本來就可加成）算得出用書，算不出時小分子依序用：實測值（溶劑資料表 ＞ 小分子實測表，approved 與 pending
  都可用，InChIKey 比對）＞ Bouteloup 2019 片段式模型（任務 P8-13；檢驗採用，見 `BOUTELOUP_ADOPTED`）＞ 描述值估算（含該模型沒有的極性片段時）。
- 折射率：新方法（D07 補註 2）；小分子有文獻值時用文獻值。
- Tg（簡易）：書的基團加成算得出用書（含 D54 校準基團；共聚物 Tg ＝ Σx·ΣYg ÷ Σx·ΣM，Yg 可加成），算不出用新方法補，標參考趨勢。
- HSP（任務 P8-9，D77）：`resolve_hsp`；小分子 文獻值 ＞ SP2008；聚合物 Table 7.8 ＞ 書（Hoftyzer–Van Krevelen，三分量齊全）＞ SP2008。
書的計算一律經 `book_writing.with_rewrites`（同一結構不同寫法結果相同）。回傳 {value, unit, source, status, method, note, reason?, book?}。
"""

from __future__ import annotations

import math
from typing import Any, Mapping

from . import book_writing as bw
from . import dielectric as de
from . import dielectric_bouteloup as bt
from . import property_methods as pm
from . import tg as tgm

BOOK = "book"
BOUTELOUP = "bouteloup2019"
# 任務 P8-13 第 10 點：事先定好的規則（Bouteloup 法在它算得出的分子上的平均絕對誤差 < 舊方法在同一批分子上的）；
# engine/scripts/p8_13_bouteloup_check.py 只跑一次：43 筆算得出，1.69 對 8.49 → 採用（docs/reports/P8-13-結果.md）。
BOUTELOUP_ADOPTED = True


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
            return {"value": (sum_pv / mass) ** 2, "unit": "", "source": de.DIELECTRIC_MODEL, "status": "predicted", "method": BOOK, "uncertainty": pm.uncertainty("book", "dielectric_constant", "book"),
                    "note": "共聚物：書的 P_V 與單元質量依莫耳分率加成（式 11.8）；" + pm.uncertainty_text(pm.uncertainty("book", "dielectric_constant", "book"))}
        return _new(spec, "dielectric_constant", "共聚物有單元缺極化基團")
    smiles = _smiles_of(spec)
    if smiles is None:
        return {"value": None, "unit": "", "source": "—", "status": "missing", "method": None, "note": "", "reason": "沒有提供介電常數（epsilon 或 smiles）"}
    b = book_dielectric(smiles)
    if b["status"] == "invalid":
        raise ValueError(b["message"])
    if b["status"] == "ok":
        note = b.get("bookWriting", {}).get("note", "") if isinstance(b.get("bookWriting"), dict) else ""
        note = "；".join(x for x in (note, pm.uncertainty_text(pm.uncertainty("book", "dielectric_constant", "book"))) if x)
        return {"value": b["epsPrimary"], "unit": "", "source": de.DIELECTRIC_MODEL, "status": "predicted", "method": BOOK, "note": note, "book": b,
                "uncertainty": pm.uncertainty("book", "dielectric_constant", "book")}
    why = "極化表缺基團" if b["status"] == "missing" else "書的極化基團表只適用聚合物重複單元"
    if "*" not in smiles:
        # 任務 P8-13：實測值（溶劑資料表 ＞ 小分子實測表）＞ Bouteloup 2019 ＞ 描述值估算
        lit = pm.small_dielectric_literature(smiles)
        if lit is not None:
            return pm.small_dielectric_literature_quantity(lit)
        bq, bwhy = bouteloup_epsilon(smiles) if BOUTELOUP_ADOPTED else (None, None)
        if bq is not None:
            return bq
        if bwhy:
            why = f"{why}；{bwhy}"
        q = _new(spec, "dielectric_constant", why)
        if q.get("value") is not None:
            q["note"] = "估算值（描述值估算）：" + q["note"]
        return q
    return _new(spec, "dielectric_constant", why)


def bouteloup_epsilon(smiles: str) -> tuple[dict[str, Any] | None, str | None]:
    """小分子的 Bouteloup 2019 估算（任務 P8-13）。回傳（結果列, 算不出的原因）；算不出（含未涵蓋片段）時結果列為 None，呼叫端改用描述值估算。"""
    a = bt.analyze(smiles)
    if a["status"] == "invalid":
        return None, None
    if a["status"] == "unsupported":
        miss = "、".join(u["smiles"] for u in a["unmatched"])
        return None, f"Bouteloup 2019 法算不出（片段表沒有這些極性片段：{miss}）"
    try:
        inp = pm.bouteloup_inputs(smiles)
        r = bt.estimate(smiles, inp["vm"], inp["nD"])
    except Exception as e:  # noqa: BLE001
        return None, f"Bouteloup 2019 法無法計算：{e}"
    unc = pm.small_dielectric_uncertainty(r["value"], "bouteloup2019")
    if len(a["fragments"]) >= 2:  # 任務 P8-14 第 10 點：2 個以上極性片段的分子，± 用多片段那群（少於 5 筆時為 29 筆有極性片段分子）的平均絕對誤差
        multi = pm.uncertainty("small", "dielectric_constant", "bouteloup2019@multi-fragment")
        if multi is not None:
            unc = {**multi, "basis": f"{multi['basis']}（含 {len(a['fragments'])} 個極性片段；2 個以上極性片段那群只有 4 筆，改用 29 筆有極性片段分子）", "segment": "multi-fragment"}
    if a["status"] == "nonpolar":
        frag = "沒有極性片段，εr ＝ nD²（論文式 1 的 gμ² ＝ 0 特例）"
    else:
        names: dict[str, int] = {}
        for f in a["fragments"]:
            names[f["name"]] = names.get(f["name"], 0) + 1
        frag = "極性片段：" + "、".join(f"{k}×{v}" if v > 1 else k for k, v in names.items()) + f"；gμ² ＝ {r['gmu2']:.4g} D²"
    note = "；".join(x for x in (
        f"估算值：{bt.MODEL_NAME}（t0 ＝ {bt.T0:g}，T ＝ {bt.TEMPERATURE_K:g} K）", frag,
        f"Vm ＝ {inp['vm']:.4g} cm³/mol（{inp['vmSource']}）", f"nD ＝ {inp['nD']:.4g}（{inp['nDSource']}）", pm.uncertainty_text(unc)) if x)  # fmt: skip
    return {"value": r["value"], "unit": "", "source": bt.MODEL_NAME, "status": pm.NEW_STATUS, "method": BOUTELOUP, "note": note, "uncertainty": unc, "bouteloup": {
        "fragments": a["fragments"], "gmu2": r["gmu2"], "vm": inp["vm"], "nD": inp["nD"]}}, None  # fmt: skip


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
            return {"value": yg / m, "unit": "K", "source": tgm.TG_MODEL, "status": "predicted", "method": BOOK, "uncertainty": pm.uncertainty("book", "tg", "book"),
                    "note": "共聚物：書的 Yg 與 M 依莫耳分率加成（Tg ＝ Σx·ΣYg ÷ Σx·ΣM）；" + pm.uncertainty_text(pm.uncertainty("book", "tg", "book")), "containsCalibrated": any(b["containsCalibrated"] for b in books)}
        return _new(spec, "tg", "共聚物有單元缺 Yg 基團")
    smiles = _smiles_of(spec)
    if smiles is None:
        raise ValueError("沒有結構")
    b = book_tg(smiles)
    if b["status"] == "invalid":
        raise ValueError(b["message"])
    if b["status"] == "ok" and math.isfinite(b["tgK"]):
        return {"value": b["tgK"], "unit": "K", "source": tgm.TG_MODEL, "status": "predicted", "method": BOOK, "note": pm.uncertainty_text(pm.uncertainty("book", "tg", "book")), "uncertainty": pm.uncertainty("book", "tg", "book"),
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
    return {"quantities": {k: {"value": val, "unit": hsp.HSP_UNIT, "source": src, "status": "predicted", "method": BOOK, "note": "",
                                "uncertainty": pm.uncertainty("polymer", {"deltaD": "hsp_d", "deltaP": "hsp_p", "deltaH": "hsp_h", "delta": "hsp_total"}[k], "book_hvk")} for k, val in q.items()},
            "method": BOOK, "volume": v}


def _hq(value: float | None, source: str, status: str, note: str = "", unc: dict[str, Any] | None = None, method: str = "") -> dict[str, Any]:
    from . import hsp

    return {"value": value, "unit": hsp.HSP_UNIT, "source": source, "status": "missing" if value is None else status, "method": method, "note": note, "uncertainty": unc}


def sp2008_unit(smiles: str) -> dict[str, Any]:
    """一個成分（小分子或一種重複單元）的 SP2008 HSP。只缺 δD 時 δD 由折射率換算（使用者 2026-12-11 決定，D77）；
    δP 或 δH 算不出時整組回 missing。回傳 {status, values{d,p,hb,total}, notes, reason?, dFromN, sp}。"""
    from . import hsp_sp2008 as sp

    r = sp.compute(smiles)
    vals = dict(r["values"])
    notes = list(r.get("notes", []))
    d_from_n = None
    if r["status"] == "missing":
        return {"status": "missing", "reason": r["reason"], "values": vals, "notes": notes, "dFromN": None, "sp": r}
    if vals["p"] is None or vals["hb"] is None:
        why = "；".join(v for k, v in r.get("reasons", {}).items() if k in ("p", "hb"))
        # 任務 P8-10（D77 補註）：δP 或 δH 算不出、δD 算得出時，δD 照常用 SP2008，其餘列入仍缺（不把缺值當 0）
        status = "partial" if vals["d"] is not None else "missing"
        vals["total"] = None
        return {"status": status, "reason": why, "values": vals, "notes": notes, "dFromN": None, "sp": r}
    if vals["d"] is None:
        d_from_n = pm.delta_d_from_n(smiles)
        vals["d"] = d_from_n["value"]
        notes.append(f"δD 由折射率換算（SP2008 {r['reasons'].get('d', '缺 δD 值')}）：δD² ＝ c0 ＋ c1·(n²−1)/(n²+2)，n ＝ {d_from_n['n']:.4f}（新方法）")
    vals["total"] = math.sqrt(vals["d"] ** 2 + vals["p"] ** 2 + vals["hb"] ** 2)
    return {"status": "ok", "values": vals, "notes": notes, "dFromN": d_from_n, "sp": r}


def _sp_uncertainty(small: bool, comp: str, d_from_n: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if comp == "d" and d_from_n is not None:
        return d_from_n["uncertainty"]
    if comp == "total" and d_from_n is not None:
        return None
    return pm.uncertainty("small" if small else "polymer", {"d": "hsp_d", "p": "hsp_p", "hb": "hsp_h", "total": "hsp_total"}[comp], "sp2008")


SP_KEYS = {"deltaD": "d", "deltaP": "p", "deltaH": "hb", "delta": "total"}


def _sp_result(units: list[tuple[str, float]], small: bool) -> dict[str, Any]:
    """SP2008（含共聚物：各單元以內聚能 δ²·Vm 加權，Vm 用新方法，同 P8-8 的加權）。"""
    from . import hsp_sp2008 as sp

    res = [(sp2008_unit(s), x, s) for s, x in units]
    bad = [(u, s) for u, _x, s in res if u["status"] != "ok"]
    if bad and all(u["status"] == "partial" or u["status"] == "ok" for u, _x, _s in res) and all(u["dFromN"] is None for u, _x, _s in res):
        return _sp_partial(res, small)
    if bad:
        why = "；".join(f"{s}：{u['reason']}" if len(units) > 1 else u["reason"] for u, s in bad)
        q = {k: _hq(None, sp.MODEL, "missing") for k in HSP_KEYS}
        return {"status": "missing", "method": "sp2008", "quantities": q, "reasons": {k: why for k in HSP_KEYS}, "notes": []}
    notes: list[str] = []
    d_from_n = next((u["dFromN"] for u, _x, _s in res if u["dFromN"] is not None), None)
    if len(res) == 1:
        u = res[0][0]
        vals = u["values"]
        notes = u["notes"] + [u["sp"]["groupsText"]]
        vm = None
    else:
        vms = [pm.predict_unit(s)["vm"] for _u, _x, s in res]
        vm = sum(x * v for (_u, x, _s), v in zip(res, vms))
        vals = {c: math.sqrt(sum(x * u["values"][c] ** 2 * v for (u, x, _s), v in zip(res, vms)) / vm) for c in ("d", "p", "hb")}
        vals["total"] = math.sqrt(sum(vals[c] ** 2 for c in ("d", "p", "hb")))
        notes = ["共聚物：各單元分別以 SP2008 計算，再以內聚能 δ²·Vm 依莫耳分率加權（Vm 用新方法）"]
        for i, (u, x, _s) in enumerate(res, 1):
            notes.append(f"單元 {i}（x = {x:.4g}）：" + "；".join(u["notes"] + [u["sp"]["groupsText"]]))
    src = sp.MODEL
    q = {}
    for k, c in SP_KEYS.items():
        unc = _sp_uncertainty(small, c, d_from_n)
        source = src + ("；δD 由新方法折射率換算（SP2008 缺該基團的 δD 值）" if k in ("deltaD", "delta") and d_from_n is not None else "") + ("；總 δ ＝ √(δD² ＋ δP² ＋ δH²)" if k == "delta" else "")
        q[k] = _hq(vals[c], source, "predicted", "；".join(notes), unc, "sp2008")
    if d_from_n is not None and q["delta"]["uncertainty"] is None:
        q["delta"]["uncertainty"] = pm.uncertainty("small" if small else "polymer", "hsp_total", "sp2008")
    return {"status": "ok", "method": "sp2008", "quantities": q, "reasons": {}, "notes": notes, "dFromN": d_from_n is not None,
            **({"volume": {"value": vm, "unit": "cm³/mol", "basis": "新方法（共聚物加權）"}} if vm else {})}


BOOK_F_NOTE = "書 Table 7.10 的 –F 只有 Fd，Fp、Eh 印「–」"


def _sp_partial(res: list[tuple[dict[str, Any], float, str]], small: bool) -> dict[str, Any]:
    """只算得出 δD（例如含 CF2 的含氟結構）：δD 用 SP2008，δP、δH、總 δ 為缺值並寫明缺什麼（任務 P8-10，使用者 2026-12-14 決定）。"""
    from . import hsp_sp2008 as sp

    why = "；".join(dict.fromkeys(u["reason"] for u, _x, _s in res if u["status"] == "partial"))
    if any("F" in s for _u, _x, s in res):
        why += f"；{BOOK_F_NOTE}，書的方法也算不出 δP、δH"
    if len(res) == 1:
        d = res[0][0]["values"]["d"]
        notes = res[0][0]["notes"] + [res[0][0]["sp"]["groupsText"]]
    else:
        vms = [pm.predict_unit(s)["vm"] for _u, _x, s in res]
        vm = sum(x * v for (_u, x, _s), v in zip(res, vms))
        d = math.sqrt(sum(x * u["values"]["d"] ** 2 * v for (u, x, _s), v in zip(res, vms)) / vm)
        notes = ["共聚物：各單元 δD 以 SP2008 計算，再以 δ²·Vm 依莫耳分率加權（Vm 用新方法）"]
    q = {"deltaD": _hq(d, sp.MODEL, "predicted", "；".join(notes), pm.uncertainty("small" if small else "polymer", "hsp_d", "sp2008"), "sp2008")}
    reasons = {}
    for k in ("deltaP", "deltaH", "delta"):
        q[k] = _hq(None, sp.MODEL, "missing", method="sp2008")
        reasons[k] = why
    return {"status": "partial", "method": "sp2008", "quantities": q, "reasons": reasons, "notes": notes}


def resolve_hsp(smiles: str, spec: Mapping[str, Any], volume: float | None = None, density: float | None = None) -> dict[str, Any]:
    """HSP（任務 P8-20：結果帶 methodId，對應方法目錄）。使用順序見 `_resolve_hsp`。"""
    from . import method_catalog as mc

    out = _resolve_hsp(smiles, spec, volume, density)
    if isinstance(out, dict) and out.get("method") and out.get("status") in ("ok", "partial"):
        size = "small" if (pm.unit_parts(spec) is None and "*" not in smiles) else "polymer"
        try:
            out = {**out, "methodId": mc.method_id("hsp", out["method"], size)}
        except KeyError:
            pass
    return out


def _resolve_hsp(smiles: str, spec: Mapping[str, Any], volume: float | None = None, density: float | None = None) -> dict[str, Any]:
    """HSP 的使用順序（任務 P8-9，D77）：
    小分子：Hansen 文獻值（溶劑資料表 ＞ small_molecule_benchmark.csv）＞ SP2008；
    聚合物：書 Table 7.8 的值 ＞ Hansen 2007 Table A.2 的值（任務 P8-10）＞ 書的 Hoftyzer–Van Krevelen（三個分量都算得出）＞ SP2008；
    共聚物：書的加成（每個單元三分量都算得出）＞ SP2008（各單元加權）。書只算出部分分量時整組改用 SP2008，不混用。"""
    from . import hsp

    parts = pm.unit_parts(spec)
    small = parts is None and "*" not in smiles
    if small:
        lits = {k: pm.small_literature(smiles, PROP_OF[k]) for k in HSP_KEYS}
        if all(v is not None for v in lits.values()):
            q = {k: _hq(lits[k][0], f"文獻值：{lits[k][1]}", "literature", method="literature") for k in HSP_KEYS}  # type: ignore[index]
            return {"status": "ok", "method": "literature", "quantities": q, "reasons": {}, "notes": []}
        return _sp_result([(smiles, 1.0)], True)
    if parts is None:
        row = hsp.literature_polymer_row_for(smiles)
        if row is not None:
            src = f"文獻值：{row.source}（{row.name}）" + ("；總 δ ＝ √(δD² ＋ δP² ＋ δH²)" if row.table == "Table A.2" else "")
            vals = {"deltaD": row.delta_d, "deltaP": row.delta_p, "deltaH": row.delta_h, "delta": row.delta}
            method = "tableA.2" if row.table == "Table A.2" else "table7.8"
            notes = [row.notes] if row.table == "Table A.2" and row.notes else []
            q = {k: _hq(v, src, "literature", "；".join(notes), method=method) for k, v in vals.items()}
            return {"status": "ok", "method": method, "quantities": q, "reasons": {}, "notes": notes, "tableRow": row.id}
        book = book_hsp(smiles, volume, density)
        if book["status"] == "invalid":
            return book
        if hsp_score(book) == 4:
            out = {**book, "method": BOOK}
            out["quantities"] = {k: {**v, "method": BOOK, "uncertainty": pm.uncertainty("polymer", {"deltaD": "hsp_d", "deltaP": "hsp_p", "deltaH": "hsp_h", "delta": "hsp_total"}[k], "book_hvk")}
                                 for k, v in book["quantities"].items()}
            return out
        res = _sp_result([(smiles, 1.0)], False)
        why = "；".join(dict.fromkeys(v for v in (book.get("reasons") or {}).values() if v))
        if why:
            res["bookReasons"] = why
        return res
    cb = _book_copolymer_hsp(parts)
    if cb is not None:
        return {"status": "ok", **cb, "reasons": {}}
    return _sp_result(parts, False)
