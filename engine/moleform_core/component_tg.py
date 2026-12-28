"""配方成分 Tg 的路徑（任務 P8-4 修正 P8-3：以使用者的相對 Tg 法為主，D61、任務 038／038c）。

順序（聚合物成分；小分子照舊不計 Tg，D56）：
  （1）成分是 k／Tg 表內材料且組成沒改（均聚物，重複單元 SMILES 與表內某列相同；或選了該列當參考材料 A 且結構相同）
       → 直接用表內 Tg，標「k／Tg 表的值」；表內 Tg 是範圍時保留原文，混合 Tg 用範圍中點並標明。
  （2）有參考材料 A → 呼叫既有的 `relative_tg`（公式、Vm 順序、莫耳數基準都不改）：B ＝ 本成分（均聚物或共聚物整體），
       共聚物以與 A 同結構的單元為參考成分換算成每 1 mol A（038c）；B 各單元的 k 依既有函式的順序取得
       （使用者輸入 ＞ k 表；單元結構與表內某列相同時帶入該列名稱，讓既有函式查到 k）。
  （3）沒有參考材料 A → 書的基團加成（`tg_mixing.polymer_component_tg`），結果不變，另附提示。
  （4）有 A 但算不出 → missing，寫明缺什麼與怎麼補。
走（1）（2）（4）時，書的基團加成若算得出只列為「對照」（bookComparison），不進混合 Tg。
參考材料 A 可從 k／Tg 表選（tableId；Tg、k、SMILES 由表帶出，可由使用者覆寫）或手動輸入（P8-3 欄位）。
只呼叫現有模組（tg_mixing、relative_tg、packing_k、packing_k_smiles、copolymer）；不為任何特定化合物寫分支。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .copolymer import analyze_polymer_units
from .packing_k import TG_LABEL_MIDPOINT, PackingKRow, find_packing_k_row, table_tg_of
from .packing_k_smiles import PackingKSmilesRow, find_k_row_by_id, find_table_row_by_smiles, smiles_row_of
from .relative_tg import KELVIN_OFFSET, RELATIVE_TG_MODEL, relative_tg
from .tg_mixing import FOX_FLORY_MODEL, FOX_MIX_MODEL, _canonical_no_maps, compute_formulation_tg

METHOD = "bondiRelativeTg"
METHOD_LABEL = (
    "相對 Tg 法：Tg_B = Tg_A − Δf／Δα；Δf =（Vf_B − Vf_A）／V_A，Vf = Vm − 1.3 × VvdW；VvdW 用書的 Table 4.2 基團加成（含 Bondi 1964 補充）；"
    "Δα 取自書的 CTE 模型（式 4.17、4.18）；參考趨勢，非 Fox–Flory 的分子量修正值"
)
FLAG_TREND = "參考趨勢"
FLAG_TABLE = "k／Tg 表內 Tg（非估算）"
FLAG_STRUCT_PENDING = "結構對應待使用者審"
FLAG_MIDPOINT = "取範圍中點"
COPOLYMER_SOURCE = "copolymerFox"
COPOLYMER_LABEL = "共聚物：各單元分別算 Tg，再依質量分率以 Fox 式合併"
SOURCE_LABELS = {
    "table": "k／Tg 表的值",
    "relativeTg": "相對 Tg 法",
    "book": "書的基團加成",
    "publicTg": "公開資料的相似結構",
    "newMethod": "新方法（書的基團加成算不出）",
    COPOLYMER_SOURCE: "共聚物各單元的 Tg 以 Fox 式合併",
    "epoxySeries": "環氧系列估算",
    "cresolAverage": "以鄰、對甲酚酚醛平均估算",
}
BOOK_NO_A_LABEL = "書的基團加成（未指定參考材料 A）"
BOOK_COMPARISON_LABEL = "書的基團加成（對照）"
HINT_NO_A = "指定參考材料 A 可改用你的相對 Tg 法"
BOOK_SIMPLE_LABEL = "書的基團加成（簡易）"
HINT_SIMPLE = "可改用相對 Tg 法並選參考材料 A"
NEED_A_CHOICE = "相對 Tg 法需要參考材料 A：請在此成分選參考材料 A（從 k／Tg 表選或手動輸入）"
TABLE_MODEL = "k／Tg 表的值（使用者提供的 k／Tg 表，來源論文待補，待使用者審；組成沒改，不估算）"
NEED_A_SMILES = "參考聚合物 A 的結構（SMILES）"
NEED_A_TG = "參考聚合物 A 的 Tg（錨點）"
REMEDY = "可以：在此成分的「參考材料 A」改選其他材料，或選「手動輸入」補上 A 的重複單元 SMILES 與 A 的 Tg（錨點）"
REMEDY_VW = "此結構書的 VW（Table 4.2，含 Bondi 補充）缺基團，目前沒有可由你補的欄位；可以改選結構算得出 VW 的參考材料 A"


def _units(c: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    p = c.get("polymer")
    units = p.get("units") if isinstance(p, Mapping) else None
    if units and len(units) > 1:
        return list(units)
    return [{"smiles": c["canonicalSmiles"], "fraction": 100}]


def _ref_of(c: Mapping[str, Any]) -> Mapping[str, Any] | None:
    ref = c.get("referencePolymer")
    if not isinstance(ref, Mapping):
        return None
    if all(ref.get(k) in (None, "") for k in ("tableId", "name", "smiles", "tgC", "packingK")):
        return None
    return ref


def _text(v: Any) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() != "" else None


def _reference_a(ref: Mapping[str, Any]) -> dict[str, Any]:
    """參考材料 A：從 k／Tg 表選（tableId）或手動輸入；使用者覆寫值優先於表。"""
    row: PackingKRow | None = None
    srow: PackingKSmilesRow | None = None
    table_id = _text(ref.get("tableId"))
    if table_id is not None:
        row = find_k_row_by_id(table_id)
        srow = smiles_row_of(table_id)
    name = row.name if row is not None else _text(ref.get("name"))
    user_smiles = _text(ref.get("smiles"))
    table_smiles = srow.smiles if (srow is not None and srow.smiles != "") else None
    smiles = user_smiles if user_smiles is not None else table_smiles
    if row is None and name is not None:
        row = find_packing_k_row(name)  # 手動輸入的名稱與 k 表逐字相同（P8-3 規則）
    return {
        "row": row,
        "smilesRow": srow,
        "name": name,
        "smiles": smiles,
        "smilesSource": "user" if user_smiles is not None else "table" if table_smiles is not None else None,
        "tgC": ref.get("tgC"),
        "packingK": ref.get("packingK"),
        "mode": "table" if table_id is not None else "manual",
    }


def _book_comparison(r: Mapping[str, Any]) -> dict[str, Any] | None:
    if r.get("status") != "ok" or r.get("tgK") is None:
        return None
    return {"tgK": r["tgK"], "label": BOOK_COMPARISON_LABEL, "model": FOX_FLORY_MODEL, "flags": list(r.get("flags") or [])}


def _missing(r: dict[str, Any], message: str, needs: list[str], remedy: str = REMEDY) -> dict[str, Any]:
    """（4）有參考材料 A 但算不出：missing，寫明缺什麼與怎麼補；書的值算得出時另列對照。"""
    out = {**r, "status": "missing", "tgK": None, "missingReason": message, "tgSource": "relativeTg", "tgSourceLabel": SOURCE_LABELS["relativeTg"]}
    out["fallback"] = {"method": METHOD, "status": "missing", "needs": needs, "message": message, "remedy": remedy}
    out["bookComparison"] = _book_comparison(r)
    return out


def _table_result(r: dict[str, Any], row: PackingKRow, srow: PackingKSmilesRow | None) -> dict[str, Any]:
    """（1）表內材料且組成沒改：直接用表內 Tg（不估算）；範圍保留原文，數值取中點並標明。"""
    t = table_tg_of(row)
    base = {
        **r,
        "tgSource": "table",
        "tgSourceLabel": SOURCE_LABELS["table"],
        "bookComparison": _book_comparison(r),
        "tableTg": {
            "id": row.id,
            "material": row.name,
            "category": row.category,
            "raw": row.tg_text,
            "structureReview": srow.review_status if srow is not None else None,
        },
    }
    if t["status"] != "ok":
        return {
            **base,
            "status": "missing",
            "tgK": None,
            "flags": [],
            "missingReason": f"k／Tg 表的「{row.name}」沒有 Tg（原文「{row.tg_text}」）；組成沒改，不以其他材料的 Tg 估算",
        }
    is_range = t["lowerC"] != t["upperC"]
    flags = [FLAG_TABLE, *(x for x in t["labels"] if not (is_range and x == TG_LABEL_MIDPOINT))]
    if is_range:
        flags.append(FLAG_MIDPOINT)
    if srow is not None and srow.review_status == "pending":
        flags.append(FLAG_STRUCT_PENDING)
    base["tableTg"].update({"tgC": t["tgC"], "lowerC": t["lowerC"], "upperC": t["upperC"], "labels": t["labels"]})
    return {**base, "status": "ok", "tgK": t["tgC"] + KELVIN_OFFSET, "missingReason": None, "flags": flags, "tgMethod": "table", "tgModel": TABLE_MODEL}


def _b_monomer(smiles: str, a_canon: str | None, a_monomer: Mapping[str, Any], packing_k: Any) -> dict[str, Any]:
    """B 的單元：與 A 同結構 → 帶 A 的名稱與 k；結構與 k 表某列相同 → 帶該列名稱（既有函式由名稱查 k）；其餘只給結構。
    使用者輸入的本成分 k（選填）是使用者輸入，依既有順序優先於表。"""
    m: dict[str, Any] = {"smiles": smiles}
    if a_canon is not None and _canonical_no_maps(smiles) == a_canon:
        m.update({k: a_monomer[k] for k in ("name", "packingK") if k in a_monomer})
        return m
    hit = find_table_row_by_smiles(smiles)
    if hit is not None:
        m["name"] = hit[0].name
    if packing_k is not None:
        m["packingK"] = packing_k
    return m


def _missing_details(out: Mapping[str, Any]) -> tuple[str, bool]:
    miss = [m for m in out.get("missing", []) if m.get("message")]
    details: list[str] = []
    for m in miss:
        atoms = [x for x in (m.get("atoms") or []) if isinstance(x, Mapping)]
        side = "參考材料 A" if m.get("side") == "A" else "本成分"
        if m.get("what") == "VW":
            shown = "；".join(x.get("description", "") for x in atoms[:3])
            more = f"等 {len(atoms)} 個原子" if len(atoms) > 3 else f"{len(atoms)} 個原子"
            details.append(f"{side}（{m.get('monomer')}）缺 VW：書的 VW 表（Table 4.2，含 Bondi 補充）沒有對應基團（{shown}{'；' if shown else ''}{more}）")
        else:
            details.append(f"{side}（{m.get('monomer')}）{m['message']}")
    return "；".join(details), any(m.get("what") == "VW" for m in miss)


def _unit_k_sources(side: Mapping[str, Any]) -> list[dict[str, Any]]:
    """相對 Tg 法各單元用的堆積係數 k 與來源（既有函式的輸出，只轉給畫面顯示；任務 P8-5）。"""
    return [
        {"label": m.get("label"), "packingK": m.get("packingK"), "packingKSource": m.get("packingKSource"), "vmSource": m.get("vmSource"), "vmLabel": m.get("vmLabel"),
         "vwSource": next((n[len("VvdW 來源："):] for n in m.get("notes", []) if isinstance(n, str) and n.startswith("VvdW 來源：")), "書的 VW（Table 4.2）")}
        for m in side.get("monomers", [])
    ]


def _relative(c: Mapping[str, Any], r: dict[str, Any], a: dict[str, Any], units: list[Mapping[str, Any]], prefer_a: bool = False) -> dict[str, Any]:
    """（2）有參考材料 A：既有 relative_tg；算不出時（4）。
    prefer_a（任務 P8-6，使用者選了「相對 Tg 法」時）：本成分雖是 k／Tg 表內材料，也照使用者選的 A 估算（A 優先）。"""
    a_label = a["name"] or "參考材料 A"
    needs: list[str] = []
    parts: list[str] = []
    if a["smiles"] is None:
        needs.append(NEED_A_SMILES)
        srow = a["smilesRow"]
        if srow is not None and srow.notes != "":
            why = srow.notes[3:] if srow.notes.startswith("留空：") else srow.notes
            parts.append(f"參考材料 A「{a_label}」在 k／Tg 表沒有結構（SMILES 留空：{why}）")
        else:
            parts.append(f"缺參考材料 A「{a_label}」的結構（SMILES）")
    if a["tgC"] is None:
        t = table_tg_of(a["row"]) if a["row"] is not None else None
        if t is None or t["status"] != "ok":
            needs.append(NEED_A_TG)
            parts.append(f"k／Tg 表的「{a_label}」沒有 Tg，請輸入 A 的 Tg（錨點）" if t is not None else "缺參考材料 A 的 Tg（錨點）：A 不是 k／Tg 表內材料，請輸入")
    if needs:
        return _missing(r, "相對 Tg 法算不出：" + "；".join(parts), needs)

    a_monomer: dict[str, Any] = {"smiles": a["smiles"]}
    if a["name"] is not None:
        a_monomer["name"] = a["name"]
    if a["packingK"] is not None:
        a_monomer["packingK"] = a["packingK"]
    a_canon = _canonical_no_maps(a["smiles"])
    packing_k = c.get("packingK")
    if len(units) == 1:
        b: dict[str, Any] = {"monomers": [_b_monomer(units[0]["smiles"], a_canon, a_monomer, packing_k)]}
    else:
        p = c["polymer"]
        analysis = analyze_polymer_units(units[0]["smiles"], {"units": units, "fractionBasis": p.get("fractionBasis") or "mol"})
        if not analysis["ok"]:
            return _missing(r, f"相對 Tg 法算不出：共聚物組成有問題（{analysis['problem']['message']}）", [])
        matches = [i for i, u in enumerate(analysis["units"]) if a_canon is not None and _canonical_no_maps(u["smiles"]) == a_canon]
        if len(matches) != 1:
            return _missing(
                r,
                f"相對 Tg 法算不出：共聚物以「每 1 mol A 的重複單元」為基準，參考材料 A 必須與共聚物其中一個單元結構相同（恰好一個），目前有 {len(matches)} 個",
                ["參考聚合物 A 改為共聚物其中一個單元的結構"],
                "可以：把參考材料 A 改選（或手動輸入）與共聚物其中一個單元相同的結構",
            )
        b = {
            "monomers": [{**_b_monomer(u["smiles"], a_canon, a_monomer, packing_k), "amount": u["molFraction"]} for u in analysis["units"]],
            "basis": "ratio",
            "referenceIndex": matches[0],
        }
    inp: dict[str, Any] = {"a": {"monomers": [a_monomer]}, "b": b}
    if prefer_a:
        inp["preferReferenceA"] = True
    if a["tgC"] is not None:
        inp["tgA"] = {"value": a["tgC"], "unit": "C"}
    out = relative_tg(inp)
    if out["status"] == "rejected":
        return _missing(r, f"相對 Tg 法無法計算：{out['message']}", [])
    tg_b = out["tgB"]
    if tg_b.get("status") == "table":
        row = find_packing_k_row(tg_b["material"])
        if row is not None:
            return _table_result(r, row, smiles_row_of(row.id))
    if tg_b.get("status") != "ok":
        why, vw_missing = _missing_details(out)
        why = why or tg_b.get("message") or "Tg_B 算不出"
        return _missing(r, f"相對 Tg 法算不出：{why}", ["VW"] if vw_missing else [], REMEDY_VW if vw_missing else REMEDY)
    return {
        **r,
        "status": "ok",
        "tgK": tg_b["tgK"],
        "missingReason": None,
        "flags": [FLAG_TREND],
        "tgMethod": METHOD,
        "tgModel": METHOD_LABEL,  # 畫面不顯示內部代號（RELATIVE_TG_MODEL 含任務號，另存於 relativeTg.model）
        "tgSource": "relativeTg",
        "tgSourceLabel": SOURCE_LABELS["relativeTg"],
        "bookComparison": _book_comparison(r),
        "relativeTg": {
            "reference": {
                "name": a["name"],
                "mode": a["mode"],
                "smiles": a["smiles"],
                "smilesSource": a["smilesSource"],
                "tableId": a["row"].id if a["row"] is not None else None,
            },
            "deltaF": out["deltaF"],
            "tgA": out["tgA"],
            "aUnits": _unit_k_sources(out["a"]),
            "bUnits": _unit_k_sources(out["b"]),
            "tgB": tg_b,
            "alphaLabel": tg_b.get("label"),
            "deltaAlpha": tg_b.get("deltaAlphaUsed"),
            "warnings": out["warnings"],
            "notes": out["notes"],
            "model": RELATIVE_TG_MODEL,
            "bookReason": r.get("missingReason"),
        },
    }


def _spec_of(c: Mapping[str, Any]) -> dict[str, Any]:
    polymer = c.get("polymer") or {}
    units = polymer.get("units") if isinstance(polymer, Mapping) else None
    spec: dict[str, Any] = {"smiles": c["canonicalSmiles"]}
    if units:
        spec["units"] = units
        if polymer.get("fractionBasis"):
            spec["fractionBasis"] = polymer["fractionBasis"]
    return spec


FLAG_NO_MN = "未做分子量修正"
FLAG_NEW = "新方法補（書的基團加成算不出）"
BOOK_INF_LABEL = "書的基團加成無限分子量 Tg（簡易；缺 K 或 Mn，未做分子量修正）"
BOOKLIKE = ("book", "publicTg")
PUBLIC_SIMPLE_LABEL = "公開資料的相似結構"
PUBLIC_INF_LABEL = "公開資料的相似結構（缺 K 或 Mn，未做分子量修正）"
NEW_LABEL = "新方法補（書的基團加成算不出；參考趨勢）"


NO_K_PREFIX = "缺 K：此重複單元不屬於任何已有 K 的樹脂類別"
FLAG_K_OTHER_WRITING = "K 依同一重複單元的另一種寫法對應類別"


def _k_from_other_writing(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-17（第 4 點第 1 步）：tg_flory_k.csv 的類別用代表單元 SMILES 逐字比對；同一重複單元換個連接點寫法（例如苯酚酚醛
    `*c1cc(C*)ccc1O` 與表中的 `*Cc1cc(*)ccc1O`）會對不到 K。這裡把重複單元的所有寫法（`book_writing.rotations`，只依結構）逐一比對，
    有一種寫法對到已有 K 的類別，就用那個寫法重算 Fox–Flory（K、Tg∞ 與適用 Mn 範圍都照該類別，不改數字）。均聚物且原本回「缺 K：不屬於任何類別」才做。"""
    from . import book_writing as bw
    from .tg_mixing import find_k_class, polymer_component_tg

    if not str(r.get("missingReason") or "").startswith(NO_K_PREFIX) or len(_units(c)) != 1:
        return r
    for w in bw.rotations(c["canonicalSmiles"].replace("[*:1]", "*").replace("[*:2]", "*")):
        if find_k_class(w) is None:
            continue
        alt = polymer_component_tg({**c, "canonicalSmiles": w}, c.get("_mn"), r.get("solidFraction"))
        if alt.get("resinClass") is None:
            continue
        alt = {**alt, "id": r["id"], "name": r["name"], "category": r["category"], "flags": [*alt["flags"], FLAG_K_OTHER_WRITING], "kWriting": w}
        if alt["status"] != "ok":
            return {**r, **{k: alt[k] for k in ("resinClass", "missingReason", "kWriting")}}
        return alt
    return r


def mn_range_note(r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-18 第 8 點：做了 Fox–Flory 修正、Mn 落在 K 的資料範圍外（標「外推，未驗證」）時，說明寫
    「Mn 超出 K 的資料範圍（最小–最大 g/mol），為外插值」（放在 tgNote 最前面）。數值不變；已加過就不再加。"""
    from .tg_mixing import FLAG_EXTRAPOLATED
    from .tg_mn_data import load_tg_k_rows

    if r.get("status") != "ok" or r.get("tgSource", "book") not in BOOKLIKE or FLAG_EXTRAPOLATED not in (r.get("flags") or []):
        return r
    if r.get("kUsed") is None or r.get("mn") is None or "mnRangeNote" in r:
        return r
    row = next((x for x in load_tg_k_rows() if x.resin_class == r.get("resinClass")), None)
    if row is None:
        return r
    fmt = lambda v: "—" if v is None else f"{v:g}"  # noqa: E731
    note = f"Mn 超出 K 的資料範圍（{fmt(row.mn_min)}–{fmt(row.mn_max)} g/mol），為外插值"
    return {**r, "mnRangeNote": note, "tgNote": "；".join(x for x in (note, r.get("tgNote")) if x)}


BOOK_GENERIC_K_LABEL = "書的基團加成（簡易；分子量修正用通用 K）"
PUBLIC_GENERIC_K_LABEL = "公開資料的相似結構（分子量修正用通用 K）"  # 任務 P8-51


def _with_estimated_mn(out: dict[str, Any], k: float, mn: float, polymer: Any) -> dict[str, Any]:
    """任務 P8-42 A：Mn 由 Mw 估算（誤差 ×÷1.25）時，成分 Tg 的 ± 以 √(原 ±² ＋ (K/Mn × 0.25)²) 合併，並加旗標。原本沒有 ± 的不加。"""
    from . import uncured_tg as ut

    flags = [*(out.get("flags") or []), *(f for f in ut.estimated_flags(polymer) if f not in (out.get("flags") or []))]
    res = {**out, "flags": flags}
    unc = out.get("tgUncertainty")
    if isinstance(unc, Mapping) and unc.get("value") is not None:
        term = ut.mn_error_term(k, mn)
        res["tgUncertainty"] = {**unc, "value": ut.combine_uncertainty(float(unc["value"]), term), "basis": f"{unc.get('basis') or '原預估誤差'}；併入 Mn 由 Mw 估算的誤差（×÷1.25：K/Mn × 0.25 ＝ {term:.3g} K）"}
    return res


def _epoxy_series_unit_result(c: Mapping[str, Any], out: dict[str, Any], tr: Mapping[str, Any] | None, mn: float, estimated: bool) -> dict[str, Any]:
    """任務 P8-42 B（含 *）：Tg ＝ 371.3 − 39,971 ÷ Mn；± 20 K（本程式設定值）。"""
    from . import uncured_tg as ut

    tg = ut.epoxy_series_tg_k(mn)
    unc = ut.combine_uncertainty(ut.EPOXY_TG_ERROR_K, *( [ut.mn_error_term(ut.EPOXY_TG_B, mn)] if estimated else [] ))
    basis = "± 20 K 是本程式設定值，不是統計值" + (f"；併入 Mn 由 Mw 估算的誤差（K/Mn × 0.25 ＝ {ut.mn_error_term(ut.EPOXY_TG_B, mn):.3g} K）" if estimated else "")
    flags = [x for x in (out.get("flags") or []) if x]
    flags += [f for f in (ut.FLAG_EPOXY, *ut.estimated_flags(c.get("polymer"))) if f not in flags]
    out.update({
        "status": "ok", "tgK": tg, "missingReason": None, "flags": flags, "tgSource": "epoxySeries", "tgSourceLabel": ut.EPOXY_SERIES_LABEL,
        "tgModel": ut.EPOXY_SERIES_MODEL, "mn": mn, "kUsed": ut.EPOXY_TG_B,
        "tgNote": f"{ut.EPOXY_SERIES_LABEL}：M ＝ Mn ＝ {mn:.4g} g/mol，Tg ＝ 371.3 − 39,971 ÷ M ＝ {tg - KELVIN_OFFSET:.1f} °C；預估誤差 ±{unc:.3g} K（{basis}）",
        "tgUncertainty": {"value": unc, "unit": "K", "n": None, "basis": basis},
    })
    if tr is not None and tr.get("method") in BOOKLIKE and tr.get("value") is not None:
        out["tgInfGroupK"] = tr["value"]
    return out


def _generic_k_result(c: Mapping[str, Any], out: dict[str, Any], r: Mapping[str, Any], tr: Mapping[str, Any], mn: float, estimated: bool, flags: list[str], new_method: bool = False) -> dict[str, Any]:
    """任務 P8-42 C：Tg ＝ 無限分子量 Tg − K ÷ Mn（修正量上限為無限分子量 Tg 的 30 %）；K 依結構取 42,065（酚醛）或 93,000（其他，×÷1.7 併入 ±）。
    任務 P8-44 A2.2：沒有 K 的酚醛，無限分子量 Tg 來自新方法時也做同樣的修正（new_method = True：來源仍標新方法、參考趨勢，網路基準照樣加回 K/Mn）。"""
    from . import uncured_tg as ut

    k, kind, factor = ut.generic_k_for_unit(c["canonicalSmiles"])
    inf = float(tr["value"])
    res = ut.generic_k_correction(inf, mn, k)
    terms: list[float] = []
    if factor > 1.0:
        terms.append(res["correction"] * (factor - 1.0))
    if estimated:
        terms.append(ut.mn_error_term(k, mn))
    base = (tr.get("uncertainty") or {}).get("value")
    unc = None
    if base is not None:
        unc = {**tr["uncertainty"], "value": ut.combine_uncertainty(float(base), *terms),
               "basis": f"{tr['uncertainty'].get('basis') or '書的基團加成的預估誤差'}" + (f"；併入通用 K 的不確定度（×÷{factor:g}）" if factor > 1.0 else "") + ("；併入 Mn 由 Mw 估算的誤差（×÷1.25）" if estimated else "")}
    cap_note = f"修正量 {res['raw']:.1f} K 超過無限分子量 Tg 的 30 %，以上限 {res['correction']:.1f} K 計" if res["capped"] else ""
    note = "；".join(x for x in (
        f"分子量修正用通用 K（此重複單元沒有自己的 K）：{kind}", f"Tg ＝ {inf - KELVIN_OFFSET:.1f} °C − {k:g}/{mn:.4g} K ＝ {res['tgK'] - KELVIN_OFFSET:.1f} °C", cap_note,
        r.get("missingReason"), tr.get("note")) if x)  # fmt: skip
    if new_method:
        out.update({"status": "ok", "tgK": res["tgK"], "tgInfGroupK": inf, "kUsed": k, "mn": mn, "missingReason": None, "kAddBack": True,
                    "flags": [*flags, FLAG_TREND, FLAG_NEW, ut.FLAG_GENERIC_K, *ut.estimated_flags(c.get("polymer"))], "tgSource": "newMethod", "tgSourceLabel": NEW_LABEL,
                    "tgModel": tr["source"], "tgNote": note, "bookMissingReason": r.get("missingReason"),
                    **({"tgUncertainty": unc} if unc is not None else {})})
        return out
    out.update({"status": "ok", "tgK": res["tgK"], "tgInfGroupK": inf, "kUsed": k, "mn": mn, "missingReason": None,
                "flags": [*flags, ut.FLAG_GENERIC_K, *ut.estimated_flags(c.get("polymer"))], "tgSourceLabel": PUBLIC_GENERIC_K_LABEL if tr["method"] == "publicTg" else BOOK_GENERIC_K_LABEL, "tgNote": note,
                **({"tgUncertainty": unc} if unc is not None else {})})
    return out


def _cresol_average_result(c: Mapping[str, Any], out: dict[str, Any], r: Mapping[str, Any], tr: Mapping[str, Any] | None, mn: float, estimated: bool) -> dict[str, Any]:
    """任務 P8-44 A2.1：沒有 K、分子式 C8H8O 的酚醛單元（例如間甲酚）：Tg ＝ 397.2 − 42,065 ÷ Mn（K），± 25 K（本程式設定值）。
    397.2 與 42,065 是鄰、對甲酚酚醛兩組 Tg 與 K 的平均；沒有 30 % 上限（這個單元的 Tg∞ 不是推出來的，是兩組實測擬合的平均）。"""
    from . import uncured_tg as ut

    tg = ut.cresol_average_tg_k(mn)
    term = ut.mn_error_term(ut.K_NOVOLAC_GENERIC, mn) if estimated else None
    unc = ut.combine_uncertainty(ut.CRESOL_AVG_ERROR_K, *([term] if term is not None else []))
    basis = "± 25 K 是本程式設定值，不是統計值" + (f"；併入 Mn 由 Mw 估算的誤差（K/Mn × 0.25 ＝ {term:.3g} K）" if term is not None else "")
    flags = [x for x in (out.get("flags") or []) if x and x not in (FLAG_TREND, FLAG_NEW)]
    flags += [f for f in (ut.FLAG_CRESOL_AVG, *ut.estimated_flags(c.get("polymer"))) if f not in flags]
    out.update({
        "status": "ok", "tgK": tg, "tgInfGroupK": ut.CRESOL_AVG_TG_INF_K, "missingReason": None, "flags": flags, "tgSource": "cresolAverage", "tgSourceLabel": ut.CRESOL_AVG_LABEL,
        "tgModel": ut.CRESOL_AVG_MODEL, "mn": mn, "kUsed": ut.K_NOVOLAC_GENERIC, "kAddBack": True,
        "tgNote": f"{ut.CRESOL_AVG_LABEL}：Tg ＝ 397.2 − 42,065 ÷ Mn ＝ {ut.CRESOL_AVG_TG_INF_K - KELVIN_OFFSET:.1f} °C − {ut.K_NOVOLAC_GENERIC:g}/{mn:.4g} K ＝ {tg - KELVIN_OFFSET:.1f} °C；預估誤差 ±{unc:.3g} K（{basis}）；書的基團加成沒有這個單元的 K",
        "tgUncertainty": {"value": unc, "unit": "K", "n": None, "basis": basis},
    })
    out.pop("hint", None)
    return out


def _simple(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    return mn_range_note(_simple_inner(c, r))


def _simple_inner(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-5「簡易」；任務 P8-8（D74 補註，目標不能缺值）：
    書的基團加成用固定寫法（`book_writing`，同一結構不同寫法結果相同）；有 K 與 Mn 時照原本做 Fox–Flory 修正（修正量不變）；
    缺 K 或 Mn 時用書的 Tg∞（標「未做分子量修正」）；共聚物用書的 Yg 加成；書算不出時用新方法補，標參考趨勢。"""
    from . import method_resolve as mr

    from . import uncured_tg as ut

    r = _k_from_other_writing(c, r)
    out = {**r, "tgSource": "book", "tgSourceLabel": BOOK_SIMPLE_LABEL}
    try:
        tr = mr.resolve_tg(_spec_of(c))
    except Exception:  # noqa: BLE001
        tr = None
    if tr is not None and tr["method"] == mr.PUBLIC_TG:  # 任務 P8-51：公開資料的相似結構；K／Mn 修正等後續處理與書的基團加成相同
        out = {**out, "tgSource": mr.PUBLIC_TG, "tgSourceLabel": PUBLIC_SIMPLE_LABEL}
    mn = c.get("_mn")
    mn = float(mn) if isinstance(mn, (int, float)) and not isinstance(mn, bool) and mn > 0 else None
    estimated = ut.mn_is_estimated(c.get("polymer"))
    if r.get("status") == "ok":
        inf = r.get("tgInfGroupK")
        if tr is not None and tr["method"] in BOOKLIKE and inf is not None and r.get("tgK") is not None:
            out["tgK"] = tr["value"] - (inf - r["tgK"])  # 同一個 K/Mn 修正量，套在固定寫法的 Tg∞ 上
            out["tgInfGroupK"] = tr["value"]
        if tr is not None and tr["method"] in BOOKLIKE and tr.get("note"):
            out["tgNote"] = tr["note"]  # 任務 P8-9：預估誤差（說明文字，不影響數值）
        if tr is not None and tr["method"] in BOOKLIKE and tr.get("uncertainty"):
            out["tgUncertainty"] = tr["uncertainty"]  # 任務 P8-10：混合 Tg 的誤差傳遞用
        if estimated and mn is not None and r.get("kUsed") is not None:
            out = _with_estimated_mn(out, float(r["kUsed"]), mn, c.get("polymer"))  # 任務 P8-42：Mn 由 Mw 估算
        return out
    # 任務 P8-42 B：含縮水甘油基的重複單元或 dgeba 類別，有 Mn 時用環氧系列式（取代原本未修正的無限分子量 Tg）
    if mn is not None and ut.is_epoxy_series_unit(c["canonicalSmiles"]):
        return _epoxy_series_unit_result(c, out, tr, mn, estimated)
    # 任務 P8-44 A2.1：沒有 K、分子式 C8H8O 的酚醛單元（例如間甲酚）：397.2 − 42,065 ÷ Mn
    if mn is not None and ut.is_cresol_isomer_unit(c["canonicalSmiles"]):
        return _cresol_average_result(c, out, r, tr, mn, estimated)
    if tr is None or tr["value"] is None:
        out["hint"] = HINT_SIMPLE
        return out
    flags = [x for x in (r.get("flags") or []) if x]
    # 任務 P8-44 A2.2：沒有 K 的酚醛（不含縮水甘油基），無限分子量 Tg 來自新方法時也做 − 42,065 ÷ Mn（P8-42 只修正書算得出的單元）
    if (mn is not None and tr["method"] not in BOOKLIKE and tr["value"] >= ut.MIN_TG_INF_K and ut.is_novolac_like_unit(c["canonicalSmiles"])
            and ut.glycidyl_count(c["canonicalSmiles"]) == 0):
        return _generic_k_result(c, out, r, tr, mn, estimated, flags, new_method=True)
    if tr["method"] in BOOKLIKE:
        # 任務 P8-42 C：沒有 K 的重複單元，有 Mn 且無限分子量 Tg ≥ 300 K 時用通用 K 做分子量修正
        # 任務 P8-51：公開資料法的單元（書的基團加成可能算不出，沒有 K）也照現有規則用通用 K 修正（Tg ≥ 300 K 才做）
        if mn is not None and tr["value"] >= ut.MIN_TG_INF_K and (str(r.get("missingReason") or "").startswith("缺 K：") or tr["method"] == mr.PUBLIC_TG):
            return _generic_k_result(c, out, r, tr, mn, estimated, flags)
        out.update({"status": "ok", "tgK": tr["value"], "tgInfGroupK": tr["value"], "missingReason": None, "flags": [*flags, FLAG_NO_MN],
                    "tgSourceLabel": PUBLIC_INF_LABEL if tr["method"] == "publicTg" else BOOK_INF_LABEL, "tgNote": "；".join(x for x in (r.get("missingReason"), tr.get("note")) if x),
                    **({"tgUncertainty": tr["uncertainty"]} if tr.get("uncertainty") else {})})
        return out
    out.update({"status": "ok", "tgK": tr["value"], "missingReason": None, "flags": [*flags, FLAG_TREND, FLAG_NEW], "tgSource": "newMethod",
                "tgSourceLabel": NEW_LABEL, "tgModel": tr["source"], "tgNote": tr.get("note", ""), "bookMissingReason": r.get("missingReason"),
                **({"tgUncertainty": tr["uncertainty"]} if tr.get("uncertainty") else {})})
    return out


def _relative_choice(c: Mapping[str, Any], r: dict[str, Any], units: list[Mapping[str, Any]], a: dict[str, Any] | None) -> dict[str, Any]:
    """任務 P8-5「相對 Tg 法」：成分就是所選的 A（從 k／Tg 表選、結構相同、均聚物）→ 表內 Tg；否則呼叫既有的相對 Tg 法；沒選 A → 缺值。
    任務 P8-6（使用者 2026-12-04 決定）：使用者選的 A 優先——成分本身在 k／Tg 表內但 A 選了別的材料時，用所選的 A 以相對 Tg 法計算，不回表內 Tg。"""
    if a is None:
        return _missing(r, NEED_A_CHOICE, [NEED_A_SMILES, NEED_A_TG])
    if len(units) == 1 and a["mode"] == "table" and a["row"] is not None and a["smiles"] is not None:
        if _canonical_no_maps(a["smiles"]) == _canonical_no_maps(units[0]["smiles"]):
            return _table_result(r, a["row"], a["smilesRow"])
    return _relative(c, r, a, units, prefer_a=True)


def resolve_component_tg(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-9（D77）：相對 Tg 法的 VvdW 用 3D 凡德瓦體積，算不出才用使用者的 Vω 表（vdw_source.relative_tg_volumes）。"""
    from .vdw_source import relative_tg_volumes

    with relative_tg_volumes():
        return mn_range_note(_resolve_component_tg(c, r))


def _copolymer_by_units(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-29：單元數 ≥ 2 的聚合物成分，Tg ＝ 各單元先各自當均聚物成分算 Tg（同一個 tgChoice、參考材料 A、Mn，
    走 `_resolve_component_tg`：表值優先、相對 Tg 法、書的方法、新方法、Mn 修正都照均聚物），再依質量分率 wᵢ ∝ xᵢ·Mᵢ 以 Fox 式合併；
    ± 用 `tg_mixing.fox_uncertainty` 傳遞各單元的 ±。任一單元算不出 → 共聚物缺值，原因寫明哪個單元。
    原本共聚物整體走 `_relative`（每 1 mol A 為基準）的算法不再用於 Tg（程式保留）。"""
    from .tg_mixing import fox_mix, fox_uncertainty, polymer_component_tg

    p = c["polymer"]
    base = {**r, "tgSource": COPOLYMER_SOURCE, "tgSourceLabel": COPOLYMER_LABEL, "bookComparison": None}

    def miss(reason: str, unit_result: Mapping[str, Any] | None = None) -> dict[str, Any]:
        out = {**base, "status": "missing", "tgK": None, "flags": [], "missingReason": reason}
        fb = unit_result.get("fallback") if unit_result is not None else None
        if isinstance(fb, Mapping):
            out["fallback"] = {**fb, "message": reason}
        return out

    analysis = analyze_polymer_units(p["units"][0]["smiles"], {"units": p["units"], "fractionBasis": p.get("fractionBasis") or "mol"})
    if not analysis["ok"]:
        return miss(f"共聚物 Tg 缺值：共聚物組成有問題（{analysis['problem']['message']}）")
    mn = c.get("_mn")
    sub_polymer = {k: v for k, v in p.items() if k not in ("units", "fractionBasis")}
    raw_w = [float(u["molFraction"]) * float(u["mUnit"]) for u in analysis["units"]]
    total = 0.0
    for w in raw_w:
        total = total + w
    rows: list[dict[str, Any]] = []
    for i, u in enumerate(analysis["units"]):
        sub = {**c, "name": f"{c['name']} 的單元 {i + 1}", "canonicalSmiles": u["smiles"], "polymer": sub_polymer}
        sub_base = polymer_component_tg(sub, mn, r.get("solidFraction"))
        res = mn_range_note(_resolve_component_tg(sub, sub_base))
        if res.get("status") != "ok" or res.get("tgK") is None:
            return miss(f"共聚物 Tg 缺值：單元 {i + 1}（{u['smiles']}）算不出：{res.get('missingReason') or '缺值'}", res)
        if not res["tgK"] > 0:
            return miss(f"共聚物 Tg 缺值：單元 {i + 1}（{u['smiles']}）的 Tg 算出 {res['tgK'] - KELVIN_OFFSET:.0f} °C（{res['tgK']:.0f} K，不是正的絕對溫度），無法以 Fox 式合併", res)
        rows.append({"index": i + 1, "smiles": u["smiles"], "molFraction": u["molFraction"], "massFraction": raw_w[i] / total, "res": res})
    tg_k = fox_mix([{"w": x["massFraction"], "tgK": x["res"]["tgK"]} for x in rows])
    unit_info: list[dict[str, Any]] = []
    lines: list[str] = []
    flags: list[str] = []
    for x in rows:
        res = x["res"]
        label = res.get("tgSourceLabel") or SOURCE_LABELS.get(res.get("tgSource"), str(res.get("tgSource")))
        unc = (res.get("tgUncertainty") or {}).get("value")
        tail = "；".join(t for t in (f"± {unc:.3g} K" if unc is not None else "", label, res.get("mnRangeNote") or "") if t)
        lines.append(f"單元 {x['index']}（質量分率 {x['massFraction'] * 100:.1f} %）：Tg {res['tgK'] - KELVIN_OFFSET:.1f} °C（{tail}）")
        flags.extend(f for f in (res.get("flags") or []) if f not in flags)
        unit_info.append({
            "index": x["index"], "smiles": x["smiles"], "molFraction": x["molFraction"], "massFraction": x["massFraction"], "tgK": res["tgK"],
            "tgSource": res.get("tgSource"), "tgSourceLabel": label, "flags": list(res.get("flags") or []), "uncertainty": res.get("tgUncertainty"),
        })
    out = {**base, "status": "ok", "tgK": tg_k, "missingReason": None, "flags": flags, "tgMethod": COPOLYMER_SOURCE, "tgModel": f"{COPOLYMER_LABEL}；{FOX_MIX_MODEL}", "copolymerUnits": unit_info}
    fu = fox_uncertainty(
        [{"status": "ok", "name": f"單元 {x['index']}", "solidFraction": x["massFraction"], "tgK": x["res"]["tgK"], "tgUncertainty": x["res"].get("tgUncertainty")} for x in rows], tg_k
    )
    unc_text = ""
    if "uncertainty" in fu:
        out["tgUncertainty"] = {**fu["uncertainty"], "basis": "由各單元誤差以 Fox 式傳遞"}
        unc_text = f"預估誤差 ±{fu['uncertainty']['value']:.3g} K（由各單元誤差以 Fox 式傳遞）"
    else:
        lacking = [f"單元 {x['index']}" for x in rows if not x["res"].get("tgUncertainty")]
        out["tgUncertaintyReason"] = f"{'、'.join(lacking)}的 Tg 沒有預估誤差（k／Tg 表的值或相對 Tg 法沒有檢驗值）；共聚物 Tg 不附 ±"
    out["tgNote"] = "；".join(t for t in (COPOLYMER_LABEL, *lines, unc_text) if t)  # 開頭不用「方法／預估誤差」：說明欄會把這兩種開頭當通用說明略過
    return out


def _resolve_component_tg(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """`tg_mixing.compute_formulation_tg` 的 polymer_resolver：r 是書的基團加成結果（任何狀態），回傳最後採用的成分 Tg。

    成分帶 tgChoice（任務 P8-5，使用者逐成分選）時照選擇走：simple → 書的基團加成；relative → 相對 Tg 法。
    沒有 tgChoice 的請求維持 P8-4 的順序（下方）。單元數 ≥ 2 的共聚物（任務 P8-29）各單元分別走同一順序，再以 Fox 式合併。"""
    units = _units(c)
    if len(units) > 1:
        return _copolymer_by_units(c, r)
    ref = _ref_of(c)
    a = _reference_a(ref) if ref is not None else None
    choice = c.get("tgChoice")
    if choice == "simple":
        return _simple(c, r)
    if choice == "relative":
        return _relative_choice(c, r, units, a)
    # （1）表內材料且組成沒改
    if len(units) == 1:
        hit = find_table_row_by_smiles(units[0]["smiles"])
        if hit is not None:
            return _table_result(r, hit[0], hit[1])
        if a is not None and a["mode"] == "table" and a["row"] is not None and a["smiles"] is not None:
            if _canonical_no_maps(a["smiles"]) == _canonical_no_maps(units[0]["smiles"]):
                return _table_result(r, a["row"], a["smilesRow"])
    # （3）沒有參考材料 A：書的基團加成，結果不變
    if a is None:
        return {**r, "tgSource": "book", "tgSourceLabel": BOOK_NO_A_LABEL, "hint": HINT_NO_A}
    # （2）／（4）
    return _relative(c, r, a, units)


def resolve_small_component(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
    """任務 P8-17（D77 補註）：不含 * 的成分依 `component_kind.classify`（可由成分的 componentKind 覆寫）分類；
    多官能反應性單體／樹脂走寡聚物路徑（文獻 Tg 計入混合；沒有文獻值時不計並寫明），其餘照舊是小分子。"""
    from . import component_kind as ck

    info = ck.classify(c["canonicalSmiles"], c.get("componentKind"))
    if info["kind"] != "oligomer":
        return {**r, "componentKind": "small", "kindReason": info["reason"]}
    return ck.oligomer_component_tg({**c, "_kindReason": info["reason"]}, r)


def compute_panel_tg(solid: Any, wt_pct_by_id: Any, mn_by_id: Any, *, error_messages: Any = None) -> dict[str, Any]:
    """配方面板的成分 Tg 與混合 Tg：每個聚合物成分用 `resolve_component_tg` 最後採用的 Tg 混合，並逐成分標出來源。"""
    out = compute_formulation_tg(solid, wt_pct_by_id, mn_by_id, error_messages=error_messages, polymer_resolver=resolve_component_tg, small_resolver=resolve_small_component)
    sources: list[dict[str, Any]] = []
    for comp in out.get("components", []):
        if comp.get("kind") == "oligomer":
            sources.append({"id": comp["id"], "name": comp["name"], "source": comp.get("tgSource", "none"), "label": comp.get("tgSourceLabel") or "寡聚物路徑：沒有文獻 Tg（未計入）", "status": comp["status"]})
            continue
        if comp.get("kind") != "polymer":
            continue
        src = comp.get("tgSource", "book")
        label = SOURCE_LABELS.get(src, src)
        if FLAG_MIDPOINT in (comp.get("flags") or []):
            label = f"{label}（取範圍中點）"
        sources.append({"id": comp["id"], "name": comp["name"], "source": src, "label": label, "status": comp["status"]})
    # 任務 P8-20：每個成分 Tg 帶上所用方法的目錄 id（method_catalog；沒有值或對不上的不帶）
    from . import method_catalog as mc

    def with_id(comp: dict[str, Any]) -> dict[str, Any]:
        if comp.get("status") != "ok" or comp.get("tgSource") is None:
            return comp
        try:
            return {**comp, "methodId": mc.method_id("tg_source", comp["tgSource"])}
        except KeyError:
            return comp

    return {**out, "components": [with_id(c) for c in out.get("components", [])], "componentSources": sources, **unaccounted_fields(out.get("components", []), wt_pct_by_id)}


UNACCOUNTED_LIMIT_WT_PCT = 5.0


def unaccounted_fields(components: Any, wt_pct_by_id: Any) -> dict[str, Any]:
    """任務 P8-42 D：固體中沒有算進混合 Tg 的成分（Tg 不適用或缺值；催化劑與標記為揮發的本來就不在成分清單裡）。
    合計 ≥ 5 wt% 時 belowOnly ＝ True，畫面把未固化 Tg 寫成「約 X °C 以下」，小字列出名稱與 wt%（實際會更低）。"""
    rows: list[dict[str, Any]] = []
    if not isinstance(wt_pct_by_id, Mapping):
        return {"unaccounted": rows, "unaccountedWtPct": 0.0, "belowOnly": False}
    for comp in components:
        if comp.get("status") not in ("not-applicable", "missing"):
            continue
        w = wt_pct_by_id.get(comp["id"])
        if isinstance(w, (int, float)) and not isinstance(w, bool) and w > 0:
            rows.append({"id": comp["id"], "name": comp["name"], "wtPct": float(w)})
    total = 0.0
    for x in rows:
        total = total + x["wtPct"]
    return {"unaccounted": rows, "unaccountedWtPct": total, "belowOnly": total >= UNACCOUNTED_LIMIT_WT_PCT}
