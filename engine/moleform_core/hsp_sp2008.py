"""Stefanis–Panayiotou (2008) 基團貢獻的 Hansen 溶解度參數（任務 P8-9；DECISIONS D77）。

出處：Stefanis & Panayiotou, Int. J. Thermophys. 29 (2008) 568–585（docs/references/ 有原文），
式 24–28、Table 3–6（資料表 src/data/hsp_sp2008_groups.csv，看圖謄錄，每列標表號與頁碼）。

- 式 24–26：δ ＝ Σ Ni·Ci ＋ W·Σ Mj·Dj ＋ 常數（17.3231、7.3548、7.9793）；W：有二階基團為 1，沒有為 0。
- 式 25、26 只適用 δ > 3 MPa½；算出 δp 或 δhb 小於 3 時改用式 27、28（常數 2.7467、1.3720）與 Table 5、6。
- 總 δ ＝ √(δd² ＋ δp² ＋ δhb²)。

切分（自行撰寫的規則，D22）：一階基團依「切分優先序」逐一以 SMARTS 找不重疊的命中，每個重原子只屬於一個一階基團；
有重原子沒被任何一階基團涵蓋 → 這個結構算不出（回報缺哪些原子）。二階基團可重疊，依「計數方式」計數
（set＝不同原子組各算一次；first＝以第一個原子為準各算一次）。

缺值的處理（論文印「***」或表中沒有該基團）：
- 一階基團缺某個分量的值 → 該分量算不出；
- 二階基團缺某個分量的值 → 該分量用一階近似（W ＝ 0，論文的一階近似值），並註明；
- 低值式（27、28）需要的 Table 5、6 值缺 → 維持式 25、26 的值，並註明（論文說式 25、26 只適用 > 3）。
- 算出負值 → 取 0 並註明。

重複單元（恰好兩個 `*`）：建兩個以 H 封端的寡聚物（兩單元、三單元），每單元的基團數 ＝ 三單元 − 兩單元（端基相減抵銷），
再代入式 24–28（常數照加一次）。只依結構計算，不依名稱（D53）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from rdkit import Chem

from .csv_reader import parse_csv
from .tables import read_data_file

FILE = "hsp_sp2008_groups.csv"
COLUMNS = ["id", "表號", "頁", "階", "基團代號", "基團（論文寫法）", "切分優先序", "計數方式", "SMARTS", "δd", "δp", "δhb", "低δp", "低δhb",
           "論文例子", "正例 SMILES", "反例 SMILES", "SMARTS 出處", "出處", "review_status", "備註"]
CONST = {"d": 17.3231, "p": 7.3548, "hb": 7.9793}
CONST_LOW = {"p": 2.7467, "hb": 1.3720}
LOW_LIMIT = 3.0
MODEL = "Stefanis–Panayiotou 基團貢獻（Int. J. Thermophys. 29 (2008) 568–585，式 24–28，Table 3–6）"
SHORT = "SP2008 基團貢獻"
UNIT = "MPa^0.5"
COMPONENTS = ("d", "p", "hb")


class Sp2008TableError(Exception):
    def __init__(self, issues: list[str]):
        super().__init__("；".join(issues))
        self.issues = issues


@dataclass(frozen=True)
class Group:
    id: str
    table: str
    page: str
    order: int  # 1 或 2
    key: str
    name: str
    priority: int | None
    count_mode: str
    smarts: str
    values: dict[str, float | None]  # d、p、hb（Table 3、4）或 p、hb（Table 5、6，低值）
    positives: tuple[str, ...]
    negatives: tuple[str, ...]


def _num(text: str) -> float | None:
    t = text.strip()
    return None if t == "" else float(t)


@lru_cache(maxsize=1)
def load_groups() -> dict[str, tuple[Group, ...]]:
    """{"T3": 一階, "T4": 二階, "T5": 一階低值, "T6": 二階低值}。"""
    recs = parse_csv(read_data_file(FILE))
    if not recs or recs[0] != COLUMNS:
        raise Sp2008TableError([f"{FILE} 標題列與定義不一致"])
    issues: list[str] = []
    out: dict[str, list[Group]] = {"T3": [], "T4": [], "T5": [], "T6": []}
    for no, r in enumerate(recs[1:], start=2):
        if len(r) != len(COLUMNS):
            issues.append(f"{FILE} 第 {no} 列：欄數不對")
            continue
        row = dict(zip(COLUMNS, r))
        table = row["表號"]
        if not row["頁"].strip() or table not in ("Table 3", "Table 4", "Table 5", "Table 6"):
            issues.append(f"{FILE} 第 {no} 列：需要表號與頁碼")
            continue
        try:
            if table in ("Table 3", "Table 4"):
                vals = {"d": _num(row["δd"]), "p": _num(row["δp"]), "hb": _num(row["δhb"])}
            else:
                vals = {"p": _num(row["低δp"]), "hb": _num(row["低δhb"])}
        except ValueError:
            issues.append(f"{FILE} 第 {no} 列：數值格式錯誤")
            continue
        smarts = row["SMARTS"].strip()
        if table in ("Table 3", "Table 4"):
            if smarts == "" or Chem.MolFromSmarts(smarts) is None:
                issues.append(f"{FILE} 第 {no} 列：SMARTS 無法解析")
                continue
            if not row["正例 SMILES"].strip() or not row["反例 SMILES"].strip():
                issues.append(f"{FILE} 第 {no} 列：需要正例與反例（D22）")
        g = Group(
            id=row["id"], table=table, page=row["頁"], order=1 if row["階"] == "一階" else 2, key=row["基團代號"], name=row["基團（論文寫法）"],
            priority=int(row["切分優先序"]) if row["切分優先序"].strip() else None, count_mode=row["計數方式"] or "set", smarts=smarts, values=vals,
            positives=tuple(s for s in row["正例 SMILES"].split("；") if s), negatives=tuple(s for s in row["反例 SMILES"].split("；") if s),
        )  # fmt: skip
        out[{"Table 3": "T3", "Table 4": "T4", "Table 5": "T5", "Table 6": "T6"}[table]].append(g)
    if any(g.priority is None for g in out["T3"]):
        issues.append(f"{FILE}：Table 3 每列都要有切分優先序")
    if issues:
        raise Sp2008TableError(issues)
    out["T3"].sort(key=lambda g: g.priority or 0)
    return {k: tuple(v) for k, v in out.items()}


@lru_cache(maxsize=256)
def _pattern(smarts: str) -> Chem.Mol:
    return Chem.MolFromSmarts(smarts)


# ---------------------------------------------------------------- 切分


def fragment(mol: Chem.Mol) -> dict[str, Any]:
    """一個（不含 `*` 的）分子 → {first: {代號: 個數}, second: {代號: 個數}, uncovered: [原子編號]}。"""
    groups = load_groups()
    heavy = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    used: set[int] = set()
    first: dict[str, int] = {}
    for g in groups["T3"]:
        for match in mol.GetSubstructMatches(_pattern(g.smarts), uniquify=True, maxMatches=100000):
            atoms = set(match)
            if atoms & used:
                continue
            used |= atoms
            first[g.key] = first.get(g.key, 0) + 1
    second: dict[str, int] = {}
    for g in groups["T4"]:
        matches = mol.GetSubstructMatches(_pattern(g.smarts), uniquify=True, maxMatches=100000)
        n = len({m[0] for m in matches}) if g.count_mode == "first" else len({frozenset(m) for m in matches})
        if n:
            second[g.key] = n
    return {"first": first, "second": second, "uncovered": [i for i in heavy if i not in used]}


def _oligomer(unit: Chem.Mol, n: int) -> Chem.Mol:
    from .descriptors import build_oligomer

    return build_oligomer(unit, n)[0]


def _in_atom_order(mol: Chem.Mol, counts: dict[str, int], table: tuple[Group, ...]) -> dict[str, int]:
    """基團依「在這個寫法中出現的最小原子索引」排序（任務 P8-38 第 9 點：說明文字的順序固定，不隨引擎啟動變）。
    在寫法裡找不到（只在連接多個單元時才形成）的基團排在最後，彼此依代號排序。"""
    first_atom: dict[str, int] = {}
    for g in table:
        if g.key not in counts:
            continue
        lows = [min(m) for m in mol.GetSubstructMatches(_pattern(g.smarts), uniquify=True, maxMatches=100000) if all(mol.GetAtomWithIdx(a).GetAtomicNum() != 0 for a in m)]
        if lows:
            first_atom[g.key] = min(lows)
    return {k: counts[k] for k in sorted(counts, key=lambda k: (first_atom.get(k, 1 << 30), k))}


def counts_for(smiles: str) -> dict[str, Any]:
    """小分子：整個分子的基團數；重複單元（兩個 *）：三單元 − 兩單元。ValueError：結構無法解析。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit 無法解析這個 SMILES")
    nd = sum(1 for a in mol.GetAtoms() if a.GetAtomicNum() == 0)
    tables = load_groups()
    if nd == 0:
        f = fragment(mol)
        f = {**f, "first": _in_atom_order(mol, f["first"], tables["T3"]), "second": _in_atom_order(mol, f["second"], tables["T4"])}
        return {**f, "kind": "molecule", "uncoveredText": _uncovered_text(mol, f["uncovered"])}
    if nd != 2:
        raise ValueError("重複單元需要恰好兩個連接點 *")
    di, tri = _oligomer(mol, 2), _oligomer(mol, 3)
    fd, ft = fragment(di), fragment(tri)
    keys1 = set(fd["first"]) | set(ft["first"])
    keys2 = set(fd["second"]) | set(ft["second"])
    first = {k: ft["first"].get(k, 0) - fd["first"].get(k, 0) for k in keys1}
    second = {k: ft["second"].get(k, 0) - fd["second"].get(k, 0) for k in keys2}
    unc = ft["uncovered"] or fd["uncovered"]
    return {
        "first": _in_atom_order(mol, {k: v for k, v in first.items() if v != 0}, tables["T3"]),
        "second": _in_atom_order(mol, {k: v for k, v in second.items() if v != 0}, tables["T4"]),
        "uncovered": unc, "kind": "repeat-unit", "uncoveredText": _uncovered_text(tri if ft["uncovered"] else di, unc),
    }  # fmt: skip


def _uncovered_text(mol: Chem.Mol, idx: list[int]) -> str:
    if not idx:
        return ""
    elems: dict[str, int] = {}
    for i in idx:
        a = mol.GetAtomWithIdx(i)
        sym = a.GetSymbol() + ("（芳香）" if a.GetIsAromatic() else "")
        elems[sym] = elems.get(sym, 0) + 1
    return "、".join(f"{k} × {v}" for k, v in elems.items())


# ---------------------------------------------------------------- 計算


def _sum(counts: dict[str, int], table: tuple[Group, ...], comp: str) -> tuple[float, list[str]]:
    """Σ 個數 × 值；回傳 (和, 缺值的基團名稱)。"""
    by_key = {g.key: g for g in table}
    total = 0.0
    lacking: list[str] = []
    for k, n in counts.items():
        g = by_key.get(k)
        v = None if g is None else g.values.get(comp)
        if v is None:
            lacking.append(g.name if g is not None else k)
            continue
        total += n * v
    return total, lacking


def _name(key: str, table: tuple[Group, ...]) -> str:
    for g in table:
        if g.key == key:
            return g.name
    return key


def compute(smiles: str) -> dict[str, Any]:
    """δd、δp、δhb、總 δ（MPa½）。status：ok（三個分量都有）／partial／missing（結構有原子不屬於任何一階基團）。"""
    t = load_groups()
    c = counts_for(smiles)
    base = {"model": MODEL, "short": SHORT, "kind": c["kind"], "first": c["first"], "second": c["second"]}
    if c["uncovered"]:
        return {**base, "status": "missing", "values": {k: None for k in (*COMPONENTS, "total")},
                "reason": f"SP2008 的一階基團沒有涵蓋這些原子：{c['uncoveredText']}", "notes": []}  # fmt: skip
    w = 1 if c["second"] else 0
    values: dict[str, float | None] = {}
    notes: list[str] = []
    reasons: dict[str, str] = {}
    eq: dict[str, str] = {}
    for comp in COMPONENTS:
        s1, lack1 = _sum(c["first"], t["T3"], comp)
        if lack1:
            values[comp] = None
            reasons[comp] = f"Table 3 沒有這些一階基團的 δ{comp} 值（論文印 ***）：{'、'.join(dict.fromkeys(lack1))}"
            continue
        s2, lack2 = _sum(c["second"], t["T4"], comp) if w else (0.0, [])
        ww = w
        if lack2:
            ww = 0
            notes.append(f"δ{comp}：Table 4 沒有二階基團「{'、'.join(dict.fromkeys(lack2))}」的值，改用一階近似（W ＝ 0）")
        v = s1 + ww * s2 + CONST[comp]
        eq[comp] = {"d": "式 24", "p": "式 25", "hb": "式 26"}[comp] + ("（W ＝ 1）" if ww else "（W ＝ 0）")
        if comp in ("p", "hb") and v < LOW_LIMIT:
            l1, llack1 = _sum(c["first"], t["T5"], comp)
            l2, llack2 = _sum(c["second"], t["T6"], comp) if w else (0.0, [])
            if llack1:
                notes.append(f"δ{comp} 算出 {v:.2f} < 3，但 Table 5 沒有「{'、'.join(dict.fromkeys(llack1))}」的低值，維持{eq[comp]}的值（論文說該式只適用 > 3）")
            else:
                lw = w
                if llack2:
                    lw = 0
                    notes.append(f"δ{comp} 低值式：Table 6 沒有二階基團「{'、'.join(dict.fromkeys(llack2))}」的值，改用一階近似（W ＝ 0）")
                v = l1 + lw * l2 + CONST_LOW[comp]
                eq[comp] = ("式 27" if comp == "p" else "式 28") + ("（W ＝ 1）" if lw else "（W ＝ 0）") + "，因式 25／26 算出小於 3"
        if v < 0:
            notes.append(f"δ{comp} 算出負值（{v:.2f}），取 0")
            v = 0.0
        values[comp] = v
    if all(values[k] is not None for k in COMPONENTS):
        values["total"] = math.sqrt(sum(values[k] ** 2 for k in COMPONENTS))  # type: ignore[operator]
        status = "ok"
    else:
        values["total"] = None
        status = "partial"
    detail = "、".join(f"{_name(k, t['T3'])} × {n}" for k, n in c["first"].items())
    detail2 = "、".join(f"{_name(k, t['T4'])} × {n}" for k, n in c["second"].items())
    return {
        **base, "status": status, "values": values, "W": w, "equations": eq, "notes": notes, "reasons": reasons,
        "groupsText": f"一階：{detail}" + (f"；二階：{detail2}" if detail2 else "；二階：無（W ＝ 0）") + ("（每單元 ＝ 三單元 − 兩單元）" if c["kind"] == "repeat-unit" else ""),
    }  # fmt: skip
