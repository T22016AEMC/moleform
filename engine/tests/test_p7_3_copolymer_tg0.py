"""任務 P7-3 追加：固化預測的 Tg,0 遇到共聚物成分時，改用各單元 Tg∞ 的 Fox 混合（與共聚比例掃描 `/copolymer-scan`〔P6A〕同一做法）。
只檢查程式有沒有照公式算對（D17）：手算 Fox（1/Tg = Σ wᵢ/Tgᵢ，wᵢ ∝ xᵢMᵢ）、與 `compute_copolymer_scan` 同一點逐位相同、缺比例／缺基團回報 missing 與原因。"""

from __future__ import annotations

import pytest

import moleform_engine as eng
from moleform_core import cure_prediction as cp
from moleform_core import mixing
from moleform_core.copolymer import analyze_polymer_units
from moleform_core import method_resolve as mr

PS = "[*:1]CC([*:2])c1ccccc1"
PE_LIKE = "[*:1]CC([*:2])C"
P_A = "[*:1]c1ccc(C2(c3ccc([*:2])c(O)c3)c3ccccc3-c3ccccc32)cc1O"  # Tg 可算
P_B = "[*:1]C([*:2])c1ccc2ccccc2c1"  # 萘基亞甲基：缺 Yg 基團
BADGE = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
M_PS = 8 * 12.011 + 8 * 1.008  # C8H8
M_PE = 3 * 12.011 + 6 * 1.008  # C3H6
MN = 3000.0


def _unit_tg(smiles: str) -> float:
    """任務 P8-51：單元的 Tg∞ 依 公開資料法（相似度 ≥ 0.65）＞ 書 ＞ 新方法 取（`method_resolve.resolve_tg`）。"""
    return mr.resolve_tg({"smiles": smiles})["value"]


def _generic_k(tg_inf: float, mn: float = MN) -> float:
    """任務 P8-42 C：沒有 K 的單元，無限分子量 Tg ≥ 300 K 時 Tg ＝ Tg∞ − 93,000/Mn（修正量上限 30 %）；< 300 K 不修正。
    本檔的單元（聚苯乙烯、聚丙烯類）都不是酚醛，K 取 93,000；原本這些單元的 Tg 就是 Tg∞（未做分子量修正）。"""
    return tg_inf - min(93000.0 / mn, 0.3 * tg_inf) if tg_inf >= 300.0 else tg_inf


@pytest.fixture(autouse=True)
def _no_badge_literature(monkeypatch: pytest.MonkeyPatch) -> None:
    """任務 P8-18 起 BADGE（DGEBA）有文獻 Tg（oligomer_literature.csv OL003）會計入 Tg,0；本檔測的是共聚物，維持 BADGE 不計入。"""
    from moleform_core import component_kind as ck

    monkeypatch.setattr(ck, "literature", lambda s, p: None)


def _cop(units: list[dict], basis: str | None = "mol", smiles: str = PS) -> dict:
    polymer: dict = {"mnInput": 3000, "units": units}
    if basis is not None:
        polymer["fractionBasis"] = basis
    return {"id": "C", "name": "cop", "category": "Resin", "canonicalSmiles": smiles, "polymer": polymer}


def _tg0(component: dict, extra: list[dict] | None = None, wt: dict | None = None) -> dict:
    solid = [component, *(extra or [])]
    wt_pct = wt or {c["id"]: 100.0 / len(solid) for c in solid}
    return cp.compute_tg0(solid, wt_pct, {c["id"]: MN for c in solid})


def test_copolymer_tg0_matches_hand_fox_mol_basis() -> None:
    # 任務 P8-42：各單元的 Tg 先做通用 K 的分子量修正（聚苯乙烯 Tg∞ − 93,000/3000；聚丙烯類 Tg∞ < 300 K 不修正）再 Fox 合併
    tg_ps, tg_pe = _generic_k(_unit_tg(PS)), _generic_k(_unit_tg(PE_LIKE))
    x = 0.4
    w_ps, w_pe = x * M_PS, (1 - x) * M_PE
    expected = 1 / (w_ps / (w_ps + w_pe) / tg_ps + w_pe / (w_ps + w_pe) / tg_pe)
    out = _tg0(_cop([{"smiles": PS, "fraction": 40}, {"smiles": PE_LIKE, "fraction": 60}]), wt={"C": 100.0})
    assert out["status"] == "predicted"
    assert out["tgK"] == pytest.approx(expected, rel=1e-5)
    assert min(tg_ps, tg_pe) < out["tgK"] < max(tg_ps, tg_pe)
    # 任務 P8-29：共聚物 Tg 改走成分 Tg（各單元分別算再以 Fox 式合併）；這兩個單元沒有 K，各單元 Tg 就是無限分子量 Tg，值與上面手算相同


def test_copolymer_tg0_equals_fox_of_unit_tg_without_mn() -> None:
    # 任務 P8-51：共聚比例掃描（`compute_copolymer_scan`，核心函式不變）仍用書的 Tg∞；Tg,0 的各單元改走公開資料法＞書＞新方法，
    # 所以不再與掃描逐位相同，改核對「沒有 Mn（不做分子量修正）時 ＝ 各單元 Tg∞ 的 Fox 合併」
    x = 0.4
    w_ps, w_pe = x * M_PS, (1 - x) * M_PE
    expected = 1 / (w_ps / (w_ps + w_pe) / _unit_tg(PS) + w_pe / (w_ps + w_pe) / _unit_tg(PE_LIKE))
    cop = _cop([{"smiles": PS, "fraction": 40}, {"smiles": PE_LIKE, "fraction": 60}])
    out = cp.compute_tg0([cop], {"C": 100.0}, {"C": None})
    assert out["tgK"] == pytest.approx(expected, rel=1e-12)
    scan = mixing.compute_copolymer_scan(PS, PE_LIKE, [0.4])
    assert scan["rows"][0]["tg"]["value"] is not None  # 掃描本身不變


def test_copolymer_tg0_weight_basis_uses_weight_fractions_directly() -> None:
    tg_ps, tg_pe = _generic_k(_unit_tg(PS)), _generic_k(_unit_tg(PE_LIKE))  # 任務 P8-42：通用 K 修正
    expected = 1 / (0.5 / tg_ps + 0.5 / tg_pe)
    out = _tg0(_cop([{"smiles": PS, "fraction": 50}, {"smiles": PE_LIKE, "fraction": 50}], basis="wt"), wt={"C": 100.0})
    assert out["tgK"] == pytest.approx(expected, rel=1e-12)


def test_small_molecule_next_to_copolymer_is_still_not_counted() -> None:
    cop = _cop([{"smiles": PS, "fraction": 40}, {"smiles": PE_LIKE, "fraction": 60}])
    only = _tg0(cop, wt={"C": 100.0})
    # 任務 P8-42：沒有文獻 Tg 的縮水甘油基環氧（原本用的 BADGE）現在用環氧系列式計入混合 Tg，所以改用沒有文獻值、也不是環氧的多官能丙烯酸酯
    small = {"id": "B", "name": "TMPTA", "category": "Resin", "canonicalSmiles": "C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C"}
    out = _tg0(cop, [small], {"C": 80.0, "B": 20.0})
    assert out["status"] == "predicted" and out["tgK"] == pytest.approx(only["tgK"], rel=1e-12)
    assert any("未計入：TMPTA" in m for m in out["messages"])


def test_missing_or_bad_fractions_are_reported_not_guessed() -> None:
    no_fraction = _tg0(_cop([{"smiles": PS}, {"smiles": PE_LIKE, "fraction": 60}]), wt={"C": 100.0})
    assert no_fraction["status"] == "missing" and any("共聚物組成有問題" in m for m in no_fraction["messages"])
    bad_sum = _tg0(_cop([{"smiles": PS, "fraction": 40}, {"smiles": PE_LIKE, "fraction": 50}]), wt={"C": 100.0})
    assert bad_sum["status"] == "missing" and any("合計為 90" in m for m in bad_sum["messages"])


def test_unit_without_groups_makes_copolymer_tg_missing_with_reason() -> None:
    # 任務 P8-8（使用者 2026-12-10 決定，目標不能缺值；D75 改用公開代表結構）：此處原本綁「缺值」行為，改為新方法補值
    pan = "[*:1]CC([*:2])C#N"  # 聚丙烯腈單元：書的 Yg 缺基團
    out = _tg0(_cop([{"smiles": P_A, "fraction": 66.67}, {"smiles": pan, "fraction": 33.33}], smiles=P_A), wt={"C": 100.0})
    assert out["status"] == "predicted"
    # 任務 P8-29：缺基團的單元 2 當均聚物走簡易（書算不出 → 新方法），再與單元 1 以 Fox 式合併；各單元的方法見 test_p8_29_copolymer_tg.py


def test_endpoint_uses_copolymer_tg0_for_tg_inf() -> None:
    cop = _cop([{"smiles": P_A, "fraction": 50}, {"smiles": PS, "fraction": 50}], smiles=P_A)
    comps = [cop, {"id": "B", "name": "BADGE", "category": "Resin", "canonicalSmiles": BADGE}]
    code, analysis = eng.handle_crosslink_analyze({"components": [{**c, **({} if "*" in c["canonicalSmiles"] else {"molarMass": 300.0})} for c in comps]})
    assert code == 200
    mn = {c["id"]: c["molarMass"] for c in analysis["components"]}
    solid = {"unit": "wt", "components": [{**c, "amount": a} for c, a in zip(comps, (80, 20))]}
    code, out = eng.handle_crosslink_cure({"result": analysis, "solid": solid, "wtPct": {"C": 80, "B": 20}, "mn": mn})
    assert (code, out["supported"]) == (200, True)
    # 任務 P8-42：mn 是 molarMass（聚合物為 Mn ＝ 3000 以外的值，見上）；各單元 Tg 做通用 K 修正；BADGE（DGEBA）沒有文獻 Tg 時用環氧系列式（M ＝ 結構分子量）計入
    mn_c = mn["C"]
    tg_a, tg_s = _generic_k(_unit_tg(P_A), mn_c), _generic_k(_unit_tg(PS), mn_c)
    units = analyze_polymer_units(P_A, {"units": cop["polymer"]["units"], "fractionBasis": "mol"})["units"]
    w = [u["molFraction"] * u["mUnit"] for u in units]
    tg_cop = 1 / (w[0] / sum(w) / tg_a + w[1] / sum(w) / tg_s)
    tg_badge = 371.3 - 39971.0 / 340.41  # BADGE 的結構分子量 340.41
    expected = 1 / (0.8 / tg_cop + 0.2 / tg_badge)
    assert out["tg0"]["status"] == "predicted" and out["tg0"]["tgK"] == pytest.approx(expected, rel=1e-4)
    assert out["tgInf"]["status"] == "predicted"
    # 網路基準：BADGE 屬 DGEBA 系列，用系列的無限分子量 Tg（P8-19），不是環氧系列式的值；基準與 Tg,0 不同
    base = out["tg0"]["networkBase"]["tgK"]
    assert out["tgInf"]["low"]["tgK"] == pytest.approx(base + 3.9e4 / out["mCrl"]["value"])
    assert out["postCure"]["maxConversion"] is None  # 沒有硬化溫度就不算
