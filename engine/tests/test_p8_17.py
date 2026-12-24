"""任務 P8-17：成分分類（寡聚物路徑）、酚醛的分子量修正（同一重複單元的其他寫法對應 K）、R0 依類別、溶劑篩選。
只用公開代表結構（D75）。"""

from __future__ import annotations

import csv
import io
import os

import pytest

import moleform_engine as e
from moleform_core import component_kind as ck
from moleform_core import hsp
from moleform_core.cure_prediction import compute_tg0
from moleform_core.tg_mixing import SMALL_MOLECULE_TG_NA, compute_formulation_tg, find_k_class

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "src", "data")
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC = "[*:1]c1cc(C[*:2])ccc1O"  # 公開配方①的寫法；tg_flory_k.csv 的代表單元寫成 [*:1]Cc1cc([*:2])ccc1O
MEK = "CCC(C)=O"


def _rows(name: str) -> list[dict[str, str]]:
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(io.StringIO(f.read())))


# ---------------------------------------------------------------- 第 1 點：分類


@pytest.mark.parametrize(
    ("smiles", "kind"),
    [
        (DGEBA, "oligomer"),  # 兩個環氧基、分子量 340
        ("C=CC(=O)OCC(COC(=O)C=C)(COC(=O)C=C)CC", "oligomer"),  # TMPTA：三個丙烯酸酯、分子量 296
        ("NCCNCCN", "small"),  # DETA：多官能但分子量 103
        ("CC(C)(c1ccc(O)cc1)c1ccc(O)cc1", "small"),  # 雙酚 A：分子量 228
        (MEK, "small"),
        ("CCCCOCC1CO1", "small"),  # 單官能稀釋劑
    ],
)
def test_classify(smiles: str, kind: str) -> None:
    assert ck.classify(smiles)["kind"] == kind


def test_classify_override_and_polymer() -> None:
    assert ck.classify(DGEBA, "small")["kind"] == "small"
    assert ck.classify("NCCNCCN", "oligomer")["kind"] == "oligomer"
    assert ck.classify(NOVOLAC)["kind"] == "polymer"
    assert ck.classify(DGEBA, "auto")["kind"] == "oligomer"


def test_joback_oligomer_has_no_joback_tm_tb() -> None:
    code, body = e.handle_joback({"smiles": DGEBA})
    assert code == 200 and body["componentKind"] == "oligomer"
    assert body["quantities"]["tb"]["value"] is None and body["quantities"]["tf"]["value"] is None
    assert body["tbReason"].startswith("不適用") and body["tfReason"].startswith("不適用")
    # 指定小分子時照舊用 Joback
    code, body = e.handle_joback({"smiles": DGEBA, "componentKind": "small"})
    assert code == 200 and body["quantities"]["tb"]["value"] is not None and body["componentKind"] == "small"
    assert e.handle_joback({"smiles": DGEBA, "componentKind": "x"})[0] == 400


def test_oligomer_literature_table() -> None:
    rows = _rows("oligomer_literature.csv")
    assert rows and all(r["review_status"] == "pending" and r["出處"] for r in rows)
    # 兩筆熔點互相矛盾，都不採用；任務 P8-18 新增純 DGEBA 的 DSC Tg（OL003，採用）
    mp = [r for r in rows if r["物性"] == "melting_point"]
    assert mp and all(r["採用"] == "否" and r["不採用原因"] for r in mp)
    assert ck.literature(DGEBA, "melting_point") is None
    assert ck.literature(DGEBA, "tg")["id"] == "OL003"


# ---------------------------------------------------------------- 第 2、4 點：寡聚物與酚醛的混合 Tg

SOLID = [
    {"id": "dgeba", "name": "DGEBA", "category": "Resin", "canonicalSmiles": DGEBA},
    {"id": "nov", "name": "苯酚酚醛", "category": "Crosslinker", "canonicalSmiles": NOVOLAC, "polymer": {"mnInput": 700}, "tgChoice": "simple"},
]
WT = {"dgeba": 60, "nov": 40}
MN = {"dgeba": 340.4, "nov": 700}


def test_novolac_k_found_through_other_writing() -> None:
    assert find_k_class(NOVOLAC) is None  # 逐字比對對不到（golden 等價函式不變）
    code, body = e.handle_tg_mixing({"components": SOLID, "wtPct": WT, "mn": MN})
    assert code == 200
    nov = next(c for c in body["components"] if c["id"] == "nov")
    assert nov["status"] == "ok" and nov["kUsed"] == 76820 and nov["resinClass"] == "novolac_phenol_general"
    assert "外推，未驗證" in nov["flags"] and "K 依同一重複單元的另一種寫法對應類別" in nov["flags"]
    # Tg = Tg∞（書的固定寫法）− K/Mn
    assert nov["tgK"] == pytest.approx(nov["tgInfGroupK"] - 76820 / 700)


def test_oligomer_without_literature_not_counted_with_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ck, "literature", lambda s, p: None)  # 任務 P8-18 起 DGEBA 有文獻 Tg；這裡測沒有文獻值的情況
    # 任務 P8-42：沒有文獻 Tg 的縮水甘油基環氧改用環氧系列式（見 test_p8_42.py），所以「不計入」的例子由 DGEBA 改為沒有文獻值、也不是環氧的 TMPTA
    solid = [{"id": "dgeba", "name": "TMPTA", "category": "Resin", "canonicalSmiles": "C=CC(=O)OCC(COC(=O)C=C)(COC(=O)C=C)CC"}, SOLID[1]]
    _, body = e.handle_tg_mixing({"components": solid, "wtPct": WT, "mn": MN})
    dg = next(c for c in body["components"] if c["id"] == "dgeba")
    assert dg["kind"] == "oligomer" and dg["status"] == "not-applicable" and dg["missingReason"] == ck.NO_LIT_TG
    assert any("TMPTA" in m and "寡聚物路徑" in m for m in body["messages"])
    # 只有酚醛參與混合
    nov = next(c for c in body["components"] if c["id"] == "nov")
    assert body["quantity"]["value"] == pytest.approx(nov["tgK"])


def test_oligomer_with_literature_joins_fox_mix(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = {"value": -20.0, "出處": "測試用", "方法": "DSC", "升溫速率": "10 K/min"}
    monkeypatch.setattr(ck, "literature", lambda s, p: fake if p == "tg" else None)
    _, body = e.handle_tg_mixing({"components": SOLID, "wtPct": WT, "mn": MN})
    dg = next(c for c in body["components"] if c["id"] == "dgeba")
    nov = next(c for c in body["components"] if c["id"] == "nov")
    assert dg["status"] == "ok" and dg["tgK"] == pytest.approx(253.15)
    expected = 1 / (0.6 / 253.15 + 0.4 / nov["tgK"])
    assert body["quantity"]["value"] == pytest.approx(expected)
    # 文獻值不計估算誤差：混合 ± 只由酚醛傳遞
    assert body["quantity"]["uncertainty"]["value"] == pytest.approx(expected**2 * 0.4 * nov["tgUncertainty"]["value"] / nov["tgK"] ** 2)


def test_golden_path_unchanged_without_resolvers() -> None:
    out = compute_formulation_tg(SOLID, WT, MN)
    dg = next(c for c in out["components"] if c["id"] == "dgeba")
    assert dg["kind"] == "small" and dg["missingReason"] == SMALL_MOLECULE_TG_NA


def test_cure_tg0_uses_same_paths() -> None:
    tg0 = compute_tg0(SOLID, WT, MN)
    _, body = e.handle_tg_mixing({"components": SOLID, "wtPct": WT, "mn": MN})
    assert tg0["status"] == "predicted" and tg0["tgK"] == pytest.approx(body["quantity"]["value"])


# ---------------------------------------------------------------- 第 6–8 點：R0 依類別


def test_class_rows_transcribed_pending() -> None:
    rows = _rows("hsp_polymers_a2_classes.csv")
    assert len(rows) == 11 and all(r["review_status"] == "pending" and r["表號"] == "Table A.2" for r in rows)
    assert {r["編號"] for r in rows if r["類別"] == "phenolic_resin"} == {"25", "26", "178", "206"}
    assert {r["編號"] for r in rows if r["類別"] == "epoxy_resin"} == {"5", "6", "7", "8", "9", "10", "11"}


def test_class_medians() -> None:
    by = {c.id: c for c in hsp.load_polymer_classes()}
    assert by["phenolic_resin"].median_r0 == pytest.approx((12.80 + 15.40) / 2)
    assert by["epoxy_resin"].median_r0 == pytest.approx(11.70)


def test_class_smarts_examples_from_table() -> None:
    for r in _rows("hsp_r0_classes.csv"):
        for s in r["正例 SMILES"].split("|"):
            assert getattr(hsp.polymer_class_for(s), "id", None) == r["id"], s
        for s in r["反例 SMILES"].split("|"):
            assert getattr(hsp.polymer_class_for(s), "id", None) != r["id"], s


def test_novolac_mek_red_uses_class_r0() -> None:
    code, body = e.handle_solubility({"smiles": NOVOLAC, "solvents": [{"smiles": MEK, "amount": 1}], "basis": "mass"})
    assert code == 200 and body["r0"]["value"] == pytest.approx(14.1) and body["r0Default"] is True and body["r0Class"]["id"] == "phenolic_resin"
    assert body["red"]["value"] == pytest.approx(body["ra"]["value"] / 14.1)
    assert body["judgement"]["overall"].startswith("可能可溶（參考）")


def test_no_class_falls_back_to_table_median() -> None:
    rr = hsp.resolve_r0("[*:1]CC([*:2])c1ccc(O)cc1")  # 聚對羥基苯乙烯：不是酚醛類
    assert rr["class"] is None and rr["r0"] == pytest.approx(hsp.median_r0()) and rr["default"] is True


# ---------------------------------------------------------------- 第 14 點：溶劑篩選


def test_solvent_screen_sorted_top10() -> None:
    hspv = {"deltaD": 19.7, "deltaP": 8.1, "deltaH": 13.5}
    code, body = e.handle_solvent_screen({"smiles": NOVOLAC, "polymerHsp": hspv})
    assert code == 200 and len(body["solvents"]) == 10
    reds = [s["red"] for s in body["solvents"]]
    assert reds == sorted(reds)
    s = body["solvents"][0]
    ra = hsp.hansen_ra(hspv["deltaD"], hspv["deltaP"], hspv["deltaH"], s["hsp"]["deltaD"], s["hsp"]["deltaP"], s["hsp"]["deltaH"])
    assert s["red"] == pytest.approx(ra / body["r0"]["value"])
    assert e.handle_solvent_screen({"smiles": NOVOLAC, "polymerHsp": {"deltaD": 1}})[0] == 400
    assert e.handle_solvent_screen({"smiles": NOVOLAC, "polymerHsp": hspv, "top": 0})[0] == 400
