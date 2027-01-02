"""表面張力梯度（任務 P8-41）：溫度梯度 dγ/dT 與溶劑揮發時的濃度梯度（25 °C）。直接寫在 Python（D62）。

各成分的 γ（25 °C）：單體／小分子——溶劑資料表的文獻值 ＞ 單體文獻表的文獻值 ＞ Parachor 三組的平均（parachor.py）；
含矽或硫氧雙鍵的小分子（任務 P11-5）只用實測密度（文獻值 ＞ 使用者填的 userDensity）算 Parachor，沒有實測密度就缺值；
文獻溫度不是 25 °C 時用下面的溫度係數換算；聚合物用現有的固體表面能 γSV（interfacial.py：書 Table 8.7 ＞ 描述值估算）。
各成分的溫度係數 dγ/dT（mN/m·K）：
- 不含 OH：−(11/9)·γ ÷ (Tc − 298.15)（Guggenheim 式的微分，van Krevelen 2009 式 8.13）；Tc 取 Joback 式 4（viscosity.joback_critical_temperature）；
- 含 OH：−0.083（異丙醇、甲醇、乙二醇乙醚三個實測值的平均）；
- Tc 算不出，或是聚合物：−0.11；聚合物書 Table 8.7 有 −dγ/dT 就用書值。誤差約為算值的 20 %。
混合液：γ混 ＝ (Σ φi·γi^¼)⁴（Macleod–Sugden 理想混合，φi 為體積分率）；dγ/dT混 ＝ Σ φi·(dγi/dT)。
溶劑揮發：保持非溶劑成分互相比例不變、只減少溶劑，重算 γ混；溶劑 ＝ Liquid 區中不含（甲基）丙烯酸酯的成分。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from rdkit import Chem

from . import interfacial as _if
from . import joback as _jb
from . import monomer_literature as _ml
from . import parachor as _par
from . import solvents as _sv
from .viscosity import is_acrylate, joback_critical_temperature

REFERENCE_C = 25.0
REFERENCE_K = 298.15
GUGGENHEIM_EXPONENT = 11.0 / 9.0
COEFF_OH = -0.083  # mN/m·K：異丙醇、甲醇、乙二醇乙醚三個實測值的平均
COEFF_DEFAULT = -0.11  # mN/m·K：Tc 算不出、或是聚合物
COEFF_RELATIVE_ERROR = 0.20  # 溫度係數的誤差約 20 %
VERDICT_THRESHOLD = 4.0  # mN/m
EVAPORATION_POINTS = (0.6, 0.8, 1.0)  # 非溶劑 wt%（只列大於現在的）
GAMMA_UNIT = "mN/m"
COEFF_UNIT = "mN/m·K"
OH_PATTERN = Chem.MolFromSmarts("[OX2H]")

MODEL_TEMPERATURE = (
    "表面張力的溫度係數：不含 OH 的液體 dγ/dT ＝ −(11/9)·γ ÷ (Tc − 298.15)（Guggenheim 式的微分，van Krevelen & te Nijenhuis 4th ed. (2009)，式 8.13；Tc 取 Joback & Reid 1987 式 4）；"
    "含 OH −0.083 mN/m·K；Tc 算不出或聚合物 −0.11 mN/m·K（聚合物書 Table 8.7 有 −dγ/dT 就用書值）；混合液 dγ/dT ＝ Σ φi·(dγi/dT)，φi 為體積分率"
)
MODEL_MIX = (
    "表面張力的混合與溶劑揮發：γ混 ＝ (Σ φi·γi^¼)⁴（Macleod–Sugden 理想混合，φi 為體積分率）；保持非溶劑成分互相比例不變、只減少溶劑重算 γ混"
)
SURFACTANT_NOTE = "有加界面活性劑（流平劑）時，表面張力由它主導，這裡沒有計入"
VERDICT_THICK = "乾得快的地方表面張力變高，會把周圍液體拉過去，邊緣容易變厚"
VERDICT_THIN = "乾得快的地方表面張力變低，液體會往周圍流，邊緣容易變薄"
VERDICT_NONE = "差異在誤差內，方向無法判斷"


def _q(value: float | None, unit: str, source: str, status: str = "predicted", **extra: Any) -> dict[str, Any]:
    if value is None:
        return {"value": None, "unit": unit, "source": source, "status": "missing", **extra}
    return {"value": value, "unit": unit, "source": source, "status": status, **extra}


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def has_hydroxyl(smiles: str) -> bool:
    mol = Chem.MolFromSmiles(smiles)
    return mol is not None and mol.HasSubstructMatch(OH_PATTERN)


def critical_temperature(smiles: str) -> float | None:
    """Joback 的臨界溫度（式 4，Tb 與 Σtc 都取 Joback 基團加總）；基團表沒有涵蓋、或式子的括號不是正數時回傳 None。"""
    res = _jb.compute_joback(smiles)
    if res.get("status") != "ok":
        return None
    rows = {r.id: r for r in _jb.load_joback_groups()}
    total = 0.0
    for g in res["groups"]:
        tc = rows[g["id"]].tc
        if tc is None:
            return None
        total = total + tc
    return joback_critical_temperature(total, res["tbK"])


def coefficient_basis(smiles: str) -> dict[str, Any]:
    """一個小分子的溫度係數種類：oh（含 OH）、tc（用 Tc）、default（Tc 算不出）。"""
    if has_hydroxyl(smiles):
        return {"kind": "oh", "coefficient": COEFF_OH, "basis": "含 OH：−0.083 mN/m·K（異丙醇、甲醇、乙二醇乙醚三個實測值的平均）"}
    tc = critical_temperature(smiles)
    if tc is None or not tc > REFERENCE_K:
        return {"kind": "default", "coefficient": COEFF_DEFAULT, "basis": "Tc 算不出：−0.11 mN/m·K"}
    return {"kind": "tc", "tc": tc, "basis": f"−(11/9)·γ ÷ (Tc − 298.15)，Tc ＝ {tc:.1f} K（Joback 式 4）"}


def gamma_at_25(gamma_lit: float, t_lit_c: float | None, basis: Mapping[str, Any]) -> float:
    """文獻 γ（在 t_lit_c）→ 25 °C。dγ/dT 取第 12 點的係數；不含 OH 且有 Tc 時 γ25 ＝ γ文獻 ÷ [1 ＋ (11/9)·(25 − T文獻) ÷ (Tc − 298.15)]（係數用 25 °C 的 γ，閉式解）。"""
    if t_lit_c is None or abs(t_lit_c - REFERENCE_C) <= 0.01:
        return gamma_lit
    dt = REFERENCE_C - t_lit_c
    if basis["kind"] == "tc":
        return gamma_lit / (1.0 + GUGGENHEIM_EXPONENT * dt / (basis["tc"] - REFERENCE_K))
    return gamma_lit + basis["coefficient"] * dt


def gamma_gradient(gamma25: float, basis: Mapping[str, Any]) -> float:
    if basis["kind"] == "tc":
        return -GUGGENHEIM_EXPONENT * gamma25 / (basis["tc"] - REFERENCE_K)
    return float(basis["coefficient"])


MEASURED_DENSITY_REASON = "結構含矽或硫氧雙鍵，要有實測密度才算得準；填寫此成分的密度（文獻或供應商資料）就能算"


def small_gamma(smiles: str, density: float | None, user_density: float | None = None) -> dict[str, Any]:
    """小分子的 γ（原始文獻值與溫度，或 Parachor 三組的平均）。回傳 {gamma, temperatureC, source, method} 或 {reason}。"""
    sid = _sv.solvent_id_for_smiles(smiles)
    s = _sv.get_solvent(sid) if sid else None
    row = None if s is None else s.pick("surface_tension")
    if row is not None:
        return {"gamma": float(row.value), "temperatureC": row.temperature_c, "source": f"溶劑資料表：{row.source}", "method": "solvent"}
    m = _ml.lookup(smiles, "surface_tension")
    if m is not None:
        return {"gamma": m.value, "temperatureC": m.temperature_c, "source": m.label, "method": "monomer"}
    supplement = _par.needs_supplement(smiles)
    if supplement:
        from . import property_methods as pm

        lit = pm.small_literature(smiles, "density")
        density = lit[0] if lit is not None else user_density
    res = _par.compute_surface_tension(smiles, REFERENCE_C, None, density if not supplement or density is not None else 1.0, sid, supplement)
    if res["status"] == "invalid":
        return {"reason": res["message"]}
    if supplement and density is None and res["status"] == "ok":
        return {"reason": MEASURED_DENSITY_REASON}
    gammas = [x["gamma"]["value"] for x in res.get("sets", []) if x["gamma"]["value"] is not None]
    if not gammas:
        why = "；".join(str(v) for v in res.get("reasons", {}).values()) or "三組的 Ps 都算不出"
        return {"reason": f"溶劑資料表與單體文獻表都沒有表面張力，Parachor 也算不出：{why}"}
    n = len(res["sets"])
    note = "" if len(gammas) == n else f"（{n} 組中只有 {len(gammas)} 組算得出）"
    return {"gamma": sum(gammas) / len(gammas), "temperatureC": REFERENCE_C, "source": f"Parachor 三組的平均{note}（van Krevelen 2009 式 8.4、Table 8.1{'；矽或硫氧雙鍵用補充增量，密度用實測值' if supplement else ''}）", "method": "parachor"}


def component_gamma(c: Mapping[str, Any]) -> dict[str, Any]:
    """一個成分的 γ25 與 dγ/dT。回傳 {gamma, dgdt, gammaSource, dgdtBasis, gammaMethod} 或 {reason}。"""
    smiles = c["smiles"]
    if "*" in smiles:
        spec: dict[str, Any] = {"smiles": smiles}
        units = c.get("units")
        if isinstance(units, list) and len(units) > 1:
            spec["units"] = units
            if isinstance(c.get("fractionBasis"), str):
                spec["fractionBasis"] = c["fractionBasis"]
        m = _if.resolve_material(spec)
        g = _if._gamma_of(m)
        if g["value"] is None:
            return {"reason": f"聚合物的固體表面能（γSV）算不出：{g.get('reason', '缺值')}"}
        row = None if (isinstance(units, list) and len(units) > 1) else _if.polymer_row_for(smiles, table="8.7")
        if row is not None and row.neg_dgamma_dt is not None:
            dg, basis = -float(row.neg_dgamma_dt), f"書 Table 8.7 的 −dγ/dT（{row.source}）"
        else:
            dg, basis = COEFF_DEFAULT, "聚合物：−0.11 mN/m·K"
        return {"gamma": float(g["value"]), "dgdt": dg, "gammaSource": f"固體表面能 γSV：{g['source']}", "dgdtBasis": basis, "gammaMethod": "gammaSV"}
    got = small_gamma(smiles, _num(c.get("density")), _num(c.get("userDensity")))
    if "reason" in got:
        return got
    basis = coefficient_basis(smiles)
    g25 = gamma_at_25(got["gamma"], got["temperatureC"], basis)
    src = got["source"]
    if got["temperatureC"] is not None and abs(got["temperatureC"] - REFERENCE_C) > 0.01:
        src += f"；文獻溫度 {got['temperatureC']:g} °C，以溫度係數換算到 25 °C（文獻值 {got['gamma']:g} mN/m）"
    return {"gamma": g25, "dgdt": gamma_gradient(g25, basis), "gammaSource": src, "dgdtBasis": basis["basis"], "gammaMethod": got["method"]}


def mix_gamma(parts: list[tuple[float, float]]) -> float:
    """γ混 ＝ (Σ φi·γi^¼)⁴；parts ＝ [(體積, γ)]（體積的比值決定 φi）。"""
    total = sum(v for v, _ in parts)
    return sum(v / total * g**0.25 for v, g in parts) ** 4


def _verdict(d: float) -> dict[str, Any]:
    if d >= VERDICT_THRESHOLD:
        return {"direction": "thicker", "text": VERDICT_THICK}
    if d <= -VERDICT_THRESHOLD:
        return {"direction": "thinner", "text": VERDICT_THIN}
    return {"direction": "none", "text": VERDICT_NONE}


def _unavailable(status: str, reason: str, skipped: list[str] | None = None) -> dict[str, Any]:
    return {
        "status": status, "reason": reason, "skipped": list(skipped or []),
        "temperatureGradient": _q(None, COEFF_UNIT, MODEL_TEMPERATURE, reason=reason),
        "concentrationGradient": _q(None, GAMMA_UNIT, MODEL_MIX, reason=reason),
    }  # fmt: skip


def compute_surface_gradient(request: Mapping[str, Any]) -> dict[str, Any]:
    """請求：{"components": [{name, smiles, units?, fractionBasis?, zone: "liquid"|"solid", massG, density}]}（配方的全部成分）。
    status：ok／missing（某成分缺結構、用量、密度或 γ，原因寫明）／none（沒有溶劑，或沒有非溶劑：不適用）。"""
    comps = request.get("components")
    if not isinstance(comps, list) or not comps or not all(isinstance(x, Mapping) for x in comps):
        raise ValueError("components 必須是非空的物件陣列")
    if len(comps) > 60:
        raise ValueError("components 太多（上限 60）")
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    skipped: list[str] = []  # 任務 P8-42 F：沒有結構的成分略過、其餘照算（與「表面張力」列同一規則），並註明未計入
    for i, c in enumerate(comps):
        name = c.get("name") if isinstance(c.get("name"), str) and c["name"].strip() != "" else f"第 {i + 1} 個成分"
        smiles = c.get("smiles")
        if not isinstance(smiles, str) or smiles.strip() == "":
            skipped.append(name)
            continue
        m = _num(c.get("massG"))
        if m is None or m < 0:
            problems.append(f"「{name}」缺用量")
            continue
        if m == 0:
            continue
        rho = _num(c.get("density"))
        if rho is None or rho <= 0:
            problems.append(f"「{name}」缺密度")
            continue
        zone = c.get("zone")
        if zone not in ("liquid", "solid"):
            raise ValueError("zone 必須是 liquid 或 solid")
        rows.append({"name": name, "smiles": smiles, "zone": zone, "mass": m, "rho": rho, "spec": c,
                     "solvent": zone == "liquid" and not is_acrylate(smiles)})  # fmt: skip
    if problems:
        return _unavailable("missing", "；".join(problems), skipped)
    if not rows:
        return _unavailable("missing", "全部成分都沒有結構（SMILES）" if skipped else "沒有有用量的成分", skipped)
    for r in rows:
        try:
            g = component_gamma({**r["spec"], "smiles": r["smiles"], "density": r["rho"]})
        except ValueError as e:
            g = {"reason": str(e)}
        if "reason" in g:
            return _unavailable("missing", f"「{r['name']}」的表面張力算不出：{g['reason']}", skipped)
        r.update(g)
    total_mass = sum(r["mass"] for r in rows)
    solvent_mass = sum(r["mass"] for r in rows if r["solvent"])
    w0 = 1.0 - solvent_mass / total_mass  # 非溶劑的質量分率
    volumes = [r["mass"] / r["rho"] for r in rows]
    vol_total = sum(volumes)
    for r, v in zip(rows, volumes):
        r["phi"] = v / vol_total
    gamma_now = mix_gamma([(v, r["gamma"]) for r, v in zip(rows, volumes)])
    dgdt = sum(r["phi"] * r["dgdt"] for r in rows)
    components = [
        {"name": r["name"], "zone": r["zone"], "solvent": r["solvent"], "massG": r["mass"], "density": r["rho"], "volumeFraction": r["phi"], "gamma": r["gamma"],
         "gammaMethod": r["gammaMethod"], "gammaSource": r["gammaSource"], "dgdt": r["dgdt"], "dgdtBasis": r["dgdtBasis"]}
        for r in rows
    ]  # fmt: skip
    unc = {"value": abs(dgdt) * COEFF_RELATIVE_ERROR, "unit": COEFF_UNIT, "relativePercent": COEFF_RELATIVE_ERROR * 100.0, "n": 0,
           "basis": "約 20 %（丁酮、異丙苯、癸烷的公開實測對照差 6–9 %，二氯乙烷差 36 %）", "source": "公開實測對照（surface-tension.de）"}  # fmt: skip
    base: dict[str, Any] = {
        "components": components, "nonSolventWtPct": w0 * 100.0, "gammaMix": _q(gamma_now, GAMMA_UNIT, MODEL_MIX),
        "temperatureGradient": _q(dgdt, COEFF_UNIT, MODEL_TEMPERATURE, "predicted", uncertainty=unc),
        "surfactantNote": SURFACTANT_NOTE,
        "skipped": skipped,
    }  # fmt: skip
    if not solvent_mass > 0:
        return {**base, "status": "none", "reason": "配方沒有溶劑（Liquid 區中不含（甲基）丙烯酸酯的成分）：沒有溶劑揮發，不算濃度梯度",
                "concentrationGradient": _q(None, GAMMA_UNIT, MODEL_MIX, reason="沒有溶劑")}  # fmt: skip
    if not w0 > 0:
        return {**base, "status": "none", "reason": "配方只有溶劑，沒有非溶劑成分：不算濃度梯度",
                "concentrationGradient": _q(None, GAMMA_UNIT, MODEL_MIX, reason="沒有非溶劑成分")}  # fmt: skip

    def gamma_at(w: float) -> float:
        """非溶劑的質量分率改成 w；非溶劑互相比例不變，溶劑互相比例不變。"""
        parts: list[tuple[float, float]] = []
        for r in rows:
            f = r["mass"] / total_mass
            f = f * (w / w0) if not r["solvent"] else f * ((1.0 - w) / (1.0 - w0))
            if f > 0:
                parts.append((f / r["rho"], r["gamma"]))
        return mix_gamma(parts)

    evaporation = [{"nonSolventWtPct": w0 * 100.0, "gamma": gamma_now, "current": True}]
    for w in EVAPORATION_POINTS:
        if w > w0 + 1e-9:
            evaporation.append({"nonSolventWtPct": w * 100.0, "gamma": gamma_at(w), "current": False})
    gamma_final = gamma_at(1.0)
    verdict = {**_verdict(gamma_final - gamma_now), "D": gamma_final - gamma_now, "thresholdMNm": VERDICT_THRESHOLD}
    if w0 + 0.01 <= 1.0 + 1e-12:
        conc = _q(gamma_at(min(w0 + 0.01, 1.0)) - gamma_now, GAMMA_UNIT, MODEL_MIX, "predicted",
                  note="非溶劑每增加 1 wt%（用現在的 wt% ＋ 1 算差）")  # fmt: skip
    else:
        conc = _q(None, GAMMA_UNIT, MODEL_MIX, reason="非溶劑已超過 99 wt%，不算濃度梯度")
    return {**base, "status": "ok", "reason": None, "concentrationGradient": conc, "evaporation": evaporation, "verdict": verdict}
