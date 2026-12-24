"""依硬化溫度與時間（秒）估算反應程度、凝膠時間、烤完 Tg、反應到 95 % 所需時間（任務 P8-45）。公式與係數都來自任務卡 docs/tasks/P8-45-cure-kinetics-vitrification.md 第二節。

模型（使用者 2026-12-24 確認）：反應進行 → 凝膠 → Tg 升高 → 接近硬化溫度時玻璃化 → 擴散變慢 → 反應幾乎停住。
**反應變慢只由玻璃化造成；凝膠點只標示「從何時開始不溶」，不另外讓反應變慢。**不使用使用者的實測值。

1. 化學反應速率（一級，x 為限量官能基轉化率）：k(T) ＝ ln(1/0.95) ÷ t × exp[(E/R) × (1/T_iso − 1/T)]。
   T_iso 是 `catalyst_check.onset_estimate` 對硬化時間 t 換算後的恆溫起始溫度（5 % 轉化；已含催化劑用量、鄰位取代或實測 DSC 的修正），E 是同一列的活化能。
2. 玻璃化：k_eff ＝ k ÷ {1 ＋ exp[−40.2 × (T − Tg) ÷ (51.6 ＋ |T − Tg|)]}。Tg 是當下的 Tg（`cure_prediction.tg_at_conversion(Tg0, 完全固化 Tg, x)`；
   完全固化 Tg 取現有下限與上限的平均）。40.2 與 51.6 是 WLF 通用參數（17.44 × ln 10、51.6）；Tg ＝ T 時擴散與化學速率相等是本程式的假設。
3. dx/dt ＝ k_eff × (1 − x)，從 x ＝ 0 數值積分到 36,000 秒。令 y ＝ −ln(1 − x)，則 dy/dt ＝ k_eff(x)；以 s ＝ ln t 為自變數、四階 Runge–Kutta、
   固定每十倍時間 100 步（對數間隔）。步長減半時反應程度差遠小於 0.05 個百分點（測試驗證）。
4. 凝膠時間：x 達到第 1 層 `gelConversion` 的時間；95 % 時間同理；兩者最長算到 36,000 秒。
5. 範圍：T_iso 加減該列的 ±（10、20 或 30 °C）各重算一次（先用同一個硬化時間 t 算出 T_iso 再加減，k(T) 也用同一個 t）。
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


GAS_CONSTANT = 8.314  # J/(mol·K)
LN_95 = math.log(1.0 / 0.95)  # 起始溫度＝ 5 % 轉化＝ ln(1/0.95) ÷ t 的速率
WLF_C1 = 40.2  # 17.44 × ln 10
WLF_C2 = 51.6  # K
MAX_TIME_SEC = 36000.0
STEPS_PER_DECADE = 100
VITRIFIED_RATIO = 0.1  # 終點的 k_eff ÷ k 低於這個值＝已玻璃化
DONE_FRACTION = 0.95
CURVE_POINTS_PER_DECADE = 8

NOTE_START = "從膜到達硬化溫度開始算，不含升溫時間。"
NOTE_ONLY_MAIN = "只計入主要反應"
NOT_APPLICABLE_NEEDS_TEMP = "請在分析設定填硬化溫度"
NOT_APPLICABLE_NEEDS_EA = "缺活化能；在『用實測 DSC 校正』填兩種升溫速率就能算"
NO_GLASS_NOTE = "未計入玻璃化"
NO_GEL_TEXT = "理論上不會凝膠"


def tg_at_conversion(tg0_k: float, tg_inf_k: float, x: float) -> float:
    """沿用 `cure_prediction.tg_at_conversion`（Pascault & Williams 式 4、11）；延後匯入避免與 cure_prediction 循環匯入。"""
    from .cure_prediction import tg_at_conversion as _f

    return _f(tg0_k, tg_inf_k, x)


def _exp(a: float) -> float:
    return math.exp(max(min(a, 600.0), -745.0))


class Trajectory:
    """一次積分的結果：ln t 對 y（＝ −ln(1 − x)）的點列。"""

    def __init__(self, ts: list[float], ys: list[float], k0: float, k_chem: float, glass: bool) -> None:
        self.ts = ts
        self.ys = ys
        self.k0 = k0
        self.k_chem = k_chem
        self.glass = glass

    def y_at(self, t: float) -> float:
        ts, ys = self.ts, self.ys
        if t <= ts[0]:
            return ys[0] * t / ts[0]
        if t >= ts[-1]:
            return ys[-1]
        lo, hi = 0, len(ts) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ts[mid] <= t:
                lo = mid
            else:
                hi = mid
        w = (math.log(t) - math.log(ts[lo])) / (math.log(ts[hi]) - math.log(ts[lo]))
        return ys[lo] + w * (ys[hi] - ys[lo])

    def x_at(self, t: float) -> float:
        return 1.0 - math.exp(-self.y_at(t))

    def time_to(self, x: float) -> float | None:
        """轉化率第一次達到 x 的時間（秒）；36,000 秒內沒到回 None。"""
        if x <= 0:
            return 0.0
        target = -math.log(1.0 - min(x, 1.0 - 1e-15))
        ts, ys = self.ts, self.ys
        if ys[0] >= target:
            return ts[0] * target / ys[0] if ys[0] > 0 else ts[0]
        if ys[-1] < target:
            return None
        lo, hi = 0, len(ys) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ys[mid] < target:
                lo = mid
            else:
                hi = mid
        w = (target - ys[lo]) / (ys[hi] - ys[lo])
        return math.exp(math.log(ts[lo]) + w * (math.log(ts[hi]) - math.log(ts[lo])))


def rate_constant(t_iso_k: float, t_k: float, ea_j_mol: float, cure_time_sec: float) -> float:
    """k(T) ＝ ln(1/0.95) ÷ t × exp[(E/R) × (1/T_iso − 1/T)]（1/秒）。"""
    return LN_95 / cure_time_sec * _exp(ea_j_mol / GAS_CONSTANT * (1.0 / t_iso_k - 1.0 / t_k))


def vitrification_factor(t_k: float, tg_k: float) -> float:
    """k_eff ÷ k ＝ 1 ÷ {1 ＋ exp[−40.2 × (T − Tg) ÷ (51.6 ＋ |T − Tg|)]}。"""
    d = t_k - tg_k
    return 1.0 / (1.0 + math.exp(-WLF_C1 * d / (WLF_C2 + abs(d))))


def integrate(
    k: float,
    t_k: float,
    tg0_k: float | None,
    tg_inf_k: float | None,
    end_sec: float = MAX_TIME_SEC,
    steps_per_decade: int = STEPS_PER_DECADE,
) -> Trajectory:
    """dx/dt ＝ k_eff(x)(1 − x) 的數值積分（見模組說明第 3 點）。tg0_k 或 tg_inf_k 是 None ＝ 不計玻璃化（k_eff ＝ k）。"""
    glass = tg0_k is not None and tg_inf_k is not None

    def keff(y: float) -> float:
        if not glass:
            return k
        x = min(max(1.0 - math.exp(-y), 0.0), 1.0)
        return k * vitrification_factor(t_k, tg_at_conversion(tg0_k, tg_inf_k, x))  # type: ignore[arg-type]

    k0 = keff(0.0)
    if not (k0 > 1e-300):
        return Trajectory([1e-3, end_sec], [0.0, 0.0], 0.0, k, glass)
    t0 = max(min(1e-3, 1e-4 / k0), 1e-15)
    y = k0 * t0
    s = math.log(t0)
    s_end = math.log(end_sec)
    h = math.log(10.0) / steps_per_decade
    ts = [t0]
    ys = [y]

    def f(s_: float, y_: float) -> float:
        return math.exp(s_) * keff(y_)

    while s < s_end - 1e-12:
        hh = min(h, s_end - s)
        k1 = f(s, y)
        k2 = f(s + hh / 2, y + hh / 2 * k1)
        k3 = f(s + hh / 2, y + hh / 2 * k2)
        k4 = f(s + hh, y + hh * k3)
        y += hh / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        s += hh
        ts.append(math.exp(s))
        ys.append(y)
    return Trajectory(ts, ys, k0, k, glass)


class Run:
    """一個 T_iso 下的結果（主值、下限或上限各一次）。"""

    def __init__(
        self,
        t_iso_k: float,
        t_k: float,
        ea_j_mol: float,
        cure_time_sec: float,
        tg0_k: float | None,
        tg_inf_k: float | None,
        gel_conversion: float | None,
    ) -> None:
        self.t_iso_k = t_iso_k
        self.k = rate_constant(t_iso_k, t_k, ea_j_mol, cure_time_sec)
        self.traj = integrate(self.k, t_k, tg0_k, tg_inf_k)
        self.cure_time_sec = cure_time_sec
        self.x = self.traj.x_at(cure_time_sec)
        self.tg_k = None if tg0_k is None or tg_inf_k is None else tg_at_conversion(tg0_k, tg_inf_k, self.x)
        self.gel_sec = None if gel_conversion is None else self.traj.time_to(gel_conversion)
        self.t95_sec = self.traj.time_to(DONE_FRACTION)
        self.k_ratio = 1.0 if self.k <= 0 or tg0_k is None or tg_inf_k is None or self.tg_k is None else vitrification_factor(t_k, self.tg_k)


def log_grid(lo: float = 1.0, hi: float = MAX_TIME_SEC, per_decade: int = CURVE_POINTS_PER_DECADE) -> list[float]:
    n = max(int(math.ceil(math.log10(hi / lo) * per_decade)), 1)
    return [lo * (hi / lo) ** (i / n) for i in range(n + 1)]


def compute_kinetics(
    estimate: Mapping[str, Any] | None,
    cure_temp_c: float | None,
    tg0_k: float | None,
    tg_inf_range_k: Sequence[float] | None,
    gel_conversion: float | None,
    gel_possible: bool = True,
) -> dict[str, Any]:
    """一個反應的硬化動力學。

    estimate：`onset_estimate` 的結果（判定實際採用的那一個）。cure_temp_c：硬化溫度（°C）。tg0_k：固化前 Tg（K，None＝缺）。
    tg_inf_range_k：完全固化 Tg 的（下限, 上限）（K，None＝缺）；取平均。gel_conversion：第 1 層的凝膠轉化率（0–1；None＝理論上不凝膠）。
    回傳 status：'ok'（完整）、'no-glass'（缺固化前或完全固化 Tg：只算速率，標「未計入玻璃化」）、'missing'（缺硬化溫度或活化能等，附 reason）。
    """
    if cure_temp_c is None:
        return {"status": "missing", "reason": NOT_APPLICABLE_NEEDS_TEMP, "needs": "cureTemp"}
    if estimate is None or estimate.get("isothermalC") is None or estimate.get("eaKJMol") is None or not estimate["eaKJMol"] > 0:
        return {"status": "missing", "reason": NOT_APPLICABLE_NEEDS_EA, "needs": "ea"}
    cure_time_sec = round(float(estimate["cureTimeMin"]) * 60.0, 9)
    if not cure_time_sec > 0:
        return {"status": "missing", "reason": "硬化時間必須大於 0", "needs": "time"}
    ea = float(estimate["eaKJMol"]) * 1000.0
    t_k = cure_temp_c + 273.15
    t_iso_k = float(estimate["isothermalC"]) + 273.15
    pm = estimate.get("pmC")
    pm = 0.0 if pm is None else float(pm)

    tg_inf_k: float | None = None
    glass_problem: str | None = None
    if tg0_k is None or tg_inf_range_k is None:
        glass_problem = "缺固化前或完全固化 Tg"
    else:
        tg_inf_k = (tg_inf_range_k[0] + tg_inf_range_k[1]) / 2.0
        if not tg_inf_k > tg0_k:
            glass_problem = "完全固化 Tg 不高於固化前 Tg"
            tg_inf_k = None
    tg0_use = tg0_k if tg_inf_k is not None else None

    def make(iso: float) -> Run:
        return Run(iso, t_k, ea, cure_time_sec, tg0_use, tg_inf_k, gel_conversion if gel_possible else None)

    main = make(t_iso_k)
    slow = make(t_iso_k + pm)  # T_iso 較高＝反應較慢
    fast = make(t_iso_k - pm)
    glass = tg_inf_k is not None

    def pair(getter: Any) -> dict[str, float | None]:
        return {"value": getter(main), "low": getter(slow), "high": getter(fast)}

    conv = pair(lambda r: r.x)
    tg_after = pair(lambda r: None if r.tg_k is None else r.tg_k - 273.15) if glass else None

    # 凝膠時間
    gel: dict[str, Any]
    if not gel_possible or gel_conversion is None:
        gel = {"state": "no-gel", "text": NO_GEL_TEXT}
    else:
        t = main.gel_sec
        if t is None:
            gel = {"state": "never", "sec": None}
        elif t <= cure_time_sec * (1 + 1e-9):
            gel = {"state": "within", "sec": t}
        else:
            gel = {"state": "after", "sec": t}
        gel["lowSec"] = slow.gel_sec  # 慢的一次
        gel["highSec"] = fast.gel_sec
        gel["conversion"] = gel_conversion

    t95 = {"state": "ok" if main.t95_sec is not None else "unreachable", "sec": main.t95_sec, "lowSec": slow.t95_sec, "highSec": fast.t95_sec}

    grid = log_grid()
    curve = [{"sec": t, "x": main.traj.x_at(t), "low": slow.traj.x_at(t), "high": fast.traj.x_at(t)} for t in grid]

    out: dict[str, Any] = {
        "status": "ok" if glass else "no-glass",
        "reason": None if glass else glass_problem,
        "cureTempC": cure_temp_c,
        "cureTimeSec": cure_time_sec,
        "isothermalC": estimate["isothermalC"],
        "pmC": pm,
        "eaKJMol": estimate["eaKJMol"],
        "rateConstantPerSec": main.k,
        "glass": glass,
        "conversion": conv,
        "tgAfterC": tg_after,
        "tgInfUsedC": None if tg_inf_k is None else tg_inf_k - 273.15,
        "gel": gel,
        "t95": t95,
        "kRatio": main.k_ratio,
        "vitrified": glass and main.k_ratio < VITRIFIED_RATIO,
        "curve": curve,
        "startNote": NOTE_START,
    }
    return out
