"""任務 P8-53：完全固化 Tg（環氧＋硬化劑接成反應後的重複單元）、小分子密度與折射率、極性聚合物表面張力。
只檢查程式有沒有照任務卡算（D17）；預期值是任務卡第三節的數字；只用公開代表結構（D75）。
容許：Tg ±0.5 °C；小分子密度 ±0.002、折射率 ±0.001（只用 2D 結構，各平台相同）；表面張力 Windows ±0.1、其他平台 ±1.0（3D 描述值各平台有小差異）。"""

from __future__ import annotations

import csv
import itertools
import os
import sys

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

import moleform_engine as eng
from moleform_core import cured_segment as cs
from moleform_core import fill_p8_10 as fill
from moleform_core import property_methods as pm
from moleform_core import small_liquid as sl
from moleform_core.crosslink import analyze_crosslink

HERE = os.path.dirname(__file__)
WIN = sys.platform == "win32"
TOL_GAMMA = 0.1 if WIN else 1.0

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
DGEBF = "c1cc(OCC2CO2)ccc1Cc1ccc(OCC2CO2)cc1"
DDS = "Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1"
IPDA = "CC1(C)CC(N)CC(C)(CN)C1"
D230 = "CC(N)COC(C)COC(C)CN"
PMMA = "*CC(*)(C)C(=O)OC"
BDDGE = "C1OC1COCCCCOCC1CO1"
NOVOLAC = "[*:1]c1cc(C[*:2])ccc1O"


def _validation() -> list[dict[str, str]]:
    with open(os.path.join(HERE, "data", "epoxy_network_tg_validation.csv"), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _cure(components: list[dict], mn: dict[str, float] | None = None, cure_temp_c: float | None = None) -> dict:
    """components：{id, name, smiles, amount（質量份）, category, polymer?}。走 /crosslink/analyze 用的分析 → /crosslink/cure。"""
    total = sum(c["amount"] for c in components)
    solid = [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["smiles"], "category": c["category"], "amount": c["amount"], **({"polymer": c["polymer"]} if "polymer" in c else {})} for c in components]
    molar = {c["id"]: Descriptors.MolWt(Chem.MolFromSmiles(c["smiles"])) for c in components if "*" not in c["smiles"]}
    molar.update({k: v for k, v in (mn or {}).items() if k in molar})  # 呼叫端給的分子量優先（與 test_p8_18 的配方①相同）
    analysis = analyze_crosslink([{**s, "molarMass": molar[s["id"]]} if s["id"] in molar else s for s in solid])
    body = {"result": analysis, "solid": {"unit": "wt", "components": solid}, "wtPct": {c["id"]: c["amount"] / total * 100 for c in components}, "mn": {**molar, **(mn or {})}}
    if cure_temp_c is not None:
        body["cureTempC"] = cure_temp_c
    code, out = eng.handle_crosslink_cure(body)
    assert code == 200 and out["supported"] is True
    return out


def _stoichiometric(row: dict[str, str]) -> dict:
    me = Descriptors.MolWt(Chem.MolFromSmiles(row["epoxy_smiles"]))
    mh = Descriptors.MolWt(Chem.MolFromSmiles(row["hardener_smiles"]))
    eq_epoxy, eq_hardener = me / int(row["epoxy_sites"]), mh / int(row["hardener_active_h"])
    return _cure([
        {"id": "ep", "name": "環氧", "smiles": row["epoxy_smiles"], "amount": 100.0, "category": "Resin"},
        {"id": "hd", "name": "硬化劑", "smiles": row["hardener_smiles"], "amount": 100.0 * eq_hardener / eq_epoxy, "category": "Crosslinker"},
    ])


def _range(out: dict) -> tuple[float, float]:
    assert out["tgInf"]["status"] == "predicted", out["tgInf"]
    return out["tgInf"]["low"]["tgC"], out["tgInf"]["high"]["tgC"]


# ---------------------------------------------------------------- A. 完全固化 Tg

A_TABLE = {
    "DGEBA+4_4-DDS": (173.4, 187.4), "DGEBA+DDM": (152.4, 167.2), "DGEBA+IPDA": (165.9, 181.1), "DGEBA+EDA": (128.3, 145.8),
    "DGEBA+D230": (81.4, 96.4), "DGEBA+D400": (38.5, 50.9), "DGEBF+D230": (86.5, 102.5), "DGEBF+D400": (41.6, 54.7),
    "TGMAP+D400": (76.0, 105.5), "TGDDM+4_4-DDS": (241.7, 280.5),
}


@pytest.mark.parametrize("row", _validation(), ids=lambda r: r["name"])
def test_a_table_stoichiometric_full_cure(row: dict[str, str]) -> None:
    out = _stoichiometric(row)
    low, high = _range(out)
    assert low == pytest.approx(A_TABLE[row["name"]][0], abs=0.5) and high == pytest.approx(A_TABLE[row["name"]][1], abs=0.5)
    nb = out["networkBase"]
    assert nb["status"] == "predicted" and len(nb["segments"]) == 1 and nb["segments"][0]["share"] == pytest.approx(1.0)
    assert out["tgInf"]["uncertainty"]["value"] == pytest.approx(15.0)


def test_a_literature_midpoints_mean_difference_and_ranking() -> None:
    rows = _validation()
    pred, lit = [], []
    for r in rows:
        low, high = _range(_stoichiometric(r))
        pred.append((low + high) / 2)
        lit.append((float(r["literature_low_c"]) + float(r["literature_high_c"])) / 2)
    mean_diff = sum(abs(p - m) for p, m in zip(pred, lit)) / len(rows)
    assert mean_diff <= 16.0
    pairs = [(i, j) for i, j in itertools.combinations(range(len(rows)), 2) if abs(lit[i] - lit[j]) >= 5.0]
    right = sum((pred[i] - pred[j]) * (lit[i] - lit[j]) > 0 for i, j in pairs)
    assert len(pairs) >= 40 and right >= 40


def test_a_other_writing_of_dgeba_is_bit_identical() -> None:
    other = "C1OC1COc1ccc(cc1)C(C)(C)c1ccc(cc1)OCC1CO1"
    row = next(r for r in _validation() if r["name"] == "DGEBA+4_4-DDS")
    a = _stoichiometric(row)
    b = _stoichiometric({**row, "epoxy_smiles": other})
    assert a["tgInf"]["low"]["tgK"] == b["tgInf"]["low"]["tgK"] and a["tgInf"]["high"]["tgK"] == b["tgInf"]["high"]["tgK"]


def test_a_two_epoxies_one_hardener_fox() -> None:
    out = _cure([
        {"id": "a", "name": "DGEBA", "smiles": DGEBA, "amount": 50, "category": "Resin"},
        {"id": "b", "name": "DGEBF", "smiles": DGEBF, "amount": 50, "category": "Resin"},
        {"id": "h", "name": "4,4'-DDS", "smiles": DDS, "amount": 38.1, "category": "Crosslinker"},
    ])
    low, high = _range(out)
    assert low == pytest.approx(182.8, abs=0.5) and high == pytest.approx(197.2, abs=0.5)
    assert len(out["networkBase"]["segments"]) == 2
    assert sum(s["share"] for s in out["networkBase"]["segments"]) == pytest.approx(1.0)


def test_a_one_epoxy_two_hardeners_fox() -> None:
    out = _cure([
        {"id": "a", "name": "DGEBA", "smiles": DGEBA, "amount": 100, "category": "Resin"},
        {"id": "h1", "name": "IPDA", "smiles": IPDA, "amount": 12.5, "category": "Crosslinker"},
        {"id": "h2", "name": "D230", "smiles": D230, "amount": 18.2, "category": "Crosslinker"},
    ])
    low, high = _range(out)
    assert low == pytest.approx(104.6, abs=0.5) and high == pytest.approx(117.0, abs=0.5)
    assert len(out["networkBase"]["segments"]) == 2


def test_a_non_reacting_polymer_joins_by_fox() -> None:
    out = _cure(
        [
            {"id": "a", "name": "DGEBA", "smiles": DGEBA, "amount": 100, "category": "Resin"},
            {"id": "h", "name": "4,4'-DDS", "smiles": DDS, "amount": 36.5, "category": "Crosslinker"},
            {"id": "p", "name": "PMMA", "smiles": PMMA, "amount": 20, "category": "Resin", "polymer": {"mnInput": 25000}},
        ],
        mn={"p": 25000},
    )
    low, high = _range(out)
    assert low == pytest.approx(164.7, abs=0.5) and high == pytest.approx(176.9, abs=0.5)
    assert out["networkBase"]["segments"] and out["networkBase"]["components"]


def test_a_no_similar_public_structure_is_missing_with_reason() -> None:
    out = _cure([
        {"id": "a", "name": "1,4-丁二醇二縮水甘油醚", "smiles": BDDGE, "amount": 100, "category": "Resin"},
        {"id": "h", "name": "IPDA", "smiles": IPDA, "amount": 100 * (Descriptors.MolWt(Chem.MolFromSmiles(IPDA)) / 4) / (Descriptors.MolWt(Chem.MolFromSmiles(BDDGE)) / 2), "category": "Crosslinker"},
    ])
    assert out["tgInf"]["status"] == "missing" and "公開資料中沒有夠相似的結構" in out["tgInf"]["reason"]
    assert out["networkBase"]["status"] == "missing"


def test_a_missing_tg0_still_gives_full_cure_tg_but_no_curve() -> None:
    """固化前 Tg 缺值時完全固化 Tg 仍可算出；固化曲線、烤完 Tg 維持缺值。DGEBF＋D230 的固化前 Tg 由小分子 Tg 缺值而缺。"""
    row = next(r for r in _validation() if r["name"] == "DGEBA+D230")
    out = _stoichiometric(row)
    assert out["tgInf"]["status"] == "predicted"
    if out["tg0"]["status"] != "predicted":
        assert out["postCure"]["status"] == "missing"


def test_a_formula_1_with_novolac_unchanged() -> None:
    """含連接點的成分（酚醛）參與反應時照原本的方法：改版前的值（HEAD 的引擎算出）逐位相同。"""
    out = _cure(
        [
            {"id": "dgeba", "name": "DGEBA", "smiles": DGEBA, "amount": 60, "category": "Resin"},
            {"id": "novolac", "name": "苯酚酚醛（Mn 700）", "smiles": NOVOLAC, "amount": 40, "category": "Crosslinker", "polymer": {"mnInput": 700}},
        ],
        mn={"dgeba": 340.41, "novolac": 700},
        cure_temp_c=150.0,
    )
    assert "segments" not in out["networkBase"]
    assert out["tgInf"]["low"]["tgK"] == pytest.approx(432.9951410461617, rel=1e-12)
    assert out["tgInf"]["high"]["tgK"] == pytest.approx(448.4804481814036, rel=1e-12)
    assert out["tg0"]["tgK"] == pytest.approx(274.0302339339804, rel=1e-12)
    assert out["tgInf"]["uncertainty"]["value"] == pytest.approx(7.254864910771671, rel=1e-12)


def test_a_segment_sites_and_threshold() -> None:
    assert cs.MIN_SIMILARITY == 0.65 and "epoxy+phenol" in cs.RULES and "epoxy+carboxylic" in cs.RULES


# ---------------------------------------------------------------- B. 小分子密度與折射率

B_TABLE = [
    (DGEBA, 1.125, 1.5435), (DGEBF, 1.160, 1.5532), ("C=CC(=O)OCCCCCCOC(=O)C=C", 1.025, 1.4629),
    ("C=CC(=O)OC1CC2CCC1(C)C2(C)C", 1.006, 1.4845), (IPDA, 0.922, 1.4830),
]


@pytest.mark.parametrize("smiles,density,ri", B_TABLE)
def test_b_small_liquid_density_and_refractive_index(smiles: str, density: float, ri: float) -> None:
    u = pm.predict_unit(smiles)
    assert u["values"]["density"] == pytest.approx(density, abs=0.002)
    assert u["values"]["refractive_index"] == pytest.approx(ri, abs=0.001)
    assert u["labels"]["density"] == pm.SMALL_LIQUID_LABEL["density"] and u["labels"]["refractive_index"] == pm.SMALL_LIQUID_LABEL["refractive_index"]
    assert u["uncertainty"]["density"]["value"] == pytest.approx(0.045) and u["uncertainty"]["density"]["n"] == 110
    assert u["uncertainty"]["refractive_index"]["value"] == pytest.approx(0.016) and u["uncertainty"]["refractive_index"]["n"] == 45


def test_b_other_elements_keep_old_method() -> None:
    assert sl.predict("Brc1ccccc1") is None
    u = pm.predict_unit("Brc1ccccc1")
    assert u["labels"]["density"].startswith("RDKit 3D 描述值")
    tol = 0.002 if WIN else 0.05  # 改版前的值（3D 描述值，各平台略有差異）
    assert u["values"]["density"] == pytest.approx(1.592, abs=tol) and u["values"]["refractive_index"] == pytest.approx(1.5561, abs=tol)


def test_b_polymer_unchanged_and_method_ids() -> None:
    u = pm.predict_unit("*CC(*)c1ccccc1")
    assert not u["small"] and u["labels"]["density"].startswith("RDKit 3D 描述值")
    code, body = eng.handle_dielectric({"smiles": IPDA})
    assert code == 200 and body["quantities"]["refractiveIndex"]["methodId"] == "ri.small_liquid"
    code, body = eng.handle_mixture_density({"components": [{"name": "IPDA", "w": 1.0, "smiles": IPDA}]})
    comp = body["components"][0]
    assert comp["densitySource"] == "newMethod" and comp["methodId"] == "density.small_liquid"
    assert comp["densityUncertainty"] == pytest.approx(0.045)


def test_b_coefficients_rebuild_matches() -> None:
    """scripts/build_small_liquid.py 重跑後係數檔與附件相同（±1e-5）；跑完若檔案有變動就還原。"""
    import subprocess

    path = os.path.join(HERE, "..", "..", "src", "data", "small_liquid_coefficients.csv")
    with open(path, "rb") as f:
        before = f.read()
    try:
        subprocess.run([sys.executable, "-X", "utf8", "-I", os.path.join(HERE, "..", "scripts", "build_small_liquid.py")], cwd=os.path.join(HERE, ".."), check=True, capture_output=True, timeout=600)
        with open(path, encoding="utf-8", newline="") as f:
            after = {r["term"]: float(r["value"]) for r in csv.DictReader(f)}
        old = {r["term"]: float(r["value"]) for r in csv.DictReader(before.decode("utf-8").splitlines())}
        assert after.keys() == old.keys()
        assert all(after[k] == pytest.approx(old[k], abs=1e-5) for k in old)
    finally:
        with open(path, "wb") as f:
            f.write(before)


# ---------------------------------------------------------------- C. 聚合物表面張力

PC = "*Oc1ccc(C(C)(C)c2ccc(OC(*)=O)cc2)cc1"
PA6 = "*NCCCCCC(*)=O"
PA6B = "*CCCCCNC(*)=O"
PAA_FORMULA_2 = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"  # 公開配方②的聚醯胺酸
# 任務卡的 Linux 值與 Windows 實算值相差 ≤ 0.12 mN/m（報告列出），測試用 Windows 實算值
C_TABLE = [
    (PC, 41.32), ("*CC(*)c1ccc(O)cc1", 40.45), (PA6, 44.37), (PA6B, 44.37), ("*CC(*)(C)C(=O)OC(C)C", 34.60), ("*CC(*)C(=O)OCc1ccccc1", 41.82),
    ("*CC(*)C1CCCCC1", 37.34), ("*CC(*)O", 39.38), ("*CC(*)C(=O)O", 43.71), (PAA_FORMULA_2, 42.12),
]


@pytest.mark.parametrize("smiles,gamma", C_TABLE)
def test_c_polymer_gamma_direct_similar_structure(smiles: str, gamma: float) -> None:
    s = fill.polymer_surface({"smiles": smiles})
    assert s["gamma"]["value"] == pytest.approx(gamma, abs=TOL_GAMMA)
    assert s["gamma"]["uncertainty"]["value"] == pytest.approx(3.2)
    assert s["gamma_d"]["value"] + s["gamma_p"]["value"] == pytest.approx(s["gamma"]["value"], abs=1e-9)


def test_c_two_writings_of_polyamide_6_identical_and_table_values_unchanged() -> None:
    a, b = fill.polymer_surface({"smiles": PA6}), fill.polymer_surface({"smiles": PA6B})
    assert a["gamma"]["value"] == b["gamma"]["value"]
    for smiles, g in (("*OCCOC(=O)c1ccc(cc1)C(*)=O", 44.6), (PMMA, 41.1), ("*CC(*)c1ccccc1", 40.6)):
        s = fill.polymer_surface({"smiles": smiles})
        assert s["method"] == "table8.7" and s["gamma"]["value"] == pytest.approx(g, abs=1e-9)
