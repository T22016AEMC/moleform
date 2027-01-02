"""任務 P8-30：共聚物的介電常數 ε 與 HSP ＝ 各單元先各自當均聚物成分算，再依體積分率 φᵢ ∝ xᵢ·Vm,ᵢ 合併
（ε：Clausius–Mossotti；HSP 三分量：線性）。只檢查程式有沒有照規則算對（D17）；只用公開代表結構（D75）。
依賴 3D 描述值的數字（Linux 與 Windows 有些微差異）不釘死，只檢查來源、量級、單調與落在兩端之間。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import component_density as cd
from moleform_core import method_resolve as mr
from moleform_core import property_methods as pm
from moleform_core.vw import compute_vdw_volume

ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23"  # 苊烯單元：書的極化基團缺 → ε 新方法；HSP 走 SP2008
MMA = "[*:1]CC([*:2])(C)C(=O)OC"  # 書的 ε（式 11.8）；HSP 書 Table 7.8 文獻值
PS = "[*:1]CC([*:2])c1ccccc1"  # 書的 ε；HSP 書 Table 7.8 文獻值


def _units(pairs: list[tuple[str, float]], basis: str = "mol") -> dict:
    return {"smiles": pairs[0][0], "units": [{"smiles": s, "fraction": f} for s, f in pairs], "fractionBasis": basis}


def _eps(spec: dict) -> dict:
    code, body = eng.handle_dielectric(spec)
    assert code == 200, body
    return body


def _hsp(spec: dict) -> dict:
    code, body = eng.handle_hsp(spec)
    assert code == 200, body
    return body


def _cm(eps: list[float], phi: list[float]) -> float:
    f = sum(p * (e - 1) / (e + 2) for p, e in zip(phi, eps))
    return (1 + 2 * f) / (1 - f)


# ---------- 介電常數 ----------


def test_epsilon_is_clausius_mossotti_of_unit_homopolymers() -> None:
    spec = _units([(ACE, 30), (MMA, 70)])
    body = _eps(spec)
    q = body["quantities"]["epsilon"]
    units = [mr.resolve_epsilon({"smiles": s}) for s in (ACE, MMA)]
    vols = cd.copolymer_unit_volumes({}, [(ACE, 0.3), (MMA, 0.7)], "共聚物")
    assert vols["ok"]
    phi = [u["phi"] for u in vols["units"]]
    assert sum(phi) == pytest.approx(1, abs=1e-12)
    assert q["value"] == pytest.approx(_cm([u["value"] for u in units], phi), rel=1e-12)
    assert body["epsilonMethod"] == "copolymerCM" and q["methodId"] == "epsilon.copolymer_cm"
    assert [x["method"] for x in units] == ["newMethod", "literature"]  # 單元各走自己的方法（均聚物的順序；任務 P11-5：MMA 有公開文獻值）
    # 說明欄：卡片指定的句子，列出各單元的 ε 與使用的方法
    note = body["epsilonNote"]
    assert note.startswith("共聚物：各單元分別算 ε，再依體積分率以 Clausius–Mossotti 合併")
    assert "單元 1" in note and "單元 2" in note and "新方法" in note and "文獻值" in note
    # 量級（不釘死 3D 描述值）：MMA 單元用文獻值 4.5 之後約 3.8
    assert 3.5 <= q["value"] <= 4.1
    assert 0.3 < phi[0] < 0.5  # 苊烯單元體積分率約 0.39


def test_epsilon_ends_connect_to_homopolymers_and_curve_is_monotone() -> None:
    # 兩個單元都用書的方法（不依賴 3D 描述值的 ε；Vm 的 3D 差異在 1 % 時 < 門檻）：1 % 與 99 % 與均聚物相差小於 ± 與 5 %
    homo_ps = _eps({"smiles": PS})["quantities"]["epsilon"]["value"]
    homo_mma = _eps({"smiles": MMA})["quantities"]["epsilon"]["value"]
    low = _eps(_units([(PS, 1), (MMA, 99)]))["quantities"]["epsilon"]["value"]
    high = _eps(_units([(PS, 99), (MMA, 1)]))["quantities"]["epsilon"]["value"]
    assert abs(low - homo_mma) < 0.05 * homo_mma
    assert abs(high - homo_ps) < 0.05 * homo_ps
    values = [homo_mma] + [_eps(_units([(PS, p), (MMA, 100 - p)]))["quantities"]["epsilon"]["value"] for p in range(10, 100, 10)] + [homo_ps]
    sign = 1 if homo_ps > homo_mma else -1
    assert all(sign * (b - a) > 0 for a, b in zip(values, values[1:])), values
    # 含新方法單元的組合：單調、在兩端之間（ε 的兩端 2.90 與 3.14，中間不超出）
    homo_ace = _eps({"smiles": ACE})["quantities"]["epsilon"]
    assert homo_ace["methodId"] == "epsilon.descriptor_polymer"
    ends = sorted([homo_ace["value"], homo_mma])
    mid = [_eps(_units([(ACE, p), (MMA, 100 - p)]))["quantities"]["epsilon"]["value"] for p in range(1, 100, 11)]
    assert all(ends[0] - 1e-9 <= v <= ends[1] + 1e-9 for v in mid), (ends, mid)


def test_epsilon_wt_basis_converts_to_mole_fraction_first() -> None:
    mol = _eps(_units([(PS, 30), (MMA, 70)], "mol"))["quantities"]["epsilon"]["value"]
    mass = [30 * 104.15, 70 * 100.12]  # 不用精確質量：改用同一組成的 wt% 對照，只檢查換算後與 mol 同向且值在兩端之間
    wt = _eps(_units([(PS, mass[0] / sum(mass) * 100), (MMA, mass[1] / sum(mass) * 100)], "wt"))["quantities"]["epsilon"]["value"]
    assert mol == pytest.approx(wt, rel=1e-3)


def test_epsilon_uncertainty_first_order_propagation() -> None:
    eps = [3.0, 4.0]
    unc = [0.2, 0.5]

    def fake(spec: dict) -> dict:
        i = 0 if spec["smiles"] == PS else 1
        return {"value": eps[i], "unit": "", "method": "book", "uncertainty": {"value": unc[i], "unit": "", "n": 4, "basis": "測試"}}

    real = mr.resolve_epsilon
    mr.resolve_epsilon = lambda spec: real(spec) if "units" in spec else fake(spec)  # type: ignore[assignment]
    try:
        r = real(_units([(PS, 50), (MMA, 50)]))
    finally:
        mr.resolve_epsilon = real
    vols = cd.copolymer_unit_volumes({}, [(PS, 0.5), (MMA, 0.5)], "共聚物")
    phi = [u["phi"] for u in vols["units"]]
    f = sum(p * (e - 1) / (e + 2) for p, e in zip(phi, eps))
    sf = math.sqrt(sum((p * s * 3 / (e + 2) ** 2) ** 2 for p, e, s in zip(phi, eps, unc)))
    assert r["value"] == pytest.approx(_cm(eps, phi), rel=1e-12)
    assert r["uncertainty"]["value"] == pytest.approx(3 / (1 - f) ** 2 * sf, rel=1e-12)
    # 數值微分核對一階傳遞（兩個單元的 ε 各自 ± 一個誤差，取平方和開根號）
    h = 1e-6
    d = [(_cm([eps[0] + h, eps[1]], phi) - _cm([eps[0] - h, eps[1]], phi)) / (2 * h), (_cm([eps[0], eps[1] + h], phi) - _cm([eps[0], eps[1] - h], phi)) / (2 * h)]
    assert r["uncertainty"]["value"] == pytest.approx(math.sqrt(sum((a * s) ** 2 for a, s in zip(d, unc))), rel=1e-5)


def test_epsilon_missing_unit_names_the_unit() -> None:
    real = mr.resolve_epsilon

    def fake(spec: dict) -> dict:
        if "units" not in spec and spec["smiles"] == MMA:
            return {"value": None, "unit": "", "status": "missing", "method": None, "reason": "測試：這個單元算不出"}
        return real(spec)

    mr.resolve_epsilon = fake  # type: ignore[assignment]
    try:
        r = real(_units([(PS, 50), (MMA, 50)]))
    finally:
        mr.resolve_epsilon = real
    assert r["value"] is None and r["status"] == "missing"
    assert "單元 2" in r["reason"] and MMA in r["reason"] and "測試：這個單元算不出" in r["reason"]


def test_homopolymer_and_small_molecule_epsilon_unchanged() -> None:
    mma = _eps({"smiles": MMA})
    assert mma["epsilonMethod"] == "literature" and mma["quantities"]["epsilon"]["value"] == 4.5  # 任務 P11-5
    ema = _eps({"smiles": "[*:1]CC([*:2])(C)C(=O)OCC"})  # 沒有文獻值的仍用書
    assert ema["epsilonMethod"] == "book" and ema["quantities"]["epsilon"]["value"] == pytest.approx(3.009013978005562, rel=1e-12)
    ch = _eps({"smiles": "O=C1CCCCC1"})
    assert ch["epsilonMethod"] == "literature"
    one = _eps({"smiles": MMA, "units": [{"smiles": MMA, "fraction": 100}]})  # 只有一個單元＝均聚物
    assert one["quantities"]["epsilon"]["value"] == pytest.approx(mma["quantities"]["epsilon"]["value"], rel=1e-12)


def test_mixture_dielectric_reads_the_same_copolymer_epsilon() -> None:
    spec = _units([(ACE, 30), (MMA, 70)])
    single = _eps(spec)["quantities"]["epsilon"]["value"]
    code, body = eng.handle_mixture_dielectric({"basis": "volume", "components": [{"name": "共聚物", "phi": 1, **spec}]})
    assert code == 200, body
    assert body["components"][0]["epsilon"] == pytest.approx(single, rel=1e-12)


# ---------- 單元的莫耳體積（φ） ----------


def test_unit_volumes_follow_density_path_with_user_k_and_name() -> None:
    parts = [(PS, 0.5), (MMA, 0.5)]
    k = 0.66
    vols = cd.copolymer_unit_volumes({"packingK": k}, parts, "共聚物")
    assert vols["ok"]
    for u, (s, _x) in zip(vols["units"], parts):
        assert u["source"] == "userK"
        assert u["vm"] == pytest.approx(compute_vdw_volume(s)["vw"] / k, rel=1e-12)
    # 與成分密度那條路徑（共聚物）的總莫耳體積一致：Σx·Vm
    dens = cd.resolve_component_density({"units": [{"smiles": s, "fraction": 50} for s, _ in parts], "packingK": k}, "共聚物")
    assert sum(u["x"] * u["vm"] for u in vols["units"]) == pytest.approx(dens["vm"], rel=1e-12)
    # 沒有 k：新方法的單元莫耳體積（與 predict_unit 同一值）
    plain = cd.copolymer_unit_volumes({}, parts, "共聚物")
    assert [u["source"] for u in plain["units"]] == ["newMethod", "newMethod"]
    assert plain["units"][0]["vm"] == pytest.approx(pm.predict_unit(PS)["vm"], rel=1e-9)
    # 請求帶 packingK 時，體積分率不同於沒帶（ε 隨之改變）
    a = _eps(_units([(ACE, 30), (MMA, 70)]))["quantities"]["epsilon"]["value"]
    b = _eps({**_units([(ACE, 30), (MMA, 70)]), "packingK": 0.5})["quantities"]["epsilon"]["value"]
    assert a != b
    # 只有共聚物帶 name／packingK 才進引擎；均聚物請求帶了也不影響
    h = _eps({"smiles": MMA, "packingK": 0.5, "name": "x"})["quantities"]["epsilon"]["value"]
    assert h == pytest.approx(_eps({"smiles": MMA})["quantities"]["epsilon"]["value"], rel=1e-12)


def test_unit_volume_missing_names_the_unit() -> None:
    bad = {"density": None, "source": None, "reason": "測試：莫耳體積算不出"}
    real = cd.resolve_component_density

    def fake(c: dict, label: str) -> dict:
        return bad if c.get("smiles") == MMA else real(c, label)

    cd.resolve_component_density = fake  # type: ignore[assignment]
    try:
        r = mr.resolve_epsilon(_units([(PS, 50), (MMA, 50)]))
        h = mr.resolve_hsp(PS, _units([(PS, 50), (MMA, 50)]))
    finally:
        cd.resolve_component_density = real
    assert r["value"] is None and "單元 2" in r["reason"] and "莫耳體積" in r["reason"]
    assert h["status"] == "missing" and all(v["value"] is None for v in h["quantities"].values()) and "單元 2" in h["reasons"]["deltaD"]


# ---------- HSP ----------


def test_hsp_components_are_volume_fraction_linear_mix_of_unit_homopolymers() -> None:
    spec = _units([(ACE, 30), (MMA, 70)])
    body = _hsp(spec)
    assert body["method"] == "copolymerUnits" and body["methodId"] == "hsp.copolymer_units" and body["status"] == "ok"
    ha = mr.resolve_hsp(ACE, {"smiles": ACE})
    hm = mr.resolve_hsp(MMA, {"smiles": MMA})
    assert (ha["method"], hm["method"]) == ("sp2008", "table7.8")  # 各單元走均聚物的順序
    vols = cd.copolymer_unit_volumes({}, [(ACE, 0.3), (MMA, 0.7)], "共聚物")
    phi = [u["phi"] for u in vols["units"]]
    for k in ("deltaD", "deltaP", "deltaH"):
        expected = phi[0] * ha["quantities"][k]["value"] + phi[1] * hm["quantities"][k]["value"]
        assert body["quantities"][k]["value"] == pytest.approx(expected, rel=1e-12), k
    d, p, h = (body["quantities"][k]["value"] for k in ("deltaD", "deltaP", "deltaH"))
    assert body["quantities"]["delta"]["value"] == pytest.approx(math.sqrt(d * d + p * p + h * h), rel=1e-12)
    # 配方③的組成：δD 落在兩個均聚物之間（MMA 18.8、苊烯單元 SP2008 約 22.7）
    assert hm["quantities"]["deltaD"]["value"] == 18.8
    lo, hi = sorted([hm["quantities"]["deltaD"]["value"], ha["quantities"]["deltaD"]["value"]])
    assert lo < d < hi
    # 說明欄列出各單元的值與方法
    note = body["methodNotes"]["deltaD"]
    assert note.startswith("共聚物：各單元分別算 HSP，再依體積分率線性合併") and "單元 1" in note and "單元 2" in note and "SP2008" in note and "Table 7.8" in note


def test_hsp_ends_connect_to_homopolymers_and_curve_is_monotone() -> None:
    homo_ps = mr.resolve_hsp(PS, {"smiles": PS})
    homo_mma = mr.resolve_hsp(MMA, {"smiles": MMA})
    for k in ("deltaD", "deltaP", "deltaH"):
        a, b = homo_mma["quantities"][k]["value"], homo_ps["quantities"][k]["value"]
        low = _hsp(_units([(PS, 1), (MMA, 99)]))["quantities"][k]["value"]
        high = _hsp(_units([(PS, 99), (MMA, 1)]))["quantities"][k]["value"]
        assert abs(low - a) < 0.1 * max(abs(b - a), 0.5) + 1e-9, k
        assert abs(high - b) < 0.1 * max(abs(b - a), 0.5) + 1e-9, k
        values = [a] + [_hsp(_units([(PS, p), (MMA, 100 - p)]))["quantities"][k]["value"] for p in range(10, 100, 10)] + [b]
        if a != b:
            sign = 1 if b > a else -1
            assert all(sign * (y - x) >= -1e-12 for x, y in zip(values, values[1:])), (k, values)


def test_hsp_uncertainty_is_propagated_and_dropped_when_a_unit_has_none() -> None:
    # MMA 單元是 Table 7.8 文獻值（沒有 ±）：共聚物各分量不附 ±（同共聚物 Tg 的規則）
    body = _hsp(_units([(ACE, 30), (MMA, 70)]))
    assert all(body["quantities"][k]["uncertainty"] is None for k in ("deltaD", "deltaP", "deltaH", "delta"))
    # 兩個 SP2008 單元（各有 ±）：± ＝ √Σ(φᵢ·±ᵢ)²；總 δ 的 ± 由三個分量傳遞
    other = "[*:1]CC([*:2])c1ccc(C)cc1"
    two = _hsp(_units([(ACE, 30), (other, 70)]))
    ua, uo = mr.resolve_hsp(ACE, {"smiles": ACE}), mr.resolve_hsp(other, {"smiles": other})
    assert uo["method"] == "sp2008"
    vols = cd.copolymer_unit_volumes({}, [(ACE, 0.3), (other, 0.7)], "共聚物")
    phi = [u["phi"] for u in vols["units"]]
    vals = {}
    for k in ("deltaD", "deltaP", "deltaH"):
        sa, so = ua["quantities"][k]["uncertainty"]["value"], uo["quantities"][k]["uncertainty"]["value"]
        assert two["quantities"][k]["uncertainty"]["value"] == pytest.approx(math.sqrt((phi[0] * sa) ** 2 + (phi[1] * so) ** 2), rel=1e-12), k
        vals[k] = two["quantities"][k]["value"]
    total = two["quantities"]["delta"]
    expected = math.sqrt(sum((vals[k] * two["quantities"][k]["uncertainty"]["value"]) ** 2 for k in vals)) / total["value"]
    assert total["uncertainty"]["value"] == pytest.approx(expected, rel=1e-12)


def test_hsp_missing_component_names_the_unit_and_other_components_still_given() -> None:
    real = mr._resolve_hsp
    nan = {"value": None, "unit": "MPa^0.5", "source": "—", "status": "missing", "method": "sp2008", "note": "", "uncertainty": None}

    def fake(smiles: str, spec: dict, v: object = None, d: object = None) -> dict:
        if smiles == ACE and "units" not in spec:
            r = real(smiles, spec, v, d)
            q = {**r["quantities"], "deltaP": nan, "deltaH": nan, "delta": nan}
            return {**r, "status": "partial", "quantities": q, "reasons": {k: "測試：δP、δH 算不出" for k in ("deltaP", "deltaH", "delta")}}
        return real(smiles, spec, v, d)

    mr._resolve_hsp = fake  # type: ignore[assignment]
    try:
        r = real(PS, _units([(ACE, 30), (MMA, 70)]))
    finally:
        mr._resolve_hsp = real
    assert r["status"] == "partial" and r["quantities"]["deltaD"]["value"] is not None
    for k in ("deltaP", "deltaH", "delta"):
        assert r["quantities"][k]["value"] is None
        assert "單元 1" in r["reasons"][k] and ACE in r["reasons"][k] and "測試：δP、δH 算不出" in r["reasons"][k]
    assert "methodId" in mr.resolve_hsp(PS, _units([(ACE, 30), (MMA, 70)]))


def test_solubility_reads_the_new_copolymer_hsp() -> None:
    spec = _units([(ACE, 30), (MMA, 70)])
    hsp = _hsp(spec)["quantities"]
    code, body = eng.handle_solubility({**spec, "solvents": [{"solventId": "acetone", "amount": 1}]})
    assert code == 200, body
    poly = body["polymer"]["quantities"]
    assert poly["deltaD"]["value"] == pytest.approx(hsp["deltaD"]["value"], rel=1e-12)
    assert body["polymer"]["method"] == "copolymerUnits"
    assert body["red"]["value"] is not None  # 讀到新值後 Ra、RED 照算


def test_homopolymer_and_small_hsp_unchanged() -> None:
    mma = _hsp({"smiles": MMA})
    assert mma["method"] == "table7.8" and mma["quantities"]["deltaD"]["value"] == 18.8
    assert _hsp({"smiles": "CC(C)=O"})["method"] == "literature"
    one = _hsp({"smiles": MMA, "units": [{"smiles": MMA, "fraction": 100}]})
    assert one["method"] == "table7.8"
