"""固化後鏈段的 Tg（任務 P8-53）：把環氧與硬化劑接成反應後的重複單元，用公開資料的相似結構法（tg_public）算交聯前的基準 Tg。

適用：環氧＋胺、酚、羧酸，而且參與反應的成分都不含連接點 *。其他體系由呼叫端照原本的網路基準。
做法：
1. 每個成分選兩個反應位點留連接點，其餘位點以甲基封端；兩個以上選法時全部列出。
   - 環氧：開環，接在氫較多的碳，另一個碳留 OH；兩個碳相同時取標準排序較小的。
   - 一級胺：兩個氫都反應，一個接鏈、一個以甲基代表；二級胺、酚、羧酸：接在 N 或 O。
   - 同一配方有一級與二級脂肪胺時（MIXED_AMINE，任務 P10-1）：同一分子的一級與二級 N 都是位點，各照上一行處理。
2. 環氧單元與硬化劑單元一比一相接（兩種方向都算），各選法的 Tg 取平均；最相似結構的相似度取各選法的最大值。
3. 多個環氧或多個硬化劑：以「當量占比 × 當量占比 × 單元質量」為權重用 Fox 式合併。
每分子只有一個位點的成分不能成為鏈段，不計入。
"""

from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from typing import Any, Mapping, Sequence

from rdkit import Chem
from rdkit.Chem import Descriptors

EPOXIDE = "ether.epoxide"
AMINE = ("amine.primary.aliphatic", "amine.primary.aromatic", "amine.secondary.aliphatic", "amine.secondary.aromatic")
MIXED_AMINE = "amine.aliphatic"  # 任務 P10-1：一級＋二級脂肪胺合併，不是官能基表的 id
MIXED_AMINE_GROUPS = ("amine.primary.aliphatic", "amine.secondary.aliphatic")
ACID = "acid.carboxylic"  # 由 reactive_motifs.csv 併入的官能基，不在 functional_groups.csv
ACID_SMARTS = "[CX3](=[OX1])[OX2H1]"
RULES = frozenset({f"epoxy+{g}" for g in AMINE} | {"epoxy+phenol", "epoxy+carboxylic"})
MAX_SITES = 6
MIN_SIMILARITY = 0.65


def _sites(mol: Chem.Mol, group_id: str) -> list[list[int]]:
    if group_id == ACID:
        return [[m[2]] for m in mol.GetSubstructMatches(Chem.MolFromSmarts(ACID_SMARTS))]
    from .crosslink import find_group_sites, load_functional_groups

    groups = [g for g in load_functional_groups() if g["id"] == group_id]
    hit = find_group_sites(mol, groups, False)
    return hit[0]["sites"] if hit else []


def _reacted_atom(mol: Chem.Mol, group_id: str, site: Sequence[int], ranks: Sequence[int]) -> tuple[int, int | None]:
    """（反應後接鏈的原子, 要斷開的環氧 O）。"""
    if group_id == EPOXIDE:
        o = next(i for i in site if mol.GetAtomWithIdx(i).GetAtomicNum() == 8)
        c = sorted((i for i in site if i != o), key=lambda i: (-mol.GetAtomWithIdx(i).GetTotalNumHs(), ranks[i]))
        return c[0], o
    if group_id.startswith("amine."):
        return next(i for i in site if mol.GetAtomWithIdx(i).GetAtomicNum() == 7), None
    return site[0], None  # 酚、羧酸：帶氫的 O


@lru_cache(maxsize=512)
def segment_units(smiles: str, group_id: str) -> tuple[str, ...]:
    """成分反應後的重複單元（兩個連接點）；位點少於 2 或多於 MAX_SITES 時回空的。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return ()
    mol = Chem.MolFromSmiles(Chem.MolToSmiles(mol, isomericSmiles=False))
    tagged = [(g, s) for g in (MIXED_AMINE_GROUPS if group_id == MIXED_AMINE else (group_id,)) for s in _sites(mol, g)]
    sites = [s for _, s in tagged]
    if not 2 <= len(sites) <= MAX_SITES:
        return ()
    ranks = list(Chem.CanonicalRankAtoms(mol))
    atoms = [_reacted_atom(mol, g, s, ranks) for g, s in tagged]
    out = set()
    for chain in combinations(range(len(atoms)), 2):
        w = Chem.RWMol(mol)
        for k, (a, o) in enumerate(atoms):
            if o is not None:
                w.RemoveBond(a, o)
            w.AddBond(a, w.AddAtom(Chem.Atom(0 if k in chain else 6)), Chem.BondType.SINGLE)
            if tagged[k][0].startswith("amine.primary"):
                w.AddBond(a, w.AddAtom(Chem.Atom(6)), Chem.BondType.SINGLE)
        m = w.GetMol()
        for a in m.GetAtoms():
            a.SetNoImplicit(False)
            a.SetNumExplicitHs(0)
        Chem.SanitizeMol(m)
        out.add(Chem.MolToSmiles(m))
    return tuple(sorted(out))


def _join(a: str, b: str) -> list[str]:
    """兩個單元相接；b 的兩種方向都列出。"""
    ma, mb = Chem.MolFromSmiles(a), Chem.MolFromSmiles(b)
    n = ma.GetNumAtoms()
    da = [x.GetIdx() for x in ma.GetAtoms() if x.GetAtomicNum() == 0]
    db = [x.GetIdx() + n for x in mb.GetAtoms() if x.GetAtomicNum() == 0]
    out = []
    for j in db:
        w = Chem.RWMol(Chem.CombineMols(ma, mb))
        i = da[1]
        w.AddBond(w.GetAtomWithIdx(i).GetNeighbors()[0].GetIdx(), w.GetAtomWithIdx(j).GetNeighbors()[0].GetIdx(), Chem.BondType.SINGLE)
        for x in sorted((i, j), reverse=True):
            w.RemoveAtom(x)
        m = w.GetMol()
        Chem.SanitizeMol(m)
        out.append(Chem.MolToSmiles(m))
    return out


@lru_cache(maxsize=512)
def pair_segment(epoxy: str, hardener: str, group_id: str) -> dict[str, Any] | None:
    """一個環氧＋一個硬化劑的鏈段：{tgK, similarity, mass, units}；接不成鏈段回 None。"""
    from . import tg_public

    joined = sorted({s for a in segment_units(epoxy, EPOXIDE) for b in segment_units(hardener, group_id) for s in _join(a, b)})
    preds = [p for p in (tg_public.predict(s) for s in joined) if p is not None]
    if not preds:
        return None
    return {"tgK": sum(p["tgK"] for p in preds) / len(preds), "similarity": max(p["similarity"] for p in preds),
            "mass": Descriptors.MolWt(Chem.MolFromSmiles(joined[0])), "units": joined}


def network_segment(epoxies: Sequence[Mapping[str, Any]], hardeners: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """epoxies：[{name, smiles, equivalents}]；hardeners 另有 groupId。回傳 {status, tgK, similarity, pairs} 或 {status: missing, reason}。"""
    pairs = []
    for e in epoxies:
        for h in hardeners:
            w = e["equivalents"] * h["equivalents"]
            if not w > 0:
                continue
            r = pair_segment(e["smiles"], h["smiles"], h["groupId"])
            if r is None:
                continue
            pairs.append({"epoxy": e["name"], "hardener": h["name"], **r, "weight": w * r["mass"]})
    if not pairs:
        return {"status": "missing", "reason": "環氧與硬化劑接不成鏈段（每分子的反應位點少於 2 個或多於 6 個）"}
    low = [p for p in pairs if p["similarity"] < MIN_SIMILARITY]
    if low:
        return {"status": "missing", "reason": f"公開資料中沒有夠相似的結構（{low[0]['epoxy']}＋{low[0]['hardener']}）"}
    total = sum(p["weight"] for p in pairs)
    return {"status": "predicted", "tgK": total / sum(p["weight"] / p["tgK"] for p in pairs), "similarity": min(p["similarity"] for p in pairs), "pairs": pairs}
