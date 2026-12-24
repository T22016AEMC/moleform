"""認得、但程式還沒有反應規則的反應基團（任務 P8-46 第一節）。

資料表 `src/data/reactive_motifs.csv`（28 列；內容由使用者提供的附件複製，review_status 全部 pending）：id、中文名、SMARTS、
reactive_atom_maps、applies_to（all／small）、role（reactant／photoinitiator／pag）、advice_zh。

每個成分：
1. 現有官能基表命中的反應原子＝「已認出的原子」。下列 5 個官能基不算已認出：`alkene.terminal`、`amide.nh`、`hydroxyl.alcohol`、
   `aromatic.ch.phenol.ortho_para`、`water`（它們太常見或只是搭配的一方，不該擋住雙鍵、羧酸等 motif）。`*`（聚合物連接點）不算。
2. 依表的列順序比對每個 motif；取 `reactive_atom_maps` 對應的原子為一個位點。位點與已認出的原子、前面列已用掉的原子重疊就略過；
   比對含 `*` 的略過；同一組原子只算一次。
3. `applies_to` 為 small 的列只用在不含 `*` 的成分。
4. 共聚物每個單元、聚合物端基各自檢查（用 analyze_component 已拆出的單元與端基結構，與官能基分析同一套做法）。

只做辨識；不新增反應規則、溫度或活化能（P8-47 才做）。判定文字（缺搭配成分、尚未支援、真的沒有反應基團）見本檔後半的 `unpaired_judgement`。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Mapping, Sequence

from rdkit import Chem

from .csv_reader import ColumnDef, TableDef, read_table
from .tables import TableDataError, read_data_file
from .vw import raw_matches

MOTIFS_FILE = "reactive_motifs.csv"
ROLES = ("reactant", "photoinitiator", "pag")
APPLIES = ("all", "small")
# 這 5 個官能基的命中原子不擋 motif（任務卡第一節 1）
NOT_RECOGNIZED = frozenset({"alkene.terminal", "amide.nh", "hydroxyl.alcohol", "aromatic.ch.phenol.ortho_para", "water"})


def _s(name: str) -> ColumnDef:
    return {"name": name, "kind": "string"}


MOTIFS_TABLE: TableDef = {
    "file": MOTIFS_FILE,
    "columns": [_s("id"), _s("name_zh"), _s("smarts"), {"name": "reactive_atom_maps", "kind": "intList"}, _s("applies_to"), _s("role"), _s("advice_zh"), _s("review_status")],
}


@lru_cache(maxsize=1)
def load_motifs() -> tuple[dict[str, Any], ...]:
    res = read_table(MOTIFS_TABLE, read_data_file(MOTIFS_FILE).lstrip("﻿"))
    if res["issues"]:
        raise TableDataError(res["issues"])
    rows = tuple(res["rows"])
    seen: set[str] = set()
    for r in rows:
        if r["id"] in seen:
            raise TableDataError([f"{MOTIFS_FILE} 的 id 重複：{r['id']}"])
        seen.add(r["id"])
        if r["role"] not in ROLES or r["applies_to"] not in APPLIES:
            raise TableDataError([f"{MOTIFS_FILE} 的 {r['id']}：role 只能是 {'、'.join(ROLES)}；applies_to 只能是 {'、'.join(APPLIES)}"])
    return rows


@lru_cache(maxsize=None)
def _query(smarts: str) -> tuple[Chem.Mol, list[int]]:
    from .crosslink import query_atom_maps  # 迴圈引用：crosslink 匯入本模組，所以在函式內匯入

    q = Chem.MolFromSmarts(smarts)
    if q is None:
        raise TableDataError([f"{MOTIFS_FILE} 的 SMARTS 無法解析：{smarts}"])
    return q, query_atom_maps(smarts)


def recognized_atoms(group_sites: Sequence[Mapping[str, Any]]) -> set[int]:
    """已認出的原子：官能基位點的反應原子（扣掉 5 個不算的官能基）。"""
    out: set[int] = set()
    for g in group_sites:
        if g["groupId"] in NOT_RECOGNIZED:
            continue
        for site in g["sites"]:
            out.update(site)
    return out


_ORIG = "_p846_orig"
_COPY = "_p846_copy"


def chain_recognized_atoms(mol: Chem.Mol, groups: Sequence[Mapping[str, Any]] | None = None) -> set[int]:
    """任務 P8-46 補修：重複單元的連接點把官能基切開時（例如聚醯胺酸的兩個醯胺酸，其中一個醯胺剛好被 * 切開），
    單元本身認不出它。做法：恰有兩個 * 的重複單元，頭尾相接成三個單元的片段，取中間那個單元；在片段上用官能基表找反應原子
    （同樣排除 5 個弱官能基），對應回原單元的原子編號。接不起來（不是恰兩個 *、* 不是單鍵連一個原子、鍵型不合、無法整理）回空集合。
    只取中間單元的原子；片段兩端剩下的 * 不參與（含 * 的比對略過）。"""
    dummies = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]
    if len(dummies) != 2:
        return set()
    head, tail = dummies
    ends = []
    for d in (head, tail):
        atom = mol.GetAtomWithIdx(d)
        if atom.GetDegree() != 1:
            return set()
        bond = atom.GetBonds()[0]
        ends.append((atom.GetNeighbors()[0].GetIdx(), bond.GetBondType()))
    if ends[0][1] != ends[1][1] or ends[0][1] != Chem.BondType.SINGLE:
        return set()
    from .crosslink import find_group_sites, load_functional_groups  # 迴圈引用：crosslink 匯入本模組，所以在函式內匯入

    n = mol.GetNumAtoms()
    try:
        combo = Chem.Mol()
        for k in range(3):
            copy = Chem.Mol(mol)
            for a in copy.GetAtoms():
                a.SetIntProp(_ORIG, a.GetIdx())
                a.SetIntProp(_COPY, k)
            combo = Chem.CombineMols(combo, copy)
        rw = Chem.RWMol(combo)
        for k in range(2):  # 單元 k 的尾接單元 k+1 的頭
            rw.AddBond(k * n + ends[1][0], (k + 1) * n + ends[0][0], Chem.BondType.SINGLE)
        # 被接起來的四個 *（單元 0 的尾、單元 1 的頭與尾、單元 2 的頭）移除；由大到小，編號才不會錯位
        for idx in sorted([n * 0 + tail, n * 1 + head, n * 1 + tail, n * 2 + head], reverse=True):
            rw.RemoveAtom(idx)
        frag = rw.GetMol()
        Chem.SanitizeMol(frag)
    except Exception:  # noqa: BLE001
        return set()
    found = find_group_sites(frag, load_functional_groups() if groups is None else groups, True)
    out: set[int] = set()
    for g in found:
        if g["groupId"] in NOT_RECOGNIZED:
            continue
        for site in g["sites"]:
            for a in site:
                atom = frag.GetAtomWithIdx(a)
                if atom.GetIntProp(_COPY) == 1:
                    out.add(atom.GetIntProp(_ORIG))
    return out


def find_motif_sites(
    mol: Chem.Mol,
    group_sites: Sequence[Mapping[str, Any]],
    motifs: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """在一個結構上找每個 motif 的位點。group_sites：同一個結構的官能基辨識結果（`find_group_sites` 的回傳）。
    回傳只含有位點的 motif：{motifId, sites: [[原子編號…], …]}（原子編號依 reactive_atom_maps 的順序）。
    已認出的原子除了 group_sites，還含「頭尾相接成三個單元後、中間單元上認出的原子」（`chain_recognized_atoms`）。"""
    rows = load_motifs() if motifs is None else motifs
    dummies = {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0}
    small = not dummies
    taken = recognized_atoms(group_sites) | chain_recognized_atoms(mol)
    out: list[dict[str, Any]] = []
    for m in rows:
        if m["applies_to"] == "small" and not small:
            continue
        query, maps = _query(m["smarts"])
        idx = [maps.index(k) if k in maps else -1 for k in m["reactive_atom_maps"]]
        if any(k < 0 for k in idx):
            raise TableDataError([f"{MOTIFS_FILE} 的 {m['id']}：reactive_atom_maps 與 SMARTS 不符"])
        seen: set[tuple[int, ...]] = set()
        sites: list[list[int]] = []
        for atoms in raw_matches(mol, query):
            if any(a in dummies for a in atoms):
                continue
            site = [atoms[k] for k in idx]
            if any(a in taken for a in site):
                continue
            key = tuple(sorted(site))
            if key in seen:
                continue
            seen.add(key)
            sites.append(site)
        if sites:
            out.append({"motifId": m["id"], "sites": sites})
            for s in sites:
                taken.update(s)  # 後面的列不能再用同一個原子
    return out


def _structure(smiles: str) -> Chem.Mol | None:
    try:
        return Chem.MolFromSmiles(smiles)
    except Exception:  # noqa: BLE001
        return None


def analyze_component_motifs(
    analysis: Mapping[str, Any],
    group_sites: Sequence[Mapping[str, Any]],
    motifs: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """一個成分的 motif。analysis 是 `analyze_component` 的結果（結構文字、共聚物單元與端基）。
    回傳 [{motifId, nameZh, role, adviceZh, count, sites, unitSites, endSites}]：
    小分子與一般聚合物 sites 是（重複單元）結構上的位點；共聚物 sites 是第一種單元的位點，unitSites 是各單元的位點，
    count 是每個平均重複單元的位點數 Σ x_i·(單元 i 的位點數)；endSites 是兩個端基各自的位點（沒填為 None）。"""
    rows = load_motifs() if motifs is None else motifs
    info = {m["id"]: m for m in rows}
    mol = _structure(analysis["source"])
    if mol is None:
        return []
    main = {r["motifId"]: r["sites"] for r in find_motif_sites(mol, group_sites, rows)}
    units = analysis.get("units")
    unit_hits: list[dict[str, list[list[int]]]] | None = None
    if units is not None and len(units) > 1:
        unit_hits = []
        for u in units:
            um = _structure(u["smiles"])
            unit_hits.append({} if um is None else {r["motifId"]: r["sites"] for r in find_motif_sites(um, u["groups"], rows)})
        main = unit_hits[0]  # 共聚物：主結構是整條 SMILES，位點以第一種單元為準（與官能基分析相同）
    end_hits: list[dict[str, list[list[int]]] | None] | None = None
    if analysis.get("ends") is not None:
        end_hits = []
        for e in analysis["ends"]:
            if e is None:
                end_hits.append(None)
                continue
            em = _structure(e["smiles"])
            end_hits.append({} if em is None else {r["motifId"]: r["sites"] for r in find_motif_sites(em, e["groups"], rows)})
    out: list[dict[str, Any]] = []
    for m in rows:
        mid = m["id"]
        in_units = unit_hits is not None and any(mid in h for h in unit_hits)
        in_ends = end_hits is not None and any(h is not None and mid in h for h in end_hits)
        if mid not in main and not in_units and not in_ends:
            continue
        if unit_hits is not None:
            count = 0.0
            for u, h in zip(units, unit_hits):  # type: ignore[arg-type]
                count = count + u["molFraction"] * len(h.get(mid, []))
        else:
            count = float(len(main.get(mid, [])))
        out.append(
            {
                "motifId": mid,
                "nameZh": info[mid]["name_zh"],
                "role": info[mid]["role"],
                "adviceZh": info[mid]["advice_zh"],
                "count": count,
                "sites": main.get(mid, []),
                "unitSites": None if unit_hits is None else [h.get(mid, []) for h in unit_hits],
                "endSites": None if end_hits is None else [None if h is None else h.get(mid, []) for h in end_hits],
            }
        )
    return out


# ---------- 判定文字（任務卡第二節） ----------

NO_REACTIVE_GROUP_TEXT = "沒有反應基團，不會反應"
EXTRA_PREFIX = "另有未計入的反應基團："
SELF_POLYMERIZE_NOTE = "高溫下可能不加起始劑就自行聚合，程式目前沒有計算。"
SINGLE_CHAIN_NOTE = "單獨聚合會變成長鏈，不會交聯；需要兩個以上雙鍵的成分。"
MAY_CROSSLINK_NOTE = "可能進一步交聯。"
NOT_COUNTED_NOTE = "程式還沒有這個反應的規則，沒有計入凝膠與網路。"

# 官能基 → （需要的搭配, 缺的是起始劑或光酸）。文字照任務卡第二節「搭配文字」；tag：radical＝缺自由基起始劑、pag＝缺光酸
NEEDS: dict[str, tuple[str, str | None]] = {
    "acrylate": ("自由基起始劑（熱或光）", "radical"),
    "methacrylate": ("自由基起始劑（熱或光）", "radical"),
    "acrylamide": ("自由基起始劑（熱或光）", "radical"),
    "styrene": ("自由基起始劑（熱或光）", "radical"),
    "ether.epoxide": ("酚、胺、酸酐等硬化劑，或光酸產生劑", "pag"),
    "ether.oxetane": ("光酸產生劑", "pag"),
    "alkene.allyl": ("馬來醯亞胺，或硫醇＋起始劑", None),
    "alkene.propenyl.aryl": ("馬來醯亞胺", None),
    "norbornene": ("硫醇＋起始劑", None),
    "vinyl.ether": ("硫醇＋起始劑", None),
    "thiol": ("烯丙基、丙烯酸酯、降冰片烯或乙烯基醚，再加起始劑", None),
    "silane.hydride": ("乙烯基化合物＋鉑觸媒", None),
    "hydroxyl.phenolic": ("環氧、異氰酸酯或三聚氰胺類交聯劑", None),
    "amine.primary.aliphatic": ("環氧、異氰酸酯或馬來醯亞胺", None),
    "amine.primary.aromatic": ("環氧、異氰酸酯或馬來醯亞胺", None),
    "amine.secondary.aliphatic": ("環氧、異氰酸酯或馬來醯亞胺", None),
    "amine.secondary.aromatic": ("環氧、異氰酸酯或馬來醯亞胺", None),
    "anhydride": ("環氧", None),
    "isocyanate": ("醇、酚或胺", None),
    "melamine.methylol": ("含 OH 的成分", None),
    "melamine.alkoxymethyl": ("含 OH 的成分", None),
    "silane.alkoxy": ("水分（膜中或空氣中的水）", None),
    "hmta": ("酚醛樹脂", None),
}
# 只命中這三個官能基時算「沒有反應基團」，但說明寫「有{名稱}，加入{搭配}才會反應」（搭配依 reaction_rules.csv 裡以它為一方的規則整理）
WEAK_NEEDS: dict[str, str] = {
    "hydroxyl.alcohol": "異氰酸酯或三聚氰胺類交聯劑",
    "amide.nh": "三聚氰胺類交聯劑",
    "aromatic.ch.phenol.ortho_para": "HMTA、含羥甲基的酚樹脂或苯并㗁嗪",
}
RADICAL_GROUPS = ("acrylate", "methacrylate", "acrylamide", "styrene")
DOUBLE_MOTIFS = ("double.ring", "double.chain")
INITIATOR_GROUPS = ("initiator.thermal", "initiator.photo")
SELF_POLYMERIZE_CLASSES = ("三級胺", "咪唑")


def short_name(name: str) -> str:
    """官能基中文名去掉括號裡的式子（「丙烯酸酯基（CH2=CH–C(=O)O–）」→「丙烯酸酯基」）。"""
    for sep in ("（", "("):
        i = name.find(sep)
        if i > 0:
            return name[:i].strip()
    return name


def _drop_paired(sites: Sequence[Sequence[int]], marked: set[int] | None) -> list[list[int]]:
    """已經因為配對而標記的原子（例如端烯參與矽氫化）不再算「尚未支援」。"""
    if not marked:
        return [list(s) for s in sites]
    return [list(s) for s in sites if not any(a in marked for a in s)]


def unpaired_judgement(
    analyses: Sequence[Mapping[str, Any]],
    motif_hits: Mapping[str, Sequence[Mapping[str, Any]]],
    pairs: Sequence[Mapping[str, Any]],
    marks: Mapping[str, set[int]],
    unit_marks: Mapping[str, list[set[int]]],
    end_marks: Mapping[str, list[set[int]]],
    group_names: Mapping[str, str],
    class_hits: Any,
) -> dict[str, Any]:
    """沒被配對的反應基團與認得但還沒規則的 motif（只描述，不判定整個配方）。
    motif_hits：成分 id → analyze_component_motifs 的結果。marks／unit_marks／end_marks：配對標記的原子（與 crosslink 的標記同一份）。
    class_hits：函式，催化劑類別名稱 → 配方中命中的成分 [{id, name}]。
    回傳 {missing, unsupported, weak, clauses, items, notes, kind}：
    missing＝已認出但缺搭配（第 1 種）；unsupported＝尚未支援的 motif（第 2 種，role 為 reactant）；
    clauses＝沒有任何配對時的判定句子（第 1、2 種，依序）；items＝有配對時接在原判定後的條目；notes＝點開的說明；
    kind＝'missing_partner'（有第 1 種）、'unsupported'（只有第 2 種）、'none'（第 3 種：真的沒有反應基團）。"""
    paired = {(p["a"]["componentId"], p["a"]["groupId"]) for p in pairs} | {(p["b"]["componentId"], p["b"]["groupId"]) for p in pairs if p["b"] is not None}
    pi_motifs: list[tuple[str, str, str]] = []  # （role, 中文名, 成分名）
    unsupported: list[dict[str, Any]] = []
    for a in analyses:
        for m in motif_hits.get(a["id"], []):
            if m["role"] != "reactant":
                pi_motifs.append((m["role"], m["nameZh"], a["name"]))
                continue
            units = m["unitSites"]
            if units is not None:
                ums = unit_marks.get(a["id"], [set() for _ in units])
                left = sum(len(_drop_paired(s, ums[k] if k < len(ums) else None)) for k, s in enumerate(units))
            else:
                left = len(_drop_paired(m["sites"], marks.get(a["id"])))
            ends = m["endSites"]
            ems = end_marks.get(a["id"])
            end_left = 0 if ends is None else sum(len(_drop_paired(s, (ems[k] if ems is not None and k < len(ems) else None))) for k, s in enumerate(ends) if s is not None)
            if left + end_left == 0:
                continue
            unsupported.append({"componentId": a["id"], "componentName": a["name"], "motifId": m["motifId"], "nameZh": m["nameZh"], "adviceZh": m["adviceZh"], "count": left + end_left})
    has_initiator = any(any(g["groupId"] in INITIATOR_GROUPS for g in a["groups"]) for a in analyses) or any(r == "photoinitiator" for r, _n, _c in pi_motifs)
    pi_names = [n for r, n, _c in pi_motifs if r == "photoinitiator"]
    pag_names = [n for r, n, _c in pi_motifs if r == "pag"]
    # 第 1 種：已認出、但缺搭配
    missing: list[dict[str, Any]] = []
    weak: list[dict[str, Any]] = []
    for a in analyses:
        for g in a["groups"]:
            gid = g["groupId"]
            if (a["id"], gid) in paired:
                continue
            name = short_name(group_names.get(gid, gid))
            if gid in NEEDS:
                needs, tag = NEEDS[gid]
                clause = f"缺少搭配成分：{name}需要{needs}"
                item = f"{name}（缺少搭配：{needs}）"
                if tag == "radical" and pi_names:
                    clause = f"配方有{pi_names[0]}，但程式還沒支援這種起始劑"
                    item = f"{name}（配方有{pi_names[0]}，但程式還沒支援這種起始劑）"
                elif tag == "pag" and pag_names:
                    clause = f"配方有{pag_names[0]}，但程式還沒支援這種光酸"
                    item = f"{name}（配方有{pag_names[0]}，但程式還沒支援這種光酸）"
                elif gid == "ether.epoxide":
                    selfcat = [h["name"] for cls in SELF_POLYMERIZE_CLASSES for h in class_hits(cls)]
                    if selfcat:
                        who = "、".join(dict.fromkeys(selfcat))
                        clause = f"環氧可能在{who}作用下自行聚合，程式目前沒有計算。"
                        item = f"{name}（可能在{who}作用下自行聚合，程式目前沒有計算）"
                missing.append({"componentId": a["id"], "componentName": a["name"], "groupId": gid, "groupName": name, "needs": needs, "tag": tag, "clause": clause, "item": item})
            elif gid in WEAK_NEEDS:
                weak.append({"componentId": a["id"], "componentName": a["name"], "groupId": gid, "groupName": name, "needs": WEAK_NEEDS[gid]})
    # 同一句不重複（兩個成分都有同一種官能基時）
    clauses: list[str] = []
    for c in [m["clause"] for m in missing]:
        if c not in clauses:
            clauses.append(c)
    items: list[str] = []
    for c in [m["item"] for m in missing]:
        if c not in items:
            items.append(c)
    if unsupported:
        by_comp: dict[str, list[str]] = {}
        for u in unsupported:
            by_comp.setdefault(u["componentName"], [])
            if u["nameZh"] not in by_comp[u["componentName"]]:
                by_comp[u["componentName"]].append(u["nameZh"])
        parts = [f"{n}（{comp}）" for comp, names in by_comp.items() for n in names]
        clauses.append("有尚未支援的反應基團：" + "、".join(parts))
        items.extend(parts)
    # 說明
    notes: list[str] = []
    seen_adv: set[tuple[str, str]] = set()
    for u in unsupported:
        k = (u["componentId"], u["motifId"])
        if k in seen_adv:
            continue
        seen_adv.add(k)
        notes.append(f"{u['componentName']}：{u['nameZh']}——{u['adviceZh']}；{NOT_COUNTED_NOTE}")
    for r, n, comp in pi_motifs:
        notes.append(f"{comp}：認得是{n}，但還沒接到反應規則")
    radical_open = any(m["groupId"] in RADICAL_GROUPS for m in missing) or any(u["motifId"] in DOUBLE_MOTIFS for u in unsupported)
    if radical_open and not has_initiator:
        notes.append(SELF_POLYMERIZE_NOTE)
    for a in analyses:
        if a["isPolymer"]:
            continue
        open_radical = sum(len(g["sites"]) for g in a["groups"] if g["groupId"] in RADICAL_GROUPS and (a["id"], g["groupId"]) not in paired)
        if open_radical == 0:
            continue
        doubles = sum(u["count"] for u in unsupported if u["componentId"] == a["id"] and u["motifId"] in DOUBLE_MOTIFS)
        if open_radical == 1 and doubles == 0:
            notes.append(f"{a['name']}：{SINGLE_CHAIN_NOTE}")
        elif open_radical + doubles >= 2:
            notes.append(f"{a['name']}：{MAY_CROSSLINK_NOTE}")
    kind = "missing_partner" if missing else ("unsupported" if unsupported else "none")
    if kind == "none" and not pairs:  # 只在整個配方沒有任何配對時才補這一句；有配對的配方不加（酚環空位等在配方裡本來就常見）
        for w in weak:
            notes.append(f"{w['componentName']}：有{w['groupName']}，加入{w['needs']}才會反應")
    return {"kind": kind, "missing": missing, "unsupported": unsupported, "weak": weak, "clauses": clauses, "items": items, "notes": notes}
