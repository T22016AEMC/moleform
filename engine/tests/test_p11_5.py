"""任務 P11-5：表面張力的矽與硫氧雙鍵補充、分解溫度與介電常數的公開文獻值、小分子 δD 的上限。只用公開代表結構（D75）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import method_resolve as mr
from moleform_core import monomer_literature as ml
from moleform_core import parachor as par
from moleform_core import surface_gradient as sg
from moleform_core import td_public as tp

TEOS, MTMS, SULFOLANE = "CCO[Si](OCC)(OCC)OCC", "CO[Si](C)(OC)OC", "O=S1(=O)CCCC1"
DDS = "Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
BAA = "CC(C)(c1ccc2OCN(c3ccccc3)Cc2c1)c1ccc2OCN(c3ccccc3)Cc2c1"


def _gamma(smiles: str, density: float, user: float | None = None) -> dict:
    return sg.component_gamma({"smiles": smiles, "density": density, "userDensity": user})


# ---------- 表面張力 ----------


def test_literature_surface_tension_and_density() -> None:
    assert _gamma(TEOS, 0.9334)["gamma"] == pytest.approx(21.18)
    assert ml.lookup(SULFOLANE, "surface_tension").value == 47.95  # 30 °C
    assert 48.0 < _gamma(SULFOLANE, 1.263)["gamma"] < 49.0  # 換算到 25 °C
    assert ml.lookup(MTMS, "density").value == 0.955 and ml.lookup(MTMS, "surface_tension") is None
    assert "小分子補充表" in _gamma(TEOS, 0.9334)["gammaSource"]


def test_silane_and_sulfonyl_need_measured_density() -> None:
    # 有文獻密度：不管請求送來的密度是多少，都用文獻密度
    assert _gamma(MTMS, 1.001)["gamma"] == pytest.approx(_gamma(MTMS, 0.955)["gamma"]) == pytest.approx(23.04, abs=0.05)
    # 沒有文獻密度：估算密度不用；使用者填了密度才算
    assert _gamma(DDS, 1.395)["reason"] == sg.MEASURED_DENSITY_REASON
    assert _gamma(DDS, 1.33, 1.33)["gamma"] == pytest.approx(64.3, abs=0.2)
    # 一般小分子照舊：估算密度也算
    assert "gamma" in _gamma("Nc1ccccc1", 1.0136)
    # 補充增量沒有涵蓋的結構仍缺值，原因不是密度
    assert "沒有涵蓋" in _gamma("C[Si](C)(C)c1ccc([N+](=O)[O-])cc1", 1.0, 1.0)["reason"]


@pytest.mark.parametrize(("smiles", "density", "literature"), [(TEOS, 0.9334, 21.18), ("CS(C)=O", 1.100, 43.54), ("COS(=O)(=O)OC", 1.3319, 38.93), (SULFOLANE, 1.263, 47.95)])
def test_supplement_increments_against_literature(smiles: str, density: float, literature: float) -> None:
    res = par.compute_surface_tension(smiles, 25.0, None, density, None, True)
    gammas = [s["gamma"]["value"] for s in res["sets"]]
    assert sum(gammas) / len(gammas) == pytest.approx(literature, abs=3.0)


def test_parachor_without_supplement_is_unchanged() -> None:
    assert par.compute_surface_tension(TEOS, 25.0, None, 0.9334)["status"] == "missing"
    assert par.compute_surface_tension("*O[Si](*)(C)C", 25.0, None, 0.97, None, True)["status"] == "missing"  # 聚合物不用補充增量


def test_coating_with_dds() -> None:
    def run(user: float | None) -> dict:
        dds = {"name": "DDS", "smiles": DDS, "zone": "solid", "massG": 36.5, "density": user or 1.395, **({"userDensity": user} if user else {})}
        code, body = eng.handle_coating({"components": [{"name": "DGEBA", "smiles": DGEBA, "zone": "solid", "massG": 100, "density": 1.125}, dds], "substrates": [{"id": "si"}]})
        assert code == 200, body
        return body

    assert run(None)["film"] is None and "「DDS」" in run(None)["filmReason"] and "填寫此成分的密度" in run(None)["filmReason"]
    assert 40 < run(1.33)["film"]["gamma"] < 55


def test_wetting_uses_user_density() -> None:
    def run(extra: dict) -> dict:
        return eng.handle_wetting({"solid": {"smiles": "*CC(*)(C)C(=O)OC"}, "liquid": {"smiles": "CO[Si](CCCOCC1CO1)(OC)OC", "density": 1.07, **extra}})[1]

    a, b = str(run({})), str(run({"userDensity": 1.07}))
    assert "填寫此成分的密度" in a and "填寫此成分的密度" not in b


# ---------- 分解溫度 ----------


def _td(smiles: str, level: int = 95) -> dict:
    code, body = eng.handle_td({"smiles": smiles, "tdLevel": level})
    assert code == 200, body
    return body


@pytest.mark.parametrize(("alkyl", "celsius"), [("CCCC", 380), ("CCCCCC", 376), ("CCCCCCCC", 383), ("CCCCCCCCCC", 390)])
def test_polynorbornene_literature_td95(alkyl: str, celsius: float) -> None:
    body = _td(f"*C1C(*)C2CC1CC2{alkyl}")
    assert body["method"] == "publicMeasured" and body["quantity"]["value"] - 273.15 == pytest.approx(celsius, abs=0.01)
    t = [body["quantity"]["levels"][k]["tdC"] for k in ("99", "98", "95", "90", "50")]
    assert t == sorted(t)


def test_bridged_backbone_without_literature_is_missing() -> None:
    for s in ("*C1C(*)C2CC1CC2", "*C1C(*)C2CC1CC2C(=O)OC"):
        body = _td(s)
        assert body["quantity"]["value"] is None and body["message"] == tp.BRIDGED_REASON and "missing" not in body
    units = [{"smiles": "*C1C(*)C2CC1CC2", "fraction": 50}, {"smiles": "*CC*", "fraction": 50}]
    assert tp.td_level_for_spec({"smiles": units[0]["smiles"], "units": units, "fractionBasis": "mol"}, 95)["value"] is None
    # 側鏈的橋環、開環聚合的主鏈照算
    for s in ("*CC(*)(C)C(=O)OC1CC2CCC1(C)C2(C)C", "*C=CC1CCC(*)C1"):
        assert not tp.bridged_backbone(s) and _td(s)["quantity"]["value"] is not None


# ---------- 介電常數 ----------


@pytest.mark.parametrize(("smiles", "eps"), [("*CC(*)(F)F", 10), ("*C(F)(F)C*", 10), ("*CC(*)O", 12), ("*CC(*)(C)C(=O)OC", 4.5), ("*C(F)(F)C(*)(F)F", 2), ("*CC*", 2.3)])
def test_polymer_epsilon_literature(smiles: str, eps: float) -> None:
    r = mr.resolve_epsilon({"smiles": smiles})
    assert r["value"] == eps and r["method"] == "literature" and "1 kHz" in r["note"]
    assert "DECISIONS" not in r["source"] + r["note"] and "P8-" not in r["source"] + r["note"]
    assert eng.handle_dielectric({"smiles": smiles})[1]["quantities"]["epsilon"]["methodId"] == "epsilon.literature_polymer"


def test_partly_fluorinated_chain_is_missing() -> None:
    body = eng.handle_dielectric({"smiles": "*CC(*)F"})[1]
    assert body["quantities"]["epsilon"]["value"] is None and body["epsilonReason"] == mr.PARTLY_FLUORINATED_REASON
    assert mr.partly_fluorinated_chain("*C(F)(F)C(*)F")
    for s in ("*C(F)(F)C(*)(F)F", "*C(F)(F)C(*)(F)Cl", "*CC(*)(C)C(=O)OCC(F)(F)F", "*CC(*)c1ccc(F)cc1"):
        assert not mr.partly_fluorinated_chain(s), s


def test_mixture_with_polymer_literature_has_no_uncertainty() -> None:
    code, body = eng.handle_mixture_dielectric({"basis": "volume", "components": [{"name": "a", "phi": 0.5, "smiles": "*CC(*)(C)C(=O)OC"}, {"name": "b", "phi": 0.5, "smiles": "*CC(*)(C)C(=O)OCC"}]})
    assert code == 200 and body["status"] == "predicted" and "uncertainty" not in body and "uncertaintyReason" in body


# ---------- δD ----------


def test_small_molecule_delta_d_above_range_uses_refractive_index() -> None:
    for s, lo, hi in ((BAA, 18.5, 20.5), (DGEBA, 17.5, 19.5)):
        u = mr.sp2008_unit(s)
        assert u["sp"]["values"]["d"] > mr.SP2008_SMALL_DELTA_D_MAX and lo < u["values"]["d"] < hi and u["dFromN"] is not None
        assert u["values"]["total"] == pytest.approx(math.sqrt(sum(u["values"][k] ** 2 for k in ("d", "p", "hb"))))
    # 沒有超過的不變；聚合物不套用
    plain = mr.sp2008_unit("C=C(C)C(=O)OC")
    assert plain["dFromN"] is None and plain["values"]["d"] == plain["sp"]["values"]["d"]
    assert mr.sp2008_unit("[*:1]C1C([*:2])c2cccc3cccc1c23")["dFromN"] is None
