"""交聯第 0 層：官能基辨識、配對、網路判定、催化劑與溫度、審核狀態。對應 src/core/crosslink/groups.ts、analyze.ts、judge.ts、types.ts
（任務 M05 組 2-7；D62／D63）。`draw.ts`（畫圖）留在 TypeScript，不搬。

演算法與 TypeScript 逐步等價；官能基表與反應規則表直接讀專案的 src/data/functional_groups.csv、reaction_rules.csv（單一來源），
欄位轉型沿用 M00 的 `csv_reader.read_table`（與 TS 的 `readTable` 逐字一致）。TypeScript 仍是預設計算來源，本模組沒有接到介面。

與 TS 不同、依 039a 與任務卡的呼叫端傳入：
- 小分子的每分子質量（TS：`averageMolecularWeight`，屬 `formulation/molecularWeight`，本卡不搬）：由成分的 `molarMass` 欄位傳入（沒有則為 None）。
- 結構一律用 `canonicalSmiles`（D03：Python 只接 SMILES；TS 對小分子優先用 `molfile`，Python 忽略 `molfile` 欄位）。
RDKit 配對：`vw.raw_matches`（與 RDKit.js `get_substruct_matches` 預設參數相同；M01 以黃金比對確認）；連接點＝原子序 0 的原子。
浮點：官能基數的加權（Σ x_i·位點數）以明確迴圈由左至右累加（不用內建 `sum()`）。
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any, Mapping, Sequence

from rdkit import Chem

from . import catalyst_check as cc
from . import radical_onset as ro
from . import reactive_motifs as rmo
from .convert import resolve_polymer
from .copolymer import analyze_polymer_units
from .csv_reader import ColumnDef, TableDef, read_table
from .end_groups import analyze_end_groups
from .js_compat import js_number_to_string
from .tables import TableDataError, read_data_file
from .vw import raw_matches

CROSSLINK_MODEL_NAME = "反應規則表（交聯第 0 層）"
CATALYST_CATEGORY = "Catalyst/Initiator"
MESSAGE_NO_TEMPERATURE = "尚無文獻資料"
MESSAGE_NO_CATALYST = "不需催化劑"
MESSAGE_PENDING_REVIEW = "使用中的反應規則尚未經使用者審核"

VERDICT_LABEL = {
    "network": "配方具形成網路的結構條件；是否凝膠與交聯程度見第 1 層",
    "chain": "具鏈延長的結構條件",
    "capping": "具封端／接枝的結構條件",
    "undetermined": "無法判定（聚合物缺少分子量）",
    "catalyst": "催化劑觸發的反應（催化劑不計當量，不判定網路）",
    "none": "沒有反應配對",
}
PAIR_KIND_LABEL = {
    "network": "具形成網路的結構條件",
    "chain": "具鏈延長的結構條件",
    "capping": "具封端的結構條件",
    "graft": "具接枝的結構條件",
    "undetermined": "無法判定",
    "catalyst": "催化劑配對（不計當量）",
}
# P7-1B 修正（使用者 2026-11-17）：這些官能基是催化劑（光酸產生劑不被消耗），含它們的規則配對不用 f 計數判定
# （否則 f = 1 會被誤判成「具封端」）；配對顯示「催化劑配對（不計當量）」，第 1 層仍由 UNSUPPORTED_RULES 回報不支援。
# P7-1C（D65 C 批）：自由基起始劑（熱起始劑、光起始劑）同為催化劑，與光酸產生劑用同一種表示法。
CATALYST_GROUPS = frozenset({"pag.onium", "initiator.thermal", "initiator.photo"})

EPS = 1e-9

# ---------- 資料表 ----------


def _s(name: str) -> ColumnDef:
    return {"name": name, "kind": "string"}


def _l(name: str) -> ColumnDef:
    return {"name": name, "kind": "list"}


def _n(name: str) -> ColumnDef:
    return {"name": name, "kind": "number"}


_COMMON = [_s(x) for x in ("source_type", "source", "source_detail", "source_original", "review_status", "notes")]

FUNCTIONAL_GROUPS_TABLE: TableDef = {
    "file": "functional_groups.csv",
    "columns": [_s("id"), _s("name_zh"), _s("smarts"), {"name": "reactive_atom_maps", "kind": "intList"}, _l("should_match"), _l("should_not_match"), *_COMMON],
}
REACTION_RULES_TABLE: TableDef = {
    "file": "reaction_rules.csv",
    "columns": [
        _s("id"), _s("reaction_type"), _s("group_a"), _s("group_b"), _s("reaction_smarts"), _s("catalyst_required"),
        _n("temp_min_c"), _n("temp_max_c"), _n("functionality_a"), _n("functionality_b"), _s("byproduct"),
        _n("bond_volume_change"), _s("bond_volume_change_unit"), _l("should_react"), _l("should_not_react"), *_COMMON,
    ],
}  # fmt: skip


def _load(table: TableDef) -> tuple[dict[str, Any], ...]:
    res = read_table(table, read_data_file(table["file"]))
    if res["issues"]:
        raise TableDataError(res["issues"])
    return tuple(res["rows"])


@lru_cache(maxsize=1)
def load_functional_groups() -> tuple[dict[str, Any], ...]:
    """官能基表（讀取層的問題直接拋出；TS 的 `loadTables` 只回報 issues，資料列照用——資料正常時結果相同）。"""
    return _load(FUNCTIONAL_GROUPS_TABLE)


@lru_cache(maxsize=1)
def load_reaction_rules() -> tuple[dict[str, Any], ...]:
    return _load(REACTION_RULES_TABLE)


EXTRA_RULES_FILE = "reaction_rules_extra.csv"
EXTRA_RULES_TABLE: TableDef = {"file": EXTRA_RULES_FILE, "columns": REACTION_RULES_TABLE["columns"]}


@lru_cache(maxsize=1)
def load_extra_reaction_rules() -> tuple[dict[str, Any], ...]:
    """任務 P8-48：第一批新增的反應規則（環氧＋羧酸、丙烯酸＋起始劑）。欄位與 reaction_rules.csv 相同；
    放在獨立檔案，讓 reaction_rules.csv 與黃金比對路徑完全不變。只有帶溫度資料表的路徑（`analyze_crosslink` 預設、固化預測）才讀。"""
    return _load(EXTRA_RULES_TABLE)


def load_all_reaction_rules() -> tuple[dict[str, Any], ...]:
    """reaction_rules.csv ＋ reaction_rules_extra.csv（額外規則排在後面）。"""
    return (*load_reaction_rules(), *load_extra_reaction_rules())


# ---------- groups.ts ----------

_MAP_SUFFIX = re.compile(r":([0-9]+)$", re.ASCII)
_ORGANIC = set("BCNOPSFIcnops*")


def query_atom_maps(smarts: str) -> list[int]:
    """讀出 SMARTS 中每個原子的映射編號（依原子在字串中出現的順序，沒有映射為 0）。只處理最外層的原子。"""
    maps: list[int] = []
    i = 0
    n = len(smarts)
    while i < n:
        ch = smarts[i]
        if ch == "[":
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                if smarts[j] == "[":
                    depth += 1
                elif smarts[j] == "]":
                    depth -= 1
                j += 1
            content = smarts[i + 1 : j - 1]
            m = _MAP_SUFFIX.search(content)
            maps.append(int(m.group(1)) if m else 0)
            i = j
        elif ch in _ORGANIC:
            # Cl、Br 是兩個字元的一個原子
            if (ch == "C" and smarts[i + 1 : i + 2] == "l") or (ch == "B" and smarts[i + 1 : i + 2] == "r"):
                i += 1
            maps.append(0)
            i += 1
        else:
            i += 1
    return maps


def _parse_query(smarts: str) -> Chem.Mol | None:
    try:
        return Chem.MolFromSmarts(smarts)
    except Exception:  # noqa: BLE001
        return None


def find_group_sites(mol: Chem.Mol, groups: Sequence[Mapping[str, Any]], exclude_attachments: bool) -> list[dict[str, Any]]:
    """在 mol 上找每個官能基的位點。exclude_attachments 為 True（聚合物的重複單元）時，排除比對到連接點 * 的匹配。回傳只含有位點的官能基。"""
    dummies = {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0} if exclude_attachments else set()
    result: list[dict[str, Any]] = []
    for group in groups:
        query = _parse_query(group["smarts"])
        if query is None:
            continue  # SMARTS 無法解析由資料表檢查回報
        maps = query_atom_maps(group["smarts"])
        query_index_of_map = [maps.index(m) if m in maps else -1 for m in group["reactive_atom_maps"]]
        if any(k < 0 for k in query_index_of_map):
            continue  # reactive_atom_maps 與 SMARTS 不符，由資料表檢查回報
        seen: set[str] = set()
        sites: list[list[int]] = []
        for atoms in raw_matches(mol, query):
            if any(a in dummies for a in atoms):
                continue
            site = [atoms[k] for k in query_index_of_map]
            key = ",".join(str(x) for x in sorted(site))
            if key in seen:
                continue
            seen.add(key)
            sites.append(site)
        if sites:
            result.append({"groupId": group["id"], "sites": sites})
    return result


def parse_structure(source: str) -> Chem.Mol | None:
    """解析結構文字（SMILES；D03）；失敗回傳 None。"""
    try:
        return Chem.MolFromSmiles(source)
    except Exception:  # noqa: BLE001
        return None


# ---------- judge.ts ----------


def judge_pair(f_a: float | None, f_b: float | None, a_is_polymer: bool, b_is_polymer: bool) -> str:
    """網路判定：只依「每分子平均官能度 f」的計數判定（兩邊都 f ≥ 2 且至少一邊 f > 2 → 網路；都 = 2 → 鏈延長；有一邊 < 2 → 封端／接枝；未知 → 無法判定）。"""
    if f_a is None or f_b is None:
        return "undetermined"
    low = f_a if f_a < f_b else f_b  # Math.min（此處沒有 NaN）
    if low < 2 - EPS:
        other_is_polymer = b_is_polymer if f_a <= f_b else a_is_polymer
        return "graft" if other_is_polymer else "capping"
    return "network" if (f_a > 2 + EPS or f_b > 2 + EPS) else "chain"


def judge_formulation(kinds: Sequence[str]) -> str:
    """整個配方的判定：任一配對為網路即「可形成網路」。"""
    if "network" in kinds:
        return "network"
    if "chain" in kinds:
        return "chain"
    if "capping" in kinds or "graft" in kinds:
        return "capping"
    if "undetermined" in kinds:
        return "undetermined"
    if "catalyst" in kinds:
        return "catalyst"
    return "none"


# ---------- analyze.ts ----------


def analyze_component(c: Mapping[str, Any], groups: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """分析單一成分：解析結構、找官能基位點；聚合物排除連接點並換算聚合度。
    `c`：{ id, name, canonicalSmiles, category, polymer?, molarMass? }（`molarMass`：小分子的每分子質量，由呼叫端傳入）。"""
    is_polymer = "*" in c["canonicalSmiles"]
    source = c["canonicalSmiles"]
    base: dict[str, Any] = {
        "id": c["id"],
        "name": c["name"],
        "isPolymer": is_polymer,
        "source": source,
        "dp": None,
        "molarMass": None,
        "distribution": None,
        "ends": None,
        "endGroupCounts": {},
        "groups": [],
        "units": None,
        "unitGroupCounts": {},
        "problem": None,
    }
    mol = parse_structure(source)
    if mol is None:
        return {**base, "problem": "無法解析這個成分的結構"}
    base["groups"] = find_group_sites(mol, groups, is_polymer)

    if not is_polymer:
        base["molarMass"] = c.get("molarMass")
    if is_polymer:
        polymer = c.get("polymer")
        unit = analyze_polymer_units(c["canonicalSmiles"], polymer)
        if not unit["ok"]:
            return {**base, "problem": unit["problem"]["message"]}
        composition = unit.get("units") or []
        copolymer = polymer is not None and polymer.get("units") is not None and len(composition) > 1
        unit_analyses: list[dict[str, Any]] = []
        counts: dict[str, float] = {}
        for u in composition:
            unit_mol = parse_structure(u["smiles"])
            sites: list[dict[str, Any]] = []
            if unit_mol is not None:
                sites = find_group_sites(unit_mol, groups, True)
            unit_analyses.append({"smiles": u["smiles"], "molFraction": u["molFraction"], "groups": sites})
            for g in sites:
                counts[g["groupId"]] = counts.get(g["groupId"], 0) + u["molFraction"] * len(g["sites"])
        base["units"] = unit_analyses
        base["unitGroupCounts"] = counts
        if copolymer:
            # 第一種單元的位點；其他單元才有的官能基以空位點列出，讓配對判斷知道這個成分含有它
            first = unit_analyses[0]["groups"]
            extra = [{"groupId": gid, "sites": []} for gid in counts if not any(g["groupId"] == gid for g in first)]
            base["groups"] = [*first, *extra]
        # 端基（任務 022，D50）：用相同的 SMARTS 與 * 處理辨識端基上的官能基
        end_info = analyze_end_groups(polymer)
        if end_info["ok"] and polymer is not None and polymer.get("endGroups") is not None:
            end_analyses: list[dict[str, Any] | None] = []
            for info in end_info["ends"]:
                if info is None:
                    end_analyses.append(None)
                    continue
                end_mol = parse_structure(info["smiles"])
                sites = []
                if end_mol is not None:
                    sites = find_group_sites(end_mol, groups, True)
                end_analyses.append({"smiles": info["smiles"], "groups": sites})
                for g in sites:
                    base["endGroupCounts"][g["groupId"]] = base["endGroupCounts"].get(g["groupId"], 0) + len(g["sites"])
            base["ends"] = end_analyses
            only_ends = [gid for gid in base["endGroupCounts"] if not any(g["groupId"] == gid for g in base["groups"])]
            base["groups"] = [*base["groups"], *({"groupId": gid, "sites": []} for gid in only_ends)]
        if polymer is None:
            return {**base, "problem": "聚合物需要填入 Mw（或 Mn、DP），才能判定"}
        resolved = resolve_polymer(
            polymer, unit["mUnit"], {"mEnds": unit["mEnds"] if unit.get("mEnds") is not None else 0, "filled": unit.get("endsFilled") or [False, False]}
        )
        if not resolved["ok"]:
            return {**base, "problem": resolved["error"]}
        base["dp"] = resolved["dp"]
        base["molarMass"] = resolved["mn"]
        base["distribution"] = {"mw": resolved["mw"], "mn": resolved["mn"], "mUnit": unit["mUnit"], "mEnds": unit["mEnds"] if unit.get("mEnds") is not None else 0}
    return base


def _sites_of(a: Mapping[str, Any], group_id: str) -> int:
    for g in a["groups"]:
        if g["groupId"] == group_id:
            return len(g["sites"])
    return 0


def _functionality_of(a: Mapping[str, Any], group_id: str, per_group: float) -> float | None:
    """此成分每分子平均的反應官能度：位點數 × 規則官能度（每個基團形成的鍵數）；聚合物再乘聚合度。"""
    sites = _sites_of(a, group_id)
    if a["isPolymer"]:
        if a["dp"] is None:
            return None
        unit = a["unitGroupCounts"].get(group_id, sites)
        return unit * per_group * a["dp"] + a["endGroupCounts"].get(group_id, 0) * per_group
    return sites * per_group


def _has_group(a: Mapping[str, Any], group_id: str) -> bool:
    return any(g["groupId"] == group_id for g in a["groups"])


EPOXIDE_GROUP = "ether.epoxide"


def _moles_of(c: Mapping[str, Any], a: Mapping[str, Any]) -> float | None:
    """成分的相對莫耳數（massRel ÷ 每分子質量）；缺質量或分子量回 None。"""
    mass, mw = c.get("massRel"), a.get("molarMass")
    if not isinstance(mass, (int, float)) or isinstance(mass, bool) or not isinstance(mw, (int, float)) or isinstance(mw, bool):
        return None
    if not (math.isfinite(mass) and math.isfinite(mw)) or mass < 0 or mw <= 0:
        return None
    return mass / mw


def catalyst_mol_pct(components: Sequence[Mapping[str, Any]], analyses: Sequence[Mapping[str, Any]], hit_ids: Sequence[str]) -> float | None:
    """催化劑用量（mol%）＝ 該類催化劑分子的莫耳數總和 ÷ 配方中環氧基的莫耳數 × 100。
    缺分子量或質量、聚合物缺聚合度、配方沒有環氧基時回 None（呼叫端不修正）。"""
    epoxy = 0.0
    for c, a in zip(components, analyses):
        if not _has_group(a, EPOXIDE_GROUP):
            continue
        n = _moles_of(c, a)
        f = _functionality_of(a, EPOXIDE_GROUP, 1)
        if n is None or f is None:
            return None
        epoxy += n * f
    if not (epoxy > 0):
        return None
    cat = 0.0
    for c, a in zip(components, analyses):
        if a["id"] not in hit_ids:
            continue
        n = _moles_of(c, a)
        if n is None:
            return None
        cat += n
    return cat / epoxy * 100.0


THERMAL_INITIATOR_CLASS = "熱自由基起始劑"
ACRYLIC_ACID_GROUP = "acrylic.acid"


def radical_onset_estimate(
    rule: Mapping[str, Any],
    components: Sequence[Mapping[str, Any]],
    analyses: Sequence[Mapping[str, Any]],
    mols: Sequence[Chem.Mol | None],
    thermal_ids: Sequence[str],
    cure_time_min: float,
) -> dict[str, Any] | None:
    """任務 P8-50 第一節：由熱起始劑的分解速率算自由基反應（`radical_onset.RULE_MONOMER` 的 9 條規則）的起始溫度。
    thermal_ids：配方中屬於熱自由基起始劑的成分 id。[I]（mol/kg，視為 mol/L）＝ 起始劑分子莫耳數 ÷ 固體質量（kg）；
    固體質量＝全部成分 massRel 加總，不含標了 liquid、而且沒有本規則反應基團也不是起始劑的成分。
    缺質量或分子量、[I] 不是正數時 [I] 用 0.06 mol/kg（`concDefault`）。有多個起始劑（或多種單體常數）時各算一次，取起始溫度最低的。
    沒有分類得到的起始劑、或算不出溫度時回 None。"""
    monomers = ro.load_monomers()
    mono_id = ro.RULE_MONOMER[rule["id"]]
    group_ids = {rule["group_a"], rule["group_b"]} - {""}
    # 單體常數：acrylic.acid 逐個成分判斷（甲基丙烯酸用 methacrylate），其餘一條規則一組
    if mono_id is None:
        mono_ids = {
            "methacrylate" if ro.is_methacrylic_acid(m) else "acrylate"
            for a, m in zip(analyses, mols)
            if _has_group(a, ACRYLIC_ACID_GROUP)
        }
    else:
        mono_ids = {mono_id}
    if not mono_ids:
        return None
    # 固體質量（g，相對值）
    solid: float | None = 0.0
    for c, a in zip(components, analyses):
        if c.get("liquid") and a["id"] not in thermal_ids and not any(_has_group(a, g) for g in group_ids):
            continue
        mass = c.get("massRel")
        if not isinstance(mass, (int, float)) or isinstance(mass, bool) or not math.isfinite(mass) or mass < 0:
            solid = None
            break
        solid += mass
    candidates: list[dict[str, Any]] = []
    for c, a, m in zip(components, analyses, mols):
        if a["id"] not in thermal_ids:
            continue
        ini = ro.classify_initiator(m)
        if ini is None:
            continue
        n = None if a["isPolymer"] else _moles_of(c, a)
        conc = None if n is None or solid is None or not solid > 0 else n * 1000.0 / solid
        default = conc is None or not conc > 0
        for mid in sorted(mono_ids):
            candidates.append(
                {"monomer": monomers[mid], "initiator": ini, "initiatorName": a["name"], "concMolKg": ro.DEFAULT_CONC_MOL_KG if default else conc, "concDefault": default}
            )
    return ro.estimate(cure_time_min, candidates)


EPOXY_PHENOL_RULE = "epoxy+phenol"
PHENOL_GROUP = "hydroxyl.phenolic"
EPOXY_CARBOXYLIC_RULE = "epoxy+carboxylic"  # 任務 P8-48
ACID_GROUP = "acid.carboxylic"


def _epoxy_partner_groups(rules: Sequence[Mapping[str, Any]]) -> set[str]:
    """任務 P8-48：和環氧配對的硬化劑官能基（規則表中另一方；光酸產生劑這類催化劑不算，環氧＋羧酸本身不算）。"""
    out: set[str] = set()
    for r in rules:
        pair = {r["group_a"], r["group_b"]}
        if r["id"] == EPOXY_CARBOXYLIC_RULE or EPOXIDE_GROUP not in pair or len(pair) != 2 or pair & CATALYST_GROUPS:
            continue
        out |= pair - {EPOXIDE_GROUP}
    return out


NALKOXY_GROUP = "nalkoxymethyl.amide"  # 任務 P8-49：由 reactive_motifs.csv 的 motif 併入的官能基（甘脲等 N-烷氧甲基醯胺）
GLYCOLURIL_PHOTO_NOTE = "也可以用光酸產生劑"


def _glycoluril_plan(components: Sequence[Mapping[str, Any]], analyses: Sequence[Mapping[str, Any]], rules: Sequence[Mapping[str, Any]]) -> tuple[set[str], bool]:
    """任務 P8-49 第二節 4：甘脲（N-烷氧甲基醯胺）規則的建立條件。回傳（不建立的規則 id，OH 已被其他交聯劑用掉）。
    - 酚 OH 或醇 OH 已和其他交聯劑（環氧、異氰酸酯、三聚氰胺等；規則表中以該 OH 為一方、另一方官能基也在配方裡的規則）配對時，不建立（第二個值為 True：N-烷氧甲基維持「尚未支援」）；
    - 配方有酚 OH 時只建立酚規則；沒有酚 OH 才建立醇規則；標了 liquid: true 的成分的醇 OH 不算（溶劑醇不建立配對）。"""
    gly = [r for r in rules if r["group_a"] == NALKOXY_GROUP and r["group_b"] in (PHENOL_GROUP, ALCOHOL_GROUP)]
    if not gly:
        return set(), False
    phenol = any(_has_group(a, PHENOL_GROUP) for a in analyses)
    alcohol = any(_has_group(a, ALCOHOL_GROUP) for c, a in zip(components, analyses) if not c.get("liquid"))

    def taken(gid: str) -> bool:
        for r in rules:
            pair = {r["group_a"], r["group_b"]}
            if r["group_a"] == NALKOXY_GROUP or len(pair) != 2 or gid not in pair or pair & CATALYST_GROUPS:
                continue
            if any(_has_group(a, (pair - {gid}).pop()) for a in analyses):
                return True
        return False

    target = PHENOL_GROUP if phenol else (ALCOHOL_GROUP if alcohol else None)
    hardened = target is not None and taken(target)
    blocked = {r["id"] for r in gly if r["group_b"] != target or hardened}
    return blocked, hardened


def _ortho_blocked(mol: Chem.Mol, o_idx: int) -> bool:
    """酚 OH 的氧（原子編號 o_idx）所接芳香碳，兩側的鄰位碳是否都有取代基（沒有氫，含連接點 *、CH2 橋與稠環的共用碳）。
    鄰位不是碳（例如吡啶）或沒有兩個芳香鄰位碳時，視為沒被取代。"""
    ipso = [n for n in mol.GetAtomWithIdx(o_idx).GetNeighbors() if n.GetIsAromatic() and n.GetAtomicNum() == 6]
    if len(ipso) != 1:
        return False
    ortho = [n for n in ipso[0].GetNeighbors() if n.GetIsAromatic() and n.GetIdx() != o_idx]
    if len(ortho) != 2:
        return False
    return all(n.GetAtomicNum() == 6 and n.GetTotalNumHs() == 0 for n in ortho)


def _phenol_oh_counts(mol: Chem.Mol | None, groups: Sequence[Mapping[str, Any]]) -> tuple[int, int]:
    """(酚 OH 位點數, 其中兩個鄰位都被取代的個數)。位點編號對應 mol。"""
    if mol is None:
        return 0, 0
    total = blocked = 0
    for g in groups:
        if g["groupId"] != PHENOL_GROUP:
            continue
        for site in g["sites"]:
            total += 1
            if _ortho_blocked(mol, site[0]):
                blocked += 1
    return total, blocked


def ortho_blocked_share(components: Sequence[Mapping[str, Any]], analyses: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """任務 P8-44 B2：配方中參與反應的酚 OH，兩個鄰位碳都有取代基的比例 y（以 OH 的莫耳數計）。位點計數：
    小分子每個酚 OH 位點一個；聚合物用重複單元的位點（連接點 * 與 CH2 橋都算取代基），乘單元莫耳分率與聚合度。
    只有一種含酚 OH 的成分時直接用位點比例（不需要質量）；多種時需要每個成分的質量與分子量，缺了回 None（不修正）。
    配方沒有酚 OH 時回 None。回傳 {y, perComponent:[{id, name, ohTotal, ohBlocked}]}。"""
    rows: list[dict[str, Any]] = []
    for c, a in zip(components, analyses):
        if not _has_group(a, PHENOL_GROUP):
            continue
        if a["isPolymer"]:
            units = a.get("units")
            if not units:
                continue
            per_total = per_blocked = 0.0
            for u in units:
                t, b = _phenol_oh_counts(parse_structure(u["smiles"]), u["groups"])
                per_total += u["molFraction"] * t
                per_blocked += u["molFraction"] * b
            dp = a.get("dp")
            if dp is None:
                continue
            total, blocked = per_total * dp, per_blocked * dp  # 端基的酚 OH 不計（每條鏈兩個端基，相對 dp 個單元可忽略）
        else:
            total, blocked = _phenol_oh_counts(parse_structure(c["canonicalSmiles"]), a["groups"])
        if total <= 0:
            continue
        rows.append({"id": a["id"], "name": a["name"], "ohTotal": total, "ohBlocked": blocked, "moles": _moles_of(c, a)})
    if not rows:
        return None
    if len(rows) == 1:
        r = rows[0]
        return {"y": r["ohBlocked"] / r["ohTotal"], "perComponent": [{k: r[k] for k in ("id", "name", "ohTotal", "ohBlocked")}]}
    if any(r["moles"] is None for r in rows):
        return None
    num = sum(r["moles"] * r["ohBlocked"] for r in rows)
    den = sum(r["moles"] * r["ohTotal"] for r in rows)
    if not den > 0:
        return None
    return {"y": num / den, "perComponent": [{k: r[k] for k in ("id", "name", "ohTotal", "ohBlocked")} for r in rows]}


ALCOHOL_GROUP = "hydroxyl.alcohol"


def epoxy_phenol_concentration(components: Sequence[Mapping[str, Any]], analyses: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """任務 P8-47 第一節：酚 OH 濃度 P、脂肪族 OH 濃度 A（mol/kg 固體）。
    各成分的 OH 莫耳數 ＝ `_moles_of` × `_functionality_of(…, 1)`，加總所有成分；固體質量 ＝ 全部成分 massRel 加總，
    但不含標了 liquid 而且沒有環氧基、也沒有酚 OH 的成分（溶劑）。填料、催化劑算在內。
    任何一個含環氧基、酚 OH（或脂肪族 OH）的成分缺質量、分子量或聚合度，或固體質量不是正數時，兩個濃度都回 None（呼叫端不修正）。"""
    none = {"phenolOhMolKg": None, "alcoholOhMolKg": None}
    solid = 0.0
    phenol = alcohol = 0.0
    for c, a in zip(components, analyses):
        has = {g: _has_group(a, g) for g in (EPOXIDE_GROUP, PHENOL_GROUP, ALCOHOL_GROUP)}
        if c.get("liquid") and not has[EPOXIDE_GROUP] and not has[PHENOL_GROUP]:
            continue
        mass = c.get("massRel")
        if not isinstance(mass, (int, float)) or isinstance(mass, bool) or not math.isfinite(mass) or mass < 0:
            return none
        solid += mass
        if not any(has.values()):
            continue
        n = _moles_of(c, a)
        if n is None:
            return none
        for gid in (PHENOL_GROUP, ALCOHOL_GROUP):
            if not has[gid]:
                continue
            f = _functionality_of(a, gid, 1)
            if f is None:
                return none
            if gid == PHENOL_GROUP:
                phenol += n * f
            else:
                alcohol += n * f
        if has[EPOXIDE_GROUP] and _functionality_of(a, EPOXIDE_GROUP, 1) is None:
            return none
    if not solid > 0:
        return none
    return {"phenolOhMolKg": phenol * 1000.0 / solid, "alcoholOhMolKg": alcohol * 1000.0 / solid}


def _temperature_text(rule: Mapping[str, Any]) -> str:
    lo, hi = rule["temp_min_c"], rule["temp_max_c"]
    if lo is None or hi is None:
        return MESSAGE_NO_TEMPERATURE
    return f"{js_number_to_string(lo)} °C" if lo == hi else f"{js_number_to_string(lo)}–{js_number_to_string(hi)} °C"


def analyze_crosslink(
    components: Sequence[Mapping[str, Any]],
    functional_groups: Sequence[Mapping[str, Any]] | None = None,
    reaction_rules: Sequence[Mapping[str, Any]] | None = None,
    cure_temp_c: float | None = None,
    temperature_table: Mapping[str, Mapping[str, Any]] | None = None,
    cure_time_min: float = cc.DEFAULT_CURE_TIME_MIN,
    user_dsc: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """對應 analyzeCrosslink：官能基辨識、配對、網路判定。省略資料表時用專案的 functional_groups.csv、reaction_rules.csv。

    任務 P8-21（D26 補註）：催化劑依結構判斷（`catalyst_check`：reaction_temperature.csv 的 catalyst_class 與 catalyst_classes.csv），
    不再看成分分類；每個配對再依硬化溫度 cure_temp_c（°C；None＝沒設定）判定會不會反應，寫在配對的 `judgement`。
    任務 P8-39：起始溫度依硬化時間 cure_time_min（分鐘）換成恆溫的值，環氧＋酚、環氧＋酸酐再依催化劑用量修正
    （用量由成分的 `massRel`〔相對質量，同一基準〕與 `molarMass` 算：催化劑分子莫耳數 ÷ 環氧基莫耳數 × 100）。
    任務 P8-44：環氧＋酚未加催化劑時，依酚 OH 兩個鄰位都被取代的比例 y 乘速率係數（B2）；user_dsc（{ruleId?, onsetC, rateKMin}）是使用者填的
    實測 DSC 起始溫度（B5），套用在 ruleId 指定的反應（沒給＝第一個有起始溫度判定的反應）；每個換算過的起始溫度另附反應達 95 % 的溫度（B6）。
    規則不在 reaction_temperature.csv（測試用的自訂規則表；或 temperature_table={}，與 TypeScript 黃金基準比對用）時，
    沿用舊做法：看配方有沒有 Catalyst/Initiator 分類的成分，不做溫度判定。"""
    fgroups = load_functional_groups() if functional_groups is None else functional_groups
    analyses = [analyze_component(c, fgroups) for c in components]
    group_name = {g["id"]: g for g in fgroups}
    has_catalyst_category = any(c["category"] == CATALYST_CATEGORY for c in components)
    temperature_table = cc.load_reaction_temperature() if temperature_table is None else temperature_table
    # 任務 P8-48：額外規則檔與「motif 當官能基」只在有溫度資料的路徑生效（temperature_table={} 是黃金比對路徑，完全不變）
    rules = (load_all_reaction_rules() if temperature_table else load_reaction_rules()) if reaction_rules is None else reaction_rules
    motif_hits: dict[str, list[dict[str, Any]]] = {}
    treated_names: dict[str, dict[str, str]] = {}
    treated_group_ids: set[str] = set()
    oxime_ester = False
    nonionic_pag = False
    epoxy_hardened = False
    glycoluril_blocked: set[str] = set()
    if temperature_table:
        # 環氧已和酚、胺、酸酐、氰酸酯或苯并㗁嗪配對時，不建立環氧＋羧酸（第 1 層只支援單一反應規則），羧酸也維持「尚未支援」（卡片第二節 3）
        partners = _epoxy_partner_groups(rules)
        epoxy_hardened = any(_has_group(a, EPOXIDE_GROUP) for a in analyses) and any(_has_group(a, g) for a in analyses for g in partners)
        rule_groups = {g for r in rules for g in (r["group_a"], r["group_b"]) if g}
        # 任務 P8-49：酚或醇已和其他交聯劑配對時不建立甘脲配對，N-烷氧甲基也維持「尚未支援」（不併入官能基）
        glycoluril_blocked, glycoluril_hardened = _glycoluril_plan(components, analyses, rules)
        treat = rmo.treat_map(rule_groups - ({ACID_GROUP} if epoxy_hardened else set()) - ({NALKOXY_GROUP} if glycoluril_hardened else set()))
        # Liquid 區的溶劑不檢查（例如碳酸乙烯酯會命中環碳酸酯）：呼叫端在成分上標 liquid: true
        for c, a in zip(components, analyses):
            if c.get("liquid"):
                continue
            hits = rmo.analyze_component_motifs(a, a["groups"])
            if not hits:
                continue
            oxime_ester = oxime_ester or any(h["motifId"] == rmo.OXIME_ESTER_MOTIF for h in hits)
            nonionic_pag = nonionic_pag or any(h["motifId"] == rmo.NONIONIC_PAG_MOTIF for h in hits)
            hits, names = rmo.merge_treated(a, hits, treat)
            if names:
                treated_names[a["id"]] = names
                treated_group_ids.update(names)
            if hits:
                motif_hits[a["id"]] = hits
        for gid, nm in rmo.treated_group_names(treat).items():
            if gid not in group_name:
                group_name[gid] = {"id": gid, "name_zh": nm, "review_status": "pending"}

    def group_label(a: Mapping[str, Any], gid: str) -> str:
        """配對顯示的官能基名稱：由 motif 併入的官能基用 motif 的中文名（例如「光起始劑（肟酯）」）。"""
        own = treated_names.get(a["id"], {}).get(gid)
        if own is not None:
            return own
        g = group_name.get(gid)
        return g["name_zh"] if g is not None else gid

    # 催化劑類別的辨識：每個成分的結構與已辨識的官能基；每個類別只比對一次
    mols = [parse_structure(c["canonicalSmiles"]) for c in components]
    group_ids = [frozenset(g["groupId"] for g in a["groups"]) for a in analyses]
    class_hits: dict[str, list[dict[str, str]]] = {}

    def hits_of(class_name: str) -> list[dict[str, str]]:
        if class_name not in class_hits:
            class_hits[class_name] = [
                {"id": a["id"], "name": a["name"]} for a, m, gids in zip(analyses, mols, group_ids) if cc.mol_in_class(class_name, m, gids)
            ]
        return class_hits[class_name]

    rule_names = {r["id"]: r["reaction_type"] for r in rules}  # 任務 P8-50：same_as 的反應名稱
    warnings: list[str] = []
    pairs: list[dict[str, Any]] = []
    marks: dict[str, set[int]] = {}
    used_rules: set[str] = set()
    used_groups: set[str] = set()
    catalyst_warned: set[str] = set()
    dsc_rule: list[str | None] = [None]  # 使用者的 DSC 值沒指定反應時用的「第一個反應」

    def end(a: Mapping[str, Any], group_id: str, per_group: float) -> dict[str, Any]:
        if a["isPolymer"]:
            per_unit: float | None = a["unitGroupCounts"].get(group_id, _sites_of(a, group_id)) * per_group
            per_chain: float | None = a["endGroupCounts"].get(group_id, 0) * per_group
        else:
            per_unit = None
            per_chain = None
        return {
            "componentId": a["id"],
            "name": a["name"],
            "groupId": group_id,
            "isPolymer": a["isPolymer"],
            "f": _functionality_of(a, group_id, per_group),
            "perUnit": per_unit,
            "perChain": per_chain,
        }

    unit_marks: dict[str, list[set[int]]] = {}
    end_marks: dict[str, list[set[int]]] = {}

    def mark(a: Mapping[str, Any], group_id: str) -> None:
        s = marks.setdefault(a["id"], set())
        for g in a["groups"]:
            if g["groupId"] == group_id:
                for site in g["sites"]:
                    s.update(site)
                break
        if a["ends"] is not None:
            per_end = end_marks.get(a["id"])
            if per_end is None:
                per_end = [set() for _ in a["ends"]]
            for k, e in enumerate(a["ends"]):
                if e is None:
                    continue
                for g in e["groups"]:
                    if g["groupId"] == group_id:
                        for site in g["sites"]:
                            per_end[k].update(site)
                        break
            end_marks[a["id"]] = per_end
        if a["units"] is not None and len(a["units"]) > 1:
            per_unit = unit_marks.get(a["id"])
            if per_unit is None:
                per_unit = [set() for _ in a["units"]]
            for k, u in enumerate(a["units"]):
                for g in u["groups"]:
                    if g["groupId"] == group_id:
                        for site in g["sites"]:
                            per_unit[k].update(site)
                        break
            unit_marks[a["id"]] = per_unit

    for rule in rules:
        if (rule["id"] == EPOXY_CARBOXYLIC_RULE and epoxy_hardened) or rule["id"] in glycoluril_blocked:
            continue
        per_a = 1 if rule["functionality_a"] is None else rule["functionality_a"]
        per_b = 1 if rule["functionality_b"] is None else rule["functionality_b"]
        trow = temperature_table.get(rule["id"])
        role = None if trow is None else trow["catalyst_role"]
        # 任務 P8-46：group_b 是起始劑、角色為「加速」的規則（目前只有 maleimide.homopolymerization），配方沒有起始劑時也建立自反應配對，
        # 用未加催化劑的起始溫度判定。沒有溫度資料的規則（temperature_table={}，黃金比對）維持原狀。
        # 例外：配方裡已有這個官能基的其他搭配成分（例如馬來醯亞胺＋胺）時不建立：那些配對已經有判定，
        # 多一個自反應配對會讓凝膠與配比的計算（只支援單一反應規則）變成「不支援」，原本能算的體系就算不出來。
        no_initiator_self = (
            trow is not None
            and role == "加速"
            and rule["group_b"] in CATALYST_GROUPS
            and not any(_has_group(B, rule["group_b"]) for B in analyses)
            and not any(
                _has_group(B, r2["group_b"])
                for r2 in rules
                if r2["group_a"] == rule["group_a"] and r2["group_b"] not in ("", rule["group_b"]) and r2["group_b"] not in CATALYST_GROUPS
                for B in analyses
            )
        )
        self_rule = rule["group_b"] == "" or no_initiator_self
        same_group = rule["group_a"] == rule["group_b"]
        class_name = "" if trow is None else trow["catalyst_class"]
        hits: list[dict[str, str]] = []
        if trow is None:
            # 沒有溫度資料的規則（測試用自訂規則表）：舊做法
            if rule["catalyst_required"] == "none":
                catalyst = {"status": "none", "message": MESSAGE_NO_CATALYST}
            elif has_catalyst_category:
                catalyst = {"status": "present", "message": f"需要催化劑（{rule['catalyst_required']}）；配方含 {CATALYST_CATEGORY} 類成分"}
            else:
                catalyst = {"status": "missing", "message": f"需要催化劑（{rule['catalyst_required']}），但配方沒有 {CATALYST_CATEGORY} 類成分"}
        elif role == "不需":
            catalyst = {"status": "none", "message": MESSAGE_NO_CATALYST, "role": role, "className": "", "hits": []}
        else:
            hits = hits_of(class_name)
            names = "、".join(h["name"] for h in hits)
            verb = "需要" if role == "必需" else "可用"
            suffix = "" if role == "必需" else "加速"
            if hits:
                catalyst = {"status": "present", "message": f"{verb}{class_name}{suffix}；配方含：{names}", "role": role, "className": class_name, "hits": hits}
            else:
                catalyst = {"status": "missing", "message": f"{verb}{class_name}{suffix}，但配方沒有這一類成分", "role": role, "className": class_name, "hits": []}
                if has_catalyst_category:
                    catalyst["categoryNote"] = f"配方有催化劑類成分，但結構不屬於{class_name}"

        # 任務 P8-49 第二節 2、3：沒有強酸、但有光酸產生劑（規則的 photo_catalyst_class）時，視為照光後有酸
        photo_class = "" if trow is None else trow.get("photo_catalyst_class", "")
        photo_hits = hits_of(photo_class) if photo_class and role != "不需" and not hits else []
        photo_only = bool(photo_hits)
        photo_note = bool(photo_class) and role == "必需" and not hits and not photo_hits
        if photo_only:
            catalyst["message"] += f"；有{'、'.join(h['name'] for h in photo_hits)}，照光後會產生酸"
            catalyst["photoOnly"] = True
            catalyst["photoHits"] = photo_hits
        elif photo_note:
            catalyst["message"] += f"；{GLYCOLURIL_PHOTO_NOTE}"

        est_unc = est_cat = None
        est_unc_dsc = est_cat_dsc = None
        ortho_info: dict[str, Any] | None = None
        # 任務 P8-50：自由基與硫醇–烯反應的起始溫度由熱起始劑的分解速率算（表中沒有起始溫度）；硫醇–烯只有光起始劑時判定「照光後會反應」
        radical_est: dict[str, Any] | None = None
        photo_initiator_only = False
        if trow is not None and rule["id"] in ro.RULE_MONOMER:
            thermal_ids = [h["id"] for h in hits_of(THERMAL_INITIATOR_CLASS)]
            if thermal_ids:
                radical_est = radical_onset_estimate(rule, components, analyses, mols, thermal_ids, cure_time_min)
            else:
                photo_initiator_only = rule["id"] in ro.THIOL_RULES and bool(hits)
        if trow is not None:
            cat_pct = None
            if trow["cat_ref_mol_pct"] is not None and hits:
                cat_pct = catalyst_mol_pct(components, analyses, [h["id"] for h in hits])
            oh_conc: dict[str, Any] | None = None
            if rule["id"] == EPOXY_PHENOL_RULE:
                ortho_info = ortho_blocked_share(components, analyses)
                oh_conc = epoxy_phenol_concentration(components, analyses)  # 任務 P8-47
            est_unc = cc.onset_estimate(trow, "uncatalyzed", cure_time_min, ortho_share=None if ortho_info is None else ortho_info["y"], oh_conc=oh_conc)
            est_cat = cc.onset_estimate(trow, "catalyzed", cure_time_min, cat_pct) if radical_est is None else radical_est
            if user_dsc is not None:
                # 任務 P8-50：使用者填了實測 DSC 時以實測為準，活化能用上面算的 E
                dsc_row = trow if radical_est is None else {**trow, "uncat_ea_kj_mol": radical_est["eaKJMol"], "cat_ea_kj_mol": radical_est["eaKJMol"]}
                est_unc_dsc = cc.onset_estimate(dsc_row, "uncatalyzed", cure_time_min, user_dsc=user_dsc)
                est_cat_dsc = cc.onset_estimate(dsc_row, "catalyzed", cure_time_min, user_dsc=user_dsc)

        for i in range(len(analyses)):
            for j in range(i if (self_rule or same_group) else 0, len(analyses)):
                A = analyses[i]
                B = analyses[j]
                if self_rule:
                    if j != i or not _has_group(A, rule["group_a"]):
                        continue
                else:
                    if not _has_group(A, rule["group_a"]) or not _has_group(B, rule["group_b"]):
                        continue
                    # 同一個官能基在兩邊時，同一個成分不與自己配對
                    if same_group and i == j:
                        continue
                end_a = end(A, rule["group_a"], per_a)
                end_b = None if self_rule else end(B, rule["group_b"], per_b)
                name_a = group_label(A, rule["group_a"])
                if self_rule:
                    name_b = None
                else:
                    name_b = group_label(B, rule["group_b"])
                if no_initiator_self:
                    kind = judge_pair(end_a["f"], end_a["f"], A["isPolymer"], A["isPolymer"])
                elif rule["group_a"] in CATALYST_GROUPS or rule["group_b"] in CATALYST_GROUPS:
                    kind = "catalyst"
                elif self_rule:
                    kind = judge_pair(end_a["f"], end_a["f"], A["isPolymer"], A["isPolymer"])
                else:
                    kind = judge_pair(end_a["f"], end_b["f"], A["isPolymer"], B["isPolymer"])
                # 任務 P8-44 B5：使用者填的實測 DSC 值只套用在選定的反應（沒指定＝第一個有起始溫度判定的反應）
                use_dsc = False
                if trow is not None and user_dsc is not None and (est_unc_dsc is not None or est_cat_dsc is not None):
                    wanted = user_dsc.get("ruleId")
                    if wanted is None and dsc_rule[0] is None:
                        dsc_rule[0] = rule["id"]
                    use_dsc = rule["id"] == (wanted if wanted is not None else dsc_rule[0])
                eu, ec = (est_unc_dsc, est_cat_dsc) if use_dsc else (est_unc, est_cat)
                pairs.append(
                    {
                        "ruleId": rule["id"],
                        "reactionLabel": f"{name_a if name_b is None else name_a + '–' + name_b} {rule['reaction_type']}",
                        "groupAName": name_a,
                        "groupBName": "" if name_b is None else name_b,
                        "a": end_a,
                        "b": end_b,
                        "self": i == j,
                        "kind": kind,
                        "catalyst": catalyst,
                        "temperature": _temperature_text(rule),
                        **(
                            {}
                            if trow is None
                            else {
                                "judgement": {
                                    **(judged_now := cc.judge_reaction(
                                        role,
                                        class_name,
                                        None if eu is None else eu["onsetC"],
                                        None if ec is None else ec["onsetC"],
                                        catalyst["status"] == "present",
                                        cure_temp_c,
                                        eu,
                                        ec,
                                        photo_only,
                                        rule["id"],
                                        photo_initiator_only,
                                    )),
                                    "onsetEstimate": {"uncatalyzed": eu, "catalyzed": ec}.get(judged_now["onsetKind"] or ""),
                                    "ruleId": rule["id"],
                                    "orthoPhenol": ortho_info,
                                    "cureTimeMin": cure_time_min,
                                    "reactionName": f"{name_a}（自反應）" if name_b is None else f"{name_a}＋{name_b}",
                                    "catalystRole": role,
                                    "catalystClass": class_name,
                                    "catalystAdded": catalyst["status"] == "present",
                                    "catalystHits": hits,
                                    **({"photoOnly": True, "photoHits": photo_hits, "photoCatalystClass": photo_class} if photo_only else {}),
                                    **({"catalystNote": GLYCOLURIL_PHOTO_NOTE} if photo_note else {}),
                                    **({"sameAs": {"ruleId": trow["same_as"], "name": rule_names.get(trow["same_as"], trow["same_as"])}} if trow.get("same_as") else {}),
                                    "basis": trow["basis"],
                                    "source": trow["source"],
                                    "notes": trow["notes"],
                                    "reviewStatus": trow["review_status"],
                                    "cureTempC": cure_temp_c,
                                }
                            }
                        ),
                    }
                )
                used_rules.add(rule["id"])
                used_groups.add(rule["group_a"])
                mark(A, rule["group_a"])
                if not self_rule:
                    used_groups.add(rule["group_b"])
                    mark(B, rule["group_b"])
                if catalyst["status"] == "missing" and role != "加速" and not photo_only and rule["id"] not in catalyst_warned:
                    catalyst_warned.add(rule["id"])
                    warnings.append(f"規則「{rule['id']}」{catalyst['message']}（D26）")

    participating: set[str] = set()
    for p in pairs:
        participating.add(p["a"]["componentId"])
        if p["b"] is not None:
            participating.add(p["b"]["componentId"])
    for a in analyses:
        if a["problem"] is not None:
            warnings.append(f"「{a['name']}」：{a['problem']}")

    marked_atoms = {id_: sorted(s) for id_, s in marks.items()}
    marked_unit_atoms = {id_: [sorted(s) for s in sets] for id_, sets in unit_marks.items()}
    marked_end_atoms: dict[str, list[list[int] | None]] = {}
    for id_, sets in end_marks.items():
        analysis = next((a for a in analyses if a["id"] == id_), None)
        if all(len(s) == 0 for s in sets):
            continue  # 端基上沒有反應原子：不需要畫
        marked_end_atoms[id_] = [sorted(s) if (analysis is not None and analysis["ends"] is not None and k < len(analysis["ends"]) and analysis["ends"][k] is not None) else None for k, s in enumerate(sets)]

    judged = [(p["judgement"]["reactionName"], p["judgement"]) for p in pairs if "judgement" in p]
    # 任一配對「可能不反應」或「請確認」：凝膠點等數值照算，說明加「假設反應會進行」。沒有配對（或舊做法）時沒有這一項
    reaction_judgement = {"text": cc.summarize(judged), "cureTempC": cure_temp_c, "assumed": any(j["level"] != cc.OK for _n, j in judged)} if judged else None
    # 任務 P8-46：認得但還沒有規則的反應基團、缺搭配成分的官能基；沒有配對時的判定文字。
    # 只在有溫度資料表時做（temperature_table={} 是與 TypeScript 黃金基準比對的路徑，新欄位不出現在那條路徑）
    extra: dict[str, Any] = {}
    if temperature_table:
        unp = rmo.unpaired_judgement(
            analyses, motif_hits, pairs, marks, unit_marks, end_marks, {k: v["name_zh"] for k, v in group_name.items()}, hits_of,
            cure_temp_c=cure_temp_c, oxime_ester=oxime_ester, nonionic_pag=nonionic_pag,
        )
        detail = {"kind": unp["kind"], "missing": unp["missing"], "unsupported": unp["unsupported"], "notes": unp["notes"]}
        if reaction_judgement is not None:
            if unp["items"]:
                reaction_judgement["text"] += f"；{rmo.EXTRA_PREFIX}{'、'.join(unp['items'])}"
            reaction_judgement["unpaired"] = detail
        elif not pairs:
            reaction_judgement = {
                "text": "；".join(unp["clauses"]) if unp["clauses"] else rmo.NO_REACTIVE_GROUP_TEXT,
                "cureTempC": cure_temp_c,
                "assumed": False,
                "unpaired": detail,
            }
        if reaction_judgement is not None and unp["selfPolymerize"]:
            reaction_judgement["text"] += f"；{rmo.SELF_POLYMERIZE_JUDGEMENT}"
        if reaction_judgement is not None and nonionic_pag and cure_temp_c is not None and cure_temp_c >= rmo.NONIONIC_PAG_TEMP_C:
            reaction_judgement["text"] += f"；{rmo.NONIONIC_PAG_JUDGEMENT}"  # 任務 P8-49 第三節
        extra["reactiveMotifs"] = [{"componentId": a["id"], "name": a["name"], "motifs": motif_hits[a["id"]]} for a in analyses if a["id"] in motif_hits]
    return {
        "modelName": CROSSLINK_MODEL_NAME,
        "confidence": "direct",
        "verdict": judge_formulation([p["kind"] for p in pairs]),
        **({} if reaction_judgement is None else {"reactionJudgement": reaction_judgement}),
        "pairs": pairs,
        "nonParticipants": [{"id": a["id"], "name": a["name"]} for a in analyses if a["id"] not in participating],
        "components": analyses,
        "markedAtoms": marked_atoms,
        "markedUnitAtoms": marked_unit_atoms,
        "markedEndAtoms": marked_end_atoms,
        "warnings": warnings,
        **extra,
        "pendingReview": {
            "rules": [r["id"] for r in rules if r["id"] in used_rules and r["review_status"] == "pending"],
            "groups": [g["id"] for g in fgroups if g["id"] in used_groups and g["review_status"] == "pending"]
            + sorted(g for g in treated_group_ids if g in used_groups and g not in {x["id"] for x in fgroups}),  # 任務 P8-48：由 motif 併入的官能基（motif 表的 review_status 全部 pending）
        },
    }
