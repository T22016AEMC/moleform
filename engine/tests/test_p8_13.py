"""任務 P8-13：小分子介電常數改為文獻值優先、查不到時用 Bouteloup & Mathieu 2019 方法；PGME 表面張力換值。
測試檢查程式有沒有照公式與任務卡做（D17），不檢查化學數值是否正確。"""

from __future__ import annotations

import csv
import io
import json
import math
import os

import pytest

import moleform_engine as eng
from moleform_core import dielectric_bouteloup as bt
from moleform_core import method_resolve as mr
from moleform_core import mixing
from moleform_core import property_methods as pm
from moleform_core import solvents as sv
from moleform_core.csv_reader import parse_csv
from moleform_core.tables import read_data_file

R = eng.POST_ROUTES
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, "src", "data")
AUDIT = "Claude 2026-12-14 審核（使用者委託）"


def _rows(name: str) -> list[dict[str, str]]:
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(io.StringIO(f.read())))


def _frag_rows() -> list[dict[str, str]]:
    recs = parse_csv(read_data_file(bt.FILE))
    return [dict(zip(recs[0], r)) for r in recs[1:]]


# ---------------------------------------------------------------- 第 1–3 點：審核與表面張力


def test_49_dielectric_rows_approved_with_audit_note():
    rows = [r for r in _rows("small_molecule_benchmark.csv") if r["物性"] == "dielectric_constant" and int(r["id"][2:]) > 542]
    assert len(rows) == 49 and all(r["review_status"] == "approved" and AUDIT in r["出處"] for r in rows)
    old = [r for r in _rows("small_molecule_benchmark.csv") if r["物性"] == "dielectric_constant" and int(r["id"][2:]) <= 542]
    assert len(old) == 43
    # 原有的 43 筆沒有被委託，維持 pending；任務 P8-14 只審核 MEK（SM480）與 NMP（SM528）
    assert all((r["review_status"] == "approved") == (r["id"] in ("SM480", "SM528")) for r in old)
    assert all("Claude 2026-12-14 審核（使用者委託）" in r["出處"] for r in old if r["id"] in ("SM480", "SM528"))


def test_pgmea_surface_tension_approved_with_basf_url_and_dow_second_source():
    v = sv.get_solvent("pgmea").pick("surface_tension", 20)
    assert v.value == 28.2 and v.temperature_c == 20 and v.review_status == "approved" and AUDIT in v.notes
    assert "BASF_E-CPI_1028e_Methoxypropyl_Acetate.pdf" in v.source_detail
    assert "elecpure-electronics-brochure.pdf" in v.notes and "28.9" in v.notes and "2.5 %" in v.notes


def test_pgme_surface_tension_replaced_by_pure_solvent_value():
    rows = [r for r in _rows("solvents.csv") if r["solvent_id"] == "pgme" and r["property"] == "surface_tension"]
    assert len(rows) == 1
    r = rows[0]
    assert r["value"] == "28.0" and r["temperature_c"] == "25" and r["review_status"] == "approved" and AUDIT in r["notes"]
    assert "chemeo.com/cid/62-289-3" in r["source_detail"] and "parchem.com/api/get-pdf/1-methoxy-2-propanol-016236" in r["notes"]
    assert "1% actives" in r["notes"] and "次級來源" in r["notes"]
    assert all(x["value"] != "27.7" for x in _rows("solvents.csv") if x["solvent_id"] == "pgme" and x["property"] == "surface_tension")
    assert sv.get_solvent("pgme").pick("surface_tension", 25).value == 28.0


# ---------------------------------------------------------------- 第 8 點：片段表


def test_fragment_table_counts_and_every_row_has_table_page_and_pending():
    rows = _frag_rows()
    kinds = [r["參數"] for r in rows]
    assert (kinds.count("g0"), kinds.count("AB"), kinds.count("T")) == (68, 6, 11)  # 論文：68 個固定值、6 組 (A, B)、11 個 Ti
    assert all(r["review_status"] == "pending" and r["表號"] in ("S2", "S3", "S4") and r["頁"] in ("3", "4", "5") for r in rows)
    assert {r["表號"] for r in rows if r["參數"] == "g0"} == {"S2"} and {r["表號"] for r in rows if r["參數"] == "AB"} == {"S3"} and {r["表號"] for r in rows if r["參數"] == "T"} == {"S4"}
    assert bt.blank_parameters() == []  # 看不清而留空的值：沒有
    assert len(bt.load_fragments()) == 74


@pytest.mark.parametrize("name,col,expected", [
    ("Ketone", "g0（D²）", "9.44"), ("Alcohol", "g0（D²）", "9.19"), ("Carbonate (ring)", "g0（D²）", "36.41"), ("Sydnone", "g0（D²）", "50.82"),
    ("Silane", "g0（D²）", "0.12"), ("N-Amide", "A（D²）", "8.12"), ("N-Amide", "B（D²）", "69.27"), ("Fluor", "A（D²）", "-0.64"),
    ("Iode", "B（D²）", "4.88"), ("Amine", "Ti", "0.41"), ("Acid*", "Ti", "1.59"), ("Alcohol", "Ti", "-0.35"),
])  # fmt: skip
def test_fragment_values_match_supplement_tables(name, col, expected):
    row = next(r for r in _frag_rows() if r["片段"] == name and r[col] != "")
    assert row[col] == expected


def test_fragment_values_are_the_same_multiset_as_pdf_text_layer():
    """補充資料文字層抽出的 Table S2 數字（缺 5.59、6.61 兩個，文字層沒有取到）與謄錄值逐一核對。"""
    layer = ["0.28", "4.84", "4.10", "17.91", "0.52", "0.12", "1.31", "1.78", "2.51", "2.74", "8.64", "12.74", "15.31", "7.68", "2.08", "2.19", "1.91", "15.14", "12.68", "8.90", "5.61",
             "8.04", "1.90", "1.10", "2.26", "2.69", "0.49", "1.74", "1.99", "1.43", "3.13", "8.27", "7.09", "0.78", "2.55", "1.92", "24.50", "30.15", "20.28", "3.25", "3.71", "41.89",
             "7.14", "4.43", "9.44", "12.28", "2.33", "12.13", "0.89", "36.41", "19.04", "22.02", "29.59", "22.57", "3.51", "2.95", "3.33", "2.35", "37.49", "42.81", "50.82", "31.24",
             "5.82", "9.19", "5.94", "3.49"]  # fmt: skip
    mine = sorted(r["g0（D²）"] for r in _frag_rows() if r["參數"] == "g0")
    assert sorted(layer + ["5.59", "6.61"]) == mine


@pytest.mark.parametrize("row", [r for r in _frag_rows() if r["參數"] in ("g0", "AB")], ids=lambda r: r["id"])
def test_each_fragment_smarts_has_positive_and_negative_example(row):
    """每條 SMARTS（D22）附正例與反例：正例的切片結果含這個片段，反例不含。"""
    pos, neg = bt.analyze(row["正例"]), bt.analyze(row["反例"])
    assert row["id"] in [f["id"] for f in pos["fragments"]], (row["片段"], row["正例"], pos["status"], pos.get("unmatched"))
    assert row["id"] not in [f["id"] for f in neg["fragments"]], (row["片段"], row["反例"])
    assert row["SMARTS 出處"].startswith(("Figure S1", "自行撰寫"))


def test_figure_s1_smarts_recorded_where_the_supplement_has_them():
    given = {r["片段"]: r["Figure S1 寫法"] for r in _frag_rows() if r["Figure S1 寫法"]}
    assert given["Benzoate"] == "[COC(=O)c1ccccc1]" and given["Nitrate"] == "[CO[N+](=O)[O-]]" and given["Alcohol"] == "[C-OH]" and given["Chlore"] == "[C-Cl]"
    assert given["Chloroformate"] == "[COC(=O)Cl]" and given["Carboxylate"] == "[COC(C)=O]" and given["Amine"] == "[C-NH2]"


# ---------------------------------------------------------------- 第 9 點：式 1–7


def test_equation_1_solution_satisfies_equation_1():
    for gmu2, vm, n in ((9.44, 73.5, 1.359), (36.0, 55.0, 1.43), (0.89, 84.0, 1.37)):
        eps = bt.epsilon_from_gmu2(gmu2, vm, n)
        e_inf = n * n
        lhs = (eps - e_inf) * (2 * eps + e_inf) / (eps * (2 + e_inf) ** 2)
        rhs = bt.N_A * gmu2 * bt.DEBYE**2 / (9 * bt.EPS_0 * bt.K_B * bt.TEMPERATURE_K * vm * 1e-6)
        assert lhs == pytest.approx(rhs, rel=1e-12)


def test_equation_1_zero_dipole_gives_n_squared_and_matches_hand_calculation():
    assert bt.epsilon_from_gmu2(0.0, 100.0, 1.4) == pytest.approx(1.96, rel=1e-12)
    # 手算：丙酮（Ketone 9.44 D²，Vm 73.5 cm³/mol，nD 1.359，298.15 K）→ K ≈ 2.62，ε ≈ 20.4
    assert bt.epsilon_from_gmu2(9.44, 73.5, 1.359) == pytest.approx(20.42, abs=0.02)


def test_t0_and_temperature_are_the_paper_values():
    assert bt.T0 == 1.7 and bt.TEMPERATURE_K == 298.15


def _gmu2(smiles: str) -> float:
    a = bt.analyze(smiles)
    assert a["status"] == "ok", a
    return a["gmu2"]


def test_equation_5_6_7_hand_examples():
    assert _gmu2("CC(C)=O") == pytest.approx(9.44)  # 單一片段：不受 Ti 影響
    assert _gmu2("CNC=O") == pytest.approx(16.90 * 3 + 22.18)  # 式 6：N-Formamide，N_H(R1) = 3
    assert _gmu2("CCCl") == pytest.approx(-1.02 * 2 + 5.83)  # 式 6：氯乙烷，R1 = CH2（2 個 H）
    assert _gmu2("CC(C)Cl") == pytest.approx(-1.02 * 1 + 5.83)  # 2-氯丙烷，R1 = CH（1 個 H）
    # 乙二醇：兩個醇片段隔 1 個 C–C 鍵，δ = T/(N−1)·exp(−(1−1)/t0) = −0.35
    assert _gmu2("OCCO") == pytest.approx(2 * 9.19 * (1 - 0.35))
    # 1,3-丙二醇：隔 2 個 C–C 鍵
    assert _gmu2("OCCCO") == pytest.approx(2 * 9.19 * (1 - 0.35 * math.exp(-1 / 1.7)))
    # 1,2-二氯乙烷：每個 R–Cl 的 (A·N_H + B) = 3.79，T = −0.50，t = 1
    assert _gmu2("ClCCCl") == pytest.approx(2 * 3.79 * (1 - 0.50))
    # 2-甲氧基乙醇：醚（T = −0.10）與醇（T = −0.35）隔 1 個 C–C 鍵
    assert _gmu2("COCCO") == pytest.approx(1.74 * (1 - 0.10) + 9.19 * (1 - 0.35))
    # 三個以上片段：δ 對其他 N−1 個片段平均（甘油：醇 ×3，兩兩相隔 1 或 2 個 C–C 鍵）
    d_mid = -0.35 / 2 * 2  # 中間的醇：兩側都隔 1
    d_end = -0.35 / 2 * (1 + math.exp(-1 / 1.7))  # 末端的醇：隔 1 與隔 2
    assert _gmu2("OCC(O)CO") == pytest.approx(9.19 * (1 + d_mid) + 2 * 9.19 * (1 + d_end))


def test_cyclic_fragments_and_ring_size_rules():
    names = lambda s: [f["name"] for f in bt.analyze(s)["fragments"]]  # noqa: E731
    assert names("C1CCOC1") == ["Ether (ring)"] and names("COC") == ["Ether"]
    assert names("O=C1CCCCC1") == ["Ketone (ring)"] and names("O=C1CCCO1") == ["Lactone"]
    assert names("O=S1(=O)CCCC1") == ["Sulfolane"]
    assert bt.analyze("O=S1(=O)CCCCC1")["status"] == "unsupported"  # 只有五員環的環碸有參數
    assert bt.analyze("C1CCNCC1")["status"] == "unsupported"  # 環內胺沒有環版本的參數


def test_no_polar_fragment_gives_n_squared():
    r = bt.estimate("CCCCCC", 130.0, 1.375)
    assert r["status"] == "nonpolar" and r["value"] == pytest.approx(1.375**2)


def test_unsupported_molecules_list_the_missing_fragment_and_give_no_value():
    for smi in ("ClC(Cl)Cl", "CN1CCCC1=O", "CC(=O)c1ccccc1", "O=C=Nc1ccccc1", "CCOC(=O)C(=O)OCC", "OC(=O)C(F)(F)F"):
        r = bt.estimate(smi, 100.0, 1.4)
        assert r["status"] == "unsupported" and r["value"] is None and r["unmatched"], smi


def test_invalid_inputs():
    assert bt.analyze("")["status"] == "invalid" and bt.analyze("CC.OO")["status"] == "invalid" and bt.analyze("*CC*")["status"] == "invalid"
    assert bt.analyze("not a smiles")["status"] == "invalid"


# ---------------------------------------------------------------- 第 4–6 點：使用順序


def test_literature_matched_by_inchikey_not_by_name_or_writing():
    a, b = pm.small_dielectric_literature("CCO"), pm.small_dielectric_literature("OCC")
    assert a is not None and a == b and a["value"] > 20
    assert pm.small_dielectric_literature("C(C)O") == a
    assert pm.small_dielectric_literature("CCCCCCCCCCCCCCCCCC(=O)OC") is None


def test_literature_picks_row_closest_to_25_c(monkeypatch):
    key = pm._inchikey("CCO")
    rows = {key: [{"id": "a", "value": 30.0, "temperatureC": 0.0, "source": "s0", "reviewStatus": "approved"},
                  {"id": "b", "value": 25.0, "temperatureC": 20.0, "source": "s20", "reviewStatus": "pending"},
                  {"id": "c", "value": 22.0, "temperatureC": 50.0, "source": "s50", "reviewStatus": "approved"}]}  # fmt: skip
    monkeypatch.setattr(pm, "_small_dielectric_rows", lambda: rows)
    assert pm.small_dielectric_literature("CCO")["value"] == 25.0
    q = pm.small_dielectric_literature_quantity(pm.small_dielectric_literature("CCO"))
    assert q["status"] == "literature" and q["method"] == "literature" and "20 °C" in q["note"] and "s20" in q["note"] and "待審" in q["note"] and "uncertainty" not in q


def test_pending_literature_is_marked_and_approved_is_not():
    pend = pm.small_dielectric_literature_quantity(pm.small_dielectric_literature("CCO"))  # 原有 43 筆是 pending
    assert pend["note"].startswith("文獻值（待審）")
    appr = pm.small_dielectric_literature_quantity(pm.small_dielectric_literature("O=C1CCCCC1"))  # 環己酮：P8-12 新增，approved
    assert appr["note"].startswith("文獻值：") and "待審" not in appr["note"]


def test_resolve_order_literature_then_bouteloup_then_descriptor_estimate():
    lit = mr.resolve_epsilon({"smiles": "O=C1CCCCC1"})
    assert lit["method"] == "literature" and lit["status"] == "literature" and lit.get("uncertainty") is None
    dg = mr.resolve_epsilon({"smiles": "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"})  # 沒有文獻值：Bouteloup（Anisole ×2、環醚 ×2）
    assert dg["method"] == "bouteloup2019" and dg["status"] == "predicted" and dg["note"].startswith("估算值：") and dg["uncertainty"]["value"] > 0
    assert "Anisole×2" in dg["note"] and "Ether (ring)×2" in dg["note"] and "Vm" in dg["note"] and "nD" in dg["note"] and "t0 ＝ 1.7" in dg["note"]
    tfe = mr.resolve_epsilon({"smiles": "OCC(F)(F)F"})  # 含片段表沒有的 CF3：描述值估算
    assert tfe["method"] == "newMethod" and tfe["note"].startswith("估算值") and "Bouteloup 2019 法算不出" in tfe["note"]


def test_nonpolar_small_molecule_uses_n_squared_when_no_literature():
    q = mr.resolve_epsilon({"smiles": "CCCCCCCCCCCCCCCCC"})  # 十七烷：實測表沒有
    assert q["method"] == "bouteloup2019" and "沒有極性片段" in q["note"] and 1.8 < q["value"] < 2.4


def test_bouteloup_inputs_prefer_literature_over_estimate():
    lit = pm.bouteloup_inputs("CCC(C)=O")  # 丁酮：溶劑資料表有密度、實測表有折射率
    assert lit["vmLiterature"] and lit["nDLiterature"] and "文獻值" in lit["vmSource"] and lit["nDSource"] == "文獻值"
    est = pm.bouteloup_inputs("CCCCCCCCCCCCCCCCC")
    assert not est["vmLiterature"] and not est["nDLiterature"] and "估算值" in est["vmSource"]
    assert lit["vm"] == pytest.approx(lit["M"] / lit["density"])


def test_endpoint_reports_literature_and_estimate_words():
    code, body = R["/dielectric"]({"smiles": "CCC(C)=O"})
    assert code == 200 and body["quantities"]["epsilon"]["status"] == "literature" and body["epsilonMethod"] == "literature" and body["epsilonNote"].startswith("文獻值")
    code, body = R["/dielectric"]({"smiles": "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"})
    assert code == 200 and body["epsilonMethod"] == "bouteloup2019" and body["quantities"]["epsilon"]["status"] == "predicted"


def test_polymer_dielectric_does_not_use_the_small_molecule_model():
    """聚合物（含 *）不走小分子的片段模型。聚（4-甲基苯乙烯）不在公開文獻表內。"""
    r = mr.resolve_epsilon({"smiles": "*CC(*)c1ccc(C)cc1"})
    assert r["method"] in ("book", "newMethod") and r["method"] != "bouteloup2019"


def test_mixture_uncertainty_literature_zero_estimate_from_segment_check():
    out = mixing.compute_mixture_dielectric([{"name": "ketone", "phi": 0.5, "smiles": "CCC(C)=O"}, {"name": "diglycidyl", "phi": 0.5, "smiles": "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"}])
    comps = {c["name"]: c for c in out["components"]}
    assert comps["ketone"]["epsilonUncertainty"] == 0.0  # 文獻值成分的 ± 算 0
    # 任務 P8-14：含 2 個以上極性片段的分子用多片段那群的 ±（該群只有 4 筆，改用 29 筆有極性片段分子的 2.47）
    assert comps["diglycidyl"]["epsilonUncertainty"] == pytest.approx(pm.uncertainty("small", "dielectric_constant", "bouteloup2019@multi-fragment")["value"]) == pytest.approx(2.47)
    assert out["uncertainty"]["value"] > 0


# ---------------------------------------------------------------- 第 10 點：檢驗結果與採用


def test_validation_run_recorded_and_adoption_rule_applied():
    with open(os.path.join(ROOT, "docs", "verification", "p8-13-bouteloup-檢驗.json"), encoding="utf-8") as f:
        res = json.load(f)
    o = res["overall"]
    assert res["nTest"] == 59 and o["nComputed"] + o["nNotComputed"] == 59 and o["nComputed"] == 43
    assert o["adopt"] is (o["bMAE"] < o["oldMAE"]) and mr.BOUTELOUP_ADOPTED is o["adopt"]
    done = [i for i in res["items"] if "b" in i]
    assert len(done) == 43 and all(i["status"] in ("ok", "nonpolar") for i in done)
    assert o["bMAE"] == pytest.approx(sum(abs(i["b"] - i["exp"]) for i in done) / 43)
    assert o["oldMAE"] == pytest.approx(sum(abs(i["old"] - i["exp"]) for i in done) / 43)
    # 算不出的分子都列出未涵蓋的片段
    undone = [i for i in res["items"] if "b" not in i]
    assert len(undone) == 16 and all(i["unmatched"] for i in undone)


def test_segment_errors_written_for_adopted_method():
    e = {(r["對象"], r["物性"], r["變體"]): r for r in _rows("descriptor_test_errors.csv")}
    segs = [e[("small", "dielectric_constant", f"bouteloup2019@{b}")] for b in ("<4", "4-10", ">=10")]
    assert [int(s["檢驗筆數"]) for s in segs] == [16, 10, 17]  # 每段都 ≥ 10 筆，沒有合併
    assert all("P8-13" in s["出處"] for s in segs)
    u = pm.small_dielectric_uncertainty(3.0, "bouteloup2019")
    assert u["n"] == 16 and u["segment"] == "<4"
    assert pm.small_dielectric_uncertainty(5.0, "bouteloup2019")["n"] == 10 and pm.small_dielectric_uncertainty(30.0, "bouteloup2019")["n"] == 17
    # 舊方法的分段 ± 沿用 P8-12，數字不重算
    old = {b: e[("small", "dielectric_constant", f"rdkit@{b}")] for b in ("<4", "4-10", ">=10")}
    assert (old["<4"]["平均絕對誤差"], old["4-10"]["平均絕對誤差"], old[">=10"]["平均絕對誤差"]) == ("4.35", "17.8", "17.8")
