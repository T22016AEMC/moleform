"""任務 P8-9：SP2008 基團貢獻 HSP（式 24–28、Table 3–6）與 D77 的使用順序。"""

from __future__ import annotations

import math

import pytest
from rdkit import Chem

import moleform_engine as eng
from moleform_core import fill_p8_10 as fill
from moleform_core import hsp_sp2008 as sp
from moleform_core import similar_structure as ss
from moleform_core import method_resolve as mr
from moleform_core import property_methods as pm

HEXANAL = "CCCCCC=O"
ALIZARIN = "O=C1c2ccccc2C(=O)c2c(O)c(O)ccc12"
PAA = "O=C(Nc1ccc(Oc2ccc(N*)cc2)cc1)c1cc(C(=O)O)c(C(*)=O)cc1C(=O)O"  # PMDA–ODA 聚醯胺酸（公開代表結構）


def test_table_loads_with_page_and_table_numbers() -> None:
    t = sp.load_groups()
    assert [len(t[k]) for k in ("T3", "T4", "T5", "T6")] == [76, 37, 43, 11]
    keys3 = {g.key for g in t["T3"]}
    assert {g.key for g in t["T4"]} >= {g.key for g in t["T6"]}
    # Table 5 只有三列（ACCH<、CHNH、CCl2F）不在 Table 3，切分不使用
    assert {g.key for g in t["T5"]} - keys3 == {"ACCH", "CHNH", "CCl2F"}


def test_example_1_hexanal_tables_7_to_10() -> None:
    """論文 Table 7–9：1-己醛 δd 15.8411、δp 7.9654、δhb 5.7191（一階近似，W ＝ 0）。"""
    r = sp.compute(HEXANAL)
    assert r["first"] == {"CH3": 1, "CH2": 4, "CHO_ald": 1} and r["second"] == {} and r["W"] == 0
    assert r["values"]["d"] == pytest.approx(15.8411, abs=1e-4)
    assert r["values"]["p"] == pytest.approx(7.9654, abs=1e-4)
    assert r["values"]["hb"] == pytest.approx(5.7191, abs=1e-4)


def test_example_2_alizarin_tables_11_to_16() -> None:
    """論文 2.4.2：茜素 δd 20.96、δp 11.33、δhb 22.02（二階近似，W ＝ 1；Ccyclic=O × 2）。"""
    r = sp.compute(ALIZARIN)
    assert r["first"] == {"ACH": 6, "AC": 4, "ACOH": 2, "C=O_ex": 2} and r["second"] == {"2_CcycO": 2} and r["W"] == 1
    assert round(r["values"]["d"], 2) == 20.96
    assert round(r["values"]["p"], 2) == 11.33
    assert round(r["values"]["hb"], 2) == 22.02
    # 一階近似（論文 Table 11、13、15）：21.5535、10.4308、22.9753
    first = {c: sum(n * next(g.values[c] for g in sp.load_groups()["T3"] if g.key == k) for k, n in r["first"].items()) + sp.CONST[c] for c in sp.COMPONENTS}
    assert first["d"] == pytest.approx(21.5535, abs=1e-4) and first["p"] == pytest.approx(10.4308, abs=1e-4) and first["hb"] == pytest.approx(22.9753, abs=1e-4)
    assert r["values"]["total"] == pytest.approx(math.sqrt(sum(r["values"][c] ** 2 for c in sp.COMPONENTS)))


@pytest.mark.parametrize("table", ["T3", "T4"])
def test_every_group_hits_its_positive_and_not_its_negative(table: str) -> None:
    """D22：每個基團的正例在切分後含該基團、反例不含。"""
    for g in sp.load_groups()[table]:
        for smi in g.positives:
            f = sp.fragment(Chem.MolFromSmiles(smi))
            got = f["first"] if table == "T3" else f["second"]
            assert got.get(g.key, 0) > 0, (g.id, g.name, "應命中", smi, got)
        for smi in g.negatives:
            f = sp.fragment(Chem.MolFromSmiles(smi))
            got = f["first"] if table == "T3" else f["second"]
            assert got.get(g.key, 0) == 0, (g.id, g.name, "不應命中", smi, got)


def test_low_value_equations_27_28() -> None:
    """δp 算出小於 3 時改用式 27 與 Table 5：甲苯 Σ(Table 3) δp ＝ 5·(−0.5303) ＋ (−0.5705) ＋ 7.3548 ＝ 4.13（> 3，不改）；
    正己烷 δp ＝ 2·(−1.6448) ＋ 4·(−0.3045) ＋ 7.3548 ＝ 2.8472（< 3）→ 式 27：2·(−0.72412) ＋ 4·(−0.14030) ＋ 2.7467。"""
    r = sp.compute("CCCCCC")
    assert r["values"]["p"] == pytest.approx(2 * -0.72412 + 4 * -0.14030 + 2.7467)
    assert "式 27" in r["equations"]["p"]
    t = sp.compute("Cc1ccccc1")
    assert t["values"]["p"] == pytest.approx(5 * -0.5303 - 0.5705 + 7.3548) and "式 25" in t["equations"]["p"]


def test_repeat_unit_is_trimer_minus_dimer() -> None:
    """聚苯乙烯單元：三單元 − 兩單元 ＝ ACH 5、AC 1、CH2 1、CH 1，再加一次常數。"""
    r = sp.compute("*CC(*)c1ccccc1")
    assert r["kind"] == "repeat-unit" and r["first"] == {"ACH": 5, "AC": 1, "CH2": 1, "CH": 1}
    d = 5 * 0.1105 + 0.8446 - 0.0269 + 0.6450 + 17.3231
    assert r["values"]["d"] == pytest.approx(d)


def test_uncovered_atoms_are_reported() -> None:
    r = sp.compute("*[Si](C)(C)O*")
    assert r["status"] == "missing" and "Si" in r["reason"]


def test_only_delta_d_missing_uses_refractive_index_rule() -> None:
    """使用者 2026-12-11 決定：SP2008 只缺 δD（NH 印 ***）時，δD 由折射率換算；δP、δH 照用 SP2008；總 δ 照算。"""
    u = mr.sp2008_unit(PAA)
    s = sp.compute(PAA)
    assert s["values"]["d"] is None and u["status"] == "ok" and u["dFromN"] is not None
    assert u["values"]["p"] == s["values"]["p"] and u["values"]["hb"] == s["values"]["hb"]
    assert u["values"]["d"] == pytest.approx(pm.delta_d_from_n(PAA)["value"])
    r = mr.resolve_hsp(PAA, {"smiles": PAA})
    assert r["method"] == "sp2008" and r["quantities"]["delta"]["value"] == pytest.approx((math.sqrt(sum(u["values"][c] ** 2 for c in ("d", "p", "hb"))) + ss.predict("solubility_parameter", ss.fixed_writing(PAA), fill.similar_feats(ss.fixed_writing(PAA)))) / 2)  # 任務 P8-51：總 δ ＝（原本的總 δ ＋ 相似結構預測）÷ 2
    assert "折射率" in r["quantities"]["deltaD"]["source"] and r["quantities"]["deltaD"]["uncertainty"]["value"] == pytest.approx(1.33)


def test_order_small_literature_then_sp2008_polymer_table_book_sp2008() -> None:
    assert mr.resolve_hsp("CCOC(C)=O", {"smiles": "CCOC(C)=O"})["method"] == "literature"  # 溶劑資料表
    r = mr.resolve_hsp("CCCCCCC(=O)OC", {"smiles": "CCCCCCC(=O)OC"})  # 不在資料表的小分子
    assert r["method"] == "sp2008" and r["quantities"]["deltaP"]["uncertainty"]["n"] == 85
    assert mr.resolve_hsp("*CC(*)c1ccccc1", {"smiles": "*CC(*)c1ccccc1"})["method"] == "table7.8"
    pet = "*CCOC(=O)c1ccc(cc1)C(=O)O*"
    assert mr.resolve_hsp(pet, {"smiles": pet})["method"] == "book"
    nov = "*c1cc(C*)c(O)cc1"
    r = mr.resolve_hsp(nov, {"smiles": nov})
    assert r["method"] == "sp2008" and r["quantities"]["deltaD"]["uncertainty"]["n"] == 8


def test_solubility_uses_sp2008_for_polymer_outside_book() -> None:
    code, body = eng.handle_solubility({"smiles": PAA, "solvents": [{"solventId": "nmp", "amount": 1}]})
    assert code == 200 and body["polymer"]["method"] == "sp2008"
    assert body["ra"]["value"] is not None and body["red"]["value"] is not None and body["chi"]["value"] is not None


def test_xtb_path_three_cases(tmp_path) -> None:
    """任務 P8-9：xtb 路徑「空白」「找不到檔案」「找得到但不是 xtb」三種情況都不啟用，並說明原因。"""
    assert pm.set_xtb_path("")["message"].startswith("未設定 xtb")
    assert pm.set_xtb_path(str(tmp_path / "no-xtb.exe"))["message"].startswith("找不到這個檔案")
    fake = tmp_path / "fake.txt"
    fake.write_text("not xtb", encoding="utf-8")
    r = pm.set_xtb_path(str(fake))
    assert r["enabled"] is False and "不是 xtb" in r["message"]
    assert pm.xtb_enabled() is False
