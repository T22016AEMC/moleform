"""任務 P8-27：小分子的吸濕量、單位統一為 g 水／100 g、全部基團未涵蓋 → 缺值。公開代表結構（D75）。"""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import moleform_engine as engine  # noqa: E402
from moleform_core import moisture  # noqa: E402

DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
NOVOLAC = "[*:1]c1ccc(O)c(C[*:2])c1"
NYLON66 = "[*:1]C(=O)NCCCCCCNC(=O)CCCC[*:2]"
PS = "[*:1]CC([*:2])c1ccccc1"
PTFE = "[*:1]C(F)(F)C(F)(F)[*:2]"
NO_GROUPS = "所有基團都不在 Table 18.14，算不出"


def test_small_molecule_is_accepted_and_equals_mixture_component_value() -> None:
    code, body = engine.handle_moisture({"smiles": DGEBA, "rh": 0.7})
    assert code == 200 and body["quantity"]["status"] == "predicted" and body["polymer"] is False
    assert body["quantity"]["unit"] == "g 水／100 g"
    assert not any("聚合物重複單元" in w for w in body["warnings"])
    code, mix = engine.handle_mixture_moisture({"rh": 0.7, "components": [{"name": "DGEBA", "w": 0.5, "smiles": DGEBA}, {"name": "樹脂", "w": 0.5, "smiles": NOVOLAC}]})
    assert code == 200
    dgeba = next(c for c in mix["components"] if c["name"] == "DGEBA")
    assert body["quantity"]["value"] == dgeba["value"] == pytest.approx(0.4561296519876976 / 4.52)  # 任務 P8-51：÷ 4.52


def test_other_homopolymer_values_unchanged() -> None:
    # P8-26 的成分值（RH 0.7）：酚醛 12.77、尼龍 6,6 同 P6B 測試
    assert engine.handle_moisture({"smiles": NOVOLAC, "rh": 0.7})[1]["quantity"]["value"] == pytest.approx(12.772411518600881 / 4.52)
    assert engine.handle_moisture({"smiles": NYLON66, "rh": 0.7})[1]["amorphousValue"] == pytest.approx(12.0 / 4.52, abs=0.2 / 4.52)
    assert engine.handle_moisture({"smiles": PS, "rh": 0.5})[1]["quantity"]["value"] == pytest.approx(0.035428988401566934 / 4.52)


@pytest.mark.parametrize("smiles", [PTFE, "FC(F)(F)C(F)(F)F"])
def test_all_groups_uncovered_single_component_is_missing(smiles: str) -> None:
    code, body = engine.handle_moisture({"smiles": smiles, "rh": 0.7})
    assert code == 200 and body["quantity"]["status"] == "missing" and body["quantity"]["value"] is None
    assert body["quantity"]["unit"] == "g 水／100 g"
    assert body["missingValues"][0]["reason"] == NO_GROUPS
    assert len(body["uncovered"]) > 0


def test_reason_texts_of_units_and_mixture_are_unchanged() -> None:
    # 共聚物單元（P8-26 的文字）
    units = [{"smiles": PS, "fraction": 50}, {"smiles": PTFE, "fraction": 50}]
    code, body = engine.handle_moisture({"smiles": PS, "rh": 0.7, "units": units, "fractionBasis": "wt"})
    assert code == 200 and body["quantity"]["status"] == "missing"
    assert [m["reason"] for m in body["missingValues"]] == [f"單元 2：{NO_GROUPS}"]
    # 配方成分（P8-26 的文字）：成分列原因不帶「算不出」，總原因寫明成分
    code, mix = engine.handle_mixture_moisture({"rh": 0.7, "components": [{"name": "A", "w": 0.5, "smiles": NYLON66}, {"name": "氟樹脂", "w": 0.5, "smiles": PTFE}]})
    assert code == 200 and mix["quantity"]["status"] == "missing"
    assert mix["reason"] == "「氟樹脂」的所有基團都不在 Table 18.14，算不出"
    assert next(c for c in mix["components"] if c["name"] == "氟樹脂")["reason"] == "所有基團都不在 Table 18.14"
    # 共聚物成分的單元缺值：原因帶單元編號
    code, mix = engine.handle_mixture_moisture({"rh": 0.7, "components": [{"name": "共聚物", "w": 1, "units": units, "fractionBasis": "wt"}]})
    assert mix["reason"] == f"「共聚物」算不出：單元 2：{NO_GROUPS}"


def test_no_unit_text_with_polymer_suffix_in_engine_outputs() -> None:
    assert moisture.WATER_UNIT == "g 水／100 g"
    assert "100 g 聚合物" not in moisture.WATER_MODEL
    outputs = [
        engine.handle_moisture({"smiles": NYLON66, "rh": 0.7}),
        engine.handle_moisture({"smiles": DGEBA, "rh": 0.7}),
        engine.handle_moisture({"smiles": PTFE, "rh": 0.7}),
        engine.handle_moisture({"smiles": PS, "rh": 0.7, "units": [{"smiles": PS, "fraction": 50}, {"smiles": NYLON66, "fraction": 50}], "fractionBasis": "wt"}),
        engine.handle_mixture_moisture({"rh": 0.7, "components": [{"name": "A", "w": 1, "smiles": DGEBA}]}),
    ]
    for code, body in outputs:
        assert code == 200
        assert "100 g 聚合物" not in json.dumps(body, ensure_ascii=False)
