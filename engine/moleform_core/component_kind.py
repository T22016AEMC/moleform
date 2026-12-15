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
NO_LIT_TG = "多官能反應性單體／樹脂（寡聚物路徑）：沒有文獻的未硬化 Tg；結構沒有連接點 *，無法做重複單元的 Tg∞ − K/Mn，不計 Tg、不計入混合 Tg"
NO_TB = "不適用：多官能反應性單體／樹脂會先分解，不給沸點（不用 Joback）"
NO_TM = "不適用：多官能反應性單體／樹脂沒有採用的文獻熔點，不顯示（不用 Joback）"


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
    lit = literature(c["canonicalSmiles"], "tg")
    mp = literature(c["canonicalSmiles"], "melting_point")
    if mp is not None:
        out["tmK"] = mp["value"] + 273.15
    if lit is None:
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
