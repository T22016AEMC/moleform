"""任務 P8-46：不再誤報「不會反應」。
檢查：28 類反應基團（motif）的辨識與 `reactive_motif_cases.csv` 逐列相符；沒有配對時的判定文字（缺搭配成分／尚未支援的反應基團／真的沒有反應基團）；
有配對時接在原判定後的「另有未計入的反應基團」；馬來醯亞胺不加起始劑也要判定；「不會反應」只出現在第 3 種；temperature_table={}（黃金比對路徑）沒有新欄位。
只檢查程式有沒有照任務卡做（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import csv
import os

import pytest

from moleform_core import reactive_motifs as rmo
from moleform_core.crosslink import analyze_crosslink, find_group_sites, load_functional_groups, parse_structure

HERE = os.path.dirname(__file__)
CASES_PATH = os.path.join(HERE, "data", "reactive_motif_cases.csv")

DCPA_ENE = "C=CC(=O)OC1CC2CC1C1C=CCC21"  # 環戊烯型
DCPA_SAT = "C=CC(=O)OC1CC2CC1C1CCCC21"  # 飽和型
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
TPO = "Cc1cc(C)c(C(=O)P(=O)(c2ccccc2)c2ccccc2)c(C)c1"
BADGE = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
IMIDAZOLE = "Cc1ncc[nH]1"
BMI = "O=C1C=CC(=O)N1c1ccc(Cc2ccc(N3C(=O)C=CC3=O)cc2)cc1"
TRIAZINE_PAG = "ClC(Cl)(Cl)c1nc(C(Cl)(Cl)Cl)nc(C(Cl)(Cl)Cl)n1"
NO_REACTION = rmo.NO_REACTIVE_GROUP_TEXT


def _c(cid: str, name: str, smiles: str, category: str = "Monomer", **extra: object) -> dict:
    return {"id": cid, "name": name, "category": category, "canonicalSmiles": smiles, **extra}


def _read_cases() -> list[dict[str, str]]:
    with open(CASES_PATH, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


CASES = _read_cases()


def _parse_expected(s: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for part in [p for p in s.split("|") if p]:
        k, n = part.rsplit(":", 1)
        out[k] = int(n)
    return out


# ---------- 一、辨識 ----------


def test_table_is_the_28_rows_of_the_card() -> None:
    rows = rmo.load_motifs()
    assert len(rows) == 29  # 任務 P8-48：新增 acrylic.acid（原 28 列）
    assert {r["role"] for r in rows} == {"reactant", "photoinitiator", "pag"}
    assert [r["id"] for r in rows if r["applies_to"] == "small"] == [r["id"] for r in rows if r["role"] != "reactant"]
    # 每個 SMARTS 都能解析、reactive_atom_maps 都在 SMARTS 裡
    for r in rows:
        find = rmo.find_motif_sites(parse_structure("CC"), [], [r])  # 不會拋錯＝SMARTS 與映射正確
        assert find == []


def test_case_file_size() -> None:
    kinds = [r["kind"] for r in CASES]
    assert kinds.count("reactive") == 80
    assert kinds.count("inert") == len(CASES) - 80 == 29


@pytest.mark.parametrize("row", CASES, ids=[f"{i:03d}-{r['name']}" for i, r in enumerate(CASES)])
def test_motif_cases(row: dict[str, str]) -> None:
    mol = parse_structure(row["smiles"])
    assert mol is not None
    groups = find_group_sites(mol, load_functional_groups(), "*" in row["smiles"])
    got = {h["motifId"]: len(h["sites"]) for h in rmo.find_motif_sites(mol, groups)}
    # inert 列的 expected_motifs 多半是空白；少數列（例如碳酸乙烯酯）寫的是「會命中、但是溶劑所以 Liquid 區不檢查」，一律以檔案的 expected_motifs 為準
    assert got == _parse_expected(row["expected_motifs"])


def test_five_groups_do_not_block_motifs() -> None:
    # 端烯、醯胺 N–H、醇羥基、酚環空位、水不算已認出：只被端烯認出的乙烯基矽烷，C=C 仍是「雙鍵」motif
    assert rmo.NOT_RECOGNIZED == {"alkene.terminal", "amide.nh", "hydroxyl.alcohol", "aromatic.ch.phenol.ortho_para", "water"}
    mol = parse_structure("C=C[Si](C)(C)C")
    groups = find_group_sites(mol, load_functional_groups(), False)
    assert any(g["groupId"] == "alkene.terminal" for g in groups)
    assert [h["motifId"] for h in rmo.find_motif_sites(mol, groups)] == ["double.chain"]


def test_recognized_atoms_are_not_counted_twice() -> None:
    # 丙烯酸酯的 C=C 已被官能基認出，不再算「雙鍵」；環戊烯環上的 C=C 才是環內雙鍵
    r = analyze_crosslink([_c("a", "DCPA", DCPA_ENE)])
    hits = r["reactiveMotifs"][0]["motifs"]
    assert [(h["motifId"], len(h["sites"])) for h in hits] == [("double.ring", 1)]


def test_small_only_motifs_skip_polymers() -> None:
    mol = parse_structure("*CC(*)c1ccccc1C(=O)c1ccccc1")  # 二苯甲酮側基（光起始劑 motif 只用在小分子）
    groups = find_group_sites(mol, load_functional_groups(), True)
    assert rmo.find_motif_sites(mol, groups) == []


# ---------- 二、判定文字 ----------


def _text(components: list[dict], **kw: object) -> tuple[str, dict]:
    r = analyze_crosslink(components, **kw)
    return r["reactionJudgement"]["text"], r


def test_cyclopentene_dcpa_alone() -> None:
    text, r = _text([_c("a", "環戊烯型 DCPA", DCPA_ENE)])
    assert "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）" in text
    assert "有尚未支援的反應基團：環內雙鍵" in text
    assert r["verdict"] == "none" and r["pairs"] == []
    assert "不會反應" not in text
    notes = r["reactionJudgement"]["unpaired"]["notes"]
    assert any("沒有計入凝膠與網路" in n for n in notes)
    assert rmo.SELF_POLYMERIZE_NOTE in notes
    assert any("可能進一步交聯" in n for n in notes)


def test_saturated_dcpa_alone() -> None:
    text, r = _text([_c("a", "飽和型 DCPA", DCPA_SAT)])
    assert "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）" in text
    assert "有尚未支援" not in text
    assert any("單獨聚合會變成長鏈" in n for n in r["reactionJudgement"]["unpaired"]["notes"])


def test_cyclopentene_dcpa_with_aibn_keeps_pair_judgement_and_appends() -> None:
    plain = analyze_crosslink([_c("a", "DCPA", DCPA_SAT), _c("b", "AIBN", AIBN, "Catalyst/Initiator")])["reactionJudgement"]["text"]
    text, r = _text([_c("a", "DCPA", DCPA_ENE), _c("b", "AIBN", AIBN, "Catalyst/Initiator")])
    assert text.startswith(plain)
    assert text.endswith("；另有未計入的反應基團：環內雙鍵（DCPA）")
    assert len(r["pairs"]) == 1
    # 飽和型加 AIBN：沒有多餘的尾巴
    assert "另有未計入" not in plain


def test_acrylic_acid() -> None:
    # 任務 P8-48：丙烯酸、羧酸改為已支援的官能基（缺搭配成分），不再是「尚未支援」的 motif
    text, r = _text([_c("a", "丙烯酸", "C=CC(=O)O")])
    assert r["reactiveMotifs"] == []
    assert "缺少搭配成分：丙烯酸或甲基丙烯酸需要自由基起始劑（熱或光）" in text and "缺少搭配成分：羧酸需要環氧" in text
    assert "有尚未支援" not in text


def test_badge_alone_and_with_imidazole() -> None:
    text, r = _text([_c("a", "BADGE", BADGE)])
    assert "缺少搭配成分：環氧基需要酚、胺、酸酐等硬化劑，或光酸產生劑" in text
    assert "不會反應" not in text
    text2, r2 = _text([_c("a", "BADGE", BADGE), _c("b", "2-甲基咪唑", IMIDAZOLE, "Catalyst/Initiator")])
    assert "環氧可能在2-甲基咪唑作用下自行聚合，程式目前沒有計算。" in text2
    assert "缺少搭配成分" not in text2
    assert r2["pairs"] == []


@pytest.mark.parametrize("smiles", ["*CC(C)(C(=O)OC)*", "*CC(*)c1ccccc1"], ids=["PMMA", "polystyrene"])
def test_inert_polymers_say_no_reaction(smiles: str) -> None:
    polymer = {"mw": 50000.0}
    text, r = _text([_c("a", "聚合物", smiles, "Polymer", polymer=polymer)])
    assert text == NO_REACTION
    assert r["reactionJudgement"]["unpaired"]["kind"] == "none"


def test_polystyrene_has_no_motif_but_styrene_monomer_is_a_group() -> None:
    # 聚苯乙烯重複單元沒有雙鍵；苯乙烯單體是已認出的官能基（缺起始劑），不是「不會反應」
    text, _ = _text([_c("a", "苯乙烯", "C=Cc1ccccc1")])
    assert "缺少搭配成分：苯乙烯基需要自由基起始劑（熱或光）" in text


def test_tpo_replaces_missing_initiator_text() -> None:
    # 任務 P8-48：TPO 等四類光起始劑已支援（併入官能基、接到丙烯酸酯的光起始規則）；仍不支援的二苯甲酮保留原本的寫法
    text, r = _text([_c("a", "飽和型 DCPA", DCPA_SAT), _c("b", "TPO", TPO, "Catalyst/Initiator")])
    assert text == "照光後會反應" and "還沒支援這種起始劑" not in text
    assert r["reactiveMotifs"] == []
    text, r = _text([_c("a", "飽和型 DCPA", DCPA_SAT), _c("b", "二苯甲酮", "O=C(c1ccccc1)c1ccccc1", "Catalyst/Initiator")])
    assert "配方有光起始劑（二苯甲酮），但程式還沒支援這種起始劑" in text
    assert "缺少搭配成分" not in text
    assert any("認得是光起始劑（二苯甲酮），但還沒接到反應規則" in n for n in r["reactionJudgement"]["unpaired"]["notes"])
    assert rmo.SELF_POLYMERIZE_NOTE not in r["reactionJudgement"]["unpaired"]["notes"]


def test_pag_motif_replaces_missing_acid_text() -> None:
    text, _ = _text([_c("a", "BADGE", BADGE), _c("b", "三嗪光酸", TRIAZINE_PAG, "Catalyst/Initiator")])
    # 任務 P8-49：三氯甲基三嗪與 N–O 磺酸酯併入 pag.onium，環氧＋光酸有配對，不再是「還沒支援這種光酸」
    assert text == "照光後會反應" and "還沒支援這種光酸" not in text


def test_weak_groups_only_is_no_reaction_with_note() -> None:
    text, r = _text([_c("a", "己醇", "CCCCCCO")])
    assert text == NO_REACTION
    assert any("有醇羥基，加入異氰酸酯、三聚氰胺類或甘脲交聯劑才會反應" in n for n in r["reactionJudgement"]["unpaired"]["notes"])


def test_group_with_partner_is_not_listed() -> None:
    # 環氧＋胺有配對：沒有「缺少搭配」，也沒有尾巴
    text, r = _text([_c("a", "BADGE", BADGE), _c("b", "苯胺類", "Nc1ccc(Cc2ccc(N)cc2)cc1")])
    assert len(r["pairs"]) > 0
    assert "缺少搭配" not in text and "另有未計入" not in text


def test_paired_alkene_is_not_listed_as_unsupported() -> None:
    # 端烯參與矽氫化配對後，不再以「雙鍵」列為尚未支援
    r = analyze_crosslink([_c("a", "二乙烯基矽氧烷", "C=C[Si](C)(C)O[Si](C)(C)C=C"), _c("b", "矽氫", "C[SiH](C)O[SiH](C)C", "Monomer"), _c("c", "鉑", "[Pt]", "Catalyst/Initiator")])
    assert len(r["pairs"]) > 0
    assert "尚未支援" not in r["reactionJudgement"]["text"].replace("另有未計入的反應基團：", "") or "雙鍵" not in r["reactionJudgement"]["text"]


def test_liquid_components_are_not_checked_for_motifs() -> None:
    # Liquid 區的溶劑不檢查：碳酸乙烯酯會命中環碳酸酯
    solvent = _c("s", "碳酸乙烯酯", "O=C1OCCO1", "Solvent", liquid=True)
    text, r = _text([solvent])
    assert text == NO_REACTION
    assert "reactiveMotifs" in r and r["reactiveMotifs"] == []
    text2, _ = _text([_c("s", "碳酸乙烯酯", "O=C1OCCO1", "Solvent")])
    assert "環碳酸酯" in text2


def test_no_reaction_text_only_for_kind_none() -> None:
    samples = [DCPA_ENE, DCPA_SAT, "C=CC(=O)O", BADGE, "O=C1OCCO1", "CCCCCCO", "CCO", "C#CC", "c1ccccc1"]
    for smi in samples:
        text, r = _text([_c("a", "x", smi)])
        kind = r["reactionJudgement"]["unpaired"]["kind"]
        if "不會反應" in text:
            assert kind == "none", (smi, text)
        else:
            assert kind != "none", (smi, text)


# ---------- 三、馬來醯亞胺不加起始劑 ----------


def test_bmi_alone_has_self_pair_and_judgement() -> None:
    r = analyze_crosslink([_c("a", "BMI", BMI)], cure_temp_c=250.0, cure_time_min=3.0)
    assert len(r["pairs"]) == 1
    p = r["pairs"][0]
    assert p["ruleId"] == "maleimide.homopolymerization" and p["self"] is True and p["b"] is None
    j = p["judgement"]
    assert j["onsetKind"] == "uncatalyzed" and j["catalystAdded"] is False
    assert j["text"].startswith("會反應") and "未加熱自由基起始劑" in j["text"]
    assert r["verdict"] == "network"  # 兩個馬來醯亞胺基，自反應 f ＝ 4
    assert r["reactionJudgement"]["text"] == j["text"]  # 沒有多餘的尾巴


def test_bmi_low_temperature_may_not_react() -> None:
    r = analyze_crosslink([_c("a", "BMI", BMI)], cure_temp_c=120.0, cure_time_min=3.0)
    assert r["pairs"][0]["judgement"]["level"] == "warn"
    assert "可能不反應" in r["reactionJudgement"]["text"]


def test_bmi_with_initiator_unchanged() -> None:
    r = analyze_crosslink([_c("a", "BMI", BMI), _c("b", "AIBN", AIBN, "Catalyst/Initiator")], cure_temp_c=250.0)
    ids = [(p["ruleId"], p["kind"]) for p in r["pairs"]]
    assert ("maleimide.homopolymerization", "catalyst") in ids
    assert all(not p["self"] for p in r["pairs"] if p["ruleId"] == "maleimide.homopolymerization")


def test_bmi_with_amine_keeps_the_single_rule_system() -> None:
    # 馬來醯亞胺＋胺已經有配對與判定；不另加自反應配對，否則凝膠與配比的計算（只支援單一反應規則）會變成「不支援」
    r = analyze_crosslink([_c("a", "BMI", BMI), _c("b", "乙二胺", "NCCN")], cure_temp_c=250.0)
    assert {p["ruleId"] for p in r["pairs"]} == {"maleimide+amine.primary.aliphatic"}


def test_only_the_maleimide_rule_gets_the_no_initiator_pair() -> None:
    from moleform_core import catalyst_check as cc
    from moleform_core.crosslink import load_reaction_rules

    table = cc.load_reaction_temperature()
    rules = load_reaction_rules()
    hit = [r["id"] for r in rules if r["group_b"] in ("initiator.thermal", "initiator.photo", "pag.onium") and table[r["id"]]["catalyst_role"] == "加速"]
    assert hit == ["maleimide.homopolymerization"]


# ---------- 四、黃金比對的路徑 ----------


def test_empty_temperature_table_has_no_new_fields_or_pairs() -> None:
    for comps in ([_c("a", "BMI", BMI)], [_c("a", "DCPA", DCPA_ENE)], [_c("a", "BADGE", BADGE)]):
        r = analyze_crosslink(comps, temperature_table={})
        assert "reactiveMotifs" not in r
        assert "reactionJudgement" not in r
        assert "unpaired" not in str(r.get("reactionJudgement", ""))
    # BMI 單獨：舊做法沒有起始劑就沒有配對
    assert analyze_crosslink([_c("a", "BMI", BMI)], temperature_table={})["pairs"] == []


def test_no_new_keys_in_components() -> None:
    r = analyze_crosslink([_c("a", "DCPA", DCPA_ENE)])
    assert "motifs" not in r["components"][0]


# ---------- 補修：連接點把官能基切開的重複單元（聚醯胺酸的羧酸不再被當成尚未支援） ----------

CUT_CASES = [
    ("聚醯胺酸，醯胺被 * 切開", "*Nc1ccc(cc1)Oc1ccc(cc1)NC(=O)c1cc(C(=O)O)c(cc1C(=O)O)C(*)=O", {}),
    ("聚醯胺酸，另一種切法", "*c1ccc(cc1)Oc1ccc(cc1)NC(=O)c1cc(C(=O)O)c(cc1C(=O)O)C(=O)N*", {}),
    ("聚丙烯酸單元", "*CC(*)C(=O)O", {"acid.carboxylic": 1}),
    ("間位的酸與醯胺（不是醯胺酸）", "*Nc1cc(C(=O)O)cc(c1)NC(=O)c1ccc(cc1)C(*)=O", {"acid.carboxylic": 1}),
]


@pytest.mark.parametrize(("name", "smiles", "expected"), CUT_CASES, ids=[c[0] for c in CUT_CASES])
def test_cut_repeat_unit_chain_fragment(name: str, smiles: str, expected: dict[str, int]) -> None:
    mol = parse_structure(smiles)
    groups = find_group_sites(mol, load_functional_groups(), True)
    assert {h["motifId"]: len(h["sites"]) for h in rmo.find_motif_sites(mol, groups)} == expected


def test_chain_fragment_only_for_exactly_two_attachment_points() -> None:
    assert rmo.chain_recognized_atoms(parse_structure("OC(=O)CC")) == set()  # 沒有 *
    assert rmo.chain_recognized_atoms(parse_structure("*CC(C(=O)O)C(*)CC*")) == set()  # 三個 *
    assert rmo.chain_recognized_atoms(parse_structure("*CC(C(=O)O)C=*")) == set()  # 鍵型不合（雙鍵連接點）


def test_polyamic_acid_formulation_back_to_plain_reaction() -> None:
    paa = "*Nc1ccc(cc1)Oc1ccc(cc1)NC(=O)c1cc(C(=O)O)c(cc1C(=O)O)C(*)=O"
    r = analyze_crosslink([_c("paa", "聚醯胺酸", paa, "Polymer", polymer={"mw": 60000.0})], cure_temp_c=150.0)
    assert r["reactionJudgement"]["text"] == "會反應"
    assert r["reactiveMotifs"] == []


def test_copolymer_units_chain_with_themselves() -> None:
    # 共聚物各單元用自己接自己：聚丙烯酸單元的羧酸有、聚醯胺酸單元的沒有
    # 任務 P8-48：羧酸併入官能基（沒有環氧時缺搭配成分），不再列在 reactiveMotifs；用 find_motif_sites 直接檢查辨識
    paa = "*Nc1ccc(cc1)Oc1ccc(cc1)NC(=O)c1cc(C(=O)O)c(cc1C(=O)O)C(*)=O"
    comp = _c("co", "共聚物", paa, "Polymer", polymer={"smiles": paa, "units": [{"smiles": paa, "fraction": 50}, {"smiles": "*CC(*)C(=O)O", "fraction": 50}], "fractionBasis": "mol", "mwInput": 60000.0})
    r = analyze_crosslink([comp])
    assert r["components"][0]["problem"] is None, r["components"][0]["problem"]
    assert r["reactiveMotifs"] == []
    units = r["components"][0]["units"]
    assert [len([g for g in u["groups"] if g["groupId"] == "acid.carboxylic"]) for u in units] == [0, 1]  # 聚醯胺酸單元沒有羧酸、聚丙烯酸單元有 1 個
    assert r["components"][0]["unitGroupCounts"]["acid.carboxylic"] == 0.5
