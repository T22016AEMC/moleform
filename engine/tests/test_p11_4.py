"""任務 P11-4：吸濕量缺極性基團時缺值、潤濕用 25 °C 的表面張力、說明文字不帶內部代號。結構都是公開的代表性結構。"""

from __future__ import annotations

import pytest

import moleform_engine as eng
from moleform_core import moisture as ms

KAPTON = "*c1ccc(Oc2ccc(N3C(=O)c4cc5C(=O)N(*)C(=O)c5cc4C3=O)cc2)cc1"
PES = "*Oc1ccc(cc1)S(=O)(=O)c1ccc(*)cc1"
PVP = "*CC(*)N1CCCC1=O"
PMMA = "*CC(*)(C)C(=O)OC"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
DDS = "Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1"


@pytest.mark.parametrize("smiles", [KAPTON, PES, PVP])
def test_polymer_with_uncovered_polar_group_is_missing(smiles: str) -> None:
    r = ms.compute_moisture(smiles, 0.7)
    assert r["status"] == "missing" and r["missingValues"][0]["reason"] == ms.POLAR_UNCOVERED_REASON
    code, out = eng.handle_moisture({"smiles": smiles, "rh": 0.7})
    assert code == 200 and out["quantity"]["value"] is None


@pytest.mark.parametrize(
    "smiles",
    [PMMA, "*Oc1ccc(C(C)(C)c2ccc(OC(*)=O)cc2)cc1", "*OCCCCOC(=O)Nc1ccc(Cc2ccc(NC(*)=O)cc2)cc1", "*C(=O)Nc1ccc(Cc2ccc(NC(=O)OCCCCO*)cc2)cc1",
     "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1", "*[Si](C)(C)O*", "*CC(*)(F)F", DDS, "NCCNCCN", "CC1CCC2C(=O)OC(=O)C2C1"],
)  # fmt: skip
def test_others_keep_their_value(smiles: str) -> None:
    a, b = ms.compute_moisture(smiles, 0.7), ms.compute_moisture(smiles, 0.7, allow_polar=True)
    assert a["status"] == "ok" and a["value"] == b["value"]


def test_mixture_ignores_small_amount_only() -> None:
    def run(w: float) -> dict:
        return ms.compute_moisture_mixture([{"name": "PMMA", "smiles": PMMA, "w": 100 - w}, {"name": "PI", "smiles": KAPTON, "w": w}], 0.7)

    assert run(5)["status"] == "ok"
    r = run(20)
    assert r["status"] == "missing" and "「PI」" in r["reason"]


def _wet(liquid: dict) -> dict:
    code, out = eng.handle_wetting({"solid": {"smiles": PMMA}, "liquid": liquid})
    assert code == 200
    return out


def test_wetting_uses_the_same_surface_tension_as_the_detail_table() -> None:
    smiles = "COCCOCCOC"  # 二乙二醇二甲醚：溶劑資料表沒有
    assert _wet({"smiles": smiles})["quantities"]["theta"]["value"] is None  # 不給密度：照舊
    r = _wet({"smiles": smiles, "density": 0.919})
    code, g = eng.handle_surface_gradient({"components": [{"name": "a", "smiles": smiles, "zone": "liquid", "massG": 1, "density": 0.919}]})
    assert code == 200 and r["quantities"]["gammaLV"]["value"] == g["components"][0]["gamma"]
    assert r["quantities"]["theta"]["value"] == 0.0


def test_wetting_literature_value_is_converted_to_25c() -> None:
    gbl = "O=C1CCCO1"
    assert _wet({"smiles": gbl, "density": 1.13})["quantities"]["gammaLV"]["value"] < _wet({"smiles": gbl})["quantities"]["gammaLV"]["value"]


def test_group_names_have_no_internal_id() -> None:
    from moleform_core import site_activity as sa

    names = sa._group_names()
    assert names["acid.carboxylic"] == "羧酸" and names["initiator.photo"] == "光自由基起始劑"
    assert all(v not in names for v in names.values())
