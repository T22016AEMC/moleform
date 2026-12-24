"""成分類型：小分子或多官能反應性單體／樹脂（寡聚物路徑）（任務 P8-17，D77 補註）。

本程式規則（不是書中的規則）：
- 含連接點 `*` 的成分是聚合物（重複單元），照舊。
- 不含 `*` 的成分：依反應規則表（reaction_rules.csv）會參與反應的官能基（functional_groups.csv），
  同一種官能基有 2 個以上位點，而且平均分子量 ≥ 250 g/mol → 「多官能反應性單體／樹脂」，走寡聚物路徑
  （例如 DGEBA、多官能丙烯酸酯、多官能環氧）。其餘（分子量 < 250 的多官能小分子如 DETA、溶劑、單官能稀釋劑）仍是小分子。
- 使用者可在成分設定的進階區指定「小分子／寡聚物」，覆寫自動判定。

寡聚物路徑：Tg 用文獻值（oligomer_literature.csv，採用＝是），沒有文獻值時不計 Tg（不能做重複單元的 Tg∞－K/Mn，結構沒有 `*`），
不計入混合 Tg 並寫明原因；Tm 只有文獻熔點才給；沸點不給（這類樹脂會先分解）；都不用 Joback。
只依結構圖論與資料表，不為任何特定化合物寫分支（D53）。

任務 P8-19：寡聚物系列的無限分子量 Tg（oligomer_series.csv）。一個系列由「重複單元＋兩個端基」定義：第 n 個成員 ＝
端基 A －（重複單元）× n － 端基 B（n ＝ 0 為最小的成員）。成分的結構與某系列的第 n 個成員相同（標準 SMILES，不看立體）就屬於該系列，
用該系列的無限分子量 Tg 當完全固化 Tg 的網路基準（cure_prediction.network_base）；固化前 Tg 仍用 oligomer_literature.csv 的文獻 Tg。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from rdkit import Chem
from rdkit.Chem import Descriptors

from .crosslink import find_group_sites, load_functional_groups, load_reaction_rules
from .csv_reader import parse_csv
from .tables import read_data_file

OLIGOMER_MIN_MW = 250.0
OLIGOMER_MIN_SITES = 2
KINDS = ("auto", "small", "oligomer")
LITERATURE_FILE = "oligomer_literature.csv"
LITERATURE_COLUMNS = ["id", "名稱", "SMILES", "物性", "採用值", "單位", "原文", "方法", "升溫速率", "出處", "採用", "不採用原因", "review_status", "備註"]

RULE_TEXT = "成分類型（本程式規則，D77 補註）：不含連接點 *、同一種反應性官能基 ≥ 2 個、分子量 ≥ 250 g/mol → 多官能反應性單體／樹脂（寡聚物路徑）"
OLIGOMER_LABEL = "多官能反應性單體／樹脂（寡聚物路徑）"
NO_LIT_TG = "多官能反應性單體／樹脂（寡聚物路徑）：沒有文獻的未硬化 Tg；結構沒有連接點 *，無法做重複單元的「無限分子量 Tg − K/Mn」，不計 Tg、不計入混合 Tg"
NO_TB = "不適用：多官能反應性單體／樹脂會先分解，不給沸點（不用 Joback）"
NO_TM = "不適用：多官能反應性單體／樹脂沒有採用的文獻熔點，不顯示（不用 Joback）"

SERIES_FILE = "oligomer_series.csv"
SERIES_COLUMNS = ["id", "名稱", "重複單元 SMILES", "端基 A SMILES", "端基 B SMILES", "物性", "採用值", "單位", "原文", "方法", "升溫速率", "出處",
                  "採用", "不採用原因", "review_status", "備註"]
SERIES_MAX_N = 500


def _canon(smiles: str) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    return None if mol is None else Chem.MolToSmiles(mol)


@lru_cache(maxsize=1)
def _reactive_groups() -> tuple[dict[str, Any], ...]:
    ids = set()
    for r in load_reaction_rules():
        ids.add(r["group_a"])
        ids.add(r["group_b"])
    return tuple(g for g in load_functional_groups() if g["id"] in ids)


def classify(smiles: str, override: str | None = None) -> dict[str, Any]:
    """{"kind": "polymer"|"small"|"oligomer", "auto": 自動判定, "override": bool, "reason": 文字, "mw": float|None, "groups": {官能基 id: 位點數}}。"""
    if "*" in smiles:
        return {"kind": "polymer", "auto": "polymer", "override": False, "reason": "含連接點 *：聚合物重複單元", "mw": None, "groups": {}}
    mol = Chem.MolFromSmiles(smiles) if smiles.strip() else None
    if mol is None:
        return {"kind": "small", "auto": "small", "override": False, "reason": "結構無法解析，當作小分子", "mw": None, "groups": {}}
    mw = float(Descriptors.MolWt(mol))
    counts = {g["groupId"]: len(g["sites"]) for g in find_group_sites(mol, _reactive_groups(), False)}
    multi = [gid for gid, n in counts.items() if n >= OLIGOMER_MIN_SITES]
    auto = "oligomer" if multi and mw >= OLIGOMER_MIN_MW else "small"
    if auto == "oligomer":
        reason = f"{RULE_TEXT}；分子量 {mw:.0f} g/mol"
    elif multi:
        reason = f"同一種反應性官能基 ≥ 2 個，但分子量 {mw:.0f} g/mol < {OLIGOMER_MIN_MW:.0f}：小分子"
    else:
        reason = "沒有 2 個以上同種的反應性官能基：小分子"
    kind = override if override in ("small", "oligomer") else auto
    if kind != auto:
        reason = f"使用者在成分設定指定為「{'寡聚物' if kind == 'oligomer' else '小分子'}」（自動判定為{'寡聚物' if auto == 'oligomer' else '小分子'}）"
    return {"kind": kind, "auto": auto, "override": kind != auto, "reason": reason, "mw": mw, "groups": counts}


@lru_cache(maxsize=1)
def _literature() -> dict[str, dict[str, dict[str, Any]]]:
    """標準化 SMILES → {物性: 採用的列}（只收「採用＝是」且有採用值的列）。"""
    recs = parse_csv(read_data_file(LITERATURE_FILE))
    if not recs or recs[0] != LITERATURE_COLUMNS:
        raise ValueError(f"{LITERATURE_FILE}：標題列與定義不一致")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for no, rec in enumerate(recs[1:], start=2):
        if len(rec) != len(LITERATURE_COLUMNS):
            raise ValueError(f"{LITERATURE_FILE} 第 {no} 列：欄位數不對")
        row = dict(zip(LITERATURE_COLUMNS, rec))
        if row["review_status"] not in ("pending", "approved"):
            raise ValueError(f"{LITERATURE_FILE} 第 {no} 列：review_status 只能是 pending 或 approved")
        if row["採用"] != "是" or row["採用值"].strip() == "":
            continue
        key = _canon(row["SMILES"])
        if key is None:
            raise ValueError(f"{LITERATURE_FILE} 第 {no} 列：SMILES 無法解析")
        out.setdefault(key, {})[row["物性"]] = {**row, "value": float(row["採用值"])}
    return out


def literature(smiles: str, prop: str) -> dict[str, Any] | None:
    """寡聚物的文獻值（prop：tg、melting_point；單位 °C）；沒有回傳 None。"""
    key = _canon(smiles)
    return None if key is None else _literature().get(key, {}).get(prop)


def oligomer_component_tg(c: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """寡聚物路徑的成分 Tg。base 為 tg_mixing 的小分子結果（kind small、status not-applicable）；回傳換成寡聚物的結果。"""
    out = {**base, "kind": "oligomer", "componentKind": "oligomer", "tmK": None, "kindReason": c.get("_kindReason")}
    series = series_tg_inf(c["canonicalSmiles"])
    if series is not None:
        out["tgInfMw"] = {"tgK": series["value"] + 273.15, "seriesId": series["id"], "seriesName": series["名稱"], "n": series["n"],
                          "source": "；".join(x for x in (series["出處"], f"方法：{series['方法']}" if series["方法"] else "",
                                                          f"升溫速率：{series['升溫速率']}" if series["升溫速率"] else "") if x)}
    lit = literature(c["canonicalSmiles"], "tg")
    mp = literature(c["canonicalSmiles"], "melting_point")
    if mp is not None:
        out["tmK"] = mp["value"] + 273.15
    if lit is None:
        # 任務 P8-42 B：沒有文獻 Tg 的縮水甘油基環氧（≥ 2 個縮水甘油基、≥ 1 個芳香環）用環氧系列式；M 用結構分子量
        from . import uncured_tg as ut

        if ut.is_glycidyl_oligomer(c["canonicalSmiles"]):
            mol = Chem.MolFromSmiles(c["canonicalSmiles"])
            m = float(Descriptors.MolWt(mol))
            tg = ut.epoxy_series_tg_k(m)
            unc = ut.EPOXY_TG_ERROR_K
            basis = "± 20 K 是本程式設定值，不是統計值（檢驗點只有一個，四官能與胺基型環氧沒有公開檢驗點）"
            return {
                **out, "status": "ok", "tgK": tg, "missingReason": None, "flags": [ut.FLAG_EPOXY], "tgSource": "epoxySeries", "tgSourceLabel": ut.EPOXY_SERIES_LABEL,
                "tgModel": ut.EPOXY_SERIES_MODEL,
                "tgNote": f"{ut.EPOXY_SERIES_LABEL}：M ＝ {m:.1f} g/mol（結構分子量），Tg ＝ 371.3 − 39,971 ÷ M ＝ {tg - 273.15:.1f} °C；預估誤差 ±{unc:g} K（{basis}）",
                "tgUncertainty": {"value": unc, "unit": "K", "n": None, "basis": basis},
            }  # fmt: skip
        return {**out, "status": "not-applicable", "tgK": None, "missingReason": NO_LIT_TG}
    detail = "；".join(x for x in (lit["出處"], f"方法：{lit['方法']}" if lit["方法"] else "", f"升溫速率：{lit['升溫速率']}" if lit["升溫速率"] else "") if x)
    return {
        **out,
        "status": "ok",
        "tgK": lit["value"] + 273.15,
        "missingReason": None,
        "flags": ["文獻值"],
        "tgSource": "literature",
        "tgSourceLabel": "文獻值（未硬化樹脂）",
        "tgModel": f"文獻值（未硬化樹脂）：{detail}",
        "tgNote": "文獻值，不計估算誤差（混合 Tg 的 ± 只由其他成分傳遞）",
        "tgUncertainty": {"value": 0.0, "unit": "K", "n": None, "basis": "文獻值，不計估算誤差"},
    }


# ---------------------------------------------------------------- 任務 P8-19：寡聚物系列的無限分子量 Tg


def _flat(mol: Chem.Mol) -> str:
    return Chem.MolToSmiles(mol, isomericSmiles=False)


def _join(a: Chem.Mol, map_a: int, b: Chem.Mol, map_b: int) -> Chem.Mol:
    """a 的連接點（原子對應編號 map_a）接到 b 的連接點（map_b）：兩個連接點的鄰原子以單鍵相連，連接點本身移除。"""
    combo = Chem.RWMol(Chem.CombineMols(a, b))
    na = a.GetNumAtoms()
    da = next(x.GetIdx() for x in combo.GetAtoms() if x.GetIdx() < na and x.GetAtomicNum() == 0 and x.GetAtomMapNum() == map_a)
    db = next(x.GetIdx() for x in combo.GetAtoms() if x.GetIdx() >= na and x.GetAtomicNum() == 0 and x.GetAtomMapNum() == map_b)
    (ra,) = [n.GetIdx() for n in combo.GetAtomWithIdx(da).GetNeighbors()]
    (rb,) = [n.GetIdx() for n in combo.GetAtomWithIdx(db).GetNeighbors()]
    combo.AddBond(ra, rb, Chem.BondType.SINGLE)
    for idx in sorted((da, db), reverse=True):
        combo.RemoveAtom(idx)
    out = combo.GetMol()
    Chem.SanitizeMol(out)
    return out


def series_member(repeat: str, end_a: str, end_b: str, n: int) -> str:
    """第 n 個成員的標準 SMILES（不看立體）。重複單元用 [*:1]、[*:2]；端基 A 的 [*:1] 接重複單元的 [*:1]，端基 B 的 [*:2] 接重複單元的 [*:2]。"""
    chain = Chem.MolFromSmiles(end_a)
    unit = Chem.MolFromSmiles(repeat)
    tail = Chem.MolFromSmiles(end_b)
    open_map = 1
    for _ in range(n):
        chain = _join(chain, open_map, unit, 1)
        open_map = 2
    return _flat(_join(chain, open_map, tail, 2))


@lru_cache(maxsize=1)
def _series() -> tuple[dict[str, Any], ...]:
    recs = parse_csv(read_data_file(SERIES_FILE))
    if not recs or recs[0] != SERIES_COLUMNS:
        raise ValueError(f"{SERIES_FILE}：標題列與定義不一致")
    out = []
    for no, rec in enumerate(recs[1:], start=2):
        if len(rec) != len(SERIES_COLUMNS):
            raise ValueError(f"{SERIES_FILE} 第 {no} 列：欄位數不對")
        row = dict(zip(SERIES_COLUMNS, rec))
        if row["review_status"] not in ("pending", "approved"):
            raise ValueError(f"{SERIES_FILE} 第 {no} 列：review_status 只能是 pending 或 approved")
        if row["採用"] != "是" or row["採用值"].strip() == "":
            continue
        try:
            n0 = Chem.MolFromSmiles(series_member(row["重複單元 SMILES"], row["端基 A SMILES"], row["端基 B SMILES"], 0))
            unit = Chem.MolFromSmiles(row["重複單元 SMILES"])
        except Exception as err:  # noqa: BLE001
            raise ValueError(f"{SERIES_FILE} 第 {no} 列：重複單元或端基接不起來（{err}）") from err
        # 連接點（原子序 0）不計質量，MolWt 即重複單元的質量
        out.append({**row, "value": float(row["採用值"]), "mw0": float(Descriptors.MolWt(n0)), "mwUnit": float(Descriptors.MolWt(unit))})
    return tuple(out)


def series_tg_inf(smiles: str) -> dict[str, Any] | None:
    """成分屬於 oligomer_series.csv 的哪個系列（結構與第 n 個成員相同）；回傳該列與 n（無限分子量 Tg，°C），不屬於任何系列回傳 None。"""
    mol = Chem.MolFromSmiles(smiles) if smiles and "*" not in smiles else None
    if mol is None:
        return None
    key, mw = _flat(mol), float(Descriptors.MolWt(mol))
    for row in _series():
        n = round((mw - row["mw0"]) / row["mwUnit"])
        if 0 <= n <= SERIES_MAX_N and series_member(row["重複單元 SMILES"], row["端基 A SMILES"], row["端基 B SMILES"], n) == key:
            return {**row, "n": n}
    return None
