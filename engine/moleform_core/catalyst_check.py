"""依結構判斷配方有沒有「規則需要的那一類」催化劑，再依硬化溫度判定反應會不會進行（任務 P8-21，D26 補註）。

兩張資料表（src/data，內容由 Claude 以公開文獻整理，全部 pending）：
- `reaction_temperature.csv`：每條反應規則一列，`catalyst_role`（必需／加速／不需）、`catalyst_class`、無催化與有催化的起始溫度。
- `catalyst_classes.csv`：17 種催化劑類別的辨識方式（smarts、element、group、union、smarts_or_element）。

本模組只做表的載入、類別辨識與判定文字；不改 reaction_rules.csv。判定規則照任務卡 P8-21 第 6、7 點；
使用者 2026-12-16 補充硬化溫度留空時的寫法（見 `judge_reaction`）。
"""

from __future__ import annotations

import csv
import io
import re
from functools import lru_cache
from typing import Any, Mapping, Sequence

from rdkit import Chem

from .tables import read_data_file

TEMPERATURE_FILE = "reaction_temperature.csv"
CLASSES_FILE = "catalyst_classes.csv"
TEMPERATURE_COLUMNS = ["rule_id", "catalyst_role", "catalyst_class", "onset_uncatalyzed_c", "onset_catalyzed_c", "basis", "source", "review_status", "notes"]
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
        out[row["rule_id"]] = {
            **row,
            "onset_uncatalyzed_c": _number(row, "onset_uncatalyzed_c", TEMPERATURE_FILE),
            "onset_catalyzed_c": _number(row, "onset_catalyzed_c", TEMPERATURE_FILE),
        }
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


# ---------- 判定（任務卡第 6、7 點；硬化溫度留空依使用者 2026-12-16 的補充） ----------

OK = "ok"
WARN = "warn"  # 可能不反應
CONFIRM = "confirm"  # 請確認

NO_ONSET_TEXT = "會反應（未檢查硬化溫度：缺起始溫度資料）"
NO_TEMP_TEXT = "會反應（未設定硬化溫度，未檢查溫度）"


def _x(v: float) -> str:
    return str(int(round(v)))


def judge_reaction(role: str, class_name: str, onset_unc: float | None, onset_cat: float | None, added: bool, cure_temp_c: float | None) -> dict[str, Any]:
    """回傳 {text, level, onsetC, onsetKind}。onsetKind：'catalyzed'、'uncatalyzed'、None（沒有用到起始溫度）。"""

    def out(text: str, level: str, onset: float | None = None, kind: str | None = None) -> dict[str, Any]:
        return {"text": text, "level": level, "onsetC": onset, "onsetKind": kind}

    def by_onset(onset: float | None, kind: str) -> dict[str, Any]:
        if cure_temp_c is None:
            return out(NO_TEMP_TEXT, OK, onset, kind)
        if onset is None:
            return out(NO_ONSET_TEXT, OK, None, kind)
        if cure_temp_c >= onset:
            return out("會反應", OK, onset, kind)
        return out(f"可能不反應：硬化溫度低於約 {_x(onset)} °C", WARN, onset, kind)

    if role == "不需":
        return by_onset(onset_unc, "uncatalyzed")
    if role == "必需":
        if not added:
            return out(f"可能不反應：缺少{class_name}", WARN)
        if PHOTO_MARK in class_name:
            return out("照光後會反應", OK)
        return by_onset(onset_cat, "catalyzed")
    # 加速
    if added:
        return by_onset(onset_cat, "catalyzed")
    if cure_temp_c is None:
        detail = "沒有無催化時的起始溫度資料" if onset_unc is None else f"無催化時約需 {_x(onset_unc)} °C 以上"
        return out(f"請確認：未加{class_name}；未設定硬化溫度（{detail}）", CONFIRM, onset_unc, "uncatalyzed")
    if onset_unc is None:
        return out(f"請確認：未加{class_name}，沒有無催化時的起始溫度資料", CONFIRM, None, "uncatalyzed")
    if cure_temp_c >= onset_unc:
        return out(f"會反應（未加{class_name}，速度較慢）", OK, onset_unc, "uncatalyzed")
    return out(f"可能不反應：未加{class_name}，無催化時約需 {_x(onset_unc)} °C 以上", WARN, onset_unc, "uncatalyzed")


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
