"""任務 P8-39：交聯起始溫度依硬化時間與催化劑用量換算、判定、結果頁用的說明欄位。
只檢查程式有沒有照卡片的公式算對（D17）；只用公開代表結構（D75）。溫度容許 0.1 °C。"""

from __future__ import annotations

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

import moleform_engine as e
from moleform_core import catalyst_check as cc
from moleform_core.crosslink import analyze_crosslink

BADGE = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
BPA = "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"
PA = "O=C1OC(=O)c2ccccc12"
DMBA = "CN(C)Cc1ccccc1"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"
DDM = "Nc1ccc(Cc2ccc(N)cc2)cc1"
NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"


def _row(rule_id: str) -> dict:
    return cc.load_reaction_temperature()[rule_id]


def _est(rule_id: str, kind: str, minutes: float = 60.0, pct: float | None = None) -> dict:
    est = cc.onset_estimate(_row(rule_id), kind, minutes, pct)
    assert est is not None
    return est


# ---------------------------------------------------------------- 資料表


def test_table_has_bases_for_every_onset() -> None:
    table = cc.load_reaction_temperature()
    assert len(table) == 60 and all(r["review_status"] == "pending" for r in table.values())  # 任務 P8-48：新增 3 列（環氧＋羧酸、丙烯酸＋熱／光起始劑）；P8-49：再新增 2 列（甘脲＋酚、甘脲＋醇）
    with_onset = [r for r in table.values() if r["onset_uncatalyzed_c"] is not None or r["onset_catalyzed_c"] is not None]
    assert len(with_onset) == 43  # 任務 P8-48：環氧＋羧酸有兩個起始溫度；P8-49：甘脲兩列有加催化劑的起始溫度 95 °C（恆溫）；P8-50：再補 18 條（43 條表中有起始溫度）
    for r in table.values():
        assert (r["onset_uncatalyzed_c"] is None) == (r["uncat_basis"] == "")
        assert (r["onset_catalyzed_c"] is None) == (r["cat_basis"] == "")
        for col in ("uncat_basis", "cat_basis"):
            assert r[col] in ("", "DSC", "恆溫")
    # 可換算的反應數（基準為 DSC、升溫速率與活化能都有值）：無催化 8 個（含 DSC 無催化的 8 條）
    convertible = [
        (r["rule_id"], k)
        for r in table.values()
        for k, pre in (("uncatalyzed", "uncat"), ("catalyzed", "cat"))
        if r[f"{pre}_basis"] == "DSC" and r[f"{pre}_rate_k_min"] is not None and r[f"{pre}_ea_kj_mol"] is not None
    ]
    assert len({rid for rid, _k in convertible}) == 20  # 任務 P8-48：環氧＋羧酸（DSC 10 K/min、活化能齊全）；P8-50：再加 11 條（甲階酚醛 3、三聚氰胺＋酚 2、馬來醯亞胺＋丙烯基、環氧＋二級芳香胺、馬來醯亞胺＋二級芳香胺、苯并㗁嗪＋環氧、環氧＋氰酸酯、矽氫化加成）


# ---------------------------------------------------------------- 八個單元測試（卡片「預期結果」）


@pytest.mark.parametrize(
    "rule,kind,minutes,pct,corrected,isothermal",
    [
        ("epoxy+phenol", "uncatalyzed", 60, None, None, 177.6),  # 甲
        ("epoxy+phenol", "uncatalyzed", 120, None, None, 168.8),  # 乙
        ("epoxy+phenol", "catalyzed", 60, 1.0, 123.0, 66.9),  # 丙
        ("epoxy+phenol", "catalyzed", 60, 0.5, 136.6, 77.8),  # 丁
        ("epoxy+anhydride", "catalyzed", 30, 1.38, 127.8, 86.2),  # 戊（參考用量 0.69 mol%）
        ("benzoxazine.ring_opening", "uncatalyzed", 60, None, None, 137.7),  # 己
        ("maleimide.homopolymerization", "uncatalyzed", 60, None, None, 143.1),  # 庚
        ("epoxy+amine.primary.aromatic", "uncatalyzed", 60, None, None, 61.2),  # 辛
    ],
    ids=["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛"],
)
def test_card_unit_cases(rule: str, kind: str, minutes: float, pct: float | None, corrected: float | None, isothermal: float) -> None:
    est = _est(rule, kind, minutes, pct)
    assert est["converted"] is True and est["pmC"] == (30.0 if kind == "uncatalyzed" else 20.0)  # 任務 P8-44 B4：± 15 → 30（未加催化劑）／20（加催化劑）
    assert est["isothermalC"] == pytest.approx(isothermal, abs=0.1)
    assert est["onsetC"] == est["isothermalC"]
    if corrected is None:
        assert est["correctedC"] is None
    else:
        assert est["correctedC"] == pytest.approx(corrected, abs=0.1)


def test_catalyst_ratio_is_clamped_to_tenth_and_ten() -> None:
    low = _est("epoxy+phenol", "catalyzed", 60, 0.001)
    assert low["ratio"] == 0.1 and cc.NOTE_RATIO_CLAMPED in low["notes"]
    assert low["correctedC"] == pytest.approx(_est("epoxy+phenol", "catalyzed", 60, 0.1)["correctedC"])
    high = _est("epoxy+phenol", "catalyzed", 60, 500.0)
    assert high["ratio"] == 10.0 and cc.NOTE_RATIO_CLAMPED in high["notes"]
    assert cc.NOTE_RATIO_CLAMPED not in _est("epoxy+phenol", "catalyzed", 60, 1.0)["notes"]


def test_no_correction_when_amount_unknown_or_not_applicable() -> None:
    est = _est("epoxy+phenol", "catalyzed", 60, None)
    assert est["correctedC"] is None and cc.NOTE_NO_CATALYST_CORRECTION in est["notes"]
    assert est["isothermalC"] == pytest.approx(_est("epoxy+phenol", "catalyzed", 60, 1.0)["isothermalC"], abs=1e-9)  # 用量等於參考用量時，修正量為 0
    # 沒有 cat_ref_mol_pct 的反應：不修正，也不寫「未依催化劑用量修正」
    est = _est("cyanate.trimerization", "catalyzed", 60, None)
    assert est["correctedC"] is None and cc.NOTE_NO_CATALYST_CORRECTION not in est["notes"]
    # 無催化的起始溫度不受催化劑用量影響
    assert _est("epoxy+phenol", "uncatalyzed", 60, 5.0)["correctedC"] is None


def test_isothermal_basis_is_used_as_is_without_pm() -> None:
    est = _est("epoxy+amine.primary.aliphatic", "uncatalyzed", 60)
    assert est["onsetC"] == 25.0 and est["pmC"] is None and est["converted"] is False
    assert est["notes"] == [cc.NOTE_NO_TIME_CONVERSION]
    # DSC 但缺升溫速率與活化能：直接用表中的值
    est = _est("novolac+hmta", "uncatalyzed", 60)
    assert est["onsetC"] == 150.0 and est["pmC"] is None and cc.NOTE_NO_TIME_CONVERSION in est["notes"]
    assert cc.onset_estimate(_row("hydrosilylation"), "uncatalyzed") is None


def test_longer_cure_time_lowers_onset() -> None:
    assert _est("epoxy+phenol", "uncatalyzed", 1)["onsetC"] > _est("epoxy+phenol", "uncatalyzed", 60)["onsetC"] > _est("epoxy+phenol", "uncatalyzed", 600)["onsetC"]


# ---------------------------------------------------------------- 判定文字（卡片第 7、8 點）


def _judge_new(role: str, cls: str, rule: str, kind: str, added: bool, temp: float | None, minutes: float = 60.0) -> dict:
    est = _est(rule, kind, minutes)
    unc, cat = (est, None) if kind == "uncatalyzed" else (None, est)
    return cc.judge_reaction(role, cls, None if unc is None else unc["onsetC"], None if cat is None else cat["onsetC"], added, temp, unc, cat)


def test_converted_thresholds_and_texts() -> None:
    cls = "三級胺、咪唑或膦"
    # 任務 P8-44 B4：無催化 177.6 ± 30：>= 207.6 會反應；147.6–207.6 請確認；< 147.6 可能不反應（原 ± 15：192.6／162.6）
    r = _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, 210)  # 舊：200 °C
    assert (r["text"], r["level"]) == (f"會反應（未加{cls}，速度較慢）", cc.OK)
    r = _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, 207.5)  # 舊：192.5
    assert r["level"] == cc.CONFIRM and r["text"] == f"接近起始溫度（約 178 ± 30 °C，60 分鐘），請確認（未加{cls}）"
    assert _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, 207.7)["level"] == cc.OK  # 舊：192.7
    assert _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, 147.7)["level"] == cc.CONFIRM  # 舊：162.7
    r = _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, 120)  # 舊：150
    assert (r["text"], r["level"], r["onsetPmC"]) == (f"可能不反應：未加{cls}，硬化 60 分鐘約需 178 ± 30 °C 以上才開始反應", cc.WARN, 30.0)
    # 不需催化劑：沒有「未加」字樣
    r = _judge_new("不需", "", "epoxy+amine.primary.aromatic", "uncatalyzed", False, 30)
    assert r["text"] == "可能不反應：硬化 60 分鐘約需 61 ± 30 °C 以上才開始反應" and r["level"] == cc.WARN
    r = _judge_new("不需", "", "epoxy+amine.primary.aromatic", "uncatalyzed", False, 60)
    assert r["text"] == "接近起始溫度（約 61 ± 30 °C，60 分鐘），請確認" and r["level"] == cc.CONFIRM
    assert _judge_new("不需", "", "epoxy+amine.primary.aromatic", "uncatalyzed", False, 100)["text"] == "會反應"
    # 沒設硬化溫度與缺資料的寫法不變
    r = _judge_new("加速", cls, "epoxy+phenol", "uncatalyzed", False, None)
    assert r["text"] == f"請確認：未加{cls}；未設定硬化溫度（無催化時約需 178 °C 以上）" and r["level"] == cc.CONFIRM
    assert _judge_new("不需", "", "epoxy+amine.primary.aromatic", "uncatalyzed", False, None)["text"] == "會反應（未設定硬化溫度，未檢查溫度）"


def test_not_converted_values_keep_the_old_thresholds_and_texts() -> None:
    r = _judge_new("不需", "", "epoxy+amine.primary.aliphatic", "uncatalyzed", False, 20)
    assert (r["text"], r["level"], r["onsetPmC"]) == ("可能不反應：硬化溫度低於約 25 °C", cc.WARN, None)
    assert _judge_new("不需", "", "epoxy+amine.primary.aliphatic", "uncatalyzed", False, 25)["text"] == "會反應"
    r = _judge_new("加速", "酸", "isocyanate+alcohol", "uncatalyzed", False, 40)
    assert r["text"] == "可能不反應：未加酸，無催化時約需 60 °C 以上" and r["level"] == cc.WARN


# ---------------------------------------------------------------- 用配方走一遍


def _comp(i: int, smiles: str, category: str = "Resin", **extra: object) -> dict:
    mw = Descriptors.MolWt(Chem.MolFromSmiles(smiles)) if "*" not in smiles else None
    return {"id": f"c{i}", "name": f"成分{i}", "canonicalSmiles": smiles, "category": category, **({"molarMass": mw} if mw else {}), **extra}


def _pair(components: list[dict], rule: str, temp: float | None, minutes: float | None = None) -> dict:
    kwargs = {} if minutes is None else {"cure_time_min": minutes}
    return next(p for p in analyze_crosslink(components, cure_temp_c=temp, **kwargs)["pairs"] if p["ruleId"] == rule)


def test_recipe_one_three_temperatures() -> None:
    """配方①（DGEBA＋苯酚酚醛 Mn 700＋MEK，未加催化劑，60 分鐘）：任務 P8-44 起 ± 30：100 可能不反應、170 請確認、220 會反應（原 ± 15：150、170、200）。"""
    comps = [
        {"id": "a", "name": "DGEBA", "canonicalSmiles": BADGE, "category": "Resin", "molarMass": 340.4},
        {"id": "b", "name": "苯酚酚醛", "canonicalSmiles": NOVOLAC_UNIT, "category": "Crosslinker", "polymer": {"mnInput": 700}},
        {"id": "c", "name": "MEK", "canonicalSmiles": "CCC(C)=O", "category": "Solvent", "molarMass": 72.1},
    ]
    j150 = _pair(comps, "epoxy+phenol", 100)["judgement"]
    assert j150["level"] == cc.WARN and round(j150["onsetC"]) == 178 and j150["onsetPmC"] == 30.0
    assert j150["text"].startswith("可能不反應：未加三級胺、咪唑或膦，硬化 60 分鐘約需 178 ± 30 °C")
    assert _pair(comps, "epoxy+phenol", 170)["judgement"]["text"] == "接近起始溫度（約 178 ± 30 °C，60 分鐘），請確認（未加三級胺、咪唑或膦）"
    assert _pair(comps, "epoxy+phenol", 220)["judgement"]["level"] == cc.OK
    # 硬化時間改變 → 起始溫度與文字改變
    assert _pair(comps, "epoxy+phenol", 150, 120)["judgement"]["onsetC"] == pytest.approx(168.8, abs=0.1)
    assert _pair(comps, "epoxy+phenol", 150, 120)["judgement"]["cureTimeMin"] == 120


def test_catalyst_amount_from_mass_and_molar_mass() -> None:
    """催化劑用量（mol%）＝ 催化劑分子莫耳數 ÷ 環氧基莫耳數 × 100（DGEBA 每分子 2 個環氧基）。"""
    n_epoxide = 100.0 / Descriptors.MolWt(Chem.MolFromSmiles(BADGE)) * 2
    tpp_mass = 0.01 * n_epoxide * Descriptors.MolWt(Chem.MolFromSmiles(TPP))  # 1 mol%
    comps = [_comp(0, BADGE, massRel=100.0), _comp(1, BPA, massRel=60.0), _comp(2, TPP, "Catalyst/Initiator", massRel=tpp_mass)]
    j = _pair(comps, "epoxy+phenol", 150)["judgement"]
    est = j["onsetEstimate"]
    assert est["kind"] == "catalyzed" and est["catMolPct"] == pytest.approx(1.0, rel=1e-9)
    assert est["correctedC"] == pytest.approx(123.0, abs=0.1) and j["onsetC"] == pytest.approx(66.9, abs=0.1)
    assert j["text"] == "會反應"
    # 0.5 mol%
    comps[2] = _comp(2, TPP, "Catalyst/Initiator", massRel=tpp_mass / 2)
    est = _pair(comps, "epoxy+phenol", 150)["judgement"]["onsetEstimate"]
    assert est["correctedC"] == pytest.approx(136.6, abs=0.1) and est["isothermalC"] == pytest.approx(77.8, abs=0.1)


def test_catalyst_amount_unknown_leaves_value_and_adds_note() -> None:
    comps = [_comp(0, BADGE), _comp(1, BPA), _comp(2, TPP, "Catalyst/Initiator")]  # 沒有 massRel
    est = _pair(comps, "epoxy+phenol", 150)["judgement"]["onsetEstimate"]
    assert est["correctedC"] is None and cc.NOTE_NO_CATALYST_CORRECTION in est["notes"]
    # 缺催化劑分子量
    comps = [_comp(0, BADGE, massRel=100.0), _comp(1, BPA, massRel=50.0), {**_comp(2, TPP, "Catalyst/Initiator", massRel=1.0), "molarMass": None}]
    assert cc.NOTE_NO_CATALYST_CORRECTION in _pair(comps, "epoxy+phenol", 150)["judgement"]["onsetEstimate"]["notes"]
    # 沒加催化劑：用無催化的值，沒有用量修正的說明
    est = _pair([_comp(0, BADGE, massRel=100.0), _comp(1, BPA, massRel=50.0)], "epoxy+phenol", 150)["judgement"]["onsetEstimate"]
    assert est["kind"] == "uncatalyzed" and cc.NOTE_NO_CATALYST_CORRECTION not in est["notes"]


def test_anhydride_catalyst_amount_uses_epoxy_groups_as_basis() -> None:
    n_epoxide = 100.0 / Descriptors.MolWt(Chem.MolFromSmiles(BADGE)) * 2
    dmba_mass = 0.0138 * n_epoxide * Descriptors.MolWt(Chem.MolFromSmiles(DMBA))  # 1.38 mol%
    comps = [_comp(0, BADGE, massRel=100.0), _comp(1, PA, massRel=80.0), _comp(2, DMBA, "Catalyst/Initiator", massRel=dmba_mass)]
    est = _pair(comps, "epoxy+anhydride", 150, 30)["judgement"]["onsetEstimate"]
    assert est["catMolPct"] == pytest.approx(1.38, rel=1e-9)
    assert est["correctedC"] == pytest.approx(127.8, abs=0.1) and est["isothermalC"] == pytest.approx(86.2, abs=0.1)


def test_endpoint_takes_cure_time_and_mass() -> None:
    body = {"components": [_comp(0, BADGE, massRel=100.0), _comp(1, BPA, massRel=50.0)], "cureTempC": 150}
    code, out = e.handle_crosslink_analyze({**body, "cureTimeMin": 120})
    assert code == 200
    j = next(p for p in out["pairs"] if p["ruleId"] == "epoxy+phenol")["judgement"]
    assert j["cureTimeMin"] == 120 and j["onsetC"] == pytest.approx(172.9, abs=0.1)  # P8-47：舊 168.8；酚 OH 2.92 mol/kg 低於 3.44，反應溫度修正 ＋4.1 °C
    code, out = e.handle_crosslink_analyze(body)
    assert next(p for p in out["pairs"] if p["ruleId"] == "epoxy+phenol")["judgement"]["cureTimeMin"] == 60
    assert e.handle_crosslink_analyze({**body, "cureTimeMin": 0})[0] == 400
    assert e.handle_crosslink_analyze({**body, "cureTimeMin": "60"})[0] == 400
    bad = {"components": [{**_comp(0, BADGE), "massRel": -1}]}
    assert e.handle_crosslink_analyze(bad)[0] == 400


def test_other_numbers_do_not_depend_on_cure_time_or_mass() -> None:
    comps = [_comp(0, BADGE), _comp(1, BPA)]
    a = analyze_crosslink(comps, cure_temp_c=150)
    b = analyze_crosslink([{**c, "massRel": 10.0} for c in comps], cure_temp_c=150, cure_time_min=300)
    strip = lambda r: {**r, "pairs": [{k: v for k, v in p.items() if k != "judgement"} for p in r["pairs"]], "reactionJudgement": None}  # noqa: E731
    assert strip(a) == strip(b)


# ---------------------------------------------------------------- 自由體積隨切法變（卡片第 12 點）

from moleform_core import free_volume as fv  # noqa: E402
from moleform_core import repeat_cut as rc  # noqa: E402

FV_CASES = {
    "雙酚 A 聚碳酸酯": ("*Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OC(*)=O", 50.38),
    "聚碳酸丙烯酯": ("*OC(C)COC(*)=O", 49.14),
    "PET": ("*OCCOC(=O)c1ccc(cc1)C(*)=O", 34.60),  # 四種寫法都是 34.595（四捨五入 34.60；原寫法舊算法為 34.499）
    "聚乳酸": ("*OC(C)C(*)=O", 35.21),
}


@pytest.mark.parametrize("name", list(FV_CASES))
def test_free_volume_same_for_every_cut(name: str) -> None:
    smiles, expected = FV_CASES[name]
    for cut in rc.all_cuts(smiles):
        for r in (fv.compute_free_volume_unit(cut.smiles), fv.compute_free_volume(cut.smiles)):
            assert r["status"] == "ok", cut.smiles
            assert r["vf"] == pytest.approx(expected, abs=0.0051), cut.smiles
    # 結果的 smiles 仍是使用者的寫法，基團的原子索引換回使用者的寫法
    r = fv.compute_free_volume_unit(smiles)
    assert r["smiles"] == smiles


def test_free_volume_cut_false_keeps_the_drawn_cut_only() -> None:
    assert fv.compute_free_volume_unit("*OC(=O)OCC(*)C", cut=False)["status"] == "missing"
    assert fv.compute_free_volume_unit("*OC(=O)OCC(*)C")["status"] == "ok"
    # 沒有切點可選（小分子、不是兩個連接點）：與原來相同
    assert fv.compute_free_volume_unit("CCO") == fv.compute_free_volume_unit("CCO", cut=False)
