"""任務 P8-45：硬化動力學（反應程度、凝膠時間、烤完 Tg、95 % 所需時間）、硬化時間文字、實測 DSC 兩種升溫速率（KAS 活化能）。
只檢查程式有沒有照任務卡的公式與係數算對（D17）；預期值是任務卡第五節的數字；只用公開代表結構與公開數據（D75）。"""

from __future__ import annotations

import math
import time

import pytest

from moleform_core import catalyst_check as cc
from moleform_core import cure_kinetics as ck
from moleform_core import cure_prediction as cp
from moleform_core.crosslink import analyze_crosslink

K = 273.15
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
PHENOL_NOVOLAC = "[*:1]Cc1cc([*:2])ccc1O"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"


def _row(onset_c: float, ea_kj: float, rate: float = 10.0) -> dict:
    return {"onset_uncatalyzed_c": onset_c, "uncat_basis": "DSC", "uncat_rate_k_min": rate, "uncat_ea_kj_mol": ea_kj}


def _estimate(onset_c: float, ea_kj: float, cure_sec: float, pm: float = 0.0) -> dict:
    est = cc.onset_estimate(_row(onset_c, ea_kj), "uncatalyzed", cure_sec / 60.0)
    assert est is not None
    return {**est, "pmC": pm}


def _run(onset_c: float, ea_kj: float, cure_c: float, cure_sec: float, tg0: float, tg_inf: float, pm: float = 0.0, gel: float | None = 0.58) -> dict:
    # Tg 的完全固化值用（下限、上限）相同的一個數；卡片的 Tg 是 K
    return ck.compute_kinetics(_estimate(onset_c, ea_kj, cure_sec, pm), cure_c, tg0, (tg_inf, tg_inf), gel)


# 任務卡第五節：（DSC 起始, E, 硬化 °C, 秒, Tg0 K, 完全固化 Tg K, 反應 %, 烤完 Tg °C, 達 30 % 秒, 達 95 % 秒）
TABLE = {
    "a": (123, 69, 150, 180, 311, 473, 26.6, 69.1, 207, None),
    "b": (123, 69, 180, 600, 340, 523, 74.4, 186.5, 56.6, None),
    "c": (123, 69, 180, 3600, 340, 523, 76.0, 190.0, 56.6, None),
    "d": (123, 69, 220, 180, 340, 523, 90.9, 225.3, 12.8, None),
    "e": (230, 130, 250, 180, 311, 473, 26.8, 69.3, 206, 1729),
    "f": (123, 69, 250, 180, 340, 523, 100.0, 249.8, 4.9, 41.0),
}


@pytest.mark.parametrize("name", list(TABLE))
def test_card_table(name: str) -> None:
    onset, ea, tc, sec, tg0, tg_inf, x_pct, tg_c, t30, t95 = TABLE[name]
    est = _estimate(onset, ea, sec)
    # 達 30 %：把凝膠轉化率設成 0.30 就是「達 30 % 的時間」
    r = ck.compute_kinetics(est, tc, tg0, (tg_inf, tg_inf), 0.30)
    assert r["status"] == "ok"
    assert abs(r["conversion"]["value"] * 100 - x_pct) <= 0.3
    assert abs(r["tgAfterC"]["value"] - tg_c) <= 0.5
    t30_got = r["gel"]["sec"]
    assert t30_got is not None and abs(t30_got / t30 - 1) <= 0.01
    if t95 is None:
        assert r["t95"]["state"] == "unreachable"
    else:
        assert r["t95"]["state"] == "ok" and abs(r["t95"]["sec"] / t95 - 1) <= 0.01


def test_a_95_time_not_in_the_test_but_is_unreachable_or_long() -> None:
    # 任務卡：a 的 95 % 時間不列入測試；只確認算得出結果（有值或「達不到」）而不出錯
    r = _run(123, 69, 150, 180, 311, 473)
    assert r["t95"]["state"] in ("ok", "unreachable")


@pytest.mark.parametrize(
    "case,pm,low,high",
    [("a", 20, 10.3, 63.0), ("b", 20, 69.1, 75.6), ("e", 30, 4.9, 91.2)],
)
def test_card_ranges(case: str, pm: float, low: float, high: float) -> None:
    onset, ea, tc, sec, tg0, tg_inf, *_ = TABLE[case]
    r = _run(onset, ea, tc, sec, tg0, tg_inf, pm=pm)
    # 先用該案例的硬化時間算 T_iso，再加減 ±；T_iso 高＝反應慢＝範圍下限
    assert abs(r["conversion"]["low"] * 100 - low) <= 0.3
    assert abs(r["conversion"]["high"] * 100 - high) <= 0.3
    assert r["tgAfterC"]["low"] <= r["tgAfterC"]["value"] <= r["tgAfterC"]["high"]


@pytest.mark.parametrize("args,expected", [((150, 5, 171, 20), 95.9), ((140, 5, 175, 20), 53.8), ((200, 5, 220, 20), 126.4)])
def test_kas_activation_energy(args: tuple, expected: float) -> None:
    e, why = cc.kas_activation_energy(*args)
    assert why is None and e is not None and abs(e - expected) <= 0.2
    # 兩組顛倒填，結果相同
    e2, _ = cc.kas_activation_energy(args[2], args[3], args[0], args[1])
    assert e2 is not None and abs(e2 - e) < 1e-9


def test_kas_checks() -> None:
    assert cc.kas_activation_energy(150, 10, 160, 15)[0] is None  # 速率差不到 2 倍
    assert "2 倍" in (cc.kas_activation_energy(150, 10, 160, 15)[1] or "")
    assert "較高" in (cc.kas_activation_energy(150, 5, 140, 20)[1] or "")  # 速率高的起始溫度較低
    assert "不在" in (cc.kas_activation_energy(150, 5, 151, 20)[1] or "")  # E 太大
    assert cc.kas_activation_energy(150, 5, 150.0001, 20)[0] is None


def test_kas_used_by_onset_estimate_and_fallback() -> None:
    row = {"onset_uncatalyzed_c": 200.0, "uncat_basis": "DSC", "uncat_rate_k_min": 10.0, "uncat_ea_kj_mol": None}
    # 表沒有活化能：沒有第二組就不能換算；有第二組就算得出
    base = cc.onset_estimate(row, "uncatalyzed", 3.0, user_dsc={"onsetC": 150.0, "rateKMin": 5.0})
    assert base is not None and base["isothermalC"] is None and base["kas"] is None
    est = cc.onset_estimate(row, "uncatalyzed", 3.0, user_dsc={"onsetC": 150.0, "rateKMin": 5.0, "onsetC2": 171.0, "rateKMin2": 20.0})
    assert est is not None and est["isothermalC"] is not None and abs(est["eaKJMol"] - 95.9) <= 0.2
    assert est["kas"]["reason"] is None and cc.NOTE_KAS_USED in est["notes"] and est["pmC"] == 10.0
    # 檢查不符：改用表中活化能，原因記下來
    row2 = {**row, "uncat_ea_kj_mol": 69.0}
    bad = cc.onset_estimate(row2, "uncatalyzed", 3.0, user_dsc={"onsetC": 150.0, "rateKMin": 5.0, "onsetC2": 140.0, "rateKMin2": 20.0})
    assert bad is not None and bad["eaKJMol"] == 69.0 and bad["kas"]["eKJMol"] is None and bad["kas"]["reason"]
    # 沒有第二組：與 P8-44 相同
    same = cc.onset_estimate(row2, "uncatalyzed", 3.0, user_dsc={"onsetC": 150.0, "rateKMin": 5.0})
    assert same is not None and same["eaKJMol"] == 69.0 and same["kas"] is None


def test_valid_user_dsc_second_pair() -> None:
    ok = {"onsetC": 150, "rateKMin": 5}
    assert cc.valid_user_dsc(ok) is None
    assert cc.valid_user_dsc({**ok, "onsetC2": 171, "rateKMin2": 20}) is None
    assert cc.valid_user_dsc({**ok, "onsetC2": 171}) is not None  # 兩格要一起填
    assert cc.valid_user_dsc({**ok, "onsetC2": 500, "rateKMin2": 20}) is not None
    assert cc.valid_user_dsc({**ok, "onsetC2": 171, "rateKMin2": 99}) is not None


def test_step_convergence_and_speed() -> None:
    for name, (onset, ea, tc, sec, tg0, tg_inf, *_rest) in TABLE.items():
        est = _estimate(onset, ea, sec)
        t_k = tc + K
        k = ck.rate_constant(est["isothermalC"] + K, t_k, ea * 1000.0, sec)
        coarse = ck.integrate(k, t_k, tg0, tg_inf, steps_per_decade=ck.STEPS_PER_DECADE)
        fine = ck.integrate(k, t_k, tg0, tg_inf, steps_per_decade=ck.STEPS_PER_DECADE * 2)
        # 步長減半，結果差須小於 0.05 個百分點
        assert abs(coarse.x_at(sec) - fine.x_at(sec)) * 100 < 0.05, name
    t0 = time.perf_counter()
    ck.integrate(1.0, 523.0, 311.0, 473.0)
    assert time.perf_counter() - t0 < 0.2  # 單次計算不得超過 0.2 秒
    t0 = time.perf_counter()
    _run(123, 69, 250, 180, 340, 523)
    assert time.perf_counter() - t0 < 0.6  # 主值與上下限共三次，外加曲線


def test_no_vitrification_when_tg_unknown_or_literature_check() -> None:
    # 缺 Tg → 只算速率，標「未計入玻璃化」；一級反應解析解 x = 1 − exp(−k t)
    est = _estimate(230, 130, 3600)
    r = ck.compute_kinetics(est, 240.0, None, None, 0.58)
    assert r["status"] == "no-glass" and r["tgAfterC"] is None and r["glass"] is False and r["reason"]
    k = ck.rate_constant(est["isothermalC"] + K, 240 + K, 130000.0, 3600)
    assert abs(r["conversion"]["value"] - (1 - math.exp(-k * 3600))) < 5e-4
    # 公開文獻核對：未加催化劑的酚醛／環氧（230 °C、130 kJ/mol），240 °C、3600 秒、不計玻璃化 → 96.9 %
    assert abs(r["conversion"]["value"] * 100 - 96.9) <= 0.3
    # Tg 缺固化前或完全固化 Tg 的各種缺法
    assert ck.compute_kinetics(est, 240.0, 300.0, None, 0.58)["status"] == "no-glass"
    assert ck.compute_kinetics(est, 240.0, None, (400.0, 400.0), 0.58)["status"] == "no-glass"
    assert ck.compute_kinetics(est, 240.0, 400.0, (300.0, 300.0), 0.58)["status"] == "no-glass"  # 完全固化 Tg 不高於固化前


def test_cannot_compute_cases() -> None:
    est = _estimate(123, 69, 180)
    assert ck.compute_kinetics(est, None, 311.0, (473.0, 473.0), 0.58)["reason"] == "請在分析設定填硬化溫度"
    no_ea = cc.onset_estimate({"onset_uncatalyzed_c": 123.0, "uncat_basis": "DSC", "uncat_rate_k_min": 10.0, "uncat_ea_kj_mol": None}, "uncatalyzed", 3.0)
    r = ck.compute_kinetics(no_ea, 150.0, 311.0, (473.0, 473.0), 0.58)
    assert r["status"] == "missing" and r["reason"] == "缺活化能；在『用實測 DSC 校正』填兩種升溫速率就能算"
    assert ck.compute_kinetics(None, 150.0, 311.0, (473.0, 473.0), 0.58)["status"] == "missing"
    # 理論上不凝膠
    r = ck.compute_kinetics(est, 150.0, 311.0, (473.0, 473.0), None)
    assert r["gel"]["state"] == "no-gel" and r["gel"]["text"] == "理論上不會凝膠"


def test_gel_states() -> None:
    # 180 秒內到達、180 秒內未到（約需 207 秒）、36,000 秒內都沒到
    inside = _run(123, 69, 150, 180, 311, 473, gel=0.10)
    assert inside["gel"]["state"] == "within" and inside["gel"]["sec"] < 180
    after = _run(123, 69, 150, 180, 311, 473, gel=0.30)
    assert after["gel"]["state"] == "after" and abs(after["gel"]["sec"] / 207 - 1) <= 0.01
    never = _run(123, 69, 150, 180, 311, 473, gel=0.99)
    assert never["gel"]["state"] == "never" and never["gel"]["sec"] is None


def test_gel_does_not_slow_the_reaction() -> None:
    # 凝膠點只標示從何時開始不溶：改變凝膠轉化率，反應程度與 Tg 完全相同
    a = _run(123, 69, 180, 600, 340, 523, gel=0.2)
    b = _run(123, 69, 180, 600, 340, 523, gel=0.7)
    c = _run(123, 69, 180, 600, 340, 523, gel=None)
    assert a["conversion"] == b["conversion"] == c["conversion"] and a["tgAfterC"] == b["tgAfterC"] == c["tgAfterC"]


def test_vitrified_flag_and_curve() -> None:
    # b：180 °C、烤完 Tg 186.5 °C ＞ 硬化溫度 → 已玻璃化
    b = _run(123, 69, 180, 600, 340, 523)
    assert b["vitrified"] is True and b["kRatio"] < 0.1
    f = _run(123, 69, 250, 180, 340, 523)
    assert f["vitrified"] is False
    curve = b["curve"]
    assert curve[0]["sec"] == pytest.approx(1.0) and curve[-1]["sec"] == pytest.approx(36000.0)
    assert all(p2["x"] >= p1["x"] - 1e-12 for p1, p2 in zip(curve, curve[1:]))  # 反應程度不會倒退


def test_cure_time_text() -> None:
    assert cc.cure_time_text(3.0) == "180 秒"
    assert cc.cure_time_text(1 / 60) == "1 秒"
    assert cc.cure_time_text(9.9) == "594 秒"
    assert cc.cure_time_text(10.0) == "10 分鐘"
    assert cc.cure_time_text(60.0) == "60 分鐘"
    assert cc.cure_time_text(12.5) == "12.5 分鐘"
    assert cc.cure_time_text(600.0) == "600 分鐘"  # 36,000 秒


def _components(catalyst: bool) -> list[dict]:
    comps = [
        {"id": "p", "name": "酚醛", "category": "Polymer", "canonicalSmiles": PHENOL_NOVOLAC, "polymer": {"mw": 5000}},
        {"id": "e", "name": "DGEBA", "category": "Monomer", "canonicalSmiles": DGEBA, "molarMass": 340.4, "massRel": 100.0},
    ]
    if catalyst:
        comps.append({"id": "c", "name": "三苯基膦", "category": "Catalyst/Initiator", "canonicalSmiles": TPP, "molarMass": 262.3, "massRel": 1.0})
    return comps


def test_judgement_text_uses_seconds() -> None:
    r = analyze_crosslink(_components(False), cure_temp_c=150.0, cure_time_min=3.0)
    texts = " ".join(p["judgement"]["text"] for p in r["pairs"] if "judgement" in p)
    assert "180 秒" in texts or "分鐘" not in texts
    r60 = analyze_crosslink(_components(False), cure_temp_c=150.0, cure_time_min=60.0)
    assert all("分鐘" in p["judgement"]["text"] for p in r60["pairs"] if "judgement" in p and "約需" in p["judgement"]["text"])


def test_compute_cure_kinetics_wiring() -> None:
    # 只檢查接線：第 1 層不支援 → na；硬化溫度空白 → missing；有值 → 與 compute_kinetics 對得上
    from moleform_core.layer1 import prepare_layer1

    comps = [
        {"id": "e", "name": "DGEBA", "category": "Monomer", "canonicalSmiles": DGEBA, "molarMass": 340.4, "massRel": 100.0},
        {"id": "b", "name": "雙酚A", "category": "Monomer", "canonicalSmiles": "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1", "molarMass": 228.3, "massRel": 67.0},
    ]
    result = analyze_crosslink(comps, cure_temp_c=250.0, cure_time_min=3.0)
    solid = [{"id": c["id"], "name": c["name"], "category": c["category"], "canonicalSmiles": c["canonicalSmiles"], "amount": c["massRel"]} for c in comps]
    wt = {"e": 60.0, "b": 40.0}
    prep = prepare_layer1(result, solid, "wt%", wt)
    assert prep["ok"], prep
    blank = cp.compute_cure_kinetics(result, prep, None, None, None)
    assert blank["status"] == "missing" and blank["reason"] == "請在分析設定填硬化溫度"
    r = cp.compute_cure_kinetics(result, prep, {"status": "predicted", "tgK": 311.0}, {"status": "predicted", "low": {"tgK": 440.0}, "high": {"tgK": 500.0}}, 250.0)
    assert r["status"] == "ok" and r["cureTimeSec"] == 180.0 and r["ruleId"] == prep["ruleId"]
    assert abs(r["tgInfUsedC"] - (470.0 - K)) < 1e-9 and r["fullCureC"] == [440.0 - K, 500.0 - K]
    na = cp.compute_cure_kinetics(result, {"ok": False, "reason": "此反應體系（自由基鏈增長聚合）第 1 層尚未支援"}, None, None, 250.0)
    assert na["status"] == "na" and "尚未支援" in na["reason"]
    # 需要的催化劑沒加 → 沿用既有判定文字、不給數值
    pag = [{"id": "e", "name": "DGEBA", "category": "Monomer", "canonicalSmiles": DGEBA, "molarMass": 340.4, "massRel": 100.0}]
    assert pag  # 其他「必需」催化劑的情形由 test_p8_21 的判定文字測試涵蓋；這裡只確認文字被原樣帶出
    fake = {"pairs": [{"ruleId": "x", "judgement": {"catalystRole": "必需", "catalystAdded": False, "text": "可能不反應：缺少強酸", "reactionName": "甲＋乙", "onsetEstimate": None}}]}
    m = cp.compute_cure_kinetics(fake, {"ok": True, "ruleId": "x", "setup": {}}, None, None, 150.0)
    assert m["status"] == "missing" and m["reason"] == "可能不反應：缺少強酸"
