"""依結構判斷配方有沒有「規則需要的那一類」催化劑，再依硬化溫度判定反應會不會進行（任務 P8-21，D26 補註）。

兩張資料表（src/data，內容由 Claude 以公開文獻整理，全部 pending）：
- `reaction_temperature.csv`：每條反應規則一列，`catalyst_role`（必需／加速／不需）、`catalyst_class`、無催化與有催化的起始溫度。
- `catalyst_classes.csv`：17 種催化劑類別的辨識方式（smarts、element、group、union、smarts_or_element）。

任務 P8-50：`same_as` 欄（溫度數值沿用另一條規則）；自由基與硫醇–烯 9 條規則的起始溫度由起始劑分解速率計算（`radical_onset.py`，
結果與 `onset_estimate` 同欄位，放進 est_cat）；硫醇–烯只有光起始劑時判「照光後會反應」；異氰酸酯＋酚未加催化劑時用專屬判定文字。

任務 P8-49：`photo_catalyst_class` 欄（光酸產生劑）——配方沒有強酸、但有光酸時視為照光後有酸，判定文字前面加「照光後」（`judge_reaction` 的 photo_only）。

本模組只做表的載入、類別辨識與判定文字；不改 reaction_rules.csv。判定規則照任務卡 P8-21 第 6、7 點；
使用者 2026-12-16 補充硬化溫度留空時的寫法（見 `judge_reaction`）。

任務 P8-39：表裡的起始溫度多半是 DSC 邊升溫邊量的值。`onset_estimate` 依催化劑用量修正（環氧＋酚、環氧＋酸酐），
再依硬化時間換成恆溫起始溫度，換算過的值附 ± 15 °C；判定（`judge_reaction`）用這個值。

任務 P8-44：± 改為未加催化劑 30 °C、加催化劑 20 °C、使用者填實測 DSC 值 10 °C（B4、B5）；環氧＋酚未加催化劑且酚的兩個鄰位都被取代時，
速率係數乘 f（B2）；另算反應達 95 % 的溫度（B6）。公式與係數都來自任務卡 docs/tasks/P8-44-reaction-onset-and-phenolic-td.md。

任務 P8-45：硬化時間改用秒（引擎仍收分鐘 cureTimeMin，可為小數）；判定文字依時間長短寫「180 秒」或「10 分鐘」（`cure_time_text`）；
實測 DSC 可再填第二組（起始溫度、升溫速率），以 Kissinger–Akahira–Sunose 算出活化能（`kas_activation_energy`）。
"""

from __future__ import annotations

import csv
import io
import math
import re
from functools import lru_cache
from typing import Any, Mapping, Sequence

from rdkit import Chem

from .tables import read_data_file

TEMPERATURE_FILE = "reaction_temperature.csv"
CLASSES_FILE = "catalyst_classes.csv"
TEMPERATURE_COLUMNS = [
    "rule_id",
    "catalyst_role",
    "catalyst_class",
    "photo_catalyst_class",  # 任務 P8-49：只有光酸（沒有強酸）時視為「照光後有酸」的類別；其他規則留空
    "onset_uncatalyzed_c",
    "uncat_basis",
    "uncat_rate_k_min",
    "uncat_ea_kj_mol",
    "onset_catalyzed_c",
    "cat_basis",
    "cat_rate_k_min",
    "cat_ea_kj_mol",
    "cat_ref_mol_pct",
    "cat_order",
    "basis",
    "source",
    "review_status",
    "notes",
    "same_as",  # 任務 P8-50：數值沿用另一條規則時填那條規則的 rule_id（兩者不能互相比較）；沒有就留空
]
NUMERIC_COLUMNS = ("onset_uncatalyzed_c", "uncat_rate_k_min", "uncat_ea_kj_mol", "onset_catalyzed_c", "cat_rate_k_min", "cat_ea_kj_mol", "cat_ref_mol_pct", "cat_order")
BASES = ("DSC", "恆溫")
CLASSES_COLUMNS = ["class", "detect", "pattern", "notes"]
ROLES = ("必需", "加速", "不需")
DETECTS = ("smarts", "element", "group", "union", "smarts_or_element")

CATALYST_CATEGORY = "Catalyst/Initiator"
PHOTO_MARK = "需照光"

_ELEMENT = re.compile(r"^[A-Z][a-z]?$")


class CatalystTableError(Exception):
    pass


def _read_csv(name: str, columns: list[str]) -> list[dict[str, str]]:
    text = read_data_file(name).lstrip("﻿")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows or rows[0] != columns:
        raise CatalystTableError(f"{name} 的標題列與定義不一致。應為：{','.join(columns)}")
    out: list[dict[str, str]] = []
    for i, r in enumerate(rows[1:], start=2):
        if len(r) != len(columns):
            raise CatalystTableError(f"{name} 第 {i} 列的欄位數應為 {len(columns)}，實際為 {len(r)}")
        out.append({c: v.strip() for c, v in zip(columns, r)})
    return out


def _number(row: Mapping[str, str], col: str, file: str) -> float | None:
    v = row[col]
    if v == "":
        return None
    try:
        return float(v)
    except ValueError as e:
        raise CatalystTableError(f"{file} 的 {row.get('rule_id') or row.get('class')}：{col} 不是數字（{v}）") from e


@lru_cache(maxsize=1)
def load_reaction_temperature() -> dict[str, dict[str, Any]]:
    """rule_id → 該規則的催化劑與起始溫度資料。"""
    out: dict[str, dict[str, Any]] = {}
    for row in _read_csv(TEMPERATURE_FILE, TEMPERATURE_COLUMNS):
        if row["catalyst_role"] not in ROLES:
            raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：catalyst_role 只能是 {'、'.join(ROLES)}")
        if row["rule_id"] in out:
            raise CatalystTableError(f"{TEMPERATURE_FILE} 的 rule_id 重複：{row['rule_id']}")
        if row["photo_catalyst_class"] != "" and row["photo_catalyst_class"] not in load_catalyst_classes():
            raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：photo_catalyst_class「{row['photo_catalyst_class']}」不在 {CLASSES_FILE}")
        numbers = {c: _number(row, c, TEMPERATURE_FILE) for c in NUMERIC_COLUMNS}
        # 任務 P8-39：有起始溫度就一定要標「DSC」或「恆溫」
        for onset, basis in (("onset_uncatalyzed_c", "uncat_basis"), ("onset_catalyzed_c", "cat_basis")):
            if numbers[onset] is not None and row[basis] not in BASES:
                raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：有 {onset} 時 {basis} 必須是 {'、'.join(BASES)}")
            if numbers[onset] is None and row[basis] != "":
                raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：沒有 {onset} 時 {basis} 必須留空")
        out[row["rule_id"]] = {**row, **numbers}
    # 任務 P8-50：same_as 指到的規則必須存在、不能指向自己
    for rid, r in out.items():
        ref = r["same_as"]
        if ref != "" and (ref == rid or ref not in out):
            raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {rid}：same_as「{ref}」{'不能指向自己' if ref == rid else '不在表中'}")
    return out


@lru_cache(maxsize=1)
def load_catalyst_classes() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for row in _read_csv(CLASSES_FILE, CLASSES_COLUMNS):
        if row["detect"] not in DETECTS:
            raise CatalystTableError(f"{CLASSES_FILE} 的 {row['class']}：detect 只能是 {'、'.join(DETECTS)}")
        if row["class"] in out:
            raise CatalystTableError(f"{CLASSES_FILE} 的 class 重複：{row['class']}")
        out[row["class"]] = row
    return out


# ---------- 類別辨識 ----------


def _smarts_hit(mol: Chem.Mol, smarts: str) -> bool:
    query = Chem.MolFromSmarts(smarts)
    if query is None:
        raise CatalystTableError(f"{CLASSES_FILE} 的 SMARTS 無法解析：{smarts}")
    dummies = {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0}
    for match in mol.GetSubstructMatches(query):
        if not any(a in dummies for a in match):  # 聚合物的連接點 * 不算
            return True
    return False


def _element_hit(mol: Chem.Mol, symbols: Sequence[str]) -> bool:
    return any(a.GetSymbol() in symbols for a in mol.GetAtoms())


def mol_in_class(class_name: str, mol: Chem.Mol | None, group_ids: frozenset[str], classes: Mapping[str, Mapping[str, str]] | None = None, _seen: tuple[str, ...] = ()) -> bool:
    """這個成分的結構是否屬於該催化劑類別。mol 解析失敗（None）時只有 group 類別（用已辨識的官能基）能判。"""
    table = load_catalyst_classes() if classes is None else classes
    if class_name not in table:
        raise CatalystTableError(f"{CLASSES_FILE} 沒有定義類別「{class_name}」")
    if class_name in _seen:
        raise CatalystTableError(f"{CLASSES_FILE} 的 union 循環引用：{' → '.join((*_seen, class_name))}")
    row = table[class_name]
    kind, pattern = row["detect"], row["pattern"]
    if kind == "union":
        return any(mol_in_class(sub, mol, group_ids, table, (*_seen, class_name)) for sub in pattern.split("|"))
    if kind == "group":
        return pattern in group_ids
    if mol is None:
        return False
    if kind == "smarts":
        return _smarts_hit(mol, pattern)
    if kind == "element":
        return _element_hit(mol, pattern.split("|"))
    # smarts_or_element：以 | 分隔，元素符號（大寫字母加選用小寫字母）用元素比對，其餘用 SMARTS
    for token in pattern.split("|"):
        if _ELEMENT.match(token):
            if _element_hit(mol, [token]):
                return True
        elif _smarts_hit(mol, token):
            return True
    return False


def class_leaf_names(class_name: str, classes: Mapping[str, Mapping[str, str]] | None = None) -> list[str]:
    """union 展開成底下的類別名稱（說明用）。"""
    table = load_catalyst_classes() if classes is None else classes
    row = table[class_name]
    if row["detect"] != "union":
        return [class_name]
    return [leaf for sub in row["pattern"].split("|") for leaf in class_leaf_names(sub, table)]


# ---------- 起始溫度的催化劑用量修正與恆溫換算（任務 P8-39） ----------

GAS_CONSTANT = 8.314  # J/(mol·K)
ONSET_PM_C = 15.0  # 任務 P8-39 的 ±（°C）；任務 P8-44 起不再使用，保留數值供舊測試與說明對照
ONSET_PM_UNCAT_C = 30.0  # 任務 P8-44 B4：換算過、未加催化劑
ONSET_PM_CAT_C = 20.0  # 任務 P8-44 B4：換算過、加催化劑
ONSET_PM_USER_DSC_C = 10.0  # 任務 P8-44 B5：依使用者填的實測 DSC 起始溫度
# 任務 P8-48：環氧＋羧酸的數據來自不同種類的環氧，起始溫度的 ± 固定 40 °C（未加、加催化劑都是）；使用者填實測 DSC 時照舊 ± 10 °C
# 任務 P8-50：這幾條規則的數值是估計或沿用，± 也加寬：三聚氰胺＋酚、二級芳香胺、矽氫化加成
ONSET_PM_RULE_C = {
    "epoxy+carboxylic": 40.0,
    "melamine.alkoxymethyl+hydroxyl.phenolic": 40.0,
    "melamine.methylol+hydroxyl.phenolic": 40.0,
    "epoxy+amine.secondary.aromatic": 40.0,
    "hydrosilylation": 30.0,
}
ORTHO_RATE_DROP = 0.72  # 任務 P8-44 B2：f ＝ 1 − 0.72·y（兩個鄰位都被取代的酚，速率約為苯酚的 0.28 倍）
CONVERSION_ONSET = 0.05  # 起始溫度＝ 5 % 轉化
CONVERSION_DONE = 0.95  # B6
DSC_RATE_RANGE = (0.5, 50.0)  # B5 範圍（°C/min）
DSC_ONSET_RANGE = (30.0, 400.0)  # B5 範圍（°C）
NOTE_USER_DSC = "依你的實測值"
CAT_RATIO_MIN, CAT_RATIO_MAX = 0.1, 10.0
DEFAULT_CURE_TIME_MIN = 60.0
KAS_RATE_RATIO_MIN = 2.0  # 任務 P8-45：兩個升溫速率至少相差 2 倍
KAS_EA_RANGE_KJ = (30.0, 300.0)  # 任務 P8-45：算出的活化能範圍（kJ/mol）
NOTE_KAS_USED = "活化能由你填的兩種升溫速率算出（Kissinger–Akahira–Sunose）"
NOTE_NO_TIME_CONVERSION = "未依硬化時間換算"
NOTE_NO_CATALYST_CORRECTION = "未依催化劑用量修正"
NOTE_RATIO_CLAMPED = "催化劑用量超出適用範圍，以邊界值計"
# 任務 P8-47 第一節：環氧＋酚未加催化劑時，依酚 OH 與脂肪族 OH 的濃度（mol/kg 固體）修正
CONC_REF_MOL_KG = 3.44  # 苯酚酚醛（OH 當量 106）與雙酚 A 環氧（環氧當量 185）等當量時的濃度（mol/kg）
CONC_SHIFT_MAX_C = 25.0  # T″ − T′ 的上限（±，°C）
NOTE_NO_CONC_CORRECTION = "未依配方濃度修正"


def _kelvin(c: float) -> float:
    return c + 273.15


def ortho_rate_factor(ortho_share: float | None) -> float | None:
    """任務 P8-44 B2：f ＝ 1 − 0.72·y（y：兩個鄰位都被取代的酚 OH 占全部酚 OH 的莫耳比例，0–1）。沒有 y 回 None。"""
    if ortho_share is None:
        return None
    return 1.0 - ORTHO_RATE_DROP * min(max(ortho_share, 0.0), 1.0)


def time_to_95_c(isothermal_c: float, ea_j_mol: float) -> float:
    """任務 P8-44 B6：1/T₉₅ ＝ 1/T − (R/E)·ln[ln 20 ÷ ln(1/0.95)]（一級反應，5 % 與 95 % 轉化）。T 是同一個硬化時間下 5 % 轉化的恆溫溫度。"""
    ratio = math.log(-math.log(1.0 - CONVERSION_DONE) / -math.log(1.0 - CONVERSION_ONSET))
    return 1.0 / (1.0 / _kelvin(isothermal_c) - (GAS_CONSTANT / ea_j_mol) * ratio) - 273.15


def kas_activation_energy(onset1_c: float, rate1: float, onset2_c: float, rate2: float) -> tuple[float | None, str | None]:
    """任務 P8-45：Kissinger–Akahira–Sunose（起始溫度視為等轉化率）：E ＝ R × ln[(β₂/T₂²) ÷ (β₁/T₁²)] ÷ (1/T₁ − 1/T₂)。
    回傳（E，單位 kJ/mol；原因）。檢查：兩個升溫速率至少相差 2 倍；速率高的起始溫度必須較高；E 在 30–300 kJ/mol。不符回（None, 原因）。"""
    if min(rate1, rate2) <= 0 or max(rate1, rate2) / min(rate1, rate2) < KAS_RATE_RATIO_MIN:
        return None, f"兩個升溫速率要相差至少 {KAS_RATE_RATIO_MIN:g} 倍"
    (t_lo, b_lo), (t_hi, b_hi) = sorted([(_kelvin(onset1_c), rate1), (_kelvin(onset2_c), rate2)], key=lambda p: p[1])
    if t_hi <= t_lo:
        return None, "升溫速率高的起始溫度必須比較高"
    e = GAS_CONSTANT * math.log((b_hi / (t_hi * t_hi)) / (b_lo / (t_lo * t_lo))) / (1.0 / t_lo - 1.0 / t_hi) / 1000.0
    if not KAS_EA_RANGE_KJ[0] <= e <= KAS_EA_RANGE_KJ[1]:
        return None, f"算出的活化能 {e:.0f} kJ/mol 不在 {KAS_EA_RANGE_KJ[0]:g}–{KAS_EA_RANGE_KJ[1]:g} kJ/mol 的範圍"
    return e, None


def conc_rate_factor(phenol_oh_mol_kg: float, alcohol_oh_mol_kg: float) -> float | None:
    """任務 P8-47 第一節：g ＝ (P ÷ 3.44) × ((P ＋ A) ÷ 3.44)。P、A 是酚 OH、脂肪族 OH 的濃度（mol/kg 固體）。P ＋ A 不是正數回 None。"""
    if not (phenol_oh_mol_kg > 0 and phenol_oh_mol_kg + alcohol_oh_mol_kg > 0):
        return None
    return (phenol_oh_mol_kg / CONC_REF_MOL_KG) * ((phenol_oh_mol_kg + alcohol_oh_mol_kg) / CONC_REF_MOL_KG)


def _num1(v: float) -> str:
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.1f}"


def cure_time_text(minutes: float) -> str:
    """任務 P8-45：硬化時間的寫法。小於 600 秒寫「180 秒」；600 秒以上寫「10 分鐘」（非整數取一位小數）。"""
    sec = round(minutes * 60.0, 9)
    return f"{_num1(sec)} 秒" if sec < 600.0 else f"{_num1(sec / 60.0)} 分鐘"


def valid_user_dsc(dsc: Mapping[str, Any] | None) -> str | None:
    """任務 P8-44 B5：使用者填的 DSC 起始溫度（°C）與升溫速率（°C/min）的範圍檢查；合格回 None，否則回原因。"""
    if dsc is None:
        return None
    onset, rate = dsc.get("onsetC"), dsc.get("rateKMin")
    ok_num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
    if not ok_num(onset) or not DSC_ONSET_RANGE[0] <= onset <= DSC_ONSET_RANGE[1]:
        return f"DSC 起始溫度必須是 {DSC_ONSET_RANGE[0]:g}–{DSC_ONSET_RANGE[1]:g} °C 的數字"
    if not ok_num(rate) or not DSC_RATE_RANGE[0] <= rate <= DSC_RATE_RANGE[1]:
        return f"升溫速率必須是 {DSC_RATE_RANGE[0]:g}–{DSC_RATE_RANGE[1]:g} °C/min 的數字"
    # 任務 P8-45：第二組（選填，兩格要一起填）
    onset2, rate2 = dsc.get("onsetC2"), dsc.get("rateKMin2")
    if onset2 is None and rate2 is None:
        return None
    if not ok_num(onset2) or not DSC_ONSET_RANGE[0] <= onset2 <= DSC_ONSET_RANGE[1]:
        return f"第二個 DSC 起始溫度必須是 {DSC_ONSET_RANGE[0]:g}–{DSC_ONSET_RANGE[1]:g} °C 的數字（兩格要一起填）"
    if not ok_num(rate2) or not DSC_RATE_RANGE[0] <= rate2 <= DSC_RATE_RANGE[1]:
        return f"第二個升溫速率必須是 {DSC_RATE_RANGE[0]:g}–{DSC_RATE_RANGE[1]:g} °C/min 的數字（兩格要一起填）"
    return None


def onset_estimate(
    row: Mapping[str, Any],
    kind: str,
    cure_time_min: float = DEFAULT_CURE_TIME_MIN,
    catalyst_mol_pct: float | None = None,
    ortho_share: float | None = None,
    user_dsc: Mapping[str, Any] | None = None,
    oh_conc: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """一條規則的起始溫度（kind：'uncatalyzed' 或 'catalyzed'）→ 判定用的值。沒有起始溫度回 None。

    1. 催化劑用量修正（只在 kind 為 catalyzed、表有 cat_ref_mol_pct 時）：r ＝ 用量 ÷ 參考用量，限制在 0.1–10；
       1/T₁ ＝ 1/T₀ ＋ (R × 級數 ÷ E) × ln r。用量算不出（catalyst_mol_pct 為 None）時不修正。
    2. 換算到恆溫（基準為 DSC、升溫速率與活化能都有值）：t₀ ＝ R·T₁² ÷ (β·E)；1/T恆溫 ＝ 1/T₁ ＋ (R ÷ E) × ln(t ÷ t₀)。
       換算過的值附 ±：未加催化劑 30 °C、加催化劑 20 °C（任務 P8-44 B4）；其他情況直接用表中（或用量修正後）的值，不附 ±，說明加「未依硬化時間換算」。
    3. 任務 P8-44 B2：kind 為 uncatalyzed 且 ortho_share（y）給了時，1/T′ ＝ 1/T − (R/E)·ln(1/f)，f ＝ 1 − 0.72·y；T 是上一步換算到恆溫的溫度。
    4. 任務 P8-44 B6：換算到恆溫的值另算反應達 95 % 的溫度 `t95C`（與起始溫度同一個 ±）。
    4b. 任務 P8-47：kind 為 uncatalyzed 且 oh_conc（{phenolOhMolKg, alcoholOhMolKg}，mol/kg 固體；只有環氧＋酚傳入）有給時，在 3 之後：
       g ＝ (P ÷ 3.44) × ((P ＋ A) ÷ 3.44)；1/T″ ＝ 1/T′ ＋ (R ÷ E) × ln g，E 用表中未加催化劑的活化能；T″ − T′ 限制在 −25 到 ＋25 °C。
       t95C 用 T″。oh_conc 的濃度是 None（缺質量、分子量或聚合度）時不修正，說明加「未依配方濃度修正」。實測 DSC、加催化劑、沒換算到恆溫時不修正。
    5. 任務 P8-44 B5：user_dsc（{onsetC, rateKMin}）有給時，以它取代表中起始溫度與升溫速率，活化能照表（依 kind 取對應欄），
       不做催化劑用量修正與 B2，± 10 °C，說明標「依你的實測值」；活化能缺值時直接用實測值，不換算。
    溫度用 K、R ＝ 8.314 J/(mol·K)、E 用 J/mol、β 用 K/min、t 用分鐘。"""
    pre = "uncat" if kind == "uncatalyzed" else "cat"
    table_onset = row["onset_uncatalyzed_c" if kind == "uncatalyzed" else "onset_catalyzed_c"]
    user = user_dsc is not None
    if user:
        onset, basis, beta = float(user_dsc["onsetC"]), "DSC", float(user_dsc["rateKMin"])  # type: ignore[index]
    else:
        if table_onset is None:
            return None
        onset, basis, beta = table_onset, row[f"{pre}_basis"], row[f"{pre}_rate_k_min"]
    ea_kj = row[f"{pre}_ea_kj_mol"]
    notes: list[str] = []
    kas: dict[str, Any] | None = None
    if user and user_dsc.get("onsetC2") is not None and user_dsc.get("rateKMin2") is not None:  # type: ignore[union-attr]
        # 任務 P8-45：兩種升溫速率 → 活化能（取代表中活化能；表沒有活化能時也能算）；不符檢查時改用表中活化能，原因記在 kas.reason
        e_kas, why = kas_activation_energy(float(user_dsc["onsetC"]), float(user_dsc["rateKMin"]), float(user_dsc["onsetC2"]), float(user_dsc["rateKMin2"]))  # type: ignore[index]
        kas = {"eKJMol": e_kas, "reason": why, "onsetC2": float(user_dsc["onsetC2"]), "rateKMin2": float(user_dsc["rateKMin2"])}  # type: ignore[index]
        if e_kas is not None:
            ea_kj = e_kas
            notes.append(NOTE_KAS_USED)
    ea = None if ea_kj is None else ea_kj * 1000.0
    if user:
        notes.append(NOTE_USER_DSC)
    t1 = _kelvin(onset)
    corrected: float | None = None
    ratio: float | None = None
    ref = row["cat_ref_mol_pct"] if kind == "catalyzed" and not user else None
    order = row["cat_order"] if kind == "catalyzed" and not user else None
    if ref is not None:
        if catalyst_mol_pct is None or ea is None or order is None or ref <= 0:
            notes.append(NOTE_NO_CATALYST_CORRECTION)
        else:
            raw_ratio = catalyst_mol_pct / ref
            ratio = min(max(raw_ratio, CAT_RATIO_MIN), CAT_RATIO_MAX)
            if ratio != raw_ratio:
                notes.append(NOTE_RATIO_CLAMPED)
            t1 = 1.0 / (1.0 / t1 + (GAS_CONSTANT * order / ea) * math.log(ratio))
            corrected = t1 - 273.15
    isothermal: float | None = None
    isothermal_before_ortho: float | None = None
    t0_min: float | None = None
    t95: float | None = None
    factor: float | None = None
    conc_g: float | None = None
    conc_shift: float | None = None
    conc_p: float | None = None
    conc_a: float | None = None
    if basis == "DSC" and beta is not None and ea is not None and beta > 0 and ea > 0 and cure_time_min > 0:
        t0_min = GAS_CONSTANT * t1 * t1 / (beta * ea)
        isothermal = 1.0 / (1.0 / t1 + (GAS_CONSTANT / ea) * math.log(cure_time_min / t0_min)) - 273.15
        factor = None if (user or kind != "uncatalyzed") else ortho_rate_factor(ortho_share)
        if factor is not None and factor < 1.0:
            isothermal_before_ortho = isothermal
            isothermal = 1.0 / (1.0 / _kelvin(isothermal) - (GAS_CONSTANT / ea) * math.log(1.0 / factor)) - 273.15
        if oh_conc is not None and not user and kind == "uncatalyzed":
            conc_p, conc_a = oh_conc.get("phenolOhMolKg"), oh_conc.get("alcoholOhMolKg")
            conc_g = None if conc_p is None or conc_a is None else conc_rate_factor(conc_p, conc_a)
            if conc_g is None:
                conc_p = conc_a = None
                notes.append(NOTE_NO_CONC_CORRECTION)
            else:
                before = isothermal
                raw = 1.0 / (1.0 / _kelvin(before) + (GAS_CONSTANT / ea) * math.log(conc_g)) - 273.15
                conc_shift = min(max(raw - before, -CONC_SHIFT_MAX_C), CONC_SHIFT_MAX_C)
                isothermal = before + conc_shift
        t95 = time_to_95_c(isothermal, ea)
    else:
        notes.append(NOTE_NO_TIME_CONVERSION)
        if oh_conc is not None and not user and kind == "uncatalyzed":
            notes.append(NOTE_NO_CONC_CORRECTION)
    value = isothermal if isothermal is not None else (corrected if corrected is not None else onset)
    pm_default = ONSET_PM_UNCAT_C if kind == "uncatalyzed" else ONSET_PM_CAT_C
    pm = None if isothermal is None else (ONSET_PM_USER_DSC_C if user else ONSET_PM_RULE_C.get(row.get("rule_id", ""), pm_default))
    return {
        "onsetC": value,
        "pmC": pm,
        "converted": isothermal is not None,
        "kind": kind,
        "basisType": basis,
        "dscC": onset,
        "rateKMin": beta,
        "eaKJMol": ea_kj,
        "correctedC": corrected,
        "catMolPct": catalyst_mol_pct if corrected is not None else None,
        "refMolPct": ref,
        "order": order,
        "ratio": ratio,
        "isothermalC": isothermal,
        "equivalentTimeMin": t0_min,
        "cureTimeMin": cure_time_min,
        "notes": notes,
        "t95C": t95,
        "userDsc": user,
        "orthoShare": ortho_share if factor is not None and factor < 1.0 else None,
        "orthoFactor": factor if factor is not None and factor < 1.0 else None,
        "isothermalBeforeOrthoC": isothermal_before_ortho,
        "tableOnsetC": table_onset,
        "kas": kas,
        # 任務 P8-47：沒有修正時為 None
        "phenolOhMolKg": conc_p if conc_shift is not None else None,
        "alcoholOhMolKg": conc_a if conc_shift is not None else None,
        "concFactor": conc_g if conc_shift is not None else None,
        "concShiftC": conc_shift,
    }


# ---------- 判定（任務卡第 6、7 點；硬化溫度留空依使用者 2026-12-16 的補充） ----------

OK = "ok"
WARN = "warn"  # 可能不反應
CONFIRM = "confirm"  # 請確認

PHOTO_PREFIX = "照光後"  # 任務 P8-49：只有光酸時，判定文字前面加這三個字
NO_ONSET_TEXT = "會反應（未檢查硬化溫度：缺起始溫度資料）"
NO_TEMP_TEXT = "會反應（未設定硬化溫度，未檢查溫度）"
PHOTO_ONLY_INITIATOR_TEXT = "照光後會反應"  # 任務 P8-50：硫醇–烯只有光起始劑、沒有熱起始劑
# 任務 P8-50 第三節 3：只知道比較慢、沒有起始溫度的規則，未加催化劑時的判定文字（{c} ＝ 催化劑類別）
NO_UNCAT_ONSET_TEXT = {"isocyanate+phenol": "請確認：未加{c}；酚和異氰酸酯的反應比醇慢數百倍，通常需要催化劑"}


def _x(v: float) -> str:
    return str(int(round(v)))


def _minutes(v: float) -> str:
    return f"{v:g}"


def judge_reaction(
    role: str,
    class_name: str,
    onset_unc: float | None,
    onset_cat: float | None,
    added: bool,
    cure_temp_c: float | None,
    est_unc: Mapping[str, Any] | None = None,
    est_cat: Mapping[str, Any] | None = None,
    photo_only: bool = False,
    rule_id: str = "",
    photo_initiator_only: bool = False,
) -> dict[str, Any]:
    """回傳 {text, level, onsetC, onsetKind, onsetPmC}。onsetKind：'catalyzed'、'uncatalyzed'、None（沒有用到起始溫度）。

    任務 P8-50：photo_initiator_only＝硫醇–烯只有光起始劑、沒有熱起始劑，判定「照光後會反應」，不算溫度。
    rule_id 只用在 `NO_UNCAT_ONSET_TEXT` 的規則（異氰酸酯＋酚：加速類沒加催化劑、沒有起始溫度、有設定硬化溫度時的文字）。

    任務 P8-49：photo_only＝配方沒有規則要的強酸，但有光酸產生劑（視為照光後有酸）。這時用加催化劑的起始溫度判定，
    文字前面加「照光後」，等級照原判定（角色為「不需」的規則不看催化劑，不適用）。

    任務 P8-39：est_unc／est_cat 是 `onset_estimate` 的結果。有換算（pmC 不是 None）時，onset_unc／onset_cat 傳換算後的值，
    門檻是 T ± 15：硬化溫度 ≥ T ＋ 15 會反應；T − 15 ≤ 硬化溫度 ＜ T ＋ 15 請確認；低於 T − 15 可能不反應。
    沒有換算的值，門檻與文字維持原來的寫法。"""

    def out(text: str, level: str, onset: float | None = None, kind: str | None = None, pm: float | None = None) -> dict[str, Any]:
        return {"text": text, "level": level, "onsetC": onset, "onsetKind": kind, "onsetPmC": pm}

    def pm_of(est: Mapping[str, Any] | None) -> float | None:
        return None if est is None else est.get("pmC")

    def time_of(est: Mapping[str, Any] | None) -> str:
        return cure_time_text(est["cureTimeMin"]) if est is not None else ""

    def by_onset(onset: float | None, kind: str, est: Mapping[str, Any] | None, not_added: str = "") -> dict[str, Any]:
        """not_added：加速類沒加催化劑時的類別名稱（空字串＝不標）。"""
        if cure_temp_c is None:
            return out(NO_TEMP_TEXT, OK, onset, kind, pm_of(est))
        if onset is None:
            return out(NO_ONSET_TEXT, OK, None, kind)
        pm = pm_of(est)
        if pm is not None:
            lead = f"未加{not_added}，" if not_added else ""
            if cure_temp_c >= onset + pm:
                return out(f"會反應（未加{not_added}，速度較慢）" if not_added else "會反應", OK, onset, kind, pm)
            if cure_temp_c >= onset - pm:
                tail = f"（未加{not_added}）" if not_added else ""
                return out(f"接近起始溫度（約 {_x(onset)} ± {_x(pm)} °C，{time_of(est)}），請確認{tail}", CONFIRM, onset, kind, pm)
            return out(f"可能不反應：{lead}硬化 {time_of(est)}約需 {_x(onset)} ± {_x(pm)} °C 以上才開始反應", WARN, onset, kind, pm)
        if cure_temp_c >= onset:
            return out(f"會反應（未加{not_added}，速度較慢）" if not_added else "會反應", OK, onset, kind)
        if not_added:
            return out(f"可能不反應：未加{not_added}，無催化時約需 {_x(onset)} °C 以上", WARN, onset, kind)
        return out(f"可能不反應：硬化溫度低於約 {_x(onset)} °C", WARN, onset, kind)

    if role == "不需":
        return by_onset(onset_unc, "uncatalyzed", est_unc)
    if photo_only and not added:
        j = by_onset(onset_cat, "catalyzed", est_cat)
        return {**j, "text": PHOTO_PREFIX + j["text"]}
    if role == "必需":
        if not added:
            return out(f"可能不反應：缺少{class_name}", WARN)
        if PHOTO_MARK in class_name or photo_initiator_only:
            return out("照光後會反應", OK)
        return by_onset(onset_cat, "catalyzed", est_cat)
    # 加速
    if added:
        return by_onset(onset_cat, "catalyzed", est_cat)
    if cure_temp_c is None:
        detail = "沒有無催化時的起始溫度資料" if onset_unc is None else f"無催化時約需 {_x(onset_unc)} °C 以上"
        return out(f"請確認：未加{class_name}；未設定硬化溫度（{detail}）", CONFIRM, onset_unc, "uncatalyzed", pm_of(est_unc))
    if onset_unc is None:
        if rule_id in NO_UNCAT_ONSET_TEXT:
            return out(NO_UNCAT_ONSET_TEXT[rule_id].format(c=class_name), CONFIRM, None, "uncatalyzed")
        return out(f"請確認：未加{class_name}，沒有無催化時的起始溫度資料", CONFIRM, None, "uncatalyzed")
    return by_onset(onset_unc, "uncatalyzed", est_unc, class_name)


def summarize(items: Sequence[tuple[str, Mapping[str, Any]]]) -> str:
    """結果頁「反應判定」一句話（卡片第 9 點）：一個配對直接寫判定文字；多個配對先列「可能不反應」與「請確認」，再列會反應的，
    以「；」分隔，每個配對前加反應名稱。相同的「名稱：文字」只寫一次。"""
    if len(items) == 1:
        return items[0][1]["text"]
    flagged = [x for x in items if x[1]["level"] != OK]
    fine = [x for x in items if x[1]["level"] == OK]
    seen: list[str] = []
    for name, j in [*flagged, *fine]:
        s = f"{name}：{j['text']}"
        if s not in seen:
            seen.append(s)
    return "；".join(seen)
