"""任務 P8-23：結果頁熱膨脹改顯示線膨脹係數 β（＝ α ÷ 3，書式 4.9）。引擎一直有回 β；這裡確認 β 正好是 α 的三分之一（值與 ±），
且計算（式 4.17、4.18、4.27、Δα）仍用 α／E，沒有改。只檢查程式有沒有照公式算對（D17）；只用公開代表結構（D75）。"""

from __future__ import annotations

import pytest

import moleform_engine as e
from moleform_core import cte

STYRENE_UNIT = "[*:1]CC([*:2])c1ccccc1"
NAMES = ("rubbery", "glassy", "glassyFromTg")


def _pairs(body: dict) -> list[tuple[str, dict, dict]]:
    q = body["quantities"]
    return [(n, q[f"{n}Alpha"], q[f"{n}Beta"]) for n in NAMES]


@pytest.mark.parametrize("request_body", [{"smiles": STYRENE_UNIT}, {"smiles": STYRENE_UNIT, "tgK": 380.0}])
def test_cte_endpoint_beta_is_alpha_over_three(request_body: dict) -> None:
    code, body = e.handle_cte(request_body)
    assert code == 200
    for name, a, b in _pairs(body):
        assert a["value"] is not None and b["value"] is not None, name
        assert b["value"] == pytest.approx(a["value"] / 3, rel=1e-12), name
        assert b["unit"] == a["unit"] == "K⁻¹" and b["status"] == a["status"]
        # ±：相對誤差不變，絕對值也 ÷ 3
        assert b["uncertainty"]["value"] == pytest.approx(a["uncertainty"]["value"] / 3, rel=1e-12), name


def test_cte_endpoint_beta_when_vw_group_missing_uses_same_ratio() -> None:
    """書的 VW 基團缺時（走 3D 凡德瓦體積的補算路徑）β 也是 α ÷ 3。"""
    code, body = e.handle_cte({"smiles": "[*:1]C[Si](C)(C)C([*:2])c1ccccc1", "tgK": 380.0})
    assert code == 200
    for name, a, b in _pairs(body):
        if a["value"] is None:
            assert b["value"] is None
            continue
        assert b["value"] == pytest.approx(a["value"] / 3, rel=1e-12), name


def test_core_values_unchanged_alpha_is_e_over_v() -> None:
    """計算沒改：α ＝ E ÷ V、β ＝ α ÷ 3（書式 4.9）；橡膠態 α ＝ 6.25×10⁻⁴ K⁻¹（式 4.29）。"""
    vals = cte.cte_from_vw(100.0, None)
    assert vals["rubbery"]["alpha"] == pytest.approx(6.25e-4, rel=1e-12)
    assert vals["rubbery"]["beta"] == pytest.approx(vals["rubbery"]["alpha"] / 3, rel=1e-12)
    assert vals["glassy"]["alpha"] == pytest.approx(0.45e-3 / 1.6, rel=1e-12)
    g = cte.glass_alpha_from_tg(100.0, 380.0)
    assert g["alpha"] == pytest.approx(0.45e-3 / (1.43 + 0.55e-3 * 380.0), rel=1e-12)
    assert g["beta"] == pytest.approx(g["alpha"] / 3, rel=1e-12)
