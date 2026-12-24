"""任務 P8-5：聚合物成分的 Tg 算法由使用者逐成分選（tgChoice：simple 簡易＝書的基團加成；relative＝相對 Tg 法，D61）。
最少的測試：簡易與只用書的基團加成逐位相同、不自動命中 k／Tg 表；相對 Tg 法選 PHS 當 A 時 PS 的 Tg 與 P8-4 相同並列出各單元的 k 來源；
相對 Tg 法沒選 A 時缺值；沒有 tgChoice 的請求維持 P8-4 的結果；不認得的值回 400；固化預測的 Tg,0 照選擇。只檢查程式行為（D17）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import moleform_engine as eng  # noqa: E402
from moleform_core.component_tg import HINT_SIMPLE, compute_panel_tg  # noqa: E402
from moleform_core.cure_prediction import compute_tg0  # noqa: E402

PMMA = "*CC(*)(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"


def _comp(smiles: str, **extra: object) -> dict:
    return {"id": "a", "name": "成分", "category": "Resin", "canonicalSmiles": smiles, "polymer": {"mwInput": 100000}, **extra}


def _tg(comp: dict, **request: object) -> dict:
    code, body = eng.handle_tg_mixing({"components": [comp], "wtPct": {"a": 100}, "mn": {"a": 50000}, **request})
    assert code == 200, body
    return body["components"][0]


def test_simple_equals_book_only_and_no_table_hit() -> None:
    for smiles in (PMMA, PS):
        simple = _tg(_comp(smiles, tgChoice="simple", referencePolymer={"tableId": "PK01"}))
        book = _tg(_comp(smiles), bookOnly=True)
        assert simple["tgSource"] == "book"
        if book["status"] == "ok":
            assert simple["tgK"] == book["tgK"] and simple["status"] == book["status"]
        else:
            # 任務 P8-8（使用者 2026-12-10、12-11 決定：密度改用新方法、使用者輸入優先、不能缺值）：此處原本綁舊行為，改為新行為
            # 缺 K 或 Mn：改用書的 Tg∞（標「未做分子量修正」），不再缺值
            # 任務 P8-42 C：Mn ＝ 50,000 時改用通用 K 修正（Tg ＝ Tg∞ − 93,000/Mn），標「分子量修正用通用 K」
            assert simple["status"] == "ok" and simple["tgInfGroupK"] == book["tgInfGroupK"] and "分子量修正用通用 K" in simple["flags"]
            assert simple["tgK"] == pytest.approx(book["tgInfGroupK"] - 93000.0 / 50000.0, rel=1e-12)
    # 沒有 tgChoice（P8-4 的請求）：PMMA 仍命中 k／Tg 表，不受影響
    assert _tg(_comp(PMMA))["tgSource"] == "table"


def test_relative_with_phs_matches_p8_4_and_lists_k_sources() -> None:
    c = _tg(_comp(PS, tgChoice="relative", referencePolymer={"tableId": "PK01"}))
    assert c["status"] == "ok" and c["tgSource"] == "relativeTg"
  # 任務 P8-9（D77）：相對 Tg 法的 VvdW 改為 3D 凡德瓦體積優先、Vω 表退路（原本綁書的 VW）
    # 3D 凡德瓦體積由 RDKit 構象計算，不同作業系統的浮點結果可能有微小差異（CI 為 Linux），容差放寬到 1.5 K
    assert c["tgK"] - 273.15 == pytest.approx(32.93, abs=1.5)  # 書的 VW 時為 36.19
    b_units = c["relativeTg"]["bUnits"]
    assert len(b_units) == 1 and b_units[0]["packingKSource"] == "class" and b_units[0]["packingK"] is not None
    assert c["relativeTg"]["aUnits"][0]["packingKSource"] == "table"


def test_relative_selected_a_is_the_component_uses_table_tg() -> None:
    c = _tg(_comp(PMMA, tgChoice="relative", referencePolymer={"tableId": "PK02"}))
    assert c["tgSource"] == "table"


def test_relative_without_a_is_missing() -> None:
    c = _tg(_comp(PS, tgChoice="relative"))
    assert c["status"] == "missing" and "參考材料 A" in c["missingReason"]


def test_invalid_choice_rejected() -> None:
    code, body = eng.handle_tg_mixing({"components": [_comp(PS, tgChoice="x")], "wtPct": {"a": 100}, "mn": {"a": 50000}})
    assert code == 400


def test_cure_tg0_follows_choice() -> None:
    # 沒有 tgChoice：輸出不變（不多出逐成分來源）
    assert "componentSources" not in compute_tg0([_comp(PS)], {"a": 100}, {"a": 50000})
    rel = [_comp(PS, tgChoice="relative", referencePolymer={"tableId": "PK01"})]
    out = compute_tg0(rel, {"a": 100}, {"a": 50000})
    panel = compute_panel_tg(rel, {"a": 100}, {"a": 50000})
    assert out["status"] == "predicted" and out["tgK"] == pytest.approx(panel["tgK"])
    assert out["componentSources"][0]["label"] == "相對 Tg 法"
    # 選「簡易」的成分：Tg,0 與沒選時相同
    chosen_simple = compute_tg0([_comp(PS, tgChoice="simple")], {"a": 100}, {"a": 50000})
    plain = compute_tg0([_comp(PS)], {"a": 100}, {"a": 50000})
    assert chosen_simple["status"] == plain["status"] and chosen_simple.get("tgK") == plain.get("tgK")
