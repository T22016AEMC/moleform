"""固化後膜的吸濕量（任務 P8-51）。

Table 18.14 是基團加成，所以固化造成的變化可以逐個反應加減：
    ΔW(反應) ＝ W(產物) − ΣW(反應物)（mol 水／每次反應；模型化合物見 cured_moisture_reactions.csv，兩側相同的部分互相抵消）
    配方吸濕量 ＝ 100·18·[ Σ成分莫耳數·W(成分) ＋ Σ反應次數·ΔW ] ÷ 固體質量 ÷ SCALE
反應次數：限量官能基全部反應；多個反應時依起始溫度由低到高取用官能基。
SCALE ＝ 4.52：5 種熱塑性塑膠（25 °C、50 % RH）與 5 種固化樹脂（飽和吸水）的「書值 ÷ 公開實測值」幾何平均。
"""

from __future__ import annotations

import csv
import os
from functools import lru_cache
from typing import Any, Mapping, Sequence

from .moisture import WATER_MOLAR_MASS, compute_moisture_raw
from .tables import DATA_DIR

SCALE = 4.52
FILE = "cured_moisture_reactions.csv"


@lru_cache(maxsize=1)
def load_reactions() -> dict[str, dict[str, Any]]:
    with open(os.path.join(DATA_DIR, FILE), encoding="utf-8-sig", newline="") as fh:
        return {r["rule_id"]: {**r, "n_a": int(r["n_a"]), "n_b": int(r["n_b"])} for r in csv.DictReader(fh)}


@lru_cache(maxsize=4096)
def _moles_water(smiles: str, rh: float) -> float:
    r = compute_moisture_raw(smiles, rh)
    if r["status"] == "ok":
        return float(r["molesWaterPerUnit"])
    if all(m.get("noGroups") for m in r.get("missingValues", [{}])):
        return 0.0  # 沒有任何吸濕基團
    raise ValueError(f"Table 18.14 在這個相對濕度沒有數值：{smiles}")


def delta_moles(rule_id: str, rh: float) -> float | None:
    """每次反應的莫耳含水量變化；表中沒有這條規則時回 None（吸濕基團不變）。"""
    r = load_reactions().get(rule_id)
    if r is None:
        return None
    return _moles_water(r["product"], rh) - sum(_moles_water(s, rh) for s in r["reactants"].split("."))


def group_moles(components: Sequence[Mapping[str, Any]], analyses: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """官能基 → 莫耳數（與 massRel 同一質量基準）。小分子：位點數 × 質量 ÷ 分子量；聚合物：每單元位點數 × 質量 ÷ 單元質量（不需要 Mn，端基不計）。"""
    from .copolymer import analyze_polymer_units

    out: dict[str, float] = {}
    for c, a in zip(components, analyses):
        mass = c.get("massRel")
        if not isinstance(mass, (int, float)) or isinstance(mass, bool) or not mass > 0:
            continue
        if a["isPolymer"]:
            unit = analyze_polymer_units(c["canonicalSmiles"], c.get("polymer"))
            if not unit["ok"]:
                continue
            counts, per = a["unitGroupCounts"], unit["mUnit"]
        else:
            counts, per = {g["groupId"]: len(g["sites"]) for g in a["groups"]}, a.get("molarMass")
        if not per:
            continue
        for gid, n in counts.items():
            out[gid] = out.get(gid, 0.0) + n * mass / per
    return out


def reaction_events(pairs: Sequence[Mapping[str, Any]], group_moles: Mapping[str, float]) -> list[tuple[str, float]]:
    """pairs：已依起始溫度排序的 [{ruleId, groupA, groupB}]（同一規則只列一次）；group_moles：官能基 → 配方中的莫耳數。回傳 [(ruleId, 反應次數)]。"""
    left = dict(group_moles)
    out: list[tuple[str, float]] = []
    for p in pairs:
        r = load_reactions().get(p["ruleId"])
        if r is None:
            continue
        n = left.get(p["groupA"], 0.0) / r["n_a"]
        if r["n_b"]:
            n = min(n, left.get(p["groupB"], 0.0) / r["n_b"])
        if not n > 0:
            continue
        left[p["groupA"]] -= n * r["n_a"]
        if r["n_b"]:
            left[p["groupB"]] -= n * r["n_b"]
        out.append((p["ruleId"], n))
    return out


def cured_value(uncured_value: float, solid_mass: float, events: Sequence[tuple[str, float]], rh: float) -> float:
    """uncured_value：compute_moisture_mixture 的 value（g 水／100 g，未除 SCALE）；solid_mass 與 events 用同一個質量基準。"""
    extra = sum(n * (delta_moles(rid, rh) or 0.0) for rid, n in events)
    return max(uncured_value + 100.0 * WATER_MOLAR_MASS * extra / solid_mass, 0.0) / SCALE
