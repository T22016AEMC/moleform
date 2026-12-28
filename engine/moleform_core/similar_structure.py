"""相似結構修正（任務 P8-51）：聚合物表面張力、溶解度參數、Tg 以下熱膨脹。

訓練資料 similar_structure_training.csv（書中實測值與已算好的描述值）。核嶺迴歸：
    K ＝ 0.5·exp(−Σ((x − x′)/sd)²/20) ＋ 0.5·cos(片段計數)；片段＝Morgan 半徑 1 的環境計數（每個重原子，連接點 * 也算原子）
目標：surface_tension＝實測 γ − Parachor γ；solubility_parameter＝實測 δ；alpha_glassy＝實測 α（1e-4/K）。
"""

from __future__ import annotations

import csv
import math
import os
from collections import Counter
from functools import lru_cache
from typing import Any, Mapping

import numpy as np
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator as _rg

TRAINING_FILE = "similar_structure_training.csv"
KEYS = ("arom", "rotH", "hbdH", "ringH", "polar", "mu2V", "aV", "hbdV", "rho", "heteroH")
LAMBDA = {"surface_tension": 0.3, "solubility_parameter": 0.2, "alpha_glassy": 0.3}
_GEN = _rg.GetMorganGenerator(radius=1)


def fragments(smiles: str) -> Counter[int]:
    m = Chem.MolFromSmiles(smiles)
    h = sum(a.GetAtomicNum() > 1 for a in m.GetAtoms())
    return Counter({int(k): v / h for k, v in _GEN.GetSparseCountFingerprint(m).GetNonzeroElements().items()})


def _cos(a: Mapping[int, float], b: Mapping[int, float]) -> float:
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    return dot / math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))


def _path() -> str:
    from .tables import DATA_DIR  # 專案既有的資料資料夾位置；名稱不同時改用現有的寫法

    return os.path.join(DATA_DIR, TRAINING_FILE)


@lru_cache(maxsize=8)
def _model(prop: str, path: str | None = None) -> dict[str, Any]:
    with open(path or _path(), encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["property"] == prop]
    x = np.array([[float(r[k]) for k in KEYS] for r in rows])
    y = np.array([float(r["target"]) for r in rows])
    sd = x.std(0) + 1e-9
    fr = [fragments(r["smiles"]) for r in rows]
    n = len(rows)
    k = np.empty((n, n))
    for i in range(n):
        for j in range(n):
            k[i, j] = 0.5 * math.exp(-float((((x[i] - x[j]) / sd) ** 2).sum()) / 20) + 0.5 * _cos(fr[i], fr[j])
    b = float(y.mean())
    return {"x": x, "sd": sd, "fr": fr, "b": b, "a": np.linalg.solve(k + LAMBDA[prop] * np.eye(n), y - b)}


def predict(prop: str, smiles: str, feats: Mapping[str, float], path: str | None = None) -> float:
    """feats：fill_p8_10._new_feats(smiles) 加 rho（新方法密度，g/cm³）。"""
    m = _model(prop, path)
    x = np.array([float(feats[k]) for k in KEYS])
    f = fragments(smiles)
    k = [0.5 * math.exp(-float((((x - xi) / m["sd"]) ** 2).sum()) / 20) + 0.5 * _cos(f, fi) for xi, fi in zip(m["x"], m["fr"])]
    return float(m["b"] + np.dot(k, m["a"]))
