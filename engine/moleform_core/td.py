"""半分解溫度 Td,1/2（van Krevelen Yd,1/2 基團貢獻）。任務 P6B（PLAN 6.4；D62：新計算直接寫在 Python，沒有 TypeScript 對應）。

方法（van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 21.2.2 節，書頁 767）：
- M·Td,1/2 = Yd,1/2 = Σ Ni·Yd,1/2,i（式 21.4，Table 21.2）；Td,1/2 = 1000·ΣYd,1/2,i ÷ M（K）。M 為重複單元分子量（本專案的原子量表加總）。
- 基團切分沿用 Yg 的切分程式（tg.compute_tg_book），資料表換成 `yd_groups.csv`（Table 21.2）；共軛狀態（n／c／cc）、–C(CH3)2– 自由／受阻的判定規則與 Tg 相同。
- Td,1/2 是書定義的「半分解溫度」（書的數據約 3 K/min，書頁 765）。任務 P8-40 起結果頁的「分解溫度」改成 TdX（X ＝ 99、98、95、90、50，預設 95）：
  以 Td,1/2 為起點 T₀、活化能 E ＝ T₀ − 423（kJ/mol，最小 60；書式 21.3，書頁 766），一級反應、固定升溫速率，先換算成 10 K/min 的 Td50，
  再依剩餘重量換算到 TdX（見 `td_levels`）。Td,1/2 本身（書的基團加成或新方法）不變，Tm 的可結晶判斷仍用它。
- 不做：書中兩個值卻沒說明條件的 –C(=O)–O–、–C(=O)NH–（回報缺基團）、受阻 –C(CH3)2–，以及 Table 21.2 沒有 SMARTS 的基團（回報缺基團）。
"""

from __future__ import annotations

import math
from typing import Any

from . import tg as _tg
from .y_tables import yd_yg_rows

TD_MODEL = (
    "van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 21.2.2 節式 21.4："
    "Td,1/2 = 1000·ΣYd,1/2,i ÷ M（Yd,1/2,i：K·kg/mol；M：g/mol；Table 21.2）"
)
TD_DISCLAIMER = (
    "本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。"
)
TD_NOTES = (
    "起點是書定義的半分解溫度 Td,1/2（書的數據約 3 K/min）；TdX 由它依一級反應、固定升溫速率換算到 10 K/min 的 TGA（氮氣）。"
    "高成炭材料（酚醛、聚醯亞胺）以總重算的 Td95 會比計算值高；殘留溶劑、水分與未反應小分子會讓實測 Td95、Td98 明顯偏低；空氣中測會不同。"
)
TD_UNIT = "K"

# ---------------------------------------------------------------- TdX 換算（任務 P8-40）

R_GAS = 8.314  # J/(mol·K)
TD_LEVELS = (99, 98, 95, 90, 50)
"""可選的 X：升溫到剩下 X % 重量時的溫度。"""
DEFAULT_TD_LEVEL = 95
BOOK_RATE_K_MIN = 3.0
"""書的 Td,1/2 數據的升溫速率（書頁 765）。"""
TGA_RATE_K_MIN = 10.0
E_OFFSET_K = 423.0
E_MIN_KJ = 60.0
TOLERANCE_K = 0.01
PM_TD50_K = 54.0
PM_OTHER_K = 50.0
"""預估誤差：對 FAA 報告 25 個聚合物比較的均方根（Td50 54.3 K、Td95 50.3 K）取整；原模型誤差較大時用較大者。"""
PM_N = 25


def level_label(level: int) -> str:
    """「Td95（失重 5 %）」。"""
    return f"Td{level}（失重 {100 - level} %）"


def check_level(value: object) -> int:
    """請求的 tdLevel：99、98、95、90、50 的整數；其他拋 ValueError。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value or int(value) not in TD_LEVELS:
        raise ValueError(f"tdLevel 必須是 {'、'.join(str(x) for x in TD_LEVELS)} 之一")
    return int(value)


def activation_energy(t0_k: float) -> float:
    """活化能 E（J/mol）＝ (T₀ − 423) kJ/mol，最小 60 kJ/mol（書式 21.3）。"""
    return max(t0_k - E_OFFSET_K, E_MIN_KJ) * 1000.0


def _g(t: float, t_ref: float, e: float) -> float:
    """2·ln(T/Tref) − (E/R)(1/T − 1/Tref)：T 的遞增函數。"""
    return 2.0 * math.log(t / t_ref) - (e / R_GAS) * (1.0 / t - 1.0 / t_ref)


def _solve(t_ref: float, e: float, rhs: float) -> float:
    """二分法解 _g(T) ＝ rhs，容許 0.01 K。"""
    lo, hi = t_ref, t_ref
    step = 50.0
    while _g(lo, t_ref, e) > rhs:
        lo = max(lo - step, 1.0)
        step *= 2
    step = 50.0
    while _g(hi, t_ref, e) < rhs:
        hi += step
        step *= 2
    while hi - lo > TOLERANCE_K:
        mid = (lo + hi) / 2.0
        if _g(mid, t_ref, e) < rhs:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def td50_at_10k(t0_k: float) -> float:
    """書的 Td,1/2（約 3 K/min）換算到 10 K/min 的 Td50（K）：2·ln(T50/T₀) − (E/R)(1/T50 − 1/T₀) ＝ ln(10/3)。"""
    return _solve(t0_k, activation_energy(t0_k), math.log(TGA_RATE_K_MIN / BOOK_RATE_K_MIN))


def td_at_level(t0_k: float, level: int) -> float:
    """剩下 X ％重量時的溫度 TdX（K，10 K/min）。x ＝ 1 − X/100（失重分率）：2·ln(T/T50) − (E/R)(1/T − 1/T50) ＝ ln[−ln(1−x) ÷ ln 2]。"""
    if level not in TD_LEVELS:
        raise ValueError(f"tdLevel 必須是 {'、'.join(str(x) for x in TD_LEVELS)} 之一")
    t50 = td50_at_10k(t0_k)
    if level == 50:
        return t50
    x = 1.0 - level / 100.0
    return _solve(t50, activation_energy(t0_k), math.log(-math.log(1.0 - x) / math.log(2.0)))


def td_levels(t0_k: float) -> dict[int, float]:
    """五個 X 的 TdX（K）。"""
    return {x: td_at_level(t0_k, x) for x in TD_LEVELS}


def pm_floor_k(level: int) -> float:
    return PM_TD50_K if level == 50 else PM_OTHER_K


def level_uncertainty(level: int, original: dict[str, Any] | None) -> dict[str, Any]:
    """TdX 的預估誤差（K）：Td50 用 54 K、其他用 50 K；原 Td,1/2 的誤差較大時用較大者。"""
    floor = pm_floor_k(level)
    base = {"value": floor, "unit": "K", "n": PM_N,
            "basis": f"依 {PM_N} 個已知聚合物對 FAA 報告 Td 的比較（均方根，氮氣、10 K/min）", "source": "engine/scripts/p8_40_td_check.py（src/data/td_tga_literature.csv）"}
    if original and original.get("unit", "K") == "K" and isinstance(original.get("value"), (int, float)) and original["value"] > floor:
        return {**original, "basis": f"{original.get('basis', '')}（原 Td,1/2 模型的誤差比 TGA 比較的均方根大，取較大者）"}
    return base


def compute_td(smiles: str) -> dict[str, Any]:
    """聚合物重複單元（含 `*`）的 Td,1/2。status：ok／missing／invalid。"""
    res = _tg.compute_tg_book(smiles, yd_yg_rows())
    if res["status"] == "invalid":
        return res
    if res["status"] == "missing":
        return {"status": "missing", "smiles": smiles, "polymer": res["polymer"], "groups": res["groups"], "missing": res["missing"]}
    mass = res["formulaMass"]
    if mass is None or mass == 0:
        return {"status": "invalid", "smiles": smiles, "message": "重複單元分子量無法計算（原子量表沒有的元素）"}
    sum_yd = res["sumYg"]
    td_k = 1000 * sum_yd / mass
    if not math.isfinite(td_k):
        return {"status": "invalid", "smiles": smiles, "message": "沒有可計算的基團（沒有重原子）"}
    groups = [{**x, "ydi": x["ygi"]} for x in res["groups"]]
    for x in groups:
        del x["ygi"]
        del x["mi"]
    return {
        "status": "ok",
        "smiles": smiles,
        "polymer": res["polymer"],
        "tdK": td_k,
        "tdC": td_k - 273.15,
        "sumYd": sum_yd,
        "unitMass": mass,
        "groups": groups,
        "containsTentative": any(x["tentative"] for x in groups),
        "sources": list(dict.fromkeys(x["source"] for x in groups)),
    }
