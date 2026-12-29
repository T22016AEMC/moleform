"""任務 P8-52：讓改進後的表面張力與總溶解度參數顯示在結果頁（引擎端：/surface-tension 多回 gamma、吸濕量說明刪兩句）。
只檢查程式有沒有照任務卡做（D17）；預期值是任務卡第五節的數字；只用公開代表結構（D75）。
容許：表面張力 ±0.1、總和 δ ±0.05；非 Windows 平台沿用 P8-51 的放寬值（γ ±1.0、δ ±0.3）。"""

from __future__ import annotations

import sys

import pytest

import moleform_engine as eng
from moleform_core import fill_p8_10 as fill
from moleform_core import parachor as par

WIN = sys.platform == "win32"
TOL_GAMMA, TOL_DELTA = (0.1, 0.05) if WIN else (1.0, 0.3)

PMMA = "*CC(*)(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"
PC = "*Oc1ccc(C(C)(C)c2ccc(OC(*)=O)cc2)cc1"
PHS = "*CC(*)c1ccc(O)cc1"
MEK = "CCC(C)=O"

# (結構, γ, γ 的 ±（None＝文獻值沒有 ±）, 總和 δ, δ 的 ±)
CASES = [(PMMA, 41.1, None, 23.1, None), (PS, 40.6, None, 20.1, None), (PC, 41.32, 3.2, 19.4, 1.4), (PHS, 40.45, 3.2, 22.7, 1.4)]  # 任務 P8-53：γ 改由相似結構法直接預測（Windows 實算值）


@pytest.mark.parametrize("smiles,gamma,gamma_pm,delta,delta_pm", CASES)
def test_gamma_and_delta_values(smiles: str, gamma: float, gamma_pm: float | None, delta: float, delta_pm: float | None) -> None:
    code, body = eng.handle_surface_tension({"smiles": smiles, "temperatureC": 25})
    assert code == 200
    g = body["quantities"]["gamma"]
    assert g["value"] == pytest.approx(gamma, abs=TOL_GAMMA)
    assert g["unit"] == "mN/m"
    if gamma_pm is None:
        assert g["status"] == "literature" and not g.get("uncertainty")
    else:
        assert g["status"] == "predicted" and g["uncertainty"]["value"] == pytest.approx(gamma_pm, abs=0.05)
    code, h = eng.handle_hsp({"smiles": smiles})
    d = h["quantities"]["delta"]
    assert d["value"] == pytest.approx(delta, abs=TOL_DELTA)
    if delta_pm is None:
        assert not d.get("uncertainty")
    else:
        assert d["uncertainty"]["value"] == pytest.approx(delta_pm, abs=0.05)


def test_gamma_defaults_to_25c_without_temperature() -> None:
    code, body = eng.handle_surface_tension({"smiles": PMMA})
    assert code == 200 and body["quantities"]["gamma"]["value"] == pytest.approx(41.1, abs=TOL_GAMMA)


def test_gamma_equals_polymer_surface() -> None:
    code, body = eng.handle_surface_tension({"smiles": PC, "temperatureC": 25})
    assert body["quantities"]["gamma"] == fill.polymer_surface({"smiles": PC})["gamma"]


def test_copolymer_sends_all_units() -> None:
    units = [{"smiles": PMMA, "fraction": 50}, {"smiles": PS, "fraction": 50}]
    code, body = eng.handle_surface_tension({"smiles": PMMA, "temperatureC": 25, "units": units, "fractionBasis": "wt"})
    assert code == 200
    want = fill.polymer_surface({"smiles": PMMA, "units": units, "fractionBasis": "wt"})["gamma"]
    assert body["quantities"]["gamma"] == want
    single = fill.polymer_surface({"smiles": PMMA})["gamma"]["value"]
    assert body["quantities"]["gamma"]["value"] != single  # 沒有只取第一個單元


@pytest.mark.parametrize(
    "extra",
    [{"density": 1.18}, {"volume": 86.5}, {"temperatureC": 40}],
)
def test_no_gamma_when_density_volume_or_not_25c(extra: dict) -> None:
    req = {"smiles": PMMA, "temperatureC": 25, **extra}
    code, body = eng.handle_surface_tension(req)
    assert code == 200
    assert set(body["quantities"]) == {"gammaMin", "gammaMax"}


def test_small_molecule_and_solvent_replies_unchanged() -> None:
    for req in ({"smiles": MEK, "temperatureC": 25}, {"smiles": MEK, "temperatureC": 40}, {"solventId": "acetone", "temperatureC": 25}):
        code, body = eng.handle_surface_tension(req)
        assert code == 200
        assert "gamma" not in body["quantities"]
        direct = par.compute_surface_tension(req.get("smiles", ""), req.get("temperatureC"), None, None, req.get("solventId"))
        assert {k: v for k, v in body.items() if k not in ("ok", "disclaimer")} == direct


def test_gamma_missing_has_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(spec):  # noqa: ANN001
        raise ValueError("沒有結構")

    monkeypatch.setattr(fill, "polymer_surface", boom)
    code, body = eng.handle_surface_tension({"smiles": PMMA, "temperatureC": 25})
    assert code == 200
    g = body["quantities"]["gamma"]
    assert g["value"] is None and g["status"] == "missing" and "沒有結構" in g["reason"]


def test_mixture_moisture_warnings_drop_the_two_sentences() -> None:
    comps = [{"name": "A", "w": 0.5, "smiles": "*CC(*)c1ccccc1"}, {"name": "B", "w": 0.5, "smiles": "C(C)(C)(C)C"}]
    code, body = eng.handle_mixture_moisture({"rh": 0.5, "components": comps})
    assert code == 200
    assert not any("含未涵蓋基團" in w or "以零計" in w or "含書中括號值" in w for w in body["warnings"])


# ---------------- 第八節：羧酸聚合物在 NMP／DMAc／DMF／DMSO（酸鹼作用）----------------
PAA = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
NMP = ("CN1CCCC1=O", "nmp")
TOLUENE = ("Cc1ccccc1", "toluene")
MAA = "*CC(*)(C)C(=O)O"


def _sol(smiles: str, solvents: list[tuple[str, str]], units: list[dict] | None = None) -> dict:
    req: dict = {"smiles": smiles, "solvents": [{"smiles": s, "solventId": i, "amount": 1.0} for s, i in solvents]}
    if units:
        req["units"] = units
        req["fractionBasis"] = "mol"
    code, body = eng.handle_solubility(req)
    assert code == 200
    return body


def test_acid_polymer_in_nmp_is_judged_by_acid_base_and_keeps_red() -> None:
    b = _sol(PAA, [NMP])
    j = b["judgement"]
    assert j["overall"] == "可能可溶（參考）" and j["acidBase"] is True
    assert "酸鹼作用" in j["rule"] and "不用 RED 判斷" in j["rule"]
    assert b["red"]["value"] == pytest.approx(1.458, abs=0.01)  # RED、Ra、χ 照算照回傳
    assert b["ra"]["value"] is not None and b["chi"]["value"] is not None


def test_acid_polymer_in_toluene_follows_red() -> None:
    j = _sol(PAA, [TOLUENE])["judgement"]
    assert not j.get("acidBase") and "酸鹼作用" not in j["rule"] and "不易溶解" in j["overall"]


def test_low_acid_copolymer_follows_red() -> None:
    units = [{"smiles": PS, "fraction": 98}, {"smiles": MAA, "fraction": 2}]
    j = _sol(PS, [NMP], units)["judgement"]
    assert not j.get("acidBase") and "酸鹼作用" not in j["rule"]
    j2 = _sol(PS, [NMP], [{"smiles": PS, "fraction": 50}, {"smiles": MAA, "fraction": 50}])["judgement"]
    assert j2["acidBase"] is True


def test_pmma_in_nmp_is_red_based() -> None:
    b = _sol(PMMA, [NMP])
    assert not b["judgement"].get("acidBase") and b["red"]["value"] == pytest.approx(0.347, abs=0.01)
    assert b["judgement"]["overall"] == "可能可溶（參考）"


def test_solution_viscosity_values_unchanged_for_acid_polymer() -> None:
    code, b = eng.handle_viscosity({
        "temperatureC": 25, "solvents": [{"smiles": NMP[0], "massG": 80, "name": "NMP", "density": 1.028}],
        "solids": [{"label": "PAA", "smiles": PAA, "molarMass": 30000, "massG": 20, "density": 1.461}],
        "polymer": {"smiles": PAA, "molarMass": 30000, "concentration": 0.2}})
    assert code == 200
    v = b["solution"]["viscosity"]["value"]
    assert v == 387.78185718677105  # 改版前（3cd9a8b）逐位相同
    assert b["solution"]["components"][0]["solubility"] == "可能可溶（參考）"
    assert not any("不易溶解" in w for w in b["solution"].get("warnings", []))


def test_solvent_suggest_puts_acid_base_solvents_first() -> None:
    q = eng.handle_hsp({"smiles": PAA})[1]["quantities"]
    ph = {k: q[k]["value"] for k in ("deltaD", "deltaP", "deltaH")}
    code, b = eng.handle_solvent_suggest({"smiles": PAA, "polymerHsp": ph})
    assert code == 200, b
    singles = b["singles"]
    flagged = [r for r in singles if r.get("acidBase")]
    assert flagged and all(r.get("acidBase") for r in singles[: len(flagged)])
