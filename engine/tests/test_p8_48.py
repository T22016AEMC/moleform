"""任務 P8-48：補反應規則第一批（環氧＋羧酸、（甲基）丙烯酸、四類光起始劑、三種提醒文字）。
只檢查程式有沒有照任務卡做（D17）；預期值是任務卡第四節的數字與文字；只用公開代表結構（D75）。
未特別說明時硬化 150 °C、180 秒（3 分鐘）；容許差：溫度 ± 0.1 °C；PN 為 `[*:1]Cc1cc([*:2])ccc1O`（Mw 2000、PDI 2）。"""

from __future__ import annotations

import os

import pytest
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors

from moleform_core import catalyst_check as cc
from moleform_core import crosslink as cl
from moleform_core import cure_prediction as cp
from moleform_core import layer1 as l1
from moleform_core import reactive_motifs as rmo
from moleform_core.crosslink import analyze_crosslink, find_group_sites, load_functional_groups, parse_structure

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
PN = "[*:1]Cc1cc([*:2])ccc1O"
ADIPIC = "OC(=O)CCCCC(=O)O"
TRIACID = "OC(=O)CC(C(=O)O)CC(=O)O"
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
HDDA = "C=CC(=O)OCCCCCCOC(=O)C=C"
TPO = "Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1"
OXE01 = "CCCCCCC(=NOC(=O)c1ccccc1)C(=O)c1ccc(Sc2ccccc2)cc1"
IRG651 = "COC(OC)(c1ccccc1)C(=O)c1ccccc1"
IRG907 = "CSc1ccc(cc1)C(=O)C(C)(C)N1CCOCC1"
BENZOPHENONE = "O=C(c1ccccc1)c1ccccc1"
DCPA_ENE = "C=CC(=O)OC1CC2CC1C1C=CCC21"
PAA_UNIT = "*Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C(*)=O)cc3C(=O)O)cc2)cc1"
IMIDAZOLE = "Cc1ncc[nH]1"
CHOLINE = "C[N+](C)(C)CCO.[Cl-]"


def _c(i: str, smiles: str, mass: float, category: str = "Monomer", **extra: object) -> dict:
    d: dict = {"id": i, "name": i, "category": category, "canonicalSmiles": smiles, "massRel": mass, **extra}
    if "*" not in smiles:
        d["molarMass"] = Descriptors.MolWt(Chem.MolFromSmiles(smiles))
    return d


def _run(comps: list[dict], temp: float | None = 150.0, sec: float = 180.0) -> dict:
    return analyze_crosslink(comps, cure_temp_c=temp, cure_time_min=sec / 60.0)


def _notes(r: dict) -> list[str]:
    return r["reactionJudgement"]["unpaired"]["notes"]


def _rule_ids(r: dict) -> list[str]:
    return [p["ruleId"] for p in r["pairs"]]


def _motif_ids(r: dict) -> set[str]:
    return {h["motifId"] for m in r.get("reactiveMotifs", []) for h in m["motifs"]}


# ---------- 一、資料 ----------


def test_motif_table_has_new_column_and_rows() -> None:
    rows = rmo.load_motifs()
    assert len(rows) == 29
    ids = [r["id"] for r in rows]
    assert ids.index("acrylic.acid") == ids.index("double.ring") - 1  # 放在 double.ring 之前
    treat = {r["id"]: r["treat_as_group"] for r in rows if r["treat_as_group"]}
    assert treat == {
        "acrylic.acid": "acrylic.acid",
        "acid.carboxylic": "acid.carboxylic",
        "pi.acylphosphine": "initiator.photo",
        "pi.oxime.ester": "initiator.photo",
        "pi.benzil.ketal": "initiator.photo",
        "pi.amino.ketone": "initiator.photo",
        # 任務 P8-49
        "pag.triazine": "pag.onium",
        "pag.nonionic.sulfonate": "pag.onium",
        "nalkoxymethyl.amide": "nalkoxymethyl.amide",
    }
    by = {r["id"]: r for r in rows}
    assert by["acrylic.acid"]["name_zh"] == "丙烯酸或甲基丙烯酸" and by["acrylic.acid"]["reactive_atom_maps"] == [1, 2]
    assert by["pi.benzophenone"]["treat_as_group"] == "" and by["pi.benzophenone"]["advice_zh"] == "需要搭配胺類等供氫體，程式還沒支援"
    assert by["double.ring"]["advice_zh"] == "後烤時可能進一步交聯，沒有計入"
    assert by["acid.carboxylic"]["reactive_atom_maps"] == [2]


@pytest.mark.parametrize(
    "smiles,expected",
    [
        ("CC(=O)O", 1),
        ("OC(=O)c1ccccc1", 1),
        (ADIPIC, 2),
        (TRIACID, 3),
        ("OC(=O)c1ccccc1C(=O)O", 2),  # 鄰苯二甲酸：兩個都是羧酸（沒有醯胺）
        ("OC(=O)c1ccccc1C(=O)NC", 0),  # 鄰苯二甲醯胺酸（醯胺酸）
        ("OC(=O)c1ccccc1C(=O)OC", 1),  # 單酯：沒有醯胺，不排除
        ("CCOC(=O)O", 0),  # 碳酸單酯
        ("CNC(=O)O", 0),  # 胺基甲酸
    ],
)
def test_carboxylic_smarts_exclusions(smiles: str, expected: int) -> None:
    mol = parse_structure(smiles)
    hits = {h["motifId"]: len(h["sites"]) for h in rmo.find_motif_sites(mol, [])}
    assert hits.get("acid.carboxylic", 0) == expected


def test_polyamic_acid_unit_does_not_hit_carboxylic_even_without_chain_help() -> None:
    mol = parse_structure(PAA_UNIT)
    # groups=[]：不靠官能基，也不靠 chain_recognized_atoms 的輔助，新 SMARTS 本身就排除
    q, maps = rmo._query(next(r["smarts"] for r in rmo.load_motifs() if r["id"] == "acid.carboxylic"))
    from moleform_core.vw import raw_matches

    dummies = {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0}
    assert [m for m in raw_matches(mol, q) if not any(a in dummies for a in m)] == []


@pytest.mark.parametrize(
    "smiles,expected",
    [("C=CC(=O)O", 1), ("CC(=C)C(=O)O", 1), ("C=CC(=O)OC", 0), ("CC=CC(=O)O", 0), ("C=CC(=O)N", 0), ("C=C(CC)C(=O)O", 0)],
)
def test_acrylic_acid_smarts(smiles: str, expected: int) -> None:
    hits = {h["motifId"]: len(h["sites"]) for h in rmo.find_motif_sites(parse_structure(smiles), [])}
    assert hits.get("acrylic.acid", 0) == expected


def test_extra_rules_file() -> None:
    extra = cl.load_extra_reaction_rules()
    assert [r["id"] for r in extra] == ["epoxy+carboxylic", "acrylic.acid+initiator.thermal", "acrylic.acid+initiator.photo", "glycoluril+hydroxyl.phenolic", "glycoluril+hydroxyl.alcohol"]  # 任務 P8-49 加後兩條
    assert all(r["review_status"] == "pending" for r in extra)
    ec = extra[0]
    assert (ec["group_a"], ec["group_b"], ec["functionality_a"], ec["functionality_b"], ec["catalyst_required"]) == ("ether.epoxide", "acid.carboxylic", 1, 1, "none")
    assert ec["reaction_smarts"] == "[CX3:4](=[OX1:5])[OX2H1:1].[O:2]1[C:3][C:6]1>>[C:4](=[O:5])[O:1][C:3][C:6][O:2]"
    assert ec["bond_volume_change"] is None
    base = {r["id"]: r for r in cl.load_reaction_rules()}
    for ex, ref in (("acrylic.acid+initiator.thermal", "acrylate+initiator.thermal"), ("acrylic.acid+initiator.photo", "acrylate+initiator.photo")):
        r = next(x for x in extra if x["id"] == ex)
        assert (r["functionality_a"], r["functionality_b"], r["bond_volume_change"], r["reaction_type"], r["catalyst_required"]) == (
            base[ref]["functionality_a"], base[ref]["functionality_b"], base[ref]["bond_volume_change"], base[ref]["reaction_type"], base[ref]["catalyst_required"])
        assert r["bond_volume_change"] == 22.6
    ids = [r["id"] for r in cl.load_all_reaction_rules()]
    assert ids[: len(base)] == [r["id"] for r in cl.load_reaction_rules()] and ids[-len(extra):] == [r["id"] for r in extra]
    assert len(cl.load_reaction_rules()) == 55  # reaction_rules.csv 不改
    assert len(load_functional_groups()) == 39  # functional_groups.csv 不改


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
    assert len(rule["should_react"]) >= 2 and len(rule["should_not_react"]) >= 2
    for pair in rule["should_react"]:
        a, b = pair.split("+")
        assert _reacts(rxn, a, b), f"應反應：{pair}"
    for pair in rule["should_not_react"]:
        a, b = pair.split("+")
        assert not _reacts(rxn, a, b), f"不應反應：{pair}"


def test_extra_rule_groups_are_known() -> None:
    known = {g["id"] for g in load_functional_groups()} | {m["treat_as_group"] for m in rmo.load_motifs() if m["treat_as_group"]}
    for r in cl.load_extra_reaction_rules():
        assert r["group_a"] in known and r["group_b"] in known


def test_temperature_and_catalyst_tables() -> None:
    t = cc.load_reaction_temperature()
    ec = t["epoxy+carboxylic"]
    assert (ec["catalyst_role"], ec["catalyst_class"]) == ("加速", "三級胺、咪唑、膦或季銨鹽")
    assert (ec["onset_uncatalyzed_c"], ec["uncat_basis"], ec["uncat_rate_k_min"], ec["uncat_ea_kj_mol"]) == (167.0, "DSC", 10.0, 51.7)
    assert (ec["onset_catalyzed_c"], ec["cat_basis"], ec["cat_rate_k_min"], ec["cat_ea_kj_mol"]) == (110.0, "DSC", 10.0, 40.6)
    assert ec["cat_ref_mol_pct"] is None and ec["cat_order"] is None and ec["review_status"] == "pending"
    assert "10.1021/acs.macromol.9b02700" in ec["source"] and "6,534,178" in ec["source"] and "10.1007/s10973-011-2074-8" in ec["source"]
    thermal, photo = t["acrylic.acid+initiator.thermal"], t["acrylic.acid+initiator.photo"]
    assert (thermal["catalyst_role"], thermal["catalyst_class"]) == ("必需", "熱自由基起始劑")
    assert (photo["catalyst_role"], photo["catalyst_class"]) == ("必需", "光自由基起始劑（需照光）")
    assert thermal["onset_uncatalyzed_c"] is None and photo["onset_catalyzed_c"] is None
    classes = cc.load_catalyst_classes()
    assert classes["季銨鹽或季鏻鹽"]["pattern"] == "[$([N+;X4;H0]),$([P+;X4])]([#6])([#6])([#6])[#6]"
    assert classes["三級胺、咪唑、膦或季銨鹽"]["detect"] == "union" and classes["三級胺、咪唑、膦或季銨鹽"]["pattern"] == "三級胺、咪唑或膦|季銨鹽或季鏻鹽"
    assert classes["三級胺、咪唑或膦"]["pattern"] == "三級胺|咪唑|膦"  # 其他類別不改（環氧＋酚不受影響）


# ---------- 二、第四節各案例 ----------


def test_case_1_acrylic_acid_with_aibn() -> None:
    r = _run([_c("aa", "C=CC(=O)O", 99), _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert _rule_ids(r) == ["acrylic.acid+initiator.thermal"]
    assert any("只會變成長鏈" in n for n in _notes(r))
    assert "acrylic.acid" not in _motif_ids(r) and "acid.carboxylic" not in _motif_ids(r)  # 已支援的 motif 不再是「尚未支援」
    # 羧酸缺環氧：另列
    assert "羧酸（缺少搭配：環氧）" in r["reactionJudgement"]["text"]
    # 單一規則：配對名稱用 motif 的中文名，第 1 層回報「尚未支援」（鏈增長聚合）
    assert r["pairs"][0]["groupAName"] == "丙烯酸或甲基丙烯酸"
    assert r["pairs"][0]["kind"] == "catalyst"
    assert "acrylic.acid" in r["pendingReview"]["groups"]


def test_case_1_methacrylic_acid_and_acrylic_acid_alone() -> None:
    r = _run([_c("m", "CC(=C)C(=O)O", 99), _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert _rule_ids(r) == ["acrylic.acid+initiator.thermal"]
    alone = _run([_c("aa", "C=CC(=O)O", 100)])
    assert _rule_ids(alone) == []
    text = alone["reactionJudgement"]["text"]
    assert "缺少搭配成分：羧酸需要環氧" in text and "缺少搭配成分：丙烯酸或甲基丙烯酸需要自由基起始劑（熱或光）" in text  # 同一成分兩者都有時都列
    assert text.endswith("；" + rmo.SELF_POLYMERIZE_JUDGEMENT)  # 150 °C、沒有起始劑：丙烯酸也算


@pytest.mark.parametrize("initiator,group", [(TPO, "光起始劑（醯基膦氧）"), (OXE01, "光起始劑（肟酯）"), (IRG651, "光起始劑（苯偶醯縮酮）"), (IRG907, "光起始劑（α-胺基酮）")])
def test_cases_2_3_4_photoinitiators(initiator: str, group: str) -> None:
    r = _run([_c("h", HDDA, 99), _c("i", initiator, 1, "Catalyst/Initiator")])
    assert _rule_ids(r) == ["acrylate+initiator.photo"]
    assert r["reactionJudgement"]["text"] == "照光後會反應"
    assert "會形成交聯網路。" in _notes(r)
    assert r["pairs"][0]["groupBName"] == group  # 不顯示成 α-羥基烷基苯酮
    assert _motif_ids(r) == set()
    assert not any("還沒支援這種起始劑" in x for x in [r["reactionJudgement"]["text"], *_notes(r)])
    assert all(c["id"] != "i" or any(g["groupId"] == "initiator.photo" for g in c["groups"]) for c in r["components"])
    assert "i" in r["markedAtoms"] and len(r["markedAtoms"]["i"]) == 1


def test_case_3_oxime_ester_heat_note_only_for_oxime() -> None:
    r = _run([_c("h", HDDA, 99), _c("i", OXE01, 1, "Catalyst/Initiator")])
    assert rmo.OXIME_HEAT_NOTE in _notes(r)
    assert rmo.OXIME_HEAT_NOTE == "肟酯加熱也會產生自由基，文獻的起始溫度約 70–198 °C（依結構與單體而異），烘烤時可能提前反應。"
    for other in (TPO, IRG651, IRG907):
        assert rmo.OXIME_HEAT_NOTE not in _notes(_run([_c("h", HDDA, 99), _c("i", other, 1, "Catalyst/Initiator")]))


def test_case_5_benzophenone_stays_unsupported() -> None:
    r = _run([_c("h", HDDA, 99), _c("i", BENZOPHENONE, 1, "Catalyst/Initiator")])
    assert _rule_ids(r) == []
    assert "配方有光起始劑（二苯甲酮），但程式還沒支援這種起始劑" in r["reactionJudgement"]["text"]
    assert _motif_ids(r) == {"pi.benzophenone"}
    assert any("需要搭配胺類等供氫體，程式還沒支援" in n for n in _notes(r))
    assert not any("自行聚合（沒有計算反應程度）" in r["reactionJudgement"]["text"] for _ in [0])  # 有（不支援的）起始劑，不算「沒有任何起始劑」


def test_case_6_self_polymerization_threshold() -> None:
    hot = _run([_c("h", HDDA, 100)], 150.0)
    assert hot["reactionJudgement"]["text"] == "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）；硬化溫度已達 140 °C，可能自行聚合（沒有計算反應程度）"
    cool = _run([_c("h", HDDA, 100)], 130.0)
    assert cool["reactionJudgement"]["text"] == "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）"
    assert "自行聚合（沒有計算反應程度）" not in _run([_c("h", HDDA, 100)], None)["reactionJudgement"]["text"]
    assert "可能自行聚合" in _run([_c("h", HDDA, 100)], 140.0)["reactionJudgement"]["text"]  # ≥ 140
    assert "可能自行聚合" not in _run([_c("h", HDDA, 100)], 139.9)["reactionJudgement"]["text"]
    # 現有說明維持
    assert any("高溫下可能不加起始劑就自行聚合" in n for n in _notes(cool))
    # 有起始劑就沒有這句；苯乙烯、丙烯醯胺不在範圍
    assert "自行聚合（沒有計算反應程度）" not in _run([_c("h", HDDA, 99), _c("i", AIBN, 1, "Catalyst/Initiator")])["reactionJudgement"]["text"]
    assert "自行聚合（沒有計算反應程度）" not in _run([_c("s", "C=Cc1ccccc1", 100)], 150.0)["reactionJudgement"]["text"]
    # 甲基丙烯酸酯
    assert "可能自行聚合" in _run([_c("m", "CC(=C)C(=O)OC", 100)], 150.0)["reactionJudgement"]["text"]


def test_case_7_ring_double_bond_not_counted() -> None:
    r = _run([_c("d", DCPA_ENE, 99), _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert _rule_ids(r) == ["acrylate+initiator.thermal"]
    assert r["reactionJudgement"]["text"] == "會反應；另有未計入的反應基團：環內雙鍵（d）"  # 原判定（任務 P8-50：起始溫度由起始劑算，不再是「未檢查硬化溫度」）
    assert _motif_ids(r) == {"double.ring"}  # 環內雙鍵仍列「未計入」
    assert any("後烤時可能進一步交聯" in n for n in _notes(r))
    assert any("只會變成長鏈" in n for n in _notes(r))  # 環內雙鍵不計入交聯
    assert r["verdict"] == "catalyst"


@pytest.mark.parametrize("sec,onset,t95", [(180, 168.18, 347.3), (600, 133.44, 280.7)])
def test_case_8_epoxy_adipic(sec: int, onset: float, t95: float) -> None:
    r = _run([_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)], 150.0, sec)
    assert _rule_ids(r) == ["epoxy+carboxylic"]
    p = r["pairs"][0]
    assert (p["a"]["f"], p["b"]["f"]) == (2.0, 2.0) and p["kind"] == "chain"
    e = p["judgement"]["onsetEstimate"]
    assert e["kind"] == "uncatalyzed" and e["onsetC"] == pytest.approx(onset, abs=0.1) and e["pmC"] == 40.0
    assert e["t95C"] == pytest.approx(t95, abs=0.1)
    assert e["concShiftC"] is None and e["orthoFactor"] is None  # P8-47 的濃度修正與鄰位修正只限環氧＋酚
    assert (p["groupAName"], p["groupBName"]) == ("環氧基", "羧酸")
    assert _motif_ids(r) == set()
    assert "acid.carboxylic" in r["pendingReview"]["groups"]


@pytest.mark.parametrize("cat,name", [(IMIDAZOLE, "2-甲基咪唑"), (CHOLINE, "氯化膽鹼")])
@pytest.mark.parametrize("sec,onset", [(180, 110.06), (600, 76.98)])
def test_case_9_catalyzed(cat: str, name: str, sec: int, onset: float) -> None:
    r = _run([_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30), _c("c", cat, 1, "Catalyst/Initiator")], 150.0, sec)
    j = r["pairs"][0]["judgement"]
    assert j["catalystAdded"] is True and [h["id"] for h in j["catalystHits"]] == ["c"]
    e = j["onsetEstimate"]
    assert e["kind"] == "catalyzed" and e["onsetC"] == pytest.approx(onset, abs=0.1) and e["pmC"] == 40.0
    assert e["ratio"] is None and e["correctedC"] is None  # 不做用量修正


def test_case_9_other_quaternary_and_phosphine_are_catalysts() -> None:
    for smi in ("CCCC[P+](CCCC)(CCCC)CCCC.[Br-]", "c1ccc(P(c2ccccc2)c2ccccc2)cc1", "CN(C)Cc1ccccc1"):
        r = _run([_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30), _c("c", smi, 1, "Catalyst/Initiator")])
        assert r["pairs"][0]["judgement"]["catalystAdded"] is True, smi


def test_user_dsc_keeps_ten_degrees() -> None:
    r = analyze_crosslink([_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)], cure_temp_c=150.0, cure_time_min=3.0, user_dsc={"onsetC": 150.0, "rateKMin": 10.0})
    e = r["pairs"][0]["judgement"]["onsetEstimate"]
    assert e["userDsc"] is True and e["pmC"] == 10.0


def test_case_10_epoxy_already_paired_keeps_old_behaviour() -> None:
    comps = [{"id": "p", "name": "p", "category": "Resin", "canonicalSmiles": PN, "polymer": {"mwInput": 2000.0, "pdiInput": 2.0}, "massRel": 50}, _c("e", DGEBA, 45, "Resin"), _c("a", ADIPIC, 5)]
    r = _run(comps)
    assert _rule_ids(r) == ["epoxy+phenol"]
    assert _motif_ids(r) == {"acid.carboxylic"}  # 羧酸維持「尚未支援」的 motif
    assert r["reactionJudgement"]["text"].endswith("另有未計入的反應基團：羧酸（a）")
    assert all(not any(g["groupId"] == "acid.carboxylic" for g in c["groups"]) for c in r["components"])
    # 沒有額外規則檔（舊規則表）算出的配對，與現在逐位相同
    old = analyze_crosslink(comps, cure_temp_c=150.0, cure_time_min=3.0, reaction_rules=cl.load_reaction_rules())
    assert r["pairs"] == old["pairs"] and r["markedAtoms"] == old["markedAtoms"]


def test_case_11_salicylic_acid_only_epoxy_phenol() -> None:
    r = _run([_c("s", "OC(=O)c1ccccc1O", 30), _c("e", DGEBA, 70, "Resin")])
    assert _rule_ids(r) == ["epoxy+phenol"]
    assert _motif_ids(r) == {"acid.carboxylic"}


def test_case_12_polyamic_acid_unit_same_as_before() -> None:
    comp = {"id": "paa", "name": "paa", "category": "Polymer", "canonicalSmiles": PAA_UNIT, "polymer": {"mwInput": 20000.0, "pdiInput": 2.0}, "massRel": 100}
    r = _run([comp])
    assert _rule_ids(r) == ["polyamic.imidization"] and r["reactionJudgement"]["text"] == "會反應"
    assert _motif_ids(r) == set()
    assert all(not any(g["groupId"] == "acid.carboxylic" for g in c["groups"]) for c in r["components"])


def test_case_13_tricarboxylic_gel_point_is_computable() -> None:
    comps = [_c("e", DGEBA, 100, "Resin"), _c("a", TRIACID, 34.49)]  # 環氧基與羧基等當量
    r = _run(comps)
    assert _rule_ids(r) == ["epoxy+carboxylic"] and r["pairs"][0]["kind"] == "network"
    total = sum(c["massRel"] for c in comps)
    wt = {c["id"]: c["massRel"] / total * 100 for c in comps}
    prep = l1.prepare_layer1(r, [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]]} for c in comps], "wt", wt)
    assert prep["ok"] is True and prep["ruleId"] == "epoxy+carboxylic" and (prep["setup"]["nameA"], prep["setup"]["nameB"]) == ("環氧基", "羧酸")
    out = l1.compute_layer1(prep["setup"], 1.0)
    assert out is not None and out["gelled"] is True and out["gelConversion"] == pytest.approx(0.7071, abs=0.005)  # 1/√((2−1)(3−1))


# ---------- 三、與原規則並存、舊路徑不變 ----------


def test_golden_path_is_unchanged() -> None:
    comps = [_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)]
    r = analyze_crosslink(comps, cure_temp_c=150.0, temperature_table={})
    assert r["pairs"] == [] and "reactiveMotifs" not in r and "unpaired" not in r.get("reactionJudgement", {})
    hdda = analyze_crosslink([_c("h", HDDA, 99), _c("i", TPO, 1, "Catalyst/Initiator")], temperature_table={})
    assert [p["ruleId"] for p in hdda["pairs"]] == [] and [c["groups"] for c in hdda["components"] if c["id"] == "i"] == [[]]
    # 自訂規則表（reaction_rules 有給）不載入 extra
    custom = analyze_crosslink(comps, cure_temp_c=150.0, reaction_rules=cl.load_reaction_rules())
    assert custom["pairs"] == [] and _motif_ids(custom) == {"acid.carboxylic"}  # 規則表沒有用到羧酸，維持「尚未支援」


def test_epoxy_phenol_pairs_are_identical_with_and_without_extra_rules() -> None:
    comps = [{"id": "p", "name": "p", "category": "Resin", "canonicalSmiles": PN, "polymer": {"mwInput": 2000.0, "pdiInput": 2.0}, "massRel": 50}, _c("e", DGEBA, 50, "Resin")]
    new = _run(comps)
    old = analyze_crosslink(comps, cure_temp_c=150.0, cure_time_min=3.0, reaction_rules=cl.load_reaction_rules())
    assert new["pairs"] == old["pairs"] and new["markedAtoms"] == old["markedAtoms"]
    assert new["reactionJudgement"]["text"] == old["reactionJudgement"]["text"]


def test_component_kind_and_site_roles_ignore_the_extra_rules() -> None:
    from moleform_core import component_kind, site_roles

    ids = {g["id"] for g in component_kind._reactive_groups()}
    assert "ether.epoxide" in ids and "acid.carboxylic" not in ids and "acrylic.acid" not in ids
    assert "acid.carboxylic" not in site_roles.derive_roles()
    assert "epoxy+carboxylic" not in site_roles.derive_roles()["ether.epoxide"]["rules"]


def test_layer1_reports_acrylic_acid_as_unsupported() -> None:
    comps = [_c("aa", "C=CC(=O)O", 99), _c("i", AIBN, 1, "Catalyst/Initiator")]
    r = _run(comps)
    wt = {"aa": 99.0, "i": 1.0}
    prep = l1.prepare_layer1(r, [{"id": c["id"], "name": c["name"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]]} for c in comps], "wt", wt)
    assert prep["ok"] is False and "acrylic.acid+initiator.thermal" in prep["reason"]


def test_cure_prediction_reads_the_new_rule() -> None:
    comps = [_c("e", DGEBA, 70, "Resin"), _c("a", ADIPIC, 30)]
    r = _run(comps)
    wt = {"e": 70.0, "a": 30.0}
    solid = {"unit": "wt", "components": [{"id": c["id"], "name": c["name"], "category": c["category"], "canonicalSmiles": c["canonicalSmiles"], "amount": wt[c["id"]]} for c in comps]}
    out = cp.compute_cure_prediction(r, solid, wt, {"e": None, "a": None}, 150.0)
    assert out["supported"] is True and out["ruleId"] == "epoxy+carboxylic"
    rows = out["temperatureRanges"]["rows"]
    assert [x["ruleId"] for x in rows] == ["epoxy+carboxylic"]
    shr = out["shrinkage"]["reactions"][0]
    assert shr["ruleId"] == "epoxy+carboxylic" and shr["kind"] == "interpreted" and shr["borrowedFrom"] == "epoxy+pag.cationic" and shr["deltaV"] == 11.0
    assert out["kinetics"]["ruleId"] == "epoxy+carboxylic"


# ---------- 四、聚合物（共聚物單元、端基） ----------


def test_copolymer_acrylic_acid_unit_is_merged_into_groups() -> None:
    unit_a = "*CC(*)C(=O)O"  # 聚丙烯酸單元（羧酸，沒有 C=C）
    unit_b = "*CC(*)c1ccccc1"
    comp = {"id": "co", "name": "co", "category": "Polymer", "canonicalSmiles": unit_a, "massRel": 50,
            "polymer": {"smiles": unit_a, "units": [{"smiles": unit_b, "fraction": 50}, {"smiles": unit_a, "fraction": 50}], "fractionBasis": "mol", "mwInput": 20000.0}}
    r = _run([comp, _c("e", DGEBA, 50, "Resin")])
    assert _rule_ids(r) == ["epoxy+carboxylic"]
    a = next(c for c in r["components"] if c["id"] == "co")
    assert a["problem"] is None and a["unitGroupCounts"]["acid.carboxylic"] == pytest.approx(0.5)
    assert [len([g for g in u["groups"] if g["groupId"] == "acid.carboxylic"]) for u in a["units"]] == [0, 1]
    assert any(g["groupId"] == "acid.carboxylic" and g["sites"] == [] for g in a["groups"])  # 第一種單元沒有，以空位點列出
    assert r["pairs"][0]["b"]["f"] == pytest.approx(0.5 * a["dp"])
    assert _motif_ids(r) == set() and "co" in r["markedUnitAtoms"]


def test_homopolymer_unit_counts_use_the_unit() -> None:
    comp = {"id": "pa", "name": "pa", "category": "Polymer", "canonicalSmiles": "*CC(*)C(=O)O", "massRel": 50, "polymer": {"mwInput": 20000.0, "pdiInput": 2.0}}
    r = _run([comp, _c("e", DGEBA, 50, "Resin")])
    a = next(c for c in r["components"] if c["id"] == "pa")
    assert _rule_ids(r) == ["epoxy+carboxylic"] and a["unitGroupCounts"]["acid.carboxylic"] == 1
    assert r["pairs"][0]["b"]["f"] == pytest.approx(a["dp"])  # 每單元 1 個羧酸 × 聚合度


def test_end_group_motif_is_counted_as_end_group() -> None:
    comp = {"id": "pe", "name": "pe", "category": "Polymer", "canonicalSmiles": "*CC(*)c1ccccc1", "massRel": 50,
            "polymer": {"mwInput": 20000.0, "pdiInput": 2.0, "endGroups": {"end1": {"smiles": "*CC(=O)O"}, "end2": {"smiles": "*[H]"}}}}
    r = _run([comp, _c("e", DGEBA, 50, "Resin")])
    a = next(c for c in r["components"] if c["id"] == "pe")
    assert a["problem"] is None, a["problem"]
    assert _rule_ids(r) == ["epoxy+carboxylic"] and a["endGroupCounts"]["acid.carboxylic"] == 1
    assert a["ends"][0]["groups"] == [{"groupId": "acid.carboxylic", "sites": [[3]]}] or any(g["groupId"] == "acid.carboxylic" for g in a["ends"][0]["groups"])
    assert r["pairs"][0]["b"]["perChain"] == 1 and r["pairs"][0]["b"]["f"] == pytest.approx(1.0)


def test_polymer_with_acrylate_never_says_chain_only() -> None:
    poly = {"id": "pa", "name": "pa", "category": "Polymer", "canonicalSmiles": "*CC(*)C(=O)OCCOC(=O)C=C", "massRel": 50, "polymer": {"mwInput": 20000.0, "pdiInput": 2.0}}
    r = _run([poly, _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert "acrylate+initiator.thermal" in _rule_ids(r)
    assert not any("只會變成長鏈" in n for n in _notes(r)) and "會形成交聯網路。" in _notes(r)


def test_chain_only_and_network_sentences() -> None:
    two = _run([_c("a", "C=CC(=O)OC", 50), _c("b", "CC(=C)C(=O)OC", 49), _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert rmo.CHAIN_ONLY_NOTE in _notes(two) and rmo.NETWORK_NOTE not in _notes(two)  # 每個成分都只有 1 個
    both = _run([_c("a", "C=CC(=O)OC", 50), _c("b", "C=CC(=O)OCCOC(=O)C=C", 49), _c("i", AIBN, 1, "Catalyst/Initiator")])
    assert rmo.NETWORK_NOTE in _notes(both) and rmo.CHAIN_ONLY_NOTE not in _notes(both)  # 有成分 ≥ 2 個
    mixed = _run([_c("a", "C=CC(=O)OCCOC(=O)C(C)=C", 99), _c("i", AIBN, 1, "Catalyst/Initiator")])  # 丙烯酸酯 ＋ 甲基丙烯酸酯合計 2
    assert rmo.NETWORK_NOTE in _notes(mixed)
    assert rmo.CHAIN_ONLY_NOTE == "只會變成長鏈，不會交聯；需要兩個以上雙鍵的成分。" and rmo.NETWORK_NOTE == "會形成交聯網路。"


def test_data_files_are_packaged_by_name() -> None:
    """scripts/assemble-engine.mjs 掃描引擎原始碼裡的 "xxx.csv" 字串決定打包哪些資料表；新檔必須以字串常數出現。"""
    here = os.path.dirname(__file__)
    text = open(os.path.join(here, "..", "moleform_core", "crosslink.py"), encoding="utf-8").read()
    assert '"reaction_rules_extra.csv"' in text
