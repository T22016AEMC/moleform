"""任務 P8-44 第三節：分解溫度 TdX 用公開實測值取代估算的三種情形。公式與係數都來自任務卡 docs/tasks/P8-44-reaction-onset-and-phenolic-td.md。

- C1　均聚物重複單元與 `td_tga_literature.csv`（FAA 報告 Table A-1，氮氣、10 K/min）的結構相同（標準化 SMILES，含連接點換寫法與切點輪轉）：
  Td95 ＝ `td5_c`、Td50 ＝ `td50_c`；Td99、Td98 以原算法（書的 Td,1/2 起點、一級反應）各級與 Td95 的差值由實測 Td95 平移；
  Td90 由實測 Td95 與 Td50 依原算法的比例內插。± 15 °C（本程式設定值）。
  任務 P11-5：另讀 `td_tga_supplement.csv`（只有 Td95、沒有 Td50）；其他等級同 C2 的反求方式。
  主鏈含橋環（加成型聚降冰片烯一類）而且書的基團加成算不出時，描述值估算嚴重偏高，回缺值。
- C2　單獨的酚醛樹脂（重複單元符合 P8-42 A 節酚醛條件、不含縮水甘油基）：Td95 ＝ 265 °C（`td_phenolic_literature.csv` 中 use ＝ anchor_neat 三筆平均後取整），
  ± 50 °C；其他等級：反求使 Td95 ＝ 265 °C 的起點 T₀，再用原算法算出。
- C3　固化後（環氧網路）：Td95 ＝ 358 °C（use ＝ anchor_cured 四筆平均後取整）；其他等級同 C2 的反求方式。
  是否顯示由 `cure_prediction.compute_td_cured` 判斷（環氧參與反應且占固體 ≥ 20 wt%）。
  任務 P8-47：± 改為 50 °C；Td95 依環氧連接濃度 X（mol/kg 固體）修正：1/T ＝ 1/631.15 ＋ (R ÷ 190000) × ln(X ÷ 3.44)，與 358 °C 的差限制在 ±20 °C
  （`cured_target_c`）；X 算不出時維持 358 °C。公式與係數來自任務卡 docs/tasks/P8-47-onset-and-cured-td-from-composition.md。

結構判斷只依結構（圖論與 SMARTS），不看名稱，也不為任何特定化合物寫分支（D53）。
"""

from __future__ import annotations

import csv
import io
import math
from functools import lru_cache
from typing import Any, Mapping

from rdkit import Chem

from . import td as _td
from .repeat_cut import all_cuts
from .tables import read_data_file

TGA_FILE = "td_tga_literature.csv"
SUPPLEMENT_FILE = "td_tga_supplement.csv"
PHENOLIC_FILE = "td_phenolic_literature.csv"

PUBLIC_ERROR_K = 15.0  # C1，本程式設定值
PHENOLIC_ERROR_K = 50.0  # C2，本程式設定值
CURED_ERROR_K = 50.0  # C3，本程式設定值（任務 P8-47 由 30 放寬為 50）
CURED_REF_EPOXY_MOL_KG = 3.44  # 任務 P8-47：苯酚酚醛與雙酚 A 環氧等當量時的環氧連接濃度（mol/kg）
CURED_EA_J_MOL = 190000.0  # 任務 P8-47：本程式設定值
CURED_SHIFT_MAX_C = 20.0  # 任務 P8-47：與 358 °C 的差的上限（±，°C）
GAS_CONSTANT = 8.314  # J/(mol·K)
PHENOLIC_USE = "anchor_neat"
CURED_USE = "anchor_cured"

METHOD_PUBLIC = "publicMeasured"
METHOD_PHENOLIC = "phenolicPublic"
METHOD_CURED = "curedEpoxy"
LABEL_PUBLIC = "公開實測值"
LABEL_PHENOLIC = "酚醛公開值"
LABEL_CURED = "環氧網路公開值"

NOTE_PUBLIC = "公開實測值（FAA 報告 Table A-1，氮氣、10 K/min）；± 15 °C 是本程式設定值；Td99、Td98、Td90 由實測 Td95、Td50 依原算法的級差換算"
NOTE_PUBLIC_TD95 = "公開實測值（氮氣、10 K/min，失重 5 %）；± 15 °C 是本程式設定值；文獻只有 Td95，其他等級由它換算"
BRIDGED_REASON = "主鏈含橋環，書的基團表沒有涵蓋，描述值估算會嚴重偏高，算不準"
NOTE_PHENOLIC = (
    "酚醛公開值：Td95 ＝ 265 °C（公開值 256、300、240 三筆的平均，條件不一）；± 50 °C 是本程式設定值。"
    "未固化酚醛的低分子量成分會先揮發，分子量越低、游離酚越多，實際越低。酚醛會成炭，Td50 只供參考"
)
NOTE_CURED = (
    "環氧網路公開值：起點 Td95 ＝ 358 °C（固化後的環氧／酚醛網路公開值 4 筆的平均：350、355、362、364，條件不一），再依環氧連接濃度修正。"
    "環氧連接越多，越早開始分解；公開數據只部分支持這個趨勢，相差不到 10 °C 時視為差不多。修正最多 ± 20 °C。"
    "起點（358 °C）是公開文獻值；活化能 190 kJ/mol、修正上限與 ± 50 °C 是本程式設定值（雙酚 A 環氧＋酚醛 Td5 413 °C，20 K/min，所以 ± 放寬）。"
    "只看環氧與酚醛為主的網路；其他硬化劑、填料、阻燃劑會改變結果"
)
NOTE_CURED_NO_CORRECTION = "未依配方修正"


class TdPublicError(Exception):
    pass


def _read(name: str) -> list[dict[str, str]]:
    text = read_data_file(name).lstrip("\ufeff")
    return list(csv.DictReader(io.StringIO(text, newline="")))


def structure_keys(smiles: str) -> frozenset[str]:
    """重複單元的標準化鍵：去掉原子對應編號後，所有切點寫法的 canonical SMILES。解析失敗回空集合。"""
    mol = Chem.MolFromSmiles(smiles) if isinstance(smiles, str) and smiles.strip() != "" else None
    if mol is None:
        return frozenset()
    for a in mol.GetAtoms():
        a.SetAtomMapNum(0)
    plain = Chem.MolToSmiles(mol)
    return frozenset(c.canonical for c in all_cuts(plain))


@lru_cache(maxsize=1)
def _tga_rows() -> tuple[dict[str, Any], ...]:
    out: list[dict[str, Any]] = []
    for r in (*_read(TGA_FILE), *_read(SUPPLEMENT_FILE)):
        keys = structure_keys(r["smiles"])
        if not keys:
            raise TdPublicError(f"分解溫度實測表 {r['id']}：SMILES 無法解析")
        out.append({**r, "td5": float(r["td5_c"]), "td50": float(r["td50_c"]) if r["td50_c"] != "" else None, "keys": keys})
    return tuple(out)


def tga_match(smiles: str) -> dict[str, Any] | None:
    """C1：與 td_tga_literature.csv 結構相同的列；沒有回 None。"""
    keys = structure_keys(smiles)
    if not keys:
        return None
    return next((r for r in _tga_rows() if keys & r["keys"]), None)


@lru_cache(maxsize=1)
def _anchors() -> dict[str, float]:
    by_use: dict[str, list[float]] = {}
    for r in _read(PHENOLIC_FILE):
        by_use.setdefault(r["use"], []).append(float(r["td5_c"]))
    return {u: sum(v) / len(v) for u, v in by_use.items()}


def phenolic_anchor_c() -> float:
    """C2：未固化酚醛 Td95（°C）＝ anchor_neat 的平均（265.3）取整。"""
    return float(round(_anchors()[PHENOLIC_USE]))


def cured_anchor_c() -> float:
    """C3：固化後環氧網路 Td95（°C）＝ anchor_cured 的平均（357.75）取整。"""
    return float(round(_anchors()[CURED_USE]))


def t0_for_level(level: int, target_k: float) -> float:
    """反求起點 T₀（K），使 `td.td_at_level(T₀, level)` ＝ target_k（TdX 隨 T₀ 單調增加；二分法，容許 0.001 K）。"""
    lo, hi = 150.0, 1500.0
    if not (_td.td_at_level(lo, level) <= target_k <= _td.td_at_level(hi, level)):
        raise TdPublicError(f"Td{level} ＝ {target_k - 273.15:.0f} °C 超出可反求的範圍")
    while hi - lo > 1e-3:
        mid = (lo + hi) / 2.0
        if _td.td_at_level(mid, level) < target_k:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def levels_from_anchor(level_anchor: int, target_k: float) -> tuple[float, dict[int, float]]:
    """C2、C3：反求使 Td95 ＝ target_k 的 T₀，再用原算法算出五個等級。回傳 (T₀, {X: TdX（K）})。"""
    t0 = t0_for_level(level_anchor, target_k)
    return t0, _td.td_levels(t0)


def levels_from_public(match: Mapping[str, Any], orig_t0_k: float) -> dict[int, float]:
    """C1：Td95、Td50 用實測值；Td99、Td98 由原算法的差值平移；Td90 依原算法的比例內插。"""
    orig = _td.td_levels(orig_t0_k)
    t95, t50 = match["td5"] + 273.15, match["td50"] + 273.15
    out = {95: t95, 50: t50}
    for x in (99, 98):
        out[x] = t95 + (orig[x] - orig[95])
    denom = orig[50] - orig[95]
    out[90] = t95 + ((orig[90] - orig[95]) / denom if denom != 0 else 0.0) * (t50 - t95)
    return out


def _quantity(q: Mapping[str, Any], level: int, levels: Mapping[int, float], t0: float, *, method: str, label: str, unc_k: float, note: str, basis: str, status: str = "literature", unit: str | None = None) -> dict[str, Any]:
    return {
        **q,
        **({} if unit is None else {"unit": unit}),
        "value": levels[level],
        "status": status,
        "method": method,
        "methodLabel": label,
        "uncertainty": {"value": unc_k, "unit": "K", "n": None, "basis": basis},
        "note": note,
        "t0K": t0,
        "level": level,
        "levels": {str(x): {"tdK": v, "tdC": v - 273.15} for x, v in levels.items()},
        "source": f"{label}：{basis}",
    }


def bridged_backbone(smiles: str) -> bool:
    """任務 P11-5：主鏈經過含橋頭原子的環（加成型聚降冰片烯一類）。側鏈的降冰片基、金剛烷基不算。"""
    from rdkit.Chem import rdMolDescriptors

    from .fill_p8_10 import _main_chain

    mol = Chem.MolFromSmiles(smiles)
    chain = None if mol is None else _main_chain(mol)
    if not chain:
        return False
    heads: list[int] = []
    rdMolDescriptors.CalcNumBridgeheadAtoms(mol, atoms=heads)
    bridged = {i for ring in mol.GetRingInfo().AtomRings() if set(ring) & set(heads) for i in ring}
    return bool(set(chain) & bridged)


def td_level_for_spec(spec: Mapping[str, Any], level: int) -> dict[str, Any]:
    """分解溫度 TdX（quantity 形式）：C1（公開實測值）＞ C2（單獨的酚醛）＞ 原本的估算（`fill_p8_10.td_level_quantity`）。
    只有均聚物（單一重複單元）套用 C1、C2；共聚物維持原算法。"""
    from . import fill_p8_10 as fill
    from . import uncured_tg as ut

    units = fill._units(spec)
    if len(units) == 1:
        smiles = units[0][0]
        match = tga_match(smiles)
        if match is not None:
            base = fill.resolve_temperature("td", spec)
            basis = f"{match['polymer']}，{match['source']}"
            if match["td50"] is None:
                t0, levels = levels_from_anchor(95, match["td5"] + 273.15)
                return _quantity(base, level, levels, t0, method=METHOD_PUBLIC, label=LABEL_PUBLIC, unc_k=PUBLIC_ERROR_K, note=NOTE_PUBLIC_TD95, basis=basis)
            levels = levels_from_public(match, base["value"])
            return _quantity(base, level, levels, base["value"], method=METHOD_PUBLIC, label=LABEL_PUBLIC, unc_k=PUBLIC_ERROR_K, note=NOTE_PUBLIC, basis=basis)
        if ut.is_novolac_like_unit(smiles) and ut.glycidyl_count(smiles) == 0:
            target = phenolic_anchor_c() + 273.15
            t0, levels = levels_from_anchor(95, target)
            return _quantity({}, level, levels, t0, method=METHOD_PHENOLIC, label=LABEL_PHENOLIC, unc_k=PHENOLIC_ERROR_K, note=NOTE_PHENOLIC,
                             basis="未固化酚醛 3 筆公開值的平均（DOT/FAA/AR-05/14 Table A-1、ACS Omega 11(18) 26206、ResearchGate 326241893）", unit="K", status="predicted")
    if any(bridged_backbone(s) and fill.td_uses_descriptor(s) for s, _x in units):
        return {"value": None, "unit": "K", "source": "—", "status": "missing", "method": None, "note": "", "level": level, "reason": BRIDGED_REASON}
    return fill.td_level_quantity(fill.resolve_temperature("td", spec), level)


def cured_target_c(epoxy_mol_kg: float | None) -> tuple[float, float | None]:
    """任務 P8-47 第二節：固化後 Td95（°C）與修正量（°C）。1/T ＝ 1/631.15 ＋ (R ÷ 190000) × ln(X ÷ 3.44)（T 用 K），
    與 358 °C 的差限制在 ±20 °C。X 算不出（None 或不是正數）時回（358, None）。"""
    anchor = cured_anchor_c()
    if epoxy_mol_kg is None or not epoxy_mol_kg > 0:
        return anchor, None
    t_k = 1.0 / (1.0 / (anchor + 273.15) + (GAS_CONSTANT / CURED_EA_J_MOL) * math.log(epoxy_mol_kg / CURED_REF_EPOXY_MOL_KG))
    shift = min(max(t_k - 273.15 - anchor, -CURED_SHIFT_MAX_C), CURED_SHIFT_MAX_C)
    return anchor + shift, shift


def cured_td(level: int, epoxy_mol_kg: float | None = None) -> dict[str, Any]:
    """C3：固化後（環氧網路）的 TdX。epoxy_mol_kg（環氧連接濃度，mol/kg 固體）有給時 Td95 依它修正（任務 P8-47）。"""
    target_c, shift = cured_target_c(epoxy_mol_kg)
    target = target_c + 273.15
    t0, levels = levels_from_anchor(95, target)
    return {
        "value": levels[level],
        "unit": "K",
        "status": "predicted",
        "method": METHOD_CURED,
        "methodLabel": LABEL_CURED,
        "uncertainty": {"value": CURED_ERROR_K, "unit": "K", "n": None, "basis": "固化後環氧／酚醛網路 4 筆公開值的平均（PMC6818113、Chulalongkorn Univ. 論文、PMC8459366、Virginia Tech 論文）；依環氧連接濃度的修正與 ± 50 °C 是本程式設定值"},
        "note": NOTE_CURED if shift is not None else f"{NOTE_CURED}；{NOTE_CURED_NO_CORRECTION}",
        "t0K": t0,
        "level": level,
        "levels": {str(x): {"tdK": v, "tdC": v - 273.15} for x, v in levels.items()},
        "epoxyMolKg": epoxy_mol_kg if shift is not None else None,
        "tdShiftC": shift,
    }
