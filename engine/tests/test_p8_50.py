"""任務 P8-50：補齊反應溫度資料，讓反應之間能比高低。
只檢查程式有沒有照任務卡做（D17）；預期值是任務卡第四節的數字與文字；只用公開代表結構（D75）。
數字為重量比；溫度容許 ±0.5 °C（半衰期 ±0.3 °C）。"""

from __future__ import annotations

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

from moleform_core import catalyst_check as cc
from moleform_core import crosslink as cl
from moleform_core import cure_prediction as cp
from moleform_core import radical_onset as ro
from moleform_core.crosslink import analyze_crosslink

CAT = "Catalyst/Initiator"
HDDA = "C=CC(=O)OCCCCCCOC(=O)C=C"
EGDMA = "C=C(C)C(=O)OCCOC(=O)C(=C)C"
STYRENE = "C=Cc1ccccc1"
AA = "C=CC(=O)O"
MAA = "C=C(C)C(=O)O"
PETMP = "SCCC(=O)OCC(COC(=O)CCS)(COC(=O)CCS)COC(=O)CCS"
TEGDVE = "C=COCCOCCOCCOC=C"
I184 = "O=C(c1ccccc1)C1(O)CCCCC1"
TPO = "Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1"
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
BPO = "O=C(OOC(=O)c1ccccc1)c1ccccc1"
DCP = "CC(C)(OOC(C)(C)c1ccccc1)c1ccccc1"
DTBP = "CC(C)(C)OOC(C)(C)C"
TBPB = "CC(C)(C)OOC(=O)c1ccccc1"
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
BAA = "CC(C)(c1ccc2c(c1)CN(CO2)c1ccccc1)c1ccc2c(c1)CN(CO2)c1ccccc1"
DMMDA = "CNc1ccc(Cc2ccc(NC)cc2)cc1"
PIPERAZINE = "C1CNCCN1"
MDI = "O=C=Nc1ccc(Cc2ccc(N=C=O)cc2)cc1"
BPA = "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"


def _c(i: str, smiles: str, mass: float | None, category: str = "Monomer", **extra: object) -> dict:
    d: dict = {"id": i, "name": i, "category": category, "canonicalSmiles": smiles, **extra}
    if mass is not None:
        d["massRel"] = mass
    d["molarMass"] = Descriptors.MolWt(Chem.MolFromSmiles(smiles))
    return d


def _run(comps: list[dict], temp: float | None = 100.0, sec: float = 180.0, **kw: object) -> dict:
    return analyze_crosslink(comps, cure_temp_c=temp, cure_time_min=sec / 60.0, **kw)  # type: ignore[arg-type]


def _pair(r: dict, rule_id: str) -> dict:
    return next(p for p in r["pairs"] if p["ruleId"] == rule_id)


def _est(r: dict, rule_id: str) -> dict:
    est = _pair(r, rule_id)["judgement"]["onsetEstimate"]
    assert est is not None
    return est


def _approx(v: float, expected: float, tol: float = 0.5) -> None:
    assert v == pytest.approx(expected, abs=tol)


# ---------- A. 由起始劑計算 ----------

CASES = [
    # 編號, 單體, 單體重量, 起始劑, 起始劑重量, 規則, 秒, 起始, 95 %
    (1, HDDA, 99, AIBN, 1, "acrylate+initiator.thermal", 180, 50.4, 99.6),
    (2, HDDA, 99, AIBN, 1, "acrylate+initiator.thermal", 60, 62.4, 115.5),
    (3, HDDA, 99, DCP, 1, "acrylate+initiator.thermal", 180, 90.3, 144.8),
    (4, EGDMA, 99, AIBN, 1, "methacrylate+initiator.thermal", 180, 77.9, 137.5),
    (5, EGDMA, 98, AIBN, 2, "methacrylate+initiator.thermal", 180, 73.7, 131.7),
    (6, EGDMA, 99, BPO, 1, "methacrylate+initiator.thermal", 180, 87.5, 154.5),
    (7, EGDMA, 99, DCP, 1, "methacrylate+initiator.thermal", 180, 121.4, 187.4),
    (8, STYRENE, 99, BPO, 1, "styrene+initiator.thermal", 180, 91.1, 147.2),
    (10, AA, 99, AIBN, 1, "acrylic.acid+initiator.thermal", 180, 50.4, 99.6),
    (10, MAA, 99, AIBN, 1, "acrylic.acid+initiator.thermal", 180, 77.9, 137.5),
]


@pytest.mark.parametrize("no,mono,wm,ini,wi,rule,sec,onset,t95", CASES, ids=[f"A{c[0]}-{c[5].split('+')[0]}-{c[6]}s" for c in CASES])
def test_radical_onset_cases(no: int, mono: str, wm: float, ini: str, wi: float, rule: str, sec: float, onset: float, t95: float) -> None:
    r = _run([_c("m", mono, wm), _c("i", ini, wi, CAT)], sec=sec)
    assert [p["ruleId"] for p in r["pairs"]] == [rule]
    e = _est(r, rule)
    _approx(e["onsetC"], onset)
    _approx(e["t95C"], t95)
    assert e["pmC"] == 20.0 and e["converted"] is True and e["basisType"] == "起始劑"
    assert e["dscC"] is None and e["rateKMin"] is None and e["radical"]["concDefault"] is False


def test_case_9_thiol_ene_uses_acrylate_constants() -> None:
    r = _run([_c("p", PETMP, 54), _c("t", TEGDVE, 45), _c("i", DCP, 1, CAT)])
    assert [p["ruleId"] for p in r["pairs"]] == ["thiol+vinyl.ether"]
    e = _est(r, "thiol+vinyl.ether")
    _approx(e["onsetC"], 90.3)
    _approx(e["t95C"], 144.8)
    assert e["radical"]["monomerId"] == "acrylate"


def test_case_11_judgement_texts() -> None:
    comps = [_c("m", HDDA, 99), _c("i", AIBN, 1, CAT)]
    assert _run(comps, 100.0)["pairs"][0]["judgement"]["text"] == "會反應"
    assert _run(comps, 50.0)["pairs"][0]["judgement"]["text"] == "接近起始溫度（約 50 ± 20 °C，180 秒），請確認"
    assert _run(comps, 25.0)["pairs"][0]["judgement"]["text"] == "可能不反應：硬化 180 秒約需 50 ± 20 °C 以上才開始反應"
    assert _run(comps, None)["pairs"][0]["judgement"]["text"] == cc.NO_TEMP_TEXT


def test_case_12_photo_initiator_only() -> None:
    r = _run([_c("p", PETMP, 54), _c("t", TEGDVE, 45), _c("i", I184, 1, CAT)])
    j = _pair(r, "thiol+vinyl.ether")["judgement"]
    assert j["text"] == "照光後會反應" and j["onsetEstimate"] is None and j["level"] == "ok"
    h = _run([_c("h", HDDA, 99), _c("i", TPO, 1, CAT)])
    assert [p["ruleId"] for p in h["pairs"]] == ["acrylate+initiator.photo"] and h["pairs"][0]["judgement"]["text"] == "照光後會反應"
    # 熱起始劑與光起始劑都有時照熱起始劑計算
    both = _run([_c("p", PETMP, 54), _c("t", TEGDVE, 44), _c("i", DCP, 1, CAT), _c("j", I184, 1, CAT)])
    _approx(_est(both, "thiol+vinyl.ether")["onsetC"], 90.3, 0.6)


def test_case_13_initiator_classes() -> None:
    reps = {
        "azo.cyclohexyl": "N#CC1(CCCCC1)N=NC1(CCCCC1)C#N",
        "azo.nitrile": AIBN,
        "azo.other": "c1ccccc1N=Nc1ccccc1",
        "peroxydicarbonate": "CC(C)OC(=O)OOC(=O)OC(C)C",
        "peroxymonocarbonate": "CC(C)(C)OOC(=O)OC(C)C",
        "diacyl.aromatic": BPO,
        "diacyl.aliphatic": "CCCCCCCCCCCC(=O)OOC(=O)CCCCCCCCCCC",
        "perester.aromatic": TBPB,
        "perester.quaternary": "CC(C)(C)OOC(=O)C(C)(C)C",
        "perester.tertiary": "CCCCC(CC)C(=O)OOC(C)(C)C",
        "perester.other": "CC(=O)OOC(C)(C)C",
        "peroxyketal": "CC(C)(C)OOC1(CCCCC1)OOC(C)(C)C",
        "hydroperoxide": "CC(C)(OO)c1ccccc1",
        "dialkyl.cumyl": DCP,
        "dialkyl": DTBP,
    }
    table_ids = [row["id"] for row in ro.load_initiators()]
    assert table_ids == list(reps)  # 15 類，順序與任務卡相同
    for cls, smi in reps.items():
        row = ro.classify_initiator(Chem.MolFromSmiles(smi))
        assert row is not None and row["id"] == cls, (cls, smi)
    assert ro.classify_initiator(Chem.MolFromSmiles("CCO")) is None
    assert ro.classify_initiator(None) is None


@pytest.mark.parametrize("smiles,expected", [(AIBN, 64.0), (BPO, 71.3), (DCP, 112.5), (DTBP, 121.0), (TBPB, 102.8)], ids=["AIBN", "BPO", "DCP", "DTBP", "TBPB"])
def test_case_13_ten_hour_half_life(smiles: str, expected: float) -> None:
    row = ro.classify_initiator(Chem.MolFromSmiles(smiles))
    assert row is not None
    assert ro.half_life_10h_c(row) == pytest.approx(expected, abs=0.3)


def test_case_14_ordering() -> None:
    def onset(mono: str, ini: str) -> float:
        rule = "acrylate+initiator.thermal" if mono == HDDA else "methacrylate+initiator.thermal"
        return _est(_run([_c("m", mono, 99), _c("i", ini, 1, CAT)]), rule)["onsetC"]

    for mono in (HDDA, EGDMA):
        assert onset(mono, AIBN) < onset(mono, BPO) < onset(mono, DCP)
    for ini in (AIBN, BPO, DCP):
        assert onset(HDDA, ini) < onset(EGDMA, ini)


def test_case_15_default_concentration() -> None:
    no_mass = _run([_c("m", HDDA, None), _c("i", AIBN, None, CAT)])
    e = _est(no_mass, "acrylate+initiator.thermal")
    assert e["radical"]["concDefault"] is True and e["radical"]["concMolKg"] == 0.06
    assert ro.NOTE_DEFAULT_CONC == "起始劑用量未知，以 0.06 mol/kg 計" and ro.NOTE_DEFAULT_CONC in e["notes"]
    # 缺分子量：同樣用預設
    ini = _c("i", AIBN, 1, CAT)
    del ini["molarMass"]
    e2 = _est(_run([_c("m", HDDA, 99), ini]), "acrylate+initiator.thermal")
    assert e2["radical"]["concDefault"] is True and e2["onsetC"] == pytest.approx(e["onsetC"])
    # 起始劑重量 0：[I] 是 0，視同缺值
    e3 = _est(_run([_c("m", HDDA, 100), _c("i", AIBN, 0, CAT)]), "acrylate+initiator.thermal")
    assert e3["radical"]["concDefault"] is True
    # 用量 1 wt% AIBN ≈ 0.061 mol/kg：與預設值的結果很接近但不同
    e4 = _est(_run([_c("m", HDDA, 99), _c("i", AIBN, 1, CAT)]), "acrylate+initiator.thermal")
    assert e4["radical"]["concDefault"] is False and e4["radical"]["concMolKg"] == pytest.approx(1000.0 / 164.21 / 100.0, rel=1e-3)
    assert abs(e4["onsetC"] - e["onsetC"]) < 0.2


def test_solid_mass_excludes_liquid_without_reactive_group() -> None:
    base = _est(_run([_c("m", HDDA, 99), _c("i", AIBN, 1, CAT)]), "acrylate+initiator.thermal")["radical"]["concMolKg"]
    with_solvent = _est(_run([_c("m", HDDA, 99), _c("i", AIBN, 1, CAT), _c("s", "CCOC(C)=O", 100, "Solvent", liquid=True)]), "acrylate+initiator.thermal")["radical"]["concMolKg"]
    assert with_solvent == pytest.approx(base)
    filler = _est(_run([_c("m", HDDA, 99), _c("i", AIBN, 1, CAT), _c("f", "O=[Si]=O", 100, "Filler")]), "acrylate+initiator.thermal")["radical"]["concMolKg"]
    assert filler == pytest.approx(base / 2)  # 沒標 liquid 的成分算在固體質量內


def test_lowest_of_several_initiators_and_unclassified_initiator() -> None:
    e = _est(_run([_c("m", HDDA, 98), _c("a", AIBN, 1, CAT), _c("d", DCP, 1, CAT)]), "acrylate+initiator.thermal")
    assert e["radical"]["initiatorId"] == "azo.nitrile"
    _approx(e["onsetC"], 50.4, 0.6)
    # 熱起始劑的官能基有命中、但結構不在 15 類裡（例如環內的過氧化物不算熱起始劑官能基；這裡用沒有分類的偶氮烷烴也屬 azo.other）
    other = _est(_run([_c("m", HDDA, 99), _c("i", "CC(C)N=NC(C)C", 1, CAT)]), "acrylate+initiator.thermal")
    assert other["radical"]["initiatorId"] == "azo.other"


def test_user_dsc_overrides_with_calculated_activation_energy() -> None:
    comps = [_c("m", HDDA, 99), _c("i", AIBN, 1, CAT)]
    calc = _est(_run(comps), "acrylate+initiator.thermal")
    r = _run(comps, user_dsc={"onsetC": 120.0, "rateKMin": 10.0})
    e = _est(r, "acrylate+initiator.thermal")
    assert e["userDsc"] is True and e["pmC"] == 10.0 and e["eaKJMol"] == pytest.approx(calc["eaKJMol"])
    assert e["tableOnsetC"] is None and "radical" not in e


def test_radical_kinetics_not_applicable() -> None:
    comps = [_c("p", PETMP, 54), _c("t", TEGDVE, 45), _c("i", DCP, 1, CAT)]
    r = _run(comps)
    wt = {c["id"]: c["massRel"] for c in comps}
    from moleform_core import layer1 as l1

    prep = l1.prepare_layer1(r, [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["canonicalSmiles"], "amount": c["massRel"]} for c in comps], "wt", wt)
    assert prep["ok"] is True
    k = cp.compute_cure_kinetics(r, prep, None, None, 100.0)
    assert k["status"] == "na" and k["reason"] == cp.RADICAL_KINETICS_REASON


def test_golden_path_unchanged_without_temperature_table() -> None:
    comps = [_c("m", HDDA, 99), _c("i", AIBN, 1, CAT)]
    r = analyze_crosslink(comps, temperature_table={})
    assert all("judgement" not in p for p in r["pairs"])


# ---------- B. 表中填值 ----------

B_CASES = [
    ("resol.methylol-methylene", "uncatalyzed", 124.5, 215.5),
    ("melamine.alkoxymethyl+hydroxyl.phenolic", "uncatalyzed", 113.6, 192.7),
    ("maleimide+propenyl.copolymerization", "uncatalyzed", 141.5, 232.1),
    ("epoxy+cyanate", "uncatalyzed", 211.4, 299.4),
    ("epoxy+cyanate", "catalyzed", 140.2, 214.3),
    ("epoxy+amine.secondary.aromatic", "uncatalyzed", 151.2, 288.3),
    ("maleimide+amine.secondary.aromatic", "uncatalyzed", 178.3, 252.6),
    ("benzoxazine+epoxy", "uncatalyzed", 197.2, 312.1),
    ("hydrosilylation", "catalyzed", 59.3, 106.8),
]


@pytest.mark.parametrize("rule,kind,onset,t95", B_CASES, ids=[f"{c[0]}-{c[1]}" for c in B_CASES])
def test_table_values(rule: str, kind: str, onset: float, t95: float) -> None:
    e = cc.onset_estimate(cc.load_reaction_temperature()[rule], kind, 3.0)
    assert e is not None
    _approx(e["onsetC"], onset)
    _approx(e["t95C"], t95)


def test_table_pm_by_rule() -> None:
    table = cc.load_reaction_temperature()
    pm = lambda rule, kind: cc.onset_estimate(table[rule], kind, 3.0)["pmC"]  # type: ignore[index]  # noqa: E731
    assert pm("melamine.alkoxymethyl+hydroxyl.phenolic", "uncatalyzed") == 40.0
    assert pm("melamine.methylol+hydroxyl.phenolic", "uncatalyzed") == 40.0
    assert pm("epoxy+amine.secondary.aromatic", "uncatalyzed") == 40.0
    assert pm("hydrosilylation", "catalyzed") == 30.0
    assert pm("resol.methylol-methylene", "uncatalyzed") == 30.0  # 預設
    assert pm("epoxy+cyanate", "catalyzed") == 20.0
    assert cc.ONSET_PM_RULE_C["epoxy+carboxylic"] == 40.0  # 不變
    # 恆溫基準的列不附 ±
    for rule, kind in (("silanol.condensation-water", "uncatalyzed"), ("melamine.methylol+amide.nh", "catalyzed"), ("silane.hydrolysis", "catalyzed"), ("epoxy+amine.secondary.aliphatic", "uncatalyzed")):
        assert cc.onset_estimate(table[rule], kind, 3.0)["pmC"] is None  # type: ignore[index]


def test_table_cells_per_card() -> None:
    t = cc.load_reaction_temperature()
    g = lambda rid, col: t[rid][col]  # noqa: E731
    for rid in ("resol.methylol-methylene", "resol.methylol-ether", "resol.methylol+phenol_ring"):
        assert (g(rid, "onset_uncatalyzed_c"), g(rid, "uncat_basis"), g(rid, "uncat_rate_k_min"), g(rid, "uncat_ea_kj_mol")) == (133.0, "DSC", 10.0, 72.2)
    assert g("resol.methylol-ether", "same_as") == "resol.methylol-methylene" and g("resol.methylol+phenol_ring", "same_as") == "resol.methylol-methylene"
    for rid in ("melamine.alkoxymethyl+hydroxyl.phenolic", "melamine.methylol+hydroxyl.phenolic"):
        assert (g(rid, "onset_uncatalyzed_c"), g(rid, "uncat_basis"), g(rid, "uncat_ea_kj_mol"), g(rid, "onset_catalyzed_c"), g(rid, "cat_basis")) == (123.0, "DSC", 77.0, 82.0, "恆溫")
    assert (g("maleimide+propenyl.copolymerization", "onset_uncatalyzed_c"), g("maleimide+propenyl.copolymerization", "uncat_ea_kj_mol")) == (150.0, 78.2)
    assert (g("epoxy+amine.secondary.aromatic", "onset_uncatalyzed_c"), g("epoxy+amine.secondary.aromatic", "uncat_ea_kj_mol")) == (155.0, 58.8)
    assert (g("maleimide+amine.secondary.aromatic", "onset_uncatalyzed_c"), g("maleimide+amine.secondary.aromatic", "uncat_ea_kj_mol")) == (188.0, 108.0)
    assert (g("benzoxazine+epoxy", "onset_uncatalyzed_c"), g("benzoxazine+epoxy", "uncat_ea_kj_mol"), g("benzoxazine+epoxy", "same_as")) == (203.0, 81.0, "benzoxazine.ring_opening")
    assert (g("epoxy+cyanate", "onset_uncatalyzed_c"), g("epoxy+cyanate", "uncat_ea_kj_mol"), g("epoxy+cyanate", "onset_catalyzed_c"), g("epoxy+cyanate", "cat_ea_kj_mol")) == (220.0, 106.7, 150.0, 92.0)
    for rid in ("silanol.condensation-water", "silanol+silane.alkoxy"):
        assert (g(rid, "onset_uncatalyzed_c"), g(rid, "uncat_basis")) == (100.0, "恆溫")
    for rid in ("epoxy+amine.secondary.aliphatic", "maleimide+amine.primary.aliphatic", "maleimide+amine.secondary.aliphatic"):
        assert (g(rid, "onset_uncatalyzed_c"), g(rid, "uncat_basis")) == (25.0, "恆溫")
    assert (g("hydrosilylation", "onset_catalyzed_c"), g("hydrosilylation", "cat_basis"), g("hydrosilylation", "cat_rate_k_min"), g("hydrosilylation", "cat_ea_kj_mol")) == (70.0, "DSC", 10.0, 90.0)
    for rid in ("melamine.methylol+amide.nh", "melamine.alkoxymethyl+amide.nh"):
        assert (g(rid, "onset_catalyzed_c"), g(rid, "cat_basis")) == (82.0, "恆溫")
    assert g("melamine.methylol+amide.nh", "same_as") == "melamine.methylol+hydroxyl.alcohol"
    assert g("melamine.alkoxymethyl+amide.nh", "same_as") == "melamine.alkoxymethyl+hydroxyl.alcohol"
    assert (g("silane.hydrolysis", "onset_catalyzed_c"), g("silane.hydrolysis", "cat_basis")) == (25.0, "恆溫")
    assert g("glycoluril+hydroxyl.alcohol", "same_as") == "glycoluril+hydroxyl.phenolic"
    assert (g("glycoluril+hydroxyl.alcohol", "onset_catalyzed_c"), g("glycoluril+hydroxyl.phenolic", "onset_catalyzed_c")) == (95.0, 95.0)  # 數值不動
    # catalyst ref 欄留空
    for rid in ("hydrosilylation", "epoxy+cyanate"):
        assert g(rid, "cat_ref_mol_pct") is None and g(rid, "cat_order") is None
    assert all(r["review_status"] == "pending" for r in t.values())


def test_case_16_secondary_aromatic_amine() -> None:
    r = _run([_c("d", DGEBA, 60), _c("m", DMMDA, 40)], 100.0)
    assert _pair(r, "epoxy+amine.secondary.aromatic")["judgement"]["text"] == "可能不反應：硬化 180 秒約需 151 ± 40 °C 以上才開始反應"


def test_case_17_benzoxazine_epoxy_same_as() -> None:
    r = _run([_c("d", DGEBA, 50), _c("b", BAA, 50)], 180.0)
    rules = [p["ruleId"] for p in r["pairs"]]
    assert sorted(rules) == ["benzoxazine+epoxy", "benzoxazine.ring_opening"]
    for p in r["pairs"]:
        assert p["judgement"]["text"] == "接近起始溫度（約 197 ± 30 °C，180 秒），請確認（未加酸）"
    j = _pair(r, "benzoxazine+epoxy")["judgement"]
    assert j["sameAs"]["ruleId"] == "benzoxazine.ring_opening" and j["sameAs"]["name"] != ""
    assert "sameAs" not in _pair(r, "benzoxazine.ring_opening")["judgement"]


def test_case_18_secondary_aliphatic_amine() -> None:
    r = _run([_c("d", DGEBA, 80), _c("p", PIPERAZINE, 20)], 100.0)
    assert [p["ruleId"] for p in r["pairs"]] == ["epoxy+amine.secondary.aliphatic"]
    assert r["pairs"][0]["judgement"]["text"] == "會反應"


def test_case_19_isocyanate_phenol_text() -> None:
    comps = [_c("m", MDI, 52), _c("b", BPA, 48)]
    j = _run(comps, 100.0)["pairs"][0]["judgement"]
    assert j["text"] == "請確認：未加錫化合物或三級胺；酚和異氰酸酯的反應比醇慢數百倍，通常需要催化劑" and j["level"] == "confirm"
    # 加了催化劑：維持「未檢查硬化溫度」
    dbtdl = _c("t", "CCCC[Sn](CCCC)(OC(=O)CCCCCCCCCCC)OC(=O)CCCCCCCCCCC", 0.1, CAT)
    j2 = _run([*comps, dbtdl], 100.0)["pairs"][0]["judgement"]
    assert j2["text"] == cc.NO_ONSET_TEXT
    # 這條規則的 notes 記了 25 °C 的相對速率常數
    assert "酚 0.005" in cc.load_reaction_temperature()["isocyanate+phenol"]["notes"] and "一級醇 2–4" in cc.load_reaction_temperature()["isocyanate+phenol"]["notes"]


def test_case_20_classification_counts_and_same_as() -> None:
    t = cc.load_reaction_temperature()
    assert len(t) == 60
    with_onset = {rid for rid, r in t.items() if r["onset_uncatalyzed_c"] is not None or r["onset_catalyzed_c"] is not None}
    radical = set(ro.RULE_MONOMER)
    photo = {rid for rid, r in t.items() if "需照光" in r["catalyst_class"]}
    only_speed = {"isocyanate+phenol"}
    assert len(with_onset) == 43 and len(radical) == 9 and len(photo) == 7 and len(only_speed) == 1
    # 互不重疊，加起來是全部 60 條
    assert not (with_onset & radical or with_onset & photo or with_onset & only_speed or radical & photo or radical & only_speed or photo & only_speed)
    assert with_onset | radical | photo | only_speed == set(t)
    for rid, r in t.items():
        if r["same_as"]:
            assert r["same_as"] in t and r["same_as"] != rid, rid
    assert sum(1 for r in t.values() if r["same_as"]) == 10


def test_same_as_loader_rejects_bad_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    text = cc.read_data_file(cc.TEMPERATURE_FILE)
    import csv
    import io

    rows = list(csv.reader(io.StringIO(text, newline="")))
    col = rows[0].index("same_as")
    for rid, ref, msg in (("resol.methylol-ether", "resol.methylol-ether", "不能指向自己"), ("resol.methylol-ether", "no.such.rule", "不在表中")):
        mod = [list(r) for r in rows]
        for r in mod:
            if r[0] == rid:
                r[col] = ref
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(mod)
        monkeypatch.setattr(cc, "read_data_file", lambda name, _o=out.getvalue(), _orig=cc.read_data_file: _o if name == cc.TEMPERATURE_FILE else _orig(name))
        cc.load_reaction_temperature.cache_clear()
        with pytest.raises(cc.CatalystTableError, match=msg):
            cc.load_reaction_temperature()
    monkeypatch.undo()
    cc.load_reaction_temperature.cache_clear()
    assert len(cc.load_reaction_temperature()) == 60


def test_data_tables_columns_and_values() -> None:
    mono = ro.load_monomers()
    assert list(mono) == ["acrylate", "methacrylate", "styrene"]
    assert (mono["acrylate"]["ap_l_mol_s"], mono["acrylate"]["ep_kj_mol"], mono["acrylate"]["at_l_mol_s"], mono["acrylate"]["et_kj_mol"], mono["acrylate"]["f"]) == (2.21e7, 17.9, 1.0e9, 0.0, 0.6)
    assert (mono["methacrylate"]["ap_l_mol_s"], mono["methacrylate"]["ep_kj_mol"], mono["methacrylate"]["at_l_mol_s"], mono["methacrylate"]["et_kj_mol"], mono["methacrylate"]["f"]) == (4.9e5, 18.21, 9.8e7, 2.93, 0.43)
    assert (mono["styrene"]["ap_l_mol_s"], mono["styrene"]["ep_kj_mol"], mono["styrene"]["at_l_mol_s"], mono["styrene"]["et_kj_mol"], mono["styrene"]["f"]) == (4.27e7, 32.5, 9.8e7, 2.93, 0.43)
    assert all(m["review_status"] == "pending" and m["source"] != "" for m in mono.values())
    ini = {r["id"]: r for r in ro.load_initiators()}
    assert (ini["azo.nitrile"]["ad_1_s"], ini["azo.nitrile"]["ed_kj_mol"]) == (2.89e15, 130.23)
    assert (ini["diacyl.aromatic"]["ad_1_s"], ini["diacyl.aromatic"]["ed_kj_mol"]) == (6.94e13, 122.35)
    assert (ini["dialkyl.cumyl"]["ad_1_s"], ini["dialkyl.cumyl"]["ed_kj_mol"]) == (9.24e15, 152.67)
    assert (ini["azo.cyclohexyl"]["ad_1_s"], ini["azo.cyclohexyl"]["ed_kj_mol"]) == (1.10e16, 142.0)
    assert len(ini) == 15 and all(r["review_status"] == "pending" and r["source"] != "" for r in ini.values())
    assert set(ro.RULE_MONOMER) <= {r["id"] for r in cl.load_all_reaction_rules()}
