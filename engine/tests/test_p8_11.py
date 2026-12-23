"""任務 P8-11：界面類物性補齊（Girifalco–Good）、橡膠態熱膨脹、可結晶兩條規則、介電 ± 分段、溶劑表面張力核對。
測試檢查程式有沒有照公式與規則算（D17），不檢查化學數值是否正確。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import fill_p8_10 as fill
from moleform_core import interfacial as itf
from moleform_core import property_methods as pm
from moleform_core import solvents as sv

R = eng.POST_ROUTES
PMMA = "*CC(*)(C)C(=O)OC"
PAA = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
NOVOLAC = "*Cc1cc(*)ccc1O"


# ---------------------------------------------------------------- 第 1 點：Girifalco–Good


def test_phi_eq_8_8_and_book_example_8_1():
    # 書 Example 8.1（書頁 236）：VS = 86.5、VL = 80.5 → Φ ≈ 1.00；γS = 42.5、γLV = 50.8 → cosθ = 0.83
    phi = itf.girifalco_phi(86.5, 80.5)
    assert phi == pytest.approx(4 * (86.5 * 80.5) ** (1 / 3) / (86.5 ** (1 / 3) + 80.5 ** (1 / 3)) ** 2)
    assert round(phi, 2) == 1.00
    assert round(itf.gg_cos_theta(42.5, 50.8, phi), 2) == 0.83
    assert itf.girifalco_phi(50.0, 50.0) == pytest.approx(1.0)


def test_eq_8_7_hand_calculation():
    # γSL = γS + γLV − 2Φ(γS·γLV)^½：Φ = 1、γS = 40、γLV = 25 → 40 + 25 − 2·√1000
    assert itf.gg_interfacial_tension(40.0, 25.0, 1.0) == pytest.approx(65.0 - 2 * math.sqrt(1000.0))
    # Young 與 8.10 一致：γLV·cosθ = γS − γSL
    phi = 0.97
    g_sl = itf.gg_interfacial_tension(40.0, 25.0, phi)
    assert 25.0 * itf.gg_cos_theta(40.0, 25.0, phi) == pytest.approx(40.0 - g_sl)


def test_wetting_uses_owens_wendt_when_both_have_components():
    r = itf.compute_wetting({"smiles": PMMA}, {"smiles": "O"})  # 水在書 Table 8.6
    assert r["method"] == "owensWendt"


def test_wetting_girifalco_good_for_mek_on_pmma():
    r = itf.compute_wetting({"smiles": PMMA}, {"solventId": "mek"})
    assert r["status"] == "ok" and r["method"] == "girifalcoGood"
    q = r["quantities"]
    # γS：書 Table 8.2 的實測值（41.1，不是 Parachor）；γLV：溶劑資料表 23.97；VS：書 Vm；VL：M/ρ
    assert q["gammaSV"]["value"] == pytest.approx(41.1) and q["gammaSV"]["status"] == "literature"
    assert q["gammaLV"]["value"] == pytest.approx(23.97)
    phi = r["ggPhi"]
    assert q["gamma12"]["value"] == pytest.approx(itf.gg_interfacial_tension(41.1, 23.97, phi))
    assert q["cosTheta"]["value"] == pytest.approx(itf.gg_cos_theta(41.1, 23.97, phi))
    assert q["adhesionTension"]["value"] == pytest.approx(41.1 - q["gamma12"]["value"])
    assert q["spreadingCoefficient"]["value"] == pytest.approx(23.97 + q["gamma12"]["value"] - 41.1)
    text = "".join(r["notes"])
    assert "式 8.7" in text and "忽略平衡展布壓" in text and "氫鍵" in text  # 說明欄寫明用哪組式子與書的警語
    for k in ("gamma12", "theta", "adhesionTension", "spreadingCoefficient"):
        assert q[k]["uncertainty"]["value"] > 0 and "Owens–Wendt 的平均差異" in q[k]["uncertainty"]["basis"]


def test_girifalco_good_gamma_s_falls_back_to_parachor():
    r = itf.compute_wetting({"smiles": PAA}, {"solventId": "mek"})
    assert r["status"] == "ok" and r["gammaSMethod"] == "parachor"
    assert "Parachor" in r["quantities"]["gammaSV"]["source"] and r["quantities"]["gammaSV"]["uncertainty"]["value"] > 0


def test_girifalco_good_copolymer_and_new_polymer_all_formulations():
    cop = {"smiles": "*C1c2cccc3cccc(c23)C1*", "units": [{"smiles": "*C1c2cccc3cccc(c23)C1*", "fraction": 30}, {"smiles": PMMA, "fraction": 70}], "fractionBasis": "mol"}
    for solid, liquid in ((cop, "cyclohexanone"), ({"smiles": PAA}, "nmp"), ({"smiles": NOVOLAC}, "mek")):
        r = itf.compute_wetting(solid, {"solventId": liquid})
        assert r["status"] == "ok", (liquid, r["reasons"])
        assert all(r["quantities"][k]["value"] is not None for k in ("gamma12", "adhesionTension", "spreadingCoefficient"))
        assert r["quantities"]["cosTheta"]["value"] is not None


def test_girifalco_good_uncertainty_rows():
    u = itf.gg_uncertainty()
    assert set(u) == {"gamma12", "theta", "adhesionTension", "spreadingCoefficient"}
    assert all(v["n"] > 100 for v in u.values())  # Table 8.6 液體 × Table 8.7 聚合物


def test_endpoint_reports_method_and_missing_reason_when_inputs_lacking():
    code, body = R["/wetting"]({"solid": {"smiles": "*[Si](*)(C)O"}, "liquid": {"solventId": "mek"}})  # Table 8.7 有 γd、γp，但 Parachor 沒有 Si
    assert code == 200 and body["method"] in ("girifalcoGood", "owensWendt")
    code, body = R["/wetting"]({"solid": {"smiles": PMMA}, "liquid": {"solventId": "mek"}})
    assert body["method"] == "girifalcoGood" and body["status"] == "ok"


# ---------------------------------------------------------------- 第 4 點：橡膠態熱膨脹


def test_rubbery_cte_for_polymers_missing_book_vw():
    code, body = R["/cte"]({"smiles": "*O[Si](*)(C)C"})  # 任務 P8-38：聚醯胺酸換切點後書的 VW 算得出，改用任何切法都缺 VW 的 PDMS
    q = body["quantities"]
    assert q["rubberyAlpha"]["value"] == pytest.approx(1.0e-3 / 1.6)  # 式 4.17 ÷ 式 4.24（式 4.29：0.625×10⁻³）
    assert q["rubberyBeta"]["value"] == pytest.approx(q["rubberyAlpha"]["value"] / 3)
    assert "式 4.17" in q["rubberyAlpha"]["source"] and q["rubberyAlpha"]["uncertainty"]["value"] > 0
    assert q["glassyAlpha"]["value"] is None  # 玻璃態 4.18 仍缺；Tg 以下走式 4.27


# ---------------------------------------------------------------- 第 5 點：可結晶兩條新規則


def test_crystallizable_decomposes_before_melting():
    r = fill.crystallizable({"smiles": "*CC*"}, None, 200.0, 600.0, 580.0)
    assert r["verdict"] == "no" and r["rule"] == "decomposes-before-melting" and "預估在熔融前分解，不顯示 Tm" in r["reason"]
    assert fill.crystallizable({"smiles": "*CC*"}, None, 200.0, 600.0, 600.0)["verdict"] == "no"  # Tm ≥ Td，含相等
    assert fill.crystallizable({"smiles": "*CC*"}, None, 200.0, 600.0, 700.0)["verdict"] == "yes"


def test_crystallizable_network_resin_and_user_override():
    r = fill.crystallizable({"smiles": "*CC*"}, None, 200.0, 400.0, 700.0, network_resin=True)
    assert r["verdict"] == "no" and r["rule"] == "network-resin" and "熱固性預聚物，視為非晶" in r["reason"]
    # 結構條件判斷不出的（無規立構）遇到網路形成樹脂也判為不能結晶
    assert fill.crystallizable({"smiles": "*CC(*)c1ccccc1"}, None, None, None, None, True)["verdict"] == "no"
    # 使用者的選擇優先
    assert fill.crystallizable({"smiles": "*CC*"}, True, None, None, None, True)["verdict"] == "yes"
    assert fill.crystallizable({"smiles": "*CC*"}, False)["verdict"] == "no"


def test_tm_endpoint_network_resin_hides_tm():
    code, body = R["/tm"]({"smiles": NOVOLAC, "networkResin": True})
    assert code == 200 and body["notApplicable"] and "熱固性預聚物，視為非晶" in body["message"]
    code, body = R["/tm"]({"smiles": NOVOLAC, "networkResin": True, "crystallizable": True})
    assert body["quantity"]["value"] is not None  # 使用者選「是」照使用者的選擇
    assert R["/tm"]({"smiles": NOVOLAC, "networkResin": "x"})[0] == 400


# ---------------------------------------------------------------- 第 7 點：介電 ± 分段


def test_small_dielectric_uncertainty_by_estimate_segment():
    lo = pm.small_dielectric_uncertainty(3.0, "rdkit")
    mid = pm.small_dielectric_uncertainty(6.0, "rdkit")
    hi = pm.small_dielectric_uncertainty(30.0, "rdkit")
    assert (lo["segment"], mid["segment"], hi["segment"]) == ("<4", "4-10", ">=10")
    assert lo["value"] < mid["value"]  # 低值段的誤差遠小於中高值段
    # 某一段少於 5 筆就併入相鄰段（≥ 10 段沒有檢驗筆數，併入 4–10）
    assert hi["value"] == pytest.approx(mid["value"]) and hi["n"] == mid["n"]
    assert pm.small_dielectric_uncertainty(4.0, "rdkit")["segment"] == "4-10"  # 4 ≤ 估算值


def test_predict_unit_small_molecule_uses_segment():
    p = pm.predict_unit("CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1")  # 公開代表結構 DGEBA
    est = p["values"]["dielectric_constant"]
    assert p["uncertainty"]["dielectric_constant"]["segment"] == ("<4" if est < 4 else "4-10" if est < 10 else ">=10")


# ---------------------------------------------------------------- 第 11 點：溶劑表面張力核對


def test_butyl_acetate_surface_tension_replaced_by_jasper():
    v = sv.get_solvent("butyl_acetate").pick("surface_tension")
    assert v.value == pytest.approx(27.55 - 0.1068 * 25, abs=0.005)  # Jasper 1972 Table 9：γ = a − b·t
    assert "Jasper" in v.source and "14.5" in v.notes


def test_every_solvent_surface_tension_row_has_second_source_note():
    for sid, s in sv.load_solvents().items():
        for v in s.values.get("surface_tension", []):
            assert "P8-11" in v.notes or "P8-12" in v.notes, sid
