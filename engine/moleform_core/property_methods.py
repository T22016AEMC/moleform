"""物性採用哪個方法（任務 P8-8；DECISIONS D07、D08、D74 補註、D76）。

新方法：本機計算描述值（`descriptors.py`；RDKit 3D，xtb 選配）加文獻實測值校準（`descriptor_models.py`，係數表
descriptor_calibration.csv，P8-8 的 descriptor_calibration_p8_8.csv 覆蓋同一列並加上小分子與 HSP 三分量）。

- xtb 只在使用者設定了路徑（設定頁 → /settings/xtb，或環境變數 MOLEFORM_XTB）時使用；沒有時用 RDKit 估算，不顯示錯誤。
- 溶解度參數（含三分量）一律用不含 xtb 的描述值（D74 補註）。
- 小分子：有文獻值（溶劑資料表 solvents.csv ＞ small_molecule_benchmark.csv）時用文獻值；沒有才用新方法。
  某物性的小分子檢驗達標（descriptor_test_errors.csv「小分子校準」＝是）時用小分子係數並標「小分子校準」，
  否則用聚合物係數並標「未經小分子校準」。
- 共聚物：每個單元各算，再依莫耳分率加權（MODELS.md）：ρ ＝ Σx·M ÷ Σx·Vm；折射率與介電常數以莫耳折射／莫耳極化
  （(n²−1)/(n²+2)·Vm、(ε−1)/(ε+2)·Vm）加成；δ 與三分量以內聚能（δ²·Vm）加成；Tg 用 Fox 式（重量分率 w ＝ x·M ÷ Σx·M）。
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
SMALL_OK = "小分子校準"
SMALL_NOT = "未經小分子校準"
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
    _xtb_path = p
    os.environ["MOLEFORM_XTB"] = p
    return {"enabled": True, "path": p, "version": ds.xtb_version(p), "message": "已設定 xtb"}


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


def error_text(target: str, prop: str, variant: str) -> str:
    e = test_errors().get((target, prop, variant))
    if e is None:
        return ""
    unit = f" {e['單位']}" if e["單位"] else ""
    who = "小分子" if target == "small" else "聚合物" if target == "polymer" else ""
    return f"新方法的{who}檢驗誤差：平均 {e['平均絕對誤差']}{unit}、最大 {e['最大誤差']}{unit}（{e['檢驗筆數']} 筆）"


def small_calibrated(prop: str, variant: str) -> bool:
    e = test_errors().get(("small", prop, variant))
    return e is not None and e["小分子校準"] == "是"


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
    """小分子的文獻值：溶劑資料表 ＞ small_molecule_benchmark.csv。prop：density、refractive_index、dielectric_constant、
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
    key = _canon(smiles)
    hit = _small_literature().get(key or "", {}).get(prop)
    return hit


# ---------------------------------------------------------------- 新方法


def descriptors_for(smiles: str) -> dict[str, Any]:
    use = xtb_enabled()
    return ds.compute_descriptors(smiles, use_xtb=use, use_cache=True, timeout_seconds=XTB_TIMEOUT_SECONDS if use else None)


def _method_label(variant: str, small: bool, calibrated: bool | None) -> str:
    base = "新方法：本機計算描述值（RDKit 3D" + ("＋xtb" if variant == "xtb" else "") + "）＋文獻實測值校準"
    if small:
        base += f"；{SMALL_OK if calibrated else SMALL_NOT}"
    return base


def _hsp_parts(f_rd: dict[str, float], n: float, rho: float, delta: float) -> dict[str, Any]:
    c = calibration()["rdkit"]["hsp_components"]
    vm = f_rd["M"] / rho
    r = (n * n - 1) / (n * n + 2)
    dd = math.sqrt(max(c["dD_c0"] + c["dD_c1"] * r, 0.0))
    dp = c["dP_s"] * 37.4 * math.sqrt(max(f_rd["mu2"], 0.0)) / math.sqrt(vm)
    dh2 = delta * delta - dd * dd - dp * dp
    return {"deltaD": dd, "deltaP": dp, "deltaH": math.sqrt(max(dh2, 0.0)), "hClipped": dh2 < 0}


def predict_unit(smiles: str) -> dict[str, Any]:
    """一個成分（小分子或一種重複單元）的新方法預測值（每單元）。"""
    desc = descriptors_for(smiles)
    variant = "xtb" if desc["methods"]["polarizability"] == "xtb" else "rdkit"
    small = desc["kind"] != "repeat-unit"
    cal = calibration()
    f = dm.base_features(desc, variant)
    f_rd = dm.base_features(desc, "rdkit")
    labels: dict[str, str] = {}
    errors: dict[str, str] = {}
    if small:
        def coefs_for(v: str) -> dict[str, dict[str, float]]:
            return {p: cal[f"small-{v}"][p] if small_calibrated(p, v) else cal[v][p] for p in ("density", "refractive_index", "dielectric_constant", "solubility_parameter")}
        cv, crd = coefs_for(variant), coefs_for("rdkit")
        for p in ("density", "refractive_index", "dielectric_constant"):
            labels[p] = _method_label(variant, True, small_calibrated(p, variant))
            errors[p] = error_text("small", p, variant)
        labels["solubility_parameter"] = _method_label("rdkit", True, small_calibrated("solubility_parameter", "rdkit"))
        errors["solubility_parameter"] = error_text("small", "solubility_parameter", "rdkit")
    else:
        cv, crd = cal[variant], cal["rdkit"]
        for p in ("density", "refractive_index", "dielectric_constant", "tg"):
            labels[p] = _method_label(variant, False, None)
            errors[p] = error_text("polymer", p, variant)
        labels["solubility_parameter"] = _method_label("rdkit", False, None)
        errors["solubility_parameter"] = error_text("polymer", "solubility_parameter", "rdkit")
    vals = {p: dm.predict(p, f, cv) for p in ("density", "refractive_index", "dielectric_constant")}
    vals["solubility_parameter"] = dm.predict("solubility_parameter", f_rd, crd)
    if not small:
        vals["tg"] = dm.predict("tg", f, cv)
    n_rd = dm.predict("refractive_index", f_rd, crd)
    rho_rd = dm.predict("density", f_rd, crd)
    parts = _hsp_parts(f_rd, n_rd, rho_rd, vals["solubility_parameter"])
    hsp_label = _method_label("rdkit", small, small_calibrated("solubility_parameter", "rdkit") if small else None) + "；三分量：δD 由折射率、δP ＝ s·37.4·μ/V^½（Hansen 2007 式 1.13）、δH ＝ √(δ² − δD² − δP²)"
    for k in ("hsp_d", "hsp_p", "hsp_h"):
        labels[k] = hsp_label
        errors[k] = error_text("any", k, "rdkit")
    return {
        "smiles": smiles, "small": small, "variant": variant, "M": f["M"], "vm": f["M"] / vals["density"], "values": vals,
        "hsp": parts, "rhoRdkit": rho_rd, "labels": labels, "errors": errors, "xtb": desc["xtb"], "notes": list(desc.get("notes", [])),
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
    vals["solubility_parameter"] = math.sqrt(sum(x * u["values"]["solubility_parameter"] ** 2 * u["vm"] for u, x in parts) / vm)
    hsp = {k: math.sqrt(sum(x * u["hsp"][k] ** 2 * u["vm"] for u, x in parts) / vm) for k in ("deltaD", "deltaP", "deltaH")}
    hsp["hClipped"] = any(u["hsp"]["hClipped"] for u, _x in parts)
    first = parts[0][0]
    return {**first, "M": m, "vm": vm, "values": vals, "hsp": hsp, "copolymer": True,
            "units": [{"smiles": u["smiles"], "molFraction": x, "variant": u["variant"]} for u, x in parts]}


COPOLYMER_NOTE = "共聚物：各單元分別以新方法計算，再依莫耳分率加權（密度 Σx·M ÷ Σx·Vm；折射率、介電常數以莫耳折射／莫耳極化加成；δ 以內聚能 δ²·Vm 加成；Tg 用 Fox 式）"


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
    """新方法的一個物性 → {value, unit, source, status, method, note}。"""
    if prop in ("hsp_d", "hsp_p", "hsp_h"):
        value = pred["hsp"][{"hsp_d": "deltaD", "hsp_p": "deltaP", "hsp_h": "deltaH"}[prop]]
    else:
        value = pred["values"][prop]
    notes = [pred["errors"].get(prop, "")]
    if pred.get("copolymer"):
        notes.append(COPOLYMER_NOTE)
    if prop == "hsp_h" and pred["hsp"].get("hClipped"):
        notes.append("δ² − δD² − δP² 為負，δH 取 0")
    if prop == "tg":
        notes.append("參考趨勢；新方法未做分子量修正")
    return {"value": value, "unit": UNITS[prop], "source": pred["labels"][prop], "status": NEW_STATUS, "method": "newMethod",
            "note": "；".join(n for n in notes if n)}


def literature_quantity(value: float, source: str, prop: str) -> dict[str, Any]:
    return {"value": value, "unit": UNITS[prop], "source": f"文獻值：{source}", "status": LIT_STATUS, "method": "literature", "note": ""}
