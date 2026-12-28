"""公開資料集的相似結構 Tg（任務 P8-51）。

資料：LAMALAB curated Tg（Kunchapu & Jablonka，CC BY 4.0，doi:10.5281/zenodo.15210035），7,367 個均聚物。
方法：把重複單元接成環（主鏈至少 12 個原子、至少 2 個單元），取 Morgan 半徑 2 的環境計數（每個重原子）與 8 個 2D 描述值，核嶺迴歸：
    K ＝ 0.7·S² ＋ 0.3·exp(−Σ((q − q′)/sd)²/7)；S ＝ Σ√(x·x′)／√(Σx·Σx′)；λ ＝ 0.05
模型檔 tg_public_model.npz 由 scripts/build_tg_public.py 產生；本模組只做預測。
"""

from __future__ import annotations

import math
import os
from functools import lru_cache
from typing import Any

import numpy as np
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator as _rg
from rdkit.Chem import rdMolDescriptors as _rd

MODEL_FILE = "tg_public_model.npz"
MIN_BACKBONE = 12
WEIGHT = 0.7
LAMBDA = 0.05
MIN_SIMILARITY = 0.65
# 5 折交叉驗證的平均絕對誤差（K），依最相似結構的相似度分段
ERRORS = ((0.9, 16.5), (0.8, 26.6), (0.65, 34.4))
_GEN = _rg.GetMorganGenerator(radius=2)


def ring_oligomer(smiles: str) -> Chem.Mol | None:
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        return None
    d = [a.GetIdx() for a in m.GetAtoms() if a.GetAtomicNum() == 0]
    if len(d) != 2 or any(m.GetAtomWithIdx(i).GetDegree() != 1 for i in d):
        return None
    nb = [m.GetAtomWithIdx(i).GetNeighbors()[0].GetIdx() for i in d]
    bond = m.GetBondBetweenAtoms(d[0], nb[0]).GetBondType()
    path = len(Chem.GetShortestPath(m, *d)) - 2
    if path < 1:
        return None
    k = max(2, math.ceil(MIN_BACKBONE / path))
    n = m.GetNumAtoms()
    c = m
    for _ in range(k - 1):
        c = Chem.CombineMols(c, m)
    w = Chem.RWMol(c)
    for i in range(k):
        w.AddBond(i * n + nb[1], ((i + 1) % k) * n + nb[0], bond)
    for i in sorted((i * n + x for i in range(k) for x in d), reverse=True):
        w.RemoveAtom(i)
    try:
        out = w.GetMol()
        Chem.SanitizeMol(out)
        return out
    except Exception:  # noqa: BLE001
        return None


def features(smiles: str) -> tuple[dict[int, float], np.ndarray] | None:
    m = ring_oligomer(smiles)
    if m is None:
        return None
    h = m.GetNumHeavyAtoms()
    fp = {int(k): v / h for k, v in _GEN.GetSparseCountFingerprint(m).GetNonzeroElements().items()}
    atoms = list(m.GetAtoms())

    def frac(test: Any) -> float:
        return sum(1 for a in atoms if test(a)) / h

    q = np.array(
        [
            frac(lambda a: a.GetIsAromatic()),
            _rd.CalcNumRotatableBonds(m) / h,
            _rd.CalcNumHBD(m) / h * 3,
            _rd.CalcTPSA(m) / h / 20,
            frac(lambda a: not a.GetIsAromatic() and (a.IsInRingSize(5) or a.IsInRingSize(6))),
            _rd.CalcFractionCSP3(m),
            frac(lambda a: a.GetSymbol() == "F") * 2,
            frac(lambda a: a.GetSymbol() == "Si") * 4,
        ]
    )
    return fp, q


def _path() -> str:
    from .tables import DATA_DIR  # 專案既有的資料資料夾位置；名稱不同時改用現有的寫法

    return os.path.join(DATA_DIR, MODEL_FILE)


@lru_cache(maxsize=1)
def _model(path: str | None = None) -> dict[str, Any]:
    # 任務 P8-51：原本用 scipy.sparse 的 csr_matrix 做稀疏矩陣乘向量；scipy.sparse 第一次匯入要約 1.4 秒（拖慢開啟後第一次分析），
    # 改用 numpy 逐列加總（同一個式子、同一個加總順序，結果與 csr_matrix 相同），不改公式與數字。
    z = np.load(path or _path(), allow_pickle=False)
    indptr = z["indptr"].astype(np.int64)
    return {"data": z["data"], "indices": z["indices"].astype(np.int64), "indptr": indptr, "empty": np.diff(indptr) == 0, "Q": z["Q"], "sd": z["sd"], "alpha": z["alpha"], "b0": float(z["b0"]), "vocab": {int(k): i for i, k in enumerate(z["vocab"])}}


def _similarity(m: dict[str, Any], v: np.ndarray) -> np.ndarray:
    """各訓練結構與查詢結構的相似度 s ＝ X @ v（X 為列正規化的稀疏矩陣）。"""
    prod = m["data"] * v[m["indices"]]
    s = np.add.reduceat(prod, m["indptr"][:-1])
    s[m["empty"]] = 0.0
    return s


def predict(smiles: str, path: str | None = None) -> dict[str, Any] | None:
    """回傳 {tgK, similarity, uncertaintyK}；結構不是兩個連接點的重複單元時回 None。相似度低於 0.65 由呼叫端改用原本的方法。"""
    f = features(smiles)
    if f is None:
        return None
    m = _model(path)
    fp, q = f
    norm = math.sqrt(sum(fp.values()))
    v = np.zeros(len(m["vocab"]))
    for k, x in fp.items():
        i = m["vocab"].get(k)
        if i is not None:
            v[i] = math.sqrt(x) / norm
    s = _similarity(m, v)
    d = (((m["Q"] - q) / m["sd"]) ** 2).sum(axis=1)
    kernel = WEIGHT * s**2 + (1 - WEIGHT) * np.exp(-d / 7)
    sim = float(s.max())
    unc = next((e for lo, e in ERRORS if sim >= lo), None)
    return {"tgK": float(m["b0"] + kernel @ m["alpha"]), "similarity": sim, "uncertaintyK": unc}
