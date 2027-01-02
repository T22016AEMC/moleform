"""界面張力與潤濕（任務 P8-2，PLAN 8.7）。直接寫在 Python（D62）。

出處：van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009)，8.2.4 節（Young 式 8.6、鋪展係數、Zisman 的 γcr）、8.4 節（式 8.20–8.23，Owens–Wendt）、
Table 8.6（14 種液體的力分量）、Table 8.7（27 種聚合物的 γc、γs、γd、γp）、Table 8.8（Van Oss 的 LW／AB 分量，14 列，與 γd、γp 是不同的分解，不互換）、Example 8.4。

- 式 8.22（Owens–Wendt，F2）：γ12 = [(γ1d)^½ − (γ2d)^½]² + [(γ1p)^½ − (γ2p)^½]²。
- 式 8.23：1 + cosθ = (2/γLV)[(γSd·γLd)^½ + (γSp·γLp)^½]。cosθ > 1 → 完全潤濕（θ = 0）；cosθ < −1 → θ 回 missing 並說明。
- 式 8.6（Young，πeq ≈ 0）：γLV·cosθ = γSV − γSL ≈ γS − γSL（黏附張力）。
- 鋪展係數（書的定義）：S = γLV + γSL − γSV；**書原文：完全潤濕時 S 為負**（S < 0 → 完全潤濕、液體會鋪展；S ≥ 0 → 不完全潤濕）。
- 任務 P8-11（D77 補註）：液體沒有 γd、γp 時改用 Girifalco–Good（書頁 233）：式 8.7 γSL = γSV + γLV − 2Φ(γSV·γLV)^½；式 8.8 Φ ≈ 4(VS·VL)^⅓ / (VS^⅓ + VL^⅓)²；
  式 8.10 cosθ = 2Φ(γS/γLV)^½ − 1（πeq 取 0，忽略平衡展布壓）；γS ＝ 書 Table 8.2 的實測值（polymer_measured_p8_10.csv），沒有時用 Parachor（式 8.5，Sugden 值）。
  式 8.19 後書說明：此式只適用沒有氫鍵的物質（Fowkes 1964），有氫鍵的系統準確度較差。
- 資料只來自 `surface_energy.csv`（書的表號與頁碼，pending）；不在表內的物質（沒有 γd、γp）Owens–Wendt 輸出 missing，不補。γcr 只作資料顯示，不另做擬合。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from rdkit import Chem

from . import solvents as _sv
from .csv_reader import js_number, js_trim
from .tables import read_data_file
from .y_tables import _records

SURFACE_ENERGY_FILE = "surface_energy.csv"
SURFACE_ENERGY_COLUMNS = [
    "id", "table", "name_en", "smiles_or_polymer", "kind", "gamma", "gamma_d", "gamma_p", "gc", "neg_dgamma_dT", "polarity",
    "gamma_lw", "gamma_ab", "gamma_plus", "gamma_minus", "unit", "temperature_c", "source", "review_status", "note",
]  # fmt: skip
OW_MODEL = "Owens–Wendt 界面張力（van Krevelen & te Nijenhuis 4th ed. (2009)，式 8.22，F2 型 8.21b）"
CONTACT_MODEL = "接觸角（Owens–Wendt，van Krevelen & te Nijenhuis 4th ed. (2009)，式 8.23）"
YOUNG_MODEL = "Young 式（式 8.6，πeq ≈ 0）與鋪展係數 S = γLV + γSL − γSV（8.2.4 節）"
INTERFACIAL_TREND = "參考趨勢，非定量保證；書公式預估誤差見 MODELS.md；書的 γd、γp 來自特定液體與聚合物的實驗，括號值與 ≈ 值為書標的估計"
INTERFACIAL_DISCLAIMER = (
    "本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。"
)
GAMMA_UNIT = "mN/m"
ACCEPTED_TABLES = ("8.6", "8.7", "8.8")


class SurfaceEnergyTableError(Exception):
    """surface_energy.csv 格式錯誤（D22：不靜默略過）。"""

    def __init__(self, issues: list[str]):
        super().__init__("；".join(issues))
        self.issues = issues


@dataclass(frozen=True)
class SurfaceEnergyRow:
    id: str
    table: str
    name_en: str
    smiles: str
    kind: str
    gamma: float | None
    gamma_d: float | None
    gamma_p: float | None
    gc: float | None
    neg_dgamma_dt: float | None
    polarity: float | None
    gamma_lw: float | None
    gamma_ab: float | None
    gamma_plus: float | None
    gamma_minus: float | None
    temperature_c: float | None
    source: str
    note: str

    @property
    def has_components(self) -> bool:
        return self.gamma_d is not None and self.gamma_p is not None


def _num(text: str, where: str, issues: list[str]) -> float | None:
    if text == "":
        return None
    v = js_number(text)
    if math.isnan(v):
        issues.append(f"{where}：不是數字「{text}」")
        return None
    return v


@lru_cache(maxsize=1)
def load_surface_energy() -> tuple[SurfaceEnergyRow, ...]:
    issues: list[str] = []
    rows: list[SurfaceEnergyRow] = []
    seen: set[str] = set()
    for no, c in enumerate(_records(read_data_file(SURFACE_ENERGY_FILE), SURFACE_ENERGY_FILE, SURFACE_ENERGY_COLUMNS), start=2):
        (id_, table, name, smi, kind, g, gd, gp, gc, dg, pol, lw, ab, plus, minus, unit, temp, source, status, note) = c
        where = f"{SURFACE_ENERGY_FILE} 第 {no} 列"
        nums = [_num(x, where, issues) for x in (g, gd, gp, gc, dg, pol, lw, ab, plus, minus, temp)]
        if id_ == "" or name == "":
            issues.append(f"{where}：id、name_en 不可空白")
        if id_ in seen:
            issues.append(f"{where}：id 重複：{id_}")
        seen.add(id_)
        if table not in ACCEPTED_TABLES:
            issues.append(f"{where}：table 只能是 {'、'.join(ACCEPTED_TABLES)}")
        if kind not in ("liquid", "polymer"):
            issues.append(f"{where}：kind 只能是 liquid 或 polymer")
        if unit != "mN/m":
            issues.append(f"{where}：unit 必須是 mN/m")
        if f"Table {table}" not in source or "頁" not in source:
            issues.append(f"{where}：出處需寫明書名、表號（Table {table}）與書頁碼")
        if status != "pending":
            issues.append(f"{where}：review_status 必須是 pending")
        if smi != "" and Chem.MolFromSmiles(smi) is None:
            issues.append(f"{where}：SMILES 無法解析「{smi}」")
        if (gd != "" or gp != "") and not (gd != "" and gp != ""):
            issues.append(f"{where}：γd 與 γp 必須同時有或同時沒有")
        rows.append(SurfaceEnergyRow(id_, table, name, smi, kind, *nums[:6], *nums[6:10], nums[10], source, note))  # type: ignore[arg-type]
    if issues:
        raise SurfaceEnergyTableError(issues)
    return tuple(rows)


def _canonical_unmapped(smiles: str) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    for a in mol.GetAtoms():
        a.SetAtomMapNum(0)
    return Chem.MolToSmiles(mol)


def polymer_row_for(smiles: str, table: str | None = None) -> SurfaceEnergyRow | None:
    """重複單元與表中某個聚合物相同就回傳該列；table 指定時只看該表（預設優先 8.7，其次 8.8）。"""
    key = _canonical_unmapped(smiles)
    if key is None:
        return None
    order = [table] if table else ["8.7", "8.8"]
    for t in order:
        for r in load_surface_energy():
            if r.kind == "polymer" and r.table == t and r.smiles != "" and _canonical_unmapped(r.smiles) == key:
                return r
    # 任務 P8-52：沒有命中時，改比固定寫法（同一結構換寫法也查得到同一列）
    from .similar_structure import fixed_key

    fkey = fixed_key(smiles)
    if fkey is None:
        return None
    for t in order:
        for r in load_surface_energy():
            if r.kind == "polymer" and r.table == t and r.smiles != "" and fixed_key(r.smiles) == fkey:
                return r
    return None


def liquid_row_for(smiles: str) -> SurfaceEnergyRow | None:
    key = _canonical_unmapped(smiles)
    if key is None:
        return None
    for r in load_surface_energy():
        if r.kind == "liquid" and r.smiles != "" and _canonical_unmapped(r.smiles) == key:
            return r
    return None


def _q(value: float | None, unit: str, source: str, status: str = "predicted", **extra: Any) -> dict[str, Any]:
    if value is None:
        return {"value": None, "unit": unit, "source": source, "status": "missing", **extra}
    return {"value": value, "unit": unit, "source": source, "status": status, **extra}


# ---------- 公式 ----------


def interfacial_tension(d1: float, p1: float, d2: float, p2: float) -> float:
    """式 8.22：γ12 = (√γ1d − √γ2d)² + (√γ1p − √γ2p)²。"""
    return (math.sqrt(d1) - math.sqrt(d2)) ** 2 + (math.sqrt(p1) - math.sqrt(p2)) ** 2


def cos_theta(sd: float, sp: float, ld: float, lp: float, g_lv: float) -> float:
    """式 8.23：1 + cosθ = (2/γLV)[(γSd γLd)^½ + (γSp γLp)^½]。"""
    return 2 * (math.sqrt(sd * ld) + math.sqrt(sp * lp)) / g_lv - 1


def girifalco_phi(v_s: float, v_l: float) -> float:
    """式 8.8（書頁 233）：Φ ≈ 4(VS·VL)^⅓ / (VS^⅓ + VL^⅓)²。V 為莫耳體積（cm³/mol）。"""
    return 4 * (v_s * v_l) ** (1 / 3) / (v_s ** (1 / 3) + v_l ** (1 / 3)) ** 2


def gg_interfacial_tension(g_s: float, g_lv: float, phi: float) -> float:
    """式 8.7（書頁 233）：γSL = γSV + γLV − 2Φ(γSV·γLV)^½（γSV ≈ γS）。"""
    return g_s + g_lv - 2 * phi * math.sqrt(g_s * g_lv)


def gg_cos_theta(g_s: float, g_lv: float, phi: float) -> float:
    """式 8.10（書頁 233）：cosθ = 2Φ(γS/γLV)^½ − 1 − πeq/γLV ≈ 2Φ(γS/γLV)^½ − 1（πeq 取 0）。"""
    return 2 * phi * math.sqrt(g_s / g_lv) - 1


# ---------- Girifalco–Good 的輸入（任務 P8-11）----------

GG_MODEL = "Girifalco–Good 界面張力（van Krevelen & te Nijenhuis 4th ed. (2009)，式 8.7、8.8，書頁 233）"
GG_CONTACT_MODEL = "接觸角（Girifalco–Good，書式 8.10，書頁 233；πeq 取 0）"
GG_NOTE = (
    "液體沒有 γd、γp 的公開文獻值，改用 Girifalco–Good（式 8.7、8.8、8.10）；忽略平衡展布壓（πeq 取 0）。"
    "書提到這組式子只適用沒有氫鍵的物質（式 8.19 後的說明，Fowkes 1964），有氫鍵的系統準確度較差"
)
GG_UNC_BASIS = "與 Owens–Wendt 的平均差異"
MEASURED_FILE = "polymer_measured_p8_10.csv"


@lru_cache(maxsize=1)
def _measured_surface_tension() -> tuple[tuple[str, str, float], ...]:
    """書 Table 8.2 的實測表面張力（polymer_measured_p8_10.csv 的「採用」列）：(標準化 SMILES, 名稱, 值)。"""
    from .csv_reader import parse_csv

    recs = parse_csv(read_data_file(MEASURED_FILE))
    head = recs[0]
    out: list[tuple[str, str, float]] = []
    for r in recs[1:]:
        row = dict(zip(head, r))
        if row.get("物性") != "surface_tension" or row.get("採用") != "是":
            continue
        key = _canonical_unmapped(row["重複單元 SMILES"])
        if key is not None:
            out.append((key, row["名稱"], float(row["採用值"])))
    return tuple(out)


def _polymer_parts(m: Mapping[str, Any]) -> list[tuple[str, float]]:
    from . import property_methods as pm

    smiles = m.get("smiles")
    if not isinstance(smiles, str):
        return []
    spec: dict[str, Any] = {"smiles": smiles}
    if m.get("units"):
        spec["units"] = m["units"]
        if m.get("fractionBasis"):
            spec["fractionBasis"] = m["fractionBasis"]
    return pm.unit_parts(spec) or [(smiles, 1.0)]


def _unit_molar_volume(smiles: str) -> tuple[float, str] | tuple[None, str]:
    """重複單元的莫耳體積：書（Vm 模組，Table 4.10，非晶 298 K）＞ 新方法（密度 → M/ρ）。"""
    from . import property_methods as pm
    from . import vm as _vm

    res = _vm.compute_molar_volume_density(smiles)
    if res["status"] == "ok" and res.get("amorphous"):
        return res["amorphous"]["vm"], "書的 Vm 模組（Table 4.10，非晶，298 K）"
    try:
        return pm.predict_unit(smiles)["vm"], "新方法密度（M/ρ；書的 Vm 基團缺值）"
    except Exception as e:  # noqa: BLE001
        return None, f"算不出重複單元的莫耳體積：{e}"


def _solid_gamma_gg(m: Mapping[str, Any]) -> dict[str, Any]:
    """Girifalco–Good 用的固體 γS 與 VS。γS：書 Table 8.2 實測值（單一單元且在表內）＞ Parachor（式 8.5，Sugden 值，書頁 234 說明用 Sugden 原值最接近實驗）。
    共聚物：Ps 與 V 各依莫耳分率加成（Parachor 的 Ps、V 都是可加成量）。"""
    from . import parachor as par

    parts = _polymer_parts(m)
    if not parts:
        return {"reason": "固體沒有結構（SMILES）"}
    vols: list[tuple[float, float]] = []
    vol_src = ""
    for s, x in parts:
        v, why = _unit_molar_volume(s)
        if v is None:
            return {"reason": why}
        vols.append((v, x))
        vol_src = why
    v_s = sum(v * x for v, x in vols)
    out: dict[str, Any] = {"vs": v_s, "vsSource": vol_src + ("；共聚物依莫耳分率加成" if len(parts) > 1 else "")}
    if len(parts) == 1:
        key = _canonical_unmapped(parts[0][0])
        hit = next(((n, g) for k, n, g in _measured_surface_tension() if k == key), None)
        if hit is not None:
            out.update({"gammaS": hit[1], "method": "table8.2", "source": f"書 Table 8.2 的實測值（{hit[0]}；書頁 235）", "status": "literature"})
            return out
    ps_total = 0.0
    for s, x in parts:
        c = par.count_parachor_units(Chem.MolFromSmiles(s))
        if c["missing"]:
            return {"reason": f"Parachor：Table 8.1 沒有涵蓋的原子或結構（{len(c['missing'])} 處），書 Table 8.2 也沒有這個聚合物的實測值"}
        ps = par.parachor_sets(c["counts"])["sugden"]
        if ps["value"] is None:
            return {"reason": f"Parachor（Sugden 值）算不出：{ps.get('reason', '')}"}
        ps_total += ps["value"] * x
    out.update({"gammaS": (ps_total / v_s) ** 4, "method": "parachor", "psTotal": ps_total, "status": "predicted",
                "source": "Parachor 基團加成（式 8.5，Table 8.1 的 Sugden 值，書頁 231）；書 Table 8.2 沒有這個聚合物的實測值" + ("；共聚物 Ps、V 依莫耳分率加成" if len(parts) > 1 else "")})
    return out


def _liquid_volume_gg(m: Mapping[str, Any]) -> dict[str, Any]:
    """液體的莫耳體積 VL：溶劑資料表（M ÷ ρ，25 °C）＞ 小分子新方法密度（M/ρ）。"""
    from . import parachor as par
    from . import property_methods as pm

    smiles = m.get("smiles") or (m["solvent"].smiles if m.get("solvent") is not None else None)
    if not isinstance(smiles, str) or smiles == "":
        return {"reason": f"「{m['label']}」沒有結構（SMILES），算不出莫耳體積"}
    sid = m["solvent"].id if m.get("solvent") is not None else None
    vol, _why = par.volume_for(smiles, None, False, None, None, None, sid)
    if vol is not None:
        return {"vl": vol["value"], "vlSource": vol["basis"]}
    try:
        p = pm.predict_unit(smiles)
    except Exception as e:  # noqa: BLE001
        return {"reason": f"「{m['label']}」算不出莫耳體積：{e}"}
    return {"vl": p["vm"], "vlSource": "小分子新方法密度（M/ρ；溶劑資料表沒有密度）"}


def _gamma_at_25(m: Mapping[str, Any]) -> dict[str, Any]:
    """任務 P11-4：呼叫端給了液體密度時，γLV 和成分明細、混合計算用同一個值（溶劑資料表 ＞ 單體文獻表 ＞ Parachor，25 °C）。"""
    from . import surface_gradient as sg

    g = sg.component_gamma({"smiles": m["smiles"], "density": m["density"], "userDensity": m.get("userDensity")})
    if "reason" in g:
        return _q(None, GAMMA_UNIT, "—", reason=g["reason"])
    return _q(g["gamma"], GAMMA_UNIT, g["gammaSource"], "predicted" if g["gammaMethod"] == "parachor" else "literature", temperatureC=25.0)


def gg_inputs(solid: Mapping[str, Any], liquid: Mapping[str, Any]) -> dict[str, Any]:
    """Girifalco–Good 的全部輸入；缺任何一項時回傳 {reasons: [...]}。"""
    reasons: list[str] = []
    s = _solid_gamma_gg(solid)
    if "reason" in s:
        reasons.append(s["reason"])
    lv = _gamma_of(liquid) if liquid.get("density") is None else _gamma_at_25(liquid)
    if lv["value"] is None:
        reasons.append(lv.get("reason") or f"「{liquid['label']}」沒有表面張力")
    l = _liquid_volume_gg(liquid)
    if "reason" in l:
        reasons.append(l["reason"])
    if reasons:
        return {"reasons": reasons}
    return {"solid": s, "gammaLV": lv, "vl": l["vl"], "vlSource": l["vlSource"], "reasons": []}


def gg_outputs(g_s: float, g_lv: float, v_s: float, v_l: float) -> dict[str, float]:
    """Girifalco–Good 的四個結果（γSL、cosθ、黏附張力、鋪展係數），θ 的處理同 Owens–Wendt（cosθ > 1 → 0°；< −1 → 沒有 θ）。"""
    phi = girifalco_phi(v_s, v_l)
    g_sl = gg_interfacial_tension(g_s, g_lv, phi)
    c = gg_cos_theta(g_s, g_lv, phi)
    out = {"phi": phi, "gamma12": g_sl, "cosTheta": c, "adhesionTension": g_s - g_sl, "spreadingCoefficient": g_lv + g_sl - g_s}
    if c > 1:
        out["theta"] = 0.0
    elif c >= -1:
        out["theta"] = math.degrees(math.acos(c))
    return out


# ---------- 物質解析 ----------


def resolve_material(spec: object) -> dict[str, Any]:
    """spec：{materialId? | solventId? | smiles? | name?}。回傳 {status, label, kind, row, gamma(dict), source...}；找不到回 status = missing 並說明。"""
    if not isinstance(spec, Mapping):
        raise ValueError("物質需要 JSON 物件（materialId、solventId、smiles 或 name 擇一）")
    rows = load_surface_energy()
    row: SurfaceEnergyRow | None = None
    solvent: _sv.Solvent | None = None
    smiles = spec.get("smiles")
    if isinstance(spec.get("materialId"), str):
        row = next((r for r in rows if r.id == spec["materialId"]), None)
        if row is None:
            raise ValueError(f"surface_energy.csv 沒有這個 id：{spec['materialId']}")
    elif isinstance(spec.get("solventId"), str):
        solvent = _sv.get_solvent(spec["solventId"])
        if solvent is None:
            raise ValueError(f"溶劑資料表沒有這個溶劑：{spec['solventId']}")
        row = liquid_row_for(solvent.smiles)
    elif isinstance(smiles, str) and js_trim(smiles) != "":
        if Chem.MolFromSmiles(smiles) is None:
            raise ValueError("RDKit 無法解析這個 SMILES")
        if "*" in smiles:
            units = spec.get("units")
            # 任務 P8-10：共聚物（兩種以上單元）不以第一種單元代表，不比對書的表
            row = None if isinstance(units, list) and len(units) > 1 else polymer_row_for(smiles)
        else:
            row = liquid_row_for(smiles)
            sid = _sv.solvent_id_for_smiles(smiles)
            solvent = _sv.get_solvent(sid) if sid else None
    elif isinstance(spec.get("name"), str):
        key = spec["name"].strip().lower()
        row = next((r for r in rows if r.name_en.lower() == key and r.table in ("8.6", "8.7")), None) or next((r for r in rows if r.name_en.lower() == key), None)
    else:
        raise ValueError("物質需要 materialId、solventId、smiles 或 name 其中一個")
    label = row.name_en if row is not None else (solvent.name_en if solvent is not None else str(smiles or spec.get("name") or ""))
    kind = row.kind if row is not None else ("liquid" if solvent is not None else ("polymer" if isinstance(smiles, str) and "*" in smiles else "unknown"))
    spec_units = spec.get("units") if isinstance(spec.get("units"), list) else None
    return {"row": row, "solvent": solvent, "label": label, "kind": kind, "smiles": smiles if isinstance(smiles, str) else None,
            "units": spec_units, "fractionBasis": spec.get("fractionBasis")}


SOLVENT_COMPONENTS_NOTE = "溶劑資料表的 γd、γp（D72 公開文獻，pending）"


def components_of(m: Mapping[str, Any]) -> dict[str, Any] | None:
    """γd、γp 的來源（任務 P8-10）：書 Table 8.6／8.7 ＞ 溶劑資料表的 γd、γp（液體）＞ 新方法（聚合物，Table 8.7 校準）。
    回傳 {gd, gp, gamma?, source, status, method, unc: {gd, gp, gamma}}；沒有時回傳 None。"""
    row: SurfaceEnergyRow | None = m["row"]
    if row is not None and row.has_components:
        return {"gd": row.gamma_d, "gp": row.gamma_p, "gamma": row.gamma, "source": row.source, "status": "literature", "method": "book", "unc": {}}
    s: _sv.Solvent | None = m["solvent"]
    if s is not None:
        d, p = s.pick("surface_tension_d"), s.pick("surface_tension_p")
        if d is not None and p is not None:
            src = f"溶劑資料表：{d.source}；{d.source_detail}（{d.temperature_c} °C）"
            return {"gd": d.value, "gp": p.value, "gamma": None, "source": src, "status": "literature", "method": "solventTable", "unc": {}}
        return None
    if m["kind"] == "polymer" and isinstance(m.get("smiles"), str) and "*" in m["smiles"]:
        from . import fill_p8_10 as fill

        spec: dict[str, Any] = {"smiles": m["smiles"]}
        if m.get("units"):
            spec["units"] = m["units"]
            if m.get("fractionBasis"):
                spec["fractionBasis"] = m["fractionBasis"]
        r = fill.polymer_surface(spec)
        if r["method"] == "table8.7":
            return None
        return {"gd": r["gamma_d"]["value"], "gp": r["gamma_p"]["value"], "gamma": r["gamma"]["value"], "source": r["gamma"]["source"],
                "status": "predicted", "method": "newMethod", "note": r["gamma"].get("note", ""),
                "unc": {k: r[k].get("uncertainty") for k in ("gamma_d", "gamma_p", "gamma")}}
    return None


def _gamma_of(m: Mapping[str, Any]) -> dict[str, Any]:
    """γ（液體：γLV；固體：γS≈γSV）。優先書的表（Table 8.6／8.7），其次溶劑資料表（液體）。"""
    row: SurfaceEnergyRow | None = m["row"]
    s: _sv.Solvent | None = m["solvent"]
    if row is not None and row.gamma is not None:
        return _q(row.gamma, GAMMA_UNIT, row.source, "literature", temperatureC=row.temperature_c, table=row.table)
    if s is not None:
        v = s.pick("surface_tension")
        if v is not None:
            return _q(v.value, v.unit, f"{v.source}；{v.source_detail}", "literature", temperatureC=v.temperature_c, table="solvents.csv")
        d, p = s.pick("surface_tension_d"), s.pick("surface_tension_p")
        if d is not None and p is not None:
            return _q(d.value + p.value, GAMMA_UNIT, f"γLV ＝ γd ＋ γp（同一來源：{d.source}）", "literature", temperatureC=d.temperature_c, table="solvents.csv")
        return _q(None, GAMMA_UNIT, "溶劑資料表", reason="溶劑資料表沒有這個溶劑的表面張力（找不到可引用且標明溫度的值）")
    c = components_of(m)
    if c is not None and c["method"] == "newMethod":
        return _q(c["gamma"], GAMMA_UNIT, c["source"], "predicted", uncertainty=c["unc"].get("gamma"), note=c.get("note", ""))
    return _q(None, GAMMA_UNIT, "surface_energy.csv", reason="這個物質不在 surface_energy.csv，也不在溶劑資料表")


def _components_reason(m: Mapping[str, Any]) -> str | None:
    """沒有 γd、γp 的原因；有就回傳 None。"""
    row: SurfaceEnergyRow | None = m["row"]
    if row is not None and row.has_components:
        return None
    if components_of(m) is not None:
        return None
    if row is not None and row.table == "8.8":
        return f"「{m['label']}」只在 Table 8.8（Van Oss 的 LW／AB 分量，與 Owens–Wendt 的 γd、γp 是不同的分解，不互換）"
    if m["kind"] == "liquid" or m["solvent"] is not None:
        return f"「{m['label']}」不在書 Table 8.6（14 種液體），溶劑資料表也沒有 γd、γp 的公開文獻值（D72：找不到就留空）"
    return f"「{m['label']}」不在書 Table 8.7（27 種聚合物），沒有 γd、γp；不補、不用其他來源推算"


def _describe(m: Mapping[str, Any]) -> dict[str, Any]:
    row: SurfaceEnergyRow | None = m["row"]
    reason = _components_reason(m)
    out: dict[str, Any] = {"label": m["label"], "kind": m["kind"], "smiles": m["smiles"], "gamma": _gamma_of(m)}
    if row is not None:
        out["materialId"] = row.id
        out["table"] = row.table
        out["note"] = row.note
        out["gc"] = _q(row.gc, GAMMA_UNIT, row.source, "literature") if row.gc is not None else None
    comp = components_of(m) if reason is None else None
    if comp is not None and comp["method"] != "book":
        out["gammaD"] = _q(comp["gd"], GAMMA_UNIT, comp["source"], comp["status"], uncertainty=comp["unc"].get("gamma_d"))
        out["gammaP"] = _q(comp["gp"], GAMMA_UNIT, comp["source"], comp["status"], uncertainty=comp["unc"].get("gamma_p"))
        out["componentsMethod"] = comp["method"]
    elif reason is None and row is not None:
        out["gammaD"] = _q(row.gamma_d, GAMMA_UNIT, row.source, "literature")
        out["gammaP"] = _q(row.gamma_p, GAMMA_UNIT, row.source, "literature")
        if row.gamma is not None and row.gamma_d is not None and row.gamma_p is not None and abs(row.gamma - (row.gamma_d + row.gamma_p)) > 0.5:
            out["closureNote"] = f"書值 γ = {row.gamma:g} 與 γd + γp = {row.gamma_d + row.gamma_p:g} 不相等（書印 ± 或 ≈ 值）；式 8.22 只用分量"
    else:
        out["gammaD"] = _q(None, GAMMA_UNIT, "surface_energy.csv", reason=reason)
        out["gammaP"] = _q(None, GAMMA_UNIT, "surface_energy.csv", reason=reason)
    out["componentsReason"] = reason
    return out


def _tentative_note(m: Mapping[str, Any]) -> list[str]:
    row: SurfaceEnergyRow | None = m["row"]
    notes: list[str] = []
    if row is not None and row.has_components and ("括號" in row.note or "≈" in row.note or "∼" in row.note or "±" in row.note):
        notes.append(f"「{row.name_en}」的分量含書標為估計的值（{row.table}）：{row.note}")
    return notes


# ---------- 端點邏輯 ----------


def compute_interfacial(spec_a: object, spec_b: object) -> dict[str, Any]:
    """兩個物質之間的界面張力 γ12（式 8.22）。任一物質沒有 γd、γp → γ12 為 missing 並逐項說明。"""
    a, b = resolve_material(spec_a), resolve_material(spec_b)
    da, db = _describe(a), _describe(b)
    reasons: list[str] = [r for r in (da["componentsReason"], db["componentsReason"]) if r]
    gamma12 = None
    if not reasons:
        ca, cb = components_of(a), components_of(b)
        gamma12 = interfacial_tension(ca["gd"], ca["gp"], cb["gd"], cb["gp"])  # type: ignore[index]
    notes = _tentative_note(a) + _tentative_note(b)
    for d in (da, db):
        if d.get("closureNote"):
            notes.append(d["closureNote"])
    q = _q(gamma12, GAMMA_UNIT, OW_MODEL)
    if gamma12 is None:
        q["reason"] = "；".join(reasons)
    return {
        "status": "ok" if gamma12 is not None else "missing", "model": OW_MODEL, "confidence": "參考趨勢", "trend": INTERFACIAL_TREND,
        "a": da, "b": db, "quantities": {"gamma12": q}, "notes": notes, "reasons": reasons,
    }  # fmt: skip


def verdict_of(s: float, cos_t: float) -> str:
    if s <= 0 or cos_t >= 1:
        return "完全潤濕（書：S 為負時完全潤濕，θ = 0°）"
    if cos_t >= 0:
        return "部分潤濕（0° < θ < 90°）"
    return "不潤濕（θ > 90°，液體傾向從固體表面收縮）"


def compute_wetting(solid_spec: object, liquid_spec: object) -> dict[str, Any]:
    """固體（聚合物）與液體：γ12（式 8.22）、cosθ 與 θ（式 8.23）、黏附張力（式 8.6）、鋪展係數 S = γLV + γSL − γSV。"""
    solid, liquid = resolve_material(solid_spec), resolve_material(liquid_spec)
    rho = liquid_spec.get("density") if isinstance(liquid_spec, Mapping) else None
    if isinstance(rho, (int, float)) and not isinstance(rho, bool) and math.isfinite(rho) and rho > 0 and isinstance(liquid["smiles"], str) and "*" not in liquid["smiles"]:
        liquid = {**liquid, "density": float(rho), "userDensity": liquid_spec.get("userDensity")}  # type: ignore[union-attr]
    ds, dl = _describe(solid), _describe(liquid)
    g_sv_q, g_lv_q = ds["gamma"], dl["gamma"]
    reasons: list[str] = [r for r in (ds["componentsReason"], dl["componentsReason"]) if r]
    if solid["kind"] != "polymer":
        reasons.append("固體需要聚合物（重複單元 SMILES，含 *，或 surface_energy.csv 的聚合物 id）")
    notes = _tentative_note(solid) + _tentative_note(liquid)
    absent = lambda unit, why: _q(None, unit, YOUNG_MODEL, reason=why)  # noqa: E731
    reason_text = "；".join(reasons) if reasons else None
    out_q: dict[str, Any] = {"gammaSV": g_sv_q, "gammaLV": g_lv_q}
    result: dict[str, Any] = {
        "model": f"{OW_MODEL}；{CONTACT_MODEL}；{YOUNG_MODEL}", "confidence": "參考趨勢", "trend": INTERFACIAL_TREND, "method": "owensWendt",
        "solid": ds, "liquid": dl, "notes": notes, "reasons": reasons,
    }  # fmt: skip
    if dl["componentsReason"] is not None and solid["kind"] == "polymer":
        return _wetting_gg(result, solid, liquid, reasons, notes)
    if reasons or g_sv_q["value"] is None or g_lv_q["value"] is None:
        why = reason_text or "表面張力缺值"
        out_q.update({
            "gamma12": absent(GAMMA_UNIT, why), "cosTheta": absent("", why), "theta": absent("°", why),
            "adhesionTension": absent(GAMMA_UNIT, why), "spreadingCoefficient": absent(GAMMA_UNIT, why),
        })  # fmt: skip
        return {**result, "status": "missing", "quantities": out_q, "verdict": None}
    cs, cl = components_of(solid), components_of(liquid)
    assert cs is not None and cl is not None
    g_sv, g_lv = g_sv_q["value"], g_lv_q["value"]
    g_sl = interfacial_tension(cs["gd"], cs["gp"], cl["gd"], cl["gp"])
    cos_t = cos_theta(cs["gd"], cs["gp"], cl["gd"], cl["gp"], g_lv)
    for c, who in ((cs, "固體"), (cl, "液體")):
        if c["method"] == "newMethod":
            notes.append(f"{who}的 γd、γp 用新方法（書 Table 8.7 沒有這個聚合物）：{c['source']}；參考趨勢")
        elif c["method"] == "solventTable":
            notes.append(f"{who}的 γd、γp 取自{SOLVENT_COMPONENTS_NOTE}：{c['source']}")
    adhesion = g_sv - g_sl  # 式 8.6：γLV cosθ ≈ γS − γSL
    s_coef = g_lv + g_sl - g_sv  # 書的定義（8.2.4 節）；負值 → 完全潤濕
    out_q["gamma12"] = _q(g_sl, GAMMA_UNIT, OW_MODEL)
    out_q["cosTheta"] = _q(cos_t, "", CONTACT_MODEL)
    if cos_t > 1:
        out_q["theta"] = _q(0.0, "°", CONTACT_MODEL, note="cosθ > 1：完全潤濕，θ 以 0° 表示")
    elif cos_t < -1:
        out_q["theta"] = _q(None, "°", CONTACT_MODEL, reason=f"cosθ = {cos_t:.3f} < −1，式 8.23 的輸入（書的分量與估計值）無法給出物理上成立的角度，不給 θ")
    else:
        out_q["theta"] = _q(math.degrees(math.acos(cos_t)), "°", CONTACT_MODEL)
    out_q["adhesionTension"] = _q(adhesion, GAMMA_UNIT, YOUNG_MODEL + "；式 8.6：γLV·cosθ ≈ γS − γSL（πeq ≈ 0）")
    out_q["spreadingCoefficient"] = _q(s_coef, GAMMA_UNIT, YOUNG_MODEL + "；S = γLV + γSL − γSV（書的定義，S 為負時完全潤濕）")
    if cs["method"] == "newMethod":
        _propagate_wetting(out_q, cs, cl, g_lv)
    if cos_t < -1:
        verdict = "不潤濕（cosθ < −1，式 8.23 無法給出角度）"
    else:
        verdict = verdict_of(s_coef, cos_t)
    if abs(adhesion / g_lv - cos_t) > 0.02:
        notes.append(
            f"式 8.23 的 cosθ（{cos_t:.3f}）與 Young 式（γS − γSL）/γLV（{adhesion / g_lv:.3f}）略有差異：式 8.23 只用分量，Young 式用書的 γS（γ ≠ γd + γp 時兩者不同）"
        )
    return {**result, "status": "ok", "quantities": out_q, "verdict": verdict}


@lru_cache(maxsize=1)
def gg_uncertainty() -> dict[str, dict[str, Any]]:
    """Girifalco–Good 的 ±（任務 P8-11 第 2 點）：descriptor_test_errors.csv 的 interfacial 列（engine/scripts/p8_11_gg_check.py 只跑一次寫入）。"""
    from . import property_methods as pm

    out: dict[str, dict[str, Any]] = {}
    for key in ("gamma12", "theta", "adhesionTension", "spreadingCoefficient"):
        u = pm.uncertainty("interfacial", f"gg_{key}", "girifalco-good")
        if u is not None:
            out[key] = {"value": u["value"], "unit": u["unit"], "n": u["n"], "basis": f"{GG_UNC_BASIS}（{u['n']} 組液體與聚合物，書 Table 8.6、8.7）"}
    return out


def _wetting_gg(result: dict[str, Any], solid: Mapping[str, Any], liquid: Mapping[str, Any], ow_reasons: list[str], notes: list[str]) -> dict[str, Any]:
    """液體沒有 γd、γp：用 Girifalco–Good（式 8.7、8.8、8.10）。算不出時回 missing，原因包含 Owens–Wendt 缺什麼與 Girifalco–Good 缺什麼。"""
    gi = gg_inputs(solid, liquid)
    result = {**result, "method": "girifalcoGood", "model": f"{GG_MODEL}；{GG_CONTACT_MODEL}；{YOUNG_MODEL}"}
    if gi["reasons"]:
        why = "；".join(ow_reasons + ["Girifalco–Good 也算不出：" + "、".join(gi["reasons"])])
        absent = lambda unit: _q(None, unit, GG_MODEL, reason=why)  # noqa: E731
        q = {"gammaSV": absent(GAMMA_UNIT), "gammaLV": absent(GAMMA_UNIT), "gamma12": absent(GAMMA_UNIT), "cosTheta": absent(""), "theta": absent("°"),
             "adhesionTension": absent(GAMMA_UNIT), "spreadingCoefficient": absent(GAMMA_UNIT)}
        return {**result, "status": "missing", "quantities": q, "verdict": None, "reasons": ow_reasons + gi["reasons"]}
    s = gi["solid"]
    g_lv = gi["gammaLV"]["value"]
    o = gg_outputs(s["gammaS"], g_lv, s["vs"], gi["vl"])
    unc = gg_uncertainty()
    from . import property_methods as pm

    q: dict[str, Any] = {}
    q["gammaSV"] = _q(s["gammaS"], GAMMA_UNIT, s["source"], s["status"],
                      **({"uncertainty": pm.uncertainty("book", "surface_tension_parachor", "book")} if s["method"] == "parachor" else {}))
    q["gammaLV"] = gi["gammaLV"]
    q["gamma12"] = _q(o["gamma12"], GAMMA_UNIT, GG_MODEL)
    q["cosTheta"] = _q(o["cosTheta"], "", GG_CONTACT_MODEL)
    if o["cosTheta"] > 1:
        q["theta"] = _q(0.0, "°", GG_CONTACT_MODEL, note="cosθ > 1：完全潤濕，θ 以 0° 表示")
    elif o["cosTheta"] < -1:
        q["theta"] = _q(None, "°", GG_CONTACT_MODEL, reason=f"cosθ = {o['cosTheta']:.3f} < −1，式 8.10 無法給出物理上成立的角度，不給 θ")
    else:
        q["theta"] = _q(o["theta"], "°", GG_CONTACT_MODEL)
    q["adhesionTension"] = _q(o["adhesionTension"], GAMMA_UNIT, YOUNG_MODEL + "；式 8.6：γLV·cosθ ≈ γS − γSL（πeq ≈ 0），γSL 用式 8.7")
    q["spreadingCoefficient"] = _q(o["spreadingCoefficient"], GAMMA_UNIT, YOUNG_MODEL + "；S = γLV + γSL − γSV（書的定義，S 為負時完全潤濕），γSL 用式 8.7")
    for k in ("gamma12", "theta", "adhesionTension", "spreadingCoefficient"):
        if k in unc and q[k]["value"] is not None:
            q[k]["uncertainty"] = unc[k]
    notes = list(notes) + [
        GG_NOTE,
        f"Φ = {o['phi']:.3f}（式 8.8；VS = {s['vs']:.1f} cm³/mol：{s['vsSource']}；VL = {gi['vl']:.1f} cm³/mol：{gi['vlSource']}）",
        f"固體 γS：{s['source']}",
    ]
    verdict = "不潤濕（cosθ < −1，式 8.10 無法給出角度）" if o["cosTheta"] < -1 else verdict_of(o["spreadingCoefficient"], o["cosTheta"])
    return {**result, "status": "ok", "quantities": q, "verdict": verdict, "notes": notes, "reasons": [], "ggPhi": o["phi"], "gammaSMethod": s["method"]}


def _propagate_wetting(out_q: dict[str, Any], cs: Mapping[str, Any], cl: Mapping[str, Any], g_lv: float) -> None:
    """固體的 γd、γp 用新方法時，γ12、θ、黏附張力、鋪展係數的預估誤差：由 γd、γp 的預估誤差一階傳遞（數值微分，兩者視為獨立）。"""
    ud, up = (cs["unc"].get("gamma_d") or {}).get("value"), (cs["unc"].get("gamma_p") or {}).get("value")
    if not ud or not up:
        return

    def outputs(gd: float, gp: float) -> dict[str, float]:
        gsl = interfacial_tension(gd, gp, cl["gd"], cl["gp"])
        c = cos_theta(gd, gp, cl["gd"], cl["gp"], g_lv)
        r = {"gamma12": gsl, "adhesionTension": gd + gp - gsl, "spreadingCoefficient": g_lv + gsl - gd - gp}
        if -1 <= c <= 1:
            r["theta"] = math.degrees(math.acos(c))
        return r

    base = outputs(cs["gd"], cs["gp"])
    h = 1e-4
    dd = outputs(cs["gd"] + h, cs["gp"])
    dp = outputs(cs["gd"], max(cs["gp"], 0.0) + h)
    basis = "由固體 γd、γp 的預估誤差一階傳遞"
    for k, v in base.items():
        if k not in dd or k not in dp or out_q.get(k, {}).get("value") is None:
            continue
        err = math.hypot((dd[k] - v) / h * ud, (dp[k] - v) / h * up)
        unit = "°" if k == "theta" else GAMMA_UNIT
        out_q[k]["uncertainty"] = {"value": err, "unit": unit, "n": None, "basis": basis}


def list_materials() -> dict[str, Any]:
    """下拉選單用：表中聚合物（Table 8.7 有分量；Table 8.8 只有 Van Oss 分量）與液體（Table 8.6）。"""
    pol = []
    liq = []
    for r in load_surface_energy():
        item = {"id": r.id, "name": r.name_en, "smiles": r.smiles, "table": r.table, "hasComponents": r.has_components}
        (pol if r.kind == "polymer" else liq).append(item)
    return {"polymers": pol, "liquids": liq}
