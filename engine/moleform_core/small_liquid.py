"""小分子的密度與折射率（任務 P8-53）。

密度：Vm（cm³/mol）＝ Σ 係數 × 計數（small_liquid_coefficients.csv），密度 ＝ M ÷ Vm。係數由 scripts/build_small_liquid.py 以專案已收錄的小分子實測密度擬合。
折射率：r ＝ MR ÷ Vm，n ＝ √((1＋2r)÷(1−r))（Lorentz–Lorenz）；MR 為 RDKit 的 Crippen 莫耳折射（Wildman & Crippen 1999）。
只適用 H、C、N、O、F、S、Cl 組成的小分子；其他元素回 None，由呼叫端用原本的方法。
"""

from __future__ import annotations

import csv
import math
import os
from functools import lru_cache

from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors

COEFFICIENT_FILE = "small_liquid_coefficients.csv"
ELEMENTS = frozenset({1, 6, 7, 8, 9, 16, 17})
PATTERNS = (("C_sp3", "[#6;X4]"), ("C_other", "[#6;!X4]"), ("N", "[#7]"), ("O_single", "[#8;X2]"), ("O_double", "[#8;X1]"), ("F", "F"), ("Cl", "Cl"),
            ("S", "[#16]"), ("OH_NH", "[OX2H,NX3;H1,H2]"), ("aromatic", "a"))
TERMS = ("const",) + tuple(k for k, _ in PATTERNS) + ("H", "ring", "ring3")
_Q = {k: Chem.MolFromSmarts(s) for k, s in PATTERNS}


def counts(mol: Chem.Mol) -> dict[str, float]:
    rings = mol.GetRingInfo().AtomRings()
    return {"const": 1.0, **{k: float(len(mol.GetSubstructMatches(q, maxMatches=10000))) for k, q in _Q.items()},
            "H": float(sum(a.GetTotalNumHs() for a in mol.GetAtoms())), "ring": float(len(rings)), "ring3": float(sum(len(r) == 3 for r in rings))}


@lru_cache(maxsize=1)
def _coefficients() -> dict[str, float]:
    from .tables import DATA_DIR

    with open(os.path.join(DATA_DIR, COEFFICIENT_FILE), encoding="utf-8-sig", newline="") as fh:
        return {r["term"]: float(r["value"]) for r in csv.DictReader(fh)}


def predict(smiles: str) -> dict[str, float] | None:
    """{density（g/cm³）, refractive_index, vm（cm³/mol）}；含連接點、不適用元素或算不出時回 None。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None or len(Chem.GetMolFrags(mol)) > 1 or any(a.GetAtomicNum() not in ELEMENTS for a in mol.GetAtoms()):
        return None
    c = _coefficients()
    n = counts(mol)
    vm = sum(c[k] * n[k] for k in TERMS)
    if not vm > 0:
        return None
    r = Crippen.MolMR(mol) / vm
    if not 0 < r < 0.95:
        return None
    return {"density": Descriptors.MolWt(mol) / vm, "refractive_index": math.sqrt((1 + 2 * r) / (1 - r)), "vm": vm}
