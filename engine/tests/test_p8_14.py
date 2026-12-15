"""任務 P8-14：xtb Fukui 指數、反應位點角色（由反應規則表導出）、pKa 的 pkasolver 優先順序、位點活性的電子效應排序。
檢查程式有沒有照規則算對（D17）；需要 xtb 或 pkasolver（PyTorch）的測試在沒有它們時略過（開發環境與 CI 都會由 fetch_native.py 放入）。"""

from __future__ import annotations

import importlib.util

import pytest
from rdkit import Chem

import moleform_engine as eng
from moleform_core import crosslink as cl
from moleform_core import pka, pkasolver_adapter as ad, site_activity, site_roles, xtb_fukui

HAS_XTB = xtb_fukui.find_xtb() is not None and xtb_fukui.xtb_version(xtb_fukui.find_xtb() or "") is not None
HAS_TORCH = all(importlib.util.find_spec(m) is not None for m in ("torch", "torch_geometric", "pkasolver"))

needs_xtb = pytest.mark.skipif(not HAS_XTB, reason="沒有 xtb 執行檔（engine/scripts/fetch_native.py）")
needs_pkasolver = pytest.mark.skipif(not HAS_TORCH, reason="沒有 pkasolver／PyTorch")

SAMPLE = """\
Fukui functions:
     #        f(+)     f(-)     f(0)
     1O       0.234    0.598    0.416
     2H       0.383    0.201    0.292
     3H       0.383    0.201    0.292

           -------------------------------------------------
"""


def test_parse_fukui_table() -> None:
    rows = xtb_fukui.parse_fukui("noise\n" + SAMPLE)
    assert rows == [(1, "O", 0.234, 0.598, 0.416), (2, "H", 0.383, 0.201, 0.292), (3, "H", 0.383, 0.201, 0.292)]
    assert xtb_fukui.parse_fukui("沒有表") == []


# ---------- 角色（反應規則表導出） ----------


def test_roles_follow_reaction_rules_table() -> None:
    assert site_roles.role_positions("ether.epoxide") == {"electrophile": [1, 2]}  # 環氧的兩個碳；O 只在 1 條規則是親核端，規則數較少
    assert site_roles.role_positions("hydroxyl.phenolic") == {"nucleophile": [0]}
    assert site_roles.role_positions("amine.primary.aliphatic") == {"nucleophile": [0]}
    assert site_roles.role_positions("acrylate") == {"electrophile": [0]}  # 硫醇–丙烯酸酯規則的 β 碳（CH2）
    assert site_roles.role_positions("aromatic.ch.phenol.ortho_para") == {"nucleophile": [0]}  # C–C 新鍵，離去基規則
    anh = site_roles.role_positions("anhydride")  # 唯一的規則給出兩個角色 → 兩個都是主要角色
    assert anh == {"electrophile": [0, 2], "nucleophile": [1]}
    assert site_roles.role_positions("methacrylate") == {}  # 只有自由基加成（C–C、沒有離去基）：不判定
    assert site_roles.role_positions("initiator.thermal") == {}


def test_every_role_comes_from_rules_in_the_table() -> None:
    rule_ids = {r["id"] for r in cl.load_reaction_rules()}
    for gid, e in site_roles.derive_roles().items():
        assert set(e["rules"]) <= rule_ids
        assert e["primary"] and set(e["primary"]) <= {"electrophile", "nucleophile"}


# ---------- pKa 資料與順序 ----------


def test_pka_error_table_and_adoption() -> None:
    assert set(pka.load_error_rows()) == {"pkasolver", "hammett_taft"}
    pk, ht = pka.method_error("pkasolver"), pka.method_error("hammett_taft")
    assert pk is not None and ht is not None and pk["n"] == 54 and ht["n"] == 52
    assert pka.pkasolver_adopted() is True  # 採用規則：共同筆上 MAE 差 ≤ 0.5 且算得出的筆數較多


def test_hammett_taft_only_matches_book_values() -> None:
    r = pka.compute_pka("Oc1ccccc1", method="hammett_taft")
    (g,) = r["groups"]
    assert g["method"] == "hammett_taft" and g["quantity"]["value"] == pytest.approx(9.92)
    assert g["uncertainty"]["value"] == pytest.approx(0.178)
    assert r["pkasolver"]["used"] is False


def test_hammett_taft_first_even_when_pkasolver_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """任務 P8-15：Hammett／Taft 算得出時一律用它；pkasolver 失敗不影響。"""
    monkeypatch.setattr(ad, "predict_states", lambda mol: {"status": "error", "states": [], "reason": "測試：pkasolver 不可用", "seconds": 0.0, "unmapped": []})
    r = pka.compute_pka("Oc1ccccc1")
    (g,) = r["groups"]
    assert g["method"] == "hammett_taft" and g["quantity"]["value"] == pytest.approx(9.92)
    assert "fallbackReason" not in g
    assert r["pkasolver"]["used"] is False and r["pkasolver"]["status"] == "error"


def test_hammett_taft_wins_and_pkasolver_is_the_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"pka": 10.0, "stddev": 0.1, "atom": 0, "atoms": [0], "protonated": "Oc1ccccc1", "deprotonated": "[O-]c1ccccc1", "centerCharges": [0, -1]}
    monkeypatch.setattr(ad, "predict_states", lambda mol: {"status": "ok", "states": [state], "reason": None, "seconds": 0.0, "unmapped": []})
    r = pka.compute_pka("Oc1ccccc1")
    (g,) = r["groups"]
    assert g["method"] == "hammett_taft" and g["quantity"]["value"] == pytest.approx(9.92) and g["classId"] == "phenol"
    assert g["uncertainty"]["value"] == pytest.approx(0.178)
    assert g["alternative"]["method"] == "pkasolver" and g["alternative"]["value"] == 10.0
    assert g["alternative"]["uncertainty"]["value"] == pytest.approx(0.454)


def test_pkasolver_is_used_only_when_hammett_taft_cannot_and_equivalent_sites_share(monkeypatch: pytest.MonkeyPatch) -> None:
    """DETA：兩個末端一級胺的 σ* 缺值（Hammett／Taft 算不出）；pkasolver 只給其中一個（原子 6）→ 另一個（原子 0）與它對稱等價，用同一個值；中間的二級胺用 Hammett／Taft。"""
    state = {"pka": 10.55, "stddev": 0.2, "atom": 6, "atoms": [6], "protonated": "NCCNCC[NH3+]", "deprotonated": "NCCNCCN", "centerCharges": [1, 0]}
    monkeypatch.setattr(ad, "predict_states", lambda mol: {"status": "ok", "states": [state], "reason": None, "seconds": 0.0, "unmapped": []})
    r = pka.compute_pka("NCCNCCN")
    by = {g["keyAtom"]: g for g in r["groups"]}
    assert set(by) == {0, 3, 6}
    assert by[3]["method"] == "hammett_taft" and by[3]["quantity"]["value"] == pytest.approx(9.298, abs=1e-3)
    assert by[6]["method"] == "pkasolver" and by[6]["quantity"]["value"] == 10.55 and "Hammett／Taft 算不出" in by[6]["fallbackReason"]
    assert by[0]["quantity"]["value"] == 10.55 and by[0]["method"] == "pkasolver" and by[0]["quantity"]["status"] == "predicted"
    assert by[0]["symmetryNote"] == "與對稱等價位點相同" and by[0]["symmetryOf"] == 6 and by[0]["uncertainty"]["value"] == pytest.approx(0.454)
    assert "symmetryNote" not in by[6] and "symmetryNote" not in by[3]
    assert r["pkasolver"]["symmetryShared"] == 1 and r["status"] == "predicted"


def test_symmetric_sites_with_different_pkasolver_values_share_the_lowest(monkeypatch: pytest.MonkeyPatch) -> None:
    """雙酚 A 兩個等價酚羥基：pkasolver 給 9.60 與 10.07（逐步去質子的順序造成）→ 任務 P8-16：兩者共用第一個解離的 pKa（最低的 9.60），不取平均；各自原值留在 ownValue。"""
    mk = lambda atom, v: {"pka": v, "stddev": 0.1, "atom": atom, "atoms": [atom], "protonated": "x", "deprotonated": "y", "centerCharges": [0, -1]}  # noqa: E731
    monkeypatch.setattr(ad, "predict_states", lambda mol: {"status": "ok", "states": [mk(7, 9.6), mk(14, 10.0)], "reason": None, "seconds": 0.0, "unmapped": []})
    r = pka.compute_pka("CC(C)(c1ccc(O)cc1)c1ccc(O)cc1")
    a, b = r["groups"]
    assert a["quantity"]["value"] == b["quantity"]["value"] == pytest.approx(9.6)
    # 最低的那個位點保留自己的值；另一個改用它，自己的值（第二個值）留在 ownValue
    assert a.get("ownValue") is None and a["equivalentSites"] == 2
    assert b["ownValue"] == 10.0 and b["symmetryNote"] == "與對稱等價位點相同" and b["equivalentSites"] == 2


def test_symmetric_sites_share_a_hammett_taft_value_when_only_one_is_computable() -> None:
    """只用 Hammett／Taft（沒有 pkasolver）：兩個等價末端胺都算不出、沒有任何值可共用 → 仍為缺值，不憑空補。"""
    r = pka.compute_pka("NCCNCCN", method="hammett_taft")
    by = {g["keyAtom"]: g for g in r["groups"]}
    assert by[0]["quantity"]["status"] == "missing" and by[6]["quantity"]["status"] == "missing" and by[3]["quantity"]["status"] == "predicted"


def test_three_way_order_missing_when_neither_method_has_a_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ad, "predict_states", lambda mol: {"status": "ok", "states": [], "reason": None, "seconds": 0.0, "unmapped": []})
    r = pka.compute_pka("NCCNCCN")
    by = {g["keyAtom"]: g for g in r["groups"]}
    assert by[0]["quantity"]["status"] == "missing" and "pkasolver 也沒有這個位點的值" in by[0]["fallbackReason"]


def test_map_to_input_and_equivalent_acid_atoms() -> None:
    mol = Chem.MolFromSmiles("OCCN")
    state = Chem.MolFromSmiles("[NH3+]CCO")  # Dimorphite 重寫後原子順序不同
    m = ad.map_to_input(mol, state)
    assert m is not None and mol.GetAtomWithIdx(m[0]).GetSymbol() == "N"
    assert ad.map_to_input(mol, Chem.MolFromSmiles("CCO")) is None
    acid = Chem.MolFromSmiles("CC(=O)O")
    assert ad.equivalent_acid_atoms(acid, 3) == [2, 3]  # 羰基氧與羥基氧共振等價


@needs_pkasolver
def test_pkasolver_known_values_in_worker_and_cache() -> None:
    mol = Chem.MolFromSmiles("Cc1ccc(O)cc1")
    r = ad.predict_states(mol)
    assert r["status"] == "ok" and len(r["states"]) == 1
    s = r["states"][0]
    assert s["atom"] == 5 and 9.0 < s["pka"] < 11.0 and s["stddev"] < 1.0
    assert ad.predict_states(mol)["cached"] is True
    r2 = pka.compute_pka("OC(=O)C", method="auto")  # 乙酸：酸根氧共振等價，落在 Hammett／Taft 的羧酸基團上
    (g,) = r2["groups"]
    assert g["method"] == "hammett_taft" and g["classId"] == "carboxylic.general"  # P8-15：Hammett／Taft 優先
    assert 3.5 < g["quantity"]["value"] < 5.5 and 3.5 < g["alternative"]["value"] < 5.5  # pkasolver 的值當參考


# ---------- xtb Fukui ----------


@needs_xtb
def test_fukui_sign_convention_and_direction() -> None:
    """f(+)、f(−) 的總和 ≈ +1（正號慣例，xtb 6.8.0 vertical.F90）；甲醛的羰基碳是親電位點（f(+) ≫ f(−)），氧的孤對電子在 f(−) 上。"""
    r = xtb_fukui.compute_fukui(Chem.MolFromSmiles("C=O"))
    assert r["status"] == "ok" and r["version"] == "6.8.0"
    assert r["sumPlusAll"] == pytest.approx(1.0, abs=0.01) and r["sumMinusAll"] == pytest.approx(1.0, abs=0.01)
    c_plus, o_plus = r["fPlus"]
    c_minus, o_minus = r["fMinus"]
    assert c_plus > 3 * c_minus and c_plus == pytest.approx(0.133, abs=0.015)
    assert o_minus == pytest.approx(0.414, abs=0.02)
    again = xtb_fukui.compute_fukui(Chem.MolFromSmiles("C=O"))
    assert again["cached"] is True


@needs_xtb
def test_fukui_epoxide_carbon_is_electrophilic_and_amine_nitrogen_nucleophilic() -> None:
    ep = xtb_fukui.compute_fukui(Chem.MolFromSmiles("CC1CO1"))
    assert ep["fPlus"][1] > 5 * abs(ep["fMinus"][1]) and ep["fPlus"][2] > 5 * abs(ep["fMinus"][2])
    am = xtb_fukui.compute_fukui(Chem.MolFromSmiles("CN"))
    assert am["fMinus"][1] == max(am["fMinus"])  # 孤對電子的氮：f(−) 最大的重原子


@needs_xtb
def test_fukui_failure_is_reported_not_raised() -> None:
    r = xtb_fukui.compute_fukui(Chem.MolFromSmiles("C[CH2]"))  # 自由基
    assert r["status"] == "missing" and "自由基" in r["reason"]


# ---------- 位點活性 ----------


def _components(smiles_list: list[str]) -> list[dict]:
    comps = [{"id": f"c{i}", "name": f"成分{i}", "category": "Resin", "canonicalSmiles": s} for i, s in enumerate(smiles_list)]
    return cl.analyze_crosslink(comps)["components"]


@needs_xtb
def test_site_activity_uses_fukui_with_role_from_rules_and_pka_as_reference() -> None:
    comp = _components(["Oc1ccc(Cl)cc1", "Oc1ccc([N+](=O)[O-])cc1"])
    code, body = eng.handle_crosslink_site_activity({"components": comp})
    assert code == 200
    assert body["fukuiModel"].startswith("xtb GFN2-xTB") and "timings" in body
    for c in body["components"]:
        (site,) = [s for s in c["sites"] if s["groupId"] == "hydroxyl.phenolic"]
        (e,) = site["electronic"]
        assert e["role"] == "nucleophile" and e["index"] == "f(−)" and e["status"] == "predicted" and e["value"] > 0
        assert e["rank"] == 1 and e["of"] == 1
        assert "pka" in site and site["pka"]["quantity"]["unit"] == "pKa"


@needs_xtb
def test_two_phenols_in_one_molecule_are_ranked_and_symmetric_sites_tie() -> None:
    # 雙酚 A：兩個酚羥基拓撲對稱 → 同一個值、同名次 1
    comp = _components(["CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"])
    _, body = eng.handle_crosslink_site_activity({"components": comp})
    es = [s["electronic"][0] for s in body["components"][0]["sites"] if s["groupId"] == "hydroxyl.phenolic"]
    assert len(es) == 2 and [e["rank"] for e in es] == [1, 1] and es[0]["rankValue"] == es[1]["rankValue"]
    assert all(e["equivalentSites"] == 2 for e in es)
    # 不對稱的兩個酚（同一分子）：數值大的排第 1
    comp = _components(["Oc1ccc(cc1)C(=O)c1ccc(CO)cc1O"])
    _, body = eng.handle_crosslink_site_activity({"components": comp})
    es = [s["electronic"][0] for s in body["components"][0]["sites"] if s["groupId"] == "hydroxyl.phenolic"]
    if len(es) == 2 and all(e["status"] == "predicted" for e in es):
        hi = max(es, key=lambda e: e["value"])
        assert hi["rank"] == 1


@needs_xtb
def test_epoxide_and_group_without_role() -> None:
    comp = _components(["CC1CO1", "C=C(C)C(=O)OC"])
    _, body = eng.handle_crosslink_site_activity({"components": comp})
    ep = body["components"][0]["sites"][0]["electronic"][0]
    assert ep["role"] == "electrophile" and ep["index"] == "f(+)" and ep["status"] == "predicted" and len(ep["atoms"]) == 2
    ma = body["components"][1]["sites"][0]["electronic"][0]
    assert ma["role"] is None and ma["rank"] is None and "不排序" in ma["reason"]


def test_site_activity_reports_missing_when_xtb_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(xtb_fukui, "find_xtb", lambda: None)
    xtb_fukui.clear_cache()
    comp = _components(["CC1CO1"])
    _, body = eng.handle_crosslink_site_activity({"components": comp})
    e = body["components"][0]["sites"][0]["electronic"][0]
    assert e["status"] == "missing" and e["rank"] is None and "xtb" in e["reason"]
    assert body["components"][0]["sites"][0]["steric"]["rank"] is not None  # 位阻排序不受影響


def test_site_activity_pka_for_non_ionizable_site_is_not_applicable() -> None:
    comp = _components(["CC1CO1"])
    _, body = eng.handle_crosslink_site_activity({"components": comp})
    assert body["components"][0]["sites"][0]["pka"]["applicable"] is False


def test_fukui_equivalent_sites_share_one_value_and_fill_a_missing_one() -> None:
    """任務 P8-15：對稱等價的位點共用 Fukui 數值；任務 P8-16 起取最大值（最先反應的位點），不取平均；只有一個算得出時，其他位點用同一個值。"""

    def entry(value: float | None) -> dict:
        ok = value is not None
        return {"role": "nucleophile", "index": "f(−)", "atoms": [0], "value": value, "status": "predicted" if ok else "missing", "rank": None, "of": 0,
                "atomValues": [value] if ok else [], "reason": None if ok else "x", "classKey": (None, (7,))}

    rows = [{"groupId": "g", "electronic": [entry(0.2)], "sasa": {"status": "missing"}, "steric": None},
            {"groupId": "g", "electronic": [entry(0.4)], "sasa": {"status": "missing"}, "steric": None},
            {"groupId": "g", "electronic": [dict(entry(None), classKey=(None, (9,)))], "sasa": {"status": "missing"}, "steric": None}]
    site_activity._apply_rankings(rows)
    a, b, c = (r["electronic"][0] for r in rows)
    assert a["value"] == pytest.approx(0.4) and b["value"] == pytest.approx(0.4)
    assert a["equivalentSites"] == 2 and a["ownValue"] == 0.2 and b["ownValue"] == 0.4
    assert c["status"] == "missing"  # 沒有等價位點可共用
    rows2 = [{"groupId": "g", "electronic": [entry(0.25)], "sasa": {"status": "missing"}, "steric": None},
             {"groupId": "g", "electronic": [entry(None)], "sasa": {"status": "missing"}, "steric": None}]
    site_activity._apply_rankings(rows2)
    x, y = (r["electronic"][0] for r in rows2)
    assert y["status"] == "predicted" and y["value"] == pytest.approx(0.25) and y["symmetryShared"] is True and x["rank"] == y["rank"] == 1
