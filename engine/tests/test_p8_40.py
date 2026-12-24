"""任務 P8-40：分解溫度 TdX（99、98、95、90、50）換算、/td 與固化比較的設定、FAA 報告 25 個聚合物的重算、催化劑用量（Solid ＋ Liquid）。
只檢查程式有沒有照卡片的公式算對（D17）；只用公開代表結構（D75）。溫度容許 0.2 °C。"""

from __future__ import annotations

import math
import os
import sys

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

import moleform_engine as eng
from moleform_core import cure_prediction as cp
from moleform_core import fill_p8_10 as fill
from moleform_core import td as td_mod
from moleform_core.crosslink import analyze_crosslink

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import p8_40_td_check as check  # noqa: E402


@pytest.fixture(autouse=True)
def _book_only_td(monkeypatch: pytest.MonkeyPatch) -> None:
    """任務 P8-44 C1：PMMA、PS 等在公開實測表（FAA 報告）裡，TdX 會直接用實測值。本檔檢查的是書的基團加成與 TdX 換算，所以繞過公開實測值；
    公開實測值的行為在 test_p8_44.py。"""
    from moleform_core import td_public

    monkeypatch.setattr(td_public, "tga_match", lambda _smiles: None)


PMMA = "*CC(*)(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"
PET = "*OCCOC(=O)c1ccc(cc1)C(*)=O"
PA6 = "*NCCCCCC(*)=O"

# 卡片「預期結果」：T₀（K）與 Td50、Td90、Td95、Td98、Td99（°C）
EXPECTED = {
    PMMA: (604.29, 350.9, 320.5, 309.7, 296.2, 286.5),
    PS: (633.69, 379.2, 350.4, 340.1, 327.2, 317.8),
    PET: (718.11, 462.2, 435.6, 425.9, 413.8, 405.0),
    PA6: (706.96, 451.1, 424.4, 414.7, 402.5, 393.6),
}
LEVEL_ORDER = (50, 90, 95, 98, 99)


@pytest.mark.parametrize("smiles", list(EXPECTED))
def test_td_levels_match_card_table(smiles: str) -> None:
    t0, *values = EXPECTED[smiles]
    q = fill.resolve_temperature("td", {"smiles": smiles})
    assert q["value"] == pytest.approx(t0, abs=0.01)
    for level, v in zip(LEVEL_ORDER, values):
        assert td_mod.td_at_level(q["value"], level) - 273.15 == pytest.approx(v, abs=0.2), (smiles, level)


def test_conversion_formulas_hold_and_levels_decrease_with_x() -> None:
    t0 = 604.29
    e = td_mod.activation_energy(t0)
    assert e == pytest.approx((t0 - 423) * 1000)
    t50 = td_mod.td50_at_10k(t0)
    # 式 3：2·ln(T50/T0) − (E/R)(1/T50 − 1/T0) = ln(10/3)
    lhs = 2 * math.log(t50 / t0) - (e / 8.314) * (1 / t50 - 1 / t0)
    assert lhs == pytest.approx(math.log(10 / 3), abs=2e-4)  # 二分法容許 0.01 K
    # 式 4：Td95 對 Td50
    t95 = td_mod.td_at_level(t0, 95)
    lhs = 2 * math.log(t95 / t50) - (e / 8.314) * (1 / t95 - 1 / t50)
    assert lhs == pytest.approx(math.log(-math.log(0.95) / math.log(2)), abs=2e-4)  # 二分法容許 0.01 K
    ordered = [td_mod.td_at_level(t0, x) for x in (99, 98, 95, 90, 50)]
    assert ordered == sorted(ordered) and len(set(ordered)) == 5  # 剩下的重量越多，溫度越低


def test_activation_energy_minimum_is_60_kj() -> None:
    assert td_mod.activation_energy(450.0) == pytest.approx(60000.0)  # 450 − 423 = 27 < 60
    assert td_mod.activation_energy(500.0) == pytest.approx(77000.0)


def test_check_level_accepts_only_five_values() -> None:
    assert [td_mod.check_level(x) for x in (99, 98, 95, 90, 50)] == [99, 98, 95, 90, 50]
    for bad in (0, 100, 97, 95.5, "95", None, True):
        with pytest.raises(ValueError):
            td_mod.check_level(bad)


# ---------------------------------------------------------------- /td


def test_handle_td_default_is_td95_and_lists_all_five_levels() -> None:
    code, body = eng.handle_td({"smiles": PMMA})
    assert code == 200 and body["tdLevel"] == 95
    q = body["quantity"]
    assert q["value"] - 273.15 == pytest.approx(309.7, abs=0.2) and q["t0K"] == pytest.approx(604.29, abs=0.01)
    assert set(q["levels"]) == {"99", "98", "95", "90", "50"}
    assert q["levels"]["50"]["tdC"] == pytest.approx(350.9, abs=0.2) and q["levels"]["99"]["tdC"] == pytest.approx(286.5, abs=0.2)
    assert q["methodId"] == "td.book_yd"


def test_handle_td_level_changes_value_and_uncertainty() -> None:
    for level, floor in ((50, 54.0), (90, 50.0), (95, 50.0), (98, 50.0), (99, 50.0)):
        code, body = eng.handle_td({"smiles": PMMA, "tdLevel": level})
        assert code == 200 and body["tdLevel"] == level
        # 書的方法 ± 12.8 K 比 TGA 比較的均方根小：Td50 用 54 K，其他用 50 K
        assert body["quantity"]["uncertainty"]["value"] == floor
        assert body["quantity"]["value"] - 273.15 == pytest.approx(EXPECTED[PMMA][1 + LEVEL_ORDER.index(level)], abs=0.2)
    code, body = eng.handle_td({"smiles": PMMA, "tdLevel": 95})
    assert "預估誤差 ±50 K" in body["methodNote"] and "12.8" not in body["methodNote"]


def test_handle_td_keeps_larger_model_uncertainty() -> None:
    """描述值估算（新方法）的 ± 約 54.7 K：比 50 K 大，Td95 用較大者（Td50 的 54 K 也比它小）。"""
    u = {"value": 54.7, "unit": "K", "n": 7, "basis": "依 7 個已知聚合物檢驗", "source": "x"}
    assert td_mod.level_uncertainty(95, u)["value"] == 54.7
    assert td_mod.level_uncertainty(50, u)["value"] == 54.7
    assert td_mod.level_uncertainty(50, {**u, "value": 12.8})["value"] == 54.0
    assert td_mod.level_uncertainty(95, {**u, "value": 12.8})["value"] == 50.0


def test_handle_td_rejects_bad_level_and_copolymer_works() -> None:
    assert eng.handle_td({"smiles": PMMA, "tdLevel": 97})[0] == 400
    assert eng.handle_td({"smiles": PMMA, "tdLevel": "95"})[0] == 400
    code, body = eng.handle_td({"smiles": PMMA, "tdLevel": 90, "units": [{"smiles": PMMA, "fraction": 50}, {"smiles": PS, "fraction": 50}], "fractionBasis": "mol"})
    assert code == 200 and body["quantity"]["t0K"] > 604.0
    assert body["quantity"]["value"] == pytest.approx(td_mod.td_at_level(body["quantity"]["t0K"], 90), abs=0.01)


# ---------------------------------------------------------------- 固化：Tg∞ 與分解溫度比較


def _solid(*items: tuple[str, str]) -> list[dict]:
    return [{"id": n, "name": n, "category": "Resin", "canonicalSmiles": s, "polymer": {"mnInput": 3000}} for n, s in items]


def _tg_inf(high_k: float) -> dict:
    return {"status": "predicted", "low": {"tgK": high_k - 10}, "high": {"tgK": high_k}}


def test_cure_td_comparison_uses_selected_level_and_names_it() -> None:
    solid = _solid(("pmma", PMMA))
    # PMMA：Td50 350.9、Td95 309.7、Td99 286.5 °C；Tg∞ 上限 600 K（326.85 °C）
    r95 = cp.compute_td_comparison(solid, _tg_inf(600.0), 95)
    assert r95["level"] == 95 and r95["levelLabel"] == "Td95（失重 5 %）"
    assert r95["lowest"]["tdC"] == pytest.approx(309.7, abs=0.2) and r95["warning"]["status"] == "triggered"
    assert "Td95" in r95["warning"]["text"]
    r50 = cp.compute_td_comparison(solid, _tg_inf(600.0), 50)
    assert r50["lowest"]["tdC"] == pytest.approx(350.9, abs=0.2)
    assert r50["warning"]["status"] == "near" and "Td50" in r50["warning"]["text"]  # 600 K ≥ 624.05 − 54
    assert r50["lowest"]["uncertainty"]["value"] == 54.0
    r99 = cp.compute_td_comparison(solid, _tg_inf(600.0), 99)
    assert r99["warning"]["status"] == "triggered" and "Td99" in r99["warning"]["text"]
    assert "Td99" in cp.note_td(99) and "Td99" in cp.compute_td_comparison(solid, _tg_inf(400.0), 99)["warning"]["text"]


def test_handle_crosslink_cure_passes_td_level() -> None:
    assert eng.handle_crosslink_cure({"result": {"pairs": [], "components": []}, "solid": {"unit": "wt", "components": []}, "tdLevel": 97})[0] == 400


# ---------------------------------------------------------------- FAA 報告 25 個聚合物


def test_faa_recompute_matches_card() -> None:
    out = check.compute()
    assert out["td50"]["n"] == 25
    assert out["td50"]["meanAbs"] == pytest.approx(39.5, abs=0.1) and out["td50"]["rms"] == pytest.approx(54.3, abs=0.1) and out["td50"]["maxAbs"] == pytest.approx(155, abs=1)
    assert out["td95"]["meanAbs"] == pytest.approx(40.2, abs=0.1) and out["td95"]["rms"] == pytest.approx(50.3, abs=0.1) and out["td95"]["maxAbs"] == pytest.approx(121, abs=1)
    # 兩者都平均偏低約 15 °C
    assert out["td50"]["meanSigned"] == pytest.approx(-15.2, abs=0.1) and out["td95"]["meanSigned"] == pytest.approx(-15.7, abs=0.1)
    # 「Td50 換成 Td95」這一步（用文獻的 Td50 推算）：平均差約 18 °C
    assert out["step"]["meanAbs"] == pytest.approx(18, abs=0.5)
    # ± 取均方根整數：Td50 54 K、其他 50 K
    assert round(out["td50"]["rms"]) == int(td_mod.PM_TD50_K) and round(out["td95"]["rms"]) == int(td_mod.PM_OTHER_K)


# ---------------------------------------------------------------- 催化劑用量：Solid ＋ Liquid 全部成分


BADGE = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"
MEK = "CCC(C)=O"


def _mw(smiles: str) -> float:
    return Descriptors.MolWt(Chem.MolFromSmiles(smiles))


def recipe_one_with_tpp_mass(dgeba_g: float = 60.0) -> float:
    """配方①的環氧基（DGEBA 每分子 2 個）1 mol% 的三苯基膦質量（g，與 DGEBA 同一基準）。"""
    return 0.01 * 2 * dgeba_g / _mw(BADGE) * _mw(TPP)


def test_recipe_one_with_catalyst_at_1_mol_percent_gives_66_9() -> None:
    """卡片第 16 點：配方①（DGEBA 60、苯酚酚醛 40、MEK 50）加三苯基膦 1 mol%（對環氧基），硬化 60 分鐘，起始溫度 66.9 °C。
    催化劑放在 Solid 或 Liquid 區，引擎收到的是同一組各成分的相對質量（介面端的 compositionMassRel 把兩區換成同一基準，見 tests/crosslink/p8-40.test.ts）。"""
    tpp = recipe_one_with_tpp_mass()
    for where in ("solid", "liquid"):
        comps = [
            {"id": "a", "name": "DGEBA", "canonicalSmiles": BADGE, "category": "Resin", "molarMass": _mw(BADGE), "massRel": 60.0},
            {"id": "b", "name": "苯酚酚醛", "canonicalSmiles": NOVOLAC_UNIT, "category": "Crosslinker", "polymer": {"mnInput": 700}, "massRel": 40.0},
            {"id": "c", "name": "MEK", "canonicalSmiles": MEK, "category": "Solvent", "molarMass": _mw(MEK), "massRel": 50.0},
            {"id": "t", "name": f"三苯基膦（{where}）", "canonicalSmiles": TPP, "category": "Catalyst/Initiator" if where == "solid" else "Other Liquid", "molarMass": _mw(TPP), "massRel": tpp},
        ]
        pair = next(p for p in analyze_crosslink(comps, cure_temp_c=150)["pairs"] if p["ruleId"] == "epoxy+phenol")
        est = pair["judgement"]["onsetEstimate"]
        assert est["catMolPct"] == pytest.approx(1.0, rel=1e-9), where
        assert pair["judgement"]["onsetC"] == pytest.approx(66.9, abs=0.5), where
        assert "未依催化劑用量修正" not in est["notes"], where
