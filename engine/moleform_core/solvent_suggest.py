"""優化頁 B「溶劑建議」（任務 P8-31 第 7–11 點）：對一個聚合物，列出溶劑資料表的單一溶劑與所有兩兩雙溶劑組合（體積比 10:90 … 90:10）中 RED < 1 的候選。

不另寫公式，每個值都走既有的函式：
- 聚合物 HSP：呼叫端傳入分析時已算好的值（與溶劑篩選相同）；R0：`hsp.resolve_r0`（與結果頁溶解性同一個順序與預設值）。
- 雙溶劑的 HSP：`hsp.mix_solvents(basis="volume")`（體積分率線性加權，Hansen 2007 書頁 40），與結果頁混合溶劑同一個函式。
- Ra、RED：`hsp.hansen_ra`、RED ＝ Ra ÷ R0（與結果頁溶解性同一個算式）。
- 25 °C 黏度：單一溶劑 `viscosity.solvent_viscosity`（文獻值 ＞ Joback 換算／估算），雙溶劑 `viscosity.mixture_viscosity`（Grunberg–Nissan，Gij ＝ 0；
  莫耳分率由體積比與各溶劑密度換算成質量，再除以分子量）。算不出的標缺值並寫原因，不省略該列。
- 沸點：溶劑資料表的 boiling_point（°C）；雙溶劑列兩個。
- 含水的雙溶劑（任務 P8-32）：只保留另一個溶劑與水「互溶」（solvents.csv 的 water_miscibility ＝ miscible）的組合，所有比例照算；
  partial（部分互溶）與 immiscible（幾乎不互溶）的溶劑不和水組成雙溶劑（沒有各比例的互溶上限資料，寧可少列）。水單一溶劑照常列出；
  不含水的雙溶劑不另外檢查互溶（表內其他 21 個有機溶劑兩兩互溶）。
- 審核狀態：該溶劑的 HSP 三個分量（hsp_d、hsp_p、hsp_h）在資料表裡的 review_status，三個都 approved 才是 approved，否則 pending；雙溶劑取兩者較差的。
"""

from __future__ import annotations

from typing import Any, Mapping

from . import hsp as _hsp
from . import solvents as _sv
from . import viscosity as _visc

#: 雙溶劑的體積比（第一個溶劑的體積百分比）
RATIOS: tuple[int, ...] = tuple(range(10, 100, 10))
TEMPERATURE_C = 25.0
WATER_ID = "water"
SUGGEST_MODEL = "溶劑建議：單一溶劑與雙溶劑（體積比 10:90 … 90:10）的 RED；混合 HSP 依體積分率線性合併（Hansen 2007 書頁 40）"


def water_pair_allowed(a: _sv.Solvent, b: _sv.Solvent) -> bool:
    """雙溶劑是否可列：含水時，另一個溶劑必須與水互溶（miscible）；不含水一律可。"""
    if WATER_ID not in (a.id, b.id):
        return True
    other = b if a.id == WATER_ID else a
    return _sv.water_miscibility(other.id) == "miscible"


def _review(s: _sv.Solvent) -> str:
    rows = [s.pick(k) for k in ("hsp_d", "hsp_p", "hsp_h")]
    return "approved" if all(r is not None and r.review_status == "approved" for r in rows) else "pending"


def _bp(s: _sv.Solvent) -> dict[str, Any]:
    r = s.pick("boiling_point")
    return {"value": None, "unit": "°C"} if r is None else {"value": r.value, "unit": r.unit}


def _eta_view(q: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"value": q.get("value"), "unit": q.get("unit"), "status": q.get("status")}
    if q.get("value") is None:
        out["reason"] = q.get("reason", "算不出")
    elif isinstance(q.get("uncertainty"), Mapping):
        out["uncertaintyPercent"] = q["uncertainty"].get("relativePercent")
    if q.get("method"):
        out["method"] = q["method"]
    return out


def suggest_solvents(polymer_smiles: str, polymer_hsp: Mapping[str, float], ratios: tuple[int, ...] = RATIOS, acid: bool = False) -> dict[str, Any]:
    """候選清單（只含 RED < 1 的；排序由呼叫端依使用者選的欄位做）。回傳 singles、pairs 與用的 R0。
    任務 P8-52：acid ＝ 聚合物的羧酸含量達門檻時，NMP、DMAc、DMF、DMSO 這四個單一溶劑（在溶劑資料表且有 HSP）一定列入，標 acidBase（RED 照算照回傳）。"""
    rr = _hsp.resolve_r0(polymer_smiles, True)
    r0 = rr["r0"]
    d, p, h = (float(polymer_hsp[k]) for k in ("deltaD", "deltaP", "deltaH"))
    table = _sv.load_solvents()
    usable: list[_sv.Solvent] = []
    skipped: list[str] = []
    for sid in sorted(table):
        s = table[sid]
        if any(s.pick(k) is None for k in ("hsp_d", "hsp_p", "hsp_h")):
            skipped.append(s.name_zh or s.name_en or sid)
        else:
            usable.append(s)
    visc = {s.id: _visc.solvent_viscosity({"solventId": s.id}, TEMPERATURE_C) for s in usable}
    judge_default = rr["default"]

    def head(s: _sv.Solvent) -> dict[str, Any]:
        return {"id": s.id, "nameZh": s.name_zh, "nameEn": s.name_en}

    singles: list[dict[str, Any]] = []
    for s in usable:
        vals = [s.pick(k).value for k in ("hsp_d", "hsp_p", "hsp_h")]  # type: ignore[union-attr]
        ra = _hsp.hansen_ra(d, p, h, vals[0], vals[1], vals[2])
        red = ra / r0
        acid_row = acid and s.id in _hsp.STRONG_HBA_SOLVENT_IDS
        if red < 1.0 or acid_row:
            singles.append(
                {"kind": "single", "solvents": [head(s)], "volumePct": [100], "ra": ra, "red": red, "hsp": {"deltaD": vals[0], "deltaP": vals[1], "deltaH": vals[2]},
                 "boilingPoint": [_bp(s)], "viscosity": _eta_view(visc[s.id]["atTemperature"]), "reviewStatus": _review(s), **({"acidBase": True} if acid_row else {})}  # fmt: skip
            )
    pairs: list[dict[str, Any]] = []
    total_pairs = 0
    excluded_pairs = 0  # 含水但另一個溶劑不與水互溶而排除的組合數（含各比例）
    for i in range(len(usable)):
        for j in range(i + 1, len(usable)):
            a, b = usable[i], usable[j]
            if not water_pair_allowed(a, b):
                excluded_pairs += len(ratios)
                continue
            for pct in ratios:
                total_pairs += 1
                mix = _hsp.mix_solvents([{"solventId": a.id, "amount": float(pct)}, {"solventId": b.id, "amount": float(100 - pct)}], "volume")
                if mix["status"] != "ok":
                    continue
                m = mix["hsp"]
                ra = _hsp.hansen_ra(d, p, h, m["deltaD"], m["deltaP"], m["deltaH"])
                red = ra / r0
                if not red < 1.0:
                    continue
                masses = [{"massG": c["volumeFraction"] * c["density"]["value"]} for c in mix["components"]]
                mv = _visc.mixture_viscosity([visc[a.id], visc[b.id]], masses, TEMPERATURE_C)
                pairs.append(
                    {"kind": "pair", "solvents": [head(a), head(b)], "volumePct": [pct, 100 - pct], "ra": ra, "red": red,
                     "hsp": {"deltaD": m["deltaD"], "deltaP": m["deltaP"], "deltaH": m["deltaH"]}, "boilingPoint": [_bp(a), _bp(b)],
                     "viscosity": _eta_view(mv["viscosity"]), "reviewStatus": "approved" if _review(a) == "approved" and _review(b) == "approved" else "pending"}  # fmt: skip
                )
    singles.sort(key=lambda r: (not r.get("acidBase", False), r["red"], r["solvents"][0]["id"]))
    pairs.sort(key=lambda r: (r["red"], r["solvents"][0]["id"], r["solvents"][1]["id"], r["volumePct"][0]))
    return {
        "status": "ok", "r0": {"value": r0, "unit": _hsp.HSP_UNIT, "source": rr["source"]}, "r0Default": judge_default, "singles": singles, "pairs": pairs,
        "counts": {"solvents": len(usable), "pairCandidates": total_pairs, "waterPairsExcluded": excluded_pairs}, "skipped": skipped, "model": SUGGEST_MODEL,
        "models": {"ra": _hsp.RA_MODEL, "red": _hsp.RED_MODEL, "mix": _hsp.MIX_MODEL},
        "notes": [_hsp.TREND_NOTE, "溶劑的 HSP 是溶劑資料表 25 °C 的值", "雙溶劑的黏度用 Grunberg–Nissan（Gij ＝ 0），沒有校正交互作用", "含水的雙溶劑只列與水互溶的溶劑"], "disclaimer": _hsp.HSP_DISCLAIMER,
    }  # fmt: skip
