"""任務 P8-13：小分子介電常數的片段式 Kirkwood–Fröhlich 模型（Bouteloup & Mathieu 2019）。

出處：R. Bouteloup, D. Mathieu, Phys. Chem. Chem. Phys. 2019（DOI 10.1039/C9CP01704F）。
- 正文式 1：(εr − ε∞)(2εr + ε∞) ÷ [εr(2 + ε∞)²] ＝ N_A ÷ (9 ε0 kB T) × gμ² ÷ Vm，ε∞ ＝ nD²；
  式 2–4：gμ² ＝ Σ (gμ²)_i（對極性片段 i 加成）；
  式 5：(gμ²)_i ＝ (gμ²)⁰_i (1 + δ_i)；式 6：六種片段的 (gμ²)⁰_i ＝ A_i × N_H(R1) + B_i；
  式 7：δ_i ＝ T_i ÷ (N − 1) × Σ_{j≠i} exp[−(t_ij − 1) ÷ t0]，全域參數 t0 ＝ 1.7（正文 4.4 節）。
- 片段參數：補充資料 Table S2（(gμ²)⁰_i）、Table S3（A_i、B_i）、Table S4（T_i），謄錄成 dielectric_fragments_bouteloup2019.csv。
- 片段切法（正文 4.1 節）：切斷所有 C–X 單鍵，其中 C 是 sp3 碳、X 是另一個 sp3 碳或芳香碳；只看含雜原子的片段；
  兩個連接原子在同一個環上的二價片段標為「環」。t_ij ＝ 兩個片段之間最少隔了幾個被切斷的 C–C 鍵（Fig. 5 的 N_CC）。

本模組只做「由結構與已知的 Vm、nD 算 εr」：
- 沒有極性片段（沒有含雜原子的片段）：εr ＝ nD²（式 1 的 gμ² ＝ 0 特例，正文第 2 節）。
- 任一極性片段不在片段表內：算不出（回報未涵蓋的片段），不猜、不用別的片段代替。
- 溫度：式 1 的 T 取 298.15 K（正文資料集的範圍是 25 ± 75 °C；本程式其他介電文獻值也取最接近 25 °C 的值）。
- Vm、nD 由呼叫端提供（MoleForm 的文獻值優先於估算值）。

只依結構計算，不依名稱、不為任何化合物寫分支（D53）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from rdkit import Chem

from .csv_reader import parse_csv
from .tables import TableDataError, read_data_file

FILE = "dielectric_fragments_bouteloup2019.csv"
COLUMNS = [
    "id", "片段", "參數", "表號", "頁", "g0（D²）", "A（D²）", "B（D²）", "Ti", "TR", "TE", "環", "SMARTS", "Figure S1 寫法", "SMARTS 出處", "正例", "反例", "備註",
    "review_status",
]  # fmt: skip
MODEL_NAME = "Bouteloup & Mathieu 2019 片段式 Kirkwood–Fröhlich 模型（PCCP，DOI 10.1039/C9CP01704F，式 1–7）"
T0 = 1.7  # 正文 4.4 節：t0 的最佳值
TEMPERATURE_K = 298.15
# 物理常數（CODATA 2018 精確值／推薦值；1 D ＝ 1e-21/c C·m）
N_A = 6.02214076e23
K_B = 1.380649e-23
EPS_0 = 8.8541878128e-12
DEBYE = 3.33564095198152e-30


# ---------------------------------------------------------------- 片段表


@dataclass(frozen=True)
class FragmentDef:
    id: str
    name: str
    smarts: str
    ring: str  # ""＝不檢查（芳香環片段）、"否"、"是"、"五員環"
    g0: float | None
    a: float | None
    b: float | None
    t: float | None
    pattern: Any = field(compare=False, hash=False, default=None, repr=False)

    @property
    def kind(self) -> str:
        return "ab" if self.a is not None else "g0"


def _num(s: str) -> float | None:
    return None if s == "" else float(s)


@lru_cache(maxsize=1)
def load_fragments() -> tuple[FragmentDef, ...]:
    """片段表 → 片段定義（g0 或 A、B 的列提供 SMARTS；T 的列依 id 併入）。格式問題拋 TableDataError（D22）。"""
    recs = parse_csv(read_data_file(FILE))
    issues: list[dict[str, Any]] = []
    if not recs or recs[0] != COLUMNS:
        raise TableDataError([{"file": FILE, "row": 1, "column": None, "message": "標題列與定義不一致"}])
    base: dict[str, dict[str, Any]] = {}
    ts: dict[str, float] = {}
    for i, r in enumerate(recs[1:], start=2):
        if len(r) != len(COLUMNS):
            issues.append({"file": FILE, "row": i, "column": None, "message": f"欄位數應為 {len(COLUMNS)}，實際為 {len(r)}"})
            continue
        d = dict(zip(COLUMNS, r))
        if d["參數"] == "T":
            if d["id"] in ts or d["Ti"] == "":
                issues.append({"file": FILE, "row": i, "column": "Ti", "message": "T 列重複或沒有值"})
            else:
                ts[d["id"]] = float(d["Ti"])
        elif d["參數"] in ("g0", "AB"):
            if d["id"] in base:
                issues.append({"file": FILE, "row": i, "column": "id", "message": "id 重複"})
                continue
            if d["SMARTS"] == "" or d["review_status"] not in ("pending", "approved"):
                issues.append({"file": FILE, "row": i, "column": "SMARTS", "message": "缺 SMARTS 或 review_status 不合法"})
                continue
            base[d["id"]] = d
        else:
            issues.append({"file": FILE, "row": i, "column": "參數", "message": "參數只能是 g0、AB、T"})
    out: list[FragmentDef] = []
    for fid, d in base.items():
        patt = Chem.MolFromSmarts(d["SMARTS"])
        if patt is None:
            issues.append({"file": FILE, "row": None, "column": "SMARTS", "message": f"{fid} 的 SMARTS 無法解析"})
            continue
        if d["參數"] == "g0":
            if d["g0（D²）"] == "":
                issues.append({"file": FILE, "row": None, "column": "g0（D²）", "message": f"{fid} 缺 g0（D²）；看不清的值留空列出，不得猜"})
                continue
        elif d["A（D²）"] == "" or d["B（D²）"] == "":
            issues.append({"file": FILE, "row": None, "column": "A、B", "message": f"{fid} 缺 A 或 B；看不清的值留空列出，不得猜"})
            continue
        out.append(FragmentDef(fid, d["片段"], d["SMARTS"], d["環"], _num(d["g0（D²）"]), _num(d["A（D²）"]), _num(d["B（D²）"]), ts.get(fid), patt))
    unknown = set(ts) - set(base)
    if unknown:
        issues.append({"file": FILE, "row": None, "column": "id", "message": f"T 列的片段 id 不在片段表內：{sorted(unknown)}"})
    if issues:
        raise TableDataError(issues)
    return tuple(out)


def blank_parameters() -> list[str]:
    """片段表中留空（看不清、尚未謄錄）的參數；本表謄錄完整時為空。"""
    out: list[str] = []
    for r in parse_csv(read_data_file(FILE))[1:]:
        d = dict(zip(COLUMNS, r))
        need = {"g0": ["g0（D²）"], "AB": ["A（D²）", "B（D²）"], "T": ["Ti"]}[d["參數"]]
        out += [f"{d['id']} {d['片段']} {k}" for k in need if d[k] == ""]
    return out


# ---------------------------------------------------------------- 切片段


def _is_sp3_carbon(a: Chem.Atom) -> bool:
    return a.GetAtomicNum() == 6 and not a.GetIsAromatic() and a.GetTotalDegree() == 4


def _is_aromatic_carbon(a: Chem.Atom) -> bool:
    return a.GetAtomicNum() == 6 and a.GetIsAromatic()


def _is_cut(b: Chem.Bond) -> bool:
    """C–X 單鍵，C 是 sp3 碳、X 是另一個 sp3 碳或芳香碳（正文 4.1 節步驟 1）。"""
    if b.GetBondType() != Chem.BondType.SINGLE or b.GetIsAromatic():
        return False
    x, y = b.GetBeginAtom(), b.GetEndAtom()
    return (_is_sp3_carbon(x) and (_is_sp3_carbon(y) or _is_aromatic_carbon(y))) or (_is_sp3_carbon(y) and _is_aromatic_carbon(x))


@dataclass
class Piece:
    atoms: frozenset[int]
    polar: bool  # 含雜原子（正文 4.1 節步驟 2）
    cyclic: bool = False
    fragment_id: str | None = None
    name: str | None = None
    r1: int | None = None  # N_H(R1) 用的 R1 原子序


def split_pieces(mol: Chem.Mol) -> tuple[list[Piece], list[tuple[int, int]], list[int]]:
    """（各片段, 被切斷的鍵對應的（片段 i, 片段 j）, 每個原子所屬片段序）。"""
    n = mol.GetNumAtoms()
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    cuts: list[tuple[int, int]] = []
    for b in mol.GetBonds():
        i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        if _is_cut(b):
            cuts.append((i, j))
        else:
            parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    pieces: list[Piece] = []
    owner = [0] * n
    for atoms in groups.values():
        k = len(pieces)
        for a in atoms:
            owner[a] = k
        polar = any(mol.GetAtomWithIdx(a).GetAtomicNum() not in (1, 6) for a in atoms)
        pieces.append(Piece(frozenset(atoms), polar))
    edges = [(owner[i], owner[j]) for i, j in cuts]
    return pieces, edges, owner


def _is_cyclic(mol: Chem.Mol, atoms: frozenset[int]) -> tuple[bool, list[int]]:
    """核心原子（非 sp3 碳、非芳香）有落在環內者，片段為「環」。回傳（是否環, 環內的核心原子）。"""
    ri = mol.GetRingInfo()
    core = [a for a in atoms if not _is_sp3_carbon(mol.GetAtomWithIdx(a)) and not mol.GetAtomWithIdx(a).GetIsAromatic() and mol.GetAtomWithIdx(a).GetAtomicNum() != 1]
    in_ring = [a for a in core if ri.NumAtomRings(a) > 0]
    return bool(in_ring), in_ring


def _ring_ok(mol: Chem.Mol, d: FragmentDef, cyclic: bool, in_ring: list[int]) -> bool:
    if d.ring == "":
        return True
    if d.ring == "否":
        return not cyclic
    if not cyclic:
        return False
    if d.ring == "是":
        return True
    # 五員環：環內的核心原子都在同一個五員環內
    return any(len(r) == 5 and all(a in r for a in in_ring) for r in mol.GetRingInfo().AtomRings())


def classify_piece(mol: Chem.Mol, piece: Piece, defs: tuple[FragmentDef, ...]) -> list[FragmentDef]:
    """片段符合哪些片段表的列（整個片段的原子集合要與 SMARTS 命中的原子集合相同，不是子結構命中）。"""
    cyclic, in_ring = _is_cyclic(mol, piece.atoms)
    hits: list[FragmentDef] = []
    for d in defs:
        if not _ring_ok(mol, d, cyclic, in_ring):
            continue
        for m in mol.GetSubstructMatches(d.pattern, uniquify=False, maxMatches=200):
            if frozenset(m) == piece.atoms:
                hits.append(d)
                break
    piece.cyclic = cyclic
    return hits


def _t_between(n_pieces: int, edges: list[tuple[int, int]], source: int) -> list[float]:
    """片段 source 到各片段，最少隔了幾個被切斷的 C–C 鍵（廣度優先）；到不了為 inf。"""
    adj: list[list[int]] = [[] for _ in range(n_pieces)]
    for a, b in edges:
        if a != b:
            adj[a].append(b)
            adj[b].append(a)
    dist = [math.inf] * n_pieces
    dist[source] = 0
    queue = [source]
    for u in queue:
        for v in adj[u]:
            if dist[v] == math.inf:
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist


# ---------------------------------------------------------------- 分析與計算


def analyze(smiles: str) -> dict[str, Any]:
    """依結構切片段並查表。status：
    invalid（無法解析、含多個分子或連接點）／nonpolar（沒有極性片段）／unsupported（有片段不在表內，unmatched 列出）／ok。"""
    if not isinstance(smiles, str) or smiles.strip() == "" or "*" in smiles:
        return {"status": "invalid", "message": "沒有結構，或含聚合物連接點（*）"}
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return {"status": "invalid", "message": "RDKit 無法解析這個 SMILES"}
    if len(Chem.GetMolFrags(mol)) > 1:
        return {"status": "invalid", "message": "含多個分子（以 . 分隔）"}
    defs = load_fragments()
    pieces, edges, _owner = split_pieces(mol)
    polar_idx = [k for k, p in enumerate(pieces) if p.polar]
    if not polar_idx:
        return {"status": "nonpolar", "smiles": smiles, "fragments": [], "unmatched": []}
    unmatched: list[dict[str, Any]] = []
    for k in polar_idx:
        p = pieces[k]
        hits = classify_piece(mol, p, defs)
        frag_smiles = Chem.MolFragmentToSmiles(mol, atomsToUse=sorted(p.atoms), canonical=True)
        if len(hits) == 1:
            p.fragment_id, p.name = hits[0].id, hits[0].name
        elif len(hits) == 0:
            unmatched.append({"smiles": frag_smiles, "reason": "不在片段表內（Table S2、S3 沒有這個極性片段）"})
        else:
            unmatched.append({"smiles": frag_smiles, "reason": "符合多列片段（" + "、".join(h.id for h in hits) + "），無法判定"})
    if unmatched:
        return {"status": "unsupported", "smiles": smiles, "fragments": [], "unmatched": unmatched}
    by_id = {d.id: d for d in defs}
    n_polar = len(polar_idx)
    frags: list[dict[str, Any]] = []
    dists = {k: _t_between(len(pieces), edges, k) for k in polar_idx}
    for k in polar_idx:
        p = pieces[k]
        d = by_id[p.fragment_id]  # type: ignore[index]
        if d.kind == "ab":
            # R1 ＝ SMARTS 第一個原子（與鹵素或 N 直接相連的 sp3 碳）；氫數取該碳的總氫數
            r1 = None
            for m in mol.GetSubstructMatches(d.pattern, uniquify=False, maxMatches=200):
                if frozenset(m) == p.atoms:
                    r1 = m[0]
                    break
            nh = mol.GetAtomWithIdx(r1).GetTotalNumHs()  # type: ignore[arg-type]
            g0 = d.a * nh + d.b  # type: ignore[operator]
            basis = f"A×N_H(R1)＋B ＝ {d.a:g}×{nh}＋{d.b:g}"
        else:
            nh = None
            g0 = d.g0  # type: ignore[assignment]
            basis = f"g0 ＝ {d.g0:g}"
        delta = 0.0
        if d.t is not None and n_polar > 1:
            s = 0.0
            for j in polar_idx:
                if j != k:
                    s = s + math.exp(-(dists[k][j] - 1.0) / T0)
            delta = d.t / (n_polar - 1) * s
        frags.append({"id": d.id, "name": d.name, "g0": g0, "nH": nh, "delta": delta, "gmu2": g0 * (1.0 + delta), "basis": basis, "ring": p.cyclic})
    total = 0.0
    for f in frags:
        total = total + f["gmu2"]
    return {"status": "ok", "smiles": smiles, "fragments": frags, "gmu2": total, "unmatched": []}


def epsilon_from_gmu2(gmu2: float, vm_cm3_per_mol: float, n_d: float, temperature_k: float = TEMPERATURE_K) -> float:
    """式 1 解 εr：2εr² − [ε∞ + K(2 + ε∞)²]εr − ε∞² ＝ 0，K ＝ N_A·gμ² ÷ (9 ε0 kB T Vm)；取正根。gμ² ＝ 0 時 εr ＝ ε∞ ＝ nD²。"""
    if not (vm_cm3_per_mol > 0 and n_d > 0 and temperature_k > 0 and gmu2 >= 0):
        raise ValueError("Vm、nD、T 必須大於 0，gμ² 不可為負")
    e_inf = n_d * n_d
    k = N_A * (gmu2 * DEBYE * DEBYE) / (9.0 * EPS_0 * K_B * temperature_k * (vm_cm3_per_mol * 1.0e-6))
    b = e_inf + k * (2.0 + e_inf) ** 2
    return (b + math.sqrt(b * b + 8.0 * e_inf * e_inf)) / 4.0


def estimate(smiles: str, vm_cm3_per_mol: float, n_d: float, temperature_k: float = TEMPERATURE_K) -> dict[str, Any]:
    """結構＋ Vm、nD → εr。status：ok（有極性片段）、nonpolar（εr ＝ nD²）、unsupported、invalid（這兩種沒有數值）。"""
    a = analyze(smiles)
    if a["status"] in ("invalid", "unsupported"):
        return {**a, "value": None}
    if a["status"] == "nonpolar":
        return {**a, "value": epsilon_from_gmu2(0.0, vm_cm3_per_mol, n_d, temperature_k), "gmu2": 0.0, "vm": vm_cm3_per_mol, "nD": n_d, "temperatureK": temperature_k}
    return {**a, "value": epsilon_from_gmu2(a["gmu2"], vm_cm3_per_mol, n_d, temperature_k), "vm": vm_cm3_per_mol, "nD": n_d, "temperatureK": temperature_k}
