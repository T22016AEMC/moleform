"""任務 P8-42：未固化 Tg 偏高的修正。
只檢查程式有沒有照任務卡的公式與係數算對（D17）；預期值是任務卡的數字；只用公開代表結構與公開數據（D75）。
Mn 由 Mw 估算的部分在前端（tests/polymer/novolacMn.test.ts）；這裡的請求直接帶前端補好的 Mn 與 pdiEstimated 旗標。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import component_tg as ctg
from moleform_core import method_catalog as mc
from moleform_core import property_methods as pm
from moleform_core import surface_gradient as sg
from moleform_core import uncured_tg as ut
from moleform_core import viscosity as v

K = 273.15
PHENOL_NOVOLAC = "[*:1]Cc1cc([*:2])ccc1O"
PHENOL_NOVOLAC_OTHER_WRITING = "[*:1]c1ccc(O)c(C[*:2])c1"
ORTHO_CRESOL_NOVOLAC = "[*:1]Cc1cc([*:2])cc(C)c1O"
ECN_UNIT = "[*:1]Cc1cc([*:2])cc(C)c1OCC1CO1"
TGDDM = "C(N(CC1CO1)c1ccc(cc1)Cc1ccc(cc1)N(CC1CO1)CC1CO1)C1CO1"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
RESORCINOL_NOVOLAC = "[*:1]Cc1cc([*:2])c(O)cc1O"  # 酚醛條件成立、tg_flory_k.csv 沒有這個類別
PS = "[*:1]CC([*:2])c1ccccc1"
PGMEA = "COCC(C)OC(C)=O"
MN_FIT_A, MN_FIT_B = 10.46, 0.581


def _mn(mw: float) -> float:
    return min(MN_FIT_A * mw**MN_FIT_B, mw)


def _poly(id_: str, smiles: str, mw: float = 5000.0, pdi: float | None = None, estimated: bool = False, **extra: object) -> dict:
    p: dict = {"mwInput": mw}
    if pdi is not None:
        p["pdiInput"] = pdi
    if estimated:
        p["pdiEstimated"] = True
    return {"id": id_, "name": id_, "category": "Resin", "canonicalSmiles": smiles, "polymer": p, "tgChoice": "simple", **extra}


def _small(id_: str, smiles: str, name: str | None = None, category: str = "Resin") -> dict:
    return {"id": id_, "name": name or id_, "category": category, "canonicalSmiles": smiles}


def _tg(components: list[dict], wt: dict[str, float], mn: dict[str, float | None]) -> dict:
    code, body = eng.handle_tg_mixing({"components": components, "wtPct": wt, "mn": mn})
    assert code == 200, body
    return body


def _novolac_a(id_: str = "a") -> tuple[dict, float]:
    mn = _mn(5000.0)
    return _poly(id_, PHENOL_NOVOLAC, 5000.0, 5000.0 / mn, True), mn


# ---------- 預期值（任務卡第三節）----------


def test_a_phenol_novolac_mw5000_estimated_mn() -> None:
    comp, mn = _novolac_a()
    assert mn == pytest.approx(1475, abs=1)  # 甲：Mn 約 1475
    assert 5000.0 / mn == pytest.approx(3.39, abs=0.01)  # PDI 約 3.39
    r = _tg([comp], {"a": 100}, {"a": mn})["components"][0]
    assert r["status"] == "ok" and r["tgK"] - K == pytest.approx(90.7, abs=1.0)  # 舊值 112.1
    assert "Mn 由 Mw 估算" in r["flags"]


def test_b_same_with_pdi_2_is_unchanged() -> None:
    r = _tg([_poly("a", PHENOL_NOVOLAC, 5000.0, 2.0)], {"a": 100}, {"a": 2500.0})["components"][0]
    assert r["tgK"] - K == pytest.approx(112.1, abs=0.1)  # 乙：使用者填 PDI 2，與舊值相同
    assert "Mn 由 Mw 估算" not in r["flags"]


def test_c_ortho_cresol_novolac_mw7000() -> None:
    mn = _mn(7000.0)
    r = _tg([_poly("a", ORTHO_CRESOL_NOVOLAC, 7000.0, 7000.0 / mn, True)], {"a": 100}, {"a": mn})["components"][0]
    assert r["tgK"] - K == pytest.approx(98.5, abs=1.0)  # 丙


def test_e_tgddm_epoxy_series() -> None:
    r = _tg([_small("t", TGDDM)], {"t": 100}, {"t": None})["components"][0]
    assert r["status"] == "ok" and r["tgSource"] == "epoxySeries" and r["tgSourceLabel"] == "環氧系列估算"
    assert r["tgK"] - K == pytest.approx(3.5, abs=1.0)  # 戊
    assert r["tgUncertainty"]["value"] == 20.0
    assert r["kind"] == "oligomer"


def test_f_ecn_repeat_unit_mn853() -> None:
    r = _tg([_poly("e", ECN_UNIT, 2767.0)], {"e": 100}, {"e": 853.0})["components"][0]
    assert r["status"] == "ok" and r["tgSource"] == "epoxySeries"
    assert r["tgK"] - K == pytest.approx(51.3, abs=1.0)  # 己（實測 45.5）
    assert r["tgUncertainty"]["value"] == 20.0


def test_f_ecn_without_mn_keeps_the_old_behaviour() -> None:
    r = _tg([_poly("e", ECN_UNIT, 2767.0)], {"e": 100}, {"e": None})["components"][0]
    assert r.get("tgSource") != "epoxySeries"  # 沒有 Mn 維持現狀


def test_g_dgeba_literature_unchanged() -> None:
    r = _tg([_small("d", DGEBA)], {"d": 100}, {"d": None})["components"][0]
    assert r["tgK"] - K == pytest.approx(-17.05, abs=0.01)  # 庚
    assert r["tgSource"] == "literature"


def test_h_mix_novolac_and_tgddm() -> None:
    comp, mn = _novolac_a()
    out = _tg([comp, _small("t", TGDDM)], {"a": 60, "t": 40}, {"a": mn, "t": None})
    assert out["status"] == "complete"
    assert out["tgC"] == pytest.approx(50.0, abs=1.0)  # 辛（舊值 112）
    assert out["belowOnly"] is False


def test_i_mix_novolac_and_dgeba() -> None:
    comp, mn = _novolac_a()
    out = _tg([comp, _small("d", DGEBA)], {"a": 60, "d": 40}, {"a": mn, "d": None})
    assert out["tgC"] == pytest.approx(38.3, abs=1.0)  # 壬


# ---------- 結構判斷 ----------


@pytest.mark.parametrize("smiles", [PHENOL_NOVOLAC, PHENOL_NOVOLAC_OTHER_WRITING, ORTHO_CRESOL_NOVOLAC, ECN_UNIT, RESORCINOL_NOVOLAC])
def test_novolac_condition_true(smiles: str) -> None:
    assert ut.is_novolac_like_unit(smiles)


@pytest.mark.parametrize(
    "smiles",
    [
        PS,  # 連接點都在 sp3
        "[*:1]CC([*:2])c1ccc(O)cc1",
        "[*:1]Cc1ccc([*:2])cc1",  # 環上沒有 O
        "[*:1]Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OCC(O)C[*:2]",  # 雙酚 A 環氧（苯氧樹脂）
        "[*:1]Cc1cc(ccc1O)C(C)(C)c1ccc(O)c([*:2])c1",  # 兩個連接點在不同的環
        "CC",
    ],
)
def test_novolac_condition_false(smiles: str) -> None:
    assert not ut.is_novolac_like_unit(smiles)


def test_glycidyl_counting() -> None:
    assert ut.glycidyl_count(TGDDM) == 4 and ut.glycidyl_count(DGEBA) == 2 and ut.glycidyl_count(ECN_UNIT) == 1
    assert ut.glycidyl_count("C1CO1") == 0  # 環氧乙烷本身不是縮水甘油基
    assert ut.is_glycidyl_oligomer(TGDDM) and not ut.is_glycidyl_oligomer("C(CCCCOCC1CO1)COCC1CO1")  # 沒有芳香環


def test_epoxy_formula_and_constants() -> None:
    assert ut.epoxy_series_tg_k(340.41) == pytest.approx(371.3 - 39971 / 340.41)
    assert (ut.K_NOVOLAC_GENERIC, ut.K_OTHER_GENERIC, ut.EPOXY_TG_ERROR_K) == (42065.0, 93000.0, 20.0)
    assert (ut.K_NOVOLAC_GENERIC) == pytest.approx((39915 + 44214) / 2, abs=1.0)
    assert ut.K_OTHER_GENERIC == pytest.approx((4.67e4 * 1.2e5 * 1.45e5) ** (1 / 3), rel=0.01)


# ---------- C：通用 K ----------


def test_generic_k_other_class_and_flag() -> None:
    mn = 10000.0
    r = _tg([_poly("p", PS, 30000.0)], {"p": 100}, {"p": mn})["components"][0]
    assert r["status"] == "ok" and "分子量修正用通用 K" in r["flags"] and "未做分子量修正" not in r["flags"]
    assert r["kUsed"] == 93000.0 and r["tgInfGroupK"] - r["tgK"] == pytest.approx(9.3)
    # 任務 P8-51：聚苯乙烯在公開資料集內，Tg∞ 改走公開資料法，標示相應改變，K／Mn 修正與 ± 的合併規則不變
    assert r["tgSource"] == "publicTg" and r["tgSourceLabel"] == "公開資料的相似結構（分子量修正用通用 K）" and "93,000" in r["tgNote"]
    # ±：公開資料法的 ±（16.5 K，取自 tg_public），再以 √(原 ±² ＋ (修正量 × (1.7 − 1))²) 併入通用 K 的不確定度
    from moleform_core import tg_public

    base = tg_public.predict(PS)["uncertaintyK"]
    assert r["tgUncertainty"]["value"] == pytest.approx(math.sqrt(base**2 + (9.3 * 0.7) ** 2), rel=1e-9)


def test_generic_k_novolac_class_uses_42065() -> None:
    r = _tg([_poly("n", RESORCINOL_NOVOLAC, 3000.0)], {"n": 100}, {"n": 1500.0})["components"][0]
    assert r["kUsed"] == 42065.0
    assert r["tgInfGroupK"] - r["tgK"] == pytest.approx(42065.0 / 1500.0)
    assert "分子量修正用通用 K" in r["flags"]


def test_generic_k_correction_is_capped_at_30_percent() -> None:
    res = ut.generic_k_correction(400.0, 100.0, 93000.0)  # 修正量 930 K → 上限 120 K
    assert res["capped"] and res["correction"] == pytest.approx(120.0) and res["tgK"] == pytest.approx(280.0)
    res = ut.generic_k_correction(400.0, 10000.0, 93000.0)
    assert not res["capped"] and res["tgK"] == pytest.approx(390.7)


def test_generic_k_not_used_below_300_k_or_without_mn() -> None:
    low = _tg([_poly("s", "[*:1]CC([*:2])C", 1.0e5)], {"s": 100}, {"s": 10000.0})["components"][0]  # 聚丙烯類：無限分子量 Tg 很低
    assert "分子量修正用通用 K" not in low["flags"]
    none = _tg([_poly("p", PS, 30000.0)], {"p": 100}, {"p": None})["components"][0]
    assert none["status"] == "ok" and "未做分子量修正" in none["flags"]


def test_generic_k_novolac_class_has_no_extra_k_uncertainty() -> None:
    r = _tg([_poly("n", RESORCINOL_NOVOLAC, 3000.0)], {"n": 100}, {"n": 1500.0})["components"][0]
    assert r["tgUncertainty"]["value"] == pytest.approx(pm.uncertainty("book", "tg", "book")["value"], rel=1e-9)


def test_estimated_mn_merges_into_uncertainty() -> None:
    comp, mn = _novolac_a()
    fixed = _poly("a", PHENOL_NOVOLAC, 5000.0, 5000.0 / mn)  # 使用者填的 PDI（同一個 Mn、不標估算）
    est = _tg([comp], {"a": 100}, {"a": mn})["components"][0]["tgUncertainty"]["value"]
    base = _tg([fixed], {"a": 100}, {"a": mn})["components"][0]["tgUncertainty"]["value"]
    term = 76820.0 / mn * 0.25
    assert est == pytest.approx(math.sqrt(base**2 + term**2), rel=1e-9)


def test_estimated_mn_merges_for_epoxy_series_with_its_k() -> None:
    r = _tg([_poly("e", ECN_UNIT, 2767.0, 3.2, True)], {"e": 100}, {"e": 853.0})["components"][0]
    term = 39971.0 / 853.0 * 0.25
    assert r["tgUncertainty"]["value"] == pytest.approx(math.sqrt(20.0**2 + term**2), rel=1e-9)
    assert "Mn 由 Mw 估算" in r["flags"]


def test_extrapolated_flag_passes_through() -> None:
    comp, mn = _novolac_a()
    comp["polymer"]["pdiExtrapolated"] = True
    assert "Mn 估算式外推" in _tg([comp], {"a": 100}, {"a": mn})["components"][0]["flags"]


def test_copolymer_units_use_the_same_rules() -> None:
    mn = 2000.0
    comp = {"id": "c", "name": "共聚物", "category": "Resin", "canonicalSmiles": ECN_UNIT, "tgChoice": "simple",
            "polymer": {"mwInput": 5000.0, "units": [{"smiles": ECN_UNIT, "fraction": 50}, {"smiles": RESORCINOL_NOVOLAC, "fraction": 50}], "fractionBasis": "mol"}}  # fmt: skip
    r = _tg([comp], {"c": 100}, {"c": mn})["components"][0]
    assert r["status"] == "ok"
    sources = {u["index"]: u["tgSource"] for u in r["copolymerUnits"]}
    assert sources[1] == "epoxySeries" and sources[2] == "book"
    assert any("分子量修正用通用 K" in u["flags"] for u in r["copolymerUnits"])


# ---------- D：未計入的成分 ----------


def test_d_unaccounted_over_5_percent_is_upper_bound() -> None:
    comp, mn = _novolac_a()
    out = _tg([comp, _small("f", "CCCCCCCCCC", "壬烷填充", "Additive")], {"a": 90, "f": 10}, {"a": mn, "f": 142.3})
    assert out["belowOnly"] is True and out["unaccountedWtPct"] == pytest.approx(10.0)
    assert [x["name"] for x in out["unaccounted"]] == ["壬烷填充"]
    assert out["quantity"]["value"] is not None  # 仍有數值（畫面寫「約 X °C 以下」）


def test_d_unaccounted_under_5_percent_is_unchanged() -> None:
    comp, mn = _novolac_a()
    out = _tg([comp, _small("f", "CCCCCCCCCC", "壬烷填充", "Additive")], {"a": 96, "f": 4}, {"a": mn, "f": 142.3})
    assert out["belowOnly"] is False and out["unaccountedWtPct"] == pytest.approx(4.0)


def test_d_catalyst_and_volatile_are_not_counted() -> None:
    comp, mn = _novolac_a()
    cat = _small("k", "CCN(CC)CC", "催化劑", "Catalyst/Initiator")
    vol = {**_small("w", "CCCCCCCCCC", "揮發物", "Additive"), "volatileFlag": True}
    out = _tg([comp, cat, vol], {"a": 70, "k": 10, "w": 20}, {"a": mn, "k": 101.2, "w": 142.3})
    assert out["belowOnly"] is False and out["unaccounted"] == []


# ---------- E：使用者填的黏度優先 ----------


def test_e_user_andrade_beats_the_table_value_at_the_same_temperature() -> None:
    table = v.solvent_viscosity({"smiles": PGMEA}, 25.0)["atTemperature"]
    assert table["method"] == "literature" and table["value"] == 1.1
    user = v.solvent_viscosity({"smiles": PGMEA, "andrade": {"points": [{"temperatureC": 25, "viscosityMPas": 2.0}, {"temperatureC": 50, "viscosityMPas": 1.2}]}}, 25.0)["atTemperature"]
    assert user["method"] == "andrade" and user["value"] == pytest.approx(2.0, rel=1e-6)


def test_e_without_user_values_the_table_still_wins() -> None:
    assert v.solvent_viscosity({"smiles": PGMEA}, 25.0)["atTemperature"]["method"] == "literature"


def test_e_catalog_id_for_user_andrade_is_unchanged() -> None:
    q = v.solvent_viscosity({"smiles": PGMEA, "andrade": {"B": 0.001, "energyKjMol": 10}}, 25.0)["atTemperature"]
    assert q["methodId"] == mc.method_id("solvent_viscosity", "andrade")


# ---------- F：無結構成分的表面張力梯度 ----------

G_PG = {"name": "PGMEA", "smiles": PGMEA, "zone": "liquid", "massG": 60.0, "density": 0.967}
G_DCPA = {"name": "DCPA", "smiles": "C=CC(=O)OC1CC2CC1C1C=CCC21", "zone": "solid", "massG": 40.0, "density": 1.07}
G_FILLER = {"name": "填料", "smiles": "", "zone": "solid", "massG": 5.0, "density": 2.2}


def test_f_structureless_filler_is_skipped_and_noted() -> None:
    base = sg.compute_surface_gradient({"components": [G_DCPA, G_PG]})
    r = sg.compute_surface_gradient({"components": [G_DCPA, G_PG, G_FILLER]})
    assert r["status"] == "ok" and r["skipped"] == ["填料"]
    assert r["temperatureGradient"]["value"] == pytest.approx(base["temperatureGradient"]["value"], rel=1e-12)  # 其餘照算，數值同沒有填料
    assert r["concentrationGradient"]["value"] == pytest.approx(base["concentrationGradient"]["value"], rel=1e-12)
    assert base["skipped"] == []


def test_f_all_components_without_structure_is_missing() -> None:
    r = sg.compute_surface_gradient({"components": [G_FILLER, {**G_FILLER, "name": "填料 2"}]})
    assert r["status"] == "missing" and "沒有結構" in r["reason"] and r["skipped"] == ["填料", "填料 2"]


def test_f_missing_mass_of_structureless_filler_does_not_block() -> None:
    r = sg.compute_surface_gradient({"components": [G_DCPA, G_PG, {**G_FILLER, "massG": None}]})
    assert r["status"] == "ok" and r["skipped"] == ["填料"]


# ---------- 方法目錄 ----------


def test_catalog_has_the_new_methods() -> None:
    assert mc.method_id("tg_source", "epoxySeries") == "tg.epoxy_series"
    assert ctg.SOURCE_LABELS["epoxySeries"] == "環氧系列估算"
    import json
    import os

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "data", "method_catalog.json")
    with open(path, encoding="utf-8") as f:
        ids = {m["id"] for m in json.load(f)["methods"]}
    assert {"tg.epoxy_series", "tg.mn_from_mw"} <= ids
