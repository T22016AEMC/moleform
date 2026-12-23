"""依結構判斷配方有沒有「規則需要的那一類」催化劑，再依硬化溫度判定反應會不會進行（任務 P8-21，D26 補註）。

兩張資料表（src/data，內容由 Claude 以公開文獻整理，全部 pending）：
- `reaction_temperature.csv`：每條反應規則一列，`catalyst_role`（必需／加速／不需）、`catalyst_class`、無催化與有催化的起始溫度。
- `catalyst_classes.csv`：17 種催化劑類別的辨識方式（smarts、element、group、union、smarts_or_element）。

本模組只做表的載入、類別辨識與判定文字；不改 reaction_rules.csv。判定規則照任務卡 P8-21 第 6、7 點；
使用者 2026-12-16 補充硬化溫度留空時的寫法（見 `judge_reaction`）。

任務 P8-39：表裡的起始溫度多半是 DSC 邊升溫邊量的值。`onset_estimate` 依催化劑用量修正（環氧＋酚、環氧＋酸酐），
再依硬化時間換成恆溫起始溫度，換算過的值附 ± 15 °C；判定（`judge_reaction`）用這個值。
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
        numbers = {c: _number(row, c, TEMPERATURE_FILE) for c in NUMERIC_COLUMNS}
        # 任務 P8-39：有起始溫度就一定要標「DSC」或「恆溫」
        for onset, basis in (("onset_uncatalyzed_c", "uncat_basis"), ("onset_catalyzed_c", "cat_basis")):
            if numbers[onset] is not None and row[basis] not in BASES:
                raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：有 {onset} 時 {basis} 必須是 {'、'.join(BASES)}")
            if numbers[onset] is None and row[basis] != "":
                raise CatalystTableError(f"{TEMPERATURE_FILE} 的 {row['rule_id']}：沒有 {onset} 時 {basis} 必須留空")
        out[row["rule_id"]] = {**row, **numbers}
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
ONSET_PM_C = 15.0  # 換算過的值附的 ±（°C）
CAT_RATIO_MIN, CAT_RATIO_MAX = 0.1, 10.0
DEFAULT_CURE_TIME_MIN = 60.0
NOTE_NO_TIME_CONVERSION = "未依硬化時間換算"
NOTE_NO_CATALYST_CORRECTION = "未依催化劑用量修正"
NOTE_RATIO_CLAMPED = "催化劑用量超出適用範圍，以邊界值計"


def _kelvin(c: float) -> float:
    return c + 273.15


def onset_estimate(row: Mapping[str, Any], kind: str, cure_time_min: float = DEFAULT_CURE_TIME_MIN, catalyst_mol_pct: float | None = None) -> dict[str, Any] | None:
    """一條規則的起始溫度（kind：'uncatalyzed' 或 'catalyzed'）→ 判定用的值。沒有起始溫度回 None。

    1. 催化劑用量修正（只在 kind 為 catalyzed、表有 cat_ref_mol_pct 時）：r ＝ 用量 ÷ 參考用量，限制在 0.1–10；
       1/T₁ ＝ 1/T₀ ＋ (R × 級數 ÷ E) × ln r。用量算不出（catalyst_mol_pct 為 None）時不修正。
    2. 換算到恆溫（基準為 DSC、升溫速率與活化能都有值）：t₀ ＝ R·T₁² ÷ (β·E)；1/T恆溫 ＝ 1/T₁ ＋ (R ÷ E) × ln(t ÷ t₀)。
       換算過的值附 ± 15 °C；其他情況直接用表中（或用量修正後）的值，不附 ±，說明加「未依硬化時間換算」。
    溫度用 K、R ＝ 8.314 J/(mol·K)、E 用 J/mol、β 用 K/min、t 用分鐘。"""
    pre = "uncat" if kind == "uncatalyzed" else "cat"
    onset = row["onset_uncatalyzed_c" if kind == "uncatalyzed" else "onset_catalyzed_c"]
    if onset is None:
        return None
    basis, beta, ea_kj = row[f"{pre}_basis"], row[f"{pre}_rate_k_min"], row[f"{pre}_ea_kj_mol"]
    ea = None if ea_kj is None else ea_kj * 1000.0
    notes: list[str] = []
    t1 = _kelvin(onset)
    corrected: float | None = None
    ratio: float | None = None
    ref = row["cat_ref_mol_pct"] if kind == "catalyzed" else None
    order = row["cat_order"] if kind == "catalyzed" else None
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
    t0_min: float | None = None
    if basis == "DSC" and beta is not None and ea is not None and beta > 0 and ea > 0 and cure_time_min > 0:
        t0_min = GAS_CONSTANT * t1 * t1 / (beta * ea)
        isothermal = 1.0 / (1.0 / t1 + (GAS_CONSTANT / ea) * math.log(cure_time_min / t0_min)) - 273.15
    else:
        notes.append(NOTE_NO_TIME_CONVERSION)
    value = isothermal if isothermal is not None else (corrected if corrected is not None else onset)
    return {
        "onsetC": value,
        "pmC": ONSET_PM_C if isothermal is not None else None,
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
    }


# ---------- 判定（任務卡第 6、7 點；硬化溫度留空依使用者 2026-12-16 的補充） ----------

OK = "ok"
WARN = "warn"  # 可能不反應
CONFIRM = "confirm"  # 請確認

NO_ONSET_TEXT = "會反應（未檢查硬化溫度：缺起始溫度資料）"
NO_TEMP_TEXT = "會反應（未設定硬化溫度，未檢查溫度）"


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
) -> dict[str, Any]:
    """回傳 {text, level, onsetC, onsetKind, onsetPmC}。onsetKind：'catalyzed'、'uncatalyzed'、None（沒有用到起始溫度）。

    任務 P8-39：est_unc／est_cat 是 `onset_estimate` 的結果。有換算（pmC 不是 None）時，onset_unc／onset_cat 傳換算後的值，
    門檻是 T ± 15：硬化溫度 ≥ T ＋ 15 會反應；T − 15 ≤ 硬化溫度 ＜ T ＋ 15 請確認；低於 T − 15 可能不反應。
    沒有換算的值，門檻與文字維持原來的寫法。"""

    def out(text: str, level: str, onset: float | None = None, kind: str | None = None, pm: float | None = None) -> dict[str, Any]:
        return {"text": text, "level": level, "onsetC": onset, "onsetKind": kind, "onsetPmC": pm}

    def pm_of(est: Mapping[str, Any] | None) -> float | None:
        return None if est is None else est.get("pmC")

    def minutes_of(est: Mapping[str, Any] | None) -> str:
        return _minutes(est["cureTimeMin"]) if est is not None else ""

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
                return out(f"接近起始溫度（約 {_x(onset)} ± {_x(pm)} °C，{minutes_of(est)} 分鐘），請確認{tail}", CONFIRM, onset, kind, pm)
            return out(f"可能不反應：{lead}硬化 {minutes_of(est)} 分鐘約需 {_x(onset)} ± {_x(pm)} °C 以上才開始反應", WARN, onset, kind, pm)
        if cure_temp_c >= onset:
            return out(f"會反應（未加{not_added}，速度較慢）" if not_added else "會反應", OK, onset, kind)
        if not_added:
            return out(f"可能不反應：未加{not_added}，無催化時約需 {_x(onset)} °C 以上", WARN, onset, kind)
        return out(f"可能不反應：硬化溫度低於約 {_x(onset)} °C", WARN, onset, kind)

    if role == "不需":
        return by_onset(onset_unc, "uncatalyzed", est_unc)
    if role == "必需":
        if not added:
            return out(f"可能不反應：缺少{class_name}", WARN)
        if PHOTO_MARK in class_name:
            return out("照光後會反應", OK)
        return by_onset(onset_cat, "catalyzed", est_cat)
    # 加速
    if added:
        return by_onset(onset_cat, "catalyzed", est_cat)
    if cure_temp_c is None:
        detail = "沒有無催化時的起始溫度資料" if onset_unc is None else f"無催化時約需 {_x(onset_unc)} °C 以上"
        return out(f"請確認：未加{class_name}；未設定硬化溫度（{detail}）", CONFIRM, onset_unc, "uncatalyzed", pm_of(est_unc))
    if onset_unc is None:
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
