"""任務 P8-29：共聚物 Tg ＝ 各單元先各自當均聚物算 Tg（同一個 tgChoice、參考材料 A、Mn），再依質量分率 wᵢ ∝ xᵢ·Mᵢ 以 Fox 式合併。
只檢查程式有沒有照規則算對（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import cure_prediction as cp
from moleform_core.component_tg import COPOLYMER_LABEL, COPOLYMER_SOURCE
from moleform_core.copolymer import analyze_polymer_units
from moleform_core import tg_public
from moleform_core.tg_mixing import fox_mix

ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23"  # 苊烯單元（書的 Yg 缺基團 → 新方法）
MMA = "[*:1]CC([*:2])(C)C(=O)OC"  # 甲基丙烯酸甲酯單元（書的基團加成）
PS = "[*:1]CC([*:2])c1ccccc1"
EMA = "[*:1]CC([*:2])(C)C(=O)OCC"  # 甲基丙烯酸乙酯單元（與 PMMA 同家族，相對 Tg 法的 Δα 適用）
MN = 15000
K = 273.15


def _comp(units: list[tuple[str, float]], basis: str = "mol", **extra: object) -> dict:
    polymer: dict = {"mwInput": 30000}
    if len(units) > 1:
        polymer.update({"units": [{"smiles": s, "fraction": f} for s, f in units], "fractionBasis": basis})
    return {"id": "c", "name": "共聚物", "category": "Resin", "canonicalSmiles": units[0][0], "polymer": polymer, **extra}


def _tg(comp: dict) -> dict:
    code, body = eng.handle_tg_mixing({"components": [comp], "wtPct": {"c": 100}, "mn": {"c": MN}})
    assert code == 200, body
    return body["components"][0]


def _x(x1: float, u1: str = ACE, u2: str = MMA, **extra: object) -> dict:
    """單元 1 的莫耳分率 x1（%）；0 與 100 是對應的均聚物（沒有 units，其餘設定不變）"""
    if x1 <= 0:
        return _comp([(u2, 100)], **extra)
    if x1 >= 100:
        return _comp([(u1, 100)], **extra)
    return _comp([(u1, x1), (u2, 100 - x1)], **extra)


# 兩端與均聚物的差距（< 1 K）只用不依賴 3D 描述值的組合檢查（跨平台數值相同）：書的基團加成的 PS／MMA（兩者 Tg 差不大，1 mol% 的影響 < 1 K），與相對 Tg 法的 EMA／MMA（A ＝ k／Tg 表的 PMMA）。
# 苊烯單元用新方法（RDKit 3D 描述值，Linux 與 Windows 的值有些微不同），只檢查單調與落在兩端之間。
SETTINGS = [
    ("simple", {"tgChoice": "simple"}, PS, MMA, True),
    ("relative", {"tgChoice": "relative", "referencePolymer": {"tableId": "PK02"}, "packingK": 0.66}, EMA, MMA, True),
    ("simple-new-method", {"tgChoice": "simple"}, ACE, MMA, False),
]


def test_ends_match_homopolymers_within_one_kelvin_and_curve_is_monotone() -> None:
    # 完成標準 1：單元 1 在 1 % 和 99 % 時，與對應均聚物（同 Mn、同算法）相差小於 1 K；中間各點單調
    for name, extra, u1, u2, check_ends in SETTINGS:
        homo1, homo2 = _tg(_x(100, u1, u2, **extra)), _tg(_x(0, u1, u2, **extra))
        assert homo1["status"] == "ok" and homo2["status"] == "ok", name
        low = _tg(_x(1, u1, u2, **extra))
        high = _tg(_x(99, u1, u2, **extra))
        if check_ends:
            assert abs(low["tgK"] - homo2["tgK"]) < 1, name  # 單元 1 只有 1 %：接近單元 2 的均聚物
            assert abs(high["tgK"] - homo1["tgK"]) < 1, name
        values = [homo2["tgK"]] + [_tg(_x(p, u1, u2, **extra))["tgK"] for p in range(10, 100, 10)] + [homo1["tgK"]]
        sign = 1 if homo1["tgK"] > homo2["tgK"] else -1
        assert all(sign * (b - a) > 0 for a, b in zip(values, values[1:])), (name, values)
        assert all(min(homo1["tgK"], homo2["tgK"]) <= v <= max(homo1["tgK"], homo2["tgK"]) for v in values), name


def test_value_is_fox_of_unit_homopolymers_with_mass_fractions() -> None:
    comp = _comp([(ACE, 30), (MMA, 70)], tgChoice="simple")
    c = _tg(comp)
    info = analyze_polymer_units(ACE, {"units": comp["polymer"]["units"], "fractionBasis": "mol"})["units"]
    w = [u["molFraction"] * u["mUnit"] for u in info]
    tgs = [_tg(_comp([(ACE, 100)], tgChoice="simple"))["tgK"], _tg(_comp([(MMA, 100)], tgChoice="simple"))["tgK"]]
    expected = 1 / sum(wi / sum(w) / t for wi, t in zip(w, tgs))
    assert c["tgSource"] == COPOLYMER_SOURCE and c["tgSourceLabel"] == COPOLYMER_LABEL
    assert c["tgK"] == pytest.approx(expected, rel=1e-12)
    assert [u["tgK"] for u in c["copolymerUnits"]] == pytest.approx(tgs, rel=1e-12)
    assert sum(u["massFraction"] for u in c["copolymerUnits"]) == pytest.approx(1)
    # 說明欄：共聚物算法名稱、各單元的 Tg 與使用的方法
    assert c["tgNote"].startswith(COPOLYMER_LABEL)
    assert "單元 1" in c["tgNote"] and "單元 2" in c["tgNote"] and c["tgNote"].count("公開資料的相似結構") == 2  # 任務 P8-51：兩個單元都在公開資料集內，各自走公開資料法（改版前：單元 1 新方法、單元 2 書的基團加成）
    assert min(tgs) < c["tgK"] < max(tgs)


def test_weight_basis_uses_given_mass_fractions() -> None:
    c = _tg(_comp([(ACE, 40), (MMA, 60)], basis="wt", tgChoice="simple"))
    tgs = [_tg(_comp([(ACE, 100)], tgChoice="simple"))["tgK"], _tg(_comp([(MMA, 100)], tgChoice="simple"))["tgK"]]
    assert c["tgK"] == pytest.approx(fox_mix([{"w": 0.4, "tgK": tgs[0]}, {"w": 0.6, "tgK": tgs[1]}]), rel=1e-12)


def test_uncertainty_is_propagated_from_units() -> None:
    c = _tg(_comp([(ACE, 30), (MMA, 70)], tgChoice="simple"))
    tg = c["tgK"]
    err = tg**2 * math.sqrt(sum((u["massFraction"] * u["uncertainty"]["value"] / u["tgK"] ** 2) ** 2 for u in c["copolymerUnits"]))
    assert c["tgUncertainty"]["value"] == pytest.approx(err, rel=1e-12)
    assert c["tgUncertainty"]["value"] < max(u["uncertainty"]["value"] for u in c["copolymerUnits"])
    assert "預估誤差 ±" in c["tgNote"]


def test_missing_unit_makes_copolymer_missing_and_names_the_unit() -> None:
    # 參考材料 A 是「沒有結構」的 k／Tg 表材料（PK43，SMILES 留空）：兩個單元都算不出 → 缺值，原因寫明單元與缺什麼
    c = _tg(_comp([(PS, 50), (MMA, 50)], tgChoice="relative", referencePolymer={"tableId": "PK43"}))
    assert c["status"] == "missing" and c["tgK"] is None
    assert "單元 1" in c["missingReason"] and "SMILES" in c["missingReason"]
    assert c["fallback"]["remedy"].startswith("可以：")


def test_non_positive_unit_tg_is_missing_not_an_error() -> None:
    # 相對 Tg 法對某個單元算出 ≤ 0 K 時，Fox 式無法合併：回缺值並說明（原本整個請求回 400）
    c = _tg(_comp([(ACE, 30), (MMA, 70)], tgChoice="relative", referencePolymer={"tableId": "PK02"}))
    assert c["status"] == "missing" and "單元 1" in c["missingReason"] and "Fox" in c["missingReason"]


def test_bad_composition_is_missing_with_reason() -> None:
    c = _tg(_comp([(ACE, 30), (MMA, 50)], tgChoice="simple"))
    assert c["status"] == "missing" and "共聚物組成有問題" in c["missingReason"]


def test_homopolymer_and_small_molecule_unchanged_by_unit_path() -> None:
    # 單一單元（沒有 units、或 units 只有一個）不走共聚物路徑
    h = _tg(_comp([(MMA, 100)], tgChoice="simple"))
    assert h["tgSource"] in ("book", "table", "newMethod", "publicTg") and "copolymerUnits" not in h
    one = _tg({**_comp([(MMA, 100)], tgChoice="simple"), "polymer": {"mwInput": 30000, "units": [{"smiles": MMA, "fraction": 100}], "fractionBasis": "mol"}})
    assert one["tgK"] == h["tgK"] and "copolymerUnits" not in one
    code, body = eng.handle_tg_mixing({"components": [{"id": "s", "name": "環己酮", "category": "Resin", "canonicalSmiles": "O=C1CCCCC1"}], "wtPct": {"s": 100}, "mn": {}})
    assert code == 200 and body["components"][0]["tgK"] is None


def test_component_source_label_and_method_id() -> None:
    code, body = eng.handle_tg_mixing({"components": [_comp([(ACE, 30), (MMA, 70)], tgChoice="simple")], "wtPct": {"c": 100}, "mn": {"c": MN}})
    assert code == 200
    assert body["componentSources"][0]["source"] == COPOLYMER_SOURCE
    assert body["components"][0]["methodId"] == "tg.copolymer_fox"
    assert body["quantity"]["value"] == pytest.approx(body["components"][0]["tgK"])  # 混合 Tg 讀同一個成分 Tg


def test_cure_tg0_and_network_base_read_component_tg() -> None:
    # 使用者 2026-12-17 決定：固化前 Tg 與網路基準對共聚物讀成分 Tg（沒選算法時照「簡易」）
    expected = _tg(_comp([(ACE, 30), (MMA, 70)], tgChoice="simple"))
    for extra in ({"tgChoice": "simple"}, {}):
        r = cp.compute_tg0([_comp([(ACE, 30), (MMA, 70)], **extra)], {"c": 100.0}, {"c": MN})
        assert r["status"] == "predicted" and r["tgK"] == pytest.approx(expected["tgK"], rel=1e-12)
        assert r["networkBase"]["tgK"] == pytest.approx(expected["tgK"], rel=1e-12)
        assert r["uncertainty"]["value"] == pytest.approx(expected["tgUncertainty"]["value"], rel=1e-12)


def test_cte_below_tg_reads_adopted_component_tg() -> None:
    # Tg 以下（式 4.27）用成分明細採用的 Tg：請求帶採用的 tgK 時，熱膨脹的 Tg 就是它
    adopted = _tg(_comp([(ACE, 30), (MMA, 70)], tgChoice="simple"))
    units = [{"smiles": ACE, "fraction": 30}, {"smiles": MMA, "fraction": 70}]
    code, reply = eng.handle_cte({"smiles": ACE, "units": units, "fractionBasis": "mol", "tgK": adopted["tgK"], "tgSourceLabel": adopted["tgSourceLabel"]})
    assert code == 200
    assert reply["glassyFromTg"]["tgK"] == adopted["tgK"]


GOLDEN = {"novolac": 306.1855123199138, "paa": 442.24652386059455, "pmma": 377.6223776223777}  # 都是書的基團加成，不依賴 3D 描述值


# ---- 均聚物、小分子、配方①② 不變（數值取自 P8-28 的程式；改前改後逐位相同，見報告） ----
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"
PAA_UNIT = "[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1"


def test_recipes_1_and_2_component_tg_are_unchanged() -> None:
    novolac = {"id": "n", "name": "酚醛", "category": "Crosslinker", "canonicalSmiles": NOVOLAC_UNIT, "polymer": {"mnInput": 700}, "tgChoice": "simple"}
    code, body = eng.handle_tg_mixing({"components": [novolac], "wtPct": {"n": 100}, "mn": {"n": 700}})
    assert code == 200 and body["components"][0]["tgK"] == pytest.approx(GOLDEN["novolac"], rel=1e-12)
    paa = {"id": "p", "name": "PAA", "category": "Resin", "canonicalSmiles": PAA_UNIT, "polymer": {"mwInput": 60000}, "tgChoice": "simple"}
    code, body = eng.handle_tg_mixing({"components": [paa], "wtPct": {"p": 100}, "mn": {"p": 30000}})
    # 任務 P8-51：PAA 在公開資料集內（相似度 ≥ 0.65），改走公開資料法（改版前走新方法 GOLDEN["paa"]，差異記在報告）；酚醛的相似度 0.56 維持原方法與原值
    assert code == 200 and body["components"][0]["tgSource"] == "publicTg"
    assert body["components"][0]["tgK"] == pytest.approx(tg_public.predict(PAA_UNIT)["tgK"] - 93000.0 / 30000.0, rel=1e-9)  # 沒有 K、Tg ≥ 300 K：通用 K 修正
    pmma = _tg(_comp([(MMA, 100)], tgChoice="simple"))
    # 任務 P8-42 C：沒有 K 的重複單元有 Mn 時，Tg ＝ 無限分子量 Tg − 93,000/Mn（舊值 377.62 K ＝ 未做分子量修正的無限分子量 Tg）
    # 任務 P8-51：PMMA 的無限分子量 Tg 改取公開資料法（106.6 °C；改版前書的基團加成 GOLDEN["pmma"] ＝ 377.62 K），扣掉的修正量不變
    pub = tg_public.predict(MMA)["tgK"]
    assert pmma["tgInfGroupK"] == pytest.approx(pub, rel=1e-12)
    assert pmma["tgK"] == pytest.approx(pub - 93000.0 / MN, rel=1e-12)


