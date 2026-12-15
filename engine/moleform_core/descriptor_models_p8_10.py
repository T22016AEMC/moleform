"""任務 P8-10：書的方法缺基團時的新方法（D76：RDKit 3D 描述值＋書中實測表校準；做法同 P8-7、P8-8）。

每個關係式先有物理意義的式子，再以最多 5 個描述值做線性補正（係數表 descriptor_calibration_p8_10.csv）：
- 聚合物表面能的分散部分 γd：Fowkes 的分散力由極化率密度決定 → γd ＝ b0 ＋ b1·α′/V_W ＋ b2·芳香比例。
- 極性部分 γp：偶極與氫鍵的作用密度 → γp ＝ b0 ＋ b1·μ²/V_W ＋ b2·100·氫鍵供體/V_W ＋ b3·TPSA/SASA（負值取 0）。
  γ ＝ γd ＋ γp（書式 8.18 的分解；Table 8.7 校準）。
- 體積模數 K：Grüneisen–Tobolsky 規則 K ≈ 8.04·E_subl/V（書式 13.25），內聚能密度由極化率密度、偶極密度、氫鍵密度決定
  → K ＝ b0 ＋ b1·α′/V_W ＋ b2·μ²/V_W ＋ b3·100·氫鍵供體/V_W ＋ b4·芳香比例（Table 13.6 校準）。
- 剪切模數 G：Hartmann 函數與 Rao 函數同源（式 13.21–13.23），同樣隨內聚能密度增加、隨鏈柔性減少
  → G ＝ b0 ＋ b1·α′/V_W ＋ b2·μ²/V_W ＋ b3·芳香比例 ＋ b4·可轉動鍵/重原子（Table 13.5 校準）。
  泊松比、楊氏模數由 K、G 依書 Table 13.2 的關係算出（ν ＝ (3K−2G)/(2(3K+G))、E ＝ 9KG/(3K+G)）。
- KΘ：書式 9.42 J ＝ KΘ^½·M − 4.2·Z，J 可加成 → J ＝ b1·重原子數 ＋ b2·側基重原子數 ＋ b3·芳香原子數 ＋ b4·雜原子數（無截距，
  可加成），KΘ ＝ ((J ＋ 4.2·Z)/M)²；Z 為兩個連接點之間最短路徑的主鏈原子數（鄰、間、對位苯環分別為 2、3、4，同書）（Table 9.4 校準）。
- Tm：Tm ＝ ΣYm/M，與 Tg 由同樣的鏈剛性、極性、氫鍵決定（書 6.3 節） → Tm ＝ b0 ＋ b1·可轉動鍵/重原子 ＋ b2·芳香比例 ＋
  b3·（環＋稠環）/重原子 ＋ b4·氫鍵供體/重原子 ＋ b5·μ²/V_W（Table 6.15 校準；與 P8-7 的 Tg 關係同形）。
- Td,1/2：Td,1/2 近似正比於最弱鍵的解離能（書 21.2 節），芳香環與環結構提高、柔性鏈與雜原子鍵降低
  → Td ＝ b0 ＋ b1·芳香比例 ＋ b2·（環＋稠環）/重原子 ＋ b3·可轉動鍵/重原子 ＋ b4·雜原子/重原子（Table 21.1 校準）。
描述值一律用 RDKit 3D（D77 (6)；不含 xtb）。只依結構計算，不依名稱（D53）。
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Mapping, Sequence

import numpy as np
from rdkit import Chem

from . import descriptor_models as dm
from .csv_reader import parse_csv
from .tables import read_data_file

CAL_FILE = "descriptor_calibration_p8_10.csv"
VARIANT = "p8_10"
PROPS = ("gamma_d", "gamma_p", "bulk_modulus", "shear_modulus", "ktheta", "tm", "td")
TD_BDE = "td_bde"
UNITS = {"gamma_d": "mN/m", "gamma_p": "mN/m", "gamma": "mN/m", "bulk_modulus": "GPa", "shear_modulus": "GPa", "ktheta": "cm³·mol^½/g^(3/2)",
         "tm": "K", "td": "K", "td_bde": "K", "poisson_ratio": "", "young_modulus": "GPa"}
TERMS: dict[str, list[tuple[str, str]]] = {
    "gamma_d": [("b0", "截距（mN/m）"), ("aV", "α′/V_W"), ("arom", "芳香比例")],
    "gamma_p": [("b0", "截距（mN/m）"), ("mu2V", "μ²/V_W（D²/Å³）"), ("hbdV", "100·氫鍵供體/V_W（1/Å³）"), ("polar", "TPSA/SASA")],
    "bulk_modulus": [("b0", "截距（GPa）"), ("aV", "α′/V_W"), ("mu2V", "μ²/V_W（D²/Å³）"), ("hbdV", "100·氫鍵供體/V_W（1/Å³）"), ("arom", "芳香比例")],
    "shear_modulus": [("b0", "截距（GPa）"), ("aV", "α′/V_W"), ("mu2V", "μ²/V_W（D²/Å³）"), ("arom", "芳香比例"), ("rotH", "可轉動鍵/重原子")],
    "ktheta": [("nHeavy", "重原子數"), ("nSide", "側基重原子數（重原子數 − Z）"), ("nArom", "芳香原子數"), ("nHetero", "雜原子數（非 C）")],
    "tm": [("b0", "截距（K）"), ("rotH", "可轉動鍵/重原子"), ("arom", "芳香比例"), ("ringH", "（環＋稠環）/重原子"), ("hbdH", "氫鍵供體/重原子"), ("mu2V", "μ²/V_W（D²/Å³）")],
    "td": [("b0", "截距（K）"), ("arom", "芳香比例"), ("ringH", "（環＋稠環）/重原子"), ("rotH", "可轉動鍵/重原子"), ("heteroH", "雜原子/重原子")],
    # 任務 P8-15：Td 新方法加一項最弱鍵斷鍵能（xtb GFN2-xTB 單點、kcal/mol；xtb_bde.py）。其餘項與 "td" 相同；校準分組也相同。
    "td_bde": [("b0", "截距（K）"), ("arom", "芳香比例"), ("ringH", "（環＋稠環）/重原子"), ("rotH", "可轉動鍵/重原子"), ("heteroH", "雜原子/重原子"),
               ("bde", "最弱鍵斷鍵能 BDE_min（kcal/mol，xtb GFN2-xTB 單點）")],
}
MODEL = {
    "gamma_d": "γd：Fowkes 分散力 ∝ 極化率密度（RDKit 3D 描述值＋書 Table 8.7 校準）",
    "gamma_p": "γp：偶極與氫鍵作用密度（RDKit 3D 描述值＋書 Table 8.7 校準）",
    "bulk_modulus": "體積模數：Grüneisen–Tobolsky 規則 K ∝ 內聚能密度（書式 13.25；RDKit 3D 描述值＋書 Table 13.6 校準）",
    "shear_modulus": "剪切模數：內聚能密度與鏈柔性（書式 13.21–13.23；RDKit 3D 描述值＋書 Table 13.5 校準）",
    "ktheta": "KΘ：書式 9.42 J ＝ KΘ^½·M − 4.2Z，J 以原子數加成（RDKit 結構計數＋書 Table 9.4 校準）",
    "tm": "Tm：鏈剛性、極性、氫鍵（RDKit 3D 描述值＋書 Table 6.15 校準）",
    "td": "Td,1/2：鍵解離能與芳香／環結構（RDKit 3D 描述值＋書 Table 21.1 校準）",
    "td_bde": "Td,1/2：最弱鍵斷鍵能（xtb GFN2-xTB 單點）與芳香／環結構（RDKit 3D 描述值＋書 Table 21.1 校準）",
}


def structure_counts(smiles: str) -> dict[str, float]:
    """KΘ 用的結構計數（不含連接點 *）。Z ＝ 兩個連接點之間最短路徑上的原子數（不含 *）。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit 無法解析這個 SMILES")
    dummies = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]
    if len(dummies) != 2:
        raise ValueError("需要含兩個連接點（*）的重複單元")
    path = Chem.GetShortestPath(mol, dummies[0], dummies[1])
    z = len(path) - 2
    heavy = [a for a in mol.GetAtoms() if a.GetAtomicNum() > 1]
    return {
        "Z": float(z), "nHeavy": float(len(heavy)), "nSide": float(len(heavy) - z),
        "nArom": float(sum(1 for a in heavy if a.GetIsAromatic())), "nHetero": float(sum(1 for a in heavy if a.GetAtomicNum() != 6)),
    }


def features(desc: Mapping[str, Any], smiles: str) -> dict[str, float]:
    f = dm.base_features(desc, "rdkit")
    d = desc["descriptors"]
    heavy = max(float(d["heavyAtoms"]["value"]), 1.0)
    mol = Chem.MolFromSmiles(smiles)
    hetero = sum(1 for a in mol.GetAtoms() if a.GetAtomicNum() > 1 and a.GetAtomicNum() != 6) if mol is not None else 0
    out = {**f, "aV": f["alpha"] / f["Vw"], "mu2V": f["mu2"] / f["Vw"], "heteroH": hetero / heavy}
    if "*" in smiles:
        out.update(structure_counts(smiles))
    return out


def design(prop: str, f: Mapping[str, float]) -> list[float]:
    return [1.0 if name == "b0" else float(f[name]) for name, _ in TERMS[prop]]


def target(prop: str, y: float, f: Mapping[str, float]) -> float:
    """實測值 → 迴歸目標。KΘ 的目標是 J ＝ KΘ^½·M − 4.2·Z。"""
    if prop == "ktheta":
        return math.sqrt(y) * f["M"] - 4.2 * f["Z"]
    return y


def output(prop: str, t: float, f: Mapping[str, float]) -> float:
    if prop == "ktheta":
        return ((t + 4.2 * f["Z"]) / f["M"]) ** 2
    if prop in ("gamma_p", "gamma_d", "bulk_modulus", "shear_modulus"):
        return max(t, 0.0)
    return t


def fit(prop: str, feats: Sequence[Mapping[str, float]], ys: Sequence[float]) -> dict[str, float]:
    X = np.array([design(prop, f) for f in feats], dtype=float)
    T = np.array([target(prop, y, f) for f, y in zip(feats, ys)], dtype=float)
    sol, *_ = np.linalg.lstsq(X, T, rcond=None)
    return {name: float(v) for (name, _), v in zip(TERMS[prop], sol)}


def predict(prop: str, f: Mapping[str, float], coefs: Mapping[str, float]) -> float:
    t = sum(coefs[name] * x for (name, _), x in zip(TERMS[prop], design(prop, f)))
    return output(prop, t, f)


@lru_cache(maxsize=1)
def calibration() -> dict[str, dict[str, float]]:
    recs = parse_csv(read_data_file(CAL_FILE))
    if not recs or recs[0] != dm.CALIBRATION_COLUMNS:
        raise ValueError(f"{CAL_FILE} 標題列與定義不一致")
    out: dict[str, dict[str, float]] = {}
    for r in recs[1:]:
        out.setdefault(r[0], {})[r[2]] = float(r[3])
    return out


def poisson_young(k: float, g: float) -> tuple[float, float]:
    """書 Table 13.2：ν ＝ (3K − 2G)/(2(3K + G))、E ＝ 9KG/(3K + G)。"""
    return (3 * k - 2 * g) / (2 * (3 * k + g)), 9 * k * g / (3 * k + g)


def poisson_young_errors(k: float, g: float, dk: float, dg: float) -> tuple[float, float]:
    """ν、E 的預估誤差：由 K、G 的預估誤差一階傳遞（兩者視為獨立，平方和開根號）。"""
    s = 3 * k + g
    dnu_dk = 9 * g / (2 * s * s)
    dnu_dg = -9 * k / (2 * s * s)
    de_dk = 9 * g * g / (s * s)
    de_dg = 27 * k * k / (s * s)
    return math.hypot(dnu_dk * dk, dnu_dg * dg), math.hypot(de_dk * dk, de_dg * dg)
