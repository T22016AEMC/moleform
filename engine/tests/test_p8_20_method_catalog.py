"""任務 P8-20：方法目錄與引擎的對應。只檢查程式有沒有把方法 id 帶出來（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import os

import pytest

import moleform_engine as eng
from moleform_core import method_catalog as mc

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
PS = "*CC(*)c1ccccc1"
ETHANOL = "CCO"


def test_catalog_loads_and_engine_keys_resolve():
    ids = mc.method_ids()
    assert len(ids) == len(mc.catalog()["methods"])
    count = 0
    for m in mc.catalog()["methods"]:
        for e in m.get("engine", []):
            assert mc.method_id(e["p"], e["k"], e.get("size")) == m["id"]
            assert m["id"] in ids
            count += 1
    assert count > 30


def test_unknown_engine_key_raises_not_guess():
    with pytest.raises(KeyError):
        mc.method_id("tg", "no-such-method")


def test_size_of():
    assert mc.size_of(PS) == "polymer"
    assert mc.size_of(ETHANOL) == "small"


def _quantities(body: dict) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    if isinstance(body.get("quantity"), dict):
        out.append(("quantity", body["quantity"]))
    qs = body.get("quantities")
    if isinstance(qs, dict):
        out.extend((k, v) for k, v in qs.items() if isinstance(v, dict))
    return out


@pytest.mark.parametrize(
    "handler,request_body,names",
    [
        (eng.handle_vw, {"smiles": PS}, ["quantity"]),
        (eng.handle_tg, {"smiles": PS}, ["quantity"]),
        (eng.handle_tm, {"smiles": "*CC*"}, ["quantity"]),
        (eng.handle_td, {"smiles": PS}, ["quantity"]),
        (eng.handle_joback, {"smiles": ETHANOL}, ["tb", "tf"]),
        (eng.handle_dielectric, {"smiles": ETHANOL}, ["epsilon", "refractiveIndex"]),
        (eng.handle_dielectric, {"smiles": PS}, ["epsilon", "refractiveIndex"]),
    ],
)
def test_engine_endpoints_carry_method_id(handler, request_body, names):
    status, body = handler(request_body)
    assert status == 200 and body["ok"]
    ids = mc.method_ids()
    got = dict(_quantities(body))
    assert got
    checked = 0
    for name in names:
        q = got[name]
        if q.get("value") is None:
            continue
        assert q.get("methodId") in ids, f"{handler.__name__}/{name}：{q}"
        checked += 1
    assert checked >= 1


def test_catalog_json_has_no_hand_typed_uncertainty_numbers():
    """測試 12 的引擎端：pm 欄只有指向校準結果檔的參照。"""
    for m in mc.catalog()["methods"]:
        pm = m["pm"]
        assert pm["source"] in {"test_errors", "pka_errors", "propagated", "none"}
        assert not any(isinstance(v, (int, float)) for v in pm.values()), m["id"]
