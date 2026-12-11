"""書的基團比對：同一結構不同 SMILES 寫法的處理（任務 P8-8 第一部分）。

問題：書的基團切分（tg、vm、dielectric、hsp 等模組）在「一個重複單元」上配對 SMARTS，`*` 不屬於任何基團，
所以跨過連接點的基團（例如尼龍寫成 `*NCCCCCC(*)=O` 時，醯胺 –NH–C(=O)– 被 `*` 切成兩半）配不到；
貪婪切分也依原子編號順序挑命中，起始原子不同時結果可能不同。

做法（不改任何核心模組，核心模組與 TypeScript 黃金檔逐位一致）：
1. 列出同一個重複單元的所有寫法：把兩個連接點接回成環狀主鏈，在主鏈上每一個非環單鍵切開、兩端補 `*`；
   全部轉成 RDKit 標準化 SMILES、去重、排序（只由結構決定，與輸入寫法無關）。小分子只有一種：標準化 SMILES。
2. 每種寫法各算一次，取「算得出 ＞ 基團數最少（不把基團切在連接點兩邊）＞ 標準化字串最小」的那一個
   （使用者 2026-12-11 決定採固定規則：不同寫法結果一定相同；原寫法把基團切開的結構，書的值會改變，見 P8-8 報告附錄）。
輸出另附 `bookWriting`：實際用來比對的 SMILES 與說明（基團的原子編號以該寫法為準）。

只依結構圖論處理，不依名稱、不為任何特定化合物寫分支（D53）。
"""

from __future__ import annotations

from typing import Any, Callable

from rdkit import Chem

BAD_STATUS = ("missing", "invalid", "unsupported", "partial", "error")
NOTE = "書的基團比對用同一重複單元的固定寫法（連接點不切開基團；結構相同，只是連接點位置不同）"


def default_score(r: Any) -> int:
    """1＝算得出；0＝算不出。"""
    return 0 if not isinstance(r, dict) or r.get("status") in BAD_STATUS else 1


def _dummies(mol: Chem.Mol) -> list[int]:
    return [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]


def rotations(smiles: str) -> list[str]:
    """同一重複單元的所有「切點」寫法（標準化 SMILES，排序、去重；含原切點的標準化寫法）。不是恰好兩個連接點時回傳 [標準化 SMILES]。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return []
    d = _dummies(mol)
    canon = Chem.MolToSmiles(mol)
    if len(d) != 2:
        return [canon]
    n1 = mol.GetAtomWithIdx(d[0]).GetNeighbors()
    n2 = mol.GetAtomWithIdx(d[1]).GetNeighbors()
    if len(n1) != 1 or len(n2) != 1:
        return [canon]
    b1 = mol.GetBondBetweenAtoms(d[0], n1[0].GetIdx())
    b2 = mol.GetBondBetweenAtoms(d[1], n2[0].GetIdx())
    if b1.GetBondType() != Chem.BondType.SINGLE or b2.GetBondType() != Chem.BondType.SINGLE:
        return [canon]
    a, b = n1[0].GetIdx(), n2[0].GetIdx()
    out = {canon}
    if a == b or mol.GetBondBetweenAtoms(a, b) is not None:
        return [canon]  # 主鏈只有一或兩個原子：沒有其他切點
    path = list(Chem.GetShortestPath(mol, a, b))
    # 環狀主鏈：去掉兩個 *，接上 a–b
    rw = Chem.RWMol(mol)
    for i in sorted(d, reverse=True):
        rw.RemoveAtom(i)
    # 移除 * 後編號往前移
    shift = lambda i: i - sum(1 for x in d if x < i)  # noqa: E731
    ra, rb = shift(a), shift(b)
    rpath = [shift(i) for i in path]
    rw.AddBond(ra, rb, Chem.BondType.SINGLE)
    ring_mol = rw.GetMol()
    try:
        Chem.SanitizeMol(ring_mol)
    except Exception:  # noqa: BLE001
        return [canon]
    for k in range(len(path) - 1):
        u, v = rpath[k], rpath[k + 1]
        bond = mol.GetBondBetweenAtoms(path[k], path[k + 1])
        if bond is None or bond.GetBondType() != Chem.BondType.SINGLE or bond.IsInRing():
            continue
        cut = Chem.RWMol(ring_mol)
        cut.RemoveBond(u, v)
        for end in (u, v):
            k = cut.AddAtom(Chem.Atom(0))
            cut.AddBond(end, k, Chem.BondType.SINGLE)
        m = cut.GetMol()
        try:
            Chem.SanitizeMol(m)
        except Exception:  # noqa: BLE001
            continue
        out.add(Chem.MolToSmiles(m))
    return sorted(out)


def default_groups(r: Any) -> int:
    g = r.get("groups") if isinstance(r, dict) else None
    return len(g) if isinstance(g, list) else 0


def with_rewrites(
    fn: Callable[..., Any], smiles: str, *args: Any, score: Callable[[Any], int] = default_score,
    groups: Callable[[Any], int] = default_groups, **kwargs: Any,
) -> Any:
    """fn(寫法, *args, **kwargs) 對同一結構的每一種寫法各算一次，依固定規則取一個（見模組說明）。"""
    writings = rotations(smiles) if isinstance(smiles, str) else []
    if not writings:
        return fn(smiles, *args, **kwargs)
    best: tuple[int, int, str] | None = None
    best_r: Any = None
    for w in writings:  # 已排序：同分時取字串最小者
        try:
            r = fn(w, *args, **kwargs)
        except Exception:  # noqa: BLE001
            continue
        key = (-score(r), groups(r), w)
        if best is None or key < best:
            best, best_r = key, r
    if best is None:
        return fn(smiles, *args, **kwargs)
    w = best[2]
    if isinstance(best_r, dict):
        out = {**best_r, "smiles": smiles}
        if w != smiles:
            out["bookWriting"] = {"smiles": w, "note": NOTE}
        return out
    return best_r
