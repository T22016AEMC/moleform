"""重複單元切點工具（任務 P8-38）：同一聚合物換重複單元的寫法，基團法的結果必須相同。

問題：基團比對只看畫出來的那一段，重複單元若剛好從基團中間切開（–COO–、–CONH–、–OCOO– 等），基團會被拆成別的東西。

做法：
1. `all_cuts(smiles)`：只處理恰好兩個連接點（`*`）的結構。主鏈 ＝ 兩個連接點之間的最短路徑；把兩個連接點拿掉、
   它們的鄰接原子用單鍵相連（接成環），再對主鏈上每個「不在環內的單鍵」切開、兩端各接一個 `*`。
   原寫法一定包含在內（原字串，不改寫）；解析失敗的略過；以 canonical SMILES 去重。保留每個非連接點原子對應到原寫法的原子索引。
2. `best_cut(smiles, fn)`：對每個切法執行該物性的基團切分 `fn`，在 status 為 ok 的結果中依序取
   基團數最少 ＞ Σ（各基團原子數²）最大 ＞ canonical SMILES 字典順序最小。全部都不是 ok 時回傳原寫法的結果（缺值原因不變）。
3. 依 canonical SMILES 快取（每個物性各自的 `key` 一組）。

輸出：`smiles` 仍是使用者的寫法；基團的 `atoms` 索引換回原寫法。
只依結構圖論處理，不依名稱、不為任何特定化合物寫分支（D53）。
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable, Hashable

from rdkit import Chem


@dataclass(frozen=True)
class Cut:
    smiles: str
    """交給基團切分的 SMILES（原寫法為使用者的原字串；其他為 canonical SMILES）"""
    canonical: str
    """去重與同分排序用的 canonical SMILES"""
    index_map: tuple[int | None, ...]
    """此寫法的原子索引（以 `Chem.MolFromSmiles(smiles)` 為準）→ 原寫法的原子索引；連接點為 None"""


def _canonical(mol: Chem.Mol) -> str:
    return Chem.MolToSmiles(mol)


def all_cuts(smiles: str) -> list[Cut]:
    """同一重複單元的所有切法。原寫法排第一；不是恰好兩個連接點、或解析失敗時只回傳原寫法。"""
    mol = Chem.MolFromSmiles(smiles) if isinstance(smiles, str) else None
    if mol is None:
        return [Cut(smiles, smiles, ())]
    identity: tuple[int | None, ...] = tuple(None if a.GetAtomicNum() == 0 else a.GetIdx() for a in mol.GetAtoms())
    original = Cut(smiles, _canonical(mol), identity)
    dummies = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]
    if len(dummies) != 2:
        return [original]
    d1, d2 = dummies
    n1 = list(mol.GetAtomWithIdx(d1).GetNeighbors())
    n2 = list(mol.GetAtomWithIdx(d2).GetNeighbors())
    if len(n1) != 1 or len(n2) != 1:
        return [original]
    b1 = mol.GetBondBetweenAtoms(d1, n1[0].GetIdx())
    b2 = mol.GetBondBetweenAtoms(d2, n2[0].GetIdx())
    if b1.GetBondType() != Chem.BondType.SINGLE or b2.GetBondType() != Chem.BondType.SINGLE:
        return [original]
    a, b = n1[0].GetIdx(), n2[0].GetIdx()
    if a == b or mol.GetBondBetweenAtoms(a, b) is not None:
        return [original]  # 主鏈只有一或兩個原子：沒有其他切點
    path = list(Chem.GetShortestPath(mol, a, b))
    # 環狀主鏈：去掉兩個連接點，接上 a–b（單鍵）
    ring = Chem.RWMol(mol)
    try:
        Chem.Kekulize(ring, clearAromaticFlags=True)  # 接成環後芳香性要重新判定；留著舊旗標會讓 RDKit 以為「非環原子是芳香的」
    except Exception:  # noqa: BLE001
        return [original]
    kept = [i for i in range(mol.GetNumAtoms()) if i not in (d1, d2)]
    new_of = {old: new for new, old in enumerate(kept)}
    for i in sorted((d1, d2), reverse=True):
        ring.RemoveAtom(i)
    ring.AddBond(new_of[a], new_of[b], Chem.BondType.SINGLE)
    for old, new in new_of.items():
        ring.GetAtomWithIdx(new).SetIntProp("_cutOrig", old)
        ring.GetAtomWithIdx(new).SetAtomMapNum(0)
    ring_mol = ring.GetMol()  # 保持 Kekulé 形式、不先 sanitize：接成環後的假環可能被判成芳香，切開後會留下錯誤的芳香旗標
    seen = {original.canonical}
    cuts = [original]
    for k in range(len(path) - 1):
        bond = mol.GetBondBetweenAtoms(path[k], path[k + 1])
        if bond is None or bond.GetBondType() != Chem.BondType.SINGLE or bond.IsInRing():
            continue
        u, v = new_of[path[k]], new_of[path[k + 1]]
        rw = Chem.RWMol(ring_mol)
        rw.RemoveBond(u, v)
        for end in (u, v):
            star = rw.AddAtom(Chem.Atom(0))
            rw.AddBond(end, star, Chem.BondType.SINGLE)
        m = rw.GetMol()
        try:
            Chem.SanitizeMol(m)
        except Exception:  # noqa: BLE001
            continue
        text = Chem.MolToSmiles(m)
        if text in seen:
            continue
        parsed = Chem.MolFromSmiles(text)
        if parsed is None:
            continue
        order = [int(x) for x in m.GetProp("_smilesAtomOutputOrder").strip("[]").replace(" ", "").split(",") if x != ""] if m.HasProp("_smilesAtomOutputOrder") else []
        if len(order) != parsed.GetNumAtoms():
            continue
        index_map: list[int | None] = []
        ok = True
        for j, src in enumerate(order):
            atom = m.GetAtomWithIdx(src)
            if atom.GetAtomicNum() == 0:
                index_map.append(None)
            elif atom.HasProp("_cutOrig") and parsed.GetAtomWithIdx(j).GetAtomicNum() == atom.GetAtomicNum():
                index_map.append(atom.GetIntProp("_cutOrig"))
            else:
                ok = False
                break
        if not ok:
            continue
        seen.add(text)
        cuts.append(Cut(text, text, tuple(index_map)))
    return cuts


def _has_double(atom: Chem.Atom, symbols: tuple[int, ...]) -> bool:
    for bond in atom.GetBonds():
        if bond.GetBondType() == Chem.BondType.DOUBLE and bond.GetOtherAtom(atom).GetAtomicNum() in symbols:
            return True
    return False


def splits_functional_group(smiles: str) -> bool:
    """這種寫法的切點是否拆開官能基（任務 P8-38 補充決定，只給 VW 用）：兩個連接點的鄰接原子，
    一端是帶 =O 或 =S 的 C、S、P，另一端是 N、O、S（後者自己不帶 =O 或 =S）。不是恰好兩個連接點、解析失敗時為 False。"""
    mol = Chem.MolFromSmiles(smiles) if isinstance(smiles, str) else None
    if mol is None:
        return False
    ends = []
    for atom in mol.GetAtoms():
        if atom.GetAtomicNum() == 0:
            near = list(atom.GetNeighbors())
            if len(near) != 1:
                return False
            ends.append(near[0])
    if len(ends) != 2:
        return False
    for x, y in ((ends[0], ends[1]), (ends[1], ends[0])):
        if x.GetAtomicNum() in (6, 15, 16) and _has_double(x, (8, 16)) and y.GetAtomicNum() in (7, 8, 16) and not _has_double(y, (8, 16)):
            return True
    return False


def is_ok(result: Any) -> bool:
    return isinstance(result, dict) and result.get("status") == "ok"


def _score(result: dict[str, Any]) -> tuple[int, ...]:
    groups = result.get("groups") or []
    squares = 0
    for g in groups:  # 明確迴圈，不用內建 sum（與其他基團模組一致）
        squares += len(g.get("atoms") or []) ** 2
    return len(groups), -squares


def remap_result(result: dict[str, Any], cut: Cut, smiles: str) -> dict[str, Any]:
    """把某切法算出的結果換回使用者的寫法：`smiles` 與基團的 `atoms` 索引（原寫法本身只確保 smiles）。"""
    out = copy.deepcopy(result)
    if "smiles" in out:
        out["smiles"] = smiles
    if cut.smiles == smiles:
        return out
    def back(i: int) -> int:
        return cut.index_map[i] if i < len(cut.index_map) and cut.index_map[i] is not None else i

    groups = out.get("groups")
    if isinstance(groups, list):
        for g in groups:
            atoms = g.get("atoms")
            if isinstance(atoms, list):  # 一個基團的原子索引，或（同一種基團出現多次）每次出現的原子索引
                g["atoms"] = [[back(i) for i in x] if isinstance(x, list) else back(x) for x in atoms]

        def first_atom(g: dict[str, Any]) -> int:
            flat = [i for x in (g.get("atoms") or []) for i in (x if isinstance(x, list) else [x])]
            return min(flat) if flat else 1 << 30

        groups.sort(key=first_atom)  # 基團順序：依使用者寫法中的最小原子索引（穩定排序）
    return out


def rows_key(rows: Any, *extra: Hashable) -> Hashable | None:
    """快取用的基團表識別：沒給（預設表）為 None，否則為內容的雜湊；表的內容不可雜湊時回傳 NO_CACHE。extra 一併納入。"""
    try:
        return (None if rows is None else hash(tuple(rows)), *extra)
    except TypeError:
        return NO_CACHE


NO_CACHE = object()
_CACHE: dict[tuple[Hashable, str], Any] = {}
_CACHE_MAX = 20000


def best_cut(
    smiles: str,
    fn: Callable[[str], Any],
    *,
    key: Hashable | None = None,
    remap: Callable[[dict[str, Any], Cut, str], dict[str, Any]] = remap_result,
    score: Callable[[dict[str, Any]], tuple[int, ...]] = _score,
    penalty: Callable[[Cut], int] | None = None,
) -> Any:
    """對每個切法各算一次 fn，依規則取一個（見模組說明），結果換回使用者的寫法。

    key：這個 fn（物性與基團表）的快取識別；None 不快取。快取的單位是「某物性對某個切法字串的結果」。
    penalty：排在 score 之前的最優先條件（越小越好），例如 VW 的「沒有拆開官能基」；不給就沒有這一項。
    """

    def run(text: str) -> Any:
        if key is None or key is NO_CACHE:
            return fn(text)
        k = (key, text)
        if k not in _CACHE:
            if len(_CACHE) >= _CACHE_MAX:
                _CACHE.clear()
            _CACHE[k] = fn(text)
        return _CACHE[k]

    cuts = all_cuts(smiles)
    original = run(smiles)  # 原寫法：例外照常往外拋（例如空字串）
    best: tuple[tuple[tuple[int, ...], str], Cut, Any] | None = None
    for cut in cuts:
        if cut.smiles == smiles:
            r = original
        else:
            try:
                r = run(cut.smiles)
            except Exception:  # noqa: BLE001 - 其他切法算不出就略過
                continue
        if not is_ok(r):
            continue
        rank = ((penalty(cut), *score(r)) if penalty is not None else score(r), cut.canonical)
        if best is None or rank < best[0]:
            best = (rank, cut, r)
    if best is None:
        return remap_result(original, cuts[0], smiles) if isinstance(original, dict) else original
    return remap(best[2], best[1], smiles)
