"""任務 P8-42：未固化 Tg 的三條規則用到的結構判斷、係數與公式。

規則與係數全部取自任務卡（docs/tasks/P8-42-uncured-tg.md），不是書中的公式：

- A　酚醛與酚醛環氧沒填 PDI 時由 Mw 估 Mn：Mn ＝ 10.46 × Mw^0.581（係數由 src/data/novolac_mn_mw.csv 的 use=fit 11 列擬合，
  程式在前端 `src/core/polymer/novolacMn.ts`；引擎只收到前端補好的 PDI 與 `pdiEstimated` 旗標）。這裡只有結構判斷
  `is_novolac_like_unit` 與「Mn 為估算值」的誤差合併。
- B　縮水甘油基環氧：Tg ＝ 371.3 − 39,971 ÷ M（K），M 為結構分子量（不含 *）或 Mn（含 *）；± 20 K（本程式設定值）。
  任務 P8-44 A1：含 * 的重複單元只有縮水甘油基的 O 或 N 直接接在芳香環上（芳香縮水甘油醚、芳香縮水甘油胺），或屬 dgeba 類別時才用；
  PGMA 等縮水甘油酯回到 P8-42 之前的做法。
- C　沒有 K 的重複單元：Tg ＝ 無限分子量 Tg − K ÷ Mn，K 取 42,065（酚醛，不含縮水甘油基）或 93,000（其他）；
  修正量上限為無限分子量 Tg 的 30 %。

結構判斷只依結構（SMARTS），不看名稱，也不為任何特定化合物寫分支（D53）。
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from rdkit import Chem

# ---------- B：環氧系列 ----------
EPOXY_TG_A = 371.3  # K
EPOXY_TG_B = 39971.0  # K·g/mol
EPOXY_TG_ERROR_K = 20.0  # 本程式設定值，不是統計值
EPOXY_MIN_GLYCIDYL = 2
EPOXY_SERIES_LABEL = "環氧系列估算"
EPOXY_SERIES_MODEL = (
    "環氧系列估算：Tg ＝ 371.3 − 39,971 ÷ M（K）；由雙酚 A 環氧系列 4 點（M 340.41／256.1 K、Mn 720／311.15 K、15,000／369.15 K、23,000／371.65 K）對 1/M 線性擬合；"
    "獨立檢驗只有一點（ECN Mn 853 實測 318.65 K，預測 324.4 K）；四官能與胺基型環氧沒有公開檢驗點；± 20 K 是本程式設定值，不是統計值"
)

# ---------- C：沒有 K 的重複單元 ----------
K_NOVOLAC_GENERIC = 42065.0  # K·g/mol：鄰、對甲酚酚醛兩個 K（39,915、44,214，tg_flory_k.csv）的平均
K_OTHER_GENERIC = 93000.0  # K·g/mol：PMMA 4.67×10⁴、聚苯乙烯 1.2×10⁵、聚碳酸酯 1.45×10⁵ 的幾何平均
K_OTHER_FACTOR = 1.7  # 第二類 K 的不確定度（×÷）
CORRECTION_LIMIT = 0.30  # 修正量上限：無限分子量 Tg 的 30 %
MIN_TG_INF_K = 300.0  # 無限分子量 Tg 低於此值不做通用 K 修正
MN_ESTIMATE_FACTOR = 1.25  # Mn 由 Mw 估算的誤差（×÷）
FLAG_GENERIC_K = "分子量修正用通用 K"
FLAG_MN_ESTIMATED = "Mn 由 Mw 估算"
FLAG_MN_EXTRAPOLATED = "Mn 估算式外推"
FLAG_EPOXY = "環氧系列估算"

# ---------- 任務 P8-44 A2：沒有 K 的酚醛 ----------
CRESOL_AVG_TG_INF_K = 397.2  # K：鄰、對甲酚酚醛兩組無限分子量 Tg（393.91、400.48，tg_flory_k.csv）的平均
CRESOL_AVG_ERROR_K = 25.0  # 本程式設定值
CRESOL_AVG_FORMULA = (6 + 2, 8, 1)  # C8H8O：甲酚酚醛重複單元的分子式
CRESOL_AVG_LABEL = "以鄰、對甲酚酚醛平均估算"
CRESOL_AVG_MODEL = (
    "以鄰、對甲酚酚醛平均估算：Tg ＝ 397.2 − 42,065 ÷ Mn（K）；397.2 與 42,065 是鄰、對甲酚酚醛兩組（無限分子量 Tg 393.91、400.48 K；K 39,915、44,214）的平均；"
    "± 25 K 是本程式設定值，不是統計值"
)
FLAG_CRESOL_AVG = "以鄰、對甲酚酚醛平均估算"


def _novolac_patterns() -> list[str]:
    """苯環上一個連接點直接在芳香碳上、另一個連接點在接著同一個苯環的 sp3 碳（CH2 或 CHR）上，且同一個環上有 O 取代（OH 或 OR）。
    環原子 0 接 sp3 碳；環原子 k（1–3，涵蓋鄰、間、對位）接另一個連接點；環原子 j（其餘位置）接 O。
    兩種寫法（`*C-Ar-*` 與 `*-Ar-C*`）是同一個拓樸，一組圖樣就都認得。"""
    out: list[str] = []
    for k in (1, 2, 3):
        for j in range(1, 6):
            if j == k:
                continue
            atoms = []
            for i in range(1, 6):
                s = "c"
                if i == k:
                    s += "(-[#0])"
                if i == j:
                    s += "(-[OX2])"
                atoms.append(s)
            out.append("[#0]-[CX4]-c1:" + ":".join(atoms) + ":1")
    return out


NOVOLAC_SMARTS: tuple[str, ...] = tuple(_novolac_patterns())
GLYCIDYL_SMARTS = "[OX2,NX3;!R]-[CH2]-[CH]1-[CH2]-[OX2]-1"  # 接在 O 或 N 上的環氧丙基
AROMATIC_GLYCIDYL_SMARTS = "c-[OX2,NX3;!R]-[CH2]-[CH]1-[CH2]-[OX2]-1"  # 任務 P8-44 A1：O 或 N 直接接在芳香碳上


@lru_cache(maxsize=1)
def _novolac_queries() -> tuple[Chem.Mol, ...]:
    return tuple(q for q in (Chem.MolFromSmarts(s) for s in NOVOLAC_SMARTS) if q is not None)


@lru_cache(maxsize=1)
def _glycidyl_query() -> Chem.Mol:
    q = Chem.MolFromSmarts(GLYCIDYL_SMARTS)
    assert q is not None
    return q


@lru_cache(maxsize=1)
def _aromatic_glycidyl_query() -> Chem.Mol:
    q = Chem.MolFromSmarts(AROMATIC_GLYCIDYL_SMARTS)
    assert q is not None
    return q


def _mol(smiles: str) -> Chem.Mol | None:
    try:
        return Chem.MolFromSmiles(smiles) if smiles and smiles.strip() else None
    except Exception:  # noqa: BLE001
        return None


def is_novolac_like_unit(unit_smiles: str) -> bool:
    """重複單元（含兩個連接點 *）是否符合酚醛條件（A 節）。"""
    mol = _mol(unit_smiles)
    if mol is None or sum(1 for a in mol.GetAtoms() if a.GetAtomicNum() == 0) != 2:
        return False
    return any(mol.HasSubstructMatch(q) for q in _novolac_queries())


def glycidyl_count(smiles: str) -> int:
    """接在 O 或 N 上的環氧丙基個數（含 * 的重複單元也可用）。"""
    mol = _mol(smiles)
    return 0 if mol is None else len(mol.GetSubstructMatches(_glycidyl_query(), uniquify=True))


def aromatic_glycidyl_count(smiles: str) -> int:
    """縮水甘油基的 O 或 N 直接接在芳香碳上的個數（芳香縮水甘油醚、芳香縮水甘油胺）。縮水甘油酯（例如 PGMA）不算。"""
    mol = _mol(smiles)
    return 0 if mol is None else len(mol.GetSubstructMatches(_aromatic_glycidyl_query(), uniquify=True))


def is_cresol_isomer_unit(unit_smiles: str) -> bool:
    """任務 P8-44 A2.1：符合酚醛條件、不含縮水甘油基、重複單元分子式為 C8H8O（甲酚酚醛的異構物，例如間甲酚）。
    分子式只數非連接點的原子（連接點 * 不算，氫用總氫數）。"""
    mol = _mol(unit_smiles)
    if mol is None or not is_novolac_like_unit(unit_smiles) or glycidyl_count(unit_smiles) != 0:
        return False
    c = h = o = other = 0
    for a in mol.GetAtoms():
        z = a.GetAtomicNum()
        if z == 0:
            continue
        h += a.GetTotalNumHs()
        if z == 6:
            c += 1
        elif z == 8:
            o += 1
        else:
            other += 1
    return other == 0 and (c, h, o) == CRESOL_AVG_FORMULA


def cresol_average_tg_k(mn: float) -> float:
    """Tg（K）＝ 397.2 − 42,065 ÷ Mn（任務 P8-44 A2.1）。"""
    if not mn > 0:
        raise ValueError("Mn 必須大於 0")
    return CRESOL_AVG_TG_INF_K - K_NOVOLAC_GENERIC / mn


def has_aromatic_ring(smiles: str) -> bool:
    mol = _mol(smiles)
    return mol is not None and any(a.GetIsAromatic() for a in mol.GetAtoms())


def is_glycidyl_oligomer(smiles: str) -> bool:
    """B 節第 1 種：不含 *、至少 2 個縮水甘油基、至少 1 個芳香環（是否走寡聚物路徑由呼叫端判斷）。"""
    return "*" not in smiles and glycidyl_count(smiles) >= EPOXY_MIN_GLYCIDYL and has_aromatic_ring(smiles)


def is_epoxy_series_unit(unit_smiles: str) -> bool:
    """B 節第 2 種（任務 P8-44 A1 限縮）：含 * 的重複單元的縮水甘油基直接接在芳香環上（O 或 N 接芳香碳），或結構屬於 dgeba 類別（tg_flory_k.csv）。
    縮水甘油酯（例如 PGMA）不屬於，回到 P8-42 之前的做法。"""
    from .tg_mixing import find_k_class

    if aromatic_glycidyl_count(unit_smiles) >= 1:
        return True
    cls = find_k_class(unit_smiles)
    return cls is not None and cls.resin_class == "dgeba"


def epoxy_series_tg_k(m: float) -> float:
    """Tg（K）＝ 371.3 − 39,971 ÷ M；M 為結構分子量或 Mn（g/mol）。"""
    if not m > 0:
        raise ValueError("M 必須大於 0")
    return EPOXY_TG_A - EPOXY_TG_B / m


def mn_error_term(k: float, mn: float) -> float:
    """Mn 由 Mw 估算時（誤差 ×÷1.25）對 K/Mn 修正量的影響（K）：K/Mn × 0.25。"""
    return k / mn * (MN_ESTIMATE_FACTOR - 1.0)


def combine_uncertainty(base: float | None, *terms: float) -> float:
    """√(原 ±² ＋ 各項²)；原 ± 沒有時當 0。"""
    s = (base or 0.0) ** 2
    for t in terms:
        s = s + t * t
    return math.sqrt(s)


def generic_k_for_unit(unit_smiles: str) -> tuple[float, str, float]:
    """C 節：回傳 (K, 類別說明, K 的 ×÷ 因子；第一類為 1)。"""
    if is_novolac_like_unit(unit_smiles) and glycidyl_count(unit_smiles) == 0:
        return K_NOVOLAC_GENERIC, "酚醛（鄰、對甲酚酚醛兩個 K 的平均 42,065）", 1.0
    return K_OTHER_GENERIC, "其他（PMMA、聚苯乙烯、聚碳酸酯三個 K 的幾何平均 93,000）", K_OTHER_FACTOR


def generic_k_correction(tg_inf_k: float, mn: float, k: float) -> dict[str, Any]:
    """Tg ＝ 無限分子量 Tg − K/Mn；修正量上限為無限分子量 Tg 的 30 %。"""
    raw = k / mn
    cap = CORRECTION_LIMIT * tg_inf_k
    corr = min(raw, cap)
    return {"tgK": tg_inf_k - corr, "correction": corr, "raw": raw, "capped": raw > cap}


def estimated_flags(polymer: Any) -> list[str]:
    """前端補了 PDI（成分的 polymer.pdiEstimated）時，結果附的旗標。"""
    if not isinstance(polymer, dict) or polymer.get("pdiEstimated") is not True:
        return []
    return [FLAG_MN_ESTIMATED, *([FLAG_MN_EXTRAPOLATED] if polymer.get("pdiExtrapolated") is True else [])]


def mn_is_estimated(polymer: Any) -> bool:
    return isinstance(polymer, dict) and polymer.get("pdiEstimated") is True
