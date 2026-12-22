"""任務 P8-37：溶解球半徑 R0 修正（書 Table 7.8 的「2R」欄實為 Hansen 的半徑，不再除以 2）。
只檢查程式有沒有照任務卡的預期值算對（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import os
import re

import pytest

import moleform_engine as eng
from moleform_core import hsp
from moleform_core import viscosity as v

PMMA = "*CC(*)(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"
PVC = "*CC(*)Cl"
PAA = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
PHS = "[*:1]CC([*:2])c1ccc(O)cc1"  # 聚對羥基苯乙烯：Table 7.8 與 Table A.2 都沒有，也不屬於任何類別 → 全表中位數

# ---------- 任務卡「預期結果」：聚合物 HSP 取 Table 7.8，RED 到小數兩位 ----------
CASES = [
    (PMMA, "acetone", 0.79, True), (PMMA, "mek", 0.78, True), (PMMA, "pgmea", 0.93, True), (PMMA, "anisole", 0.78, True),
    (PMMA, "ethanol", 1.45, False), (PMMA, "water", 4.05, False),
    (PS, "toluene", 0.41, True), (PS, "ethanol", 1.26, False),
    # 已知仍會錯、本卡不處理（不要為了它們調整數值）
    (PMMA, "toluene", 1.29, False), (PVC, "thf", 1.71, False), (PVC, "cyclohexanone", 1.30, False),
]  # fmt: skip


@pytest.mark.parametrize(("smiles", "solvent", "red", "soluble"), CASES)
def test_red_after_fix(smiles: str, solvent: str, red: float, soluble: bool) -> None:
    code, body = eng.handle_solubility({"smiles": smiles, "solvents": [{"solventId": solvent, "amount": 1}]})
    assert code == 200
    assert round(body["red"]["value"], 2) == red
    assert not body.get("r0Default")  # Table 7.8 自己的 R0
    assert body["judgement"]["overall"] == ("可能可溶（參考）" if soluble else "可能不易溶解（參考）")


def test_table78_r0_is_the_printed_number() -> None:
    by = {r.name: r for r in hsp.load_hsp_polymers()}
    assert by["Polyisobutylene"].r0 == 12.7 and by["Polystyrene"].r0 == 12.7
    assert by["Poly(methyl methacrylate)"].r0 == 8.6 and by["Poly(ethyl methacrylate)"].r0 == 10.6
    assert by["Polybutadiene"].r0 is None  # 書印「–」
    assert hsp.median_r0() == pytest.approx(10.6)  # 全表中位數 5.3 → 10.6，取法不變


def test_table_a2_and_class_medians_unchanged() -> None:
    a2 = {r.id: r for r in hsp.load_hsp_polymers_a2()}
    assert a2 and all(r.r0 == pytest.approx(r.two_r / 2) for r in a2.values())  # Table A.2 本來就是半徑
    cls = {c.id: c.median_r0 for c in hsp.load_polymer_classes()}
    assert cls["epoxy_resin"] == pytest.approx(11.70) and cls["phenolic_resin"] == pytest.approx((12.80 + 15.40) / 2)


def test_default_r0_is_table_median_and_no_longer_halved() -> None:
    rr = hsp.resolve_r0(PHS)
    assert rr["default"] is True and rr["r0"] == pytest.approx(10.6)


def test_no_leftover_2r_over_2_text() -> None:
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    for rel in ("engine/moleform_core/hsp.py", "src/data/hsp_polymers.csv", "src/data/method_catalog.json"):
        text = open(os.path.join(root, rel), encoding="utf-8-sig").read()
        assert "2R ÷ 2" not in text and "2R÷2" not in text and "＝ 2R ÷" not in text, rel


# ---------- 溶液黏度的提醒：三個條件都成立才顯示 ----------
INSOLUBLE = "此溶劑可能溶不了這個樹脂，數值僅供參考"


def _solution(smiles: str, solvent_smiles: str, density: float, name: str) -> dict:
    solid = {"name": "樹脂", "smiles": smiles, "massG": 30.0, "density": 1.17, "molarMass": 60_000.0}
    solvent = {"smiles": solvent_smiles, "massG": 70.0, "density": density, "name": name}
    return v.compute_viscosity({"temperatureC": 25, "solvents": [solvent], "solids": [solid]})["solution"]


def test_warning_shown_when_all_three_conditions_hold() -> None:
    # PMMA（Table 7.8 自己的 R0）在水（RED 4.05）：顯示
    assert INSOLUBLE in _solution(PMMA, "O", 1.0, "水")["warnings"]


def test_warning_not_shown_when_red_below_one() -> None:
    # 改前 PMMA／丙酮 RED 1.58 會提醒；改後 0.79：不顯示
    assert INSOLUBLE not in _solution(PMMA, "CC(C)=O", 0.79, "丙酮")["warnings"]


def test_warning_not_shown_when_r0_is_default() -> None:
    # 聚對羥基苯乙烯用全表中位數 R0（預設值）：RED ≥ 1 也不提醒
    code, body = eng.handle_solubility({"smiles": PHS, "solvents": [{"solventId": "water", "amount": 1}]})
    assert code == 200 and body["red"]["value"] >= 1 and body["r0Default"] is True
    assert INSOLUBLE not in _solution(PHS, "O", 1.0, "水")["warnings"]


def test_warning_not_shown_when_carboxyl_note_applies() -> None:
    # 聚醯胺酸（含羧酸）在 NMP：命中 P8-33 的註記，不提醒（它的 R0 本來也是預設值）
    assert INSOLUBLE not in _solution(PAA, "CN1CCCC1=O", 1.03, "NMP")["warnings"]


def test_warning_not_shown_when_carboxyl_note_applies_even_with_own_r0(monkeypatch: pytest.MonkeyPatch) -> None:
    # 第三個條件單獨成立：R0 是自己的值、RED ≥ 1，但命中註記 → 不提醒
    monkeypatch.setattr(hsp, "carboxyl_note_applies", lambda smiles_list, solvent_ids: True)
    assert INSOLUBLE not in _solution(PMMA, "O", 1.0, "水")["warnings"]


def test_carboxyl_note_conditions() -> None:
    assert hsp.carboxyl_note_applies([PAA], ["nmp"]) is True
    assert hsp.carboxyl_note_applies([PAA], ["mek", "dmso"]) is True
    assert hsp.carboxyl_note_applies([PAA], ["mek"]) is False  # 溶劑不是強氫鍵受體
    assert hsp.carboxyl_note_applies([PMMA], ["nmp"]) is False  # 沒有羧酸（酯不算）
    assert hsp.carboxyl_note_applies([PMMA, PAA], [None, "dmf"]) is True  # 共聚物任一單元
    assert hsp.carboxyl_note_applies([PAA], [None]) is False


def test_carboxyl_constants_match_typescript() -> None:
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    ts = open(os.path.join(root, "src", "core", "polymer", "acidSolubility.ts"), encoding="utf-8").read()
    ids = re.search(r"STRONG_HBA_SOLVENT_IDS: readonly string\[\] = \[([^\]]*)\]", ts)
    smarts = re.search(r"CARBOXYL_SMARTS = '([^']*)'", ts)
    assert ids is not None and smarts is not None
    assert tuple(re.findall(r"'([^']*)'", ids.group(1))) == hsp.STRONG_HBA_SOLVENT_IDS
    assert smarts.group(1) == hsp.CARBOXYL_SMARTS


def test_judgement_text_and_advice() -> None:
    assert hsp.judge(0.99, None, None, None)["overall"] == "可能可溶（參考）"
    assert hsp.judge(1.0, None, None, None)["overall"] == "可能不易溶解（參考）"
    j = hsp.judge(1.5, None, None, None, True)
    assert j["overall"] == "可能不易溶解（參考）（R0 為預設值）"
    assert j["advice"] == "HSP 為經驗估算，僅供參考，實際溶解性請以試溶為準。"
