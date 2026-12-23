"""任務 P8-38：同一聚合物換重複單元寫法，基團法的結果必須相同（公開代表結構，D75）。

- `repeat_cut.all_cuts`／`best_cut` 的規則；
- 卡片預期結果表：14 個聚合物，`all_cuts` 的每一種寫法都要得到同一個值（Tg 容許 0.1 K，KΘ 容許 0.0002）；
- 其他用基團表的物性（Tm、Td、HSP、模數、Vm、介電、折射、吸濕）換寫法也不變；
- 輸出的 smiles 與基團 atoms 都以使用者的寫法為準；
- 基準聚合物 Tg：29 筆平均誤差 25.50 → 16.05 K，算得出 29 → 34 筆。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
from rdkit import Chem

from moleform_core import descriptor_models as dm
from moleform_core import cte, dielectric, hsp, modulus, moisture, td, tg, tm, viscosity, vm
from moleform_core import repeat_cut as rc

# 名稱 → (寫法之一, 書 Tg（K）, KΘ（None＝書算不出）)
EXPECTED: dict[str, tuple[str, float, float | None]] = {
    "PMMA": ("*CC(*)(C)C(=O)OC", 377.6, 0.0587),
    "PS": ("*CC(*)c1ccccc1", 372.7, 0.0838),
    "PET": ("*OCCOC(=O)c1ccc(cc1)C(*)=O", 350.9, 0.1777),
    "雙酚 A 聚碳酸酯": ("*Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OC(*)=O", 420.8, 0.2139),
    "聚碳酸丙烯酯": ("*OC(C)COC(*)=O", 301.0, 0.2961),
    "尼龍 6": ("*NCCCCCC(*)=O", 323.0, 0.2256),
    "尼龍 66": ("*NCCCCCCNC(=O)CCCCC(*)=O", 323.0, 0.2256),
    "聚胺酯": ("*OCCCCOC(=O)NCCCCCCNC(*)=O", 321.7, 0.2967),
    "PEO": ("*CCO*", 213.6, 0.1560),
    "苯氧樹脂": ("*Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OCC(O)C*", 398.9, 0.1567),
    "聚醚碸": ("*Oc1ccc(cc1)S(=O)(=O)c1ccc(*)cc1", 495.0, 0.1394),
    "聚乳酸": ("*OC(C)C(*)=O", 284.7, 0.1332),
    "PDMS": ("*O[Si](*)(C)C", 148.2, 0.0772),
    "酚醛": ("*Cc1cc(*)ccc1O", 415.9, None),  # 415.9 含校準基團；書算不出（不變）
}
CASES = [(name, c.smiles) for name, (s, _t, _k) in EXPECTED.items() for c in rc.all_cuts(s)]
IDS = [f"{n}|{s}" for n, s in CASES]


# ---------- all_cuts ----------


def test_all_cuts_original_first_and_deduplicated() -> None:
    cuts = rc.all_cuts("*NCCCCCC(*)=O")
    assert cuts[0].smiles == "*NCCCCCC(*)=O"  # 原寫法（原字串）一定排第一
    assert len(cuts) == 7  # 主鏈 7 個原子（N、5 個 C、羰基 C），共 7 種寫法
    assert len({c.canonical for c in cuts}) == len(cuts)
    for c in cuts:
        assert Chem.MolFromSmiles(c.smiles) is not None


@pytest.mark.parametrize("smiles", ["CCO", "*CCO", "[*:1]CC[*:2].C", "*CC(*)*", "not a smiles", "", "*CC(*)(C)C(=O)OC"])
def test_all_cuts_only_original_when_not_two_dummies_or_no_cut_point(smiles: str) -> None:
    cuts = rc.all_cuts(smiles)
    assert [c.smiles for c in cuts] == [smiles]


def test_all_cuts_never_cut_ring_bonds() -> None:
    # 環內的鍵不切：伸苯基 –C6H4– 保持完整，所有寫法都含同一個苯環
    for c in rc.all_cuts("*OCCOC(=O)c1ccc(cc1)C(*)=O"):
        mol = Chem.MolFromSmiles(c.smiles)
        assert mol.GetRingInfo().NumRings() == 1
        assert sum(1 for a in mol.GetAtoms() if a.GetAtomicNum() == 0) == 2


def test_all_cuts_index_map_points_back_to_original_atoms() -> None:
    s = "*NCCCCCC(*)=O"
    original = Chem.MolFromSmiles(s)
    for c in rc.all_cuts(s):
        mol = Chem.MolFromSmiles(c.smiles)
        assert len(c.index_map) == mol.GetNumAtoms()
        mapped = [i for i in c.index_map if i is not None]
        assert sorted(mapped) == sorted(a.GetIdx() for a in original.GetAtoms() if a.GetAtomicNum() != 0)  # 每個非連接點原子恰好出現一次
        for j, orig in enumerate(c.index_map):
            if orig is None:
                assert mol.GetAtomWithIdx(j).GetAtomicNum() == 0
            else:
                assert mol.GetAtomWithIdx(j).GetAtomicNum() == original.GetAtomWithIdx(orig).GetAtomicNum()


# ---------- best_cut 的規則 ----------


def _fake(table: dict[str, tuple[str, list[list[int]]]]):
    """table：切法 → (status, 每個基團的原子索引)。結果帶 tag ＝ 被算的切法，用來看挑中哪一個。"""

    def fn(text: str) -> dict:
        status, atoms = table.get(text, ("missing", []))
        return {"status": status, "smiles": text, "tag": text, "groups": [{"atoms": a} for a in atoms]}

    return fn


def test_best_cut_prefers_fewest_groups_then_largest_squares_then_smallest_canonical() -> None:
    s = "*OCCOC(=O)c1ccc(cc1)C(*)=O"
    cuts = rc.all_cuts(s)
    a, b, c, d = (x.smiles for x in cuts)
    # 1. 基團數最少優先（即使另一個的 Σ 原子數² 更大）
    out = rc.best_cut(s, _fake({a: ("ok", [[0], [1], [2]]), b: ("ok", [[0, 1], [2]]), c: ("ok", [[0, 1, 2, 3], [4], [5], [6]])}))
    assert out["tag"] == b
    # 2. 基團數相同：Σ 原子數² 大者優先（[3,1] ＝ 10 對 [2,2] ＝ 8）
    out = rc.best_cut(s, _fake({a: ("ok", [[0, 1], [2, 3]]), c: ("ok", [[0, 1, 2], [3]])}))
    assert out["tag"] == c
    # 3. 完全同分：canonical SMILES 字典順序最小者優先
    tie = {x.smiles: ("ok", [[0, 1], [2, 3]]) for x in cuts}
    assert rc.best_cut(s, _fake(tie))["tag"] == min(cuts, key=lambda x: x.canonical).smiles
    # 4. 不是 ok 的切法一律略過，即使它的基團數更少
    out = rc.best_cut(s, _fake({a: ("missing", [[0]]), d: ("ok", [[0], [1], [2], [3], [4]])}))
    assert out["tag"] == d and out["smiles"] == s


def test_best_cut_all_missing_returns_original_result() -> None:
    s = "*OCCOC(=O)c1ccc(cc1)C(*)=O"
    out = rc.best_cut(s, lambda text: {"status": "missing", "smiles": text, "reason": text})
    assert out["status"] == "missing" and out["smiles"] == s and out["reason"] == s  # 缺值原因不變（原寫法的結果）


def test_best_cut_output_smiles_is_users_writing() -> None:
    for name, (s, _t, _k) in EXPECTED.items():
        for c in rc.all_cuts(s):
            r = tg.compute_tg(c.smiles)
            assert r["smiles"] == c.smiles, name


# ---------- 預期結果表 ----------


@pytest.mark.parametrize(("name", "smiles"), CASES, ids=IDS)
def test_book_tg_is_the_same_for_every_writing(name: str, smiles: str) -> None:
    r = tg.compute_tg(smiles)
    assert r["status"] == "ok", (name, smiles, r.get("missing"))
    assert r["tgK"] == pytest.approx(EXPECTED[name][1], abs=0.1)


@pytest.mark.parametrize(("name", "smiles"), CASES, ids=IDS)
def test_ktheta_is_the_same_for_every_writing(name: str, smiles: str) -> None:
    r = viscosity.compute_theta(smiles)
    expected = EXPECTED[name][2]
    if expected is None:
        assert r["status"] == "missing"
    else:
        assert r["status"] == "ok"
        assert r["quantities"]["kTheta"]["value"] == pytest.approx(expected, abs=0.0002)


def test_novolac_book_alone_is_still_missing_and_calibrated_value_is_unchanged() -> None:
    for c in rc.all_cuts("*Cc1cc(*)ccc1O"):
        assert tg.compute_tg_book(c.smiles)["status"] == "missing"
        r = tg.compute_tg(c.smiles)
        assert r["status"] == "ok" and r["containsCalibrated"] is True


# ---------- 其他用基團表的物性 ----------


def _signature(o):
    """狀態與數值（不看原子索引、說明文字與基團排列順序）。"""
    if isinstance(o, dict):
        if o.get("status") in ("missing", "invalid", "unsupported"):
            return {"status": o["status"]}
        skip = {"smiles", "atoms", "index", "missing", "description", "note", "notes", "message", "reason", "reasons", "source", "sources", "literature"}
        return {k: _signature(v) for k, v in sorted(o.items()) if k not in skip}
    if isinstance(o, (list, tuple)):
        items = [_signature(x) for x in o]
        if items and isinstance(items[0], dict):
            items.sort(key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True))
        return items
    if isinstance(o, float):
        return round(o, 6)
    return o


OTHER = {
    "tm": tm.compute_tm,
    "td": td.compute_td,
    "hsp": lambda s: hsp.compute_hsp(s),
    "modulus": lambda s: modulus.compute_modulus(s),
    "vm": vm.compute_molar_volume_density,
    "dielectric": dielectric.compute_dielectric,
    "refraction": dielectric.compute_refraction,
    "moisture": lambda s: moisture.compute_moisture(s, moisture.WATER_RH[0]),
}


@pytest.mark.parametrize("prop", sorted(OTHER))
def test_other_group_tables_give_the_same_result_for_every_writing(prop: str) -> None:
    for name, (s, _t, _k) in EXPECTED.items():
        sigs = {json.dumps(_signature(OTHER[prop](c.smiles)), ensure_ascii=False, sort_keys=True) for c in rc.all_cuts(s)}
        assert len(sigs) == 1, (prop, name)


# ---------- atoms 索引換回使用者的寫法 ----------


def test_group_atoms_are_indices_of_the_users_writing() -> None:
    for s in ("*NCCCCCC(*)=O", "*OC(C)COC(*)=O", "*C(=O)OCCOC(=O)c1ccc(*)cc1"):
        mol = Chem.MolFromSmiles(s)
        r = tg.compute_tg_book(s)
        assert r["status"] == "ok" and r["smiles"] == s
        covered = sorted(a for g in r["groups"] for a in g["atoms"])
        assert covered == sorted(a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1)  # 每個重原子恰好屬於一個基團
        for g in r["groups"]:
            assert all(mol.GetAtomWithIdx(a).GetAtomicNum() > 1 for a in g["atoms"])
        firsts = [min(g["atoms"]) for g in r["groups"]]
        assert firsts == sorted(firsts)  # 基團順序：依使用者寫法中的最小原子索引


def test_calibrated_stage_atoms_are_indices_of_the_users_writing() -> None:
    s = "*Cc1cc(*)ccc1O"  # 校準基團階段（酚羥基增量）：atoms 也要是這個寫法的索引
    mol = Chem.MolFromSmiles(s)
    for c in rc.all_cuts(s):
        m = Chem.MolFromSmiles(c.smiles)
        r = tg.compute_tg(c.smiles)
        assert r["status"] == "ok"
        for g in r["groups"]:
            assert all(0 <= a < m.GetNumAtoms() and m.GetAtomWithIdx(a).GetAtomicNum() > 1 for a in g["atoms"])
    assert mol is not None


# ---------- 基準聚合物 ----------


def test_benchmark_tg_error_and_coverage() -> None:
    rows = dm.accepted(dm.load_benchmark(), "tg")
    assert len(rows) == 65
    old: list[tuple[str, float, float]] = []
    new: list[tuple[str, float, float]] = []
    for r in rows:
        s, y = r["重複單元 SMILES"], float(r["採用值"])
        o, n = tg.compute_tg(s, cut=False), tg.compute_tg(s)
        if o["status"] == "ok":
            old.append((s, y, o["tgK"]))
        if n["status"] == "ok":
            new.append((s, y, n["tgK"]))
    assert len(old) == 29 and len(new) == 34

    def mae(pairs: list[tuple[str, float, float]]) -> float:
        total = 0.0
        for _s, y, p in pairs:
            total += abs(p - y)
        return total / len(pairs)

    old_set = {s for s, _y, _p in old}
    assert mae(old) == pytest.approx(25.50, abs=0.005)
    assert mae([x for x in new if x[0] in old_set]) == pytest.approx(16.05, abs=0.005)
    # 卡片列的兩個已知變差例子：不為它們調規則
    by_name = {r["名稱"]: r["重複單元 SMILES"] for r in rows}
    assert tg.compute_tg(by_name["Poly(m-phenylene isophthalate)"])["tgK"] == pytest.approx(339.3, abs=0.05)
    assert tg.compute_tg(by_name["PEEK"])["tgK"] == pytest.approx(426.6, abs=0.05)


# ---------- 由 Tg 推出的 CTE ----------


def test_cte_uses_the_tg_of_the_best_cut() -> None:
    """玻璃態 α（式 4.27）用書的 Tg：PEEK 421.1 → 426.6 K、聚對苯二甲醯對苯二胺 472.3 → 621.1 K（卡片已知的變差例子與其他改變）。"""
    peek = "*Oc1ccc(Oc2ccc(C(=O)c3ccc(*)cc3)cc2)cc1"
    assert cte.compute_cte(peek, cut=False)["glassyFromTg"]["tgK"] == pytest.approx(421.1, abs=0.05)
    assert cte.compute_cte(peek)["glassyFromTg"]["tgK"] == pytest.approx(426.6, abs=0.05)
    ppta = "[*:1]NC(=O)c1ccc(cc1)C(=O)Nc1ccc([*:2])cc1"
    assert cte.compute_cte(ppta, cut=False)["glassyFromTg"]["tgK"] == pytest.approx(472.3, abs=0.05)
    assert cte.compute_cte(ppta)["glassyFromTg"]["tgK"] == pytest.approx(621.1, abs=0.05)


# ---------- 說明文字的基團順序固定（第 9 點） ----------


def test_sp2008_group_text_order_is_stable_across_hash_seeds() -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); from moleform_core import hsp_sp2008 as sp; "
        "print(sp.counts_for('*OC(C)C(=O)N*')['first']); print(sp.compute('*Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OC(*)=O')['groupsText'])"
    )
    engine_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outs = set()
    for seed in ("1", "2", "3", "12345"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONIOENCODING": "utf-8"}
        outs.add(subprocess.run([sys.executable, "-c", code, engine_dir], env=env, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert len(outs) == 1


# ---------- 補充決定（2026-12-23）：VW 與吸濕 ----------

# 名稱 → 預期 VW（cm³/mol，所有寫法相同，容許 0.01）；PU、PDMS 書的 VW 算不出（None）
VW_EXPECTED: dict[str, float | None] = {
    "PET": 94.16, "雙酚 A 聚碳酸酯": 134.96, "聚碳酸丙烯酯": 49.36, "尼龍 6": 64.15, "尼龍 66": 128.30, "聚乳酸": 35.67,
    "苯氧樹脂": 159.96, "PMMA": 56.93, "聚醚碸": 110.60, "聚胺酯": None, "PDMS": None,
}  # fmt: skip
# 預期吸濕（RH 50 %，g 水／100 g，容許 0.001）
WATER_EXPECTED: dict[str, float] = {
    "雙酚 A 聚碳酸酯": 0.4534, "聚碳酸丙烯酯": 1.0592, "聚胺酯": 3.5555, "PET": 0.9559, "聚乳酸": 1.2502, "尼龍 6": 7.9553, "尼龍 66": 7.9553,
    "苯氧樹脂": 3.3178, "酚醛": 8.5150, "PMMA": 0.9003,
}  # fmt: skip
VW_CASES = [(n, c.smiles) for n in VW_EXPECTED for c in rc.all_cuts(EXPECTED[n][0])]
WATER_CASES = [(n, c.smiles) for n in WATER_EXPECTED for c in rc.all_cuts(EXPECTED[n][0])]


@pytest.mark.parametrize(("name", "smiles"), VW_CASES, ids=[f"{n}|{s}" for n, s in VW_CASES])
def test_vw_is_the_same_for_every_writing(name: str, smiles: str) -> None:
    from moleform_core import vw

    r = vw.compute_vdw_volume(smiles)
    want = VW_EXPECTED[name]
    if want is None:
        assert r["status"] == "missing", name
    else:
        assert r["status"] == "ok" and r["vw"] == pytest.approx(want, abs=0.01), name
    assert r["smiles"] == smiles


@pytest.mark.parametrize(("name", "smiles"), WATER_CASES, ids=[f"{n}|{s}" for n, s in WATER_CASES])
def test_moisture_is_the_same_for_every_writing(name: str, smiles: str) -> None:
    r = moisture.compute_moisture(smiles, 0.5)
    assert r["status"] == "ok" and r["value"] == pytest.approx(WATER_EXPECTED[name], abs=0.001), name
    assert r["smiles"] == smiles


def test_moisture_polyamic_acid_recipe_value() -> None:
    paa = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
    assert moisture.compute_moisture(paa, 0.5)["value"] == pytest.approx(6.9528, abs=0.001)


@pytest.mark.parametrize("name", ["PET", "雙酚 A 聚碳酸酯", "聚碳酸丙烯酯", "尼龍 6", "尼龍 66", "聚乳酸", "苯氧樹脂", "PMMA", "聚醚碸", "聚胺酯", "PDMS", "PEO", "PS", "酚醛"])
def test_cte_is_the_same_for_every_writing(name: str) -> None:
    sigs = set()
    for c in rc.all_cuts(EXPECTED[name][0]):
        r = cte.compute_cte(c.smiles)
        sigs.add(r["status"] if r["status"] != "ok" else (r["status"], *(round(r[k]["beta"], 12) for k in ("glassyFromTg", "rubbery", "glassy"))))
    assert len(sigs) == 1, name


def test_splits_functional_group_definition() -> None:
    f = rc.splits_functional_group
    assert f("*C(=O)CCO*") is True and f("*OC(=O)CC*") is False  # 連接點兩側是 C(=O) 與 O：拆開；兩側是 O 與 C：沒拆開
    assert f("*C(=O)OCC*") is False  # 連接點鄰接 C(=O)、C：沒拆開
    assert f("*C(=O)CCN*") is True and f("*C(=S)CCS*") is True and f("*P(=O)(C)CCO*") is True
    assert f("*C(=O)OC(=O)*") is False  # 兩端都是羰基碳，不算拆開
    assert f("*C(=O)CC(=O)N*") is True and f("*N(C=O)CC*") is False  # N 自己帶 =O 的不算（那是醯胺的 N 上接醯基，N 本身無 =O 才算）
    assert f("*CCO*") is False and f("*CC*") is False and f("CCO") is False and f("not a smiles") is False
    assert f("*S(=O)(=O)c1ccc(cc1)O*") is True  # S(=O)=O 與 O


def test_best_cut_penalty_ranks_before_group_count() -> None:
    s = "*OCCOC(=O)c1ccc(cc1)C(*)=O"
    cuts = rc.all_cuts(s)
    a, b = cuts[0].smiles, cuts[1].smiles
    fn = _fake({a: ("ok", [[0, 1], [2, 3]]), b: ("ok", [[0], [1], [2], [3], [4]])})
    assert rc.best_cut(s, fn)["tag"] == a  # 沒有 penalty：基團數少的 a
    assert rc.best_cut(s, fn, penalty=lambda c: 1 if c.smiles == a else 0)["tag"] == b  # a 被判拆開官能基：b 優先


def test_moisture_score_puts_uncovered_atoms_first() -> None:
    s = moisture._moisture_score
    few_groups_lost_atoms = {"groups": [{"atoms": [[0, 1, 2]]}], "uncovered": [1, 2]}
    more_groups_all_covered = {"groups": [{"atoms": [[0], [1]]}, {"atoms": [[2]]}], "uncovered": []}
    assert s(more_groups_all_covered) < s(few_groups_lost_atoms)


def test_moisture_notes_carbonate_and_urethane_only() -> None:
    for name in ("雙酚 A 聚碳酸酯", "聚碳酸丙烯酯", "聚胺酯"):
        assert moisture.compute_moisture(EXPECTED[name][0], 0.5)["approximate"] is True, name
    for name in ("PET", "尼龍 6", "聚乳酸", "PMMA", "聚醚碸", "苯氧樹脂", "酚醛"):
        assert moisture.compute_moisture(EXPECTED[name][0], 0.5)["approximate"] is False, name
    import moleform_engine as eng

    code, body = eng.POST_ROUTES["/moisture"]({"smiles": EXPECTED["聚碳酸丙烯酯"][0], "rh": 0.5})
    assert code == 200 and moisture.APPROX_NOTE in body["warnings"] and moisture.APPROX_NOTE == "表中沒有碳酸酯與胺酯，以相近基團估算"
    code, body = eng.POST_ROUTES["/moisture"]({"smiles": EXPECTED["PET"][0], "rh": 0.5})
    assert moisture.APPROX_NOTE not in body["warnings"]
