"""任務 P8-31 B：溶劑建議（單一溶劑與雙溶劑的 RED < 1 候選）。只用公開代表結構（D75）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as e
from moleform_core import hsp
from moleform_core import solvent_suggest as ss
from moleform_core import solvents as sv

PMMA = "[*:1]CC([*:2])(C)C(=O)OC"
HSP_POLY = {"deltaD": 18.8, "deltaP": 10.2, "deltaH": 8.6}  # 書 Table 7.8 的 PMMA（公開）


@pytest.fixture(scope="module")
def result() -> dict:
    return ss.suggest_solvents(PMMA, HSP_POLY)


def _solvent_hsp(sid: str) -> tuple[float, float, float]:
    s = sv.load_solvents()[sid]
    return tuple(s.pick(k).value for k in ("hsp_d", "hsp_p", "hsp_h"))  # type: ignore[return-value,union-attr]


def test_only_red_below_one_and_sorted(result: dict) -> None:
    for rows in (result["singles"], result["pairs"]):
        assert len(rows) > 0
        reds = [r["red"] for r in rows]
        assert all(x < 1.0 for x in reds)
        assert reds == sorted(reds)


def test_candidate_counts(result: dict) -> None:
    n = result["counts"]["solvents"]
    assert n == 23 and result["skipped"] == []
    # P8-32：含水但另一個溶劑不與水互溶的 99 個組合（11 個溶劑 × 9 個比例）不列入；總組合數 2277 不變
    assert result["counts"]["pairCandidates"] + result["counts"]["waterPairsExcluded"] == n * (n - 1) // 2 * len(ss.RATIOS) == 2277
    assert set(r["volumePct"][0] for r in result["pairs"]) <= set(range(10, 100, 10))
    assert all(sum(r["volumePct"]) == 100 for r in result["pairs"])
    # 兩兩組合：同一組只出現一次（第一個溶劑的 id 排在第二個前面）
    assert all(r["solvents"][0]["id"] < r["solvents"][1]["id"] for r in result["pairs"])


def test_single_red_same_as_screen(result: dict) -> None:
    """單一溶劑的 RED 與既有溶劑篩選（結果頁溶解性的同一個 Ra、R0）逐位相同。"""
    screen = hsp.screen_solvents(PMMA, HSP_POLY, top=50)
    by_id = {r["id"]: r for r in screen["solvents"]}
    assert result["r0"]["value"] == screen["r0"]["value"]
    for r in result["singles"]:
        assert r["red"] == by_id[r["solvents"][0]["id"]]["red"]
    below = {r["id"] for r in screen["solvents"] if r["red"] < 1.0}
    assert {r["solvents"][0]["id"] for r in result["singles"]} == below


def test_pair_hsp_is_volume_fraction_linear(result: dict) -> None:
    for r in result["pairs"][:50]:
        a, b = r["solvents"][0]["id"], r["solvents"][1]["id"]
        fa = r["volumePct"][0] / 100.0
        da, db = _solvent_hsp(a), _solvent_hsp(b)
        for i, k in enumerate(("deltaD", "deltaP", "deltaH")):
            assert r["hsp"][k] == pytest.approx(fa * da[i] + (1 - fa) * db[i], rel=1e-12)
        ra = hsp.hansen_ra(HSP_POLY["deltaD"], HSP_POLY["deltaP"], HSP_POLY["deltaH"], r["hsp"]["deltaD"], r["hsp"]["deltaP"], r["hsp"]["deltaH"])
        assert r["ra"] == pytest.approx(ra, rel=1e-12)
        assert r["red"] == pytest.approx(ra / result["r0"]["value"], rel=1e-12)


def test_pair_red_same_as_results_page_solubility(result: dict) -> None:
    """雙溶劑的 RED 與結果頁溶解性用的 compute_solubility（體積基準的混合溶劑）逐位相同。"""
    r = result["pairs"][0]
    poly = {"status": "ok", "quantities": {k: {"value": v, "unit": hsp.HSP_UNIT} for k, v in HSP_POLY.items()}, "reasons": {}}
    poly["quantities"]["delta"] = {"value": hsp.total_delta(*HSP_POLY.values()), "unit": hsp.HSP_UNIT}
    items = [{"solventId": s["id"], "amount": float(p)} for s, p in zip(r["solvents"], r["volumePct"])]
    out = hsp.compute_solubility(PMMA, items, basis="volume", polymer_result=poly, default_r0=True)
    assert out["red"]["value"] == pytest.approx(r["red"], rel=1e-12)


def test_boiling_point_viscosity_and_review(result: dict) -> None:
    one = next(r for r in result["singles"] if r["solvents"][0]["id"] == "nmp")
    assert one["boilingPoint"] == [{"value": 202.0, "unit": "°C"}]
    assert one["viscosity"]["value"] == pytest.approx(1.65) and one["viscosity"]["method"] == "literature"
    assert one["reviewStatus"] in ("pending", "approved")
    pair = result["pairs"][0]
    assert len(pair["boilingPoint"]) == 2 and all(x["value"] is not None for x in pair["boilingPoint"])
    # 缺黏度的溶劑：該列仍在，黏度寫缺值與原因（任務 P8-36 起環戊酮補了 25 °C 文獻值，溶劑資料表已沒有缺黏度的溶劑，所以這裡可以是空的；有缺值時一定要有原因）
    miss = [r for r in result["singles"] + result["pairs"] if r["viscosity"]["value"] is None]
    assert all(r["viscosity"].get("reason") for r in miss)


def test_pair_viscosity_uses_mass_from_volume_and_density(result: dict) -> None:
    r = next(x for x in result["pairs"] if x["viscosity"]["value"] is not None)
    from moleform_core import viscosity as visc

    a, b = (sv.load_solvents()[s["id"]] for s in r["solvents"])
    va = visc.solvent_viscosity({"solventId": a.id}, 25.0)
    vb = visc.solvent_viscosity({"solventId": b.id}, 25.0)
    fa = r["volumePct"][0] / 100.0
    masses = [{"massG": fa * a.pick("density").value}, {"massG": (1 - fa) * b.pick("density").value}]
    expect = visc.mixture_viscosity([va, vb], masses, 25.0)["viscosity"]["value"]
    assert r["viscosity"]["value"] == pytest.approx(expect, rel=1e-12)
    assert math.isfinite(expect)


def test_handler_ok_and_errors() -> None:
    code, body = e.handle_solvent_suggest({"smiles": PMMA, "polymerHsp": HSP_POLY})
    assert code == 200 and body["ok"] and body["r0"]["value"] == pytest.approx(8.6) and body["r0Default"] is False  # P8-37：R0 取 Table 7.8 印的 8.6（原 4.3）
    assert e.handle_solvent_suggest({"smiles": PMMA})[0] == 400
    assert e.handle_solvent_suggest({"smiles": PMMA, "polymerHsp": {"deltaD": 1}})[0] == 400
    assert e.handle_solvent_suggest([])[0] == 400
    assert e.POST_ROUTES["/solvent-suggest"] is e.handle_solvent_suggest


# ---------------------------------------------------------------- 優化頁 C：指定當量比的配方


def _setup() -> dict:
    return {
        "nameA": "環氧基", "nameB": "胺基", "totalMass": 100.0,
        "components": [
            {"id": "a", "name": "A", "side": "A", "isPolymer": False, "mass": 70.0, "molarMass": 340.0, "groupsPerMolecule": 2},
            {"id": "b", "name": "B", "side": "B", "isPolymer": False, "mass": 30.0, "molarMass": 100.0, "groupsPerMolecule": 3},
        ],
    }  # fmt: skip


def test_at_ratios_same_as_scan_points() -> None:
    from moleform_core import layer1 as l1

    setup = _setup()
    code, body = e.handle_crosslink_layer1_at_ratios({"setup": setup, "ratios": [0.5, 1.0, 1.4]})
    assert code == 200 and len(body["setups"]) == 3
    t = l1.group_totals(setup)
    assert body["currentRatio"] == pytest.approx(t["nB"] / t["nA"])
    # 調整後的當量比就是要求的當量比；A 側不變、B 側成分乘同一個係數
    for r, s in zip([0.5, 1.0, 1.4], body["setups"]):
        tt = l1.group_totals(s)
        assert tt["nB"] / tt["nA"] == pytest.approx(r, rel=1e-12)
        assert s["components"][0]["mass"] == 70.0
    assert body["setups"][1] == l1.setup_at_ratio(setup, 1.0)


def test_at_ratios_bad_requests() -> None:
    assert e.handle_crosslink_layer1_at_ratios({"setup": _setup(), "ratios": []})[0] == 400
    assert e.handle_crosslink_layer1_at_ratios({"setup": _setup(), "ratios": [0]})[0] == 400
    assert e.handle_crosslink_layer1_at_ratios({"setup": _setup()})[0] == 400
    one_side = _setup()
    one_side["components"][1]["side"] = "A"
    assert e.handle_crosslink_layer1_at_ratios({"setup": one_side, "ratios": [1.0]})[0] == 400
