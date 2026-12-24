"""任務 P8-41：液態單體的溶液黏度；表面張力梯度。
只檢查程式有沒有照公式算對（D17）；預期值是任務卡的手算數字（容許 0.5 %）；只用公開代表結構與公開數據（D75）。"""

from __future__ import annotations

import math
import os

import pytest

import moleform_engine as eng
from moleform_core import method_catalog as mc
from moleform_core import monomer_literature as ml
from moleform_core import property_methods as pm
from moleform_core import surface_gradient as sg
from moleform_core import viscosity as v

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
DCPA = "C=CC(=O)OC1CC2CC1C1C=CCC21"
PGMEA = "COCC(C)OC(C)=O"
HDDA = "C=CC(=O)OCCCCCCOC(=O)C=C"
TMPTA = "C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C"
PMMA = "*CC(*)(C)C(=O)OC"
HEXYL_ACRYLATE = "C=CC(=O)OCCCCCC"  # 單體文獻表沒有
HEXYL_ACETATE = "CCCCCCOC(C)=O"  # 不含丙烯酸酯，溶劑資料表也沒有


def member(name: str, mass: float, mw: float, eta: float, factor: float) -> dict:
    return {"name": name, "zone": "liquid", "mass": mass, "molarMass": mw, "eta": eta, "factor": factor}


# ---------- 單元測試（任務卡）----------


def test_a_two_liquids() -> None:
    r = v.liquid_mixture([member("DCPA", 40, 204.269, 13.0, 1.3), member("PGMEA", 60, 132.159, 1.1, 1.0)], False)
    assert r["eta"] / r["factor"] == pytest.approx(2.05, rel=5e-3)
    assert r["eta"] * r["factor"] == pytest.approx(2.62, rel=5e-3)
    assert r["eta"] == pytest.approx(2.315, rel=5e-3)


def test_b_three_liquids() -> None:
    r = v.liquid_mixture([member("DCPA", 20, 204.269, 13.0, 1.3), member("HDDA", 20, 226.27, 6.5, 1.3), member("PGMEA", 60, 132.159, 1.1, 1.0)], False)
    assert r["eta"] == pytest.approx(2.051, rel=5e-3)


def test_c_polymer_and_monomer() -> None:
    liq = v.liquid_mixture([member("DCPA", 20, 204.269, 13.0, 1.3), member("PGMEA", 60, 132.159, 1.1, 1.0)], True)
    assert liq["eta"] == pytest.approx(1.705, rel=5e-3)
    inh = v.intrinsic_viscosity(0.0587, 20_000)["value"]
    assert inh == pytest.approx(8.815, rel=5e-3)
    volume = 20 / 1.17 + 20 / 1.07 + 60 / 0.967  # c 與 φ 的溶液體積是全部成分；x 與 φ 只算 PMMA
    res = v.solution_eta(liq["eta"], [(20 / volume, inh, 1.17)])
    assert res["eta"] == pytest.approx(9.95, rel=5e-3)


def test_d_calibrated_formula() -> None:
    assert v.monomer_fit_eta(HDDA) == pytest.approx(13.0, rel=5e-3)
    assert v.monomer_fit_eta(TMPTA) == pytest.approx(44.6, rel=5e-3)
    assert v.monomer_fit_eta(DCPA) == pytest.approx(18.3, rel=5e-3)


def test_e_mixed_surface_tension() -> None:
    parts = lambda w: [(w / 1.07, 35.9), ((100 - w) / 0.967, 27.63)]  # noqa: E731
    assert sg.mix_gamma(parts(40)) == pytest.approx(30.55, rel=5e-3)
    assert sg.mix_gamma(parts(60)) == pytest.approx(32.19, rel=5e-3)
    assert sg.mix_gamma(parts(80)) == pytest.approx(33.97, rel=5e-3)
    assert sg.mix_gamma(parts(100)) == pytest.approx(35.90, rel=5e-3)
    assert sg.mix_gamma(parts(41)) - sg.mix_gamma(parts(40)) == pytest.approx(0.079, rel=5e-3)


def test_f_temperature_gradient() -> None:
    dcpa = sg.gamma_gradient(35.9, {"kind": "tc", "tc": 780.9})
    pgmea = sg.gamma_gradient(27.63, {"kind": "tc", "tc": 594.8})
    assert dcpa == pytest.approx(-0.0909, rel=5e-3) and pgmea == pytest.approx(-0.1138, rel=5e-3)
    phi = (40 / 1.07) / (40 / 1.07 + 60 / 0.967)
    assert phi * dcpa + (1 - phi) * pgmea == pytest.approx(-0.1052, rel=5e-3)
    # 引擎自己的 Tc（Joback 式 4）與任務卡相同
    assert sg.critical_temperature(DCPA) == pytest.approx(780.9, abs=0.1)
    assert sg.critical_temperature(PGMEA) == pytest.approx(594.8, abs=0.1)


# ---------- 單體文獻表 ----------


def test_monomer_table_is_the_attachment_unchanged() -> None:
    a = open(os.path.join(ROOT, "docs", "tasks", "P8-41-附件", "monomer_literature.csv"), "rb").read()
    b = open(os.path.join(ROOT, "src", "data", "monomer_literature.csv"), "rb").read()
    assert a == b
    table = ml.load_monomer_table()
    assert len(table) == 51
    assert all(x.review_status == "pending" for x in table.values())
    assert ml.lookup(DCPA, "viscosity").value == 13.0  # type: ignore[union-attr]
    assert ml.lookup("C=CC(=O)OC1CC2CC1C1CC=CC21", "viscosity").value == 13.0  # type: ignore[union-attr]  # 雙鍵位置異構物是另一個結構
    assert ml.lookup(PMMA, "viscosity") is None and ml.lookup("CCO", "viscosity") is None
    assert ml.lookup("C=CC(=O)O[C@H](C)CCC", "viscosity") is None  # 立體資訊忽略；這個結構本身不在表內


def test_density_sources_include_monomer_table_but_order_unchanged() -> None:
    lit = pm.small_literature(DCPA, "density")
    assert lit is not None and lit[0] == 1.07 and "單體文獻表" in lit[1]
    assert pm.small_literature(HDDA, "density")[0] == 1.01  # type: ignore[index]
    # 溶劑資料表仍排在前面（PGMEA 的密度來自溶劑資料表）
    src = pm.small_literature(PGMEA, "density")
    assert src is not None and "溶劑資料表" in src[1]


def test_is_acrylate() -> None:
    for s in (DCPA, HDDA, TMPTA, "CC(=C)C(=O)OCc1ccccc1", "CC(=C)C(=O)OCCO", "C=C(C)C(=O)OC"):
        assert v.is_acrylate(s), s
    for s in (PGMEA, "CC=CC(=O)OC", "C=Cc1ccccc1", PMMA, "*CC(*)C(=O)OC", "CCO"):
        assert not v.is_acrylate(s), s


# ---------- 單體黏度的取得順序 ----------


def test_monomer_viscosity_order() -> None:
    lit = v.solvent_viscosity({"smiles": DCPA}, 25.0)["atTemperature"]
    assert lit["value"] == 13.0 and lit["status"] == "literature" and lit["method"] == "monomer_table"
    assert mc.method_id("solvent_viscosity", "monomer_table") == lit["methodId"]
    fit = v.solvent_viscosity({"smiles": HEXYL_ACRYLATE}, 25.0)["atTemperature"]
    assert fit["method"] == "monomer_fit" and fit["status"] == "predicted" and fit["factor"] == 2.5
    assert fit["value"] == pytest.approx(v.monomer_fit_eta(HEXYL_ACRYLATE)) and fit["methodId"] == "viscosity.monomer_fit"
    # 使用者填的 Andrade 參數排在單體文獻表之前
    own = v.solvent_viscosity({"smiles": DCPA, "andrade": {"B": 0.001, "energyKjMol": 10}}, 25.0)["atTemperature"]
    assert own["method"] == "andrade"
    # 其他小分子維持 Joback
    assert v.solvent_viscosity({"smiles": HEXYL_ACETATE}, 25.0)["atTemperature"]["method"] == "joback"
    # 溶劑資料表的文獻值照舊
    assert v.solvent_viscosity({"smiles": PGMEA}, 25.0)["atTemperature"]["value"] == 1.1


def test_monomer_fit_other_temperature_is_converted_not_guessed() -> None:
    q = v.solvent_viscosity({"smiles": HEXYL_ACRYLATE}, 40.0)["atTemperature"]
    assert q["value"] is not None and q["value"] < v.monomer_fit_eta(HEXYL_ACRYLATE) and q["method"] == "monomer_fit"


# ---------- 溶液黏度（兩步）----------


def _solution(solids: list[dict], solvents: list[dict]) -> dict:
    return v.compute_viscosity({"temperatureC": 25, "solvents": solvents, "solids": solids})


PG_LIQ = {"smiles": PGMEA, "massG": 60.0, "density": 0.967, "name": "PGMEA"}
DCPA_LIQ = {"smiles": DCPA, "massG": 40.0, "density": 1.07, "name": "DCPA"}
DCPA_SOLID = {"name": "DCPA", "smiles": DCPA, "massG": 40.0, "density": 1.07}


def test_monomer_in_either_zone_gives_the_same_solution_viscosity() -> None:
    a = _solution([DCPA_SOLID], [PG_LIQ])["solution"]
    b = _solution([], [PG_LIQ, DCPA_LIQ])["solution"]
    assert a["status"] == b["status"] == "ok"
    assert a["viscosity"]["value"] == pytest.approx(b["viscosity"]["value"], rel=1e-12)
    assert a["viscosity"]["value"] == pytest.approx(2.315, rel=5e-3)
    assert a["viscosity"]["low"] == pytest.approx(2.05, rel=1e-2) and a["viscosity"]["high"] == pytest.approx(2.62, rel=1e-2)
    assert a["x"] is None and a["phi"] is None and a["hasRemainingSolids"] is False
    names = {p["name"]: p for p in a["liquidParts"]}
    assert names["DCPA"]["moleFraction"] == pytest.approx(0.3014, rel=1e-3) and names["DCPA"]["factor"] == 1.3 and names["DCPA"]["zone"] == "solid"


def test_pure_solvent_excludes_acrylates() -> None:
    both = _solution([], [PG_LIQ, DCPA_LIQ])
    assert [s["acrylate"] for s in both["solvents"]] == [False, True]
    assert "mixture" not in both  # 只有一種溶劑（PGMEA）
    anisole = {"smiles": "COc1ccccc1", "massG": 30.0, "density": 0.995, "name": "苯甲醚"}
    three = _solution([], [PG_LIQ, anisole, DCPA_LIQ])
    mix = three["mixture"]["viscosity"]["value"]
    two = _solution([], [PG_LIQ, anisole])["mixture"]["viscosity"]["value"]
    assert mix == pytest.approx(two)  # DCPA 不計入純溶劑黏度


def test_liquid_only_solvent_has_no_solution_viscosity() -> None:
    out = _solution([], [PG_LIQ])["solution"]
    assert out["status"] == "none" and out["viscosity"]["value"] is None
    assert _solution([{"name": "空", "smiles": "CCO", "massG": 0.0, "density": 0.79}], [PG_LIQ])["solution"]["status"] == "none"


def test_remaining_solids_use_liquid_mixture_as_solvent() -> None:
    pmma = {"name": "PMMA", "smiles": PMMA, "massG": 20.0, "density": 1.17, "molarMass": 20000.0}
    dcpa = {**DCPA_SOLID, "massG": 20.0}
    out = _solution([pmma, dcpa], [PG_LIQ])["solution"]
    assert out["status"] == "ok" and out["hasRemainingSolids"] is True
    assert out["etaLiquid"] == pytest.approx(1.705, rel=5e-3) and out["etaS"] == out["etaLiquid"]
    assert [c["name"] for c in out["components"]] == ["PMMA"]  # DCPA 不再當固體
    assert out["viscosity"]["value"] == pytest.approx(9.95, rel=1e-2)
    # 範圍倍數：有其餘固體時含 ln 2.5 項
    f = out["viscosity"]["factor"]
    assert f > 2.5 and out["viscosity"]["low"] == pytest.approx(out["viscosity"]["value"] / f)


def test_solid_zone_qualifying_rules() -> None:
    # 單體文獻表有黏度（非丙烯酸酯）：用「文獻表有黏度」判斷，這裡借一個丙烯酸酯以外的小分子用 Andrade 參數
    other = {"name": "某小分子液體", "smiles": "CCCCCCOC(C)=O", "massG": 10.0, "density": 0.87}
    out = _solution([other], [PG_LIQ])["solution"]
    assert out["hasRemainingSolids"] is True and out["components"][0]["kind"] == "solid"  # 沒有 Andrade 參數：其餘固體（Einstein）
    with_andrade = {**other, "andrade": {"B": 0.0005, "energyKjMol": 12}}
    out2 = _solution([with_andrade], [PG_LIQ])["solution"]
    assert out2["hasRemainingSolids"] is False and out2["liquidParts"][1]["method"] == "andrade" and out2["liquidParts"][1]["factor"] == 1.0
    # 沒有結構的填料、聚合物仍是其餘固體
    filler = {"name": "填料", "smiles": "", "massG": 5.0, "density": 2.2}
    assert _solution([DCPA_SOLID, filler], [PG_LIQ])["solution"]["hasRemainingSolids"] is True


def test_calibrated_member_widens_the_range() -> None:
    out = _solution([{"name": "HA", "smiles": HEXYL_ACRYLATE, "massG": 40.0, "density": 0.89}], [PG_LIQ])["solution"]
    part = [p for p in out["liquidParts"] if p["name"] == "HA"][0]
    assert part["method"] == "monomer_fit" and part["factor"] == 2.5
    x = part["moleFraction"]
    f = math.exp(math.sqrt((x * math.log(2.5)) ** 2 + math.log(1.1) ** 2))
    assert out["viscosity"]["factor"] == pytest.approx(f)


def test_missing_member_viscosity_is_reported() -> None:
    # Joback 表沒有氮基團：液體成分缺黏度時，溶液黏度缺值並寫明是哪個成分
    amine = {"smiles": "CN(C)c1ccccc1", "massG": 10.0, "density": 0.956, "name": "二甲基苯胺"}
    out = _solution([DCPA_SOLID], [PG_LIQ, amine])["solution"]
    assert out["status"] == "missing" and "液體成分「二甲基苯胺」缺黏度" in out["reason"]


# ---------- 表面張力梯度 ----------


def _gradient(components: list[dict]) -> dict:
    return sg.compute_surface_gradient({"components": components})


G_PG = {"name": "PGMEA", "smiles": PGMEA, "zone": "liquid", "massG": 60.0, "density": 0.967}
G_DCPA = {"name": "DCPA", "smiles": DCPA, "zone": "solid", "massG": 40.0, "density": 1.07}


def test_gradient_end_to_end_either_zone_same_and_thicker_edge() -> None:
    a = _gradient([G_DCPA, G_PG])
    b = _gradient([{**G_DCPA, "zone": "liquid"}, G_PG])
    assert a["status"] == b["status"] == "ok"
    assert a["temperatureGradient"]["value"] == pytest.approx(b["temperatureGradient"]["value"], rel=1e-12)
    assert a["gammaMix"]["value"] == pytest.approx(30.55, abs=1.0)  # 引擎的 γ 與卡片輸入不同時容許差 1 mN/m
    assert a["temperatureGradient"]["value"] == pytest.approx(-0.1052, rel=5e-3)
    assert a["temperatureGradient"]["uncertainty"]["value"] == pytest.approx(0.2 * abs(a["temperatureGradient"]["value"]))
    assert a["concentrationGradient"]["value"] == pytest.approx(0.079, rel=2e-2)
    assert [round(e["nonSolventWtPct"]) for e in a["evaporation"]] == [40, 60, 80, 100]
    assert a["evaporation"][0]["gamma"] == pytest.approx(a["gammaMix"]["value"])
    assert a["verdict"]["direction"] == "thicker" and "邊緣容易變厚" in a["verdict"]["text"]
    assert "界面活性劑" in a["surfactantNote"]
    assert sum(c["volumeFraction"] for c in a["components"]) == pytest.approx(1.0)


def test_gradient_evaporation_only_lists_larger_values() -> None:
    r = _gradient([{**G_DCPA, "massG": 70.0}, {**G_PG, "massG": 30.0}])
    assert [round(e["nonSolventWtPct"]) for e in r["evaporation"]] == [70, 80, 100]


def test_gradient_verdict_thresholds() -> None:
    assert sg._verdict(4.0)["direction"] == "thicker" and sg._verdict(3.99)["direction"] == "none"
    assert sg._verdict(-4.0)["direction"] == "thinner" and sg._verdict(-3.99)["direction"] == "none"
    assert "邊緣容易變薄" in sg._verdict(-5)["text"] and "方向無法判斷" in sg._verdict(0)["text"]


def test_gradient_none_and_missing_cases() -> None:
    assert _gradient([G_PG])["status"] == "none"  # 只有溶劑
    assert _gradient([G_DCPA])["status"] == "none"  # 沒有溶劑
    r = _gradient([G_DCPA, {**G_PG, "density": None}])
    assert r["status"] == "missing" and "「PGMEA」缺密度" in r["reason"]
    r = _gradient([G_DCPA, {**G_PG, "massG": None}])
    assert r["status"] == "missing" and "「PGMEA」缺用量" in r["reason"]
    # 任務 P8-42 F：沒有結構的成分略過、其餘照算，並註明未計入（原本整個梯度缺值）
    r = _gradient([G_DCPA, G_PG, {"name": "填料", "smiles": "", "zone": "solid", "massG": 5.0, "density": 2.2}])
    assert r["status"] == "ok" and r["skipped"] == ["填料"]
    with pytest.raises(ValueError):
        sg.compute_surface_gradient({"components": []})


def test_gradient_temperature_coefficient_rules() -> None:
    assert sg.coefficient_basis("CC(C)O")["kind"] == "oh" and sg.coefficient_basis("CC(C)O")["coefficient"] == -0.083
    assert sg.coefficient_basis(PGMEA)["kind"] == "tc"
    # 含 OH 的液體（異丙醇）的 dγ/dT 取 −0.083；單體文獻表 25 °C 的 γ 不換算
    r = _gradient([{"name": "HEA", "smiles": "C=CC(=O)OCCO", "zone": "solid", "massG": 20.0, "density": 1.011}, G_PG])
    comp = {c["name"]: c for c in r["components"]}
    assert comp["HEA"]["dgdt"] == -0.083
    # 文獻溫度不是 25 °C：PGMEA 28.2 mN/m（20 °C）→ 約 27.63（任務卡單元測試的 γ）
    assert sg.gamma_at_25(28.2, 20.0, sg.coefficient_basis(PGMEA)) == pytest.approx(27.63, rel=1e-3)
    assert sg.gamma_at_25(28.2, 25.0, sg.coefficient_basis(PGMEA)) == 28.2
    oh = sg.coefficient_basis("CC(C)O")
    assert sg.gamma_at_25(20.0, 20.0, oh) == pytest.approx(20.0 - 0.083 * 5)


def test_gradient_polymer_uses_gamma_sv_and_default_coefficient() -> None:
    r = _gradient([{"name": "PMMA", "smiles": PMMA, "zone": "solid", "massG": 20.0, "density": 1.17}, {**G_PG, "massG": 80.0}])
    assert r["status"] == "ok"
    p = [c for c in r["components"] if c["name"] == "PMMA"][0]
    assert p["gammaMethod"] == "gammaSV" and p["gamma"] > 0
    assert p["dgdt"] != 0  # 書 Table 8.7 有 −dγ/dT 就用書值，否則 −0.11


# ---------- 端點 ----------


def test_http_endpoints() -> None:
    status, body = eng.handle_surface_gradient({"components": [G_DCPA, G_PG]})
    assert status == 200 and body["ok"] and body["verdict"]["direction"] == "thicker"
    assert eng.POST_ROUTES["/surface-gradient"] is eng.handle_surface_gradient
    assert eng.handle_surface_gradient({"components": "x"})[0] == 400
    assert eng.handle_surface_gradient([])[0] == 400
    status, body = eng.handle_viscosity({"temperatureC": 25, "solvents": [PG_LIQ], "solids": [DCPA_SOLID]})
    assert status == 200 and body["solution"]["viscosity"]["value"] == pytest.approx(2.315, rel=5e-3)
    bridge = open(os.path.join(ROOT, "desktop", "bridge.cjs"), encoding="utf-8").read()
    assert "'/surface-gradient'" in bridge


def test_catalog_has_the_new_methods() -> None:
    ids = mc.method_ids()
    assert {"viscosity.monomer_fit", "surface.gradient_temperature", "surface.gradient_concentration"} <= ids
    assert mc.method_id("solvent_viscosity", "monomer_fit") == "viscosity.monomer_fit"
