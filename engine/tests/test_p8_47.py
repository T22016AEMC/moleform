"""任務 P8-47：反應溫度（環氧＋酚、未加催化劑）與固化後 Td 隨配方濃度改變。
只檢查程式有沒有照任務卡的公式與係數算對（D17）；預期值是任務卡第四節的數字；只用公開代表結構（D75）。
聚合物 Mw 2000、PDI 2；硬化時間 180 秒（3 分鐘）；數字為重量比。"""

from __future__ import annotations

import math

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

from moleform_core import catalyst_check as cc
from moleform_core import cure_prediction as cp
from moleform_core import td_public as tp
from moleform_core.crosslink import analyze_crosslink, epoxy_phenol_concentration

PN = "[*:1]Cc1cc([*:2])ccc1O"
OC = "[*:1]Cc1cc([*:2])cc(C)c1O"
ECN = "[*:1]Cc1cc([*:2])cc(C)c1OCC1CO1"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
SOLID_EPOXY = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC(O)COc2ccc(cc2)C(C)(C)c2ccc(OCC3CO3)cc2)cc1"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"
CURE_MIN = 3.0  # 180 秒


def _mw(smiles: str) -> float:
    return Descriptors.MolWt(Chem.MolFromSmiles(smiles))


def poly(id_: str, smiles: str, mass: float, **extra: object) -> dict:
    return {"id": id_, "name": id_, "category": "Resin", "canonicalSmiles": smiles, "polymer": {"mwInput": 2000.0, "pdiInput": 2.0}, "massRel": mass, **extra}


def small(id_: str, smiles: str, mass: float, category: str = "Resin", **extra: object) -> dict:
    return {"id": id_, "name": id_, "category": category, "canonicalSmiles": smiles, "molarMass": _mw(smiles), "massRel": mass, **extra}


def _run(comps: list[dict], **kw: object) -> tuple[dict, dict, dict]:
    result = analyze_crosslink(comps, cure_temp_c=200, cure_time_min=CURE_MIN, **kw)  # type: ignore[arg-type]
    pair = next(p for p in result["pairs"] if p["ruleId"] == "epoxy+phenol")
    total = sum(c["massRel"] for c in comps)
    wt = {c["id"]: c["massRel"] / total * 100.0 for c in comps}
    solid = {"unit": "g", "components": [{"id": c["id"], "name": c["name"]} for c in comps]}
    return result, pair["judgement"], cp.compute_td_cured(result, solid, wt, 95)


# (P, A, X, 反應溫度舊, 反應溫度新, Td95)；None＝不顯示
CASES = {
    1: ([poly("p", PN, 50), small("e", DGEBA, 50)], 4.711, 0.0, 2.938, 220.21, 210.61, 360.76),
    2: ([poly("p", PN, 70), small("e", DGEBA, 30)], 6.596, 0.0, 1.763, 220.21, 200.74, 369.87),
    3: ([poly("p", PN, 30), small("e", DGEBA, 70)], 2.827, 0.0, 4.113, 220.21, 226.40, 354.90),
    4: ([poly("p", PN, 50), small("e", SOLID_EPOXY, 50)], 4.711, 0.800, 1.601, 220.21, 208.27, 371.62),
    5: ([poly("p", OC, 50), small("e", DGEBA, 50)], 4.161, 0.0, 2.938, 240.85, 234.50, 360.76),
    6: ([poly("p", OC, 70), poly("e", ECN, 30)], 5.826, 0.0, 1.702, 240.85, 223.65, 370.51),
    7: ([poly("p", PN, 5), small("e", DGEBA, 95)], 0.471, 0.0, 5.581, 220.21, 245.21, 349.68),  # 反應溫度到 +25 上限
    9: ([poly("p", PN, 95), small("e", DGEBA, 5)], 8.952, 0.0, None, 220.21, 195.21, None),  # 到 −25 上限；環氧 < 20 wt% 不顯示 Td
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_task_card_table(case: int) -> None:
    comps, p, a, x, old, new, td95 = CASES[case]
    result, j, td = _run(comps)
    e = j["onsetEstimate"]
    assert e["kind"] == "uncatalyzed" and e["phenolOhMolKg"] == pytest.approx(p, abs=0.005) and e["alcoholOhMolKg"] == pytest.approx(a, abs=0.005)
    assert e["onsetC"] == pytest.approx(new, abs=0.1)
    assert e["isothermalC"] == pytest.approx(new, abs=0.1) and j["onsetC"] == pytest.approx(new, abs=0.1)
    assert e["concShiftC"] == pytest.approx(new - old, abs=0.1) and e["notes"] == []
    if td95 is None:
        assert td["status"] == "none" and "低於 20" in td["reason"]
    else:
        assert td["status"] == "ok" and td["tdC"] == pytest.approx(td95, abs=0.1) and td["epoxyMolKg"] == pytest.approx(x, abs=0.005)
        assert td["tdShiftC"] == pytest.approx(td95 - 358.0, abs=0.1) and td["uncertainty"]["value"] == 50.0


def test_catalyst_case_8_reaction_temperature_unchanged() -> None:
    comps = [poly("p", PN, 50), small("e", DGEBA, 50), small("t", TPP, 0.5, "Catalyst/Initiator")]
    result, j, td = _run(comps)
    assert j["catalystAdded"] and j["onsetEstimate"]["kind"] == "catalyzed"
    assert j["onsetC"] == pytest.approx(123.24, abs=0.1) and j["onsetEstimate"]["concShiftC"] is None and j["onsetEstimate"]["concFactor"] is None
    assert td["status"] == "ok" and td["tdC"] == pytest.approx(360.85, abs=0.1) and td["epoxyMolKg"] == pytest.approx(2.923, abs=0.005)
    # 未加催化劑那一份的濃度算進催化劑質量（固體質量 100.5）：P ＝ 4.688
    pair = next(p for p in result["pairs"] if p["ruleId"] == "epoxy+phenol")
    conc = epoxy_phenol_concentration(comps, result["components"])
    assert conc["phenolOhMolKg"] == pytest.approx(4.688, abs=0.005) and pair is not None


def test_formula_matches_the_card_by_hand() -> None:
    """g ＝ (P÷3.44)×((P＋A)÷3.44)；1/T″ ＝ 1/T′ ＋ (R÷E)×ln g（E ＝ 130 kJ/mol，表中未加催化劑）；上限 ±25 °C。"""
    assert cc.conc_rate_factor(3.44, 0.0) == pytest.approx(1.0)
    assert cc.conc_rate_factor(4.711, 0.0) == pytest.approx((4.711 / 3.44) ** 2)
    assert cc.conc_rate_factor(2.0, 1.0) == pytest.approx((2.0 / 3.44) * (3.0 / 3.44))
    assert cc.conc_rate_factor(0.0, 1.0) is None
    comps = [poly("p", PN, 50), small("e", DGEBA, 50)]
    _, j, _ = _run(comps)
    e = j["onsetEstimate"]
    before = e["isothermalC"] - e["concShiftC"]
    expect = 1.0 / (1.0 / (before + 273.15) + (8.314 / 130000.0) * math.log(e["concFactor"])) - 273.15
    assert e["isothermalC"] == pytest.approx(expect, abs=1e-9)
    # t95 用修正後的溫度
    assert e["t95C"] == pytest.approx(cc.time_to_95_c(e["isothermalC"], 130000.0))


def test_correction_applies_after_the_ortho_correction() -> None:
    """鄰甲酚酚醛（兩個鄰位都被取代，y ＝ 1）：先套 f ＝ 0.28，再套濃度。"""
    _, j, _ = _run([poly("p", OC, 50), small("e", DGEBA, 50)])
    e = j["onsetEstimate"]
    assert e["orthoFactor"] == pytest.approx(0.28) and e["isothermalBeforeOrthoC"] is not None
    after_ortho = e["isothermalC"] - e["concShiftC"]
    expect = 1.0 / (1.0 / (after_ortho + 273.15) + (8.314 / 130000.0) * math.log(e["concFactor"])) - 273.15
    assert after_ortho > e["isothermalBeforeOrthoC"]  # 鄰位取代讓反應較慢（溫度較高）；濃度修正在它之後
    assert e["isothermalC"] == pytest.approx(expect, abs=1e-9) and e["isothermalC"] == pytest.approx(234.50, abs=0.1)


def test_solvent_and_scaling_do_not_change_the_result() -> None:
    base = [poly("p", PN, 50), small("e", DGEBA, 50)]
    _, j0, td0 = _run(base)
    solvent = {**small("s", "CCOC(C)=O", 300, "Solvent", liquid=True)}
    _, j1, td1 = _run([*base, solvent])
    assert j1["onsetC"] == pytest.approx(j0["onsetC"], abs=1e-9) and j1["onsetEstimate"]["phenolOhMolKg"] == pytest.approx(j0["onsetEstimate"]["phenolOhMolKg"])
    scaled = [{**c, "massRel": c["massRel"] * 10} for c in base]
    _, j2, td2 = _run(scaled)
    assert j2["onsetC"] == pytest.approx(j0["onsetC"], abs=1e-9) and j2["onsetEstimate"]["phenolOhMolKg"] == pytest.approx(j0["onsetEstimate"]["phenolOhMolKg"])
    assert td2["tdC"] == pytest.approx(td0["tdC"], abs=1e-9) and td2["epoxyMolKg"] == pytest.approx(td0["epoxyMolKg"])
    assert td1["status"] == "none"  # 這裡的 wt% 把溶劑算進分母（測試的 _run 不分固體／溶劑）；固化後 Td 的 wt% 由呼叫端只傳固體，另由上一個測試的縮放確認


def test_missing_mass_or_molar_mass_keeps_the_old_value_with_a_note() -> None:
    old = 220.21
    for mutate in (lambda c: {k: v for k, v in c.items() if k != "molarMass"}, lambda c: {k: v for k, v in c.items() if k != "massRel"}):
        comps = [poly("p", PN, 50), mutate(small("e", DGEBA, 50))]
        result = analyze_crosslink(comps, cure_temp_c=200, cure_time_min=CURE_MIN)
        e = next(p for p in result["pairs"] if p["ruleId"] == "epoxy+phenol")["judgement"]["onsetEstimate"]
        assert e["onsetC"] == pytest.approx(old, abs=0.1) and e["concShiftC"] is None and cc.NOTE_NO_CONC_CORRECTION in e["notes"]
        assert e["phenolOhMolKg"] is None and e["alcoholOhMolKg"] is None and e["concFactor"] is None
    assert cc.NOTE_NO_CONC_CORRECTION == "未依配方濃度修正"


def test_user_dsc_is_not_corrected() -> None:
    result = analyze_crosslink([poly("p", PN, 50), small("e", DGEBA, 50)], cure_temp_c=200, cure_time_min=CURE_MIN, user_dsc={"onsetC": 200.0, "rateKMin": 10.0})
    e = next(p for p in result["pairs"] if p["ruleId"] == "epoxy+phenol")["judgement"]["onsetEstimate"]
    assert e["userDsc"] and e["concShiftC"] is None and e["concFactor"] is None and cc.NOTE_NO_CONC_CORRECTION not in e["notes"]


def test_no_temperature_table_path_is_untouched() -> None:
    result = analyze_crosslink([poly("p", PN, 50), small("e", DGEBA, 50)], cure_temp_c=200, temperature_table={})
    assert all("judgement" not in p for p in result["pairs"])


def test_cure_kinetics_uses_the_corrected_temperature_for_case_1() -> None:
    from moleform_core.layer1 import prepare_layer1

    comps = CASES[1][0]
    result = analyze_crosslink(comps, cure_temp_c=250.0, cure_time_min=CURE_MIN)
    solid = [{"id": c["id"], "name": c["name"], "category": c["category"], "canonicalSmiles": c["canonicalSmiles"], "amount": c["massRel"]} for c in comps]
    prep = prepare_layer1(result, solid, "wt%", {"p": 50.0, "e": 50.0})
    assert prep["ok"], prep
    r = cp.compute_cure_kinetics(result, prep, {"status": "predicted", "tgK": 311.0}, {"status": "predicted", "low": {"tgK": 440.0}, "high": {"tgK": 500.0}}, 250.0)
    assert r["status"] == "ok" and r["isothermalC"] == pytest.approx(210.61, abs=0.1)


# --------------------------------------------------------------- 固化後 Td


def test_cured_td_formula_and_clamp() -> None:
    assert tp.CURED_ERROR_K == 50.0
    t, shift = tp.cured_target_c(3.44)
    assert t == pytest.approx(358.0) and shift == pytest.approx(0.0, abs=1e-9)
    t, shift = tp.cured_target_c(2.938)
    assert t == pytest.approx(360.76, abs=0.01) and shift == pytest.approx(2.76, abs=0.01)
    assert tp.cured_target_c(1e-6)[0] == pytest.approx(378.0) and tp.cured_target_c(1e6)[0] == pytest.approx(338.0)
    assert tp.cured_target_c(None) == (358.0, None) and tp.cured_target_c(0.0) == (358.0, None)
    # 其他等級用新的 Td95 走 levels_from_anchor
    q95, q50 = tp.cured_td(95, 1.763), tp.cured_td(50, 1.763)
    assert q95["value"] - 273.15 == pytest.approx(369.87, abs=0.01) and q95["uncertainty"]["value"] == 50.0
    _, levels = tp.levels_from_anchor(95, 369.87 + 273.15 + 0.0004)
    assert q50["value"] == pytest.approx(levels[50], abs=0.05)
    assert q95["epoxyMolKg"] == 1.763 and q95["tdShiftC"] == pytest.approx(11.87, abs=0.01)


def test_cured_td_without_x_stays_358_with_note() -> None:
    q = tp.cured_td(95)
    assert q["value"] - 273.15 == pytest.approx(358.0, abs=0.01) and q["epoxyMolKg"] is None and q["tdShiftC"] is None
    assert tp.NOTE_CURED_NO_CORRECTION in q["note"]
    # 缺分子量：維持 358 °C，說明加「未依配方修正」
    comps = [poly("p", PN, 50), {k: v for k, v in small("e", DGEBA, 50).items() if k != "molarMass"}]
    result = analyze_crosslink(comps, cure_temp_c=200)
    d = cp.compute_td_cured(result, {"unit": "g", "components": [{"id": "p", "name": "p"}, {"id": "e", "name": "e"}]}, {"p": 50.0, "e": 50.0}, 95)
    assert d["status"] == "ok" and d["tdC"] == pytest.approx(358.0, abs=0.01) and d["epoxyMolKg"] is None and "未依配方修正" in d["note"]


def test_cured_td_scaling_and_other_levels() -> None:
    comps = CASES[1][0]
    result = analyze_crosslink(comps, cure_temp_c=200)
    solid = {"unit": "g", "components": [{"id": "p", "name": "p"}, {"id": "e", "name": "e"}]}
    a = cp.compute_td_cured(result, solid, {"p": 50.0, "e": 50.0}, 95)
    b = cp.compute_td_cured(result, solid, {"p": 500.0, "e": 500.0}, 95)
    assert a["tdC"] == pytest.approx(b["tdC"], abs=1e-9)
    assert cp.compute_td_cured(result, solid, {"p": 50.0, "e": 50.0}, 50)["tdC"] > a["tdC"]


def test_phenolic_alone_and_public_values_are_unchanged() -> None:
    q = tp.td_level_for_spec({"smiles": PN}, 95)
    assert q["value"] - 273.15 == pytest.approx(265.0, abs=0.01) and q["uncertainty"]["value"] == 50.0
    assert tp.td_level_for_spec({"smiles": "[*:1]CC([*:2])(C)C(=O)OC"}, 95)["value"] - 273.15 == pytest.approx(354.0)


def test_cured_td_works_from_the_trimmed_result_the_ui_sends() -> None:
    """介面（`cureBody`）送回來的第 0 層結果只留需要的欄位：id、name、isPolymer、dp、molarMass、distribution、problem、units（smiles、molFraction）、
    groups（groupId、sites）、unitGroupCounts、endGroupCounts。固化後 Td 要靠這些算環氧連接濃度。"""
    comps = CASES[1][0]
    result = analyze_crosslink(comps, cure_temp_c=250, cure_time_min=CURE_MIN)
    keep = ("id", "name", "isPolymer", "dp", "molarMass", "distribution", "problem", "unitGroupCounts", "endGroupCounts")
    trimmed = {
        "pairs": result["pairs"],
        "components": [
            {**{k: a[k] for k in keep}, "units": None if a["units"] is None else [{"smiles": u["smiles"], "molFraction": u["molFraction"]} for u in a["units"]],
             "groups": [{"groupId": g["groupId"], "sites": g["sites"]} for g in a["groups"]]}
            for a in result["components"]
        ],
    }
    solid = {"unit": "g", "components": [{"id": "p", "name": "p"}, {"id": "e", "name": "e"}]}
    d = cp.compute_td_cured(trimmed, solid, {"p": 50.0, "e": 50.0}, 95)
    assert d["status"] == "ok" and d["tdC"] == pytest.approx(360.76, abs=0.1) and d["epoxyMolKg"] == pytest.approx(2.938, abs=0.005)
    # 舊的瘦身結果（沒有 groups）：維持 358 °C 並說明
    old_style = {"pairs": result["pairs"], "components": [{k: c[k] for k in ("id", "name", "isPolymer", "dp", "molarMass", "distribution", "problem", "units")} for c in trimmed["components"]]}
    d = cp.compute_td_cured(old_style, solid, {"p": 50.0, "e": 50.0}, 95)
    assert d["tdC"] == pytest.approx(358.0, abs=0.01) and d["epoxyMolKg"] is None and "未依配方修正" in d["note"]
