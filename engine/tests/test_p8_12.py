"""任務 P8-12：套用審核結果、分子內環化不算網路形成、小分子介電常數檢驗組擴充。
測試檢查資料與程式有沒有照任務卡做（D17），不檢查化學數值是否正確。"""

from __future__ import annotations

import csv
import io
import os

import pytest

import moleform_engine as eng
from moleform_core import fill_p8_10 as fill
from moleform_core import property_methods as pm
from moleform_core import solvents as sv
from moleform_core.crosslink import load_reaction_rules

R = eng.POST_ROUTES
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src", "data")
PAA = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
AUDIT = "Claude 2026-12-14 審核（使用者委託）"


def _rows(name: str) -> list[dict[str, str]]:
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(io.StringIO(f.read())))


# ---------------------------------------------------------------- 第 1–3 點：審核狀態


def test_hansen_a2_all_approved_and_ptfe_note():
    rows = _rows("hsp_polymers_hansen_a2.csv")
    assert len(rows) == 18 and all(r["review_status"] == "approved" and AUDIT in r["備註"] for r in rows)
    ptfe = next(r for r in rows if r["id"] == "HA2-154")
    assert "此值是化學抗性資料的關聯，不是溶解度資料" in ptfe["備註"]


def test_polymer_measured_all_approved_and_six_still_not_adopted():
    rows = _rows("polymer_measured_p8_10.csv")
    assert len(rows) == 350 and all(r["review_status"] == "approved" and AUDIT in r["出處"] for r in rows)
    assert sum(1 for r in rows if r["採用"] == "否") == 6


def test_solvent_melting_point_and_surface_tension_rows_approved():
    rows = _rows("solvents.csv")
    for prop, n in (("melting_point", 23), ("surface_tension_d", 5), ("surface_tension_p", 5)):
        sel = [r for r in rows if r["property"] == prop]
        assert len(sel) == n and all(r["review_status"] == "approved" and AUDIT in r["notes"] for r in sel), prop
    st = [r for r in rows if r["property"] == "surface_tension"]
    approved = [r for r in st if r["review_status"] == "approved"]
    # P8-13（第 1、2 點）：PGMEA、PGME 也改為 approved；只剩環戊酮、DMSO 仍是 pending
    assert len(approved) == 21 and all(AUDIT in r["notes"] for r in approved)
    assert {r["solvent_id"] for r in st if r["review_status"] == "pending"} == {"cyclopentanone", "dmso"}


def test_cyclohexanone_melting_point_is_minus_47():
    v = sv.get_solvent("cyclohexanone").pick("melting_point")
    assert v.value == -47 and "Sigma-Aldrich" in v.source and "−16.4、−26、−31、−47" in v.notes


# ---------------------------------------------------------------- 第 4 點：補總表面張力


@pytest.mark.parametrize("sid,temp,status", [("pgmea", 20, "approved"), ("pgme", 25, "approved"), ("cyclopentanone", 25, "pending"), ("dmso", 20, "pending")])
def test_missing_total_surface_tension_filled_with_source_and_temperature(sid, temp, status):
    v = sv.get_solvent(sid).pick("surface_tension", temp)
    assert v is not None and v.temperature_c == temp and v.review_status == status  # P8-13：PGMEA、PGME 改 approved
    assert v.source and v.source_detail and ("P8-12" in v.notes or "P8-13" in v.notes)


def test_dmso_surface_tension_matches_jasper_and_components():
    s = sv.get_solvent("dmso")
    total = s.pick("surface_tension", 20).value
    assert total == pytest.approx(43.54)
    assert total == pytest.approx(s.pick("surface_tension_d", 20).value + s.pick("surface_tension_p", 20).value, rel=0.02)


# ---------------------------------------------------------------- 第 5 點：分子內環化不算網路形成


def test_intramolecular_rules_are_the_ones_labelled_intramolecular():
    """前端用 reactionLabel 含「分子內」判斷分子內環化（src/ui/engine/crosslinkEngine.ts）：資料表裡只有這兩條規則的反應類型寫「分子內」。"""
    intra = sorted(r["id"] for r in load_reaction_rules() if "分子內" in r["reaction_type"])
    assert intra == ["pbo.cyclization", "polyamic.imidization"]


def test_polyamic_acid_pair_is_intramolecular_and_judgement_unchanged():
    comps = [{"id": "p", "name": "PAA", "category": "Resin", "canonicalSmiles": PAA}]
    code, body = R["/crosslink/analyze"]({"components": comps})
    assert code == 200
    pairs = body["pairs"]
    assert [p["ruleId"] for p in pairs] == ["polyamic.imidization"]  # 反應判定本身沒有改
    assert "分子內" in pairs[0]["reactionLabel"]


def test_polyamic_acid_tm_decided_by_decomposition_rule_not_network_resin():
    code, body = R["/tm"]({"smiles": PAA})  # 前端不再送 networkResin
    assert code == 200
    tm = body["quantity"]["value"]
    td = R["/td"]({"smiles": PAA})[1]["quantity"]["t0K"]  # 可結晶判斷用起點 Td,1/2（任務 P8-40：quantity 是 TdX）
    verdict = body["crystallizable"]["verdict"]
    if tm is not None and tm >= td:
        assert verdict == "no" and body["crystallizable"]["rule"] == "decomposes-before-melting"
    else:
        assert verdict == "yes" and tm is not None and tm < td
    # 分子間才算網路形成：旗標為 true 時照舊判為不能結晶
    assert fill.crystallizable({"smiles": PAA}, None, None, 650.0, 731.0, True)["rule"] == "network-resin"


# ---------------------------------------------------------------- 第 7 點：介電常數檢驗組擴充


def test_new_dielectric_rows_have_source_temperature_and_pending():
    rows = [r for r in _rows("small_molecule_benchmark.csv") if r["物性"] == "dielectric_constant" and int(r["id"][2:]) > 542]
    assert len(rows) == 49
    for r in rows:
        # P8-13（第 1 點）：49 筆改 approved，出處欄尾寫審核者與日期
        assert r["review_status"] == "approved" and AUDIT in r["出處"] and r["採用"] == "是" and r["溫度（°C）"] and float(r["採用值"]) > 1
    names = [r["名稱"] for r in rows]
    assert len(set(names)) == len(names)


def test_dielectric_segment_counts_and_merge_rule():
    seg = {b: pm.small_dielectric_uncertainty(v, "rdkit") for b, v in (("<4", 3.0), ("4-10", 6.0), (">=10", 30.0))}
    assert (seg["<4"]["n"], seg["4-10"]["n"], seg[">=10"]["n"]) == (41, 18, 18)  # ≥ 10 段只有 6 筆（< 10），併入 4–10 段
    assert seg[">=10"]["value"] == pytest.approx(seg["4-10"]["value"]) and seg["<4"]["value"] < seg["4-10"]["value"]
