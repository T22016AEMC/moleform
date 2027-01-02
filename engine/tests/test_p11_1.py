"""任務 P11-1：塗佈預測。檢查程式有沒有照公式算，並用公開案例核對判斷（D17、D75：只用公開代表結構）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import coating as ct

PS = "*CC(*)c1ccccc1"
PMMA = "*CC(*)(C)C(=O)OC"
PVA = "*CC(*)O"
PGMEA = "COCC(C)OC(C)=O"


def call(smiles: str, sub: str, film_nm: float = 100, item: dict | None = None, **extra) -> dict:
    status, body = eng.handle_coating({"components": [{"name": "樹脂", "smiles": smiles, "zone": "solid", "massG": None, "density": 1.1}], "substrates": [{"id": sub, **(item or {})}], "filmNm": film_nm, **extra})
    assert status == 200, body
    return body["substrates"][0]


# ---------------- 底材表面能


@pytest.mark.parametrize(
    "sid,gd,gp",
    [
        ("si", 38.7, 37.3), ("si+hmds", 24.1, 5.0), ("si_bare", 39.3, 1.1), ("sio2", 38.7, 34.4), ("sio2+hmds", 24.1, 5.0), ("teos", 38.6, 30.3), ("teos+hmds", 25.6, 3.8),
        ("sin", 35.4, 29.0), ("sin+hmds", 32.0, 6.0), ("al2o3", 43.0, 16.3), ("al2o3+hmds", 27.4, 5.3), ("tio2", 41.5, 3.6), ("sio", 34.2, 21.7), ("tin_air", 34.3, 8.6), ("tin+hmds", 30.5, 11.0),
        ("co", 36.8, 33.5), ("w_air", 36.8, 17.6), ("cu_air", 36.8, 6.0),
    ],
)  # fmt: skip
def test_default_surface_energy(sid: str, gd: float, gp: float):
    d, p = ct.surface_of(ct.load_substrates()[sid])
    assert d == pytest.approx(gd, abs=0.06)
    assert p == pytest.approx(gp, abs=0.06)


def test_table_rules():
    rows = ct.load_substrates()
    assert ct.surface_of(rows["custom"]) is None
    for s in rows.values():
        if s.hmds:  # 金屬、去氧化層的矽、有機底層不會加 HMDS；TiN 例外（使用者 2026-12-30）
            assert s.base_id in {"si", "sio2", "teos", "siox", "sio", "sin", "sin_pecvd", "al2o3", "tin"}
        if s.basis != "none":
            assert s.source


def test_angle_formulas_round_trip():
    """由 (γd, γp) 用 Owens–Wendt 算出兩個接觸角，再反算回來。"""
    d, p = 30.0, 12.0
    di = math.degrees(math.acos(2 * math.sqrt(d * ct.DIIODO_GAMMA) / ct.DIIODO_GAMMA - 1))
    w = math.degrees(math.acos(2 * (math.sqrt(d * 21.8) + math.sqrt(p * 51.0)) / 72.8 - 1))
    gd = ct.gamma_d_from_diiodo(di)
    assert gd == pytest.approx(d)
    assert ct.gamma_p_from_water(w, gd) == pytest.approx(p)
    assert ct.gamma_p_from_water(150, 40) == 0  # 根號內為負取 0


def test_user_angles_override_and_must_be_paired():
    r = call(PS, "custom", item={"waterDeg": 18.44, "diiodoDeg": 41.77})
    assert r["surface"]["basis"] == "user"
    assert r["surface"]["gammaD"] == pytest.approx(38.7, abs=0.06)
    assert eng.handle_coating({"components": [{"smiles": PS, "zone": "solid", "density": 1.1}], "substrates": [{"id": "si", "waterDeg": 20}]})[0] == 400


# ---------------- 回縮與針孔


@pytest.mark.parametrize(
    "smiles,sub,film_nm,layer,state",
    [
        (PS, "sio2", 4, 191, "unstable"),  # arXiv 0805.4336：厚氧化層上會自己破
        (PS, "si", 2, 1.7, "unstable"), (PS, "si", 5, 1.7, "metastable"),  # 同上：1.7 nm 氧化層，臨界約 3 nm
        (PS, "si", 3, 2.4, "unstable"), (PS, "si", 6, 2.4, "metastable"),  # 2.4 nm 氧化層，臨界約 4 nm
        (PS, "si", 50, None, "metastable"),
        (PMMA, "sio2", 50, 100, "stable"), (PMMA, "si", 50, 2, "stable"), (PMMA, "sio2", 100, 1000, "stable"),
        (PS, "si+hmds", 50, None, "metastable"), (PMMA, "si+hmds", 50, None, "metastable"),
        (PVA, "si", 30, 2, "metastable"),  # 實驗穩定，算法偏保守
    ],
)  # fmt: skip
def test_film_stability_public_cases(smiles, sub, film_nm, layer, state):
    r = call(smiles, sub, film_nm, {} if layer is None else {"layerNm": layer})
    assert r["stability"]["state"] == state


def test_stability_not_for_metals_and_missing_index():
    assert call(PS, "cu_air")["stability"] is None
    assert "折射率" in call(PS, "sioch")["stability"]["reason"]
    assert call(PS, "sioch", item={"refractiveIndex": 1.42})["stability"]["state"] == "unstable"


def test_hamaker_symmetry_and_sign():
    assert ct.hamaker(1.6, 2.6, 1.6, 2.6) == pytest.approx(0, abs=1e-30)  # 膜與底材相同：沒有作用
    assert ct.hamaker(1.46, 3.9, 1.6, 2.6) > 0 > ct.hamaker(3.42, 11.7, 1.6, 2.6)
    # 沒有表層與表層厚度很大時，二階導數等於單層的 −A/(2πh⁴)（密度 0：不含重力）
    a = 1.5e-20
    assert ct.curvature(10, [(a, None)], 0) == pytest.approx(-a / (2 * math.pi * 1e-32))
    assert ct.curvature(10, [(a, 1e6), (-2e-19, None)], 0) == pytest.approx(-a / (2 * math.pi * 1e-32), rel=1e-6)


# ---------------- 附著


def test_adhesion_ps_hmds_direction():
    """HMDS 使乾燥附著變小、水中附著變大（PBOCSt 與 PS 的公開結果方向）。"""
    ox, hm = call(PS, "si")["adhesion"], call(PS, "si+hmds")["adhesion"]
    assert ox["dry"] == pytest.approx(103.4, abs=0.1)
    assert hm["dry"] == pytest.approx(68.7, abs=0.1)
    assert ox["inWater"] == pytest.approx(13.4, abs=0.1)
    assert hm["inWater"] == pytest.approx(46.5, abs=0.1)


def test_work_in_water_identity():
    f, s = (34.5, 6.1), (24.1, 5.0)
    # W水中 ＝ W乾 ＋ 2γ水 − W(膜,水) − W(底,水)
    w = ct.WATER
    assert ct.work_in_water(f, s) == pytest.approx(ct.work_of_adhesion(f, s) + 2 * sum(w) - ct.work_of_adhesion(f, w) - ct.work_of_adhesion(s, w))


# ---------------- 鋪展


def solution(subs: list[dict], **extra) -> dict:
    status, body = eng.handle_coating({"components": [
        {"name": "PMMA", "smiles": PMMA, "zone": "solid", "massG": 10, "density": 1.18},
        {"name": "PGMEA", "smiles": PGMEA, "zone": "liquid", "massG": 90, "density": 0.967}], "substrates": subs, **extra})  # fmt: skip
    assert status == 200, body
    return body


def test_spreading_and_film_composition():
    b = solution([{"id": "si"}, {"id": "si+hmds"}])
    assert b["film"]["gamma"] == pytest.approx(41.1, abs=0.05)  # 溶劑不留在膜裡
    assert b["film"]["gammaP"] == pytest.approx(11.5, abs=0.05)
    assert b["solution"]["gamma"] == pytest.approx(28.6, abs=0.05)
    si, hm = b["substrates"]
    assert si["spreading"]["state"] == "full" and si["spreading"]["theta"] == 0
    assert hm["spreading"]["state"] == "partial"
    assert hm["spreading"]["theta"] == pytest.approx(8.6, abs=0.2)


def test_measured_solution_angle_and_gamma():
    b = solution([{"id": "si+hmds", "solutionDeg": 20}, {"id": "si", "solutionDeg": 5}, {"id": "sio2+hmds", "solutionDeg": 0}, {"id": "custom", "solutionDeg": 95}], solutionGamma=26)
    s = [x["spreading"] for x in b["substrates"]]
    assert b["solution"]["gamma"] == pytest.approx(26)
    assert b["solution"]["gammaP"] / b["solution"]["gamma"] == pytest.approx(solution([{"id": "si"}])["solution"]["gammaP"] / solution([{"id": "si"}])["solution"]["gamma"])
    assert s[0]["measured"] and s[0]["theta"] == 20
    assert s[1]["ratio"] is None  # 理論已完全鋪展：不算比例
    assert s[2]["state"] == "full" and s[2]["ratio"] is None
    assert s[3]["state"] == "none" and s[3]["theoryTheta"] is None


def test_measured_ratio():
    s = solution([{"id": "si+hmds", "solutionDeg": 20}])["substrates"][0]["spreading"]
    t = solution([{"id": "si+hmds"}])["substrates"][0]["spreading"]
    assert s["ratio"] == pytest.approx((1 + math.cos(math.radians(20))) / (1 + t["cosTheta"]))


def test_no_solvent_no_spreading_and_volatile_leaves_film():
    assert call(PS, "si")["spreading"] is None
    status, b = eng.handle_coating({"components": [
        {"name": "PMMA", "smiles": PMMA, "zone": "solid", "massG": 10, "density": 1.18},
        {"name": "PS", "smiles": PS, "zone": "solid", "massG": 10, "density": 1.05, "volatile": True}], "substrates": [{"id": "si"}]})  # fmt: skip
    assert status == 200
    assert b["film"]["gamma"] == pytest.approx(41.1, abs=0.05)


def test_bake_below_tg():
    assert solution([{"id": "si"}], bakeC=90, filmTgC=105)["bake"]["flows"] is False
    assert solution([{"id": "si"}], bakeC=110, filmTgC=105)["bake"]["flows"] is True
    assert solution([{"id": "si"}], bakeC=110)["bake"] is None
    # 任務 P11-4：有成分沒算進配方 Tg → Tg 只是上限；低於上限不下結論，高於上限照樣是會流動
    assert solution([{"id": "si"}], bakeC=90, filmTgC=105, filmTgUpperOnly=True)["bake"]["flows"] is None
    assert solution([{"id": "si"}], bakeC=110, filmTgC=105, filmTgUpperOnly=True)["bake"]["flows"] is True


# ---------------- 缺值與格式


def test_missing_data_has_reason():
    r = call(PS, "gaas")
    for k in ("surface", "stability", "adhesion"):
        assert "接觸角" in r[k]["reason"]
    status, b = eng.handle_coating({"components": [
        {"name": "PMMA", "smiles": PMMA, "zone": "solid", "massG": None, "density": 1.18},
        {"name": "PGMEA", "smiles": PGMEA, "zone": "liquid", "massG": 90, "density": 0.967}], "substrates": [{"id": "si"}]})  # fmt: skip
    assert status == 200
    assert "缺用量" in b["filmReason"]
    assert "缺用量" in b["substrates"][0]["spreading"]["reason"]
    assert b["substrates"][0]["surface"]["gamma"] == pytest.approx(76.0, abs=0.1)  # 底材表面能照樣顯示


@pytest.mark.parametrize("body", [None, {}, {"components": [], "substrates": [{"id": "si"}]}, {"components": [{"smiles": PS, "zone": "solid", "density": 1}], "substrates": []},
                                  {"components": [{"smiles": PS, "zone": "solid", "density": 1}], "substrates": [{"id": "no"}]},
                                  {"components": [{"smiles": PS, "zone": "solid", "density": 1}], "substrates": [{"id": "si"}], "filmNm": -1}])  # fmt: skip
def test_bad_requests(body):
    assert eng.handle_coating(body)[0] == 400


def test_polar_fraction_rule():
    """極性比例的換算：水 0.70（書 51.0/72.8）、甲苯約 0。"""
    assert ct.polar_fraction_from_hsp(15.5, 16.0, 42.3) == pytest.approx(0.72, abs=0.01)
    assert ct.polar_fraction_from_hsp(18.0, 1.4, 2.0) < 0.001
