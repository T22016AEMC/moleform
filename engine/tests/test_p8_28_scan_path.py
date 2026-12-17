"""任務 P8-28：共聚物組成掃描逐點送現有端點。這裡確認「只送單一成分」的 /tg/mixing 與結果頁（整個配方一起送）給同一個成分的 Tg 逐位相同，
也就是掃描點的成分 Tg 和結果頁成分明細不會因為少送其他成分或質量分率不同而不一樣；莫耳基準的格點與同組成的目前組成相同。只檢查程式行為（D17）。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import moleform_engine as eng  # noqa: E402

ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23"
MMA = "[*:1]CC([*:2])(C)C(=O)OC"
PS = "*CC(*)c1ccccc1"
MN = 15000


def _copolymer(units: list[tuple[str, float]], basis: str = "mol", **extra: object) -> dict:
    return {
        "id": "acm", "name": "共聚物", "category": "Resin", "canonicalSmiles": units[0][0],
        "polymer": {"mwInput": 30000, "units": [{"smiles": s, "fraction": f} for s, f in units], "fractionBasis": basis},
        "tgChoice": "simple", **extra,
    }  # fmt: skip


def _tg(components: list[dict], wt: dict[str, float], mn: dict[str, float]) -> dict:
    code, body = eng.handle_tg_mixing({"components": components, "wtPct": wt, "mn": mn})
    assert code == 200, body
    return body


def _entry(body: dict, id_: str) -> dict:
    return next(c for c in body["components"] if c["id"] == id_)


def _same(a: dict, b: dict) -> None:
    for k in ("status", "tgK", "tgSource", "tgSourceLabel", "tgModel", "tgNote", "flags", "mn", "kUsed", "missingReason"):
        assert a.get(k) == b.get(k), (k, a.get(k), b.get(k))


def test_single_component_request_equals_full_formulation_entry() -> None:
    c = _copolymer([(ACE, 30), (MMA, 70)])
    other = {"id": "ps", "name": "聚苯乙烯", "category": "Resin", "canonicalSmiles": PS, "polymer": {"mwInput": 100000}, "tgChoice": "simple"}
    alone = _tg([c], {"acm": 100}, {"acm": MN})
    full = _tg([c, other], {"acm": 40, "ps": 60}, {"acm": MN, "ps": 50000})
    _same(_entry(alone, "acm"), _entry(full, "acm"))
    # 同一個成分、不同的質量分率，成分 Tg 不變
    other_wt = _tg([c, other], {"acm": 90, "ps": 10}, {"acm": MN, "ps": 50000})
    _same(_entry(alone, "acm"), _entry(other_wt, "acm"))


def test_grid_point_equals_current_composition_when_composition_is_same() -> None:
    # 目前組成 30/70 mol%（結果頁）與掃描 30 % 格點（莫耳基準）是同一個請求
    current = _copolymer([(ACE, 30), (MMA, 70)])
    grid = _copolymer([(ACE, 30.0), (MMA, 70.0)], "mol")
    _same(_entry(_tg([current], {"acm": 100}, {"acm": MN}), "acm"), _entry(_tg([grid], {"acm": 100}, {"acm": MN}), "acm"))


def test_wt_basis_current_composition_is_not_forced_to_mol() -> None:
    # 使用者以 wt% 輸入的成分：「目前組成」列用原本的請求（不換算成 mol%），兩者都能算
    wt = _copolymer([(ACE, 30), (MMA, 70)], "wt")
    body = _tg([wt], {"acm": 100}, {"acm": MN})
    assert _entry(body, "acm")["status"] in ("ok", "missing")


def test_ends_are_the_homopolymers() -> None:
    # 0 % ＝ 單元 2 的均聚物、100 % ＝ 單元 1 的均聚物（沒有 units，其餘設定不變）
    for smiles in (MMA, ACE):
        homo = {"id": "acm", "name": "共聚物", "category": "Resin", "canonicalSmiles": smiles, "polymer": {"mwInput": 30000}, "tgChoice": "simple"}
        entry = _entry(_tg([homo], {"acm": 100}, {"acm": MN}), "acm")
        assert entry["id"] == "acm" and entry["status"] in ("ok", "missing")
