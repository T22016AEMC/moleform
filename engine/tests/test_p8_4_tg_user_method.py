"""任務 P8-4：成分 Tg 改以使用者的相對 Tg 法為主（D61、任務 038／038c）。
最少的單元測試：表內材料直接顯示、選 A 自動帶出、沒選 A 時與舊結果相同、有 A 但缺 VW 的原因文字；另含驗收範例經面板路徑與既有函式逐位相同、共聚物手算。
Tg_A 350 °C、k 0.628、0.62 等是測試用的輸入值，不是材料數據。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import moleform_engine as eng  # noqa: E402
from moleform_core import tg_mixing, vw  # noqa: E402
from moleform_core.component_tg import HINT_NO_A, compute_panel_tg  # noqa: E402
from moleform_core.packing_k import load_packing_k_rows  # noqa: E402
from moleform_core.packing_k_smiles import load_packing_k_smiles_rows, smiles_row_of  # noqa: E402
from moleform_core.relative_tg import relative_tg  # noqa: E402
from moleform_core.vdw_source import relative_tg_volumes, vdw_volume  # noqa: E402

PMMA = "*CC(*)(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"
NAPH = "*Cc1ccc2ccccc2c1*"
CARDO = "[*:1]c1ccc(C2(c3ccc([*:2])c(O)c3)c3ccccc3-c3ccccc32)cc1O"  # 雙酚茀單元（VW 有，含 Bondi 補充）
NAPH_CH = "[*:1]C([*:2])c1ccc2ccccc2c1"  # 萘基次甲基單元


def _comp(id_: str, smiles: str, **extra: object) -> dict:
    return {"id": id_, "name": extra.pop("name", id_), "category": "Resin", "canonicalSmiles": smiles, **extra}


def _panel(*comps: dict) -> dict:
    code, body = eng.handle_tg_mixing({"components": list(comps), "wtPct": {c["id"]: 100 / len(comps) for c in comps}, "mn": {c["id"]: 50000 for c in comps}})
    assert code == 200, body
    return body


def test_smiles_table_matches_k_table() -> None:
    k_rows = load_packing_k_rows()
    s_rows = load_packing_k_smiles_rows()
    assert [r.id for r in s_rows] == [r.id for r in k_rows]
    assert [r.name for r in s_rows] == [r.name for r in k_rows]
    assert all(r.review_status == "pending" for r in s_rows)
    assert all((r.smiles != "" and r.basis != "") or (r.smiles == "" and r.notes != "") for r in s_rows)


def test_table_material_shows_table_tg() -> None:
    # 表內材料且組成沒改 → 表內 Tg（兩類：酚醛、聚醯亞胺；聚醯亞胺的 VW 缺基團也不影響）
    for id_ in ("PK12", "PK18"):
        row = next(r for r in load_packing_k_rows() if r.id == id_)
        c = _panel(_comp("p", smiles_row_of(id_).smiles))["components"][0]
        assert c["status"] == "ok" and c["tgSource"] == "table"
        assert c["tableTg"]["raw"] == row.tg_text
        assert "結構對應待使用者審" in c["flags"]
    # 範圍：保留原文，數值取中點並標明
    body = _panel(_comp("p", PMMA))
    c = body["components"][0]
    assert c["tableTg"]["raw"] == "115–120" and c["tgK"] == pytest.approx(117.5 + 273.15)
    assert "取範圍中點" in c["flags"]
    assert body["componentSources"][0]["label"] == "k／Tg 表的值（取範圍中點）"
    assert body["quantity"]["value"] == pytest.approx(117.5 + 273.15)


def test_selected_a_brings_tg_and_k_from_table() -> None:
    c = _panel(_comp("p", PS, referencePolymer={"tableId": "PK02"}))["components"][0]
    assert c["status"] == "ok" and c["tgSource"] == "relativeTg"
    rt = c["relativeTg"]
    assert rt["tgA"]["source"] == "table" and rt["tgA"]["raw"] == "115–120"
    assert rt["reference"]["smilesSource"] == "table" and rt["reference"]["smiles"] == PMMA
  # 任務 P8-9（D77）：相對 Tg 法的 VvdW 改為 3D 凡德瓦體積優先、Vω 表退路（原本綁書的 VW）
    with relative_tg_volumes():
        direct = relative_tg({"a": {"monomers": [{"name": "PMMA", "smiles": PMMA}]}, "b": {"monomers": [{"smiles": PS}]}})
    assert c["tgK"] == direct["tgB"]["tgK"]
    # 使用者覆寫 Tg 與 k
    c2 = _panel(_comp("p", PS, referencePolymer={"tableId": "PK02", "tgC": 100, "packingK": 0.65}))["components"][0]
    assert c2["relativeTg"]["tgA"]["source"] == "user"
    with relative_tg_volumes():
        direct2 = relative_tg({"a": {"monomers": [{"name": "PMMA", "smiles": PMMA, "packingK": 0.65}]}, "b": {"monomers": [{"smiles": PS}]}, "tgA": {"value": 100, "unit": "C"}})
    assert c2["tgK"] == direct2["tgB"]["tgK"]


def test_no_reference_same_as_before() -> None:
    # 不在表內的材料、沒指定 A：與修改前（書的基團加成，不帶 resolver）逐位相同
    for comps in ([_comp("s", PS)], [_comp("s", PS), _comp("n", NAPH)]):
        wt = {c["id"]: 100 / len(comps) for c in comps}
        mn = {c["id"]: 50000 for c in comps}
        before = tg_mixing.compute_formulation_tg(comps, wt, mn)
        after = compute_panel_tg(comps, wt, mn)
        assert after["tgK"] == before["tgK"] and after["status"] == before["status"] and after["partial"] == before["partial"]
        for b, a in zip(before["components"], after["components"]):
            assert a["tgK"] == b["tgK"] and a["status"] == b["status"] and a["missingReason"] == b["missingReason"]
            assert a["hint"] == HINT_NO_A


def test_reference_with_missing_vw_explains() -> None:
  # 任務 P8-9（D77）：相對 Tg 法的 VvdW 改為 3D 凡德瓦體積優先、Vω 表退路（原本綁書的 VW）
    # 書的 VW 缺基團的 A（6FDA-Durene）現在由 3D 體積補上，算得出並寫明體積來源
    c = _panel(_comp("p", PS, referencePolymer={"tableId": "PK18"}))["components"][0]
    assert c["status"] == "ok" and c["tgK"] is not None
    assert c["relativeTg"]["aUnits"][0]["vwSource"].startswith("3D 凡德瓦體積")
    blank = _panel(_comp("p", PS, referencePolymer={"tableId": "PK43"}))["components"][0]
    assert "SMILES 留空" in blank["missingReason"] and blank["fallback"]["remedy"].startswith("可以：")


def _unit_tg_by_relative(unit: str, a: dict, k: float | None, tg_a_c: float) -> float:
    """單一單元當均聚物 B（A 同一個）的相對 Tg 法結果（K）：直接呼叫既有 relative_tg，供下面的共聚物測試手算用。"""
    b = {"smiles": unit, **({"packingK": k} if k is not None else {})}
    with relative_tg_volumes():
        return relative_tg({"a": {"monomers": [a]}, "b": {"monomers": [b]}, "tgA": {"value": tg_a_c, "unit": "C"}})["tgB"]["tgK"]


def _fox_by_units(units: list[dict], tgs: list[float]) -> float:
    from moleform_core.copolymer import analyze_polymer_units

    info = analyze_polymer_units(units[0]["smiles"], {"units": units, "fractionBasis": "mol"})["units"]
    w = [u["molFraction"] * u["mUnit"] for u in info]
    return 1 / sum(wi / sum(w) / t for wi, t in zip(w, tgs))


def test_acceptance_example_via_panel_equals_existing_function() -> None:
    # 任務 P8-29：共聚物 Tg ＝ 各單元（各自當均聚物、同一個參考材料 A）的相對 Tg 以 Fox 式合併；單元的值與直接呼叫既有 relative_tg 逐位相同
    units = [{"smiles": CARDO, "fraction": 50}, {"smiles": NAPH_CH, "fraction": 50}]
    comp = _comp("p", CARDO, polymer={"units": units, "fractionBasis": "mol"}, packingK=0.628, referencePolymer={"smiles": CARDO, "tgC": 350, "packingK": 0.628})
    c = _panel(comp)["components"][0]
    a = {"smiles": CARDO, "packingK": 0.628}
    tgs = [_unit_tg_by_relative(CARDO, a, 0.628, 350), _unit_tg_by_relative(NAPH_CH, a, 0.628, 350)]
    assert c["status"] == "ok" and c["tgSource"] == "copolymerFox"
    assert tgs[0] == pytest.approx(350 + 273.15)  # 單元 1 與 A 同結構
    assert c["tgK"] == pytest.approx(_fox_by_units(units, tgs), rel=1e-12)
    assert [u["tgK"] for u in c["copolymerUnits"]] == pytest.approx(tgs, rel=1e-12)


def test_copolymer_hand_calc() -> None:
    # B = PMMA 單元 : PS 單元 = 2 : 1（mol）、A = k 表的 PMMA（k 0.660、Tg 115–120 → 117.5 °C）、PS 單元 k 0.62（使用者輸入）
    # 任務 P8-29：PMMA 單元 ＝ A ＝ 表內 Tg 117.5 °C；PS 單元當均聚物 B：Δf = (Vf_PS − Vf_PMMA) ÷ (VW_PMMA / 0.66)、Vf = VW × (1/k − 1.3)、Δα = 0.55×10⁻³ × 0.66；再以 Fox 式合併
    units = [{"smiles": PMMA, "fraction": 200 / 3}, {"smiles": PS, "fraction": 100 / 3}]
    comp = _comp("p", PMMA, polymer={"units": units, "fractionBasis": "mol"}, packingK=0.62, referencePolymer={"tableId": "PK02"})
    c = _panel(comp)["components"][0]
    v_pmma = vdw_volume(PMMA)["value"]
    v_ps = vdw_volume(PS)["value"]
    d_f = (v_ps * (1 / 0.62 - 1.3) - v_pmma * (1 / 0.66 - 1.3)) / (v_pmma / 0.66)
    tg_ps = 117.5 + 273.15 - d_f / (0.55e-3 * 0.66)
    tgs = [117.5 + 273.15, tg_ps]
    assert c["status"] == "ok"
    assert [u["tgSource"] for u in c["copolymerUnits"]] == ["table", "relativeTg"]
    assert c["copolymerUnits"][1]["tgK"] == pytest.approx(tg_ps, rel=1e-9)
    assert c["tgK"] == pytest.approx(_fox_by_units(units, tgs), rel=1e-9)
