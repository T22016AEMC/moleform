"""由起始劑分解速率計算自由基反應的起始溫度（任務 P8-50 第一節）。

適用 9 條規則：丙烯酸酯、甲基丙烯酸酯、丙烯醯胺、苯乙烯、丙烯酸各自的 `+initiator.thermal`，以及四條硫醇–烯。
公式（單一個總速率常數 k(T)，單位 1/秒）：

    k(T) ＝ Ap·e^(−Ep/RT) × √( f × Ad·e^(−Ed/RT) × [I] ÷ (At·e^(−Et/RT)) )
         ＝ k₀·e^(−E/RT)；E ＝ Ep ＋ (Ed − Et)/2；k₀ ＝ Ap·√(f·Ad·[I]/At)

恆溫起始溫度（硬化 t 秒內反應 5 %）：T ＝ E ÷ { R·ln[ k₀·t ÷ ln(1/0.95) ] }（K）；反應達 95 % 的溫度沿用 `catalyst_check.time_to_95_c`。
± 固定 20 °C。數字來自 `src/data/radical_monomers.csv`、`src/data/initiator_kinetics.csv`（全部 pending，出處見檔案）。
未計入阻聚劑、氧氣與自動加速，實際起始溫度可能較高。

本模組只放資料表、起始劑分類與公式；成分的質量、莫耳數與規則對應由 `crosslink.py` 處理。
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Mapping

from rdkit import Chem

from . import catalyst_check as cc

MONOMERS_FILE = "radical_monomers.csv"
INITIATORS_FILE = "initiator_kinetics.csv"
MONOMER_COLUMNS = ["id", "ap_l_mol_s", "ep_kj_mol", "at_l_mol_s", "et_kj_mol", "f", "used_for", "source", "review_status", "notes"]
INITIATOR_COLUMNS = ["id", "name", "smarts", "ad_1_s", "ed_kj_mol", "representative", "source", "review_status", "notes"]

PM_C = 20.0  # 任務 P8-50：± 固定 20 °C
DEFAULT_CONC_MOL_KG = 0.06  # 缺質量或分子量（或用量為 0）時的 [I]
NOTE_DEFAULT_CONC = "起始劑用量未知，以 0.06 mol/kg 計"
BASIS_TYPE = "起始劑"
METHACRYLIC_ACID_SMARTS = "[CH2]=[C;H0]([CH3])C(=O)[OX2H1]"

# 規則 → 單體常數 id；None＝逐個成分判斷（acrylic.acid：甲基丙烯酸用 methacrylate，其餘 acrylate）
RULE_MONOMER: dict[str, str | None] = {
    "acrylate+initiator.thermal": "acrylate",
    "methacrylate+initiator.thermal": "methacrylate",
    "acrylamide+initiator.thermal": "acrylate",
    "styrene+initiator.thermal": "styrene",
    "acrylic.acid+initiator.thermal": None,
    "thiol+alkene.allyl": "acrylate",
    "thiol+vinyl.ether": "acrylate",
    "thiol+norbornene": "acrylate",
    "thiol+acrylate": "acrylate",
}
THIOL_RULES = frozenset(r for r in RULE_MONOMER if r.startswith("thiol+"))


@lru_cache(maxsize=1)
def load_monomers() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in cc._read_csv(MONOMERS_FILE, MONOMER_COLUMNS):
        nums = {c: cc._number(row, c, MONOMERS_FILE) for c in ("ap_l_mol_s", "ep_kj_mol", "at_l_mol_s", "et_kj_mol", "f")}
        if any(v is None for v in nums.values()):
            raise cc.CatalystTableError(f"{MONOMERS_FILE} 的 {row['id']}：數字欄不可留空")
        if row["id"] in out:
            raise cc.CatalystTableError(f"{MONOMERS_FILE} 的 id 重複：{row['id']}")
        out[row["id"]] = {**row, **nums}
    return out


@lru_cache(maxsize=1)
def load_initiators() -> tuple[dict[str, Any], ...]:
    """依表列順序（第一個命中的為準）。"""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in cc._read_csv(INITIATORS_FILE, INITIATOR_COLUMNS):
        pattern = Chem.MolFromSmarts(row["smarts"])
        if pattern is None:
            raise cc.CatalystTableError(f"{INITIATORS_FILE} 的 {row['id']}：SMARTS 無法解析（{row['smarts']}）")
        nums = {c: cc._number(row, c, INITIATORS_FILE) for c in ("ad_1_s", "ed_kj_mol")}
        if any(v is None for v in nums.values()):
            raise cc.CatalystTableError(f"{INITIATORS_FILE} 的 {row['id']}：數字欄不可留空")
        if row["id"] in seen:
            raise cc.CatalystTableError(f"{INITIATORS_FILE} 的 id 重複：{row['id']}")
        seen.add(row["id"])
        out.append({**row, **nums, "pattern": pattern})
    return tuple(out)


def classify_initiator(mol: Chem.Mol | None) -> dict[str, Any] | None:
    """起始劑的類別（表列順序第一個命中的）；都沒命中回 None。聚合物的連接點 * 不算。"""
    if mol is None:
        return None
    dummies = {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0}
    for row in load_initiators():
        for match in mol.GetSubstructMatches(row["pattern"]):
            if not any(i in dummies for i in match):
                return row
    return None


def is_methacrylic_acid(mol: Chem.Mol | None) -> bool:
    if mol is None:
        return False
    return mol.HasSubstructMatch(Chem.MolFromSmarts(METHACRYLIC_ACID_SMARTS))


def activation_energy_kj(monomer: Mapping[str, Any], initiator: Mapping[str, Any]) -> float:
    """E ＝ Ep ＋ (Ed − Et)/2（kJ/mol）。"""
    return monomer["ep_kj_mol"] + (initiator["ed_kj_mol"] - monomer["et_kj_mol"]) / 2.0


def pre_exponential(monomer: Mapping[str, Any], initiator: Mapping[str, Any], conc_mol_l: float) -> float:
    """k₀ ＝ Ap·√(f·Ad·[I]/At)（1/秒）。"""
    return monomer["ap_l_mol_s"] * math.sqrt(monomer["f"] * initiator["ad_1_s"] * conc_mol_l / monomer["at_l_mol_s"])


def onset_isothermal_c(e_kj: float, k0: float, cure_time_s: float) -> float | None:
    """T ＝ E ÷ { R·ln[ k₀·t ÷ ln(1/0.95) ] }（°C）。硬化時間不是正數、或 ln 內的值不大於 1（算出的溫度沒有意義）回 None。"""
    if not (cure_time_s > 0 and k0 > 0):
        return None
    arg = k0 * cure_time_s / math.log(1.0 / (1.0 - cc.CONVERSION_ONSET))
    if not arg > 1.0:
        return None
    return e_kj * 1000.0 / (cc.GAS_CONSTANT * math.log(arg)) - 273.15


def half_life_10h_c(initiator: Mapping[str, Any]) -> float:
    """10 小時半衰期的溫度（°C）：kd ＝ ln2/36000（1/秒）＝ Ad·e^(−Ed/RT)。測試用。"""
    kd = math.log(2.0) / 36000.0
    return initiator["ed_kj_mol"] * 1000.0 / (cc.GAS_CONSTANT * math.log(initiator["ad_1_s"] / kd)) - 273.15


def estimate(
    cure_time_min: float,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """candidates：每個元素 {monomer（常數列）, initiator（類別列）, initiatorName（成分名稱）, concMolKg, concDefault}。
    每個組合各算一次，取起始溫度最低的；回傳與 `catalyst_check.onset_estimate` 同欄位的結果（沒有的欄位 None），
    另加 `radical`（起始劑名稱與類別、[I]、E、是否用預設用量）。沒有可算的組合回 None。"""
    best: dict[str, Any] | None = None
    best_t: float | None = None
    for cand in candidates:
        mono, ini = cand["monomer"], cand["initiator"]
        e_kj = activation_energy_kj(mono, ini)
        k0 = pre_exponential(mono, ini, cand["concMolKg"])  # [I] 以 mol/kg 視為 mol/L（假設 1 kg/L）
        t = onset_isothermal_c(e_kj, k0, cure_time_min * 60.0)
        if t is None:
            continue
        if best_t is None or t < best_t:
            best_t, best = t, {**cand, "eKJMol": e_kj, "k0": k0}
    if best is None or best_t is None:
        return None
    e_j = best["eKJMol"] * 1000.0
    notes = [NOTE_DEFAULT_CONC] if best["concDefault"] else []
    return {
        "onsetC": best_t,
        "pmC": PM_C,
        "converted": True,
        "kind": "catalyzed",
        "basisType": BASIS_TYPE,
        "dscC": None,
        "rateKMin": None,
        "eaKJMol": best["eKJMol"],
        "correctedC": None,
        "catMolPct": None,
        "refMolPct": None,
        "order": None,
        "ratio": None,
        "isothermalC": best_t,
        "equivalentTimeMin": None,
        "cureTimeMin": cure_time_min,
        "notes": notes,
        "t95C": cc.time_to_95_c(best_t, e_j),
        "userDsc": False,
        "orthoShare": None,
        "orthoFactor": None,
        "isothermalBeforeOrthoC": None,
        "tableOnsetC": None,
        "kas": None,
        "phenolOhMolKg": None,
        "alcoholOhMolKg": None,
        "concFactor": None,
        "concShiftC": None,
        "radical": {
            "monomerId": best["monomer"]["id"],
            "initiatorId": best["initiator"]["id"],
            "initiatorClass": best["initiator"]["name"],
            "initiatorName": best["initiatorName"],
            "concMolKg": best["concMolKg"],
            "concDefault": best["concDefault"],
            "eKJMol": best["eKJMol"],
            "ad": best["initiator"]["ad_1_s"],
            "edKJMol": best["initiator"]["ed_kj_mol"],
            "ap": best["monomer"]["ap_l_mol_s"],
            "epKJMol": best["monomer"]["ep_kj_mol"],
            "at": best["monomer"]["at_l_mol_s"],
            "etKJMol": best["monomer"]["et_kj_mol"],
            "f": best["monomer"]["f"],
        },
    }
