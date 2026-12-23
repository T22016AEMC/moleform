"""任務 P8-36：溶液黏度（依結構、分子量與固含量，25 °C）。
只檢查程式有沒有照公式算對（D17）；預期值是任務卡的手算數字；只用公開代表結構（D75）。"""

from __future__ import annotations

import importlib.util
import math
import os

import pytest

import moleform_engine as eng
from moleform_core import method_catalog as mc
from moleform_core import solvents as sv
from moleform_core import viscosity as v

PMMA = "*CC(*)(C)C(=O)OC"
PHENOXY = "*Oc1ccc(C(C)(C)c2ccc(OCC(O)C*)cc2)cc1"
PPC = "*OC(C)COC(*)=O"
PGMEA = "COCC(C)OC(C)=O"
ANISOLE = "COc1ccccc1"
TOLUENE = "Cc1ccccc1"


def _approx(x: float) -> object:
    return pytest.approx(x, rel=1e-3)


# ---------- 預期結果（任務卡）----------


def test_intrinsic_viscosity_cases() -> None:
    assert v.intrinsic_viscosity(0.0587, 200_000)["value"] == _approx(44.181)
    assert v.intrinsic_viscosity(0.1567, 3_500)["value"] == _approx(10.289)
    assert v.intrinsic_viscosity(0.0587, 10_000)["value"] == _approx(5.870)
    r = v.intrinsic_viscosity(0.0587, 200_000)
    assert r["a"] == 0.7
    assert r["mcr"] == _approx((13 / 0.0587) ** 2)
    assert r["value"] == max(r["theta"], r["good"])


def test_solution_eta_cases() -> None:
    a = v.solution_eta(0.92, [(0.12, 59.550, 1.17)])
    assert (a["x"], a["phi"], a["eta"]) == (_approx(7.1460), _approx(0.10256), _approx(48.88))
    b = v.solution_eta(0.40, [(0.37, 9.2705, 1.19)])
    assert (b["x"], b["phi"], b["eta"]) == (_approx(3.4301), _approx(0.31092), _approx(9.097))
    c = v.solution_eta(0.40, [(0.25, 9.2705, 1.19), (0.12, 2.0833, 1.20)])
    assert (c["x"], c["phi"], c["eta"]) == (_approx(2.5676), _approx(0.31008), _approx(5.655))


def test_engine_k_theta() -> None:
    assert v.compute_theta(PMMA)["quantities"]["kTheta"]["value"] == pytest.approx(0.05867, abs=5e-6)
    assert v.compute_theta(PHENOXY)["quantities"]["kTheta"]["value"] == pytest.approx(0.15666, abs=5e-6)


def test_literature_recalculation() -> None:
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "p8_36_solution_viscosity_check.py")
    spec = importlib.util.spec_from_file_location("p8_36_check", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = mod.recompute()
    assert res["n"] == 65 and len(res["rows"]) == 69
    assert res["geoMean"] == pytest.approx(1.35, abs=0.005)
    assert res["within"] == 64
    assert res["max"] == pytest.approx(3.03, abs=0.005)
    assert len(res["notCounted"]) == 4


def test_pgmea_viscosity_is_the_new_literature_value() -> None:
    q = v.solvent_viscosity({"smiles": PGMEA}, 25.0)["atTemperature"]
    assert q["value"] == 1.1 and q["status"] == "literature"


def test_new_solvent_rows() -> None:
    table = sv.load_solvents()
    for sid, val, t in (("pgmea", 1.1, 25.0), ("pgme", 1.7, 25.0), ("cyclopentanone", 1.084, 25.0), ("mibk", 0.58, 20.0), ("ethyl_lactate", 2.78, 25.0)):
        rows = [r for r in table[sid].values["viscosity"] if r.temperature_c == t]
        assert len(rows) == 1 and rows[0].value == val and rows[0].review_status == "pending" and rows[0].source_type == "book"
    assert [r.value for r in table["pgme"].values["viscosity"] if r.temperature_c == 20.0] == [1.81]  # 既有列保留
    assert table["pgme"].pick("viscosity").value == 1.7  # 最接近 25 °C 的新列
    assert "viscosity" not in table["2_heptanone"].values  # 沒找到可引用的值，維持 Joback


# ---------- 引擎端點邏輯 ----------


def _req(solids: list[dict], solvents: list[dict]) -> dict:
    return {"temperatureC": 25, "solvents": solvents, "solids": solids}


PMMA_SOLID = {"name": "PMMA 樹脂", "smiles": PMMA, "molarMass": 200_000, "massG": 30.0, "density": 1.17}
PGMEA_SOLVENT = {"smiles": PGMEA, "massG": 70.0, "density": 0.969, "name": "PGMEA"}


def test_solution_matches_hand_calculation() -> None:
    out = v.compute_viscosity(_req([PMMA_SOLID], [PGMEA_SOLVENT]))["solution"]
    assert out["status"] == "ok"
    volume = 30.0 / 1.17 + 70.0 / 0.969
    c = 30.0 / volume
    kt = v.compute_theta(PMMA)["quantities"]["kTheta"]["value"]
    inh = v.intrinsic_viscosity(kt, 200_000)["value"]
    ref = v.solution_eta(1.1, [(c, inh, 1.17)])
    q = out["viscosity"]
    assert q["value"] == pytest.approx(ref["eta"], rel=1e-9) and q["unit"] == "mPa·s" and q["status"] == "predicted"
    # 任務 P8-41：範圍倍數 F ＝ exp√[(ln 1.1)² ＋ (ln 2.5)²]（單一溶劑資料表文獻值 f ＝ 1.0；有其餘固體）
    f = math.exp(math.sqrt(math.log(1.1) ** 2 + math.log(2.5) ** 2))
    assert q["factor"] == pytest.approx(f)
    assert q["low"] == pytest.approx(ref["eta"] / f) and q["high"] == pytest.approx(ref["eta"] * f)
    assert out["x"] == pytest.approx(ref["x"]) and out["phi"] == pytest.approx(ref["phi"]) and out["etaS"] == 1.1
    assert out["components"][0]["intrinsic"] == pytest.approx(inh) and out["components"][0]["a"] == 0.7
    assert q["methodId"] == "viscosity.solution" == mc.method_id("solution_viscosity", "estimate")


def test_non_polymer_solid_uses_einstein_and_needs_no_structure() -> None:
    solids = [PMMA_SOLID, {"name": "交聯劑", "smiles": "", "massG": 3.0, "density": 1.2}, {"name": "起始劑", "smiles": "CC(=O)c1ccccc1", "massG": 1.0, "density": 1.1}]
    out = v.compute_viscosity(_req(solids, [PGMEA_SOLVENT]))["solution"]
    rows = {r["name"]: r for r in out["components"]}
    assert rows["交聯劑"]["intrinsic"] == pytest.approx(2.5 / 1.2) and rows["起始劑"]["intrinsic"] == pytest.approx(2.5 / 1.1)
    assert out["status"] == "ok"


def test_mark_houwink_override_and_other_solids_unchanged() -> None:
    base = v.compute_viscosity(_req([PMMA_SOLID], [PGMEA_SOLVENT]))["solution"]
    mh = {**PMMA_SOLID, "markHouwink": {"K": 0.01, "a": 0.7}}
    out = v.compute_viscosity(_req([mh], [PGMEA_SOLVENT]))["solution"]
    assert out["components"][0]["intrinsic"] == pytest.approx(0.01 * 200_000**0.7)
    assert out["viscosity"]["value"] != base["viscosity"]["value"]


def test_mixed_solvent_uses_grunberg_nissan_eta_s() -> None:
    solvents = [PGMEA_SOLVENT, {"smiles": ANISOLE, "massG": 30.0, "density": 0.995, "name": "苯甲醚"}]
    full = v.compute_viscosity(_req([PMMA_SOLID], solvents))
    assert full["solution"]["etaS"] == pytest.approx(full["mixture"]["viscosity"]["value"])
    assert full["solution"]["status"] == "ok"


def test_no_solvent_gives_no_solution() -> None:
    out = v.compute_viscosity({"temperatureC": 25, "solvents": [], "solids": [PMMA_SOLID]})
    assert "solution" not in out
    assert "solution" not in v.compute_viscosity({"temperatureC": 25, "solvents": [PGMEA_SOLVENT]})


def test_missing_reasons_are_stated() -> None:
    no_mw = {k: x for k, x in PMMA_SOLID.items() if k != "molarMass"}
    out = v.compute_viscosity(_req([no_mw], [PGMEA_SOLVENT]))["solution"]
    assert out["status"] == "missing" and out["viscosity"]["value"] is None and "請在「PMMA 樹脂」填分子量" in out["reason"]
    no_density = {k: x for k, x in PMMA_SOLID.items() if k != "density"}
    assert "「PMMA 樹脂」缺密度" in v.compute_viscosity(_req([no_density], [PGMEA_SOLVENT]))["solution"]["reason"]
    no_mass = {**PMMA_SOLID, "massG": None}
    assert "「PMMA 樹脂」缺用量" in v.compute_viscosity(_req([no_mass], [PGMEA_SOLVENT]))["solution"]["reason"]
    assert "溶劑「PGMEA」缺密度" in v.compute_viscosity(_req([PMMA_SOLID], [{k: x for k, x in PGMEA_SOLVENT.items() if k != "density"}]))["solution"]["reason"]
    both = v.compute_viscosity(_req([no_mw, {**PMMA_SOLID, "name": "B", "density": None}], [PGMEA_SOLVENT]))["solution"]["reason"]
    assert "填分子量" in both and "「B」缺密度" in both


def test_warnings() -> None:
    # φ > 0.6：固含量很高
    high = v.compute_viscosity(_req([{**PMMA_SOLID, "massG": 90.0}], [{**PGMEA_SOLVENT, "massG": 10.0}]))["solution"]
    assert high["phi"] > 0.6 and "固含量很高，為外插值" in high["warnings"]
    low = v.compute_viscosity(_req([{**PMMA_SOLID, "massG": 5.0}], [PGMEA_SOLVENT]))["solution"]
    assert low["phi"] < 0.6 and "固含量很高，為外插值" not in low["warnings"]
    # 含碳酸酯（連接點跨過碳酸酯）
    ppc = v.compute_viscosity(_req([{**PMMA_SOLID, "smiles": PPC, "molarMass": 40_000}], [{"smiles": "CC(C)=O", "massG": 70.0, "density": 0.79, "name": "丙酮"}]))["solution"]
    assert "含碳酸酯的樹脂可能明顯高估" in ppc["warnings"]
    assert "含碳酸酯的樹脂可能明顯高估" not in v.compute_viscosity(_req([PMMA_SOLID], [PGMEA_SOLVENT]))["solution"]["warnings"]
    # 溶解性判定為不溶（RED ≥ 1）：PMMA 在水中
    water = v.compute_viscosity(_req([PMMA_SOLID], [{"smiles": "O", "massG": 70.0, "density": 1.0, "name": "水"}]))["solution"]
    assert "此溶劑可能溶不了這個樹脂，數值僅供參考" in water["warnings"]
    nmp = v.compute_viscosity(_req([PMMA_SOLID], [{"smiles": "CN1CCCC1=O", "massG": 70.0, "density": 1.03, "name": "NMP"}]))["solution"]  # 溶解性判定為可溶（RED 0.69）
    assert nmp["components"][0]["solubility"].startswith("可能可溶（參考）") and "此溶劑可能溶不了這個樹脂，數值僅供參考" not in nmp["warnings"]


def test_has_carbonate() -> None:
    assert v.has_carbonate(PPC)
    assert v.has_carbonate("*Oc1ccc(C(C)(C)c2ccc(OC(=O)O*)cc2)cc1")
    assert not v.has_carbonate(PMMA)
    assert not v.has_carbonate(PHENOXY)


def test_http_endpoint_returns_solution() -> None:
    status, body = eng.handle_viscosity(_req([PMMA_SOLID], [PGMEA_SOLVENT]))
    assert status == 200 and body["solution"]["viscosity"]["value"] > 0
    status, body = eng.handle_viscosity({"temperatureC": 25, "solvents": [PGMEA_SOLVENT], "solids": "x"})
    assert status == 400
