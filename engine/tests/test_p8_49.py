"""任務 P8-49：補反應規則第二批（非鎓鹽光酸、甘脲、三聚氰胺＋光酸）與四個小修正。
只檢查程式有沒有照任務卡做（D17）；預期值是任務卡第六節的數字與文字；只用公開代表結構（D75）。
硬化 60 秒；聚合物 Mw 2000、PDI 2；數字為重量比。"""

from __future__ import annotations

import pytest
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors

from moleform_core import catalyst_check as cc
from moleform_core import crosslink as cl
from moleform_core import cure_prediction as cp
from moleform_core import layer1 as l1
from moleform_core import reactive_motifs as rmo
from moleform_core.crosslink import analyze_crosslink, load_functional_groups, parse_structure

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
PN = "[*:1]Cc1cc([*:2])ccc1O"
PHS = "[*:1]CC([*:2])c1ccc(O)cc1"
TMMGU = "COCN1C(=O)N(COC)C2C1N(COC)C(=O)N2COC"
HMMM = "COCN(COC)c1nc(N(COC)COC)nc(N(COC)COC)n1"
TPS = "c1ccc(cc1)[S+](c1ccccc1)c1ccccc1.O=S(=O)([O-])C(F)(F)F"
PTSA = "Cc1ccc(cc1)S(=O)(=O)O"
MDT = "O=C1C2C3CC(C=C3)C2C(=O)N1OS(=O)(=O)C(F)(F)F"
NIT = "O=C1c2cccc3cccc(c23)C(=O)N1OS(=O)(=O)C(F)(F)F"
OXS = "Cc1ccccc1C(C#N)=C1C=CC(=NOS(=O)(=O)CCC)S1"
TRZ = "COc1ccc(cc1)-c1nc(nc(n1)C(Cl)(Cl)Cl)C(Cl)(Cl)Cl"
HDDA = "C=CC(=O)OCCCCCCOC(=O)C=C"
TPO = "Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1"
DCPA = "C=CC(=O)OC1CC2CC1C1C=CCC21"
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
PGME = "COCC(C)O"
MAA = "CC(=C)C(=O)O"
ADIPIC = "OC(=O)CCCCC(=O)O"
TRIACID = "OC(=O)CC(C(=O)O)CC(=O)O"
CAT = "Catalyst/Initiator"
PHOTO_ACID_NOTE = "這類光酸受熱也可能產生酸，文獻的熱分解起始約 135–227 °C（依結構而異），高溫烘烤時可能提前反應。"


def _c(i: str, smiles: str, mass: float, category: str = "Monomer", **extra: object) -> dict:
    d: dict = {"id": i, "name": i, "category": category, "canonicalSmiles": smiles, "massRel": mass, **extra}
    if "*" in smiles:
        d["polymer"] = {"mwInput": 2000.0, "pdiInput": 2.0}
    else:
        d["molarMass"] = Descriptors.MolWt(Chem.MolFromSmiles(smiles))
    return d


def _run(comps: list[dict], temp: float | None = 110.0, sec: float = 60.0, **kw: object) -> dict:
    return analyze_crosslink(comps, cure_temp_c=temp, cure_time_min=sec / 60.0, **kw)  # type: ignore[arg-type]


def _text(r: dict) -> str:
    return r["reactionJudgement"]["text"]


def _notes(r: dict) -> list[str]:
    return r["reactionJudgement"]["unpaired"]["notes"]


def _rule_ids(r: dict) -> list[str]:
    return [p["ruleId"] for p in r["pairs"]]


def _motif_ids(r: dict) -> set[str]:
    return {h["motifId"] for m in r.get("reactiveMotifs", []) for h in m["motifs"]}


def _comps_phs_tmmgu(extra: list[dict] | None = None) -> list[dict]:
    return [_c("p", PHS, 83, "Resin"), _c("g", TMMGU, 15, "Resin"), _c("t", MDT, 2, CAT), *(extra or [])]


def _gel_conversion(r: dict, comps: list[dict]) -> float | None:
    total = sum(c["massRel"] for c in comps if c["category"] != "Solvent")
    wt = {c["id"]: c["massRel"] / total * 100 for c in comps if c["category"] != "Solvent"}
    prep = l1.prepare_layer1(
        r, [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]], **({"polymer": c["polymer"]} if "polymer" in c else {})} for c in comps if c["id"] in wt], "wt", wt
    )
    assert prep["ok"] is True, prep
    out = l1.compute_layer1(prep["setup"], 1.0)
    assert out is not None
    return out["gelConversion"]


# ---------- 一、資料 ----------


def test_motif_table_treat_as_group() -> None:
    treat = {r["id"]: r["treat_as_group"] for r in rmo.load_motifs() if r["treat_as_group"]}
    assert treat == {
        "acrylic.acid": "acrylic.acid",
        "acid.carboxylic": "acid.carboxylic",
        "pi.acylphosphine": "initiator.photo",
        "pi.oxime.ester": "initiator.photo",
        "pi.benzil.ketal": "initiator.photo",
        "pi.amino.ketone": "initiator.photo",
        "pag.triazine": "pag.onium",
        "pag.nonionic.sulfonate": "pag.onium",
        "nalkoxymethyl.amide": "nalkoxymethyl.amide",
    }
    assert len(rmo.load_motifs()) == 29


def test_extra_rules_glycoluril_rows() -> None:
    extra = {r["id"]: r for r in cl.load_extra_reaction_rules()}
    assert list(extra) == ["epoxy+carboxylic", "acrylic.acid+initiator.thermal", "acrylic.acid+initiator.photo", "glycoluril+hydroxyl.phenolic", "glycoluril+hydroxyl.alcohol"]
    p, a = extra["glycoluril+hydroxyl.phenolic"], extra["glycoluril+hydroxyl.alcohol"]
    assert p["reaction_smarts"] == "[NX3;$(N-C=O):1][CH2:2][OX2:3][#6;!$(C=O):4].[OX2H1:5][cX3:6]>>[N:1][C:2][O:5][c:6].[O:3][#6:4]"
    assert a["reaction_smarts"] == "[NX3;$(N-C=O):1][CH2:2][OX2:3][#6;!$(C=O):4].[OX2H1:5][CX4:6]>>[N:1][C:2][O:5][C:6].[O:3][#6:4]"
    for r, g in ((p, "hydroxyl.phenolic"), (a, "hydroxyl.alcohol")):
        assert (r["group_a"], r["group_b"], r["functionality_a"], r["functionality_b"], r["catalyst_required"], r["review_status"]) == ("nalkoxymethyl.amide", g, 1, 1, "酸", "pending")
        assert r["bond_volume_change"] is None and r["byproduct"] == ""
        assert len(r["should_react"]) >= 2 and len(r["should_not_react"]) >= 2
    base = {r["id"]: r for r in cl.load_reaction_rules()}
    assert len(base) == 55 and len(load_functional_groups()) == 39  # 不改


def test_methacrylic_acid_smarts() -> None:
    new = "[CH2:1]=[C;$([CH1]),$([CH0]-[CH3]):2]-[CX3:3](=[OX1:4])-[OX2H1:5].[C;v3;+0:6]>>[C:6]-[C:1]-[C:2]-[C:3](=[O:4])-[O:5]"
    extra = {r["id"]: r for r in cl.load_extra_reaction_rules()}
    for rid, rad in (("acrylic.acid+initiator.thermal", "C[C](C)C#N"), ("acrylic.acid+initiator.photo", "O=[C]c1ccccc1")):
        r = extra[rid]
        assert r["reaction_smarts"] == new
        assert f"CC(=C)C(=O)O+{rad}" in r["should_react"] and f"CC(=C)C(=O)O+{rad}" not in r["should_not_react"]
        assert "只用於配對、計量與標記" in r["notes"]
        rxn = AllChem.ReactionFromSmarts(r["reaction_smarts"])
        assert rxn.RunReactants((Chem.MolFromSmiles("CC(=C)C(=O)O"), Chem.MolFromSmiles(rad)))
        assert rxn.RunReactants((Chem.MolFromSmiles("C=CC(=O)O"), Chem.MolFromSmiles(rad)))
        assert not rxn.RunReactants((Chem.MolFromSmiles("C=C(CC)C(=O)O"), Chem.MolFromSmiles(rad)))


def _reacts(rxn: AllChem.ChemicalReaction, a: str, b: str) -> bool:
    ma, mb = Chem.MolFromSmiles(a), Chem.MolFromSmiles(b)
    assert ma is not None and mb is not None, (a, b)
    for order in ((ma, mb), (mb, ma)):
        try:
            if len(rxn.RunReactants(order)) > 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    return False


@pytest.mark.parametrize("rule", cl.load_extra_reaction_rules(), ids=lambda r: r["id"])
def test_extra_rules_should_react_and_should_not_react(rule: dict) -> None:
    rxn = AllChem.ReactionFromSmarts(rule["reaction_smarts"])
    for pair in rule["should_react"]:
        assert _reacts(rxn, *pair.split("+")), f"應反應：{pair}"
    for pair in rule["should_not_react"]:
        assert not _reacts(rxn, *pair.split("+")), f"不應反應：{pair}"


def test_tmmgu_only_hits_its_own_phenol_or_alcohol_rule() -> None:
    """四甲氧甲基甘脲＋苯酚只走酚規則，＋乙醇只走醇規則；HMMM 兩條都不命中。"""
    rules = {r["id"]: AllChem.ReactionFromSmarts(r["reaction_smarts"]) for r in cl.load_extra_reaction_rules() if r["id"].startswith("glycoluril")}
    ph, al = rules["glycoluril+hydroxyl.phenolic"], rules["glycoluril+hydroxyl.alcohol"]
    assert _reacts(ph, TMMGU, "Oc1ccccc1") and not _reacts(al, TMMGU, "Oc1ccccc1")
    assert _reacts(al, TMMGU, "CCO") and not _reacts(ph, TMMGU, "CCO")
    for rx in (ph, al):
        assert not _reacts(rx, HMMM, "Oc1ccccc1") and not _reacts(rx, HMMM, "CCO")


def test_temperature_table_glycoluril_and_photo_column() -> None:
    t = cc.load_reaction_temperature()
    assert cc.TEMPERATURE_COLUMNS[3] == "photo_catalyst_class"
    photo = {k for k, v in t.items() if v["photo_catalyst_class"] != ""}
    assert photo == {
        "melamine.methylol+hydroxyl.phenolic",
        "melamine.methylol+hydroxyl.alcohol",
        "melamine.methylol+amide.nh",
        "melamine.alkoxymethyl+hydroxyl.phenolic",
        "melamine.alkoxymethyl+hydroxyl.alcohol",
        "melamine.alkoxymethyl+amide.nh",
        "glycoluril+hydroxyl.phenolic",
        "glycoluril+hydroxyl.alcohol",
    }
    assert all(t[k]["photo_catalyst_class"] == "光酸產生劑（需照光）" for k in photo)
    for rid in ("glycoluril+hydroxyl.phenolic", "glycoluril+hydroxyl.alcohol"):
        row = t[rid]
        assert (row["catalyst_role"], row["catalyst_class"], row["onset_catalyzed_c"], row["cat_basis"]) == ("必需", "強酸（磺酸或磷酸）", 95.0, "恆溫")
        assert row["onset_uncatalyzed_c"] is None and row["cat_rate_k_min"] is None and row["cat_ea_kj_mol"] is None
        assert "TW419615B 實例 III" in row["source"] and "估計值" in row["notes"] and row["review_status"] == "pending"
        assert "95 °C、1 分鐘可形成負型圖案" in row["basis"]
    assert "沿用酚的值" in t["glycoluril+hydroxyl.alcohol"]["notes"]
    assert t["epoxy+phenol"]["photo_catalyst_class"] == ""


# ---------- 二、第六節各案例 ----------


@pytest.mark.parametrize("pag,name", [(NIT, "光酸產生劑（N–O 磺酸酯）"), (TRZ, "光酸產生劑（三氯甲基三嗪）")])
def test_case_1_non_onium_pag_pairs_with_epoxy(pag: str, name: str) -> None:
    r = _run([_c("e", DGEBA, 98, "Resin"), _c("t", pag, 2, CAT)])
    assert _rule_ids(r) == ["epoxy+pag.cationic"]
    assert _text(r) == "照光後會反應"
    assert r["pairs"][0]["groupBName"] == name and "鎓鹽" not in r["pairs"][0]["groupBName"]
    assert "t" in r["markedAtoms"] and len(r["markedAtoms"]["t"]) >= 1


@pytest.mark.parametrize("pag", [MDT, OXS])
def test_case_2_pag_own_double_bonds_are_not_reported(pag: str) -> None:
    r = _run([_c("e", DGEBA, 98, "Resin"), _c("t", pag, 2, CAT)])
    assert _rule_ids(r) == ["epoxy+pag.cationic"] and _text(r) == "照光後會反應"
    blob = _text(r) + "".join(_notes(r))
    for word in ("降冰片烯", "雙鍵", "環內雙鍵", "自行聚合", "缺少搭配", "尚未支援"):
        assert word not in blob, word
    assert r["reactionJudgement"]["unpaired"]["missing"] == [] and r["reactionJudgement"]["unpaired"]["unsupported"] == []
    # 該成分的詳細視窗仍看得到這些基團
    t = next(c for c in r["components"] if c["id"] == "t")
    assert any(g["groupId"] == "pag.onium" for g in t["groups"])
    if pag == MDT:
        assert any(g["groupId"] == "norbornene" for g in t["groups"])
    else:
        assert {"double.ring", "double.chain"} <= _motif_ids(r)


def test_case_2_initiator_exemption_does_not_apply_to_monomers_or_polymers() -> None:
    # 單體自己的提醒要保留（案例 13）
    r = _run([_c("d", DCPA, 99), _c("i", AIBN, 1, CAT)])
    assert "環內雙鍵" in _text(r) and any("環內雙鍵" in n for n in _notes(r))
    # 聚合物不適用；小分子的 pi.*、pag.* motif 或 pag.onium、initiator.* 官能基才算
    assert rmo.is_initiator_like({"isPolymer": True, "groups": [{"groupId": "pag.onium"}]}, []) is False
    assert rmo.is_initiator_like({"isPolymer": False, "groups": []}, [{"role": "photoinitiator"}]) is True
    assert rmo.is_initiator_like({"isPolymer": False, "groups": [{"groupId": "initiator.thermal"}]}, []) is True
    assert rmo.is_initiator_like({"isPolymer": False, "groups": [{"groupId": "ether.epoxide"}]}, [{"role": "reactant"}]) is False


@pytest.mark.parametrize(
    "temp,text",
    [
        (110, "照光後會反應"),
        (80, "照光後可能不反應：硬化溫度低於約 95 °C"),
        (150, "照光後會反應；硬化溫度已達 135 °C，光酸可能受熱產生酸"),
    ],
)
def test_cases_3_4_5_glycoluril_with_photoacid(temp: float, text: str) -> None:
    comps = _comps_phs_tmmgu()
    r = _run(comps, temp)
    assert _rule_ids(r) == ["glycoluril+hydroxyl.phenolic"]
    assert _text(r) == text
    p = r["pairs"][0]
    assert p["a"]["f"] == 4 and p["groupAName"] == "N-烷氧甲基（例如甘脲）" and p["groupBName"] == "酚羥基"
    assert _gel_conversion(r, comps) is not None  # 凝膠點算得出
    assert PHOTO_ACID_NOTE in _notes(r)
    j = p["judgement"]
    assert j["photoOnly"] is True and j["catalystAdded"] is False and [h["id"] for h in j["photoHits"]] == ["t"]
    assert r["reactionJudgement"]["assumed"] == (temp == 80)  # 80 °C 是「可能不反應」→ 說明加「假設反應會進行」


def test_case_6_glycoluril_without_acid() -> None:
    comps = [_c("p", PHS, 85, "Resin"), _c("g", TMMGU, 15, "Resin")]
    r = _run(comps)
    assert _rule_ids(r) == ["glycoluril+hydroxyl.phenolic"]
    assert _text(r) == "可能不反應：缺少強酸（磺酸或磷酸）"
    j = r["pairs"][0]["judgement"]
    assert j["catalystNote"] == "也可以用光酸產生劑" and "photoOnly" not in j
    assert r["pairs"][0]["catalyst"]["message"].endswith("；也可以用光酸產生劑")
    assert not any("需照光" in w for w in r["warnings"])
    assert _gel_conversion(r, comps) is not None


def test_case_7_glycoluril_with_strong_acid() -> None:
    comps = [_c("p", PHS, 83, "Resin"), _c("g", TMMGU, 15, "Resin"), _c("t", PTSA, 2, CAT)]
    r = _run(comps)
    assert _text(r) == "會反應"
    j = r["pairs"][0]["judgement"]
    assert j["catalystAdded"] is True and "photoOnly" not in j and "catalystNote" not in j
    assert r["pairs"][0]["catalyst"]["status"] == "present"
    # 熱的酸優先：強酸與光酸都有時照現有流程（不加「照光後」）
    both = _run(_comps_phs_tmmgu([_c("a", PTSA, 1, CAT)]))
    assert _text(both) == "會反應" and "photoOnly" not in both["pairs"][0]["judgement"]
    # 95 °C 判定與其他配方的溫度比較：低於 95 °C
    assert _text(_run(comps, 80)) == "可能不反應：硬化溫度低於約 95 °C"


def test_case_8_melamine_with_photoacid() -> None:
    comps = [_c("p", PN, 83, "Resin"), _c("h", HMMM, 15, "Resin"), _c("t", TPS, 2, CAT)]
    r = _run(comps)
    assert _rule_ids(r) == ["melamine.alkoxymethyl+hydroxyl.phenolic"]
    assert _text(r) == "照光後會反應"  # 任務 P8-50：三聚氰胺＋酚加催化劑的起始溫度 82 °C（恆溫）；原本是「…（未檢查硬化溫度：缺起始溫度資料）」
    assert r["pairs"][0]["judgement"]["level"] == "ok" and r["pairs"][0]["judgement"]["photoOnly"] is True
    old = _run(comps, reaction_rules=cl.load_reaction_rules())
    assert _gel_conversion(r, comps) == _gel_conversion(old, comps)  # 凝膠點與改版前相同
    assert [p["a"] for p in r["pairs"]] == [p["a"] for p in old["pairs"]] and [p["b"] for p in r["pairs"]] == [p["b"] for p in old["pairs"]]
    # 沒填硬化溫度：「照光後」加現有的未設定溫度文字
    assert _text(_run(comps, None)) == "照光後會反應（未設定硬化溫度，未檢查溫度）"
    # 有起始溫度的醇規則：照光後用加催化劑的 82 °C
    alc = [_c("a", "OCCO", 30), _c("h", HMMM, 15, "Resin"), _c("t", TPS, 2, CAT)]
    assert _text(_run(alc, 100)) == "照光後會反應"
    assert _text(_run(alc, 60)) == "照光後可能不反應：硬化溫度低於約 82 °C"


def test_case_9_melamine_without_photoacid_is_unchanged() -> None:
    for comps, text in (
        # 任務 P8-50：三聚氰胺＋酚有起始溫度（未加 123 °C DSC → 60 秒恆溫 132 ± 40 °C；加催化劑 82 °C 恆溫），不再是「沒有…起始溫度資料」
        ([_c("p", PN, 85, "Resin"), _c("h", HMMM, 15, "Resin")], "接近起始溫度（約 132 ± 40 °C，60 秒），請確認（未加強酸（磺酸或磷酸））"),
        ([_c("p", PN, 83, "Resin"), _c("h", HMMM, 15, "Resin"), _c("t", PTSA, 2, CAT)], "會反應"),
    ):
        r = _run(comps)
        assert _text(r) == text
        old = _run(comps, reaction_rules=cl.load_reaction_rules())
        assert r["pairs"] == old["pairs"] and r["reactionJudgement"] == old["reactionJudgement"] and r["markedAtoms"] == old["markedAtoms"]
        assert "photoOnly" not in r["pairs"][0]["judgement"]


def test_case_10_glycoluril_not_built_when_phenol_is_paired_with_epoxy() -> None:
    comps = [_c("p", PN, 45, "Resin"), _c("e", DGEBA, 45, "Resin"), _c("g", TMMGU, 10, "Resin")]
    r = _run(comps, 180)
    assert _rule_ids(r) == ["epoxy+phenol"]
    assert _motif_ids(r) == {"nalkoxymethyl.amide"} and _text(r).endswith("另有未計入的反應基團：N-烷氧甲基（例如甘脲）（g）")
    assert all(not any(g["groupId"] == "nalkoxymethyl.amide" for g in c["groups"]) for c in r["components"])
    old = _run(comps, 180, reaction_rules=cl.load_reaction_rules())
    assert r["pairs"] == old["pairs"] and r["reactionJudgement"] == old["reactionJudgement"] and r["markedAtoms"] == old["markedAtoms"]
    assert _gel_conversion(r, comps) == _gel_conversion(old, comps)


def test_case_10_other_crosslinkers_also_block_glycoluril() -> None:
    # 三聚氰胺已和酚配對
    mel = _run([_c("p", PN, 60, "Resin"), _c("h", HMMM, 20, "Resin"), _c("g", TMMGU, 10, "Resin")])
    assert not any(x.startswith("glycoluril") for x in _rule_ids(mel)) and "nalkoxymethyl.amide" in _motif_ids(mel)
    # 異氰酸酯已和醇配對（沒有酚）
    iso = _run([_c("a", "OCCO", 20), _c("i", "O=C=NCCCCCCN=C=O", 40, "Resin"), _c("g", TMMGU, 10, "Resin")])
    assert not any(x.startswith("glycoluril") for x in _rule_ids(iso))


def test_case_11_phenol_only_and_solvent_alcohol_excluded() -> None:
    base = _comps_phs_tmmgu()
    with_solvent = _comps_phs_tmmgu([_c("s", PGME, 50, "Solvent", liquid=True)])
    r, rs = _run(base), _run(with_solvent)
    assert _rule_ids(rs) == ["glycoluril+hydroxyl.phenolic"]
    assert _gel_conversion(rs, with_solvent) == _gel_conversion(r, base)
    # 沒有液態標記的醇、而且有酚：還是只建立酚規則（配方有酚 OH 時只建立酚規則）
    not_liquid = _run(_comps_phs_tmmgu([_c("s", PGME, 5)]))
    assert _rule_ids(not_liquid) == ["glycoluril+hydroxyl.phenolic"]


def test_glycoluril_alcohol_rule_when_no_phenol() -> None:
    comps = [_c("a", "OCCO", 30), _c("g", TMMGU, 20, "Resin"), _c("t", MDT, 2, CAT)]
    r = _run(comps)
    assert _rule_ids(r) == ["glycoluril+hydroxyl.alcohol"] and _text(r) == "照光後會反應"
    assert r["pairs"][0]["groupBName"] != "" and r["pairs"][0]["a"]["f"] == 4
    assert _text(_run(comps, 80)) == "照光後可能不反應：硬化溫度低於約 95 °C"
    # 只有溶劑醇（liquid）：不建立配對，N-烷氧甲基缺搭配
    solvent = _run([_c("s", PGME, 50, "Solvent", liquid=True), _c("g", TMMGU, 20, "Resin")])
    assert _rule_ids(solvent) == [] and "缺少搭配成分：N-烷氧甲基需要含 OH 的成分與酸催化劑" in _text(solvent)


def test_case_12_methacrylic_acid_with_aibn() -> None:
    r = _run([_c("m", MAA, 99), _c("i", AIBN, 1, CAT)])
    assert _rule_ids(r) == ["acrylic.acid+initiator.thermal"]
    assert r["pairs"][0]["a"]["f"] == 2.0


def test_case_13_acrylate_monomers_unchanged() -> None:
    h = _run([_c("h", HDDA, 99), _c("i", TPO, 1, CAT)])
    assert _rule_ids(h) == ["acrylate+initiator.photo"] and _text(h) == "照光後會反應" and _notes(h) == ["會形成交聯網路。"]
    d = _run([_c("d", DCPA, 99), _c("i", AIBN, 1, CAT)])
    assert _rule_ids(d) == ["acrylate+initiator.thermal"]
    assert _text(d) == "會反應；另有未計入的反應基團：環內雙鍵（d）"  # 單體自己的環內雙鍵提醒要保留（任務 P8-50：起始溫度由起始劑算）
    assert "d：環內雙鍵——後烤時可能進一步交聯，沒有計入；程式還沒有這個反應的規則，沒有計入凝膠與網路。" in _notes(d)


# ---------- 三、判定規則與提醒的細節 ----------


def test_thermal_acid_note_only_with_nonionic_sulfonate() -> None:
    for pag, expect in ((MDT, True), (NIT, True), (OXS, True), (TRZ, False), (TPS, False)):
        r = _run([_c("e", DGEBA, 98, "Resin"), _c("t", pag, 2, CAT)])
        assert (PHOTO_ACID_NOTE in _notes(r)) is expect, pag
    # 硬化溫度 ≥ 135 °C 才接到判定文字後面；< 135 °C 不加
    for temp, tail in ((134.9, False), (135.0, True), (200.0, True)):
        r = _run([_c("e", DGEBA, 98, "Resin"), _c("t", NIT, 2, CAT)], temp)
        assert _text(r).endswith("；硬化溫度已達 135 °C，光酸可能受熱產生酸") is tail, temp
    assert "135 °C" not in _text(_run([_c("e", DGEBA, 98, "Resin"), _c("t", TRZ, 2, CAT)], 200))
    assert "135 °C" not in _text(_run([_c("e", DGEBA, 98, "Resin"), _c("t", TPS, 2, CAT)], 200))
    # 標了 liquid 的溶劑區成分不檢查
    assert PHOTO_ACID_NOTE not in _notes(_run([_c("e", DGEBA, 98, "Resin"), _c("t", NIT, 2, "Solvent", liquid=True)]))


def test_missing_partner_texts() -> None:
    ph = _run([_c("p", PN, 100, "Resin")])
    assert "缺少搭配成分：酚羥基需要環氧、異氰酸酯、三聚氰胺類或甘脲交聯劑" in _text(ph)
    alc = _run([_c("a", "OCC", 100)])
    assert any("異氰酸酯、三聚氰胺類或甘脲交聯劑" in n for n in _notes(alc))
    gly = _run([_c("g", TMMGU, 100, "Resin")])
    assert "缺少搭配成分：N-烷氧甲基需要含 OH 的成分與酸催化劑" in _text(gly)


def test_golden_path_is_unchanged() -> None:
    comps = _comps_phs_tmmgu()
    r = analyze_crosslink(comps, cure_temp_c=110.0, temperature_table={})
    assert "reactiveMotifs" not in r and [p["ruleId"] for p in r["pairs"]] == []
    custom = analyze_crosslink(comps, cure_temp_c=110.0, reaction_rules=cl.load_reaction_rules())
    assert [p["ruleId"] for p in custom["pairs"]] == [] and "nalkoxymethyl.amide" in _motif_ids(custom)


def test_component_kind_and_site_roles_ignore_the_extra_rules() -> None:
    from moleform_core import component_kind, site_roles

    ids = {g["id"] for g in component_kind._reactive_groups()}
    assert "nalkoxymethyl.amide" not in ids
    assert not any(k.startswith("glycoluril") for rules in site_roles.derive_roles().values() for k in rules["rules"])


# ---------- 四、固化預測 ----------


def _cure(comps: list[dict], temp: float | None = 110.0, sec: float = 60.0) -> dict:
    r = _run(comps, temp, sec)
    total = sum(c["massRel"] for c in comps)
    wt = {c["id"]: c["massRel"] / total * 100 for c in comps}
    solid = {"unit": "wt", "components": [{"id": c["id"], "name": c["name"], "category": c["category"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]], **({"polymer": c["polymer"]} if "polymer" in c else {})} for c in comps]}
    mn = {c["id"]: 1000.0 for c in comps if "*" in c["canonicalSmiles"]}
    return cp.compute_cure_prediction(r, solid, wt, mn, temp)


def test_photo_only_kinetics_is_not_applicable() -> None:
    out = _cure(_comps_phs_tmmgu())
    assert out["supported"] is True and out["ruleId"] == "glycoluril+hydroxyl.phenolic"
    k = out["kinetics"]
    assert k["status"] == "na" and k["reason"] == "需要照光，沒有計算曝光後的反應程度" and k["ruleId"] == "glycoluril+hydroxyl.phenolic"
    assert out["tgInf"]["status"] == "predicted" and out["mCrl"]["status"] == "predicted"  # 凝膠點、完全固化 Tg 照常計算
    # 沒填硬化溫度也一樣標不適用（不要求先填溫度）
    assert _cure(_comps_phs_tmmgu(), None)["kinetics"]["status"] == "na"
    # 熱的酸：不是不適用
    hot = _cure([_c("p", PHS, 83, "Resin"), _c("g", TMMGU, 15, "Resin"), _c("t", PTSA, 2, CAT)])
    assert hot["kinetics"]["status"] != "na"
    # 兩者都沒有：維持缺催化劑的原因
    none = _cure([_c("p", PHS, 85, "Resin"), _c("g", TMMGU, 15, "Resin")])
    assert none["kinetics"]["status"] == "missing" and none["kinetics"]["reason"] == "可能不反應：缺少強酸（磺酸或磷酸）"
    # 三聚氰胺＋光酸
    mel = _cure([_c("p", PN, 83, "Resin"), _c("h", HMMM, 15, "Resin"), _c("t", TPS, 2, CAT)])
    assert mel["kinetics"]["status"] == "na" and mel["kinetics"]["reason"] == "需要照光，沒有計算曝光後的反應程度"


def test_cured_td_name_depends_on_gelation() -> None:
    chain = _cure([_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)], 150.0, 180.0)
    assert chain["tdCured"]["status"] == "ok" and chain["tdCured"]["name"] == "固化後（環氧）"
    gel = _cure([_c("e", DGEBA, 100, "Resin"), _c("a", TRIACID, 34.49)], 150.0, 180.0)
    assert gel["tdCured"]["name"] == "固化後（環氧網路）"
    # 數值不變：與名稱無關
    assert cp.CURED_TD_NAME == "固化後（環氧網路）" and cp.CURED_TD_NAME_NO_GEL == "固化後（環氧）"
    # 第 1 層不支援（不知道會不會凝膠）：照舊「環氧網路」
    sup = _cure([_c("e", DGEBA, 60, "Resin"), _c("h", HDDA, 20), _c("i", TPO, 2, CAT), _c("p", PN, 18, "Resin")], 150.0, 180.0)
    if sup["supported"] is False and sup["tdCured"]["status"] == "ok":
        assert sup["tdCured"]["name"] == "固化後（環氧網路）"


def test_td_cured_value_is_not_changed_by_the_name() -> None:
    comps = [_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)]
    r = _run(comps, 150.0, 180.0)
    wt = {"e": 70.0, "a": 30.0}
    solid = {"unit": "wt", "components": [{"id": c["id"], "name": c["name"], "category": c["category"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]]} for c in comps]}
    a = cp.compute_td_cured(r, solid, wt, 95, None)
    b = cp.compute_td_cured(r, solid, wt, 95, False)
    assert a["name"] == "固化後（環氧網路）" and b["name"] == "固化後（環氧）"
    assert {k: v for k, v in a.items() if k != "name"} == {k: v for k, v in b.items() if k != "name"}
    assert parse_structure(DGEBA) is not None
