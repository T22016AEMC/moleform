"""任務 P8-44：P8-42 的兩項修正（A1 環氧系列限縮、A2 沒有 K 的酚醛）、反應起始溫度（B2 鄰位取代、B4 ±、B5 實測 DSC、B6 反應達 95 %）、
分解溫度（C1 公開實測值、C2 單獨的酚醛、C3 固化後）。
只檢查程式有沒有照任務卡的公式與係數算對（D17）；預期值是任務卡的數字；只用公開代表結構與公開數據（D75）。"""

from __future__ import annotations

import csv
import math
import os

import pytest

import moleform_engine as eng
from moleform_core import catalyst_check as cc
from moleform_core import cure_prediction as cp
from moleform_core import td as td_mod
from moleform_core import td_public as tp
from moleform_core import uncured_tg as ut
from moleform_core.crosslink import analyze_crosslink

K = 273.15
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src", "data")

PGMA_UNIT = "[*:1]CC([*:2])(C)C(=O)OCC1CO1"
ECN_UNIT = "[*:1]Cc1cc([*:2])cc(C)c1OCC1CO1"
PHENOL_NOVOLAC = "[*:1]Cc1cc([*:2])ccc1O"
ORTHO_CRESOL_NOVOLAC = "[*:1]Cc1cc([*:2])cc(C)c1O"
PARA_CRESOL_NOVOLAC = "[*:1]Cc1cc(C)cc([*:2])c1O"
M_CRESOL_NOVOLAC = "Oc1cc(C)c([*:2])cc1C[*:1]"  # 間甲酚酚醛單元（OH 在 1、CH3 在 3、橋在 4 與 6）
NAPHTHOL_NOVOLAC = "[*:1]Cc1cc2ccccc2c([*:2])c1O"  # 酚醛條件成立、分子式不是 C8H8O、書算不出
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
BPA = "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"
PMMA = "[*:1]CC([*:2])(C)C(=O)OC"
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


def _tg(components: list[dict], wt: dict[str, float], mn: dict[str, float | None]) -> dict:
    code, body = eng.handle_tg_mixing({"components": components, "wtPct": wt, "mn": mn})
    assert code == 200, body
    return body


def _one(smiles: str, mn: float, **extra: object) -> dict:
    return _tg([_poly("a", smiles, mn * 2, 2.0, **extra)], {"a": 100}, {"a": mn})["components"][0]


# ======================================================================= A1


def test_a1_pgma_returns_to_the_old_value() -> None:
    # 任務 P8-51：PGMA 在公開資料集內（Tg 69.8 °C），改走公開資料法；沒有 K、Tg ≥ 300 K 時照現有規則用通用 K 修正（− 93,000/Mn）
    from moleform_core import tg_public

    r = _one(PGMA_UNIT, 2250.0)
    pub = tg_public.predict(PGMA_UNIT)["tgK"]
    assert pub - 273.15 == pytest.approx(69.8, abs=0.5)
    assert r["tgSource"] == "publicTg" and r["tgK"] == pytest.approx(pub - 93000.0 / 2250.0, abs=0.01)
    assert r["tgUncertainty"]["value"] > 16.5  # 公開資料法的 ± 16.5 K，再併入通用 K 的不確定度


def test_a1_only_aromatic_glycidyl_counts() -> None:
    assert ut.glycidyl_count(PGMA_UNIT) == 1 and ut.aromatic_glycidyl_count(PGMA_UNIT) == 0
    assert ut.aromatic_glycidyl_count(ECN_UNIT) == 1
    tgddm = "C(N(CC1CO1)c1ccc(cc1)Cc1ccc(cc1)N(CC1CO1)CC1CO1)C1CO1"  # 芳香縮水甘油胺
    assert ut.aromatic_glycidyl_count(tgddm) == 4
    assert not ut.is_epoxy_series_unit(PGMA_UNIT) and ut.is_epoxy_series_unit(ECN_UNIT)
    aliphatic = "[*:1]CC([*:2])OCC1CO1"  # 縮水甘油醚接在脂肪碳上
    assert ut.glycidyl_count(aliphatic) == 1 and not ut.is_epoxy_series_unit(aliphatic)


def test_a1_ecn_unit_still_uses_the_series() -> None:
    r = _one(ECN_UNIT, 853.0)
    assert r["tgSource"] == "epoxySeries" and r["tgK"] == pytest.approx(371.3 - 39971.0 / 853.0)


def test_a1_without_star_rule_unchanged() -> None:
    assert ut.is_glycidyl_oligomer(DGEBA)


# ======================================================================= A2


def test_a2_m_p_cresol_45_55_mw7000() -> None:
    mn = _mn(7000.0)
    comp = {"id": "c", "name": "c", "category": "Resin", "canonicalSmiles": M_CRESOL_NOVOLAC, "tgChoice": "simple",
            "polymer": {"mwInput": 7000.0, "pdiInput": 7000.0 / mn, "pdiEstimated": True,
                        "units": [{"smiles": M_CRESOL_NOVOLAC, "fraction": 45}, {"smiles": PARA_CRESOL_NOVOLAC, "fraction": 55}], "fractionBasis": "mol"}}  # fmt: skip
    r = _tg([comp], {"c": 100}, {"c": mn})["components"][0]
    assert r["status"] == "ok" and r["tgK"] - K == pytest.approx(101.7, abs=1.0)  # 舊值 128.5 °C（本程式）；專利實測 105 °C
    by = {u["index"]: u for u in r["copolymerUnits"]}
    assert by[1]["tgSource"] == "cresolAverage" and by[1]["tgK"] == pytest.approx(397.2 - 42065.0 / mn)
    assert "以鄰、對甲酚酚醛平均估算" in by[1]["flags"]


def test_a2_cresol_isomer_formula_and_uncertainty() -> None:
    assert ut.is_cresol_isomer_unit(M_CRESOL_NOVOLAC)
    assert ut.is_cresol_isomer_unit(PARA_CRESOL_NOVOLAC) and ut.is_cresol_isomer_unit(ORTHO_CRESOL_NOVOLAC)  # 同分子式；有 K 的在更前面的路徑就算好了
    assert not ut.is_cresol_isomer_unit(NAPHTHOL_NOVOLAC) and not ut.is_cresol_isomer_unit(PHENOL_NOVOLAC) and not ut.is_cresol_isomer_unit(ECN_UNIT)
    assert not ut.is_cresol_isomer_unit("[*:1]CC([*:2])c1ccccc1")  # 沒有 O、不是酚醛
    assert ut.cresol_average_tg_k(1000.0) == pytest.approx(397.2 - 42.065)
    r = _one(M_CRESOL_NOVOLAC, 2000.0)
    assert r["tgSource"] == "cresolAverage" and r["tgK"] == pytest.approx(397.2 - 42065.0 / 2000.0)
    assert r["tgUncertainty"]["value"] == pytest.approx(25.0) and r["tgSourceLabel"] == "以鄰、對甲酚酚醛平均估算"
    assert r["kUsed"] == 42065.0 and r["mn"] == 2000.0
    est = _tg([_poly("a", M_CRESOL_NOVOLAC, 5000.0, 3.0, True)], {"a": 100}, {"a": 1500.0})["components"][0]
    assert est["tgUncertainty"]["value"] == pytest.approx(math.sqrt(25.0**2 + (42065.0 / 1500.0 * 0.25) ** 2), rel=1e-9)  # Mn 由 Mw 估算時併入


def test_a2_cresol_average_has_no_effect_with_k_known() -> None:
    """鄰、對甲酚酚醛有自己的 K，仍走書的 K（不經 A2.1）。"""
    r = _one(ORTHO_CRESOL_NOVOLAC, 1000.0)
    assert r["tgSource"] == "book" and r["kUsed"] > 0


def test_a2_other_novolac_with_new_method_gets_k_over_mn() -> None:
    mn = 2000.0
    r = _one(NAPHTHOL_NOVOLAC, mn)
    assert r["tgSource"] == "newMethod" and r["kUsed"] == 42065.0 and "分子量修正用通用 K" in r["flags"]
    assert r["tgInfGroupK"] - r["tgK"] == pytest.approx(42065.0 / mn)  # 沒有超過 30 %
    assert r["tgUncertainty"]["value"] == pytest.approx(34.2)  # 酚醛 K 沒有額外的 ×÷ 因子
    capped = _one(NAPHTHOL_NOVOLAC, 50.0)  # 42065/50 遠超過 30 %
    assert capped["tgInfGroupK"] - capped["tgK"] == pytest.approx(0.3 * capped["tgInfGroupK"])
    none = _tg([_poly("a", NAPHTHOL_NOVOLAC, 4000.0, 2.0)], {"a": 100}, {"a": None})["components"][0]  # 沒有 Mn：不修正
    assert none["tgSource"] == "newMethod" and none.get("kUsed") is None


def test_a2_network_base_adds_back_k_over_mn() -> None:
    mn = 2000.0
    for smiles, k in ((M_CRESOL_NOVOLAC, 42065.0), (NAPHTHOL_NOVOLAC, 42065.0)):
        body = _tg([_poly("a", smiles, mn * 2, 2.0)], {"a": 100}, {"a": mn})
        nb = cp.network_base(body["components"])
        assert nb["status"] == "predicted" and nb["components"][0]["addedBackK"] == pytest.approx(k / mn)
        assert nb["tgK"] == pytest.approx(body["components"][0]["tgK"] + k / mn)


# ======================================================================= B：預期值


def _row(rule: str = "epoxy+phenol") -> dict:
    return cc.load_reaction_temperature()[rule]


def test_b_expected_table_values() -> None:
    plain = cc.onset_estimate(_row(), "uncatalyzed", 60)
    assert plain["onsetC"] == pytest.approx(177.6, abs=0.5) and plain["t95C"] == pytest.approx(237.5, abs=0.5)
    ortho = cc.onset_estimate(_row(), "uncatalyzed", 60, ortho_share=1.0)
    assert ortho["onsetC"] == pytest.approx(194.8, abs=0.5) and ortho["t95C"] == pytest.approx(259.6, abs=0.5)
    assert ortho["orthoFactor"] == pytest.approx(0.28) and ortho["isothermalBeforeOrthoC"] == pytest.approx(plain["onsetC"])
    dsc = cc.onset_estimate(_row(), "uncatalyzed", 60, user_dsc={"onsetC": 200.0, "rateKMin": 10.0})
    assert dsc["onsetC"] == pytest.approx(151.9, abs=0.5) and dsc["t95C"] == pytest.approx(204.8, abs=0.5)


def test_b2_factor_and_partial_share() -> None:
    assert cc.ortho_rate_factor(None) is None and cc.ortho_rate_factor(0.0) == 1.0
    assert cc.ortho_rate_factor(1.0) == pytest.approx(0.28) and cc.ortho_rate_factor(0.5) == pytest.approx(0.64)
    half = cc.onset_estimate(_row(), "uncatalyzed", 60, ortho_share=0.5)
    t = 1.0 / (1.0 / (177.60252 + K) - (8.314 / 130000.0) * math.log(1.0 / 0.64)) - K
    assert half["onsetC"] == pytest.approx(t, abs=0.01)
    zero = cc.onset_estimate(_row(), "uncatalyzed", 60, ortho_share=0.0)
    assert zero["onsetC"] == pytest.approx(cc.onset_estimate(_row(), "uncatalyzed", 60)["onsetC"]) and zero["orthoFactor"] is None


def test_b2_not_applied_to_catalyzed_or_user_dsc() -> None:
    base = cc.onset_estimate(_row(), "catalyzed", 60, 1.0)
    with_y = cc.onset_estimate(_row(), "catalyzed", 60, 1.0, ortho_share=1.0)
    assert with_y["onsetC"] == base["onsetC"] and with_y["orthoFactor"] is None
    d = cc.onset_estimate(_row(), "uncatalyzed", 60, ortho_share=1.0, user_dsc={"onsetC": 200.0, "rateKMin": 10.0})
    assert d["orthoFactor"] is None and d["onsetC"] == pytest.approx(151.9, abs=0.5)


def test_b4_pm_values() -> None:
    assert cc.onset_estimate(_row(), "uncatalyzed", 60)["pmC"] == 30.0
    assert cc.onset_estimate(_row(), "catalyzed", 60, 1.0)["pmC"] == 20.0
    assert cc.onset_estimate(_row(), "uncatalyzed", 60, user_dsc={"onsetC": 200.0, "rateKMin": 10.0})["pmC"] == 10.0
    assert cc.onset_estimate(_row("epoxy+amine.primary.aliphatic"), "uncatalyzed", 60)["pmC"] is None  # 沒換算：沒有 ±


def test_b5_user_dsc_without_activation_energy_shows_the_value() -> None:
    est = cc.onset_estimate(_row("novolac+hmta"), "uncatalyzed", 60, user_dsc={"onsetC": 200.0, "rateKMin": 10.0})
    assert est["onsetC"] == 200.0 and est["converted"] is False and est["pmC"] is None and est["t95C"] is None
    assert cc.NOTE_NO_TIME_CONVERSION in est["notes"] and cc.NOTE_USER_DSC in est["notes"]


def test_b5_uses_table_activation_energy_per_catalyst_state() -> None:
    cat = cc.onset_estimate(_row(), "catalyzed", 60, user_dsc={"onsetC": 120.0, "rateKMin": 10.0})
    t1 = 120.0 + K
    t0 = 8.314 * t1 * t1 / (10.0 * 69000.0)  # 加催化劑欄的活化能 69 kJ/mol；沒有催化劑用量修正
    expect = 1.0 / (1.0 / t1 + (8.314 / 69000.0) * math.log(60.0 / t0)) - K
    assert cat["onsetC"] == pytest.approx(expect, abs=1e-6) and cat["correctedC"] is None and cat["eaKJMol"] == 69


def test_b5_range_checks() -> None:
    assert cc.valid_user_dsc(None) is None and cc.valid_user_dsc({"onsetC": 200, "rateKMin": 10}) is None
    for bad in ({"onsetC": 29.9, "rateKMin": 10}, {"onsetC": 400.1, "rateKMin": 10}, {"onsetC": 200, "rateKMin": 0.4}, {"onsetC": 200, "rateKMin": 50.1},
                {"onsetC": "200", "rateKMin": 10}, {"onsetC": 200}, {"onsetC": True, "rateKMin": 10}):
        assert cc.valid_user_dsc(bad) is not None, bad
    assert cc.valid_user_dsc({"onsetC": 30, "rateKMin": 0.5}) is None and cc.valid_user_dsc({"onsetC": 400, "rateKMin": 50}) is None


# ======================================================================= B：配方走一遍（引擎端點）


def _comps(phenol_smiles: str, extra: tuple[dict, ...] = ()) -> list[dict]:
    return [
        {"id": "e", "name": "DGEBA", "category": "Resin", "canonicalSmiles": DGEBA, "molarMass": 340.41, "massRel": 70},
        {"id": "p", "name": "酚醛", "category": "Resin", "canonicalSmiles": phenol_smiles, "polymer": {"mnInput": 1000.0}, "massRel": 30},
        *extra,
    ]


def _phenol_estimate(components: list[dict], **req: object) -> dict:
    code, body = eng.handle_crosslink_analyze({"components": components, "cureTempC": 200, "cureTimeMin": 60, **req})
    assert code == 200, body
    j = next(p["judgement"] for p in body["pairs"] if p["ruleId"] == "epoxy+phenol")
    return j


def test_b_formulation_phenol_novolac_and_ortho_cresol_novolac() -> None:
    j = _phenol_estimate(_comps(PHENOL_NOVOLAC))
    e = j["onsetEstimate"]
    assert e["onsetC"] == pytest.approx(182.8, abs=0.5) and e["t95C"] == pytest.approx(244.1, abs=0.5) and e["orthoFactor"] is None  # y = 0；P8-47：舊 177.6／237.5（酚 OH 2.83 mol/kg，修正 ＋5.2 °C）
    j = _phenol_estimate(_comps(ORTHO_CRESOL_NOVOLAC))
    e = j["onsetEstimate"]
    assert e["onsetC"] == pytest.approx(203.9, abs=0.5) and e["t95C"] == pytest.approx(271.5, abs=0.5) and e["orthoShare"] == 1.0  # P8-47：舊 194.8／259.6（酚 OH 2.50 mol/kg，修正 ＋9.1 °C）
    assert j["orthoPhenol"]["y"] == 1.0


def test_b_formulation_user_dsc_replaces_table_value_and_skips_ortho() -> None:
    j = _phenol_estimate(_comps(ORTHO_CRESOL_NOVOLAC), dscOnset={"ruleId": "epoxy+phenol", "onsetC": 200, "rateKMin": 10})
    e = j["onsetEstimate"]
    assert e["onsetC"] == pytest.approx(151.9, abs=0.5) and e["t95C"] == pytest.approx(204.8, abs=0.5) and e["pmC"] == 10.0 and e["userDsc"] is True
    assert e["orthoFactor"] is None and "依你的實測值" in e["notes"]
    # 指定了別的反應：這個反應照表
    other = _phenol_estimate(_comps(ORTHO_CRESOL_NOVOLAC), dscOnset={"ruleId": "epoxy+anhydride", "onsetC": 200, "rateKMin": 10})["onsetEstimate"]
    assert other["userDsc"] is False and other["onsetC"] == pytest.approx(203.9, abs=0.5)  # P8-47：舊 194.8
    # 沒指定反應：第一個有溫度資料的反應（這個配方只有環氧＋酚）
    first = _phenol_estimate(_comps(PHENOL_NOVOLAC), dscOnset={"onsetC": 200, "rateKMin": 10})["onsetEstimate"]
    assert first["userDsc"] is True


def test_b_catalyst_present_skips_ortho_correction() -> None:
    comps = _comps(ORTHO_CRESOL_NOVOLAC, ({"id": "t", "name": "TPP", "category": "Catalyst/Initiator", "canonicalSmiles": TPP, "molarMass": 262.3, "massRel": 1},))
    j = _phenol_estimate(comps)
    assert j["onsetEstimate"]["kind"] == "catalyzed" and j["onsetEstimate"]["orthoFactor"] is None and j["onsetEstimate"]["pmC"] == 20.0


def test_b_dsc_request_validation() -> None:
    body = {"components": _comps(PHENOL_NOVOLAC), "cureTempC": 200}
    assert eng.handle_crosslink_analyze({**body, "dscOnset": {"onsetC": 20, "rateKMin": 10}})[0] == 400
    assert eng.handle_crosslink_analyze({**body, "dscOnset": {"onsetC": 200, "rateKMin": 60}})[0] == 400
    assert eng.handle_crosslink_analyze({**body, "dscOnset": "x"})[0] == 400
    assert eng.handle_crosslink_analyze({**body, "dscOnset": {"onsetC": 200, "rateKMin": 10}})[0] == 200


def test_b_ortho_share_by_site_counting_and_oh_moles() -> None:
    from moleform_core import crosslink as cl

    def share(components: list[dict]) -> float | None:
        fg = cl.load_functional_groups()
        analyses = [cl.analyze_component(c, fg) for c in components]
        r = cl.ortho_blocked_share(components, analyses)
        return None if r is None else r["y"]

    assert share(_comps(PHENOL_NOVOLAC)) == 0.0 and share(_comps(ORTHO_CRESOL_NOVOLAC)) == 1.0
    assert share([{"id": "b", "name": "BPA", "category": "Resin", "canonicalSmiles": BPA, "molarMass": 228.3, "massRel": 1}]) == 0.0
    # 兩種酚（各 1 個 OH／單元）：苯酚酚醛（y 0）與鄰甲酚酚醛（y 1），依 OH 莫耳數：質量相同、單元質量 106.1 與 120.15 → 鄰甲酚占 106.1/(106.1+120.15)... 用聚合度相同的設定核對
    a = {"id": "a", "name": "A", "category": "Resin", "canonicalSmiles": PHENOL_NOVOLAC, "polymer": {"mnInput": 1061.0}, "massRel": 10}
    b = {"id": "b", "name": "B", "category": "Resin", "canonicalSmiles": ORTHO_CRESOL_NOVOLAC, "polymer": {"mnInput": 1201.5}, "massRel": 10}
    y = share([a, b])
    assert y is not None and 0.0 < y < 1.0
    # 缺質量時，多種酚算不出比例（不修正）；只有一種酚時不需要質量
    no_mass = [{k: v for k, v in c.items() if k != "massRel"} for c in (a, b)]
    assert share(no_mass) is None
    assert share([{k: v for k, v in b.items() if k != "massRel"}]) == 1.0
    assert share([{"id": "e", "name": "DGEBA", "category": "Resin", "canonicalSmiles": DGEBA, "molarMass": 340.41}]) is None  # 沒有酚 OH


def test_b_ortho_substituents_count_links_and_bridges() -> None:
    from rdkit import Chem

    from moleform_core import crosslink as cl

    def blocked(smiles: str) -> tuple[int, int]:
        mol = Chem.MolFromSmiles(smiles)
        fg = cl.load_functional_groups()
        sites = cl.find_group_sites(mol, fg, True)
        return cl._phenol_oh_counts(mol, sites)

    assert blocked("[*:1]Cc1cc([*:2])ccc1O") == (1, 0)  # 只有一側有 CH2 橋
    assert blocked("[*:1]Cc1cc([*:2])cc(C)c1O") == (1, 1)  # 橋與甲基
    assert blocked("[*:1]c1cc(C)cc(C)c1O") == (1, 1)  # 連接點 * 也算取代
    assert blocked("Oc1ccccc1") == (1, 0) and blocked("Cc1cccc(C)c1O") == (1, 1)
    assert blocked("Oc1ccc2ccccc2c1") == (1, 0)  # 2-萘酚：鄰位之一是 CH、另一個是稠環共用碳——只有一側有 H


# ======================================================================= C：分解溫度


def _anchor_rows() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    with open(os.path.join(DATA, "td_phenolic_literature.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["use"], []).append(float(r["td5_c"]))
    return out


def test_c_anchors_are_recomputed_from_the_table() -> None:
    rows = _anchor_rows()
    assert sum(rows["anchor_neat"]) / len(rows["anchor_neat"]) == pytest.approx(265.3, abs=0.05) and tp.phenolic_anchor_c() == 265.0
    assert sum(rows["anchor_cured"]) / len(rows["anchor_cured"]) == pytest.approx(357.8, abs=0.06) and tp.cured_anchor_c() == 358.0
    assert len(rows["anchor_neat"]) == 3 and len(rows["anchor_cured"]) == 4


def test_c1_public_measured_pmma_and_rewritings() -> None:
    for smiles in (PMMA, "*CC(*)(C)C(=O)OC", "*C(C)(C(=O)OC)C*", "[*:2]C(C)(C(=O)OC)C[*:1]"):  # 換連接點寫法、換切點、換對應編號
        q = tp.td_level_for_spec({"smiles": smiles}, 95)
        assert q["value"] - K == pytest.approx(354.0, abs=1e-9) and q["method"] == "publicMeasured" and q["uncertainty"]["value"] == 15.0
        assert tp.td_level_for_spec({"smiles": smiles}, 50)["value"] - K == pytest.approx(383.0, abs=1e-9)


def test_c1_other_levels_follow_the_original_steps() -> None:
    from moleform_core import fill_p8_10 as fill

    t0 = fill.resolve_temperature("td", {"smiles": PMMA})["value"]
    orig = td_mod.td_levels(t0)
    q = tp.td_level_for_spec({"smiles": PMMA}, 99)
    assert q["value"] == pytest.approx(354.0 + K + (orig[99] - orig[95]))
    assert tp.td_level_for_spec({"smiles": PMMA}, 98)["value"] == pytest.approx(354.0 + K + (orig[98] - orig[95]))
    ratio = (orig[90] - orig[95]) / (orig[50] - orig[95])
    assert tp.td_level_for_spec({"smiles": PMMA}, 90)["value"] == pytest.approx(354.0 + K + ratio * (383.0 - 354.0))
    assert q["t0K"] == pytest.approx(t0)  # 起點仍是書的 Td,1/2


def test_c1_copolymer_and_unlisted_structure_use_the_original_path() -> None:
    q = tp.td_level_for_spec({"smiles": PMMA, "units": [{"smiles": PMMA, "fraction": 50}, {"smiles": "*CC(*)c1ccccc1", "fraction": 50}], "fractionBasis": "mol"}, 95)
    assert q["method"] in ("book", "newMethod")
    q = tp.td_level_for_spec({"smiles": "[*:1]CC([*:2])(C)C(=O)OCC"}, 95)  # PEMA：表裡沒有
    assert q["method"] in ("book", "newMethod")


def test_c1_handle_td_reports_public_values() -> None:
    code, body = eng.handle_td({"smiles": PMMA})
    assert code == 200 and body["quantity"]["value"] - K == pytest.approx(354.0) and body["method"] == "publicMeasured"
    assert body["quantity"]["methodId"] == "td.public_measured" and body["quantity"]["status"] == "literature"
    assert "公開實測值" in body["methodNote"]


def test_c2_single_phenolic_resin_is_265() -> None:
    for smiles in (PHENOL_NOVOLAC, ORTHO_CRESOL_NOVOLAC, NAPHTHOL_NOVOLAC):
        q = tp.td_level_for_spec({"smiles": smiles}, 95)
        assert q["value"] - K == pytest.approx(265.0, abs=0.01) and q["method"] == "phenolicPublic" and q["uncertainty"]["value"] == 50.0
        levels = q["levels"]
        assert levels["95"]["tdC"] == pytest.approx(265.0, abs=0.01)
        assert levels["99"]["tdC"] < levels["98"]["tdC"] < levels["95"]["tdC"] < levels["90"]["tdC"] < levels["50"]["tdC"]
        # 其他等級＝反求 T₀ 後用原算法
        t0 = q["t0K"]
        assert td_mod.td_at_level(t0, 95) == pytest.approx(265.0 + K, abs=0.01)
        assert levels["50"]["tdK"] == pytest.approx(td_mod.td_at_level(t0, 50), abs=0.01)
    assert "會成炭" in tp.td_level_for_spec({"smiles": PHENOL_NOVOLAC}, 50)["note"]


def test_c2_not_for_epoxy_novolac_or_non_novolac() -> None:
    assert tp.td_level_for_spec({"smiles": ECN_UNIT}, 95)["method"] in ("book", "newMethod")  # 含縮水甘油基
    assert tp.td_level_for_spec({"smiles": "[*:1]CC([*:2])c1ccc(O)cc1"}, 95)["method"] in ("book", "newMethod")  # 連接點都在 sp3


def test_c1_c2_endpoint_methods_have_catalog_ids() -> None:
    code, body = eng.handle_td({"smiles": PHENOL_NOVOLAC})
    assert code == 200 and body["quantity"]["methodId"] == "td.phenolic_public" and body["quantity"]["value"] - K == pytest.approx(265.0, abs=0.01)


def _epoxy_phenol_result(epoxy_mass: float, phenol_mass: float = 30.0, tpp: bool = False) -> tuple[dict, dict, dict]:
    comps = [
        {"id": "e", "name": "DGEBA", "category": "Resin", "canonicalSmiles": DGEBA, "molarMass": 340.41, "massRel": epoxy_mass},
        {"id": "p", "name": "酚醛", "category": "Resin", "canonicalSmiles": PHENOL_NOVOLAC, "polymer": {"mnInput": 1000.0}, "massRel": phenol_mass},
    ]
    result = analyze_crosslink(comps, cure_temp_c=200)
    solid = {"unit": "g", "components": [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["canonicalSmiles"], "category": c["category"], "amount": c["massRel"],
                                          **({"polymer": c["polymer"]} if "polymer" in c else {})} for c in comps]}
    wt = {"e": epoxy_mass / (epoxy_mass + phenol_mass) * 100, "p": phenol_mass / (epoxy_mass + phenol_mass) * 100}
    return result, solid, wt


def test_c3_cured_row_only_when_epoxy_participates_and_is_20_wt_percent() -> None:
    result, solid, wt = _epoxy_phenol_result(70.0)
    d = cp.compute_td_cured(result, solid, wt, 95)
    assert d["status"] == "ok" and d["tdC"] == pytest.approx(354.90, abs=0.01) and d["uncertainty"]["value"] == 50.0  # P8-47：舊 358／± 30（環氧連接 4.11 mol/kg，修正 −3.1 °C）
    assert d["levels"]["95"]["tdC"] == pytest.approx(354.90, abs=0.01) and d["epoxyWtPct"] == pytest.approx(70.0)
    assert cp.compute_td_cured(result, solid, wt, 50)["tdC"] > d["tdC"]
    edge = _epoxy_phenol_result(20.0, 80.0)  # 剛好 20 wt%
    assert cp.compute_td_cured(*edge, 95)["status"] == "ok"
    low = _epoxy_phenol_result(19.0, 81.0)
    out = cp.compute_td_cured(*low, 95)
    assert out["status"] == "none" and "低於 20" in out["reason"]
    no_epoxy = analyze_crosslink([{"id": "p", "name": "酚醛", "category": "Resin", "canonicalSmiles": PHENOL_NOVOLAC, "polymer": {"mnInput": 1000.0}}], cure_temp_c=200)
    assert cp.compute_td_cured(no_epoxy, {"unit": "g", "components": []}, {"p": 100.0}, 95)["status"] == "none"
    assert cp.compute_td_cured(result, solid, None, 95)["status"] == "none"


def test_c3_tg_inf_warning_uses_the_cured_value() -> None:
    cured = {"status": "ok", "name": cp.CURED_TD_NAME, "tdK": 358.0 + K, "tdC": 358.0, "uncertainty": {"value": 30.0, "unit": "K"}, "method": "curedEpoxy"}
    solid = [{"id": "pmma", "name": "pmma", "category": "Resin", "canonicalSmiles": PMMA, "polymer": {"mnInput": 3000}}]
    tg = lambda high: {"status": "predicted", "low": {"tgK": high - 10}, "high": {"tgK": high}}  # noqa: E731
    old = cp.compute_td_comparison(solid, tg(700.0), 95)
    assert old["lowest"]["name"] == "pmma" and "cured" not in old
    new = cp.compute_td_comparison(solid, tg(700.0), 95, cured)
    assert new["lowest"]["name"] == cp.CURED_TD_NAME and new["warning"]["status"] == "triggered" and new["cured"]["tdC"] == 358.0
    assert cp.compute_td_comparison(solid, tg(620.0), 95, cured)["warning"]["status"] == "near"  # 631.15 − 30 ≤ 620
    assert cp.compute_td_comparison(solid, tg(580.0), 95, cured)["warning"]["status"] == "clear"
    assert cp.compute_td_comparison(solid, tg(700.0), 95, {"status": "none", "reason": "x"})["lowest"]["name"] == "pmma"  # 沒有「固化後」值：照舊


def test_c3_cure_prediction_carries_td_cured() -> None:
    result, solid, wt = _epoxy_phenol_result(70.0)
    out = cp.compute_cure_prediction(result, solid, wt, {"e": 340.41, "p": 1000.0}, 150.0, td_level=95)
    assert out["tdCured"]["status"] == "ok" and out["tdCured"]["tdC"] == pytest.approx(354.90, abs=0.01)  # P8-47：舊 358
    if out["supported"]:
        assert out["td"]["cured"]["tdC"] == pytest.approx(354.90, abs=0.01)
