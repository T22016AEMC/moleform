"""任務 P10-1（1.1.0）：環氧＋一級與二級脂肪胺（DETA、TETA、TEPA、AEP，或兩個成分各帶一種胺）的凝膠點、Mc、完全固化 Tg。
只檢查程式有沒有照任務卡算（D17）；預期值是任務卡第三節的數字；只用公開代表結構（D75）。容許：Tg ±0.5 °C，凝膠點 ±0.0005，Mc ±0.5。"""

from __future__ import annotations

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

import moleform_engine as eng
from moleform_core import cured_segment as cs
from moleform_core import layer1 as l1
from moleform_core.crosslink import analyze_crosslink

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
DGEBF = "c1cc(OCC2CO2)ccc1Cc1ccc(OCC2CO2)cc1"
DETA = "NCCNCCN"
IPDA = "CC1(C)CC(N)CC(C)(CN)C1"
DDM = "Nc1ccc(Cc2ccc(N)cc2)cc1"
PIPERAZINE = "C1CNCCN1"
PMMA = "*CC(*)(C)C(=O)OC"
BPA = "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"


def _mw(smiles: str) -> float:
    return Descriptors.MolWt(Chem.MolFromSmiles(smiles))


def _body(components: list[tuple[str, str, float]], mn: dict[str, float] | None = None, cure_temp_c: float | None = None, user_dsc: dict | None = None) -> dict:
    """components：(名稱＝id, SMILES, 質量份)。"""
    total = sum(a for _, _, a in components)
    solid = [{"id": n, "name": n, "canonicalSmiles": s, "category": "Resin", "amount": a} for n, s, a in components]
    molar = {n: _mw(s) for n, s, _ in components if "*" not in s}
    result = analyze_crosslink([{**c, **({"molarMass": molar[c["id"]]} if c["id"] in molar else {})} for c in solid], cure_temp_c=cure_temp_c, cure_time_min=60.0, user_dsc=user_dsc)
    body = {"result": result, "solid": {"unit": "wt", "components": solid}, "wtPct": {n: a / total * 100 for n, _, a in components}, "mn": {**molar, **(mn or {})}}
    if cure_temp_c is not None:
        body["cureTempC"] = cure_temp_c
    return body


def _cure(*args, **kw) -> dict:
    code, out = eng.handle_crosslink_cure(_body(*args, **kw))
    assert code == 200
    return out


def _range(out: dict) -> tuple[float, float]:
    assert out["supported"] is True and out["tgInf"]["status"] == "predicted", out.get("reason") or out["tgInf"]
    return out["tgInf"]["low"]["tgC"], out["tgInf"]["high"]["tgC"]


def _gel(out: dict) -> float:
    return out["mCrl"]["layer1"]["gelConversion"]


# 名稱: (SMILES, N–H 總數, 理想凝膠轉化率, Mc, 完全固化 Tg 下限, 上限)；當量配比
TABLE = {
    "DETA": (DETA, 5, 0.5000, 636.1, 119.6, 140.0),
    "TETA": ("NCCNCCNCCN", 6, 0.4472, 583.7, 114.5, 136.7),
    "TEPA": ("NCCNCCNCCNCCN", 7, 0.4082, 552.3, 110.0, 133.5),
    "AEP": ("NCCN1CCNCC1", 3, 0.7071, 1279.7, 107.6, 117.8),
}


@pytest.mark.parametrize("name", TABLE)
def test_stoichiometric_table(name: str) -> None:
    smiles, f, gel, mc, low, high = TABLE[name]
    out = _cure([("DGEBA", DGEBA, 100.0), (name, smiles, 100.0 * 2 / _mw(DGEBA) * _mw(smiles) / f)])
    assert _range(out) == (pytest.approx(low, abs=0.5), pytest.approx(high, abs=0.5))
    assert _gel(out) == pytest.approx(gel, abs=0.0005) and _gel(out) == pytest.approx((f - 1) ** -0.5, abs=1e-6)
    assert out["mCrl"]["value"] == pytest.approx(mc, abs=0.5)
    assert out["mCrl"]["layer1"]["ratioText"] == "環氧基 : 脂肪胺（一級＋二級） = 1 : 1"
    assert out["ruleIds"] == list(l1.MERGED_AMINE_RULES)
    assert out["tgInf"]["uncertainty"]["value"] == pytest.approx(15.0)
    assert out["shrinkage"]["status"] == "predicted"


def test_prepare_endpoint_sums_nh() -> None:
    b = _body([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 12.12)])
    code, out = eng.handle_crosslink_prepare({"result": b["result"], "solid": b["solid"], "wtPct": b["wtPct"]})
    assert code == 200 and out["supported"] is True and out["ruleIds"] == list(l1.MERGED_AMINE_RULES)
    assert [(c["id"], c["side"], c["groupsPerMolecule"]) for c in out["setup"]["components"]] == [("DGEBA", "A", 2), ("DETA", "B", 5)]


def test_two_components_one_kind_of_amine_each() -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("乙二胺", "NCCN", 4.4), ("哌嗪", PIPERAZINE, 12.6)])
    assert _range(out) == (pytest.approx(111.8, abs=0.5), pytest.approx(119.8, abs=0.5))
    assert _gel(out) == pytest.approx(0.7083, abs=0.0005)
    assert [s["hardener"] for s in out["networkBase"]["segments"]] == ["乙二胺", "哌嗪"]


def test_with_primary_only_hardener() -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 6.06), ("IPDA", IPDA, 12.5)])
    assert _range(out) == (pytest.approx(141.2, abs=0.5), pytest.approx(158.9, abs=0.5))
    assert _gel(out) == pytest.approx(0.5346, abs=0.0005)


def test_two_epoxies_do_not_double_count_nh() -> None:
    comps = [("DGEBA", DGEBA, 50.0), ("DGEBF", DGEBF, 50.0), ("DETA", DETA, 12.67)]
    out = _cure(comps)
    assert _range(out) == (pytest.approx(121.9, abs=0.5), pytest.approx(143.1, abs=0.5))
    assert _gel(out) == pytest.approx(0.5001, abs=0.0005)
    b = _body(comps)
    prep = l1.prepare_layer1(b["result"], b["solid"]["components"], "wt", b["wtPct"])
    assert {c["id"]: c["groupsPerMolecule"] for c in prep["setup"]["components"]} == {"DGEBA": 2, "DGEBF": 2, "DETA": 5}


def test_non_reacting_polymer_is_mixed_in() -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 12.12), ("PMMA", PMMA, 20.0)], mn={"PMMA": 25000.0})
    assert _range(out) == (pytest.approx(116.8, abs=0.5), pytest.approx(134.1, abs=0.5))


def test_half_of_the_hardener() -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 6.06)])
    assert _range(out) == (pytest.approx(64.5, abs=0.5), pytest.approx(66.6, abs=0.5))
    assert out["mCrl"]["layer1"]["ratioText"].endswith("1 : 0.5")


def test_other_writing_and_component_order_give_the_same_result() -> None:
    a = _cure([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 12.12)])
    b = _cure([("DETA", "C(CNCCN)N", 12.12), ("DGEBA", DGEBA, 100.0)])
    assert _range(a) == pytest.approx(_range(b), abs=1e-6) and _gel(a) == pytest.approx(_gel(b), abs=1e-9)


def test_primary_only_and_secondary_only_are_unchanged() -> None:
    eda = _cure([("DGEBA", DGEBA, 100.0), ("乙二胺", "NCCN", 8.83)])
    assert "ruleIds" not in eda and eda["mCrl"]["layer1"]["ratioText"].startswith("環氧基 : 一級脂肪胺")
    assert _range(eda) == (pytest.approx(128.3, abs=0.5), pytest.approx(145.8, abs=0.5))
    pip = _cure([("DGEBA", DGEBA, 100.0), ("哌嗪", PIPERAZINE, 25.3)])
    assert "ruleIds" not in pip and pip["tgInf"]["status"] == "missing"  # 每分子只有 2 個 N–H，只會變長鏈


@pytest.mark.parametrize("extra", [("DDM", DDM, 14.0), ("雙酚 A", BPA, 14.0)])
def test_other_rule_mixtures_stay_unsupported(extra: tuple[str, str, float]) -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("DETA", DETA, 6.0), extra])
    assert out["supported"] is False and out["reason"] == l1.MESSAGE_MULTI_RULE


def test_anhydride_stays_unsupported() -> None:
    out = _cure([("DGEBA", DGEBA, 100.0), ("HHPA", "O=C1OC(=O)C2CCCCC12", 90.0)])
    assert out["supported"] is False and "酸酐" in out["reason"]


def test_kinetics_needs_activation_energy_then_uses_user_dsc() -> None:
    comps = [("DGEBA", DGEBA, 100.0), ("DETA", DETA, 12.12)]
    k = _cure(comps, cure_temp_c=100.0)["kinetics"]
    assert k["status"] == "missing" and k["needs"] == "ea"
    for rule in l1.MERGED_AMINE_RULES:  # 實測 DSC 填在哪一條規則都要用得到
        dsc = {"ruleId": rule, "onsetC": 60.0, "rateKMin": 5.0, "onsetC2": 78.0, "rateKMin2": 20.0}
        k = _cure(comps, cure_temp_c=100.0, user_dsc=dsc)["kinetics"]
        assert k["status"] == "ok" and k["userDsc"] is True and k["onlyMainNote"] is None, (rule, k)


def test_segment_units_of_deta() -> None:
    units = cs.segment_units(DETA, cs.MIXED_AMINE)
    assert len(units) == 2 and all(u.count("*") == 2 for u in units)
    assert cs.segment_units("NCCN", cs.MIXED_AMINE) == cs.segment_units("NCCN", "amine.primary.aliphatic")
    assert cs.segment_units(PIPERAZINE, cs.MIXED_AMINE) == cs.segment_units(PIPERAZINE, "amine.secondary.aliphatic")
