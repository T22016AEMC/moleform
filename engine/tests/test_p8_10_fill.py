"""任務 P8-10：補缺值與預估誤差。測試檢查程式有沒有照公式與規則算（D17），不檢查化學數值是否正確。"""

from __future__ import annotations

import math
import warnings

import pytest

import moleform_engine as eng
from moleform_core import descriptor_models_p8_10 as nm
from moleform_core import descriptors as ds
from moleform_core import fill_p8_10 as fill
from moleform_core import hsp
from moleform_core import interfacial as itf
from moleform_core import method_resolve as mr
from moleform_core import mixing
from moleform_core import property_methods as pm
from moleform_core import td as _td
from moleform_core import tm as _tm
from moleform_core import viscosity as visc
from moleform_core.tg_mixing import fox_mix, fox_uncertainty

R = eng.POST_ROUTES
PTFE = "*C(F)(F)C(*)(F)F"
PVDF = "*CC(*)(F)F"
PHFIPMA = "*CC(*)(C)C(=O)OC(C(F)(F)F)C(F)(F)F"
PAA = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
NOVOLAC = "*Cc1cc(*)ccc1O"
COP = {"smiles": "*C1c2cccc3cccc(c23)C1*", "units": [{"smiles": "*C1c2cccc3cccc(c23)C1*", "fraction": 30}, {"smiles": "*CC(*)(C)C(=O)OC", "fraction": 70}], "fractionBasis": "mol"}


# ---------------------------------------------------------------- 第 2 點：含氟 HSP


def test_hansen_a2_literature_for_ptfe_pvdf():
    for smi, row_id, vals in ((PTFE, "HA2-154", (16.2, 1.8, 3.4)), (PVDF, "HA2-115", (17.0, 12.1, 10.2))):
        r = mr.resolve_hsp(smi, {"smiles": smi})
        assert r["method"] == "tableA.2" and r["tableRow"] == row_id
        q = r["quantities"]
        assert (q["deltaD"]["value"], q["deltaP"]["value"], q["deltaH"]["value"]) == vals
        assert q["delta"]["value"] == pytest.approx(math.sqrt(sum(v * v for v in vals)))
        assert "Table A.2" in q["deltaD"]["source"]


def test_table78_still_first():
    r = mr.resolve_hsp("*CC(*)c1ccccc1", {"smiles": "*CC(*)c1ccccc1"})
    assert r["method"] == "table7.8"


def test_hansen_a2_r0_is_radius():
    row = hsp.literature_polymer_row_for(PVDF)
    assert row is not None and row.r0 == pytest.approx(4.10)


def test_phfipma_sp2008_all_components():
    r = mr.resolve_hsp(PHFIPMA, {"smiles": PHFIPMA})
    assert r["method"] == "sp2008" and all(r["quantities"][k]["value"] is not None for k in mr.HSP_KEYS)


def test_fluoro_not_in_tables_only_delta_d():
    smi = "*CC(*)C(F)(F)C(F)(F)F"  # 含 CF2 的公開結構，不在 Table 7.8／A.2
    r = mr.resolve_hsp(smi, {"smiles": smi})
    q = r["quantities"]
    assert r["status"] == "partial" and q["deltaD"]["value"] is not None
    assert q["deltaP"]["value"] is None and q["deltaH"]["value"] is None and q["delta"]["value"] is None
    assert "CF2" in r["reasons"]["deltaP"] and "Fp、Eh" in r["reasons"]["deltaP"]


# ---------------------------------------------------------------- 可結晶判斷


@pytest.mark.parametrize(
    "spec,verdict,page",
    [
        ({"smiles": "*CC*"}, "yes", "書頁 27"),
        ({"smiles": "*OCCOC(=O)c1ccc(cc1)C(*)=O"}, "yes", "書頁 27"),
        ({"smiles": "*CC(*)c1ccccc1"}, "unknown", "書頁 27"),
        ({"smiles": "*CC(*)(C)C(=O)OC"}, "unknown", "書頁 27"),
        (COP, "unknown", "書頁 170"),
    ],
)
def test_crystallizable_rules(spec, verdict, page):
    r = fill.crystallizable(spec)
    assert r["verdict"] == verdict and page in r["page"]


def test_crystallizable_tg_tm_rule_and_override():
    assert fill.crystallizable({"smiles": "*CC*"}, None, 400.0, 450.0)["verdict"] == "no"  # Tg/Tm ＝ 0.89 ＞ 0.79
    assert fill.crystallizable({"smiles": "*CC(*)c1ccccc1"}, True)["verdict"] == "yes"
    assert fill.crystallizable({"smiles": "*CC*"}, False)["verdict"] == "no"


def test_tm_endpoint_not_applicable_for_atactic_and_book_value_kept():
    code, body = R["/tm"]({"smiles": "*CC(*)c1ccccc1"})
    assert code == 200 and body["notApplicable"] and body["message"].startswith("不適用")
    code, body = R["/tm"]({"smiles": "*CC(*)c1ccccc1", "crystallizable": True})
    assert body["quantity"]["value"] == pytest.approx(_tm.compute_tm("*CC(*)c1ccccc1")["tmK"])  # 書算得出的值不變
    assert body["quantity"]["uncertainty"]["value"] == pytest.approx(pm.uncertainty("book", "tm", "book")["value"])


# ---------------------------------------------------------------- Tm、Td 新方法與共聚物加成


def test_td_new_method_follows_formula(monkeypatch):
    """任務 P8-15：Td 新方法含最弱鍵斷鍵能（td_bde）；xtb 算不出斷鍵能時退回 P8-10 的原式（td）。"""
    assert _td.compute_td(NOVOLAC)["status"] == "missing"
    f = nm.features(pm.descriptors_for(NOVOLAC), NOVOLAC)
    # ① 含斷鍵能（需要 xtb；沒有 xtb 的環境走下面的退路）
    from moleform_core import xtb_bde

    b = xtb_bde.compute_unit_bde_min(NOVOLAC)
    if b["status"] == "ok":
        q = fill.resolve_temperature("td", {"smiles": NOVOLAC})
        c = nm.calibration()["td_bde"]
        expected = sum(c[name] * (b["bdeMin"] if name == "bde" else 1.0 if name == "b0" else f[name]) for name, _ in nm.TERMS["td_bde"])
        assert q["method"] == "newMethod" and q["value"] == pytest.approx(expected)
        assert q["uncertainty"]["value"] == pytest.approx(pm.uncertainty("polymer", "td", "p8_15")["value"])
        assert "BDE_min" in q["note"] and q["bde"]["bdeMin"] == pytest.approx(b["bdeMin"])
    # ② 斷鍵能算不出 → 原式（P8-10）與它的 ±
    monkeypatch.setattr(xtb_bde, "compute_unit_bde_min", lambda smiles, timeout=None: {"status": "missing", "reason": "測試：沒有 xtb"})
    q = fill.resolve_temperature("td", {"smiles": NOVOLAC})
    c = nm.calibration()["td"]
    expected = c["b0"] + c["arom"] * f["arom"] + c["ringH"] * f["ringH"] + c["rotH"] * f["rotH"] + c["heteroH"] * f["heteroH"]
    assert q["method"] == "newMethod" and q["value"] == pytest.approx(expected)
    assert q["uncertainty"]["value"] == pytest.approx(pm.uncertainty("polymer", "td", "p8_10")["value"])
    assert "斷鍵能算不出" in q["note"]


def test_td_bde_adoption_rule_and_book_values_unchanged():
    """採用規則（engine/scripts/p8_15_td_bde_check.py 事先定好）：新式檢驗組誤差 < 原式的；書算得出的 Td 不變。"""
    new, old = pm.uncertainty("polymer", "td", "p8_15")["value"], pm.uncertainty("polymer", "td", "p8_10")["value"]
    assert new < old and fill.TD_BDE_ADOPTED is True
    q = fill.resolve_temperature("td", {"smiles": "*CC(*)c1ccccc1"})  # 聚苯乙烯：書的 Yd 算得出
    assert q["method"] == "book" and q["value"] == pytest.approx(633.7, abs=0.1)


def test_copolymer_td_is_y_additive():
    q = fill.resolve_temperature("td", COP)
    parts = pm.unit_parts(COP)
    units = [fill._unit_temperature("td", s) for s, _x in parts]
    num = sum(x * u["value"] * u["M"] for (_s, x), u in zip(parts, units))
    den = sum(x * u["M"] for (_s, x), u in zip(parts, units))
    assert q["value"] == pytest.approx(num / den)


# ---------------------------------------------------------------- 模數、KΘ


def test_moduli_book_unchanged_and_new_method_not_used_for_paa():
    code, body = R["/modulus"]({"smiles": "*CC(*)c1ccccc1"})
    base = __import__("moleform_core.modulus", fromlist=["x"])
    dens = pm.new_quantity(pm.predict_unit("*CC(*)c1ccccc1"), "density")["value"]
    raw = base.compute_modulus("*CC(*)c1ccccc1", dens, None)
    assert body["moduli"]["bulk"]["value"] == pytest.approx(raw["bulkModulus"]["value"])
    assert body["moduli"]["bulk"]["uncertainty"]["value"] == pytest.approx(pm.uncertainty("book", "bulk_modulus", "book")["value"])
    # 任務 P8-11：P8-10 的模數新方法不採用——書算不出就維持缺值（程式保留，allow_new = True 才會用）
    code, body = R["/modulus"]({"smiles": PAA})
    assert body["moduli"]["bulk"]["value"] is None and body["moduli"]["shear"]["value"] is None
    assert body["moduli"]["poisson"]["value"] is None and body["moduli"]["young"]["value"] is None
    res = fill.resolve_moduli({"smiles": PAA}, allow_new=True)
    k, g = res["bulk_modulus"]["value"], res["shear_modulus"]["value"]
    assert res["bulk_modulus"]["method"] == "newMethod"
    nu, e = nm.poisson_young(k, g)
    assert res["poisson_ratio"]["value"] == pytest.approx(nu) and res["young_modulus"]["value"] == pytest.approx(e)


def test_poisson_young_relations():
    nu, e = nm.poisson_young(5.0, 1.2)
    assert nu == pytest.approx((15 - 2.4) / (2 * 16.2)) and e == pytest.approx(9 * 5 * 1.2 / 16.2)
    dnu, de = nm.poisson_young_errors(5.0, 1.2, 0.5, 0.0)
    h = 1e-6
    assert dnu == pytest.approx(abs((nm.poisson_young(5.0 + h, 1.2)[0] - nu) / h * 0.5), rel=1e-4)


def test_ktheta_book_unchanged_and_new_formula():
    b = visc.compute_theta("*CC(*)c1ccccc1", 1e5)
    out = visc.compute_viscosity({"polymer": {"smiles": "*CC(*)c1ccccc1", "molarMass": 1e5}})["polymer"]["theta"]
    assert out["quantities"]["kTheta"]["value"] == pytest.approx(b["quantities"]["kTheta"]["value"])
    assert out["quantities"]["kTheta"]["uncertainty"]["n"] == pm.uncertainty("book", "ktheta", "book")["n"]
    q = fill.resolve_ktheta({"smiles": PAA}, 1e4)
    f = nm.features(pm.descriptors_for(PAA), PAA)
    c = nm.calibration()["ktheta"]
    j = sum(c[n] * f[n] for n, _ in nm.TERMS["ktheta"])
    assert q["kTheta"]["value"] == pytest.approx(((j + 4.2 * f["Z"]) / f["M"]) ** 2)
    assert q["etaTheta"]["value"] == pytest.approx(q["kTheta"]["value"] * 100.0)


def test_structure_counts_z_rule():
    assert nm.structure_counts("*CC*")["Z"] == 2
    assert nm.structure_counts("*c1ccc(*)cc1")["Z"] == 4  # 對位苯環 4（書 9.3.3 節）
    assert nm.structure_counts("*c1cccc(*)c1")["Z"] == 3


# ---------------------------------------------------------------- 熱膨脹（第 7 點）、凡德瓦體積


def test_cte_fallback_uses_eq_4_27_with_3d_vw():
    code, body = R["/cte"]({"smiles": PAA})
    q = body["quantities"]
    # 任務 P8-11：Tg 以上（橡膠態）用式 4.17、4.24 與 3D 凡德瓦體積，書缺 VW 基團時也有值（α ＝ 1.00e-3/1.60，與 VW 無關）
    assert q["rubberyAlpha"]["value"] == pytest.approx(1.0e-3 / 1.6) and q["glassyFromTgAlpha"]["value"] is not None
    tg = mr.resolve_tg({"smiles": PAA})["value"]
    vw3 = float(pm.descriptors_for(PAA)["descriptors"]["vdwVolume3d"]["value"]) * 0.602214076
    assert q["glassyFromTgAlpha"]["value"] == pytest.approx(0.45e-3 * vw3 / ((1.43 + 0.55e-3 * tg) * vw3))
    assert "3D" in q["glassyFromTgAlpha"]["source"]


def test_cte_book_value_unchanged_with_relative_uncertainty():
    code, body = R["/cte"]({"smiles": "*CC(*)c1ccccc1"})
    q = body["quantities"]["rubberyAlpha"]
    assert q["value"] == pytest.approx(1.0e-3 / 1.6)  # 式 4.17／4.24：E_l ÷ V_r ＝ 1.00×10⁻³·VW ÷ 1.60·VW
    pct = pm.uncertainty("book", "cte_rubbery", "book")["value"]
    assert q["uncertainty"]["value"] == pytest.approx(q["value"] * pct / 100)


def test_vdw_3d_is_reproducible_and_reported(pytestconfig):
    """第 10 點：固定亂數種子（ETKDGv3 randomSeed），同一台電腦重複計算完全相同；數值以警告印出，供比對 Windows 與 CI（Linux）。"""
    smiles = ["*CC(*)c1ccccc1", PAA, "CN1CCCC1=O"]
    first = [ds.compute_descriptors(s, use_xtb=False, use_cache=False)["descriptors"]["vdwVolume3d"]["value"] for s in smiles]
    second = [ds.compute_descriptors(s, use_xtb=False, use_cache=False)["descriptors"]["vdwVolume3d"]["value"] for s in smiles]
    assert first == second
    pytestconfig._p8_10_vdw = list(zip(smiles, first))  # conftest 的終端摘要印出（CI 上另印 notice 註記）
    warnings.warn("P8-10 3D 凡德瓦體積（Å³）：" + "；".join(f"{s}={v!r}" for s, v in zip(smiles, first)), UserWarning, stacklevel=1)


# ---------------------------------------------------------------- 溶劑文獻值、界面


def test_joback_rows_prefer_solvent_literature():
    code, body = R["/joback"]({"smiles": "CN1CCCC1=O"})
    assert body["quantities"]["tf"]["status"] == "literature" and body["quantities"]["tf"]["value"] == pytest.approx(-25 + 273.15)
    assert body["quantities"]["tb"]["status"] == "literature"


def test_wetting_with_solvent_components_and_new_polymer():
    r = itf.compute_wetting({"smiles": PAA}, {"smiles": "CS(C)=O"})
    q = r["quantities"]
    sd, sp = r["solid"]["gammaD"]["value"], r["solid"]["gammaP"]["value"]
    assert q["gamma12"]["value"] == pytest.approx(itf.interfacial_tension(sd, sp, 36.0, 8.0))
    assert q["gammaLV"]["value"] == pytest.approx(43.54)  # 任務 P8-12：DMSO 有總表面張力（Jasper 1972，20 °C）；與 γd ＋ γp ＝ 44（Accu Dyne）差 1 %
    assert q["gammaSV"]["uncertainty"]["value"] > 0 and q["gamma12"]["uncertainty"]["value"] >= 0


def test_wetting_liquid_without_components_uses_girifalco_good():
    # 任務 P8-11：液體沒有 γd、γp 時改用 Girifalco–Good（式 8.7、8.8、8.10），不再 missing
    r = itf.compute_wetting({"smiles": PAA}, {"smiles": "CN1CCCC1=O"})
    assert r["status"] == "ok" and r["method"] == "girifalcoGood"


# ---------------------------------------------------------------- 誤差傳遞


def test_fox_uncertainty_formula():
    comps = [{"name": "a", "status": "ok", "solidFraction": 0.6, "tgK": 400.0, "tgUncertainty": {"value": 20.0}},
             {"name": "b", "status": "ok", "solidFraction": 0.4, "tgK": 350.0, "tgUncertainty": {"value": 30.0}}]
    tg = fox_mix([{"w": 0.6, "tgK": 400.0}, {"w": 0.4, "tgK": 350.0}])
    u = fox_uncertainty(comps, tg)["uncertainty"]["value"]
    assert u == pytest.approx(tg * tg * math.hypot(0.6 * 20 / 400**2, 0.4 * 30 / 350**2))
    comps[1].pop("tgUncertainty")
    assert "uncertaintyReason" in fox_uncertainty(comps, tg)


def test_mixture_density_propagation():
    r = mixing.compute_mixture_density([{"name": "a", "w": 0.5, "density": 1.0}, {"name": "b", "w": 0.5, "smiles": "*CC(*)c1ccccc1"}])
    rows = r["components"]
    assert rows[0]["densityUncertainty"] == 0.0
    expected = r["density"] ** 2 * math.hypot(0.0, 0.5 * rows[1]["densityUncertainty"] / rows[1]["density"] ** 2)
    assert r["uncertainty"]["value"] == pytest.approx(expected)


# ---------------------------------------------------------------- 溶解性判斷只看 RED（P8-10 補充）


def test_solubility_judgement_red_only_for_public_copolymer():
    """苊烯–MMA 共聚物＋環己酮（公開代表配方③）：原本 RED 與 χ 的結論相反；改為只看 RED。"""
    code, body = eng.handle_solubility({**COP, "solvents": [{"solventId": "cyclohexanone", "amount": 75}]})
    assert code == 200
    red, chi = body["red"]["value"], body["chi"]["value"]
    assert red is not None and chi is not None
    assert (red < 1) != (chi <= 0.5)  # 兩者結論相反的組合
    j = body["judgement"]
    expected = ("可溶" if red < 1 else "不易溶解") + ("（R0 為預設值）" if body.get("r0Default") else "")
    assert j["overall"] == expected
    assert "無法判斷" not in j["overall"] and "不一致" not in j["overall"]
    chi_part = next(p for p in j["parts"] if p["basis"] == "χ")
    assert "參考" in chi_part["text"] and "不參與判斷" in chi_part["text"]


def test_solubility_judgement_names_what_is_missing():
    smi = "*CC(*)C(F)(F)C(F)(F)F"  # δP、δH 算不出的含氟結構
    code, body = eng.handle_solubility({"smiles": smi, "solvents": [{"solventId": "toluene", "amount": 1}]})
    assert code == 200 and body["red"]["value"] is None
    assert body["judgement"]["overall"] == "缺聚合物的 δP、δH"
    assert all("無法判斷" not in p["text"] for p in body["judgement"]["parts"])


def test_judge_thresholds():
    assert hsp.judge(0.99, None, None, None)["overall"] == "可溶"
    assert hsp.judge(1.0, None, None, None)["overall"] == "不易溶解"
    assert hsp.judge(1.5, 0.1, None, None, True)["overall"] == "不易溶解（R0 為預設值）"
