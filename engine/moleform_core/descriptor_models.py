"""描述值 → 物性的校準關係（任務 P8-7；只用 numpy）。本卡只做比對，不接到任何既有計算或畫面。

關係式（先有物理意義的式子，再以少量描述值線性補正；每個物性最多 5 個描述值）：
- 密度：ρ ＝ k·M ÷ V_W(3D)，堆積係數 k ＝ b0 ＋ b1·芳香比例 ＋ b2·可轉動鍵/重原子 ＋ b3·氫鍵供體/重原子 ＋ b4·TPSA/SASA
  （k 是 V_W/V_m，van Krevelen 4.3 節以 V_W 比例估 V_m 的同一個量；芳香環堆積緊、柔性與極性影響堆積）。
- 折射率：Lorentz–Lorenz r ＝ (n²−1)/(n²+2) ＝ (4π/3)·N_A·α′ ÷ V_m；V_m 用上面的密度關係；
  r ＝ r_calc·(s0 ＋ s1·芳香比例)（校正極化率的整體尺度與芳香環的各向異性）。
- 介電常數：Clausius–Mossotti 加 Debye 取向項 (ε−1)/(ε+2) ＝ r_n ＋ g·μ²/V_m，r_n 用上面的折射率關係（電子極化），
  g 為唯一校準係數（含 Kirkwood 相關因子與玻璃態偶極凍結的比例）。
- Tg：Tg ＝ b0 ＋ b1·可轉動鍵/重原子 ＋ b2·芳香比例 ＋ b3·（環＋稠環）/重原子 ＋ b4·氫鍵供體/重原子 ＋ b5·μ²/V_W
  （剛性、極性、氫鍵；van Krevelen 6.2 節的定性因素）。
- 溶解度參數：δ² ＝ b0 ＋ b1·α′/V_W ＋ b2·μ²/V_W ＋ b3·100·氫鍵供體/V_W ＋ b4·TPSA/SASA
  （δ² 為內聚能密度：分散 ∝ 極化率密度、極性 ∝ 偶極密度、氫鍵 ∝ 供體密度）。
變體：「xtb」用 xtb 的 α′、μ²；「rdkit」用 RDKit 退路的 α′（Crippen MR）、μ²（Gasteiger）。兩者分別校準。
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np

from .csv_reader import parse_csv
from .tables import read_data_file

BENCHMARK_FILE = "benchmark_polymers.csv"
CALIBRATION_FILE = "descriptor_calibration.csv"
CALIBRATION_COLUMNS = ["物性", "變體", "項目", "係數", "說明", "校準筆數", "校準R²", "出處", "稽核狀態"]
PROPERTIES = ("density", "refractive_index", "dielectric_constant", "tg", "solubility_parameter")
VARIANTS = ("xtb", "rdkit")
A3_TO_CM3_MOL = 0.602214076
"""Å³/分子 → cm³/mol"""
LL_FACTOR = 4.0 * math.pi / 3.0 * A3_TO_CM3_MOL
"""(4π/3)·N_A，α′ 以 Å³、V_m 以 cm³/mol"""
TEST_EVERY = 4
"""分組規則：每個物性的可採用列依（名稱小寫, SMILES）排序，第 4、8、12… 筆（索引 % 4 == 3）為檢驗組，其餘為校準組。"""


def split_rows(rows: Sequence[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """固定分組規則（事先決定，不依結果調整）。rows 需有 名稱、重複單元 SMILES。"""
    ordered = sorted(rows, key=lambda r: (r["名稱"].casefold(), r["重複單元 SMILES"]))
    calib = [r for i, r in enumerate(ordered) if i % TEST_EVERY != TEST_EVERY - 1]
    test = [r for i, r in enumerate(ordered) if i % TEST_EVERY == TEST_EVERY - 1]
    return calib, test


def load_benchmark() -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(BENCHMARK_FILE))
    header = recs[0]
    return [dict(zip(header, r)) for r in recs[1:] if len(r) == len(header)]


def accepted(rows: Sequence[dict[str, str]], prop: str) -> list[dict[str, str]]:
    return [r for r in rows if r["物性"] == prop and r["採用"] == "是"]


# ---------------------------------------------------------------- 特徵


def base_features(desc: dict[str, Any], variant: str) -> dict[str, float]:
    """由 /descriptors 的結果取出各關係用的量（每單元）。"""
    d = desc["descriptors"]
    v = lambda k: float(d[k]["value"])  # noqa: E731
    if variant == "xtb":
        if desc["methods"]["polarizability"] != "xtb":
            raise ValueError("這筆描述值沒有 xtb 結果")
        alpha, mu2 = v("polarizability"), v("dipoleSquared")
    else:
        est = desc["rdkitEstimates"]
        alpha, mu2 = float(est["polarizability"]["value"]), float(est["dipoleSquared"]["value"])
    heavy = max(v("heavyAtoms"), 1.0)
    return {
        "M": v("molWeight"),
        "Vw": v("vdwVolume3d"),
        "VwM": v("vdwVolume3d") * A3_TO_CM3_MOL,
        "alpha": alpha,
        "mu2": mu2,
        "arom": v("aromaticFraction"),
        "rotH": v("rotatableBonds") / heavy,
        "hbdH": v("hbd") / heavy,
        "ringH": (v("rings") + v("fusedRings")) / heavy,
        "polar": v("tpsa") / v("sasa") if v("sasa") > 0 else 0.0,
        "hbdV": 100.0 * v("hbd") / v("vdwVolume3d"),
    }


TERMS: dict[str, list[tuple[str, str]]] = {
    "density": [("b0", "截距"), ("arom", "芳香比例"), ("rotH", "可轉動鍵/重原子"), ("hbdH", "氫鍵供體/重原子"), ("polar", "TPSA/SASA")],
    "refractive_index": [("s0", "r_calc 的尺度"), ("s1", "r_calc × 芳香比例")],
    "dielectric_constant": [("g", "μ²/V_m 的係數（D²·mol/cm³）")],
    "tg": [("b0", "截距（K）"), ("rotH", "可轉動鍵/重原子"), ("arom", "芳香比例"), ("ringH", "（環＋稠環）/重原子"), ("hbdH", "氫鍵供體/重原子"), ("mu2V", "μ²/V_W（D²/Å³）")],
    "solubility_parameter": [("b0", "截距（MPa）"), ("aV", "α′/V_W"), ("mu2V", "μ²/V_W（D²/Å³）"), ("hbdV", "100·氫鍵供體/V_W（1/Å³）"), ("polar", "TPSA/SASA")],
}


def _design(prop: str, f: dict[str, float], coefs: dict[str, dict[str, float]] | None) -> tuple[list[float], dict[str, float]]:
    """回傳（迴歸用的特徵列, 預測需要的中間量）。折射率與介電需要前一個關係的係數（coefs）。"""
    if prop == "density":
        return [1.0, f["arom"], f["rotH"], f["hbdH"], f["polar"]], {}
    if prop == "tg":
        return [1.0, f["rotH"], f["arom"], f["ringH"], f["hbdH"], f["mu2"] / f["Vw"]], {}
    if prop == "solubility_parameter":
        return [1.0, f["alpha"] / f["Vw"], f["mu2"] / f["Vw"], f["hbdV"], f["polar"]], {}
    assert coefs is not None
    vm = f["VwM"] / _linear(coefs["density"], "density", [1.0, f["arom"], f["rotH"], f["hbdH"], f["polar"]])
    r_calc = LL_FACTOR * f["alpha"] / vm
    if prop == "refractive_index":
        return [r_calc, r_calc * f["arom"]], {"vm": vm, "r_calc": r_calc}
    r_n = _linear(coefs["refractive_index"], "refractive_index", [r_calc, r_calc * f["arom"]])
    return [f["mu2"] / vm], {"vm": vm, "r_n": r_n}


def _linear(c: dict[str, float], prop: str, x: list[float]) -> float:
    return float(sum(c[name] * xi for (name, _), xi in zip(TERMS[prop], x)))


def target_transform(prop: str, y: float, f: dict[str, float], extra: dict[str, float]) -> float:
    """實測值 → 迴歸目標。"""
    if prop == "density":
        return y * f["VwM"] / f["M"]  # k
    if prop == "refractive_index":
        return (y * y - 1.0) / (y * y + 2.0)
    if prop == "dielectric_constant":
        return (y - 1.0) / (y + 2.0) - extra["r_n"]
    if prop == "solubility_parameter":
        return y * y
    return y


def output_transform(prop: str, t: float, f: dict[str, float], extra: dict[str, float]) -> float:
    """迴歸值 → 物性。"""
    if prop == "density":
        return t * f["M"] / f["VwM"]
    if prop == "refractive_index":
        r = min(max(t, 0.0), 0.95)
        return math.sqrt((1.0 + 2.0 * r) / (1.0 - r))
    if prop == "dielectric_constant":
        y = min(max(extra["r_n"] + t, 0.0), 0.95)
        return (1.0 + 2.0 * y) / (1.0 - y)
    if prop == "solubility_parameter":
        return math.sqrt(max(t, 1.0))
    return t


def fit(prop: str, feats: Sequence[dict[str, float]], ys: Sequence[float], coefs: dict[str, dict[str, float]]) -> tuple[dict[str, float], float]:
    """最小平方法；回傳（係數, 物性尺度上的校準 R²）。"""
    X, T, extras = [], [], []
    for f, y in zip(feats, ys):
        x, extra = _design(prop, f, coefs)
        X.append(x)
        T.append(target_transform(prop, y, f, extra))
        extras.append(extra)
    sol, *_ = np.linalg.lstsq(np.array(X, dtype=float), np.array(T, dtype=float), rcond=None)
    c = {name: float(v) for (name, _), v in zip(TERMS[prop], sol)}
    pred = [output_transform(prop, _linear(c, prop, x), f, e) for x, f, e in zip(X, feats, extras)]
    return c, r2(ys, pred)


def predict(prop: str, f: dict[str, float], coefs: dict[str, dict[str, float]]) -> float:
    x, extra = _design(prop, f, coefs)
    return output_transform(prop, _linear(coefs[prop], prop, x), f, extra)


def r2(y: Sequence[float], p: Sequence[float]) -> float:
    y_a, p_a = np.array(y, dtype=float), np.array(p, dtype=float)
    ss_tot = float(((y_a - y_a.mean()) ** 2).sum())
    return float("nan") if ss_tot == 0 else 1.0 - float(((y_a - p_a) ** 2).sum()) / ss_tot


def load_calibration() -> dict[str, dict[str, dict[str, float]]]:
    """descriptor_calibration.csv → {變體: {物性: {項目: 係數}}}。"""
    recs = parse_csv(read_data_file(CALIBRATION_FILE))
    if not recs or recs[0] != CALIBRATION_COLUMNS:
        raise ValueError(f"{CALIBRATION_FILE} 標題列與定義不一致")
    out: dict[str, dict[str, dict[str, float]]] = {}
    for r in recs[1:]:
        out.setdefault(r[1], {}).setdefault(r[0], {})[r[2]] = float(r[3])
    return out


def predict_all(desc: dict[str, Any], calibration: dict[str, dict[str, dict[str, float]]] | None = None) -> dict[str, Any]:
    """用一筆 /descriptors 結果預測五個物性；有 xtb 結果用 xtb 變體，否則用 rdkit 變體（標明）。"""
    cal = calibration or load_calibration()
    variant = "xtb" if desc["methods"]["polarizability"] == "xtb" else "rdkit"
    f = base_features(desc, variant)
    return {"variant": variant, "values": {p: predict(p, f, cal[variant]) for p in PROPERTIES}}
