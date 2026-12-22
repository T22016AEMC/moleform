"""任務 P8-25：溶劑黏度（Joback 式 12、以文獻值為基準的溫度換算）與混合溶劑黏度（Grunberg–Nissan）。
只檢查程式有沒有照公式算對（D17）；對照範例：Joback & Reid 1987 論文 Table V（對二氯苯）、thermo 0.6.1 說明頁的丙酮與 2-甲酚例子；只用公開代表結構（D75）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import method_catalog as mc
from moleform_core import viscosity as v

ETHYL_LACTATE = "CCCCCC(C)=O"  # 任務 P8-36：乳酸乙酯補了 25 °C 的文獻值，改用仍沒有黏度文獻值的 2-庚酮當「不在資料表」的例子（變數名稱沿用）
MEK = "CCC(C)=O"
TOLUENE = "Cc1ccccc1"


def _at(smiles: str, t: float = 25.0, **extra: object) -> dict:
    return v.solvent_viscosity({"smiles": smiles, **extra}, t)["atTemperature"]


def test_joback_table_iv_v_p_dichlorobenzene() -> None:
    # 論文 Table IV：–Cl ×2、環 =CH– ×4、環 =C< ×2 → Σ(ηA) = 1798.0、Σ(ηB) = −4.612、Σ(tc) = 0.0824；Table V：MW 147.0
    b = v.joback_viscosity_basis("Clc1ccc(Cl)cc1")
    assert b["status"] == "ok"
    assert b["sumA"] == pytest.approx(1798.0, abs=0.05) and b["sumB"] == pytest.approx(-4.612, abs=1e-9) and b["sumTc"] == pytest.approx(0.0824, abs=1e-9)
    assert b["mw"] == pytest.approx(147.0, abs=0.01)
    # Table V：ηL(333.8) = 7.26e-4、(374.4) = 4.92e-4、(403.1) = 3.91e-4、(423.3) = 3.40e-4 N·s/m²（式 12）
    for t_k, paper in ((333.8, 7.26e-4), (374.4, 4.92e-4), (403.1, 3.91e-4), (423.3, 3.40e-4)):
        assert v.joback_eta_mpas(b, t_k) / 1000.0 == pytest.approx(paper, rel=0.01)
    # 式 4：Tb 用實驗值 447.3 K → Tc = 681 K（Table V）
    assert v.joback_critical_temperature(b["sumTc"], 447.3) == pytest.approx(681.0, abs=0.5)


def test_joback_matches_thermo_examples() -> None:
    # thermo 0.6.1 說明頁：丙酮 mul_coeffs = [839.11, −14.99]（＝ Σ(ηA) − 597.82、Σ(ηB) − 11.202）；Tc({CH3×2, C=O}, Tb = 322.11) = 500.559
    b = v.joback_viscosity_basis("CC(C)=O")
    assert b["sumA"] - v.JOBACK_ETA_C1 == pytest.approx(839.11, abs=1e-9)
    assert b["sumB"] - v.JOBACK_ETA_C2 == pytest.approx(-14.99, abs=1e-9)
    assert v.joback_critical_temperature(b["sumTc"], 322.11) == pytest.approx(500.559, abs=5e-4)
    # J.mul(300) = 0.000294038 Pa·s（thermo 用 MW = 58.0419；本引擎用 RDKit 平均分子量 58.080，差 0.07 %）
    assert v.joback_eta_mpas(b, 300.0) / 1000.0 == pytest.approx(0.000294038, rel=2e-3)
    # 2-甲酚（Tb = 464.15）：thermo 說明頁的 Tc = 692.64
    c = v.joback_viscosity_basis("Cc1ccccc1O")
    assert v.joback_critical_temperature(c["sumTc"], 464.15) == pytest.approx(692.64, abs=0.01)


def test_table_value_at_same_temperature_is_literature() -> None:
    q = _at(MEK)
    assert q["value"] == 0.4 and q["status"] == "literature" and q["method"] == "literature" and "uncertainty" not in q
    q = _at("CN1CCCC1=O")  # NMP：資料表 25 °C 1.65 mPa·s
    assert q["value"] == 1.65 and q["status"] == "literature"


def test_anchor_conversion_uses_joback_temperature_coefficient_only() -> None:
    # THF 資料表 20 °C 0.53 mPa·s；25 °C 以文獻值為基準換算，不附 ±
    q = _at("C1CCOC1", 25.0)
    b = v.joback_viscosity_basis("C1CCOC1")
    hand = 0.53 * math.exp((b["sumA"] - 597.82) * (1 / 298.15 - 1 / 293.15))
    assert q["value"] == pytest.approx(hand) and q["status"] == "換算值" and q["method"] == "joback_anchor"
    assert "uncertainty" not in q and "以 20 °C 文獻值" in q["note"]
    assert q["methodId"] == "viscosity.joback_anchor"


def test_estimate_for_solvent_not_in_table_has_plus_minus() -> None:
    # 2-庚酮不在溶劑資料表的黏度裡（資料表只有它的其他物性；任務 P8-36 前這裡用乳酸乙酯）：25 °C 用 Joback 式 12，狀態「估算值」，± ＝ 檢驗結果的平均絕對百分比誤差
    q = _at(ETHYL_LACTATE)
    b = v.joback_viscosity_basis(ETHYL_LACTATE)
    hand = b["mw"] * math.exp((b["sumA"] - 597.82) / 298.15 + b["sumB"] - 11.202) * 1000.0
    assert q["value"] == pytest.approx(hand) and q["status"] == "predicted" and q["method"] == "joback"
    u = q["uncertainty"]
    assert u["relativePercent"] == pytest.approx(20.2) and u["value"] == pytest.approx(hand * 0.202) and "平均相對誤差" in u["basis"]
    assert q["methodId"] == "viscosity.joback"
    # 同一個結構經由資料表 id 查：資料表沒有黏度，也走 Joback
    code, body = eng.handle_viscosity({"solvents": [{"solventId": "2_heptanone"}], "temperatureC": 25})
    assert code == 200 and body["solvents"][0]["atTemperature"]["value"] == pytest.approx(hand)


def test_out_of_range_note() -> None:
    # 甲苯 Tc（式 4，Tb 取資料表 110.6 °C）；0.7·Tc 以上或熔點以下照算並註明外插
    q = _at(TOLUENE, 25.0)
    assert q["status"] == "literature"
    hot = _at("CCCCCC", 250.0)  # 己烷（不在資料表）：250 °C 遠高於 0.7·Tc
    assert hot["value"] is not None and "超出 Joback 黏度式的適用範圍（熔點至 0.7 Tc），為外插值" in hot["note"]
    ok = _at("CCCCCC", 25.0)
    assert "超出" not in ok["note"]


def test_missing_group_names_the_group() -> None:
    # ④ 環己酮：資料表有 25 °C 的值（文獻值照用）；改 40 °C 要用 Joback 溫度係數，但環羰基在論文表中沒有 ηA、ηB → 缺值並寫明基團
    assert _at("O=C1CCCCC1", 25.0)["status"] == "literature"
    q = _at("O=C1CCCCC1", 40.0)
    assert q["value"] is None and q["status"] == "missing" and ">C=O（環）" in q["reason"]
    # 不在資料表、含氮：直接估算也缺值（寫明基團）
    q = _at("CCN(CC)CC", 25.0)
    assert q["value"] is None and "基團" in q["reason"]


def test_andrade_parameters_take_priority_over_joback() -> None:
    q = _at("C1CCOC1", 25.0, andrade={"B": 0.02, "energyKjMol": 10.0})
    assert q["method"] == "andrade" and q["value"] == pytest.approx(0.02 * math.exp(10000.0 / (8.314462618 * 298.15)))


def test_grunberg_nissan_mek_toluene_equal_moles() -> None:
    # MEK＋甲苯 50:50（莫耳）：兩者都用資料表值 → exp(0.5 ln 0.40 + 0.5 ln 0.56)；質量 ＝ 莫耳 × 分子量
    mw_mek = v.solvent_viscosity({"smiles": MEK}, 25)["molarMass"]
    mw_tol = v.solvent_viscosity({"smiles": TOLUENE}, 25)["molarMass"]
    r = v.compute_viscosity({"temperatureC": 25, "solvents": [{"smiles": MEK, "massG": 0.5 * mw_mek}, {"smiles": TOLUENE, "massG": 0.5 * mw_tol}]})
    q = r["mixture"]["viscosity"]
    assert q["value"] == pytest.approx(math.exp(0.5 * math.log(0.40) + 0.5 * math.log(0.56)))
    assert q["status"] == "predicted" and "交互作用參數未校正（Gij ＝ 0）" in q["note"] and "uncertainty" not in q
    assert [f["moleFraction"] for f in r["mixture"]["fractions"]] == pytest.approx([0.5, 0.5])
    assert q["methodId"] == "viscosity.grunberg_nissan"


def test_grunberg_nissan_three_solvents_and_weighted_pm() -> None:
    # 三種溶劑（交互作用項逐對相加，Gij = 0 → 只剩 Σ xi ln ηi）；2-庚酮有 ±、其餘沒有 → ± ＝ 2-庚酮莫耳分率 × 20.2 %
    items = [{"smiles": ETHYL_LACTATE, "massG": 30.0}, {"smiles": MEK, "massG": 50.0}, {"smiles": TOLUENE, "massG": 20.0}]
    r = v.compute_viscosity({"temperatureC": 25, "solvents": items})
    sv = r["solvents"]
    mols = [it["massG"] / s["molarMass"] for it, s in zip(items, sv)]
    xs = [m / sum(mols) for m in mols]
    hand = math.exp(sum(x * math.log(s["atTemperature"]["value"]) for x, s in zip(xs, sv)))
    q = r["mixture"]["viscosity"]
    assert q["value"] == pytest.approx(hand)
    assert q["uncertainty"]["relativePercent"] == pytest.approx(xs[0] * 20.2) and q["uncertainty"]["value"] == pytest.approx(hand * xs[0] * 0.202)
    assert "未含交互作用參數的誤差" in q["uncertainty"]["basis"]


def test_mixture_missing_names_the_solvent() -> None:
    # 缺質量
    r = v.compute_viscosity({"temperatureC": 25, "solvents": [{"smiles": MEK, "massG": 10.0}, {"smiles": TOLUENE}]})
    q = r["mixture"]["viscosity"]
    assert q["value"] is None and "Toluene" in q["reason"] and "沒有質量" in q["reason"]
    # 缺黏度：DMSO 的文獻值在 25 °C（任務 P8-26 起），環境溫度 30 °C 要換算但硫基團不在 Joback 表 → 缺值並寫明溶劑
    r = v.compute_viscosity({"temperatureC": 30, "solvents": [{"smiles": MEK, "massG": 10.0}, {"smiles": "CS(C)=O", "massG": 10.0}]})
    q = r["mixture"]["viscosity"]
    assert q["value"] is None and "Dimethyl sulfoxide" in q["reason"] and "缺黏度" in q["reason"]


def test_catalog_has_the_three_new_methods_and_engine_keys() -> None:
    ids = mc.method_ids()
    for i in ("viscosity.joback", "viscosity.joback_anchor", "viscosity.grunberg_nissan"):
        assert i in ids
    assert mc.method_id("solvent_viscosity", "joback") == "viscosity.joback"
    assert mc.method_id("solvent_viscosity", "joback_anchor") == "viscosity.joback_anchor"
    assert mc.method_id("solvent_viscosity", "grunberg_nissan") == "viscosity.grunberg_nissan"
    assert not hasattr(v, "MIXTURE_MISSING")
