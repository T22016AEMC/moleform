"""任務 P6A：混合密度、混合介電常數、共聚比例掃描（PLAN 6.7 剩餘；D62：新計算模組直接寫在 Python，沒有 TS 版）。

公式為標準混合法則（出處「待使用者審」，見 docs/MODELS.md）。缺值一律回報 missing，不猜；加總一律用明確迴圈。
共聚比例掃描只呼叫現有模組（tg、tg_mixing.fox_mix、vm、dielectric、free_volume、repeat_unit）；沒有新的參數或資料表。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from . import component_density as _cd
from . import dielectric as _de
from . import free_volume as _fv
from . import method_catalog as _mc
from . import property_methods as _pm
from . import vm as _vm
from .repeat_unit import analyze_repeat_unit
from .tg import compute_tg
from .tg_mixing import fox_mix

FRACTION_SUM_TOLERANCE = 1e-6
MAX_COMPONENTS = 200

DENSITY_MODEL = "理想體積加成混合密度：1/ρ_mix = Σ(w_i/ρ_i)（w_i 為質量分率；無過量體積）。公式為標準混合法則，出處待使用者審"
DENSITY_NOTE = "理想混合，未含過量體積"
DIELECTRIC_MODEL = (
    "混合介電常數：Wiener 並聯上界 ε = Σφ_i·ε_i、Wiener 串聯下界 1/ε = Σφ_i/ε_i、Lichtenecker 對數混合 ln ε = Σφ_i·ln ε_i（估計值；φ_i 為體積分率）。"
    "公式為標準混合法則，出處待使用者審"
)
DIELECTRIC_NOTE = "參考趨勢，非精確值"
SCAN_MODEL = (
    "共聚比例掃描（Random，莫耳分率 x 為單元 A）：Tg 用 Fox 式 1/Tg = Σwᵢ/Tgᵢ（wᵢ ＝ xᵢMᵢ 正規化，Tgᵢ 為單元均聚物的基團貢獻 Tg）；"
    "密度 = Σxᵢ·Mᵢ ÷ Σxᵢ·Vmᵢ；ε 用式 (11.8) ε = (Σxᵢ·P_Vᵢ ÷ Σxᵢ·Mᵢ)²；自由體積沿用 free_volume 的莫耳分率加權。"
    "Tg、密度、ε 的共聚物算法為本卡的組合用法，待使用者審"
)
SCAN_NOTE = "參考趨勢；某欄算不出（缺基團）時該欄標 missing，其餘照出"


# ---------- 輸入檢查 ----------


def _is_num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _positive(v: object, label: str) -> float:
    if not _is_num(v) or not (v > 0):  # type: ignore[operator]
        raise ValueError(f"{label} 必須是大於 0 的有限數字")
    return float(v)  # type: ignore[arg-type]


def _components(items: object) -> list[Mapping[str, Any]]:
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)) or len(items) == 0:
        raise ValueError("components 必須是至少一項的陣列")
    if len(items) > MAX_COMPONENTS:
        raise ValueError(f"components 太多（上限 {MAX_COMPONENTS}）")
    for i, c in enumerate(items):
        if not isinstance(c, Mapping):
            raise ValueError(f"第 {i + 1} 個成分必須是物件")
    return list(items)


def _name(c: Mapping[str, Any], i: int) -> str:
    n = c.get("name")
    return n if isinstance(n, str) and n != "" else f"成分 {i + 1}"


def _check_sum(values: Sequence[float], label: str) -> None:
    total = 0.0
    for v in values:
        total = total + v
    if abs(total - 1) > FRACTION_SUM_TOLERANCE:
        raise ValueError(f"{label}合計必須為 1（目前 {total}）")


USER_DENSITY_LABEL = _cd.USER_DENSITY_LABEL


def _density_full(c: Mapping[str, Any], label: str) -> dict[str, Any]:
    """成分密度的完整結果（任務 P8-3，`component_density.resolve_component_density`）。"""
    return _cd.resolve_component_density(c, label)


def _density_resolve(c: Mapping[str, Any], label: str) -> tuple[float | None, str | None, str | None]:
    """成分密度（g/cm³）：回傳 (值, 缺值原因, 來源)。來源見 `component_density.SOURCE_LABELS`
    （given／userK／tableK／predicted（書 Va）／user（userDensity）／class（D57 類別預設））。
    順序（任務 P8-3）：density ＞ 堆積係數 k（使用者輸入 ＞ k 表名稱命中，只限聚合物）＞ 書 Va ＞ userDensity ＞ D57 類別預設（只在 Va 算不出時）。
    沒有 k 也沒有 userDensity 時與修改前相同。"""
    r = _density_full(c, label)
    return r["density"], r["reason"], r["source"]


def _density_of(c: Mapping[str, Any], label: str) -> tuple[float | None, str | None]:
    """成分密度（g/cm³）；回傳 (值, 缺值原因)。"""
    rho, why, _src = _density_resolve(c, label)
    return rho, why


def _epsilon_of(c: Mapping[str, Any], label: str) -> tuple[float | None, str | None]:
    """成分介電常數（任務 P8-8，D08 補註 2）：呼叫端傳入的 epsilon ＞ 書（式 11.8，同一結構不同寫法結果相同）＞
    小分子文獻值 ＞ 新方法；共聚物（units）見 `dielectric_resolve.resolve_epsilon`。回傳 (值, 缺值原因)。"""
    v, why, _u = _epsilon_full(c, label)
    return v, why


def _epsilon_full(c: Mapping[str, Any], label: str) -> tuple[float | None, str | None, float | None]:
    """(值, 缺值原因, 預估誤差)；呼叫端給的 ε 與文獻值的誤差視為 0（任務 P8-10）。"""
    if c.get("epsilon") is not None:
        return _positive(c["epsilon"], f"{label}的 epsilon"), None, 0.0
    from .method_resolve import resolve_epsilon

    r = resolve_epsilon(c)
    if r["value"] is None:
        return None, r.get("reason") or "算不出介電常數", None
    u = r.get("uncertainty")
    if r.get("methodLiteratureOf") == "polymer":
        return r["value"], None, None  # 任務 P11-5：聚合物的文獻值隨頻率與樣品變化大，不能當成沒有誤差；混合值不附 ±
    return r["value"], None, (0.0 if r.get("method") == "literature" else (u or {}).get("value"))


# ---------- 混合密度 ----------


def compute_mixture_density(items: object) -> dict[str, Any]:
    """理想體積加成：1/ρ_mix = Σ(w_i/ρ_i)。成分 {name?, w, density? | smiles?}；任一成分缺密度 → status = missing。"""
    comps = _components(items)
    weights = [_positive(c.get("w"), f"{_name(c, i)}的質量分率 w") for i, c in enumerate(comps)]
    _check_sum(weights, "質量分率")
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for i, c in enumerate(comps):
        name = _name(c, i)
        full = _density_full(c, name)
        rho, why, src = full["density"], full["reason"], full["source"]
        row: dict[str, Any] = {"name": name, "w": weights[i], "density": rho}
        # 任務 P8-6：與密度同一來源的莫耳體積（成分密度本來就算出的值，只多轉給畫面；不改計算）
        if rho is not None and full.get("vm") is not None:
            row["vm"] = full["vm"]
        if src == "user":
            row["densitySource"] = "user"
            row["densitySourceLabel"] = USER_DENSITY_LABEL
            if isinstance(c.get("userDensitySource"), str) and c["userDensitySource"].strip() != "":
                row["userDensitySource"] = c["userDensitySource"]
        elif src in ("userK", "tableK", "class", "newMethod", "literature"):
            # 任務 P8-3／P8-8 新增的來源：標出實際用了哪一條；類別預設一律標「類別預設，非材料值」
            row["densitySource"] = src
            row["densitySourceLabel"] = _cd.SOURCE_LABELS[src]
            for key in ("detail", "packingK", "units"):
                if full.get(key) is not None:
                    row[key] = full[key]
        elif src is not None:
            row["densitySource"] = src
            if src == "predicted" and full.get("units") is not None:
                row["units"] = full["units"]
        if row.get("densitySource") is not None:
            # 任務 P8-20：成分密度所用方法的目錄 id（對不上的不帶）
            try:
                row["methodId"] = _mc.method_id("density", row["densitySource"])
            except KeyError:
                pass
            # 任務 P8-53：小分子的密度由「原子與環的體積加成」算出時，連到 density.small_liquid
            if row["densitySource"] == "newMethod" and row.get("detail") == _pm.SMALL_LIQUID_LABEL["density"]:
                row["methodId"] = _mc.method_id("density", "smallLiquid")
        if full.get("notes"):
            row["densityNotes"] = full["notes"]
        row["densityUncertainty"], row["densityUncertaintyWhy"] = _density_uncertainty(c, full)
        rows.append(row)
        if rho is None:
            entry: dict[str, Any] = {"index": i, "name": name, "field": "density", "reason": why}
            if full.get("remedy"):
                entry["remedy"] = full["remedy"]
            if full.get("missingUnit") is not None:
                entry["unit"] = full["missingUnit"]
            missing.append(entry)
    if missing:
        return {
            "status": "missing",
            "components": rows,
            "missing": missing,
            "message": "缺成分密度：" + "、".join(f"{m['name']}（{m['reason']}）" for m in missing) + "；不猜值，整體不計算",
            "model": DENSITY_MODEL,
            "note": DENSITY_NOTE,
        }
    inv = 0.0
    for r in rows:
        inv = inv + r["w"] / r["density"]
    rho = 1 / inv
    out = {"status": "predicted", "density": rho, "components": rows, "missing": [], "model": DENSITY_MODEL, "note": DENSITY_NOTE}
    lacking = [f"{r['name']}（{r['densityUncertaintyWhy']}）" for r in rows if r["densityUncertainty"] is None]
    if lacking:
        out["uncertaintyReason"] = "成分密度沒有預估誤差：" + "、".join(lacking) + "；混合值不附 ±"
    else:
        # 1/ρ ＝ Σ w_i/ρ_i → δρ ＝ ρ²·√Σ(w_i·δρ_i/ρ_i²)²（各成分誤差視為獨立；質量分率為換算值，視為無誤差）
        err = rho * rho * math.sqrt(sum((r["w"] * r["densityUncertainty"] / r["density"] ** 2) ** 2 for r in rows))
        out["uncertainty"] = {"value": err, "unit": "g/cm³", "n": None, "basis": "由成分誤差傳遞"}
    return out


def _density_uncertainty(c: Mapping[str, Any], full: Mapping[str, Any]) -> tuple[float | None, str | None]:
    """成分密度的預估誤差（任務 P8-10）：文獻值、使用者輸入、呼叫端提供＝0（不是模型值）；新方法＝檢驗組誤差（小分子或聚合物）；
    書 Va＝書的方法檢驗誤差；堆積係數 k 與類別預設沒有檢驗值 → None。"""
    from . import property_methods as pm

    src = full.get("source")
    if src in ("given", "user", "literature"):
        return 0.0, None
    if src == "newMethod":
        smiles = c.get("smiles") or ""
        units = c.get("units")
        small = "*" not in smiles and not (isinstance(units, Sequence) and len(units) > 0)
        # 任務 P8-53：小分子由「原子與環的體積加成」算出時，用該方法的留一法誤差
        variant = "small_liquid" if small and full.get("detail") == pm.SMALL_LIQUID_LABEL["density"] else "rdkit"
        u = pm.uncertainty("small" if small else "polymer", "density", variant)
        return (None, "新方法沒有檢驗誤差") if u is None else (u["value"], None)
    if src == "predicted":
        u = pm.uncertainty("book", "density", "book")
        return (None, "書 Va 沒有檢驗誤差") if u is None else (u["value"], None)
    return None, {"userK": "堆積係數 k（使用者輸入）沒有檢驗誤差", "tableK": "k 表沒有檢驗誤差", "class": "類別預設沒有檢驗誤差"}.get(str(src), "沒有預估誤差")


# ---------- 混合介電常數 ----------


def compute_mixture_dielectric(items: object, basis: str = "volume") -> dict[str, Any]:
    """Wiener 並聯上界、串聯下界與 Lichtenecker 對數混合。basis = "volume"（成分給 phi）或 "mass"（成分給 w 與密度，換算成體積分率）。
    成分 {name?, phi | w, epsilon? | smiles?, density?（mass 時）}；任一成分缺 ε（或 mass 時缺密度）→ status = missing。"""
    if basis not in ("volume", "mass"):
        raise ValueError("basis 必須是 volume 或 mass")
    comps = _components(items)
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    fracs: list[float] = []
    for i, c in enumerate(comps):
        name = _name(c, i)
        fracs.append(_positive(c.get("phi" if basis == "volume" else "w"), f"{name}的{'體積' if basis == 'volume' else '質量'}分率"))
    _check_sum(fracs, "體積分率" if basis == "volume" else "質量分率")
    for i, c in enumerate(comps):
        name = _name(c, i)
        eps, why, eps_u = _epsilon_full(c, name)
        row: dict[str, Any] = {"name": name, "epsilon": eps, "epsilonUncertainty": eps_u}
        if basis == "volume":
            row["phi"] = fracs[i]
        else:
            row["w"] = fracs[i]
            rho, why_rho = _density_of(c, name)
            row["density"] = rho
            if rho is None:
                missing.append({"index": i, "name": name, "field": "density", "reason": why_rho})
        if eps is None:
            missing.append({"index": i, "name": name, "field": "epsilon", "reason": why})
        rows.append(row)
    if missing:
        return {
            "status": "missing",
            "components": rows,
            "missing": missing,
            "message": "缺成分資料：" + "、".join(f"{m['name']}（{m['reason']}）" for m in missing) + "；不猜值，整體不計算",
            "model": DIELECTRIC_MODEL,
            "note": DIELECTRIC_NOTE,
        }
    if basis == "mass":
        vols: list[float] = []
        total = 0.0
        for r in rows:
            v = r["w"] / r["density"]
            vols.append(v)
            total = total + v
        for r, v in zip(rows, vols):
            r["phi"] = v / total
    upper = 0.0
    inv_lower = 0.0
    log_mix = 0.0
    for r in rows:
        upper = upper + r["phi"] * r["epsilon"]
        inv_lower = inv_lower + r["phi"] / r["epsilon"]
        log_mix = log_mix + r["phi"] * math.log(r["epsilon"])
    lich = math.exp(log_mix)
    extra: dict[str, Any] = {}
    if all(r.get("epsilonUncertainty") is not None for r in rows):
        # ln ε ＝ Σ φ_i ln ε_i → δε ＝ ε·√Σ(φ_i·δε_i/ε_i)²（各成分誤差視為獨立；體積分率視為無誤差）
        extra["uncertainty"] = {"value": lich * math.sqrt(sum((r["phi"] * r["epsilonUncertainty"] / r["epsilon"]) ** 2 for r in rows)), "unit": "", "n": None,
                                "basis": "由成分誤差傳遞"}
    else:
        extra["uncertaintyReason"] = "有成分的介電常數沒有預估誤差；混合值不附 ±"
    return {
        **extra,
        "status": "predicted",
        "wienerUpper": upper,
        "wienerLower": 1 / inv_lower,
        "lichtenecker": lich,
        "components": rows,
        "missing": [],
        "model": DIELECTRIC_MODEL,
        "note": DIELECTRIC_NOTE,
    }


# ---------- 共聚比例掃描 ----------


def default_grid() -> list[float]:
    """0 到 1 每 0.1，包含兩端。"""
    return [i / 10 for i in range(11)]


def _grid(grid: object) -> list[float]:
    if grid is None:
        return default_grid()
    if not isinstance(grid, Sequence) or isinstance(grid, (str, bytes)) or len(grid) == 0 or len(grid) > MAX_COMPONENTS:
        raise ValueError(f"grid 必須是 1 到 {MAX_COMPONENTS} 個數字的陣列")
    out: list[float] = []
    for x in grid:
        if not _is_num(x) or not (0 <= x <= 1):  # type: ignore[operator]
            raise ValueError("grid 的每一項必須是 0 到 1 之間的數字（單元 A 的莫耳分率）")
        out.append(float(x))  # type: ignore[arg-type]
    return out


def _cell(value: float | None, reason: str | None) -> dict[str, Any]:
    return {"value": value, "status": "predicted" if value is not None else "missing", "reason": reason}


def _unit_info(smiles: str, label: str) -> dict[str, Any]:
    """單元的現有模組結果（只算一次）；單元結構不合規則 → ValueError。"""
    a = analyze_repeat_unit(smiles)
    if not a["ok"]:
        raise ValueError(f"{label}：{a['problem']['message']}")
    tg = compute_tg(smiles)
    vm = _vm.compute_molar_volume_density(smiles)
    de = _de.compute_dielectric(smiles)
    return {"smiles": smiles, "mUnit": a["mUnit"], "tg": tg, "vm": vm, "de": de}


def _why_tg(u: dict[str, Any], label: str) -> str | None:
    s = u["tg"]["status"]
    if s == "ok":
        return None
    return f"單元 {label} 缺基團，算不出 Tg" if s == "missing" else f"單元 {label}：{u['tg'].get('message', 'Tg 無法計算')}"


def _why_vm(u: dict[str, Any], label: str) -> str | None:
    v = u["vm"]
    if v["status"] == "ok" and v["amorphous"] is not None:
        return None
    return f"單元 {label} 缺基團，算不出莫耳體積" if v["status"] == "missing" else f"單元 {label}：莫耳體積無法計算"


def _why_de(u: dict[str, Any], label: str) -> str | None:
    d = u["de"]
    if d["status"] == "ok":
        return None
    return f"單元 {label} 缺基團，算不出介電常數" if d["status"] == "missing" else f"單元 {label}：介電常數無法計算"


def compute_copolymer_scan(unit_a: object, unit_b: object, grid: object = None) -> dict[str, Any]:
    """對單元 A 的莫耳分率網格逐點算 Tg（Fox）、密度、ε、自由體積；某欄缺基團標 missing，其餘照出。"""
    if not isinstance(unit_a, str) or not isinstance(unit_b, str):
        raise ValueError("unitA、unitB 必須是含 * 的重複單元 SMILES 字串")
    xs = _grid(grid)
    ua = _unit_info(unit_a, "單元 A")
    ub = _unit_info(unit_b, "單元 B")
    rows: list[dict[str, Any]] = []
    for x in xs:
        # 莫耳分率 > 0 的單元才參與（端點因此與單一單元的現有模組結果逐位相同）
        parts: list[tuple[dict[str, Any], float, str]] = []
        if x > 0:
            parts.append((ua, x, "A"))
        if x < 1:
            parts.append((ub, 1 - x, "B"))

        # Tg：Fox，wᵢ ∝ xᵢMᵢ
        tg_why = next((w for p, _, lab in parts if (w := _why_tg(p, lab)) is not None), None)
        tg_val: float | None = None
        if tg_why is None:
            if len(parts) == 1:
                tg_val = parts[0][0]["tg"]["tgK"]
            else:
                items = [{"w": f * p["mUnit"], "tgK": p["tg"]["tgK"]} for p, f, _ in parts]
                tg_val = fox_mix(items)

        # 密度：Σx·M ÷ Σx·Vm
        vm_why = next((w for p, _, lab in parts if (w := _why_vm(p, lab)) is not None), None)
        dens_val: float | None = None
        if vm_why is None:
            mass = 0.0
            vol = 0.0
            for p, f, _ in parts:
                mass = mass + f * p["vm"]["unitMass"]
            for p, f, _ in parts:
                vol = vol + f * p["vm"]["amorphous"]["vm"]
            dens_val = mass / vol

        # ε：式 11.8，(Σx·P_V ÷ Σx·M)²
        de_why = next((w for p, _, lab in parts if (w := _why_de(p, lab)) is not None), None)
        eps_val: float | None = None
        if de_why is None:
            spv = 0.0
            mass_d = 0.0
            for p, f, _ in parts:
                spv = spv + f * p["de"]["sumPV"]
            for p, f, _ in parts:
                mass_d = mass_d + f * p["de"]["unitMass"]
            eps_val = _de.epsilon_from_pv(spv, mass_d)

        # 自由體積：現有 free_volume（莫耳分率加權）
        if len(parts) == 1:
            fv = _fv.compute_free_volume(parts[0][0]["smiles"])
        else:
            fv = _fv.compute_free_volume(
                ua["smiles"],
                {"units": [{"smiles": ua["smiles"], "fraction": x * 100}, {"smiles": ub["smiles"], "fraction": (1 - x) * 100}], "fractionBasis": "mol"},
            )
        fv_val: float | None = None
        fv_why: str | None = None
        if fv["status"] == "ok":
            fv_val = fv["vf"]
        elif fv["status"] == "missing":
            fv_why = fv["message"]
        else:
            fv_why = fv["message"]

        rows.append(
            {
                "x": x,
                "tg": _cell(tg_val, tg_why),
                "density": _cell(dens_val, vm_why),
                "epsilon": _cell(eps_val, de_why),
                "freeVolume": _cell(fv_val, fv_why),
            }
        )
    return {"status": "ok", "unitA": unit_a, "unitB": unit_b, "rows": rows, "model": SCAN_MODEL, "note": SCAN_NOTE}
