"""任務 P8-19 第 9 點：用引擎算出的描述值擬合的係數，一律可用「現在的描述值」照原腳本的同一做法重新擬合，和存下的係數比對。

P8-18 發現：介電係數 g 用現在的描述值重新擬合得 3.227，和存下的 3.058 不同；原因是描述值快取以標準 SMILES 為鍵、計算卻依輸入的原子順序，
同一結構的另一種寫法先算過就會被讀到（P8-19 修：快取鍵加上原輸入的寫法，見 descriptors._cache_path）。P8-10 的 γd、γp、K、G、Tm
就是在這個錯誤下擬合的，P8-19 已用正確描述值重新擬合（engine/scripts/p8_19_recalibrate_p8_10.py）。這個模組讓測試在描述值再變時抓到。

涵蓋的係數（每組的資料、分組與擬合順序照原腳本，只重算 RDKit 變體；xtb 變體介面不用〔D77 (6)〕，且需要 xtb，不在這裡檢查）：
- descriptor_calibration.csv 的 rdkit 列（任務 P8-7，engine/scripts/p8_7_benchmark.py）：密度 → 折射率 → 介電 → Tg、δ。
- descriptor_calibration_p8_8.csv（任務 P8-8，engine/scripts/p8_8_calibration.py）：small-rdkit（密度、折射率、介電、δ；介電只用
  校準當時就有的列 id ≤ SM542，P8-12 起新增的實測值不在校準資料內，見 engine/scripts/p8_12_dielectric_bins.py）、
  聚合物介電 g（rdkit）、HSP 三分量的 δD 係數（hsp_components）。
- descriptor_calibration_p8_10.csv 的 p8_10 列（任務 P8-10，engine/scripts/p8_10_calibration.py）：γd、γp、K、G、KΘ、Tm、Td。
- 同檔的 td_bde（任務 P8-15，engine/scripts/p8_15_td_bde_check.py）：斷鍵能用存下的 xtb 結果（docs/verification/p8-15-td-bde.json），其餘描述值重算。
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
from typing import Any, Callable

import numpy as np
from rdkit import Chem

from . import descriptor_models as dm
from . import descriptor_models_p8_10 as nm
from . import descriptors as ds
from .csv_reader import parse_csv
from .tables import read_data_file

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOLERANCE = 0.01  # 相差超過 1 % 就失敗（任務 P8-19 第 9 點）
FAIL_HINT = "用現在的描述值重新擬合，和存下的係數相差超過 1 %：描述值變了。請先查描述值為什麼變（例如快取、原子順序、RDKit 版本），確定是預期內的改動才重新校準。"


def _table(name: str) -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(name))
    return [dict(zip(recs[0], r)) for r in recs[1:] if len(r) == len(recs[0])]


def stored(file: str) -> dict[tuple[str, str], dict[str, float]]:
    """係數表 → {(物性, 變體): {項目: 係數}}。"""
    out: dict[tuple[str, str], dict[str, float]] = {}
    for r in _table(file):
        out.setdefault((r["物性"], r["變體"]), {})[r["項目"]] = float(r["係數"])
    return out


_desc: dict[str, dict[str, Any]] = {}


def _d(smiles: str) -> dict[str, Any]:
    """與介面同一條路徑：RDKit 3D，不用 xtb（property_methods.descriptors_for）。"""
    if smiles not in _desc:
        _desc[smiles] = ds.compute_descriptors(smiles, use_xtb=False, use_cache=True)
    return _desc[smiles]


def _rdkit_features(smiles: str) -> dict[str, float] | None:
    try:
        return dm.base_features(_d(smiles), "rdkit")
    except Exception:  # noqa: BLE001 — 描述值算不出的列，原腳本也排除
        return None


def _chain_fit(props: tuple[str, ...], split: dict[str, tuple[list, list]]) -> dict[str, dict[str, float]]:
    coefs: dict[str, dict[str, float]] = {}
    for p in props:
        calib = [r for r in split[p][0] if _rdkit_features(r["重複單元 SMILES"]) is not None]
        c, _ = dm.fit(p, [_rdkit_features(r["重複單元 SMILES"]) for r in calib], [float(r["採用值"]) for r in calib], coefs)
        coefs[p] = c
    return coefs


# ---------------------------------------------------------------- 各組


def refit_p8_7() -> dict[tuple[str, str], dict[str, float]]:
    rows = dm.load_benchmark()
    split = {p: dm.split_rows(dm.accepted(rows, p)) for p in dm.PROPERTIES}
    coefs = _chain_fit(tuple(dm.PROPERTIES), split)
    return {(p, "rdkit"): c for p, c in coefs.items()}


SMALL_PROPS = ("density", "refractive_index", "dielectric_constant", "solubility_parameter")
SMALL_ORIGINAL_MAX_ID = 542  # P8-8 校準時 small_molecule_benchmark.csv 最後一個 id（同 p8_12_dielectric_bins.ORIGINAL_MAX_ID）


def _at_calibration(r: dict[str, str]) -> bool:
    return int(r["id"].removeprefix("SM")) <= SMALL_ORIGINAL_MAX_ID


def _canon(s: str) -> str:
    return Chem.MolToSmiles(Chem.MolFromSmiles(s))


def refit_p8_8() -> dict[tuple[str, str], dict[str, float]]:
    out: dict[tuple[str, str], dict[str, float]] = {}
    small = [{**r, "重複單元 SMILES": r["SMILES"]} for r in _table("small_molecule_benchmark.csv") if r["採用"] == "是" and _at_calibration(r)]
    split = {p: dm.split_rows([r for r in small if r["物性"] == p]) for p in SMALL_PROPS}
    sm = _chain_fit(SMALL_PROPS, split)
    for p, c in sm.items():
        out[(p, "small-rdkit")] = c
    # 聚合物介電 g：書（benchmark_polymers）＋ 文獻表（與書同結構的不收），基準係數 descriptor_calibration.csv
    lit = [r for r in _table("polymer_dielectric_literature.csv") if r["採用"] == "是"]
    vk = dm.accepted(dm.load_benchmark(), "dielectric_constant")
    keys = {_canon(r["重複單元 SMILES"]) for r in vk}
    calib, _ = dm.split_rows(vk + [r for r in lit if _canon(r["重複單元 SMILES"]) not in keys])
    calib = [r for r in calib if _rdkit_features(r["重複單元 SMILES"]) is not None]
    base = dm.load_calibration()["rdkit"]
    g, _ = dm.fit("dielectric_constant", [_rdkit_features(r["重複單元 SMILES"]) for r in calib], [float(r["採用值"]) for r in calib], base)
    out[("dielectric_constant", "rdkit")] = g
    # HSP 三分量的 δD：Hansen 小分子，δD² ＝ c0 ＋ c1·(n²−1)/(n²+2)，n 用上面的 small-rdkit 係數
    by_smiles: dict[str, dict[str, Any]] = {}
    for r in small:
        if r["物性"] in ("hsp_d", "hsp_p", "hsp_h"):
            by_smiles.setdefault(r["重複單元 SMILES"], {"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"]})[r["物性"]] = float(r["採用值"])
    hrows = [r for r in by_smiles.values() if all(k in r for k in ("hsp_d", "hsp_p", "hsp_h")) and _rdkit_features(r["重複單元 SMILES"]) is not None]
    hcal, _ = dm.split_rows(hrows)

    def rr(smi: str) -> float:
        n = dm.predict("refractive_index", _rdkit_features(smi), sm)
        return (n * n - 1) / (n * n + 2)

    X = np.array([[1.0, rr(r["重複單元 SMILES"])] for r in hcal])
    T = np.array([r["hsp_d"] ** 2 for r in hcal])
    (c0, c1), *_ = np.linalg.lstsq(X, T, rcond=None)
    out[("hsp_components", "rdkit")] = {"dD_c0": float(c0), "dD_c1": float(c1)}
    return out


def _p8_10_sets() -> dict[str, list[dict[str, Any]]]:
    with open(os.path.join(ROOT, "src", "data", "polymer_measured_p8_10.csv"), encoding="utf-8") as f:
        measured = [r for r in csv.DictReader(f) if r["採用"] == "是"]
    with open(os.path.join(ROOT, "src", "data", "surface_energy.csv"), encoding="utf-8-sig") as f:
        t87 = [r for r in csv.DictReader(f) if r["table"] == "8.7" and r["kind"] == "polymer" and r["smiles_or_polymer"] and r["gamma_d"] and r["gamma_p"]]
    sets: dict[str, list[dict[str, Any]]] = {}
    for r in t87:
        for prop in ("gamma_d", "gamma_p"):
            sets.setdefault(prop, []).append({"名稱": r["name_en"], "重複單元 SMILES": r["smiles_or_polymer"], "y": float(r[prop]), "id": r["id"]})
    for prop in ("bulk_modulus", "shear_modulus", "ktheta", "tm", "td"):
        sets[prop] = [{"名稱": r["名稱"], "重複單元 SMILES": r["重複單元 SMILES"], "y": float(r["採用值"]), "id": r["id"]} for r in measured if r["物性"] == prop]
    return sets


def _nm_features(smiles: str) -> dict[str, float]:
    return nm.features(_d(smiles), smiles)


def refit_p8_10() -> dict[tuple[str, str], dict[str, float]]:
    out: dict[tuple[str, str], dict[str, float]] = {}
    for prop, rows in _p8_10_sets().items():
        if len(rows) < 12:  # p8_10_calibration.MIN_ROWS
            continue
        calib, _ = dm.split_rows(rows)
        out[(prop, nm.VARIANT)] = nm.fit(prop, [_nm_features(r["重複單元 SMILES"]) for r in calib], [r["y"] for r in calib])
    return out


def refit_td_bde() -> dict[tuple[str, str], dict[str, float]]:
    with open(os.path.join(ROOT, "docs", "verification", "p8-15-td-bde.json"), encoding="utf-8") as f:
        bde = json.load(f)["rows"]
    rows = _p8_10_sets()["td"]
    calib, _ = dm.split_rows(rows)
    feats = [{**_nm_features(r["重複單元 SMILES"]), "bde": bde[r["id"]]["bdeMin"]} for r in calib]
    return {(nm.TD_BDE, "p8_15"): nm.fit(nm.TD_BDE, feats, [r["y"] for r in calib])}


GROUPS: dict[str, tuple[str, Callable[[], dict[tuple[str, str], dict[str, float]]], Callable[[tuple[str, str]], bool]]] = {
    "p8_7": ("descriptor_calibration.csv", refit_p8_7, lambda k: k[1] == "rdkit"),
    "p8_8": ("descriptor_calibration_p8_8.csv", refit_p8_8, lambda k: k[1] in ("small-rdkit", "rdkit")),
    "p8_10": ("descriptor_calibration_p8_10.csv", refit_p8_10, lambda k: k[1] == "p8_10"),
    "td_bde": ("descriptor_calibration_p8_10.csv", refit_td_bde, lambda k: k[1] == "p8_15"),
}


def compare(group: str) -> list[str]:
    """回傳超過 1 % 的項目說明（空串列＝全部一致）。存下的每個係數都要有重算值。"""
    file, refit, wanted = GROUPS[group]
    have = {k: v for k, v in stored(file).items() if wanted(k)}
    new = refit()
    problems: list[str] = []
    for key, coefs in sorted(have.items()):
        if key not in new:
            problems.append(f"{file} {key}：沒有重算值")
            continue
        for name, old in coefs.items():
            val = new[key].get(name)
            if val is None or not math.isfinite(val):
                problems.append(f"{file} {key} {name}：重算不出")
                continue
            rel = abs(val - old) / max(abs(old), 1e-12)
            if rel > TOLERANCE:
                problems.append(f"{file} {key} {name}：存下 {old:.6g}，重算 {val:.6g}（差 {rel * 100:.2f} %）")
    return problems


def report_text(problems: list[str]) -> str:
    return FAIL_HINT + "\n" + "\n".join(problems)


if __name__ == "__main__":
    import sys

    buf = io.StringIO()
    for g in GROUPS:
        p = compare(g)
        print(g, "OK" if not p else "\n".join(p), file=buf)
    sys.stdout.write(buf.getvalue())
