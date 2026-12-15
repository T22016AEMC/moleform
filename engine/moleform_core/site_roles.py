"""反應位點上每個原子的「親電／親核」角色，**由反應規則表導出，不另寫逐基團的判斷**（任務 P8-14，D77 補註）。

反應規則表（reaction_rules.csv）沒有「角色」欄，所以用規則的反應 SMARTS 讀：
1. 在規則的反應物樣板（reactant template）與產物樣板（product template）中，有映射編號的兩個原子，
   若在產物裡成鍵、在反應物裡沒有這根鍵 → 這是一根**新鍵**（兩個原子可以來自不同分子，也可以在同一個分子內，例如分子內環化）。
2. 新鍵兩端：一端是含孤對電子的雜原子（N、O、S），另一端是 C 或 Si → 雜原子端是**親核端**，C／Si 端是**親電端**；
   兩端同一類（C–C、C–Si）時，看同一條規則裡哪一端**同時斷掉一根與雜原子（N、O、S）的鍵**（離去基，例如 –CH2–OH 失去 OH、HMTA 的 CH2 失去 N）：
   恰有一端斷鍵 → 該端是親電端、另一端是親核端（例如酚環的 C–H 碳接上亞甲基）；兩端都沒有斷鍵、都斷鍵、或元素不明
   → 這根新鍵不判定角色（例如自由基加成）。
3. 把反應物樣板套在官能基表的 `should_match` 範例結構上，找出樣板涵蓋該官能基位點的比對，
   把角色記在位點的**第幾個反應原子**（`reactive_atom_maps` 的順序；位點列表的位置）上。同一個位置在不同比對中角色的聯集都算。
4. 一個官能基常出現在許多規則裡：每個角色統計「有幾條規則給出這個角色」，**規則數最多的角色是這個官能基的主要角色**；
   規則數相同時兩個角色都是主要角色（例如酸酐在唯一的環氧–酸酐規則裡，羰基碳是親電端、橋接的氧是親核端）。
5. 沒有任何規則給出角色的官能基（例如自由基起始劑、只與同類自反應的基團）沒有角色，電子效應不排序，說明原因。
這是**依規則表的反應 SMARTS 推出的結構性判斷**，不是文獻值；可信度「參考趨勢」。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from rdkit import Chem
from rdkit.Chem import AllChem

from . import crosslink

NUCLEOPHILE = "nucleophile"
ELECTROPHILE = "electrophile"
_HETERO = {7, 8, 16}  # N、O、S
_CARBON_LIKE = {6, 14}  # C、Si


def _new_bonds(rxn: Any) -> tuple[dict[int, int], set[frozenset[int]], set[int]]:
    """(映射編號 → 原子序, 新鍵集合, 失去離去基的碳（C、Si）的映射編號)。
    新鍵＝產物中兩個有映射的原子之間的鍵，在反應物樣板裡沒有。離去基＝反應物裡 C／Si 與 N、O、S 之間的鍵，在產物裡不存在。"""
    element: dict[int, int] = {}
    react_bonds: set[frozenset[int]] = set()
    for i in range(rxn.GetNumReactantTemplates()):
        t = rxn.GetReactantTemplate(i)
        for a in t.GetAtoms():
            if a.GetAtomMapNum():
                element[a.GetAtomMapNum()] = a.GetAtomicNum()
        for b in t.GetBonds():
            m1, m2 = b.GetBeginAtom().GetAtomMapNum(), b.GetEndAtom().GetAtomMapNum()
            if m1 and m2:
                react_bonds.add(frozenset((m1, m2)))
    new: set[frozenset[int]] = set()
    prod_bonds: set[frozenset[int]] = set()
    for j in range(rxn.GetNumProductTemplates()):
        t = rxn.GetProductTemplate(j)
        for b in t.GetBonds():
            m1, m2 = b.GetBeginAtom().GetAtomMapNum(), b.GetEndAtom().GetAtomMapNum()
            if m1 and m2 and m1 != m2:
                prod_bonds.add(frozenset((m1, m2)))
                if frozenset((m1, m2)) not in react_bonds:
                    new.add(frozenset((m1, m2)))
    losers: set[int] = set()
    for bond in react_bonds - prod_bonds:
        m1, m2 = sorted(bond)
        z1, z2 = element.get(m1, 0), element.get(m2, 0)
        if z1 in _HETERO and z2 in _CARBON_LIKE:
            losers.add(m2)
        elif z2 in _HETERO and z1 in _CARBON_LIKE:
            losers.add(m1)
    return element, new, losers


def _role_of_bond(element: dict[int, int], bond: frozenset[int], losers: set[int]) -> dict[int, str]:
    m1, m2 = sorted(bond)
    z1, z2 = element.get(m1, 0), element.get(m2, 0)
    if z1 in _HETERO and z2 in _CARBON_LIKE:
        return {m1: NUCLEOPHILE, m2: ELECTROPHILE}
    if z2 in _HETERO and z1 in _CARBON_LIKE:
        return {m2: NUCLEOPHILE, m1: ELECTROPHILE}
    if z1 in _CARBON_LIKE and z2 in _CARBON_LIKE and (m1 in losers) != (m2 in losers):
        return {m1: ELECTROPHILE, m2: NUCLEOPHILE} if m1 in losers else {m2: ELECTROPHILE, m1: NUCLEOPHILE}
    return {}


@lru_cache(maxsize=1)
def derive_roles() -> dict[str, dict[str, Any]]:
    """官能基 id → {"positions": {位置: {角色: [規則 id…]}}, "roleRules": {角色: [規則 id…]}, "primary": [角色…], "rules": [規則 id…]}。
    只收有角色的官能基。結果依資料表決定，同一份資料同一個結果。"""
    groups = {g["id"]: g for g in crosslink.load_functional_groups()}
    out: dict[str, dict[str, Any]] = {}
    for rule in crosslink.load_reaction_rules():
        try:
            rxn = AllChem.ReactionFromSmarts(rule["reaction_smarts"])
        except Exception:  # noqa: BLE001
            continue
        element, new, losers = _new_bonds(rxn)
        role_by_map: dict[int, set[str]] = {}
        for bond in new:
            for m, r in _role_of_bond(element, bond, losers).items():
                role_by_map.setdefault(m, set()).add(r)
        if not role_by_map:
            continue
        for gid in {rule["group_a"], rule["group_b"]} - {""}:
            g = groups.get(gid)
            if g is None:
                continue
            for ex in g["should_match"]:
                mol = Chem.MolFromSmiles(ex)
                if mol is None:
                    continue
                found = crosslink.find_group_sites(mol, [g], False)
                sites = found[0]["sites"] if found else []
                if not sites:
                    continue
                for i in range(rxn.GetNumReactantTemplates()):
                    t = rxn.GetReactantTemplate(i)
                    for match in mol.GetSubstructMatches(t, uniquify=False, maxMatches=2000):
                        tmpl_atom_of_mol = {match[k]: k for k in range(len(match))}
                        for site in sites:
                            if not set(site) <= set(match):
                                continue
                            for pos, atom in enumerate(site):
                                m = t.GetAtomWithIdx(tmpl_atom_of_mol[atom]).GetAtomMapNum()
                                for role in role_by_map.get(m, ()):
                                    entry = out.setdefault(gid, {"positions": {}, "roleRules": {}, "primary": [], "rules": []})
                                    entry["positions"].setdefault(pos, {}).setdefault(role, set()).add(rule["id"])
                                    entry["roleRules"].setdefault(role, set()).add(rule["id"])
                                    if rule["id"] not in entry["rules"]:
                                        entry["rules"].append(rule["id"])
    for gid, e in out.items():
        counts = {r: len(s) for r, s in e["roleRules"].items()}
        top = max(counts.values())
        e["primary"] = sorted(r for r, c in counts.items() if c == top)
        e["positions"] = {p: {r: sorted(s) for r, s in d.items()} for p, d in sorted(e["positions"].items())}
        e["roleRules"] = {r: sorted(s) for r, s in e["roleRules"].items()}
    return out


def role_positions(group_id: str) -> dict[str, list[int]]:
    """主要角色 → 位點內的位置（反應原子的順序）。官能基沒有角色時回傳空 dict。"""
    e = derive_roles().get(group_id)
    if not e:
        return {}
    res: dict[str, list[int]] = {}
    for role in e["primary"]:
        res[role] = sorted(p for p, d in e["positions"].items() if role in d)
    return res
