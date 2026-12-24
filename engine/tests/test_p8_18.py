"""任務 P8-18：完全固化 Tg 的網路基準（成分 Tg∞，不套用 −K/Mn）、純 DGEBA 的文獻 Tg、聚合物介電 ± 改用留一交叉驗證、
Mn 超出 K 資料範圍的說明。只檢查程式有沒有照公式算對（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import csv
import io
import os

import pytest

import moleform_engine as e
from moleform_core import component_kind as ck
from moleform_core import cure_prediction as cp
from moleform_core import property_methods as pm
from moleform_core.crosslink import analyze_crosslink

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "src", "data")
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC = "[*:1]c1cc(C[*:2])ccc1O"  # 公開配方①的寫法
PS = "[*:1]CC([*:2])c1ccccc1"
K_NOVOLAC = 76820.0  # tg_flory_k.csv novolac_phenol_general（不改）
TG_INF_NOVOLAC = 415.93


def _rows(name: str) -> list[dict[str, str]]:
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(io.StringIO(f.read())))


def _cure_formula_1(cure_temp_c: float = 150.0) -> dict:
    solid = [
        {"id": "dgeba", "name": "DGEBA", "canonicalSmiles": DGEBA, "category": "Resin", "amount": 60},
        {"id": "novolac", "name": "苯酚酚醛（Mn 700）", "canonicalSmiles": NOVOLAC, "category": "Crosslinker", "amount": 40, "polymer": {"mnInput": 700}},
    ]
    analysis = analyze_crosslink([{**solid[0], "molarMass": 340.41}, solid[1]])
    code, body = e.handle_crosslink_cure(
        {"result": analysis, "solid": {"unit": "wt", "components": solid}, "wtPct": {"dgeba": 60, "novolac": 40}, "mn": {"dgeba": 340.41, "novolac": 700}, "cureTempC": cure_temp_c}
    )
    assert code == 200 and body["supported"] is True
    return body


# ---------------------------------------------------------------- 一、網路基準


def test_formula_1_network_base_uses_tg_inf_not_mn_corrected() -> None:
    out = _cure_formula_1()
    tg0, tg_inf, m_crl = out["tg0"], out["tgInf"], out["mCrl"]["value"]
    # 固化前 Tg：DGEBA 文獻 Tg（−17.05 °C）與酚醛 Tg∞ − K/Mn 的 Fox 混合（60：40）
    nov0 = next(c for c in tg0["networkBase"]["components"] if c["id"] != "dgeba")["tg0K"]
    assert nov0 == pytest.approx(TG_INF_NOVOLAC - K_NOVOLAC / 700, abs=0.01)
    dg = -17.05 + 273.15
    assert tg0["tgK"] == pytest.approx(1 / (0.6 / dg + 0.4 / nov0))
    # 網路基準：酚醛的無限分子量 Tg（加回 K/Mn）；任務 P8-19 起 DGEBA 依結構用 DGEBA 系列的無限分子量 Tg（苯氧樹脂 96 °C）
    nb = tg0["networkBase"]
    assert nb["skipped"] == [] and "Fox & Loshaek" in nb["model"] and "13-1" in nb["model"]
    nov = next(c for c in nb["components"] if c["id"] != "dgeba")
    dgb = next(c for c in nb["components"] if c["id"] == "dgeba")
    assert dgb["tg0K"] == pytest.approx(dg) and dgb["tgInfK"] == pytest.approx(96 + 273.15)
    # 加回的 K/Mn 與固化前扣掉的相同；Tg∞ 是 P8-17 實際用的 Tg∞（表的 415.93 K 再經書的固定寫法微調，差 < 0.01 K）
    assert nov["addedBackK"] == pytest.approx(K_NOVOLAC / 700) and nov["tgInfK"] == pytest.approx(nov["tg0K"] + K_NOVOLAC / 700)
    assert nov["tgInfK"] == pytest.approx(TG_INF_NOVOLAC, abs=0.01)
    assert nb["tgK"] == pytest.approx(1 / (0.6 / dgb["tgInfK"] + 0.4 / nov["tgInfK"]))
    # 式 (6.13)：完全固化 Tg ＝ 網路基準 ＋ K_crl / M_crl
    assert tg_inf["low"]["tgK"] == pytest.approx(nb["tgK"] + cp.K_CRL_NIELSEN / m_crl)
    assert tg_inf["high"]["tgK"] == pytest.approx(nb["tgK"] + cp.K_CRL_BOOK_FIT / m_crl)
    assert tg_inf["deltaLowK"] == pytest.approx(cp.K_CRL_NIELSEN / m_crl)
    # Tg(x)：同一個 Pascault–Williams 式，端點是固化前 Tg 與完全固化 Tg
    pc = out["postCure"]
    for key in ("low", "high"):
        assert pc["maxConversion"][key] == pytest.approx(cp.max_conversion_at(tg0["tgK"], tg_inf[key]["tgK"], 423.15))
        assert pc["curve"][0][key]["tgK"] == pytest.approx(tg0["tgK"]) and pc["curve"][-1][key]["tgK"] == pytest.approx(tg_inf[key]["tgK"])
    assert 0 < pc["maxConversion"]["high"] < pc["maxConversion"]["low"] < 1


def test_without_mn_correction_base_equals_tg0() -> None:
    """沒有做分子量修正的成分（例如缺 K 的聚苯乙烯，用書的 Tg∞），網路基準＝固化前 Tg：這類體系的完全固化 Tg 不變。"""
    solid = [{"id": "P", "name": "PS", "category": "Resin", "canonicalSmiles": PS, "polymer": {"mnInput": 5000}, "tgChoice": "simple"}]
    # 任務 P8-42：有 Mn 時沒有 K 的聚苯乙烯改用通用 K 做分子量修正（網路基準會加回），所以「沒有做分子量修正」的例子改成沒有 Mn
    tg0 = cp.compute_tg0(solid, {"P": 100.0}, {"P": None})
    nb = tg0["networkBase"]
    assert nb["status"] == "predicted" and nb["tgK"] == pytest.approx(tg0["tgK"], rel=1e-12) and nb["components"][0]["addedBackK"] == 0.0
    corrected = cp.compute_tg0(solid, {"P": 100.0}, {"P": 5000.0})
    assert corrected["networkBase"]["components"][0]["addedBackK"] == pytest.approx(93000.0 / 5000.0)  # 通用 K 的修正量加回，基準是 Tg∞
    assert corrected["networkBase"]["tgK"] == pytest.approx(tg0["tgK"], rel=1e-12)


def test_old_direct_call_without_network_base_falls_back_to_tg0() -> None:
    tg0 = {"status": "predicted", "tgK": 373.0}
    out = cp.compute_tg_inf(tg0, {"status": "predicted", "value": 500.0})
    assert out["low"]["tgK"] == pytest.approx(451.0) and out["high"]["tgK"] == pytest.approx(477.0)


def test_only_oligomer_has_no_network_base() -> None:
    comps = [{"id": "d", "name": "DGEBA", "status": "ok", "solidFraction": 1.0, "kind": "oligomer", "tgK": 256.1}]
    nb = cp.network_base(comps)
    assert nb["status"] == "missing" and nb["skipped"] == ["DGEBA"]
    assert cp.compute_tg_inf({"status": "predicted", "tgK": 256.1, "networkBase": nb}, {"status": "predicted", "value": 500.0})["status"] == "missing"


# ---------------------------------------------------------------- 二、DGEBA 純樹脂 Tg


def test_dgeba_pure_resin_tg_literature_row() -> None:
    (row,) = [r for r in _rows("oligomer_literature.csv") if r["物性"] == "tg"]
    assert row["id"] == "OL003" and row["採用"] == "是" and row["review_status"] == "pending"
    assert row["採用值"] == "-17.05" and "256.1" in row["原文"]
    assert "DSC" in row["方法"] and "不含硬化劑" in row["方法"] and row["升溫速率"].startswith("0.3 K/min")
    assert "Djemour" in row["出處"] and "p. 39" in row["出處"] and "D39 補註 2" in row["出處"]
    lit = ck.literature(DGEBA, "tg")
    assert lit is not None and lit["value"] == pytest.approx(-17.05)


# ---------------------------------------------------------------- 三、介電 ±


def test_polymer_dielectric_uncertainty_is_loocv() -> None:
    u = pm.uncertainty("polymer", "dielectric_constant", "rdkit")
    # 任務 P8-19：描述值快取錯誤修正後重跑，1.56 → 1.53
    assert u is not None and u["value"] == pytest.approx(1.53) and u["n"] == 20 and "留一交叉驗證" in u["source"]
    # 估算值不變：g 照 P8-8
    assert pm.calibration()["rdkit"]["dielectric_constant"]["g"] == pytest.approx(3.05804)


# ---------------------------------------------------------------- 四、Mn 超出 K 的資料範圍


def test_mn_out_of_range_note() -> None:
    solid = [{"id": "n", "name": "苯酚酚醛", "category": "Crosslinker", "canonicalSmiles": NOVOLAC, "polymer": {"mnInput": 700}, "tgChoice": "simple"}]
    _, body = e.handle_tg_mixing({"components": solid, "wtPct": {"n": 100}, "mn": {"n": 700}})
    (c,) = body["components"]
    assert c["mnRangeNote"] == "Mn 超出 K 的資料範圍（780–1535 g/mol），為外插值" and c["tgNote"].startswith(c["mnRangeNote"])
    # 範圍內不加
    _, body = e.handle_tg_mixing({"components": solid, "wtPct": {"n": 100}, "mn": {"n": 1000}})
    (c,) = body["components"]
    assert "mnRangeNote" not in c and "外插" not in (c.get("tgNote") or "")
