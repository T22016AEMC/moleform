"""產生 src/data/small_liquid_coefficients.csv（任務 P8-53）。用法：在 engine/ 執行 python scripts/build_small_liquid.py
資料：small_molecule_benchmark.csv（採用＝是）＜ solvents.csv ＜ monomer_literature.csv 的 density（後者優先）。
脊迴歸，相對誤差加權，λ ＝ 0.5（截距不懲罰）。印出留一法檢驗。"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from moleform_core import small_liquid as sl  # noqa: E402
from moleform_core.tables import DATA_DIR  # noqa: E402

LAMBDA = 0.5


def read(name: str) -> list[dict[str, str]]:
    with open(Path(DATA_DIR) / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def dataset() -> tuple[dict[str, float], dict[str, float]]:
    rho: dict[str, float] = {}
    n: dict[str, float] = {}
    for r in read("small_molecule_benchmark.csv"):
        if r["採用"] == "是" and r["SMILES"]:
            if r["物性"] == "density":
                rho.setdefault(Chem.CanonSmiles(r["SMILES"]), float(r["採用值"]))
            if r["物性"] == "refractive_index":
                n.setdefault(Chem.CanonSmiles(r["SMILES"]), float(r["採用值"]))
    for name in ("solvents.csv", "monomer_literature.csv"):
        for r in read(name):
            if r["property"] == "density" and r["value"]:
                rho[Chem.CanonSmiles(r["smiles"])] = float(r["value"])
    ok = lambda s: s != "O" and all(a.GetAtomicNum() in sl.ELEMENTS for a in Chem.MolFromSmiles(s).GetAtoms())  # noqa: E731
    return {k: rho[k] for k in sorted(rho) if ok(k)}, {k: n[k] for k in sorted(n) if ok(k)}


def solve(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    a, b = x / y[:, None] * 100, np.full(len(y), 100.0)
    p = np.eye(x.shape[1]) * LAMBDA
    p[0, 0] = 1e-6
    return np.linalg.solve(a.T @ a + p, a.T @ b)


def main() -> None:
    rho, n = dataset()
    keys = list(rho)
    mols = [Chem.MolFromSmiles(k) for k in keys]
    x = np.array([[sl.counts(m)[t] for t in sl.TERMS] for m in mols])
    mw = np.array([Descriptors.MolWt(m) for m in mols])
    y = mw / np.array([rho[k] for k in keys])
    loo = {}
    for i, k in enumerate(keys):
        j = np.arange(len(keys)) != i
        loo[k] = float(x[i] @ solve(x[j], y[j]))
    c = solve(x, y)
    ed = np.array([mw[i] / loo[k] - rho[k] for i, k in enumerate(keys)])
    en = []
    for k, v in n.items():
        m = Chem.MolFromSmiles(k)
        cn = sl.counts(m)
        vm = loo[k] if k in loo else float(np.array([cn[t] for t in sl.TERMS]) @ c)
        r = Crippen.MolMR(m) / vm
        en.append(math.sqrt((1 + 2 * r) / (1 - r)) - v)
    en = np.array(en)
    print(f"密度 {len(ed)} 筆：平均差 {abs(ed).mean():.4f}、最大 {abs(ed).max():.3f} g/cm³；折射率 {len(en)} 筆：平均差 {abs(en).mean():.4f}、最大 {abs(en).max():.3f}")
    with open(Path(DATA_DIR) / sl.COEFFICIENT_FILE, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["term", "value"])
        for t, v in zip(sl.TERMS, c):
            w.writerow([t, repr(round(float(v), 6))])


if __name__ == "__main__":
    main()
