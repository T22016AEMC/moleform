"""任務 P8-8：SMILES 寫法、小分子文獻值優先、新方法補值標示、xtb 未設定時的 RDKit 退路、共聚物加權（最少測試）。"""

from __future__ import annotations

import math

import pytest

import moleform_engine as eng
from moleform_core import book_writing as bw
from moleform_core import dielectric, method_resolve, tg, vm
from moleform_core import property_methods as pm

PS = "*CC(*)c1ccccc1"
PMMA = "*CC(*)(C)C(=O)OC"
PAN = "*CC(*)C#N"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """快取放暫存資料夾；xtb 視為未設定。"""
    monkeypatch.setenv("MOLEFORM_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("MOLEFORM_XTB", raising=False)


@pytest.mark.parametrize(
    "writings",
    [
        ("*NCCCCCC(*)=O", "*C(=O)CCCCCN*", "O=C(*)CCCCCN*"),  # 尼龍 6：連接點旁的醯胺、從 N 起頭
        ("*OCCOC(=O)c1ccc(C(*)=O)cc1", "*C(=O)c1ccc(C(=O)OCCO*)cc1"),  # PET：酯基被連接點切開
        ("*CC(*)(C)C(=O)OC", "*C(C)(C(=O)OC)C*"),  # 甲基丙烯酸酯的四級碳
    ],
)
def test_different_writings_give_same_book_result(writings) -> None:
    for fn, key in ((tg.compute_tg, "tgK"), (dielectric.compute_dielectric, "epsPrimary")):
        values = [bw.with_rewrites(fn, w).get(key) for w in writings]
        assert all(v is not None for v in values)
        assert all(v == pytest.approx(values[0], rel=1e-12) for v in values)
    dens = [(bw.with_rewrites(vm.compute_molar_volume_density, w).get("amorphous") or {}).get("density") for w in writings]
    assert len({None if d is None else round(d, 12) for d in dens}) == 1


def test_book_writing_rule_is_fixed_and_nylon_is_now_computed() -> None:
    # 任務 P8-38：核心自己會試所有切點（`repeat_cut`），不再需要外層換寫法；cut=False 才是只看畫出來那一種寫法的舊行為（與 TypeScript 黃金檔一致）
    assert tg.compute_tg("*NCCCCCC(*)=O", cut=False)["status"] == "missing"
    r = method_resolve.book_tg("*NCCCCCC(*)=O")
    assert r["status"] == "ok" and r["smiles"] == "*NCCCCCC(*)=O" and "bookWriting" not in r


def test_small_molecule_uses_literature_first() -> None:
    lit = pm.small_literature("O=C1CCCCC1", "density")
    assert lit is not None and "溶劑資料表" in lit[1]
    code, body = eng.handle_mixture_density({"components": [{"name": "環己酮", "w": 1.0, "smiles": "O=C1CCCCC1"}]})
    assert code == 200 and body["components"][0]["densitySource"] == "literature"
    assert body["quantities"]["density"]["value"] == pytest.approx(lit[0])
    code, body = eng.handle_dielectric({"smiles": "CCC(C)=O"})
    assert code == 200 and body["epsilonMethod"] == "literature" and body["refractiveIndexMethod"] == "literature"
    assert body["quantities"]["refractiveIndex"]["value"] == pytest.approx(1.3788)


def test_new_method_fill_is_labelled() -> None:
    # 任務 P8-51：聚丙烯腈在公開資料集內，端點改用公開資料法；書缺基團的新方法補值改用鄰甲酚酚醛（相似度 0.62 < 0.65）驗證
    code, body = eng.handle_tg({"smiles": PAN})
    assert code == 200 and body["method"] == "publicTg"
    code, body = eng.handle_tg({"smiles": "*Cc1cc(C)c(O)c(*)c1"})
    assert code == 200 and body["method"] == "newMethod" and body["bookMissing"]
    assert body["quantity"]["source"].startswith("RDKit 3D 描述值") and "預估誤差" in body["methodNote"] and "參考趨勢" in body["methodNote"]
    code, body = eng.handle_mixture_density({"components": [{"name": "樹脂", "w": 1.0, "smiles": PS}]})
    comp = body["components"][0]
    assert comp["densitySource"] == "newMethod" and any("書 Va" in n for n in comp["densityNotes"])
    small = pm.predict_unit("CC(=O)OCC(C)OC")  # 不在任何資料表的小分子
    # 任務 P8-9（D77）：小分子附預估誤差（取代「未經小分子校準」）；任務 P8-53：沒有文獻值的小分子密度改用「原子與環的體積加成」（110 筆實測密度擬合）
    q = pm.new_quantity(small, "density")
    assert "原子與環的體積加成" in q["source"] and q["uncertainty"]["n"] == 110 and "依 110 個已知小分子檢驗" in q["note"]


def test_without_xtb_falls_back_to_rdkit_quietly(tmp_path) -> None:
    assert pm.set_xtb_path("")["enabled"] is False
    assert pm.set_xtb_path(str(tmp_path / "no-xtb.exe"))["enabled"] is False
    code, body = eng.handle_settings_xtb({"path": ""})
    assert code == 200 and body["enabled"] is False
    p = pm.predict_unit(PS)
    assert p["variant"] == "rdkit" and p["xtb"]["used"] is False
    assert all(math.isfinite(v) for v in p["values"].values())


def test_copolymer_is_weighted_per_unit() -> None:
    units = [{"smiles": PS, "fraction": 50}, {"smiles": PAN, "fraction": 50}]
    a, b = pm.predict_unit(PS), pm.predict_unit(PAN)
    c = pm.predict_spec({"smiles": PS, "units": units, "fractionBasis": "mol"})
    assert c["values"]["density"] == pytest.approx((0.5 * a["M"] + 0.5 * b["M"]) / (0.5 * a["vm"] + 0.5 * b["vm"]))
    r = lambda n: (n * n - 1) / (n * n + 2)  # noqa: E731
    rr = (0.5 * r(a["values"]["refractive_index"]) * a["vm"] + 0.5 * r(b["values"]["refractive_index"]) * b["vm"]) / (0.5 * a["vm"] + 0.5 * b["vm"])
    assert r(c["values"]["refractive_index"]) == pytest.approx(rr)
    w1 = 0.5 * a["M"] / (0.5 * a["M"] + 0.5 * b["M"])
    assert c["values"]["tg"] == pytest.approx(1 / (w1 / a["values"]["tg"] + (1 - w1) / b["values"]["tg"]))
    # 任務 P8-30：共聚物的介電常數改為各單元先各自算（兩個單元都算得出書時各用書），再依體積分率以 Clausius–Mossotti 合併（不再是 P_V 加成）
    units2 = [{"smiles": PS, "fraction": 50}, {"smiles": PMMA, "fraction": 50}]
    e = method_resolve.resolve_epsilon({"smiles": PS, "units": units2, "fractionBasis": "mol"})
    d1, d2 = dielectric.compute_dielectric(PS), dielectric.compute_dielectric(PMMA)
    assert e["method"] == "copolymerCM" and [u["method"] for u in e["units"]] == ["book", "book"]
    assert [u["epsilon"] for u in e["units"]] == pytest.approx([d1["epsPrimary"], d2["epsPrimary"]])
    phi = [u["volumeFraction"] for u in e["units"]]
    f = sum(p * (u["epsilon"] - 1) / (u["epsilon"] + 2) for p, u in zip(phi, e["units"]))
    assert e["value"] == pytest.approx((1 + 2 * f) / (1 - f))
