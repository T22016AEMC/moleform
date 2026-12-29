"""物性採用哪個方法（任務 P8-8；DECISIONS D07、D08、D74 補註、D76）。

新方法：本機計算描述值（`descriptors.py`；RDKit 3D，xtb 選配）加文獻實測值校準（`descriptor_models.py`，係數表
descriptor_calibration.csv，P8-8 的 descriptor_calibration_p8_8.csv 覆蓋同一列並加上小分子與 HSP 三分量）。

- 任務 P8-9（D77）：一律用 RDKit 3D 描述值；xtb 的程式碼（set_xtb_path、/settings/xtb）與係數保留，介面不呼叫。
- 小分子：有文獻值（溶劑資料表 solvents.csv ＞ small_molecule_benchmark.csv）時用文獻值；沒有才用新方法，
  密度、折射率、介電常數用小分子係數（任務 P8-9，D77）。
- 每個新方法的值附「預估誤差」＝檢驗組平均絕對誤差（descriptor_test_errors.csv）。
- HSP 改用 SP2008（hsp_sp2008.py，D77）；本模組只保留「δD 由折射率換算」（delta_d_from_n），供 SP2008 只缺 δD 時使用。
- 共聚物：每個單元各算，再依莫耳分率加權（MODELS.md）：ρ ＝ Σx·M ÷ Σx·Vm；折射率與介電常數以莫耳折射／莫耳極化
  （(n²−1)/(n²+2)·Vm、(ε−1)/(ε+2)·Vm）加成；Tg 用 Fox 式（重量分率 w ＝ x·M ÷ Σx·M）。
只依結構計算，不依名稱、不為任何化合物寫分支（D53）。
"""

from __future__ import annotations

import math
import os
from functools import lru_cache
from typing import Any, Mapping, Sequence

from rdkit import Chem

from . import descriptor_models as dm
from . import descriptors as ds
from .csv_reader import parse_csv
from .tables import read_data_file

CAL_P88 = "descriptor_calibration_p8_8.csv"
ERRORS_FILE = "descriptor_test_errors.csv"
SMALL_FILE = "small_molecule_benchmark.csv"
XTB_TIMEOUT_SECONDS = 180.0
NEW_STATUS = "predicted"
LIT_STATUS = "literature"
UNITS = {"density": "g/cm³", "refractive_index": "", "dielectric_constant": "", "tg": "K", "solubility_parameter": "MPa^0.5",
         "hsp_d": "MPa^0.5", "hsp_p": "MPa^0.5", "hsp_h": "MPa^0.5"}
NAMES = {"density": "密度", "refractive_index": "折射率", "dielectric_constant": "介電常數", "tg": "Tg", "solubility_parameter": "溶解度參數",
         "hsp_d": "δD", "hsp_p": "δP", "hsp_h": "δH", "hsp_ra": "Ra"}

_xtb_path: str | None = None


# ---------------------------------------------------------------- xtb 設定


def set_xtb_path(path: str | None) -> dict[str, Any]:
    """設定頁指定的 xtb 執行檔（空白＝不用 xtb）。路徑不存在時不使用，回傳原因（不拋例外）。"""
    global _xtb_path
    p = (path or "").strip().strip('"')
    if p == "":
        _xtb_path = None
        os.environ.pop("MOLEFORM_XTB", None)
        return {"enabled": False, "path": None, "message": "未設定 xtb：使用 RDKit 估算"}
    if not os.path.isfile(p):
        _xtb_path = None
        os.environ.pop("MOLEFORM_XTB", None)
        return {"enabled": False, "path": p, "message": "找不到這個檔案：使用 RDKit 估算"}
    # 任務 P8-9：實際執行一次 `xtb --version`；得不到 xtb 的版本就不使用（不是 xtb 或無法執行）
    version = ds.xtb_version(p)
    if version is None:
        _xtb_path = None
        os.environ.pop("MOLEFORM_XTB", None)
        return {"enabled": False, "path": p, "message": "找得到檔案，但執行「--version」沒有得到 xtb 的版本（不是 xtb 或無法執行）：使用 RDKit 估算"}
    _xtb_path = p
    os.environ["MOLEFORM_XTB"] = p
    return {"enabled": True, "path": p, "version": version, "message": f"可用（版本 {version}）"}


def xtb_enabled() -> bool:
    env = os.environ.get("MOLEFORM_XTB")
    return bool(env) and os.path.isfile(env)


# ---------------------------------------------------------------- 資料表


@lru_cache(maxsize=1)
def calibration() -> dict[str, dict[str, dict[str, float]]]:
    """P8-7 係數＋P8-8 係數（同一列以 P8-8 為準）。"""
    out = dm.load_calibration()
    recs = parse_csv(read_data_file(CAL_P88))
    if not recs or recs[0] != dm.CALIBRATION_COLUMNS:
        raise ValueError(f"{CAL_P88} 標題列與定義不一致")
    for r in recs[1:]:
        out.setdefault(r[1], {}).setdefault(r[0], {})[r[2]] = float(r[3])
    return out


@lru_cache(maxsize=1)
def test_errors() -> dict[tuple[str, str, str], dict[str, str]]:
    recs = parse_csv(read_data_file(ERRORS_FILE))
    head = recs[0]
    rows = [dict(zip(head, r)) for r in recs[1:] if len(r) == len(head)]
    return {(r["對象"], r["物性"], r["變體"]): r for r in rows}


def _canon(smiles: str) -> str | None:
    m = Chem.MolFromSmiles(smiles)
    return None if m is None else Chem.MolToSmiles(m)


@lru_cache(maxsize=1)
def _small_literature() -> dict[str, dict[str, tuple[float, str]]]:
    """標準化 SMILES → {物性: (值, 出處)}（small_molecule_benchmark.csv 的採用列）。"""
    recs = parse_csv(read_data_file(SMALL_FILE))
    head = recs[0]
    out: dict[str, dict[str, tuple[float, str]]] = {}
    for r in recs[1:]:
        row = dict(zip(head, r))
        if row.get("採用") != "是" or not row.get("SMILES"):
            continue
        key = _canon(row["SMILES"])
        if key is None:
            continue
        t = f"，{row['溫度（°C）']} °C" if row.get("溫度（°C）") else ""
        out.setdefault(key, {}).setdefault(row["物性"], (float(row["採用值"]), f"{row['出處']}{t}"))
    return out


def small_literature(smiles: str, prop: str) -> tuple[float, str] | None:
    """小分子的文獻值：溶劑資料表 ＞ 單體文獻表（只有密度，任務 P8-41）＞ small_molecule_benchmark.csv。prop：density、refractive_index、dielectric_constant、
    solubility_parameter、hsp_d、hsp_p、hsp_h。"""
    from . import solvents as sv

    sid = sv.solvent_id_for_smiles(smiles)
    if sid is not None:
        s = sv.get_solvent(sid)
        key = {"density": "density", "hsp_d": "hsp_d", "hsp_p": "hsp_p", "hsp_h": "hsp_h"}.get(prop)
        if s is not None and key is not None:
            v = s.pick(key)
            if v is not None:
                t = f"，{v.temperature_c} °C" if v.temperature_c not in (None, "") else ""
                return float(v.value), f"溶劑資料表（{sid}）：{v.source}{t}"
        if s is not None and prop == "solubility_parameter":
            parts = [s.pick(k) for k in ("hsp_d", "hsp_p", "hsp_h")]
            if all(p is not None for p in parts):
                return math.sqrt(sum(float(p.value) ** 2 for p in parts)), f"溶劑資料表（{sid}）：Hansen 三分量合成 √(δD²＋δP²＋δH²)"
    if prop == "density":  # 任務 P8-41：單體文獻表排在溶劑資料表之後、小分子實測表之前
        from . import monomer_literature as ml

        m = ml.lookup(smiles, "density")
        if m is not None:
            return m.value, m.label
    key = _canon(smiles)
    hit = _small_literature().get(key or "", {}).get(prop)
    return hit


def _inchikey(smiles: str) -> str | None:
    """InChIKey（含立體層）；小分子比對用，不用名稱（任務 P8-13）。算不出回傳 None。"""
    m = Chem.MolFromSmiles(smiles) if isinstance(smiles, str) and smiles.strip() != "" else None
    if m is None or len(Chem.GetMolFrags(m)) > 1:
        return None
    try:
        key = Chem.MolToInchiKey(m)
    except Exception:  # noqa: BLE001 - InChI 產生器失敗時不比對
        return None
    return key or None


@lru_cache(maxsize=1)
def _small_dielectric_rows() -> dict[str, list[dict[str, Any]]]:
    """InChIKey → small_molecule_benchmark.csv 的介電常數採用列（approved 與 pending 都收）。"""
    recs = parse_csv(read_data_file(SMALL_FILE))
    head = recs[0]
    out: dict[str, list[dict[str, Any]]] = {}
    for r in recs[1:]:
        row = dict(zip(head, r))
        if row.get("物性") != "dielectric_constant" or row.get("採用") != "是" or not row.get("SMILES"):
            continue
        key = _inchikey(row["SMILES"])
        if key is None:
            continue
        t = row.get("溫度（°C）") or ""
        out.setdefault(key, []).append({"id": row["id"], "value": float(row["採用值"]), "temperatureC": float(t) if t != "" else None, "source": row["出處"],
                                        "reviewStatus": row.get("review_status", "")})  # fmt: skip
    return out


def small_dielectric_literature(smiles: str, target_c: float = 25.0) -> dict[str, Any] | None:
    """小分子介電常數的實測值（任務 P8-13，D77 補註）：溶劑資料表 ＞ 小分子實測表（approved 與 pending 都可用）；
    用 InChIKey 比對，不用名稱；同一分子有多個溫度時取最接近 target_c（25 °C）的一列（沒有溫度的列視為距離 0）。
    回傳 {value, temperatureC, source, reviewStatus, origin} 或 None。"""
    from . import solvents as sv

    sid = sv.solvent_id_for_smiles(smiles)
    if sid is not None:
        s = sv.get_solvent(sid)
        v = s.pick("dielectric_constant", target_c) if s is not None else None
        if v is not None:
            return {"value": float(v.value), "temperatureC": v.temperature_c, "source": f"溶劑資料表（{sid}）：{v.source}", "reviewStatus": getattr(v, "review_status", ""),
                    "origin": "solvents"}  # fmt: skip
    key = _inchikey(smiles)
    rows = _small_dielectric_rows().get(key or "", [])
    best = None
    best_d = None
    for r in rows:
        d = 0.0 if r["temperatureC"] is None else abs(r["temperatureC"] - target_c)
        if best is None or d < best_d or (d == best_d and (r["temperatureC"] or 0) < (best["temperatureC"] or 0)):
            best, best_d = r, d
    if best is None:
        return None
    return {**best, "origin": "small_molecule_benchmark"}


def small_dielectric_literature_quantity(lit: dict[str, Any]) -> dict[str, Any]:
    """文獻值 → 結果列。文獻值不附 ±；說明欄寫「文獻值」、溫度、出處，pending 的標「待審」。"""
    t = f"{lit['temperatureC']:g} °C" if lit.get("temperatureC") is not None else "未標溫度"
    pending = "（待審）" if lit.get("reviewStatus") == "pending" else ""
    return {"value": lit["value"], "unit": "", "source": f"文獻值：{lit['source']}", "status": LIT_STATUS, "method": "literature",
            "note": f"文獻值{pending}：{t}；{lit['source']}"}  # fmt: skip


def bouteloup_inputs(smiles: str) -> dict[str, Any]:
    """Bouteloup 方法要的 Vm、nD（任務 P8-13 第 9 點）：MoleForm 已有的值，文獻值優先於估算值。
    密度：溶劑資料表／小分子實測表 ＞ 新方法（小分子係數）；折射率同；Vm ＝ M ÷ 密度。"""
    pu = predict_unit(smiles)
    rho_lit = small_literature(smiles, "density")
    n_lit = small_literature(smiles, "refractive_index")
    rho = rho_lit[0] if rho_lit is not None else pu["values"]["density"]
    n_d = n_lit[0] if n_lit is not None else pu["values"]["refractive_index"]
    return {
        "vm": pu["M"] / rho, "nD": n_d, "density": rho, "M": pu["M"],
        "vmSource": "文獻值密度" if rho_lit is not None else "估算值密度（新方法，小分子係數）",
        "nDSource": "文獻值" if n_lit is not None else "估算值（新方法，小分子係數）",
        "vmLiterature": rho_lit is not None, "nDLiterature": n_lit is not None,
    }  # fmt: skip


# ---------------------------------------------------------------- 新方法


def descriptors_for(smiles: str) -> dict[str, Any]:
    """任務 P8-9（D77）：引擎一律用 RDKit 3D 描述值；xtb 程式碼與係數保留，介面不呼叫（已存的 xtb 路徑設定忽略）。"""
    return ds.compute_descriptors(smiles, use_xtb=False, use_cache=True)


def _method_label(variant: str, small: bool) -> str:
    base = "RDKit 3D 描述值＋文獻資料校準"
    if small:
        base += "（小分子係數）"
    return base


def uncertainty(target: str, prop: str, variant: str) -> dict[str, Any] | None:
    """結果頁的「±預估誤差」：檢驗組的平均絕對誤差（descriptor_test_errors.csv）。沒有檢驗值時回傳 None。"""
    e = test_errors().get((target, prop, variant))
    if e is None or not e["平均絕對誤差"]:
        return None
    who = {"small": "已知小分子", "polymer": "已知聚合物", "book": "已知聚合物"}.get(target, "已知結構")
    return {"value": float(e["平均絕對誤差"]), "unit": e["單位"], "n": int(e["檢驗筆數"]), "basis": f"依 {e['檢驗筆數']} 個{who}檢驗", "source": e["出處"]}


DIELECTRIC_SEGMENTS = (("<4", None, 4.0), ("4-10", 4.0, 10.0), (">=10", 10.0, None))


def small_dielectric_uncertainty(value: float, variant: str) -> dict[str, Any] | None:
    """任務 P8-11（第 7 點）：小分子介電常數估算值的 ±，依「估算值落在哪一段」（< 4、4–10、≥ 10）取該段的檢驗組平均絕對誤差；
    沒有分段列（例如 xtb 變體）時退回整體的平均絕對誤差。"""
    seg = "<4" if value < 4 else ("4-10" if value < 10 else ">=10")
    u = uncertainty("small", "dielectric_constant", f"{variant}@{seg}")
    if u is None:
        return uncertainty("small", "dielectric_constant", variant)
    return {**u, "basis": f"{u['basis']}（估算值 {seg} 段）", "segment": seg}


def uncertainty_text(u: dict[str, Any] | None) -> str:
    if not u:
        return ""
    unit = f" {u['unit']}" if u["unit"] else ""
    return f"預估誤差 ±{u['value']:g}{unit}（{u['basis']}）"


def delta_d_from_n(smiles: str) -> dict[str, Any]:
    """δD 由新方法折射率換算：δD² ＝ c0 ＋ c1·(n²−1)/(n²+2)（任務 P8-8 的係數；使用者 2026-12-11 決定：只在 SP2008 只缺 δD 時使用）。
    n 用不含 xtb 的描述值（小分子用小分子係數，聚合物用聚合物係數）。"""
    desc = descriptors_for(smiles)
    small = desc["kind"] != "repeat-unit"
    cal = calibration()
    f_rd = dm.base_features(desc, "rdkit")
    n = dm.predict("refractive_index", f_rd, cal["small-rdkit"] if small else cal["rdkit"])
    c = cal["rdkit"]["hsp_components"]
    r = (n * n - 1) / (n * n + 2)
    return {"value": math.sqrt(max(c["dD_c0"] + c["dD_c1"] * r, 0.0)), "n": n, "small": small,
            "uncertainty": uncertainty("small" if small else "polymer", "hsp_d_from_n", "rdkit")}


SMALL_LIQUID_LABEL = {"density": "原子與環的體積加成（小分子實測密度擬合）", "refractive_index": "Crippen 莫耳折射＋估算密度（Lorentz–Lorenz）"}


def predict_unit(smiles: str) -> dict[str, Any]:
    """一個成分（小分子或一種重複單元）的新方法預測值（每單元）。任務 P8-9：小分子的密度、折射率、介電常數一律用小分子係數。"""
    desc = descriptors_for(smiles)
    variant = "xtb" if desc["methods"]["polarizability"] == "xtb" else "rdkit"
    small = desc["kind"] != "repeat-unit"
    cal = calibration()
    f = dm.base_features(desc, variant)
    target = "small" if small else "polymer"
    cv = {p: (cal[f"small-{variant}"] if small else cal[variant])[p] for p in ("density", "refractive_index", "dielectric_constant")}
    if not small:
        cv["tg"] = cal[variant]["tg"]
    props = ("density", "refractive_index", "dielectric_constant") + (() if small else ("tg",))
    vals = {p: dm.predict(p, f, cv) for p in props}
    labels = {p: _method_label(variant, small) for p in props}
    unc = {p: uncertainty(target, p, variant) for p in props}
    if small:
        from . import small_liquid as sl  # 任務 P8-53

        liquid = sl.predict(smiles)
        if liquid is not None:
            for p in ("density", "refractive_index"):
                vals[p] = liquid[p]
                labels[p] = SMALL_LIQUID_LABEL[p]
                unc[p] = uncertainty("small", p, "small_liquid")
        unc["dielectric_constant"] = small_dielectric_uncertainty(vals["dielectric_constant"], variant)
    return {
        "smiles": smiles, "small": small, "variant": variant, "M": f["M"], "vm": f["M"] / vals["density"], "values": vals,
        "labels": labels, "uncertainty": unc, "errors": {p: uncertainty_text(u) for p, u in unc.items()}, "xtb": desc["xtb"],
        "notes": list(desc.get("notes", [])),
    }  # fmt: skip


def _r(x: float) -> float:
    return (x * x - 1.0) / (x * x + 2.0)


def _from_r(r: float) -> float:
    r = min(max(r, 0.0), 0.95)
    return math.sqrt((1.0 + 2.0 * r) / (1.0 - r))


def combine(parts: Sequence[tuple[dict[str, Any], float]]) -> dict[str, Any]:
    """共聚物：各單元預測值依莫耳分率加權（見模組說明）。parts：[(predict_unit 結果, 莫耳分率)]。"""
    m = sum(x * u["M"] for u, x in parts)
    vm = sum(x * u["vm"] for u, x in parts)
    vals: dict[str, float] = {"density": m / vm}
    vals["refractive_index"] = _from_r(sum(x * _r(u["values"]["refractive_index"]) * u["vm"] for u, x in parts) / vm)
    eps_r = sum(x * ((u["values"]["dielectric_constant"] - 1) / (u["values"]["dielectric_constant"] + 2)) * u["vm"] for u, x in parts) / vm
    eps_r = min(max(eps_r, 0.0), 0.95)
    vals["dielectric_constant"] = (1 + 2 * eps_r) / (1 - eps_r)
    if all("tg" in u["values"] for u, _x in parts):
        vals["tg"] = 1.0 / sum((x * u["M"] / m) / u["values"]["tg"] for u, x in parts)
    first = parts[0][0]
    return {**first, "M": m, "vm": vm, "values": vals, "copolymer": True,
            "units": [{"smiles": u["smiles"], "molFraction": x, "variant": u["variant"]} for u, x in parts]}


COPOLYMER_NOTE = "共聚物：各單元分別以新方法計算，再依莫耳分率加權（密度 Σx·M ÷ Σx·Vm；折射率、介電常數以莫耳折射／莫耳極化加成；Tg 用 Fox 式）"


def unit_parts(spec: Mapping[str, Any]) -> list[tuple[str, float]] | None:
    """{smiles?, units?, fractionBasis?} → [(單元 SMILES, 莫耳分率)]；不是共聚物時回傳 None。"""
    units = spec.get("units")
    if not (isinstance(units, Sequence) and not isinstance(units, (str, bytes)) and len(units) > 1):
        return None
    from .copolymer import analyze_polymer_units

    a = analyze_polymer_units(units[0]["smiles"], {"units": list(units), "fractionBasis": spec.get("fractionBasis") or "mol"})
    if not a["ok"]:
        raise ValueError(f"共聚物組成有問題：{a['problem']['message']}")
    return [(u["smiles"], u["molFraction"]) for u in a["units"]]


def predict_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    """成分（smiles 或共聚物 units）的新方法預測值。"""
    parts = unit_parts(spec)
    if parts is None:
        smiles = spec.get("smiles")
        if not isinstance(smiles, str) or smiles.strip() == "":
            units = spec.get("units")
            smiles = units[0]["smiles"] if isinstance(units, Sequence) and len(units) == 1 else None
        if not isinstance(smiles, str):
            raise ValueError("沒有結構")
        return predict_unit(smiles)
    return combine([(predict_unit(s), x) for s, x in parts])


def new_quantity(pred: Mapping[str, Any], prop: str) -> dict[str, Any]:
    """新方法的一個物性 → {value, unit, source, status, method, note, uncertainty}。"""
    value = pred["values"][prop]
    notes = [pred["errors"].get(prop, "")]
    if pred.get("copolymer"):
        notes.append(COPOLYMER_NOTE)
    if prop == "tg":
        notes.append("參考趨勢；新方法未做分子量修正")
    return {"value": value, "unit": UNITS[prop], "source": pred["labels"][prop], "status": NEW_STATUS, "method": "newMethod",
            "note": "；".join(n for n in notes if n), "uncertainty": pred.get("uncertainty", {}).get(prop)}


def literature_quantity(value: float, source: str, prop: str) -> dict[str, Any]:
    return {"value": value, "unit": UNITS[prop], "source": f"文獻值：{source}", "status": LIT_STATUS, "method": "literature", "note": ""}
