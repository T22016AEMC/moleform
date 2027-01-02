"""書的方法與新方法的取捨（任務 P8-8；D07、D08、D74 補註，D76）。

- 介電常數：聚合物重複單元與公開文獻表的結構相同時用文獻值；部分含氟的主鏈缺值（任務 P11-5）；其餘書（式 11.8）算得出用書，算不出時小分子依序用：實測值（溶劑資料表 ＞ 小分子實測表，approved 與 pending
  都可用，InChIKey 比對）＞ Bouteloup 2019 片段式模型（任務 P8-13；檢驗採用，見 `BOUTELOUP_ADOPTED`）＞ 描述值估算（含該模型沒有的極性片段時）。
- 折射率：新方法（D07 補註 2）；小分子有文獻值時用文獻值。
- Tg（簡易）：書的基團加成算得出用書（含 D54 校準基團；共聚物 Tg ＝ Σx·ΣYg ÷ Σx·ΣM，Yg 可加成），算不出用新方法補，標參考趨勢。
- HSP（任務 P8-9，D77）：`resolve_hsp`；小分子 文獻值 ＞ SP2008；聚合物 Table 7.8 ＞ 書（Hoftyzer–Van Krevelen，三分量齊全）＞ SP2008。
- 共聚物（單元數 ≥ 2；任務 P8-30，D77 補註）：ε 與 HSP 都是各單元先各自當均聚物成分、走上面的順序算，再依體積分率 φᵢ ∝ xᵢ·Vm,ᵢ 合併
  （ε 用 Clausius–Mossotti，HSP 三分量線性）；任一單元算不出 → 共聚物缺值並寫明單元。
書的基團計算由核心自動選能保留最大基團的切點（任務 P8-38，`repeat_cut`；同一結構不同寫法結果相同）。回傳 {value, unit, source, status, method, note, reason?, book?}。
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any, Mapping

from rdkit import Chem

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
    return de.compute_dielectric(smiles)  # 任務 P8-38：核心已自動選能保留最大基團的切點，不再需要 book_writing 的外層換寫法


PARTLY_FLUORINATED_REASON = "主鏈同時有 C–F 與 C–H，極性很強；現有算法沒有算進這部分，算不準"


@lru_cache(maxsize=1)
def _polymer_epsilon_rows() -> tuple[dict[str, Any], ...]:
    """任務 P11-5：polymer_dielectric_literature.csv 中「採用」＝「是」的列（同一結構只採用一列）。"""
    import csv
    import io

    from .tables import read_data_file
    from .td_public import structure_keys

    out = []
    for r in csv.DictReader(io.StringIO(read_data_file("polymer_dielectric_literature.csv").lstrip("\ufeff"), newline="")):
        if r["採用"] == "是":
            r["出處"] = re.sub(r"（DECISIONS[^）]*）", "", r["出處"])  # 內部編號不給使用者看
            out.append({**r, "value": float(r["採用值"]), "keys": structure_keys(r["重複單元 SMILES"])})
    return tuple(out)


def polymer_epsilon_literature(smiles: str) -> dict[str, Any] | None:
    from .td_public import structure_keys

    keys = structure_keys(smiles)
    r = next((x for x in _polymer_epsilon_rows() if keys & x["keys"]), None)
    if r is None:
        return None
    freq = r["頻率"] if r["頻率"] not in ("", "未註明") else "文獻沒有註明頻率"
    return {"value": r["value"], "unit": "", "source": f"文獻值：{r['出處']}", "status": "literature", "method": "literature", "methodLiteratureOf": "polymer", "note": f"文獻值：{freq}；{r['出處']}"}


def partly_fluorinated_chain(smiles: str) -> bool:
    """主鏈的 sp3 碳接氟，而且它自己或主鏈相鄰的碳還有氫（聚氟乙烯、聚偏二氟乙烯一類）。全氟主鏈、側鏈的 CF3、芳香環上的氟不算。"""
    from .fill_p8_10 import _main_chain

    mol = Chem.MolFromSmiles(smiles)
    chain = None if mol is None else _main_chain(mol)
    if not chain:
        return False
    atoms = [mol.GetAtomWithIdx(i) for i in chain]
    n = len(atoms)

    def sp3_c(a: Any) -> bool:
        return a.GetAtomicNum() == 6 and not a.GetIsAromatic() and a.GetHybridization() == Chem.HybridizationType.SP3

    for i, a in enumerate(atoms):
        if not sp3_c(a) or not any(b.GetAtomicNum() == 9 for b in a.GetNeighbors()):
            continue
        if any(sp3_c(b) and b.GetTotalNumHs() > 0 for b in (a, atoms[i - 1], atoms[(i + 1) % n])):
            return True
    return False


def resolve_epsilon(spec: Mapping[str, Any]) -> dict[str, Any]:
    parts = pm.unit_parts(spec)
    if parts is not None:
        return _copolymer_epsilon(spec, parts)
    smiles = _smiles_of(spec)
    if smiles is None:
        return {"value": None, "unit": "", "source": "—", "status": "missing", "method": None, "note": "", "reason": "沒有提供介電常數（epsilon 或 smiles）"}
    if "*" in smiles:
        # 任務 P11-5：重複單元與公開文獻表的結構相同時用文獻值
        row = polymer_epsilon_literature(smiles)
        if row is not None:
            return row
    b = book_dielectric(smiles)
    if b["status"] == "invalid":
        raise ValueError(b["message"])
    if "*" in smiles and partly_fluorinated_chain(smiles):
        return {"value": None, "unit": "", "source": "—", "status": "missing", "method": None, "note": "", "reason": PARTLY_FLUORINATED_REASON}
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


COPOLYMER = "copolymerUnits"
COPOLYMER_EPS = "copolymerCM"
EPS_LABEL = "共聚物：各單元分別算 ε，再依體積分率以 Clausius–Mossotti 合併"
HSP_LABEL = "共聚物：各單元分別算 HSP，再依體積分率線性合併（δ ＝ Σφᵢ·δᵢ）"
METHOD_TEXT = {"book": "書的方法", "newMethod": "新方法", "literature": "文獻值", "bouteloup2019": "Bouteloup 2019", "table7.8": "書 Table 7.8 文獻值",
               "tableA.2": "Hansen Table A.2 文獻值", "sp2008": "SP2008 基團貢獻"}


def _phi_line(i: int, phi: float) -> str:
    return f"單元 {i}（體積分率 {phi * 100:.1f} %）"


def _copolymer_missing(prop_unit: str, reason: str, **extra: Any) -> dict[str, Any]:
    return {"value": None, "unit": prop_unit, "source": "—", "status": "missing", "method": None, "note": "", "reason": reason, **extra}


def _copolymer_epsilon(spec: Mapping[str, Any], parts: list[tuple[str, float]]) -> dict[str, Any]:
    """任務 P8-30：共聚物 ε ＝ 各單元先各自當均聚物成分算 εᵢ 與 ±（書 ＞ 新方法，同均聚物），再以 Clausius–Mossotti 依體積分率合併：
    f(ε) ＝ (ε − 1)／(ε + 2)、f ＝ Σφᵢ·f(εᵢ)、ε ＝ (1 + 2f)／(1 − f)；± 用一階誤差傳遞（各單元視為獨立）。任一單元算不出 → 缺值並寫明單元。"""
    from .component_density import copolymer_unit_volumes

    got: list[dict[str, Any]] = []
    for i, (smiles, _x) in enumerate(parts, 1):
        r = resolve_epsilon({"smiles": smiles})
        if r.get("value") is None:
            return _copolymer_missing("", f"共聚物 ε 缺值：單元 {i}（{smiles}）算不出：{r.get('reason') or '缺值'}")
        got.append(r)
    vols = copolymer_unit_volumes(spec, parts, "共聚物")
    if not vols["ok"]:
        return _copolymer_missing("", f"共聚物 ε 缺值：{vols['reason']}")
    units = vols["units"]
    f = 0.0
    for u, r in zip(units, got):
        f = f + u["phi"] * (r["value"] - 1.0) / (r["value"] + 2.0)
    eps = (1.0 + 2.0 * f) / (1.0 - f)
    lines = [f"{_phi_line(u['index'], u['phi'])}：ε {r['value']:.3g}"
             + (f"（± {r['uncertainty']['value']:.3g}；" if r.get("uncertainty") else "（")
             + f"{METHOD_TEXT.get(r.get('method') or '', str(r.get('method')))}）" for u, r in zip(units, got)]
    out: dict[str, Any] = {"value": eps, "unit": "", "source": "Clausius–Mossotti 混合（各單元的 ε 依體積分率合併；各單元的方法見說明）", "status": "predicted", "method": COPOLYMER_EPS, "units": [
        {"index": u["index"], "smiles": u["smiles"], "molFraction": u["x"], "volumeFraction": u["phi"], "vm": u["vm"], "epsilon": r["value"], "method": r.get("method"),
         "uncertainty": r.get("uncertainty")} for u, r in zip(units, got)]}
    unc_text = ""
    lacking = [str(u["index"]) for u, r in zip(units, got) if not (r.get("uncertainty") or {}).get("value")]
    if lacking:
        out["uncertaintyReason"] = f"單元 {'、'.join(lacking)} 沒有預估誤差；共聚物 ε 不附 ±"
    else:
        var = 0.0
        for u, r in zip(units, got):
            e = r["value"]
            var = var + (u["phi"] * r["uncertainty"]["value"] * 3.0 / (e + 2.0) ** 2) ** 2
        err = 3.0 / (1.0 - f) ** 2 * math.sqrt(var)
        out["uncertainty"] = {"value": err, "unit": "", "n": None, "basis": "由各單元誤差以 Clausius–Mossotti 一階傳遞"}
        unc_text = f"預估誤差 ±{err:.3g}（由各單元誤差以 Clausius–Mossotti 一階傳遞）"
    out["note"] = "；".join(t for t in (EPS_LABEL, *lines, unc_text, out.get("uncertaintyReason", "")) if t)
    return out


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
    return tgm.compute_tg(smiles)  # 任務 P8-38：同上


PUBLIC_TG = "publicTg"
PUBLIC_TG_LABEL = "公開資料的相似結構"


def public_tg(smiles: str) -> dict[str, Any] | None:
    """任務 P8-51：兩個連接點的重複單元，用公開資料集的相似結構預測 Tg；最相似結構的相似度 < 0.65 或不是重複單元時回 None（改用原本的方法）。"""
    from . import tg_public

    pred = tg_public.predict(smiles)
    if pred is None or pred["similarity"] < tg_public.MIN_SIMILARITY or pred["uncertaintyK"] is None:
        return None
    unc = {"value": float(pred["uncertaintyK"]), "unit": "K", "n": None,
           "basis": f"公開資料集交叉驗證的平均絕對誤差（最相似結構的相似度 {pred['similarity']:.2f}）"}
    return {"value": float(pred["tgK"]), "unit": "K", "source": PUBLIC_TG_LABEL, "status": "predicted", "method": PUBLIC_TG, "uncertainty": unc,
            "note": f"{PUBLIC_TG_LABEL}（最相似結構的相似度 {pred['similarity']:.2f}）；" + pm.uncertainty_text(unc), "similarity": float(pred["similarity"]),
            "containsCalibrated": False}


def _copolymer_tg_mixed(spec: Mapping[str, Any]) -> dict[str, Any] | None:
    """共聚物有單元能用公開資料法時：各單元依序 公開資料法 ＞ 書 ＞ 新方法，再依質量分率以 Fox 式合併。沒有任何單元用公開資料法時回 None。"""
    from .copolymer import analyze_polymer_units
    from .tg_mixing import fox_mix, fox_uncertainty

    units = spec["units"]
    a = analyze_polymer_units(units[0]["smiles"], {"units": list(units), "fractionBasis": spec.get("fractionBasis") or "mol"})
    if not a["ok"]:
        raise ValueError(f"共聚物組成有問題：{a['problem']['message']}")
    pubs = [public_tg(u["smiles"]) for u in a["units"]]
    if all(p is None for p in pubs):
        return None
    raw = [float(u["molFraction"]) * float(u["mUnit"]) for u in a["units"]]
    total = sum(raw)
    rows: list[dict[str, Any]] = []
    lines: list[str] = []
    for i, (u, p) in enumerate(zip(a["units"], pubs)):
        if p is not None:
            q = p
        else:
            b = book_tg(u["smiles"])
            if b["status"] == "ok" and math.isfinite(b["tgK"]):
                q = {"value": b["tgK"], "uncertainty": pm.uncertainty("book", "tg", "book"), "method": BOOK, "containsCalibrated": b["containsCalibrated"]}
            else:
                q = _new({"smiles": u["smiles"]}, "tg", "Yg 基團表缺基團")
                if q.get("value") is None:
                    raise ValueError(f"共聚物單元 {i + 1} 的 Tg 算不出：{q.get('reason') or '缺值'}")
        rows.append({"w": raw[i] / total, "tgK": float(q["value"]), "q": q})
        how = {PUBLIC_TG: PUBLIC_TG_LABEL, BOOK: "書的基團加成"}.get(q.get("method"), "新方法")
        lines.append(f"單元 {i + 1}（質量分率 {raw[i] / total * 100:.1f} %）：{how}")
    tg_k = fox_mix([{"w": r["w"], "tgK": r["tgK"]} for r in rows])
    fu = fox_uncertainty([{"status": "ok", "name": f"單元 {i + 1}", "solidFraction": r["w"], "tgK": r["tgK"], "tgUncertainty": r["q"].get("uncertainty")} for i, r in enumerate(rows)], tg_k)
    unc = fu.get("uncertainty")
    return {"value": tg_k, "unit": "K", "source": tgm.TG_MODEL, "status": "predicted", "method": PUBLIC_TG, "uncertainty": unc,
            "note": "共聚物：各單元依序用公開資料的相似結構、書的基團加成、新方法，再依質量分率以 Fox 式合併；" + "；".join(lines) + (("；" + pm.uncertainty_text(unc)) if unc else ""),
            "containsCalibrated": any(bool(r["q"].get("containsCalibrated")) for r in rows)}


def resolve_tg(spec: Mapping[str, Any]) -> dict[str, Any]:
    """聚合物的 Tg（簡易）：公開資料的相似結構（相似度 ≥ 0.65）＞ 書 ＞ 新方法（任務 P8-51）。小分子不計算（D56）。"""
    parts = pm.unit_parts(spec)
    if parts is not None:
        mixed = _copolymer_tg_mixed(spec)
        if mixed is not None:
            return mixed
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
    pub = public_tg(smiles)
    if pub is not None:
        return pub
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

    return hsp.compute_hsp(smiles, volume, density)  # 任務 P8-38：同上


def _hq(value: float | None, source: str, status: str, note: str = "", unc: dict[str, Any] | None = None, method: str = "") -> dict[str, Any]:
    from . import hsp

    return {"value": value, "unit": hsp.HSP_UNIT, "source": source, "status": "missing" if value is None else status, "method": method, "note": note, "uncertainty": unc}


SP2008_SMALL_DELTA_D_MAX = 22.6  # MPa^½：Hansen 2007 Table A.1 檢驗用 89 個小分子中最大的 δD（1,1,2,2-四溴乙烷）；超過時不採用 SP2008 的 δD（任務 P11-5）


def sp2008_unit(smiles: str) -> dict[str, Any]:
    """一個成分（小分子或一種重複單元）的 SP2008 HSP。只缺 δD、或小分子的 δD 超過 22.6（任務 P11-5）時 δD 由折射率換算（使用者 2026-12-11 決定，D77）；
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
    over = "*" not in smiles and vals["d"] is not None and vals["d"] > SP2008_SMALL_DELTA_D_MAX
    if vals["d"] is None or over:
        why_d = f"算出 {vals['d']:.1f}，超過小分子的合理範圍 {SP2008_SMALL_DELTA_D_MAX:g}" if over else r["reasons"].get("d", "缺 δD 值")
        d_from_n = pm.delta_d_from_n(smiles)
        vals["d"] = d_from_n["value"]
        notes.append(f"δD 由折射率換算（SP2008 {why_d}）：δD² ＝ c0 ＋ c1·(n²−1)/(n²+2)，n ＝ {d_from_n['n']:.4f}（新方法）")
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
        source = src + ("；δD 由新方法折射率換算（SP2008 的 δD 缺值或超出合理範圍）" if k in ("deltaD", "delta") and d_from_n is not None else "") + ("；總 δ ＝ √(δD² ＋ δP² ＋ δH²)" if k == "delta" else "")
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


HSP_NAMES = {"deltaD": "δD", "deltaP": "δP", "deltaH": "δH"}


SIMILAR_DELTA_UNC = 1.4  # MPa^½：35 筆留一法平均差（任務 P8-51）


def _with_similar_total(res: dict[str, Any], smiles: str) -> dict[str, Any]:
    """任務 P8-51：均聚物走書或 SP2008 時，總 δ ＝（原本的總 δ ＋ 相似結構預測的總 δ）÷ 2，± 1.4 MPa^½；δD、δP、δH 不變。原本算不出總 δ 時仍缺值。"""
    from . import similar_structure as ss
    from .fill_p8_10 import similar_feats

    q = (res.get("quantities") or {}).get("delta")
    if not isinstance(q, Mapping) or q.get("value") is None:
        return res
    fixed = ss.fixed_writing(smiles)  # 任務 P8-52：相似結構預測用固定寫法；書與 SP2008 的原本總 δ 照舊用原輸入
    value = (float(q["value"]) + ss.predict("solubility_parameter", fixed, similar_feats(fixed))) / 2.0
    unc = {"value": SIMILAR_DELTA_UNC, "unit": q.get("unit"), "n": 35, "basis": "依 35 筆已知聚合物留一法檢驗", "source": "相似結構修正（見計算方法）"}
    return {**res, "quantities": {**res["quantities"], "delta": {**q, "value": value, "uncertainty": unc}}}


def _copolymer_hsp(spec: Mapping[str, Any], parts: list[tuple[str, float]]) -> dict[str, Any]:
    """任務 P8-30：共聚物 HSP ＝ 各單元先各自當均聚物成分算 δD、δP、δH 與 ±（文獻值 ＞ 書 ＞ SP2008，同均聚物），
    三個分量各自依體積分率 φᵢ ∝ xᵢ·Vm,ᵢ 線性合併 δ ＝ Σφᵢ·δᵢ（Hansen 對共聚物與混合物的做法）；總 δ ＝ √(δD² ＋ δP² ＋ δH²)。
    ± 用一階誤差傳遞（各單元視為獨立）；任一單元沒有 ±（文獻值 Table 7.8／A.2 沒有檢驗值）時該分量不附 ±，同共聚物 Tg。某分量有單元算不出 → 該分量缺值並寫明單元；其餘分量照給。"""
    from . import hsp
    from .component_density import copolymer_unit_volumes

    per = [(s, _resolve_hsp(s, {"smiles": s}, None, None)) for s, _x in parts]
    vols = copolymer_unit_volumes(spec, parts, "共聚物")
    if not vols["ok"]:
        why = f"共聚物 HSP 缺值：{vols['reason']}"
        return {"status": "missing", "method": COPOLYMER, "quantities": {k: _hq(None, "—", "missing", method=COPOLYMER) for k in HSP_KEYS}, "reasons": {k: why for k in HSP_KEYS}, "notes": []}
    units = vols["units"]

    def unit_q(res: Mapping[str, Any], k: str) -> Mapping[str, Any]:
        return (res.get("quantities") or {}).get(k) or {}

    def unit_unc(res: Mapping[str, Any], k: str) -> float | None:
        u = unit_q(res, k).get("uncertainty")
        return float(u["value"]) if isinstance(u, Mapping) and u.get("value") is not None else None

    src = "Hansen 溶解度參數手冊（2007）對共聚物與混合物的做法"
    method_of = lambda res: METHOD_TEXT.get(res.get("method") or "", str(res.get("method")))  # noqa: E731
    vals: dict[str, float] = {}
    uncs: dict[str, float | None] = {}
    reasons: dict[str, str] = {}
    notes: dict[str, str] = {}
    for k in HSP_NAMES:
        bad = [(u, s, res) for u, (s, res) in zip(units, per) if unit_q(res, k).get("value") is None]
        if bad:
            reasons[k] = "；".join(f"共聚物 {HSP_NAMES[k]} 缺值：單元 {u['index']}（{s}）算不出：{(res.get('reasons') or {}).get(k) or res.get('message') or '缺值'}" for u, s, res in bad)
            continue
        vals[k] = sum(u["phi"] * unit_q(res, k)["value"] for u, (_s, res) in zip(units, per))
        us = [unit_unc(res, k) for _s, res in per]
        uncs[k] = None if any(x is None for x in us) else math.sqrt(sum((u["phi"] * x) ** 2 for u, x in zip(units, us)))  # type: ignore[operator]
        lines = [f"{_phi_line(u['index'], u['phi'])}：{HSP_NAMES[k]} {unit_q(res, k)['value']:.4g}（{method_of(res)}）" for u, (_s, res) in zip(units, per)]
        notes[k] = "；".join([HSP_LABEL, *lines])
    q: dict[str, dict[str, Any]] = {}
    for k in HSP_NAMES:
        if k in vals:
            u = None if uncs[k] is None else {"value": uncs[k], "unit": hsp.HSP_UNIT, "n": None, "basis": "由各單元誤差以體積分率線性傳遞"}
            q[k] = _hq(vals[k], src, "predicted", notes[k], u, COPOLYMER)
        else:
            q[k] = _hq(None, src, "missing", method=COPOLYMER)
    if len(vals) == 3:
        d, p, h = vals["deltaD"], vals["deltaP"], vals["deltaH"]
        total = hsp.total_delta(d, p, h)
        tu = None
        if all(uncs[k] is not None for k in HSP_NAMES) and total > 0:
            tu = {"value": math.sqrt(sum((vals[k] * uncs[k]) ** 2 for k in HSP_NAMES)) / total, "unit": hsp.HSP_UNIT, "n": None, "basis": "由三個分量的誤差傳遞"}  # type: ignore[operator]
        q["delta"] = _hq(total, src, "predicted", "共聚物：三個分量合併後，總 δ ＝ √(δD² ＋ δP² ＋ δH²)", tu, COPOLYMER)
    else:
        q["delta"] = _hq(None, src, "missing", method=COPOLYMER)
        reasons["delta"] = "共聚物總 δ 缺值：" + "；".join(reasons[k] for k in HSP_NAMES if k in reasons)
    status = "ok" if len(vals) == 3 else ("partial" if vals else "missing")
    return {"status": status, "method": COPOLYMER, "quantities": q, "reasons": reasons, "notes": list(notes.values()), "units": [
        {"index": u["index"], "smiles": u["smiles"], "molFraction": u["x"], "volumeFraction": u["phi"], "vm": u["vm"], "method": res.get("method"),
         **{k: unit_q(res, k).get("value") for k in HSP_NAMES}} for u, (_s, res) in zip(units, per)]}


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
    共聚物（任務 P8-30）：各單元先各自當均聚物成分走上面的順序，再依體積分率線性合併三分量（`_copolymer_hsp`）。均聚物：書只算出部分分量時整組改用 SP2008，不混用。"""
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
            return _with_similar_total(out, smiles)
        res = _with_similar_total(_sp_result([(smiles, 1.0)], False), smiles)
        why = "；".join(dict.fromkeys(v for v in (book.get("reasons") or {}).values() if v))
        if why:
            res["bookReasons"] = why
        return res
    return _copolymer_hsp(spec, parts)
