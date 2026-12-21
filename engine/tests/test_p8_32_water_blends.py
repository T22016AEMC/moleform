"""任務 P8-32：溶劑表的 water_miscibility、含水雙溶劑只列與水互溶的溶劑。只用公開代表結構（D75）。"""

from __future__ import annotations

import pytest

from moleform_core import solvent_suggest as ss
from moleform_core import solvents as sv

NOVOLAC_UNIT = "[*:1]c1cc(C[*:2])ccc1O"  # 苯酚酚醛的重複單元（公開代表結構）
HSP_NOVOLAC = {"deltaD": 19.7213, "deltaP": 8.1353, "deltaH": 13.5167}  # 該單元的 SP2008 HSP（與 P8-31 配方①同）

MISCIBLE = {"nmp", "dmac", "dmf", "dmso", "gbl", "acetone", "ethanol", "ipa", "thf", "pgme", "ethyl_lactate", "water"}
PARTIAL = {"cyclohexanone", "cyclopentanone", "mek", "pgmea", "ethyl_acetate"}
_REAL_TEXT = sv.read_data_file(sv.SOLVENTS_FILE)
IMMISCIBLE = {"toluene", "xylene", "anisole", "butyl_acetate", "mibk", "2_heptanone"}


def test_water_miscibility_table() -> None:
    table = sv.load_solvents()
    assert len(table) == 23
    for sid, s in table.items():
        rows = s.values["water_miscibility"]
        assert len(rows) == 1
        r = rows[0]
        assert r.unit == "分類" and r.review_status == "approved" and "Claude 2026-12-21 審核（使用者委託）" in r.notes
        assert r.source == "Claude 依常用溶劑手冊的一般分類整理，2026-12-21"
    for ids, value in ((MISCIBLE, "miscible"), (PARTIAL, "partial"), (IMMISCIBLE, "immiscible")):
        assert {sid for sid in table if sv.water_miscibility(sid) == value} == ids
    assert MISCIBLE | PARTIAL | IMMISCIBLE == set(table)
    assert sv.water_miscibility("not_a_solvent") is None


def _table_text(extra_rows: str = "", drop_water_of: str | None = None) -> str:
    text = _REAL_TEXT
    if drop_water_of is not None:
        text = "\n".join(l for l in text.split("\n") if not (l.startswith(drop_water_of + ",") and ",water_miscibility," in l))
    return text + extra_rows


def _load_from(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr(sv, "read_data_file", lambda name: text)
    sv.load_solvents.cache_clear()


@pytest.fixture(autouse=True)
def _restore_cache() -> object:
    yield
    sv.load_solvents.cache_clear()


def test_format_check_rejects_bad_value(monkeypatch: pytest.MonkeyPatch) -> None:
    text = _table_text().replace("water_miscibility,partial,", "water_miscibility,sometimes,", 1)
    _load_from(monkeypatch, text)
    with pytest.raises(sv.SolventTableError) as ei:
        sv.load_solvents()
    assert any("water_miscibility 只能是" in str(i) for i in ei.value.issues)


def test_format_check_requires_exactly_one_row(monkeypatch: pytest.MonkeyPatch) -> None:
    _load_from(monkeypatch, _table_text(drop_water_of="nmp"))
    with pytest.raises(sv.SolventTableError) as ei:
        sv.load_solvents()
    assert any("nmp" in str(i) and "恰好一列" in str(i) for i in ei.value.issues)
    sv.load_solvents.cache_clear()
    dup = "nmp,N-Methyl-2-pyrrolidone (NMP),N-甲基吡咯烷酮,872-50-4,CN1CCCC1=O,water_miscibility,miscible,分類,25,self,x,y,,pending,self：z\n"
    _load_from(monkeypatch, _table_text(dup))
    with pytest.raises(sv.SolventTableError) as ei:
        sv.load_solvents()
    assert any("nmp" in str(i) and "恰好一列" in str(i) for i in ei.value.issues)


def test_other_properties_still_numeric(monkeypatch: pytest.MonkeyPatch) -> None:
    # 只有 water_miscibility 放寬為文字；其他物性的值不是數字仍然不合格（js_number → NaN 不會被當成文字收下）
    text = _table_text().replace(",density,0.969,", ",density,abc,", 1)
    _load_from(monkeypatch, text)
    with pytest.raises(sv.SolventTableError) as ei:
        sv.load_solvents()
    assert any("數值欄位不是數字" in str(i) for i in ei.value.issues)


@pytest.fixture(scope="module")
def suggestions() -> dict:
    return ss.suggest_solvents(NOVOLAC_UNIT, HSP_NOVOLAC)


@pytest.fixture(scope="module")
def unfiltered() -> dict:
    orig = ss.water_pair_allowed
    ss.water_pair_allowed = lambda a, b: True  # type: ignore[assignment]
    try:
        return ss.suggest_solvents(NOVOLAC_UNIT, HSP_NOVOLAC)
    finally:
        ss.water_pair_allowed = orig  # type: ignore[assignment]


def _ids(row: dict) -> tuple[str, str]:
    return row["solvents"][0]["id"], row["solvents"][1]["id"]


def test_water_pairs_only_with_miscible(suggestions: dict) -> None:
    water_pairs = [r for r in suggestions["pairs"] if "water" in _ids(r)]
    assert water_pairs, "這個情境要有含水的候選，否則測不到規則"
    for r in water_pairs:
        other = next(x for x in _ids(r) if x != "water")
        assert other in MISCIBLE
    assert not any("water" in _ids(r) and (set(_ids(r)) & (PARTIAL | IMMISCIBLE)) for r in suggestions["pairs"])


def test_filter_removes_exactly_the_excluded_water_pairs(suggestions: dict, unfiltered: dict) -> None:
    key = lambda r: (*_ids(r), r["volumePct"][0])  # noqa: E731
    before = {key(r): r for r in unfiltered["pairs"]}
    after = {key(r): r for r in suggestions["pairs"]}
    removed = set(before) - set(after)
    assert removed and set(after) <= set(before)
    for k in removed:  # 被拿掉的都含水，且另一個溶劑是 partial／immiscible
        assert "water" in k[:2] and (set(k[:2]) - {"water"}) <= (PARTIAL | IMMISCIBLE)
    assert all(before[k] == after[k] for k in after)  # 其餘的數值逐項相同
    assert [key(r) for r in suggestions["pairs"]] == [k for k in (key(r) for r in unfiltered["pairs"]) if k in after]  # 排序不變


def test_counts_and_singles(suggestions: dict, unfiltered: dict) -> None:
    c, u = suggestions["counts"], unfiltered["counts"]
    assert u["pairCandidates"] == 2277 and u["waterPairsExcluded"] == 0
    assert c["waterPairsExcluded"] == 11 * 9 and c["pairCandidates"] == 2277 - 99
    # 不含水的雙溶劑候選數與 P8-31 相同：23 個溶劑扣掉水 → 22 × 21 / 2 組 × 9 個比例；含水的只剩 11 組互溶的
    assert c["pairCandidates"] - 11 * 9 == 22 * 21 // 2 * len(ss.RATIOS)
    assert [s for s in unfiltered["singles"]] == suggestions["singles"]  # 單一溶劑不受影響
    assert [r for r in unfiltered["pairs"] if "water" not in _ids(r)] == [r for r in suggestions["pairs"] if "water" not in _ids(r)]
    assert "含水的雙溶劑只列與水互溶的溶劑" in suggestions["notes"]


def test_water_single_solvent_still_listed() -> None:
    # 水當單一溶劑照常列出：用 δH 很高的假想聚合物與大 R0 的聚合物（PVA 重複單元，書 Table 7.8 有 R0）
    res = ss.suggest_solvents("[*:1]CC([*:2])O", {"deltaD": 15.5, "deltaP": 16.0, "deltaH": 40.0})
    assert "water" in {s["solvents"][0]["id"] for s in res["singles"]}
