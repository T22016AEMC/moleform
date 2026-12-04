"""任務 P8-6：相對 Tg 法「使用者選的參考材料 A 優先」（使用者 2026-12-04 決定，D61 補註）。
成分 PMMA（k／Tg 表內材料）：A 選 PHS → 以相對 Tg 法估算（不回表內 Tg）；A 選 PMMA（同一列）→ 表內 Tg。
沒有 tgChoice 的請求（P8-4 的順序）不受影響。只檢查程式行為（D17）。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import moleform_engine as eng  # noqa: E402

PMMA = "*CC(*)(C)C(=O)OC"


def _tg(comp: dict) -> dict:
    code, body = eng.handle_tg_mixing({"components": [comp], "wtPct": {"a": 100}, "mn": {"a": 50000}})
    assert code == 200, body
    return body["components"][0]


def _comp(**extra: object) -> dict:
    return {"id": "a", "name": "PMMA", "category": "Resin", "canonicalSmiles": PMMA, "polymer": {"mwInput": 100000}, **extra}


def test_other_reference_a_uses_relative_tg() -> None:
    c = _tg(_comp(tgChoice="relative", referencePolymer={"tableId": "PK01"}))
    assert c["tgSource"] == "relativeTg"
    assert c["relativeTg"]["reference"]["tableId"] == "PK01"


def test_reference_a_is_the_component_uses_table_tg() -> None:
    c = _tg(_comp(tgChoice="relative", referencePolymer={"tableId": "PK02"}))
    assert c["tgSource"] == "table"


def test_without_choice_unchanged() -> None:
    assert _tg(_comp(referencePolymer={"tableId": "PK01"}))["tgSource"] == "table"
