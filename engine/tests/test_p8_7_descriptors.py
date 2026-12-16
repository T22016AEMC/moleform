"""任務 P8-7：本機計算描述值與校準關係的最少測試（CI 上沒有 xtb，xtb 相關以「未安裝」與模擬取消測試）。"""

from __future__ import annotations

import math
import time

import pytest
from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors

import moleform_engine as eng
from moleform_core import descriptor_models as dm
from moleform_core import descriptors as ds


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """快取放在暫存資料夾；預設 xtb 視為未安裝（指向不存在的檔案）。"""
    monkeypatch.setenv("MOLEFORM_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("MOLEFORM_XTB", str(tmp_path / "no-xtb.exe"))


def test_endpoints_are_registered() -> None:
    assert eng.POST_ROUTES["/descriptors"] is eng.handle_descriptors
    assert eng.POST_ROUTES["/descriptors/job"] is eng.handle_descriptors_job
    assert eng.POST_ROUTES["/descriptors/cancel"] is eng.handle_descriptors_cancel
    assert eng.POST_ROUTES["/descriptors/cache-clear"] is eng.handle_descriptors_cache_clear


def test_endpoint_returns_quantities_and_rejects_bad_input() -> None:
    code, body = eng.handle_descriptors({"smiles": "*CC(*)c1ccccc1"})
    assert code == 200 and body["ok"] is True
    for name, q in body["descriptors"].items():
        assert set(q) == {"value", "unit", "source", "status"}
        if name != "homoLumoGap":
            assert q["status"] != "missing", name
    assert eng.handle_descriptors({"smiles": "C1CC"})[0] == 400
    assert eng.handle_descriptors({"smiles": "CC.CC"})[0] == 400
    assert eng.handle_descriptors({"smiles": "CC", "xtb": "yes"})[0] == 400


def test_trimer_is_built_and_converted_back_per_unit() -> None:
    unit = Chem.MolFromSmiles("*CC(*)c1ccccc1")
    trimer, mapping = ds.build_oligomer(unit, 3)
    assert trimer.GetNumHeavyAtoms() == 24
    assert Chem.MolToSmiles(Chem.RemoveHs(trimer)) == Chem.MolToSmiles(Chem.MolFromSmiles("CC(c1ccccc1)CC(c1ccccc1)CCc1ccccc1"))
    assert len(ds.backbone_bonds(unit, mapping, 1)) == 3  # 單元內 1 個主鏈鍵 ＋ 兩側連接鍵
    r = ds.compute_descriptors("*CC(*)c1ccccc1", use_cache=False)
    d = r["descriptors"]
    assert r["kind"] == "repeat-unit" and r["perUnit"] is True
    assert d["molWeight"]["value"] == pytest.approx(Descriptors.MolWt(Chem.MolFromSmiles("C=Cc1ccccc1")), abs=1e-6)
    assert d["heavyAtoms"]["value"] == pytest.approx(8.0)
    mr3 = Crippen.MolMR(Chem.MolFromSmiles("CC(c1ccccc1)CC(c1ccccc1)CCc1ccccc1"))
    mr1 = Crippen.MolMR(Chem.MolFromSmiles("CCc1ccccc1"))
    assert d["molarRefractivity"]["value"] == pytest.approx((mr3 - mr1) / 2, abs=1e-9)
    small = ds.compute_descriptors("COCC(C)OC(C)=O", use_cache=False)
    assert small["kind"] == "molecule" and small["perUnit"] is False


def test_without_xtb_falls_back_to_rdkit_estimates() -> None:
    r = ds.compute_descriptors("*CC(*)C(=O)OC", use_cache=False)
    assert r["xtb"]["used"] is False and "未安裝" in r["xtb"]["reason"]
    assert r["methods"] == {"polarizability": "rdkit", "dipole": "rdkit"}
    alpha = r["descriptors"]["polarizability"]
    mr = r["descriptors"]["molarRefractivity"]["value"]
    assert alpha["status"] == "predicted" and alpha["value"] == pytest.approx(mr * 3 / (4 * math.pi * 6.02214076e23) * 1e24)
    assert r["descriptors"]["dipoleSquared"]["value"] is not None
    assert any("RDKit 估算" in n for n in r["notes"])


def test_cancel_falls_back_to_rdkit_estimates(monkeypatch, tmp_path) -> None:
    fake = tmp_path / "xtb.exe"
    fake.write_text("")
    monkeypatch.setenv("MOLEFORM_XTB", str(fake))
    monkeypatch.setattr(ds, "xtb_version", lambda exe: "fake")

    def blocking_run(self, mh, deadline):
        while not self.cancelled:
            time.sleep(0.01)
        raise ds.Cancelled()

    monkeypatch.setattr(ds.XtbRunner, "run", blocking_run)
    job = ds.start_job("*CC(*)C")
    deadline = time.monotonic() + 60
    while ds.job_status(job)["stage"].startswith(("排隊", "RDKit")) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert eng.handle_descriptors_cancel({"jobId": job})[0] == 200
    while not ds.job_status(job)["done"] and time.monotonic() < deadline:
        time.sleep(0.01)
    status = ds.job_status(job)
    assert status["done"] and status["error"] is None
    assert status["result"]["methods"]["polarizability"] == "rdkit"
    assert "取消" in status["result"]["xtb"]["reason"]
    assert ds.cache_get(status["result"]["canonical"], "xtb") is None  # 取消的退路結果不快取成 xtb 結果


def test_cache_hit_and_clear() -> None:
    first = ds.compute_descriptors("*CC(*)Cl")
    again = ds.compute_descriptors("*CC(*)Cl")
    assert first["cached"] is False and again["cached"] is True and again["descriptors"] == first["descriptors"]
    # 任務 P8-19：同一結構的另一種寫法不共用快取（3D 構象依輸入的原子順序產生，描述值可能不同；共用會讀到別的寫法算的值）
    other = ds.compute_descriptors("ClC(*)C*")
    assert other["cached"] is False and other["canonical"] == first["canonical"]
    assert ds.compute_descriptors("ClC(*)C*")["cached"] is True
    assert eng.handle_descriptors_cache_clear({})[1]["removed"] >= 2
    assert ds.compute_descriptors("*CC(*)Cl")["cached"] is False


def test_split_rule_is_fixed() -> None:
    rows = [{"名稱": n, "重複單元 SMILES": "C"} for n in ("d", "B", "a", "C", "e", "f", "g", "h")]
    calib, test = dm.split_rows(rows)
    assert [r["名稱"] for r in test] == ["d", "h"]
    assert len(calib) == 6
    bench = dm.load_benchmark()
    counts = {p: tuple(len(x) for x in dm.split_rows(dm.accepted(bench, p))) for p in dm.PROPERTIES}
    assert counts == {"density": (72, 23), "refractive_index": (39, 12), "dielectric_constant": (15, 5), "tg": (49, 16), "solubility_parameter": (29, 9)}


def test_benchmark_rows_have_book_source_and_pending() -> None:
    for r in dm.load_benchmark():
        assert r["review_status"] == "pending"
        assert r["表號"] and r["書頁"] and "van Krevelen" in r["出處"]
        assert Chem.MolFromSmiles(r["重複單元 SMILES"]) is not None


def test_calibration_table_predicts_finite_values_without_xtb() -> None:
    cal = dm.load_calibration()
    assert set(cal) == {"xtb", "rdkit"} and all(set(cal[v]) == set(dm.PROPERTIES) for v in cal)
    out = dm.predict_all(ds.compute_descriptors("*CC(*)c1ccccc1", use_cache=False), cal)
    assert out["variant"] == "rdkit"
    assert all(math.isfinite(v) for v in out["values"].values())
