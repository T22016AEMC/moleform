"""任務 P8-4：k／Tg 表的結構（SMILES）附表 src/data/packing_coefficient_k_smiles.csv。

原表 `packing_coefficient_k.csv` 不動；本表以 id 對應原表，材料名稱必須與原表逐字相同。
- `smiles`：重複單元（兩個 `*`）；小分子樹脂（例如未固化環氧）用分子 SMILES，備註寫明。結構有疑義時留空，備註寫原因。
- `依據`：結構出處，標一手／二手（D55）；`review_status` 一律 `pending`（待使用者審）。
格式有問題時拋出 `TableDataError`（D22）。只讀資料，不判斷化學（D17）；比對結構用 `tg_mixing._canonical_no_maps`（去掉 `*` 的編號後的 RDKit 標準 SMILES）。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Sequence

from .packing_k import PackingKRow, load_packing_k_rows
from .tables import TableDataError, make_fail, read_data_file, read_records
from .tg_mixing import _canonical_no_maps

PACKING_K_SMILES_FILE = "packing_coefficient_k_smiles.csv"
PACKING_K_SMILES_COLUMNS = ["id", "材料名稱", "smiles", "依據", "review_status", "備註"]
REVIEW_PENDING = "pending"


@dataclass(frozen=True)
class PackingKSmilesRow:
    id: str
    name: str
    smiles: str
    basis: str
    review_status: str
    notes: str


def read_packing_k_smiles(text: str, k_rows: Sequence[PackingKRow]) -> tuple[list[PackingKSmilesRow], list[dict[str, Any]]]:
    issues: list[dict[str, Any]] = []
    fail = make_fail(PACKING_K_SMILES_FILE, issues)
    by_id = {r.id: r for r in k_rows}
    seen: set[str] = set()
    rows: list[PackingKSmilesRow] = []
    for rec, no in read_records(text, PACKING_K_SMILES_FILE, PACKING_K_SMILES_COLUMNS, fail) or []:
        id_, name, smiles, basis, status, notes = rec
        ok = True
        k_row = by_id.get(id_)
        if k_row is None:
            fail(no, "id", f"原表 packing_coefficient_k.csv 沒有此 id：「{id_}」")
            ok = False
        elif k_row.name != name:
            fail(no, "材料名稱", f"與原表不同：原表「{k_row.name}」，本表「{name}」")
            ok = False
        if id_ in seen:
            fail(no, "id", f"id 重複：「{id_}」")
            ok = False
        seen.add(id_)
        if status != REVIEW_PENDING:
            fail(no, "review_status", f"只能是 {REVIEW_PENDING}：「{status}」")
            ok = False
        if smiles != "" and basis == "":
            fail(no, "依據", "有 SMILES 時必須寫依據")
            ok = False
        if smiles == "" and notes == "":
            fail(no, "備註", "SMILES 留空時必須在備註寫原因")
            ok = False
        if ok:
            rows.append(PackingKSmilesRow(id_, name, smiles, basis, status, notes))
    return rows, issues


@lru_cache(maxsize=1)
def load_packing_k_smiles_rows() -> tuple[PackingKSmilesRow, ...]:
    rows, issues = read_packing_k_smiles(read_data_file(PACKING_K_SMILES_FILE), load_packing_k_rows())
    if issues:
        raise TableDataError(issues)
    return tuple(rows)


def find_k_row_by_id(id_: str) -> PackingKRow | None:
    for r in load_packing_k_rows():
        if r.id == id_:
            return r
    return None


def smiles_row_of(id_: str) -> PackingKSmilesRow | None:
    for r in load_packing_k_smiles_rows():
        if r.id == id_:
            return r
    return None


@lru_cache(maxsize=1)
def _smiles_index() -> dict[str, tuple[PackingKRow, PackingKSmilesRow] | None]:
    """標準 SMILES → (原表列, 結構列)；兩列結構相同時記為 None（不猜是哪一列）。"""
    out: dict[str, tuple[PackingKRow, PackingKSmilesRow] | None] = {}
    for s in load_packing_k_smiles_rows():
        if s.smiles == "":
            continue
        canon = _canonical_no_maps(s.smiles)
        k_row = find_k_row_by_id(s.id)
        if canon is None or k_row is None:
            continue
        out[canon] = None if canon in out else (k_row, s)
    return out


def find_table_row_by_smiles(smiles: str) -> tuple[PackingKRow, PackingKSmilesRow] | None:
    """結構與 k／Tg 表某一列的 SMILES 相同（標準化後逐字相同，不做近似）；找不到或有兩列相同時回傳 None。"""
    canon = _canonical_no_maps(smiles)
    if canon is None:
        return None
    return _smiles_index().get(canon)
