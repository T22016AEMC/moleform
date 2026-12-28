"""任務 P8-26：共聚物吸濕依質量分率加權、配方吸濕量（固體成分質量分率加權）。公開代表結構（D75）。"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import moleform_engine as engine  # noqa: E402

PS = "[*:1]CC([*:2])c1ccccc1"
NYLON66 = "[*:1]C(=O)NCCCCCCNC(=O)CCCC[*:2]"
PTFE = "[*:1]C(F)(F)C(F)(F)[*:2]"
PHENOL_NOVOLAC = "[*:1]c1ccc(O)c(C[*:2])c1"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
RH = 0.7


def _value(smiles: str, rh: float = RH) -> float:
    code, body = engine.handle_moisture({"smiles": smiles, "rh": rh})
    assert code == 200 and body["quantity"]["status"] == "predicted"
    return body["quantity"]["value"]


def test_homopolymer_value_unchanged_by_units_support() -> None:
    # 書 Example 18.4 的尼龍 6,6（既有測試的值）；不送 units 或只送一個單元，結果相同
    a = _value(NYLON66)
    code, body = engine.handle_moisture({"smiles": NYLON66, "rh": RH, "units": [{"smiles": NYLON66, "fraction": 100}]})
    assert code == 200 and body["quantity"]["value"] == a and "units" not in body
    assert a == pytest.approx(12.0 / 4.52, abs=0.2 / 4.52)  # 任務 P8-51：書的吸濕量在端點出口一律除以 4.52


def test_copolymer_50_wt_is_average_of_homopolymers() -> None:
    units = [{"smiles": PS, "fraction": 50}, {"smiles": NYLON66, "fraction": 50}]
    code, body = engine.handle_moisture({"smiles": PS, "rh": RH, "units": units, "fractionBasis": "wt"})
    assert code == 200 and body["quantity"]["status"] == "predicted"
    assert body["quantity"]["value"] == pytest.approx((_value(PS) + _value(NYLON66)) / 2, rel=1e-12)
    assert [u["massFraction"] for u in body["units"]] == pytest.approx([0.5, 0.5])
    assert not any("參考趨勢" in w for w in body["warnings"])  # 任務 P8-51：刪掉通用說明


def test_copolymer_mol_basis_weights_by_mass() -> None:
    from moleform_core import vm
    from moleform_core.mol_graph import mol_from_smiles, read_graph

    m = [vm.unit_mass_of(read_graph(mol_from_smiles(s))) for s in (PS, NYLON66)]
    units = [{"smiles": PS, "fraction": 50}, {"smiles": NYLON66, "fraction": 50}]
    code, body = engine.handle_moisture({"smiles": PS, "rh": RH, "units": units, "fractionBasis": "mol"})
    w1 = m[0] / (m[0] + m[1])
    assert code == 200
    assert body["units"][0]["massFraction"] == pytest.approx(w1, rel=1e-3)
    assert body["quantity"]["value"] == pytest.approx(w1 * _value(PS) + (1 - w1) * _value(NYLON66), rel=1e-3)


def test_copolymer_with_fully_uncovered_unit_is_missing_and_names_unit() -> None:
    units = [{"smiles": PS, "fraction": 50}, {"smiles": PTFE, "fraction": 50}]
    code, body = engine.handle_moisture({"smiles": PS, "rh": RH, "units": units, "fractionBasis": "wt"})
    assert code == 200 and body["quantity"]["status"] == "missing" and body["quantity"]["value"] is None
    assert "單元 2" in body["missingValues"][0]["reason"]


def test_copolymer_bad_composition_rejected() -> None:
    units = [{"smiles": PS, "fraction": 50}, {"smiles": NYLON66, "fraction": 40}]
    assert engine.handle_moisture({"smiles": PS, "rh": RH, "units": units, "fractionBasis": "wt"})[0] == 400
    assert engine.handle_moisture({"smiles": PS, "rh": RH, "units": "x"})[0] == 400


def _mix(components: list[dict], rh: float = RH) -> tuple[int, dict]:
    return engine.handle_mixture_moisture({"rh": rh, "components": components})


def test_mixture_50_50_is_average_of_component_values() -> None:
    code, body = _mix([{"name": "A", "w": 0.5, "smiles": PHENOL_NOVOLAC}, {"name": "B", "w": 0.5, "smiles": NYLON66}])
    assert code == 200 and body["quantity"]["status"] == "predicted"
    assert body["quantity"]["unit"] == "g 水／100 g"
    assert body["quantity"]["value"] == pytest.approx((_value(PHENOL_NOVOLAC) + _value(NYLON66)) / 2, rel=1e-12)


def test_mixture_normalises_weights_and_weights_by_mass_fraction() -> None:
    code, body = _mix([{"name": "A", "w": 30, "smiles": PHENOL_NOVOLAC}, {"name": "B", "w": 10, "smiles": NYLON66}])
    assert code == 200
    assert body["quantity"]["value"] == pytest.approx(0.75 * _value(PHENOL_NOVOLAC) + 0.25 * _value(NYLON66), rel=1e-12)


def test_mixture_small_molecule_uses_same_method() -> None:
    code, body = _mix([{"name": "樹脂", "w": 0.5, "smiles": PHENOL_NOVOLAC}, {"name": "DGEBA", "w": 0.5, "smiles": DGEBA}])
    assert code == 200 and body["quantity"]["status"] == "predicted"
    dgeba = next(c for c in body["components"] if c["name"] == "DGEBA")
    assert dgeba["value"] > 0
    # 含未涵蓋基團的說明（以零計）與反應基團說明
    assert any("DGEBA" in n and "未涵蓋基團" in n and "以零計，可能偏低" in n for n in body["uncoveredNotes"])
    assert not any("含未涵蓋基團" in w or "以零計" in w for w in body["warnings"])  # 任務 P8-52：結果頁的說明不再放這句（uncoveredNotes 欄位照舊）
    assert "以硬化前的結構計算，未計入反應生成的基團" not in body["warnings"]  # 任務 P8-51：配方吸濕量改用固化後的結構，這句刪掉


def test_mixture_copolymer_component_uses_units() -> None:
    units = [{"smiles": PS, "fraction": 50}, {"smiles": NYLON66, "fraction": 50}]
    code, body = _mix([{"name": "共聚物", "w": 0.5, "units": units, "fractionBasis": "wt"}, {"name": "B", "w": 0.5, "smiles": NYLON66}])
    assert code == 200
    copo = (_value(PS) + _value(NYLON66)) / 2
    assert body["quantity"]["value"] == pytest.approx((copo + _value(NYLON66)) / 2, rel=1e-12)


def test_mixture_missing_component_names_it() -> None:
    code, body = _mix([{"name": "A", "w": 0.5, "smiles": NYLON66}, {"name": "氟樹脂", "w": 0.5, "smiles": PTFE}])
    assert code == 200 and body["quantity"]["status"] == "missing" and body["quantity"]["value"] is None
    assert "氟樹脂" in body["reason"]
    # 書中空白格（–NH3⁺ 在 RH 0.5）：也是缺值並寫明成分
    code, body = _mix([{"name": "銨鹽", "w": 1, "smiles": "C[NH3+]"}], rh=0.5)
    assert code == 200 and body["quantity"]["status"] == "missing" and "銨鹽" in body["reason"]


def test_mixture_rejects_bad_input() -> None:
    assert engine.handle_mixture_moisture({"rh": 0.6, "components": [{"w": 1, "smiles": NYLON66}]})[0] == 400
    assert engine.handle_mixture_moisture({"rh": RH, "components": []})[0] == 400
    assert engine.handle_mixture_moisture({"rh": RH, "components": [{"w": 0, "smiles": NYLON66}]})[0] == 400
    assert engine.handle_mixture_moisture({"rh": RH})[0] == 400


def test_route_registered() -> None:
    assert "/mixture-moisture" in engine.POST_ROUTES


def test_dmso_viscosity_is_25c_literature_value() -> None:
    from moleform_core import viscosity as v

    q = v.solvent_viscosity({"smiles": "CS(C)=O"}, 25)["atTemperature"]
    assert q["value"] == pytest.approx(1.99) and q["status"] == "literature"
