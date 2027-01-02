"""塗佈預測（任務 P11-1）：配方在各種底材上的鋪展、回縮與針孔、附著，全部是理論計算（25 °C）。直接寫在 Python（D62）。

底材（substrates.csv）的表面能分量，依 basis 欄：
- angles：水與二碘甲烷接觸角，Owens–Wendt 反算（二碘甲烷 50.8 mN/m 全部當分散；水 21.8／51.0）；
- components：文獻直接給的分量；
- water：只有水接觸角。分散分量取 36.8 mN/m（8 種有二碘甲烷實測的無機底材的平均），極性分量由水接觸角反算；
- water_hmds：HMDS 後只有水接觸角。覆蓋率 f ＝ (cosθ前 − cosθ後)/(cosθ前 − cos 92.1°)，分散分量 ＝ 36.8 − f·(36.8 − 25.7)；
- none：沒有公開數據，要使用者填水與二碘甲烷接觸角才算。
配方：γ（25 °C）取表面張力梯度的同一套來源與混合規則（surface_gradient）；分散與極性依體積分率加成。液體與小分子沒有公開分量時，
極性比例 ＝ [(δP² ＋ δH²)/(δD² ＋ δP² ＋ δH²)]³（指數 3 由 15 種已知分量的液體擬合）。
1. 鋪展：cosθ ＝ 2[(γLd·γSd)^½ ＋ (γLp·γSp)^½]/γL − 1。
2. 回縮與針孔：Tabor–Winterton 的 Hamaker 常數，底材各層分開算；步驟見 stability()。
3. 附著：乾燥 W ＝ 2[(γ1d·γ2d)^½ ＋ (γ1p·γ2p)^½]；水中 W ＝ γ(膜,水) ＋ γ(底材,水) − γ(膜,底材)。不含化學鍵。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from . import interfacial as _if
from . import surface_gradient as _sg
from .csv_reader import js_number
from .tables import read_data_file
from .y_tables import _records

SUBSTRATE_FILE = "substrates.csv"
SUBSTRATE_COLUMNS = [
    "id", "base_id", "name", "group", "treatment", "basis", "water_deg", "diiodo_deg", "water_before_deg", "gamma_d", "gamma_p", "metal", "n", "eps",
    "layer_kind", "layer_nm", "source", "optics_source", "review_status", "note",
]  # fmt: skip
BASES = ("angles", "components", "water", "water_hmds", "none")

DIIODO_GAMMA = 50.8  # mN/m，全部當分散（書 Table 8.6 的 γ）
WATER = (21.8, 51.0)  # 水的 γd、γp（書 Table 8.6）
WATER_GAMMA = 72.8
WATER_ONLY_D = 36.8  # mN/m：8 種無機底材（SiO2、SiN、TiO2、Si、TiN、ZrN、NbN、AlTiN）實測分散分量的平均
HMDS_FULL_D = 25.7  # mN/m：HMDS 完全覆蓋時的分散分量
HMDS_FULL_WATER = 92.1  # °：HMDS 完全覆蓋時的水接觸角
POLAR_EXPONENT = 3.0

KT = 1.380649e-23 * 298.15
PLANCK = 6.62607015e-34
NU_E = 3.0e15  # Hz（arXiv 0805.4336 的典型值）
A_ERROR = 0.4e-20  # J：聚苯乙烯／SiO2 計算值的誤差（arXiv 0805.4336）
GRAVITY = 9.80665
N_SILICON, EPS_SILICON = 3.42, 11.7  # 氧化層或沉積膜下面的矽
DEFAULT_FILM_NM = 100.0
MAX_SUBSTRATES = 80
MAX_COMPONENTS = 60


class SubstrateTableError(Exception):
    """substrates.csv 格式錯誤（D22：不靜默略過）。"""

    def __init__(self, issues: list[str]):
        super().__init__("；".join(issues))
        self.issues = issues


@dataclass(frozen=True)
class Substrate:
    id: str
    base_id: str
    name: str
    group: str
    hmds: bool
    basis: str
    water: float | None
    diiodo: float | None
    water_before: float | None
    gamma_d: float | None
    gamma_p: float | None
    metal: bool
    n: float | None
    eps: float | None
    layer_kind: str
    layer_nm: float | None
    source: str
    note: str


@lru_cache(maxsize=1)
def load_substrates() -> dict[str, Substrate]:
    issues: list[str] = []
    out: dict[str, Substrate] = {}
    for no, c in enumerate(_records(read_data_file(SUBSTRATE_FILE), SUBSTRATE_FILE, SUBSTRATE_COLUMNS), start=2):
        r = dict(zip(SUBSTRATE_COLUMNS, c))
        where = f"{SUBSTRATE_FILE} 第 {no} 列"
        v: dict[str, float | None] = {}
        for k in ("water_deg", "diiodo_deg", "water_before_deg", "gamma_d", "gamma_p", "n", "eps", "layer_nm"):
            x = None if r[k] == "" else js_number(r[k])
            if x is not None and not math.isfinite(x):
                issues.append(f"{where}：{k} 不是數字「{r[k]}」")
            v[k] = x
        if r["id"] == "" or r["name"] == "" or r["id"] in out:
            issues.append(f"{where}：id、name 不可空白，id 不可重複（{r['id']}）")
        if r["basis"] not in BASES or r["treatment"] not in ("none", "hmds") or r["metal"] not in ("yes", "no") or r["layer_kind"] not in ("", "oxide", "layer"):
            issues.append(f"{where}：basis、treatment、metal 或 layer_kind 不合")
        need = {"angles": ("water_deg", "diiodo_deg"), "components": ("gamma_d", "gamma_p"), "water": ("water_deg",), "water_hmds": ("water_deg", "water_before_deg"), "none": ()}.get(r["basis"], ())
        if any(v[k] is None for k in need):
            issues.append(f"{where}：缺 {'、'.join(need)}")
        if r["basis"] != "none" and (r["source"] == "" or r["review_status"] == ""):
            issues.append(f"{where}：有數值就要有出處與審核狀態")
        if (r["layer_kind"] == "") != (v["layer_nm"] is None):
            issues.append(f"{where}：layer_kind 與 layer_nm 要同時有或同時沒有")
        out[r["id"]] = Substrate(r["id"], r["base_id"], r["name"], r["group"], r["treatment"] == "hmds", r["basis"], v["water_deg"], v["diiodo_deg"], v["water_before_deg"], v["gamma_d"], v["gamma_p"],
                                 r["metal"] == "yes", v["n"], v["eps"], r["layer_kind"], v["layer_nm"], r["source"], r["note"])  # fmt: skip
    for s in out.values():
        if s.base_id not in out:
            issues.append(f"{SUBSTRATE_FILE}：{s.id} 的 base_id 不存在")
    if issues:
        raise SubstrateTableError(issues)
    return out


# ---------- 公式 ----------


def _cos(deg: float) -> float:
    return math.cos(math.radians(deg))


def gamma_d_from_diiodo(theta: float) -> float:
    return DIIODO_GAMMA * ((1 + _cos(theta)) / 2) ** 2


def gamma_p_from_water(theta: float, gamma_d: float) -> float:
    """水接觸角與分散分量 → 極性分量；根號部分為負時取 0。"""
    root = (WATER_GAMMA * (1 + _cos(theta)) / 2 - math.sqrt(WATER[0] * gamma_d)) / math.sqrt(WATER[1])
    return max(root, 0.0) ** 2


def hmds_gamma_d(before: float, after: float) -> float:
    f = (_cos(before) - _cos(after)) / (_cos(before) - _cos(HMDS_FULL_WATER))
    return WATER_ONLY_D - min(max(f, 0.0), 1.0) * (WATER_ONLY_D - HMDS_FULL_D)


def surface_of(s: Substrate) -> tuple[float, float] | None:
    """底材預設的 (γd, γp)；沒有公開數據回傳 None。"""
    if s.basis == "angles":
        d = gamma_d_from_diiodo(s.diiodo)  # type: ignore[arg-type]
        return d, gamma_p_from_water(s.water, d)  # type: ignore[arg-type]
    if s.basis == "components":
        return s.gamma_d, s.gamma_p  # type: ignore[return-value]
    if s.basis == "water":
        return WATER_ONLY_D, gamma_p_from_water(s.water, WATER_ONLY_D)  # type: ignore[arg-type]
    if s.basis == "water_hmds":
        d = hmds_gamma_d(s.water_before, s.water)  # type: ignore[arg-type]
        return d, gamma_p_from_water(s.water, d)  # type: ignore[arg-type]
    return None


def work_of_adhesion(a: tuple[float, float], b: tuple[float, float]) -> float:
    return 2 * (math.sqrt(a[0] * b[0]) + math.sqrt(a[1] * b[1]))


def work_in_water(film: tuple[float, float], sub: tuple[float, float]) -> float:
    g = _if.interfacial_tension
    return g(*film, *WATER) + g(*sub, *WATER) - g(*film, *sub)


def hamaker(n_sub: float, eps_sub: float, n_film: float, eps_film: float) -> float:
    """空氣（1）／膜（3）／底材（2）的 Hamaker 常數（J），Tabor–Winterton 近似。"""
    n1, n2, n3 = 1.0, n_sub * n_sub, n_film * n_film
    static = 0.75 * KT * (1.0 - eps_film) / (1.0 + eps_film) * (eps_sub - eps_film) / (eps_sub + eps_film)
    r1, r2 = math.sqrt(n1 + n3), math.sqrt(n2 + n3)
    return static + 3 * PLANCK * NU_E / (8 * math.sqrt(2)) * (n1 - n3) * (n2 - n3) / (r1 * r2 * (r1 + r2))


def curvature(film_nm: float, layers: Sequence[tuple[float, float | None]], density: float) -> float:
    """膜的位能對膜厚的二階導數（J/m⁴）。layers ＝ 由上到下的 (Hamaker 常數, 厚度 nm；最下層 None)；另加重力 ρg。"""
    total, depth, prev = density * 1000.0 * GRAVITY, 0.0, 0.0
    for a, thick in layers:
        total -= (a - prev) / (2 * math.pi * ((film_nm + depth) * 1e-9) ** 4)
        prev = a
        depth += thick or 0.0
    return total


def stability(film_nm: float, film: Mapping[str, float], layers: Sequence[tuple[float, float, float | None]]) -> dict[str, Any]:
    """回縮與針孔。film：gd、gp、n、eps、density、spreading（膜在底材上的鋪展係數，W乾 − 2γ膜）；layers：由上到下的 (n, ε, 厚度 nm 或 None)。
    a. 最上層的 |A| 小於計算誤差：凡得瓦力分不出方向，看含極性項的鋪展係數：小於 0 介穩，否則穩定；
    b. 二階導數小於 0：不穩定；c. 最上層 A 大於 0，或鋪展係數小於 0：介穩；d. 其他：穩定。"""
    a = [(hamaker(n, e, film["n"], film["eps"]), t) for n, e, t in layers]
    top = a[0][0]
    s = film["spreading"]
    curv = curvature(film_nm, a, film["density"])
    if abs(top) < A_ERROR:
        state = "metastable" if s < 0 else "stable"
    elif curv < 0:
        state = "unstable"
    else:
        state = "metastable" if top > 0 or s < 0 else "stable"
    return {"state": state, "hamakerTop": top, "hamakerLayers": [x for x, _t in a], "curvature": curv, "spreadingCoefficient": s, "vdwDecides": abs(top) >= A_ERROR}


# ---------- 配方 ----------


def polar_fraction_from_hsp(d: float, p: float, h: float) -> float:
    return ((p * p + h * h) / (d * d + p * p + h * h)) ** POLAR_EXPONENT


def _spec(c: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"smiles": c["smiles"]}
    if isinstance(c.get("units"), list) and len(c["units"]) > 1:
        out["units"] = c["units"]
        if isinstance(c.get("fractionBasis"), str):
            out["fractionBasis"] = c["fractionBasis"]
    return out


def polar_fraction(c: Mapping[str, Any]) -> dict[str, Any]:
    """一個成分的極性比例 γp/γ：書 Table 8.6、8.7 ＞ 溶劑資料表的分量 ＞（聚合物）描述值 ＞（小分子）HSP 換算。回傳 {x, basis} 或 {reason}。"""
    from . import method_resolve as mr

    spec = _spec(c)
    comp = _if.components_of(_if.resolve_material(spec))
    if comp is not None and comp["gd"] + comp["gp"] > 0:
        return {"x": comp["gp"] / (comp["gd"] + comp["gp"]), "basis": {"book": "書的分量", "solventTable": "溶劑資料表的分量"}.get(comp["method"], "描述值估算的分量")}
    q = mr.resolve_hsp(c["smiles"], spec).get("quantities", {})
    d, p, h = (q.get(k, {}).get("value") for k in ("deltaD", "deltaP", "deltaH"))
    if d is None or p is None or h is None:
        return {"reason": "HSP 算不出，分不出表面張力的極性部分"}
    return {"x": polar_fraction_from_hsp(d, p, h), "basis": f"由 HSP 換算（δD {d:.1f}、δP {p:.1f}、δH {h:.1f}）"}


def _mix(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """γ ＝ (Σφγ^¼)⁴；極性比例 ＝ Σφγx ÷ Σφγ。"""
    g = _sg.mix_gamma([(r["volume"], r["gamma"]) for r in rows])
    w = sum(r["volume"] * r["gamma"] for r in rows)
    x = sum(r["volume"] * r["gamma"] * r["x"] for r in rows) / w
    return {"gamma": g, "gammaD": g * (1 - x), "gammaP": g * x}


def _film_optics(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """乾膜的 n、ε、密度：n 以 Lorentz–Lorenz、ε 以 Clausius–Mossotti 依體積分率加成。"""
    from . import method_resolve as mr

    total = sum(r["volume"] for r in rows)
    ll = cm = 0.0
    for r in rows:
        n = mr.resolve_refractive_index(_spec(r["spec"]))["value"]
        e = mr.resolve_epsilon(_spec(r["spec"]))["value"]
        if n is None or e is None:
            raise ValueError(f"「{r['name']}」的折射率或介電常數算不出")
        ll += r["volume"] / total * (n * n - 1) / (n * n + 2)
        cm += r["volume"] / total * (e - 1) / (e + 2)
    return {"n": math.sqrt((1 + 2 * ll) / (1 - ll)), "eps": (1 + 2 * cm) / (1 - cm), "density": sum(r["mass"] for r in rows) / total}


def _rows(components: Sequence[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """(有用的成分, 缺什麼, 沒有結構而略過的名稱)。只有一個成分時不需要用量。"""
    from .viscosity import is_acrylate

    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    skipped: list[str] = []
    for i, c in enumerate(components):
        name = c["name"] if isinstance(c.get("name"), str) and c["name"].strip() != "" else f"第 {i + 1} 個成分"
        smiles = c.get("smiles")
        if not isinstance(smiles, str) or smiles.strip() == "":
            skipped.append(name)
            continue
        if c.get("zone") not in ("liquid", "solid"):
            raise ValueError("zone 必須是 liquid 或 solid")
        m, rho = _sg._num(c.get("massG")), _sg._num(c.get("density"))
        if len(components) == 1 and m is None:
            m = 1.0
        if m == 0:
            continue
        if m is None or m < 0 or rho is None or rho <= 0:
            problems.append(f"「{name}」缺{'用量' if m is None or m < 0 else '密度'}")
            continue
        solvent = c["zone"] == "liquid" and not is_acrylate(smiles)
        rows.append({"name": name, "smiles": smiles, "spec": c, "mass": m, "volume": m / rho, "solvent": solvent, "inFilm": not solvent and c.get("volatile") is not True})
    return rows, problems, skipped


# ---------- 端點 ----------


def _opt(d: Mapping[str, Any], key: str, lo: float, hi: float, label: str) -> float | None:
    v = d.get(key)
    if v is None:
        return None
    x = _sg._num(v)
    if x is None or not lo <= x <= hi:
        raise ValueError(f"{label}必須在 {lo:g} 到 {hi:g} 之間")
    return x


SPREAD_FULL, SPREAD_PARTIAL, SPREAD_NONE = "full", "partial", "none"


def spreading(sub: tuple[float, float], liquid: tuple[float, float]) -> dict[str, Any]:
    g = sum(liquid)
    c = _if.cos_theta(*sub, *liquid, g)
    state = SPREAD_FULL if c >= 1 else SPREAD_PARTIAL if c > 0 else SPREAD_NONE
    return {"state": state, "theta": 0.0 if c >= 1 else math.degrees(math.acos(max(c, -1.0))), "cosTheta": c}


def _substrate_result(item: Mapping[str, Any], film: Mapping[str, float] | None, liquid: Mapping[str, float] | None, film_nm: float, why: Mapping[str, str | None]) -> dict[str, Any]:
    s = load_substrates().get(str(item.get("id")))
    if s is None:
        raise ValueError(f"底材表沒有這個底材：{item.get('id')}")
    water, diiodo = _opt(item, "waterDeg", 0, 180, "水接觸角"), _opt(item, "diiodoDeg", 0, 180, "二碘甲烷接觸角")
    if (water is None) != (diiodo is None):
        raise ValueError(f"「{s.name}」的水與二碘甲烷接觸角要一起填")
    n_user = _opt(item, "refractiveIndex", 1, 5, "底材折射率")
    layer = _opt(item, "layerNm", 0, 1e5, "底材表層厚度") if s.layer_kind else None
    measured = _opt(item, "solutionDeg", 0, 180, "配方接觸角")
    out: dict[str, Any] = {"id": s.id, "name": s.name, "group": s.group, "hmds": s.hmds, "metal": s.metal, "note": s.note}
    if water is not None:
        d = gamma_d_from_diiodo(diiodo)  # type: ignore[arg-type]
        surf: tuple[float, float] | None = (d, gamma_p_from_water(water, d))
        basis, source = "user", f"使用者輸入的接觸角：水 {water:g}°、二碘甲烷 {diiodo:g}°"
    else:
        surf, basis, source = surface_of(s), s.basis, s.source
    no_surface = "沒有公開的表面能；填水與二碘甲烷接觸角就能算"
    out["surface"] = {"basis": basis, "source": source, **({"gamma": sum(surf), "gammaD": surf[0], "gammaP": surf[1]} if surf else {"reason": no_surface})}
    out["surface"]["waterDeg"] = water if water is not None else s.water
    out["surface"]["diiodoDeg"] = diiodo if water is not None else s.diiodo
    # 1. 鋪展
    if liquid is None and why["liquid"] is None:
        out["spreading"] = None  # 沒有溶劑：不是塗佈溶液，不列
    elif measured is None and (liquid is None or surf is None):
        out["spreading"] = {"reason": why["liquid"] if liquid is None else no_surface}
    else:
        theory = spreading(surf, (liquid["gammaD"], liquid["gammaP"])) if liquid is not None and surf is not None else None
        if measured is None:
            out["spreading"] = theory
        else:
            c = _cos(measured)
            ratio = None if theory is None or measured == 0 or theory["state"] == SPREAD_FULL else (1 + c) / (1 + theory["cosTheta"])
            state = SPREAD_FULL if measured == 0 else SPREAD_PARTIAL if measured < 90 else SPREAD_NONE
            out["spreading"] = {"state": state, "theta": measured, "cosTheta": c, "measured": True, "theoryTheta": theory and theory["theta"], "ratio": ratio}
    # 2. 回縮與針孔（金屬不列）；3. 附著
    if film is None or surf is None:
        reason = {"reason": why["film"] if film is None else no_surface}
        return {**out, "stability": None if s.metal else reason, "adhesion": reason}
    f = (film["gammaD"], film["gammaP"])
    dry = work_of_adhesion(f, surf)
    out["adhesion"] = {"dry": dry, "inWater": work_in_water(f, surf), "gammaInterface": _if.interfacial_tension(*f, *surf)}
    n = n_user if n_user is not None else s.n
    if s.metal:
        out["stability"] = None
    elif why["optics"] is not None:
        out["stability"] = {"reason": why["optics"]}
    elif n is None:
        out["stability"] = {"reason": "沒有可用的底材折射率；填底材折射率就能算"}
    else:
        eps = s.eps if s.eps is not None else n * n
        thick = layer if layer is not None else s.layer_nm
        silicon = (N_SILICON, EPS_SILICON, None)
        layers = [(n, eps, None)] if thick is None else [silicon] if thick == 0 else [(n, eps, thick), silicon]
        out["stability"] = {**stability(film_nm, {**film, "spreading": dry - 2 * film["gamma"]}, layers), "layerNm": thick, "n": n, "eps": eps}
    return out


def compute_coating(request: Mapping[str, Any]) -> dict[str, Any]:
    """請求：{"components": [{name, smiles, units?, fractionBasis?, zone, massG, density, volatile?}], "substrates": [{id, waterDeg?, diiodoDeg?, refractiveIndex?,
    layerNm?, solutionDeg?}], "filmNm"?, "bakeC"?, "filmTgC"?, "filmTgUpperOnly"?, "filmRefractiveIndex"?, "solutionGamma"?}。
    溶劑 ＝ Liquid 區中不含（甲基）丙烯酸酯的成分；乾膜 ＝ 溶劑與標成揮發的成分以外的全部成分。"""
    comps, subs = request.get("components"), request.get("substrates")
    if not isinstance(comps, list) or not comps or len(comps) > MAX_COMPONENTS or not all(isinstance(x, Mapping) for x in comps):
        raise ValueError("components 必須是 1 到 60 個物件的陣列")
    if not isinstance(subs, list) or not subs or len(subs) > MAX_SUBSTRATES or not all(isinstance(x, Mapping) for x in subs):
        raise ValueError("substrates 必須是 1 到 80 個物件的陣列")
    film_nm = _opt(request, "filmNm", 1, 1e5, "膜厚") or DEFAULT_FILM_NM
    bake, tg = _opt(request, "bakeC", -50, 500, "軟烤溫度"), _sg._num(request.get("filmTgC"))
    film_n, sol_gamma = _opt(request, "filmRefractiveIndex", 1, 3, "膜折射率"), _opt(request, "solutionGamma", 5, 100, "溶液表面張力")
    rows, problems, skipped = _rows(comps)
    for r in rows:
        try:
            g = _sg.component_gamma({**r["spec"], "smiles": r["smiles"]})
            x = g if "reason" in g else polar_fraction(r["spec"])
        except ValueError as e:
            g, x = {}, {"reason": str(e)}
        if "reason" in x:
            problems.append(f"「{r['name']}」的表面張力算不出：{x['reason']}")
        else:
            r.update(gamma=g["gamma"], gammaSource=g["gammaSource"], x=x["x"], splitBasis=x["basis"])
    in_film = [r for r in rows if r["inFilm"]]
    has_solvent = any(r["solvent"] for r in rows)
    bad = "；".join(problems) or None
    why: dict[str, str | None] = {"film": bad or (None if in_film else "配方沒有會留在膜裡的成分"), "liquid": bad if has_solvent or not rows else None, "optics": None}
    film: dict[str, float] | None = None
    if why["film"] is None:
        film = _mix(in_film)
        try:
            film.update(_film_optics(in_film))
        except ValueError as e:
            why["optics"] = str(e)
        if film_n is not None and why["optics"] is None:
            film["n"] = film_n
    liquid = _mix(rows) if has_solvent and bad is None else None
    if liquid is not None and sol_gamma is not None:
        liquid = {k: v * sol_gamma / liquid["gamma"] for k, v in liquid.items()}
    return {
        "status": "ok", "filmNm": film_nm, "film": film, "filmReason": why["film"], "solution": liquid, "solutionGammaUser": sol_gamma is not None, "skipped": skipped,
        # 任務 P11-4：有成分沒算進配方 Tg 時，Tg 只是上限；軟烤溫度低於上限就不能判斷（flows = None）
        "bake": None if bake is None or tg is None else {"bakeC": bake, "filmTgC": tg, "flows": True if bake >= tg else (None if request.get("filmTgUpperOnly") is True else False)},
        "components": [{"name": r["name"], "solvent": r["solvent"], "inFilm": r["inFilm"], "gamma": r["gamma"], "polarFraction": r["x"], "gammaSource": r["gammaSource"], "splitBasis": r["splitBasis"]}
                       for r in rows if "x" in r],
        "substrates": [_substrate_result(x, film, liquid, film_nm, why) for x in subs],
    }  # fmt: skip
