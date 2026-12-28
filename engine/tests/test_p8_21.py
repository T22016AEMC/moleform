"""任務 P8-21：依結構判斷催化劑、依硬化溫度判定反應會不會進行、熱膨脹用成分採用的 Tg。
只檢查程式有沒有照卡片的規則算對（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import csv
import io
import os

import pytest
from rdkit import Chem

import moleform_engine as e
from moleform_core import catalyst_check as cc
from moleform_core import cte
from moleform_core.crosslink import analyze_crosslink, load_all_reaction_rules

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "src", "data")

BADGE = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
BPA = "CC(C)(c1ccc(O)cc1)c1ccc(O)cc1"
PA = "O=C1OC(=O)c2ccccc12"
DMBA = "CN(C)Cc1ccccc1"
TPP = "c1ccc(P(c2ccccc2)c2ccccc2)cc1"
DDM = "Nc1ccc(Cc2ccc(N)cc2)cc1"
EDA = "NCCN"
TMPTA = "C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C"
IRG184 = "O=C(c1ccccc1)C1(O)CCCCC1"
AIBN = "CC(C)(C#N)N=NC(C)(C)C#N"
TMDS = "C[SiH](C)O[SiH](C)C"
OCTENE = "C=CCCCCCC"
PT = "[Pt]"
STYRENE_UNIT = "[*:1]CC([*:2])c1ccccc1"


def _csv(name: str) -> list[dict[str, str]]:
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(io.StringIO(f.read())))


def _comp(i: int, smiles: str, category: str = "Resin") -> dict:
    return {"id": f"c{i}", "name": f"成分{i}", "canonicalSmiles": smiles, "category": category, "molarMass": 200.0}


def _judge(rule_id: str, smiles: list[str], temp: float | None, categories: dict[int, str] | None = None) -> dict:
    comps = [_comp(i, s, (categories or {}).get(i, "Resin")) for i, s in enumerate(smiles)]
    pairs = [p for p in analyze_crosslink(comps, cure_temp_c=temp)["pairs"] if p["ruleId"] == rule_id]
    assert pairs, f"{rule_id} 沒有配對"
    return pairs[0]


# ---------------------------------------------------------------- 資料表


def test_temperature_table_matches_rules_exactly() -> None:
    rules = {r["id"] for r in load_all_reaction_rules()}  # 任務 P8-48、P8-49：reaction_rules.csv 55 條 ＋ reaction_rules_extra.csv 5 條
    table = cc.load_reaction_temperature()
    assert set(table) == rules and len(table) == 60
    assert all(r["review_status"] == "pending" for r in table.values())


def test_catalyst_classes_all_defined() -> None:
    classes = cc.load_catalyst_classes()
    assert len(classes) == 19  # 任務 P8-48：新增「季銨鹽或季鏻鹽」「三級胺、咪唑、膦或季銨鹽」
    for row in cc.load_reaction_temperature().values():
        if row["catalyst_role"] != "不需":
            assert row["catalyst_class"] in classes, row["rule_id"]
        else:
            assert row["catalyst_class"] == ""
    for c in classes.values():
        if c["detect"] == "union":
            for sub in c["pattern"].split("|"):
                assert sub in classes, f"{c['class']} 引用了沒有定義的類別 {sub}"
    groups = {r["id"] for r in _csv("functional_groups.csv")}
    for c in classes.values():
        if c["detect"] == "group":
            assert c["pattern"] in groups
        if c["detect"] == "smarts":
            assert Chem.MolFromSmarts(c["pattern"]) is not None, c["class"]
        if c["detect"] == "smarts_or_element":
            for token in c["pattern"].split("|"):
                assert cc._ELEMENT.match(token) or Chem.MolFromSmarts(token) is not None


def test_all_classes_resolve_for_any_molecule() -> None:
    mol = Chem.MolFromSmiles("CCO")
    for name in cc.load_catalyst_classes():
        assert cc.mol_in_class(name, mol, frozenset()) in (True, False)


# (類別, 要命中, 不可命中)
SMARTS_CASES = [
    ("三級胺", ["CN(C)Cc1ccccc1", "CCN(CC)CC"], ["CN(C)C(C)=O", "CN(C)c1ccccc1", "CCNCC"]),
    ("咪唑", ["Cc1ncc[nH]1", "Cn1ccnc1"], ["c1ccncc1", "c1cn[nH]c1"]),
    ("膦", ["c1ccc(P(c2ccccc2)c2ccccc2)cc1"], ["O=P(c1ccccc1)(c1ccccc1)c1ccccc1"]),
    ("強酸（磺酸或磷酸）", ["Cc1ccc(S(=O)(=O)O)cc1"], ["CC(=O)O"]),
    ("酸", ["Cc1ccc(S(=O)(=O)O)cc1", "CC(=O)O"], ["CCOC(C)=O"]),
    ("鹼", ["[Na+].[OH-]"], ["CCO"]),
]


@pytest.mark.parametrize("name,hit,miss", SMARTS_CASES, ids=[c[0] for c in SMARTS_CASES])
def test_class_smarts_on_public_molecules(name: str, hit: list[str], miss: list[str]) -> None:
    for s in hit:
        assert cc.mol_in_class(name, Chem.MolFromSmiles(s), frozenset()), f"{name} 應命中 {s}"
    for s in miss:
        assert not cc.mol_in_class(name, Chem.MolFromSmiles(s), frozenset()), f"{name} 不可命中 {s}"


def test_union_element_and_group_classes() -> None:
    assert cc.mol_in_class("三級胺、咪唑或膦", Chem.MolFromSmiles(TPP), frozenset())
    assert cc.mol_in_class("三級胺或咪唑", Chem.MolFromSmiles("Cn1ccnc1"), frozenset())
    assert not cc.mol_in_class("三級胺或咪唑", Chem.MolFromSmiles(TPP), frozenset())
    assert cc.mol_in_class("鉑", Chem.MolFromSmiles(PT), frozenset())
    assert cc.mol_in_class("錫化合物或三級胺", Chem.MolFromSmiles("CCCC[Sn](CCCC)(OC(=O)CCCCCCCCCCC)OC(=O)CCCCCCCCCCC"), frozenset())
    assert cc.mol_in_class("光自由基起始劑（需照光）", Chem.MolFromSmiles("CC"), frozenset({"initiator.photo"}))
    assert not cc.mol_in_class("光自由基起始劑（需照光）", Chem.MolFromSmiles("CC"), frozenset({"initiator.thermal"}))
    assert cc.mol_in_class("自由基起始劑（光或熱）", Chem.MolFromSmiles("CC"), frozenset({"initiator.thermal"}))
    assert cc.mol_in_class("酸或鹼", Chem.MolFromSmiles("[Na+].[OH-]"), frozenset())


def test_polymer_attachment_atom_does_not_count() -> None:
    """聚合物的連接點 * 不算：連接點旁的碳不會讓三級胺命中。"""
    assert not cc.mol_in_class("三級胺", Chem.MolFromSmiles("[*:1]N(C)C"), frozenset())


# ---------------------------------------------------------------- 判定表（卡片第 7 點）


def test_judge_table_rows() -> None:
    j = cc.judge_reaction
    # 起始溫度有值、T ≥ 起始溫度，不需類
    assert j("不需", "", 25, None, False, 150)["text"] == "會反應"
    # 不需類、T 低於起始溫度
    r = j("不需", "", 150, None, False, 100)
    assert (r["text"], r["level"]) == ("可能不反應：硬化溫度低於約 150 °C", cc.WARN)
    # 已加催化劑用 onset_catalyzed；T 低於它 → 可能不反應
    r = j("加速", "酸", 160, 80, True, 60)
    assert r["text"] == "可能不反應：硬化溫度低於約 80 °C" and r["onsetKind"] == "catalyzed" and r["onsetC"] == 80
    assert j("加速", "酸", 160, 80, True, 80)["text"] == "會反應"
    # 加速類、沒加、T ≥ 無催化起始溫度
    r = j("加速", "三級胺、咪唑或膦", 230, None, False, 250)
    assert (r["text"], r["level"], r["onsetKind"]) == ("會反應（未加三級胺、咪唑或膦，速度較慢）", cc.OK, "uncatalyzed")
    # 加速類、沒加、T 低於
    r = j("加速", "三級胺、咪唑或膦", 230, None, False, 150)
    assert (r["text"], r["level"]) == ("可能不反應：未加三級胺、咪唑或膦，無催化時約需 230 °C 以上", cc.WARN)
    # 加速類、沒加、沒有無催化起始溫度
    r = j("加速", "酸", None, None, False, 150)
    assert (r["text"], r["level"]) == ("請確認：未加酸，沒有無催化時的起始溫度資料", cc.CONFIRM)
    # 必需類沒加
    r = j("必需", "鉑", None, None, False, 150)
    assert (r["text"], r["level"]) == ("可能不反應：缺少鉑", cc.WARN)
    # 必需類、需照光、已加入
    assert j("必需", "光自由基起始劑（需照光）", None, None, True, 150)["text"] == "照光後會反應"
    # 起始溫度是空的，催化劑條件已滿足（或不需）
    assert j("必需", "鉑", None, None, True, 150)["text"] == "會反應（未檢查硬化溫度：缺起始溫度資料）"
    assert j("不需", "", None, None, False, 150)["text"] == "會反應（未檢查硬化溫度：缺起始溫度資料）"
    assert j("加速", "酸", None, None, True, 150)["text"] == "會反應（未檢查硬化溫度：缺起始溫度資料）"
    # X 取整數
    assert j("不需", "", 149.6, None, False, 100)["text"] == "可能不反應：硬化溫度低於約 150 °C"


def test_judge_when_cure_temperature_is_blank() -> None:
    """使用者 2026-12-16：T 留空時，必需類沒加照常判；加速類沒加寫「請確認」；其他寫「未設定硬化溫度，未檢查溫度」。"""
    j = cc.judge_reaction
    assert j("必需", "鉑", None, None, False, None)["text"] == "可能不反應：缺少鉑"
    r = j("加速", "三級胺、咪唑或膦", 230, None, False, None)
    assert (r["text"], r["level"]) == ("請確認：未加三級胺、咪唑或膦；未設定硬化溫度（無催化時約需 230 °C 以上）", cc.CONFIRM)
    assert j("加速", "酸", None, None, False, None)["text"] == "請確認：未加酸；未設定硬化溫度（沒有無催化時的起始溫度資料）"
    assert j("加速", "酸", 160, 80, True, None)["text"] == "會反應（未設定硬化溫度，未檢查溫度）"
    assert j("不需", "", 25, None, False, None)["text"] == "會反應（未設定硬化溫度，未檢查溫度）"
    assert j("不需", "", None, None, False, None)["text"] == "會反應（未設定硬化溫度，未檢查溫度）"
    assert j("必需", "光自由基起始劑（需照光）", None, None, True, None)["text"] == "照光後會反應"


# ---------------------------------------------------------------- 用真實配方走一遍（公開代表結構）


@pytest.mark.parametrize(
    "temp,with_cat,text",
    [
        (100, False, "可能不反應：未加三級胺或咪唑，硬化 60 分鐘約需 173 ± 30 °C 以上才開始反應"),  # 任務 P8-44 B4：± 15 → 30（未加催化劑）
        (250, False, "會反應（未加三級胺或咪唑，速度較慢）"),  # 舊：200 °C；± 30 後 200 落在 143–203 的「請確認」區，改 250 保留原意
        (200, False, "接近起始溫度（約 173 ± 30 °C，60 分鐘），請確認（未加三級胺或咪唑）"),
        (100, True, "接近起始溫度（約 87 ± 20 °C，60 分鐘），請確認"),  # B4：加催化劑 ± 20
        (200, True, "會反應"),
    ],
)
def test_epoxy_anhydride_with_and_without_dmba(temp: float, with_cat: bool, text: str) -> None:
    smiles = [BADGE, PA, *([DMBA] if with_cat else [])]
    p = _judge("epoxy+anhydride", smiles, temp)
    assert p["judgement"]["text"] == text
    assert p["catalyst"]["status"] == ("present" if with_cat else "missing")
    if with_cat:
        assert [h["name"] for h in p["judgement"]["catalystHits"]] == ["成分2"]


def test_epoxy_anhydride_catalyzed_below_catalyzed_onset() -> None:
    p = _judge("epoxy+anhydride", [BADGE, PA, DMBA], 60)
    assert p["judgement"]["text"] == "可能不反應：硬化 60 分鐘約需 87 ± 20 °C 以上才開始反應"


@pytest.mark.parametrize(
    "temp,with_cat,text",
    [
        (100, False, "可能不反應：未加三級胺、咪唑或膦，硬化 60 分鐘約需 178 ± 30 °C 以上才開始反應"),  # 舊：150 °C；± 30 後 150 落在請確認區，改 100 保留原意
        (150, False, "接近起始溫度（約 178 ± 30 °C，60 分鐘），請確認（未加三級胺、咪唑或膦）"),
        (250, False, "會反應（未加三級胺、咪唑或膦，速度較慢）"),
        (150, True, "會反應"),
        (60, True, "接近起始溫度（約 67 ± 20 °C，60 分鐘），請確認"),
    ],
)
def test_epoxy_phenol_with_and_without_phosphine(temp: float, with_cat: bool, text: str) -> None:
    p = _judge("epoxy+phenol", [BADGE, BPA, *([TPP] if with_cat else [])], temp)
    assert p["judgement"]["text"] == text


def test_acrylate_with_photoinitiator_and_thermal_initiator() -> None:
    p = _judge("acrylate+initiator.photo", [TMPTA, IRG184], 150)
    assert p["judgement"]["text"] == "照光後會反應" and p["catalyst"]["status"] == "present"
    p = _judge("acrylate+initiator.thermal", [TMPTA, AIBN], 80)
    assert p["judgement"]["text"] == "會反應"  # 任務 P8-50：由起始劑算起始溫度（60 分鐘約 21 ± 20 °C），不再是「未檢查硬化溫度」


def test_hydrosilylation_with_and_without_platinum() -> None:
    p = _judge("hydrosilylation", [TMDS, OCTENE], 100)
    assert p["judgement"]["text"] == "可能不反應：缺少鉑" and p["catalyst"]["status"] == "missing"
    result = analyze_crosslink([_comp(0, TMDS), _comp(1, OCTENE), _comp(2, PT, "Catalyst/Initiator")], cure_temp_c=100)
    p = next(x for x in result["pairs"] if x["ruleId"] == "hydrosilylation")
    assert p["judgement"]["text"] == "會反應" and p["catalyst"]["status"] == "present"  # 任務 P8-50：加催化劑 70 °C（DSC 10 °C/min，活化能 90 kJ/mol）換算後 100 °C 夠高


def test_epoxy_aromatic_amine_needs_no_catalyst() -> None:
    p = _judge("epoxy+amine.primary.aromatic", [BADGE, DDM], 150)
    assert p["catalyst"]["status"] == "none" and p["catalyst"]["message"] == "不需催化劑"
    assert p["judgement"]["text"] == "會反應"  # 任務 P8-39：表有 123 °C（DSC）→ 恆溫 61 ± 15 °C
    p = _judge("epoxy+amine.primary.aliphatic", [BADGE, EDA], 150)
    assert p["judgement"]["text"] == "會反應"
    p = _judge("epoxy+amine.primary.aliphatic", [BADGE, EDA], 10)
    assert p["judgement"]["text"] == "可能不反應：硬化溫度低於約 25 °C"


def test_catalyst_is_judged_by_structure_not_category() -> None:
    """標了 Catalyst/Initiator 但結構不是該規則需要的類別（AIBN 不是三級胺、咪唑或膦）：仍算沒加，並多一行說明；分類不是 Catalyst/Initiator 的磷化合物仍算已加入。"""
    p = _judge("epoxy+phenol", [BADGE, BPA, AIBN], 100, {2: "Catalyst/Initiator"})  # 任務 P8-44：150 → 100（± 30 後 150 落在請確認區）
    assert p["catalyst"]["status"] == "missing"
    assert p["catalyst"]["categoryNote"] == "配方有催化劑類成分，但結構不屬於三級胺、咪唑或膦"
    assert p["judgement"]["text"].startswith("可能不反應")
    p = _judge("epoxy+phenol", [BADGE, BPA, TPP], 150, {2: "Other"})
    assert p["catalyst"]["status"] == "present"
    assert "categoryNote" not in _judge("epoxy+phenol", [BADGE, BPA, TPP], 150, {2: "Catalyst/Initiator"})["catalyst"]


def test_reaction_judgement_summary_and_assumed_flag() -> None:
    comps = [_comp(0, BADGE), _comp(1, BPA), _comp(2, DDM)]
    r = analyze_crosslink(comps, cure_temp_c=100)  # 任務 P8-44：150 → 100（± 30 後 150 落在請確認區）
    rj = r["reactionJudgement"]
    names = {p["judgement"]["reactionName"] for p in r["pairs"]}
    assert names == {"環氧基＋酚羥基", "環氧基＋一級芳香胺"}
    assert rj["assumed"] is True and rj["cureTempC"] == 100
    # 「可能不反應」的配對排在前面，每個配對前有反應名稱，以「；」分隔
    assert rj["text"] == "環氧基＋酚羥基：可能不反應：未加三級胺、咪唑或膦，硬化 60 分鐘約需 178 ± 30 °C 以上才開始反應；環氧基＋一級芳香胺：會反應"
    # 只有一個配對：直接寫判定文字
    r1 = analyze_crosslink([_comp(0, BADGE), _comp(1, DDM)], cure_temp_c=150)
    assert r1["reactionJudgement"]["text"] == "會反應" and r1["reactionJudgement"]["assumed"] is False
    # 沒有配對：任務 P8-46 起也有判定文字（舊：沒有這一項）；乙醇沒有反應基團，才寫「不會反應」
    none = analyze_crosslink([_comp(0, "CCO")], cure_temp_c=150)
    assert none["pairs"] == [] and none["reactionJudgement"]["text"] == "沒有反應基團，不會反應" and none["reactionJudgement"]["assumed"] is False


def test_numbers_of_layer0_do_not_depend_on_temperature() -> None:
    comps = [_comp(0, BADGE), _comp(1, BPA)]
    a = analyze_crosslink(comps, cure_temp_c=150)
    b = analyze_crosslink(comps, cure_temp_c=300)
    strip = lambda r: {**r, "pairs": [{k: v for k, v in p.items() if k != "judgement"} for p in r["pairs"]], "reactionJudgement": None}  # noqa: E731
    assert strip(a) == strip(b)
    assert a["verdict"] == b["verdict"]


def test_analyze_endpoint_takes_cure_temperature() -> None:
    body = {"components": [_comp(0, BADGE), _comp(1, BPA)]}
    code, out = e.handle_crosslink_analyze({**body, "cureTempC": 100})  # 任務 P8-44：150 → 100
    assert code == 200 and out["reactionJudgement"]["text"].startswith("可能不反應")
    code, out = e.handle_crosslink_analyze(body)
    assert code == 200 and out["reactionJudgement"]["text"].startswith("請確認：未加三級胺、咪唑或膦；未設定硬化溫度")
    assert e.handle_crosslink_analyze({**body, "cureTempC": "150"})[0] == 400
    assert e.handle_crosslink_analyze({**body, "cureTempC": -300})[0] == 400


# ---------------------------------------------------------------- 熱膨脹（Tg 以下）


def test_compute_cte_default_unchanged_and_tg_override() -> None:
    base = cte.compute_cte(STYRENE_UNIT)
    assert base["status"] == "ok" and base["glassyFromTg"]["status"] == "ok"
    over = cte.compute_cte(STYRENE_UNIT, tg_k=400.0)
    expected = cte.glass_alpha_from_tg(base["vw"], 400.0)
    assert over["glassyFromTg"]["alpha"] == expected["alpha"] and over["glassyFromTg"]["tgK"] == 400.0
    assert over["rubbery"] == base["rubbery"] and over["glassy"] == base["glassy"]


def test_cte_endpoint_uses_adopted_tg_and_falls_back() -> None:
    code, plain = e.handle_cte({"smiles": STYRENE_UNIT})
    assert code == 200
    # 任務 P8-51：聚苯乙烯在公開資料集內，沒有採用值時 Tg 先用公開資料的相似結構
    assert "成分沒有採用的 Tg" in plain["glassyFromTg"]["note"] and "Tg 用公開資料的相似結構" in plain["glassyFromTg"]["note"]
    assert "參考趨勢" not in plain["glassyFromTg"]["note"]
    code, adopted = e.handle_cte({"smiles": STYRENE_UNIT, "tgK": 380.0, "tgSourceLabel": "k／Tg 表的值"})
    assert code == 200
    gt = adopted["glassyFromTg"]
    assert gt["tgK"] == 380.0 and gt["tgMethod"] == "adopted" and "成分明細採用的 Tg（k／Tg 表的值）" in gt["note"]
    expected = cte.glass_alpha_from_tg(adopted["vw"], 380.0)["alpha"]
    assert adopted["quantities"]["glassyFromTgAlpha"]["value"] == expected
    assert adopted["quantities"]["glassyAlpha"]["value"] == plain["quantities"]["glassyAlpha"]["value"]
    assert "成分明細採用的 Tg" in adopted["quantities"]["glassyFromTgAlpha"]["source"]
    # 沒有採用的 Tg（缺值）時退回現行的「書 ＞ 新方法」
    code, none = e.handle_cte({"smiles": STYRENE_UNIT, "tgK": None})
    assert none["glassyFromTg"]["tgK"] == plain["glassyFromTg"]["tgK"]


def test_no_tg_infinity_symbol_in_engine_strings() -> None:
    """引擎回傳給畫面的字串不出現「Tg∞」（程式內部名稱、註解、說明文件字串不算；資料表的欄位名稱照原樣）。"""
    import ast

    columns = {"Tg∞固定值_K", "Tg∞來源", "Tg∞不確定度_K"}  # tg_flory_k.csv 的欄位名稱，不能改
    root = os.path.join(os.path.dirname(__file__), "..", "moleform_core")
    paths = [os.path.join(root, n) for n in sorted(os.listdir(root)) if n.endswith(".py")] + [os.path.join(root, "..", "moleform_engine.py")]
    hits: list[str] = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        docs = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)
        }
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and "Tg∞" in n.value and id(n) not in docs and n.value not in columns:
                hits.append(f"{os.path.basename(path)}:{n.lineno}")
    assert hits == [], hits
