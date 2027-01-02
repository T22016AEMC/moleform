"""單體文獻表（任務 P8-41）：`src/data/monomer_literature.csv`——（甲基）丙烯酸酯單體的黏度、密度、表面張力（公開型錄與公開資料，全部 pending）。

用途：
- 溶液黏度的單體成分黏度：使用者填的值 ＞ 溶劑資料表 ＞ 這張表 ＞ 估算（viscosity.py）；
- 小分子密度的文獻來源之一（property_methods.small_literature，順序不變：溶劑資料表 ＞ 這張表 ＞ 小分子實測表）；
- 表面張力梯度的 γ（surface_gradient.py）。

結構對應：以「不含立體」的 canonical SMILES 比對（雙鍵位置異構物是另一個結構，各自一列）。
任務 P11-5：另外讀 `small_molecule_supplement.csv`（含矽與硫氧雙鍵的小分子，欄位相同）；同一個結構的同一個物性在兩張表都有時拋錯。
本模組不含任何數值；格式問題一律拋出 MonomerTableError（D22：不靜默略過）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from rdkit import Chem

from .tables import make_fail, read_data_file, read_records

FILE = "monomer_literature.csv"
SUPPLEMENT_FILE = "small_molecule_supplement.csv"
COLUMNS = ["name", "smiles", "property", "value", "unit", "temperature_c", "used_in_fit", "source", "review_status", "notes"]
UNITS = {"viscosity": "mPa·s", "density": "g/cm³", "surface_tension": "mN/m"}


class MonomerTableError(Exception):
    """單體文獻表格式錯誤（D22：不靜默略過）。"""

    def __init__(self, issues: list[object]):
        super().__init__("；".join(str(i) for i in issues))
        self.issues = issues


@dataclass(frozen=True)
class MonomerValue:
    name: str
    smiles: str
    property: str
    value: float
    unit: str
    temperature_c: float | None
    used_in_fit: bool
    source: str
    review_status: str
    notes: str
    table: str = "單體文獻表"

    @property
    def label(self) -> str:
        """說明用的一行出處：單體名稱、出處與溫度。"""
        t = "" if self.temperature_c is None else f"，{self.temperature_c:g} °C"
        return f"{self.table}（{self.name}）：{self.source}{t}"


def canonical_no_stereo(smiles: str) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    return None if mol is None else Chem.MolToSmiles(mol, isomericSmiles=False)


@lru_cache(maxsize=1)
def load_monomer_table() -> dict[tuple[str, str], MonomerValue]:
    """(不含立體的 canonical SMILES, 物性) → 值。每個結構每個物性最多一列。"""
    return _load(FILE, "單體文獻表")


@lru_cache(maxsize=1)
def load_supplement_table() -> dict[tuple[str, str], MonomerValue]:
    """任務 P11-5：小分子補充表。"""
    out = _load(SUPPLEMENT_FILE, "小分子補充表")
    both = sorted(set(out) & set(load_monomer_table()))
    if both:
        raise MonomerTableError([f"{SUPPLEMENT_FILE} 與 {FILE} 重複：{k}" for k in both])
    return out


def _load(file: str, table: str) -> dict[tuple[str, str], MonomerValue]:
    issues: list[dict[str, object]] = []
    fail = make_fail(file, issues)
    records = read_records(read_data_file(file), file, COLUMNS, fail)
    if records is None:
        raise MonomerTableError(issues)
    out: dict[tuple[str, str], MonomerValue] = {}
    seen: dict[tuple[str, str], int] = {}
    for c, no in records:
        name, smiles, prop, value, unit, temp, fit, source, status, notes = c
        if name == "" or smiles == "" or source == "":
            fail(no, None, "name、smiles、source 必填")
        if prop not in UNITS:
            fail(no, "property", f"只能是 {'、'.join(UNITS)}，實際為「{prop}」")
            continue
        if unit != UNITS[prop]:
            fail(no, "unit", f"{prop} 的單位應為 {UNITS[prop]}，實際為「{unit}」")
        if status != "pending":
            fail(no, "review_status", f"review_status 必須是 pending，實際為「{status}」")
        if fit not in ("yes", "no"):
            fail(no, "used_in_fit", f"只能是 yes 或 no，實際為「{fit}」")
        try:
            v = float(value)
            t = None if temp == "" else float(temp)
            if not math.isfinite(v) or v <= 0:
                raise ValueError(value)
        except ValueError:
            fail(no, "value", f"數值欄位不是正數：value「{value}」、temperature_c「{temp}」")
            continue
        key_smiles = canonical_no_stereo(smiles)
        if key_smiles is None:
            fail(no, "smiles", f"RDKit 無法解析：{smiles}")
            continue
        key = (key_smiles, prop)
        if key in seen:
            fail(no, "smiles, property", f"重複：「{name} / {prop}」與第 {seen[key]} 列是同一個結構")
            continue
        seen[key] = no
        out[key] = MonomerValue(name, smiles, prop, v, unit, t, fit == "yes", source, status, notes, table)
    if issues:
        raise MonomerTableError(issues)
    return out


def lookup(smiles: str, prop: str) -> MonomerValue | None:
    """結構（任何寫法，立體資訊忽略）的某個物性；沒有回傳 None。含連接點（*）的結構不比對。"""
    if "*" in smiles:
        return None
    key = canonical_no_stereo(smiles)
    if key is None:
        return None
    return load_monomer_table().get((key, prop)) or load_supplement_table().get((key, prop))
