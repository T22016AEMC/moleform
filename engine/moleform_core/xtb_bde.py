"""xtb（GFN2-xTB）的最弱鍵均裂斷鍵能 BDE_min（任務 P8-15，D77 補註；xtb 的呼叫方式沿用 `xtb_fukui.py`：同一支執行檔、同樣的執行緒與逾時、獨立暫存資料夾）。

定義（卡片第 7 點）：對一個成分（聚合物用重複單元片段，連接點 `*` 換成甲基）的所有「非環、非連到氫」的單鍵做均裂：
    BDE ＝ E(片段 A 自由基) ＋ E(片段 B 自由基) − E(分子)，E ＝ GFN2-xTB 單點總能量；
  片段與原分子用**同一組座標**（RDKit ETKDGv3 randomSeed 42、1 個構型、MMFF94 預最佳化），兩個片段都是二重態（`--uhf 1`）。
  **不做 xtb 幾何最佳化**（只做單點，控制時間）；因此片段沒有鬆弛，BDE 絕對值偏高，這裡只當描述值（BDE_min ＝ 所有鍵的最小值）。
  環上的鍵不算（斷一根環鍵不會得到兩個片段）；雙鍵、參鍵、芳香鍵不算（只取 RDKit 鍵型為單鍵者，芳香環內的鍵是芳香鍵）。
單位 kcal/mol（1 Eh ＝ 627.5095 kcal/mol）。
同一結構算過就快取（程序內，鍵＝輸入分子的 SMILES）；有電荷或自由基的分子不做（回報原因）。
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from rdkit import Chem
from rdkit.Chem import AllChem, rdDistGeom

from . import xtb_fukui as xf

EH_TO_KCAL = 627.5095
MAX_HEAVY_ATOMS = 80
WORKERS = 2  # 同時 2 個 xtb 程序、各 1 個執行緒（與 Fukui 的 2 個執行緒總量相同）
BDE_MODEL = "xtb GFN2-xTB 單點能量的最弱鍵均裂斷鍵能 BDE_min（非環單鍵；RDKit MMFF94 幾何、不做 xtb 最佳化）"

_ENERGY = re.compile(r"TOTAL ENERGY\s+(-?\d+\.\d+)\s+Eh")
_lock = threading.RLock()
_cache: dict[str, dict[str, Any]] = {}


def _xyz_subset(mh: Chem.Mol, atoms: list[int]) -> str:
    conf = mh.GetConformer()
    lines = [str(len(atoms)), "moleform"]
    for i in atoms:
        p = conf.GetAtomPosition(i)
        lines.append(f"{mh.GetAtomWithIdx(i).GetSymbol()} {p.x:.6f} {p.y:.6f} {p.z:.6f}")
    return "\n".join(lines) + "\n"


def _single_point(exe: str, root: str, name: str, xyz: str, uhf: int, deadline: float) -> float:
    work = os.path.join(root, name)
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "in.xyz"), "w", encoding="ascii", newline="\n") as f:
        f.write(xyz)
    args = ["in.xyz", "--gfn", "2", "--chrg", "0", "--parallel", "1"] + (["--uhf", str(uhf)] if uhf else [])
    text = xf._run(exe, args, work, deadline, threads=1)  # noqa: SLF001
    m = _ENERGY.findall(text)
    if not m or "finished run on" not in text:
        raise xf.XtbError("xtb 單點沒有正常結束")
    return float(m[-1])


def _components(mh: Chem.Mol, a: int, b: int) -> tuple[list[int], list[int]] | None:
    """去掉 a–b 這根鍵後，a 端與 b 端的原子（含氫）。環上的鍵會讓兩端相連 → None。"""
    seen = {a}
    stack = [a]
    while stack:
        i = stack.pop()
        for nb in mh.GetAtomWithIdx(i).GetNeighbors():
            j = nb.GetIdx()
            if (i == a and j == b) or j in seen:
                continue
            if j == b:
                return None
            seen.add(j)
            stack.append(j)
    rest = [i for i in range(mh.GetNumAtoms()) if i not in seen]
    return sorted(seen), rest


def bde_bonds(mol: Chem.Mol) -> list[tuple[int, int]]:
    """要計算的鍵：非環、兩端都是重原子的單鍵（RDKit 鍵型 SINGLE）。"""
    return [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in mol.GetBonds()
            if b.GetBondType() == Chem.BondType.SINGLE and not b.IsInRing() and b.GetBeginAtom().GetAtomicNum() > 1 and b.GetEndAtom().GetAtomicNum() > 1]


def compute_bde_min(mol: Chem.Mol, timeout: float | None = None) -> dict[str, Any]:
    """一個分子（無連接點、無明示氫）的 BDE_min（kcal/mol）。
    回傳 {"status": "ok"|"missing", "bdeMin", "weakestBond": [原子編號, 原子編號], "bonds": [{atoms, bde}], "nBonds", "reason", "seconds", "version", "cached"}。
    沒有可斷的鍵（例如只有環）時 status 為 "missing"。"""
    key = Chem.MolToSmiles(mol, canonical=False)
    with _lock:
        hit = _cache.get(key)
    if hit is not None:
        return {**hit, "cached": True}
    t0 = time.monotonic()

    def fail(reason: str) -> dict[str, Any]:
        return {"status": "missing", "reason": reason, "seconds": time.monotonic() - t0, "version": None, "cached": False, "bdeMin": None, "nBonds": 0}

    exe = xf.find_xtb()
    if exe is None:
        return fail("沒有找到 xtb 執行檔（安裝檔應內含；開發環境請執行 engine/scripts/fetch_native.py）")
    if mol.GetNumHeavyAtoms() > MAX_HEAVY_ATOMS:
        return fail(f"分子太大（重原子超過 {MAX_HEAVY_ATOMS}），不做斷鍵能")
    if any(a.GetFormalCharge() or a.GetNumRadicalElectrons() for a in mol.GetAtoms()):
        return fail("含電荷或自由基，斷鍵能只做中性閉殼層分子")
    bonds = bde_bonds(mol)
    if not bonds:
        return fail("沒有非環的單鍵可斷")
    mh = Chem.AddHs(mol)
    ps = rdDistGeom.ETKDGv3()
    ps.randomSeed = 42
    ps.numThreads = 1
    if rdDistGeom.EmbedMolecule(mh, ps) != 0:
        return fail("無法產生 3D 構型")
    try:
        if AllChem.MMFFHasAllMoleculeParams(mh):
            AllChem.MMFFOptimizeMolecule(mh, maxIters=2000, mmffVariant="MMFF94")
    except Exception:  # noqa: BLE001
        pass
    version = xf.xtb_version(exe)
    deadline = t0 + (xf.TIMEOUT_SECONDS if timeout is None else timeout)
    jobs: list[tuple[str, str, int]] = [("mol", _xyz_subset(mh, list(range(mh.GetNumAtoms()))), 0)]
    for k, (a, b) in enumerate(bonds):
        parts = _components(mh, a, b)
        if parts is None:
            continue
        for tag, atoms in (("a", parts[0]), ("b", parts[1])):
            jobs.append((f"b{k}{tag}", _xyz_subset(mh, atoms), 1))
    root = tempfile.mkdtemp(prefix="moleform-bde-")
    try:
        energies: dict[str, float] = {}
        try:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                futs = {name: pool.submit(_single_point, exe, root, name, xyz, uhf, deadline) for name, xyz, uhf in jobs}
                for name, fu in futs.items():
                    energies[name] = fu.result()
        except xf.XtbError as e:
            return {**fail(f"xtb 失敗：{e}"), "version": version}
        rows = []
        for k, (a, b) in enumerate(bonds):
            if f"b{k}a" not in energies:
                continue
            rows.append({"atoms": [a, b], "bde": (energies[f"b{k}a"] + energies[f"b{k}b"] - energies["mol"]) * EH_TO_KCAL})
        if not rows:
            return fail("沒有非環的單鍵可斷")
        best = min(rows, key=lambda r: r["bde"])
        res = {"status": "ok", "reason": None, "bdeMin": best["bde"], "weakestBond": best["atoms"], "bonds": rows, "nBonds": len(rows),
               "seconds": time.monotonic() - t0, "version": version, "cached": False, "optimized": False}
        with _lock:
            _cache[key] = res
        return res
    finally:
        shutil.rmtree(root, ignore_errors=True)


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def compute_unit_bde_min(smiles: str, timeout: float | None = None) -> dict[str, Any]:
    """成分（小分子，或含連接點 `*` 的重複單元）的 BDE_min：連接點換成甲基碳後呼叫 `compute_bde_min`。"""
    from .pka import cap_attachments

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return {"status": "missing", "reason": "RDKit 無法解析這個 SMILES", "bdeMin": None, "nBonds": 0, "seconds": 0.0, "cached": False, "version": None}
    return compute_bde_min(cap_attachments(mol), timeout)
