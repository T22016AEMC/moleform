"""吸濕性（25 °C 平衡含水量，van Krevelen 基團貢獻）。任務 P6B（PLAN 6.5；D62：新計算直接寫在 Python，沒有 TypeScript 對應）。

方法（van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 18.3.4 節，書頁 689–691）：
- Table 18.14（引 Barrie 1968）：非晶聚合物每結構基團在相對濕度 0.3／0.5／0.7／0.9／1.0 下的莫耳含水量（mol 水／mol 基團，25 °C）。
- 每重複單元的莫耳含水量 = Σ（基團數 × 表值）；g 水／100 g 聚合物 = 莫耳含水量 × 18 ÷ M × 100（水的分子量 18，Example 18.4；M = 重複單元分子量，
  vm.unit_mass_of，本專案原子量表）。
- 結晶度：S = S_a·(1 − x_c)（式 18.15，書頁 663；Example 18.4 用它處理半結晶尼龍 6,6）。
- 表中沒有的基團視為無貢獻，但一律列出「未涵蓋基團」並警告，不靜默忽略；書中括號值標「書中括號值（不確定）」；書中空白的格子（–NH3⁺ 在 0.3、0.5、1.0，
  –COO⁻ 在 0.9、1.0）無值，回報缺值，不內插。
- 結果是參考趨勢：25 °C、非晶區基團加成，不含溫度、聚合物間氫鍵可及性等影響（書頁 689：可及性與結晶度使基團數與溶解度沒有簡單關係）。
"""

from __future__ import annotations

from typing import Any

from rdkit import Chem

from . import vm as _vm
from .mol_graph import mol_from_smiles, read_graph
from .repeat_cut import all_cuts, best_cut
from .tg import _describe_atom, _symbol_of
from .y_tables import WATER_RH, WaterGroup, load_water_groups

WATER_MODEL = (
    "van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 18.3.4 節 Table 18.14（引 Barrie 1968）："
    "g 水／100 g = 100·18·Σ(基團數×莫耳含水量) ÷ M（M＝重複單元或分子的質量；小分子以分子為單位）；結晶度修正 S = S_a(1 − x_c)（式 18.15，Example 18.4）"
)
WATER_DISCLAIMER = (
    "本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。"
)
WATER_NOTES = "25 °C、非晶區、參考趨勢"
WATER_MOLAR_MASS = 18.0
WATER_UNIT = "g 水／100 g"  # 任務 P8-27：小分子也算，單位統一（書中公式的寫法「g 水／100 g 聚合物」只留在方法說明）
NO_GROUPS_REASON = "所有基團都不在 Table 18.14，算不出"


def check_rh(rh: object) -> float:
    """RH 只允許 Table 18.14 的 0.3、0.5、0.7、0.9、1.0；其他拒絕（ValueError）。"""
    if isinstance(rh, bool) or not isinstance(rh, (int, float)):
        raise ValueError("相對濕度 rh 必須是數字")
    for allowed in WATER_RH:
        if abs(float(rh) - allowed) < 1e-9:
            return allowed
    raise ValueError("相對濕度只允許 Table 18.14 的 0.3、0.5、0.7、0.9、1.0")


def check_crystallinity(x: object) -> float | None:
    if x is None:
        return None
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError("結晶度 crystallinity 必須是 0～1 的數字")
    if not 0.0 <= float(x) <= 1.0:
        raise ValueError("結晶度 crystallinity 必須在 0～1 之間（例如 70% 填 0.7）")
    return float(x)


def _ordered_groups() -> list[tuple[WaterGroup, Chem.Mol]]:
    out: list[tuple[WaterGroup, Chem.Mol]] = []
    for order, grp in enumerate(load_water_groups()):
        q = Chem.MolFromSmarts(grp.smarts)
        if q is None:
            raise ValueError(f"吸濕性基團表的 SMARTS 無法解析：{grp.smarts}")
        out.append((grp, q))
    # 原子數多的基團先配對；同樣大小依資料表順序（穩定排序）
    out.sort(key=lambda t: -t[1].GetNumAtoms())
    return out


def _plain_atom(mol: Chem.Mol, idx: int) -> str:
    """未涵蓋原子的白話說明（任務 P8-26）：元素、相連的原子、氫數；例：「C（連接 C、C、C、C，沒有氫）」。"""
    atom = mol.GetAtomWithIdx(idx)
    near = sorted("連接點" if n.GetAtomicNum() == 0 else n.GetSymbol() for n in atom.GetNeighbors())
    h = atom.GetTotalNumHs()
    return f"{atom.GetSymbol()}（連接 {'、'.join(near) if near else '無'}，{'沒有氫' if h == 0 else f'{h} 個氫'}）"


def _invalid(smiles: str, message: str) -> dict[str, Any]:
    return {"status": "invalid", "smiles": smiles, "message": message}


def _moisture_score(result: dict[str, Any]) -> tuple[int, int, int]:
    """（未涵蓋的原子數，基團數，－Σ 原子數²）：同一種基團出現幾次就算幾個（groups 內每一項的 atoms 是各次出現的原子索引）。
    Table 18.14 允許缺基團，只比基團數會獎勵丟掉基團的切法，所以未涵蓋的原子數排最前面（任務 P8-38 補充決定）。"""
    n = 0
    sq = 0
    for g in result.get("groups") or []:
        for match in g.get("atoms") or []:
            n += 1
            sq += len(match) ** 2
    return len(result.get("uncovered") or []), n, -sq


_APPROX_SMARTS = [Chem.MolFromSmarts(s) for s in ("[OX2][CX3](=[OX1])[OX2]", "[OX2][CX3](=[OX1])[NX3]")]  # 碳酸酯、胺酯
APPROX_NOTE = "表中沒有碳酸酯與胺酯，以相近基團估算"


def has_carbonate_or_urethane(smiles: str) -> bool:
    """結構（依使用者寫法）含碳酸酯或胺酯：Table 18.14 沒有這兩種基團，結果是以酯、醚、醯胺的值近似（任務 P8-38 補充決定）。"""
    for cut in all_cuts(smiles) if isinstance(smiles, str) else []:  # 畫在連接點上的碳酸酯、胺酯要換一種切法才看得到完整基團
        mol = mol_from_smiles(cut.smiles)
        if mol is not None and any(mol.HasSubstructMatch(q) for q in _APPROX_SMARTS):
            return True
    return False


# 任務 P11-4：未涵蓋、但會吸水的原子。不列入：三級胺氮、醚與硫醚、矽氧、鹵素（吸水少，照舊以零計）
_POLAR_UNCOVERED = [Chem.MolFromSmarts(s) for s in ("[OX1]", "[#8;!H0]", "[#7;!H0]", "[#7;+]", "[n;!$(n1cncnc1)]")]  # 三聚氰胺的三嗪環照舊以零計（任務 P8-51 已用公開值校準）
# 照舊計算的例外：碳酸酯、胺酯（以相近基團近似）；酸酐、異氰酸酯（固化時反應掉，產物的基團另外計入）
_POLAR_EXEMPT = [*_APPROX_SMARTS, Chem.MolFromSmarts("[CX3](=[OX1])[OX2][CX3](=[OX1])"), Chem.MolFromSmarts("[NX2]=[CX2]=[OX1]")]
POLAR_UNCOVERED_REASON = "書的表沒有這個結構中會吸水的基團（例如醯亞胺、碸基、三級醯胺、含氮芳香環），當成零會嚴重低估，所以不列"
# 只對小分子（固化劑）：二級胺 N–H 與碸基照舊以零計；脂肪胺、DDS 固化的環氧已和公開實測值比對過（任務 P8-51）
_POLAR_EXEMPT_SMALL = [Chem.MolFromSmarts("[NX3;H1;!$(N-C=[O,S])]"), Chem.MolFromSmarts("[SX4](=[OX1])(=[OX1])([#6])[#6]")]
MIXTURE_POLAR_LIMIT = 0.05


def _has_polar_uncovered(mol: Chem.Mol, uncovered: list[dict[str, Any]]) -> bool:
    """有會吸水的基團沒有計入（任務 P11-4）。mol 與 uncovered 的索引要是同一種寫法，所以在 compute_moisture_raw 內就先判斷。"""
    idx = {u["index"] for u in uncovered}
    polymer = any(a.GetAtomicNum() == 0 for a in mol.GetAtoms())
    for q in _POLAR_EXEMPT if polymer else [*_POLAR_EXEMPT, *_POLAR_EXEMPT_SMALL]:
        for match in mol.GetSubstructMatches(q):
            idx -= set(match)
    return any(a in idx for q in _POLAR_UNCOVERED for (a,) in mol.GetSubstructMatches(q))


def compute_moisture(smiles: str, rh: float, crystallinity: float | None = None, allow_polar: bool = False) -> dict[str, Any]:
    """聚合物重複單元的吸濕量。rh、crystallinity 請先用 check_rh、check_crystallinity 檢查。status：ok／missing／invalid。
    任務 P8-38 起：先試主鏈上所有可能的切點，取能保留最大基團的一種（`repeat_cut.best_cut`），結果與重複單元的寫法無關。"""
    result = best_cut(smiles, lambda s: compute_moisture_raw(s, rh, crystallinity), key=("moisture", rh, crystallinity), score=_moisture_score)
    if isinstance(result, dict) and result.get("status") in ("ok", "missing"):
        result["approximate"] = has_carbonate_or_urethane(smiles)
    if not allow_polar and isinstance(result, dict) and result.get("status") == "ok" and result.get("polarUncovered"):
        keep = ("smiles", "polymer", "rh", "groups", "uncovered", "approximate")
        why = {"id": None, "name": None, "count": 0, "polarUncovered": True, "reason": POLAR_UNCOVERED_REASON}
        return {"status": "missing", **{k: result[k] for k in keep}, "missingValues": [why]}
    return result


def compute_moisture_raw(smiles: str, rh: float, crystallinity: float | None = None) -> dict[str, Any]:
    """只看畫出來的這一種寫法，不換切點。"""
    rh_index = WATER_RH.index(rh)
    mol = mol_from_smiles(smiles)
    if mol is None:
        return _invalid(smiles, "RDKit 無法解析這個 SMILES")
    if mol.GetNumAtoms() == 0:
        return _invalid(smiles, "分子沒有任何原子")
    g = read_graph(mol)
    polymer = any(z == 0 for z in g.z)
    owner = [-1] * len(g.z)
    for i, z in enumerate(g.z):
        if z == 0:
            owner[i] = -2  # 連接點不屬於任何基團
    counts: dict[str, int] = {}
    atoms_of: dict[str, list[list[int]]] = {}
    for grp, q in _ordered_groups():
        for match in mol.GetSubstructMatches(q, uniquify=True, maxMatches=10000):
            if any(owner[a] != -1 for a in match):
                continue
            for a in match:
                owner[a] = 1
            counts[grp.id] = counts.get(grp.id, 0) + 1
            atoms_of.setdefault(grp.id, []).append(list(match))
    uncovered = [
        {"index": i, "element": _symbol_of(g.z[i]), "description": _describe_atom(g, i), "text": _plain_atom(mol, i)}
        for i, z in enumerate(g.z)
        if z > 1 and owner[i] == -1
    ]
    by_id = {grp.id: grp for grp in load_water_groups()}
    groups: list[dict[str, Any]] = []
    missing_values: list[dict[str, Any]] = []
    moles = 0.0
    for gid, n in counts.items():
        grp = by_id[gid]
        value = grp.values[rh_index]
        entry: dict[str, Any] = {
            "id": gid, "name": grp.name, "count": n, "valuePerGroup": value, "uncertain": grp.uncertain[rh_index],
            "atoms": atoms_of[gid], "source": grp.source,
        }  # fmt: skip
        groups.append(entry)
        if value is None:
            missing_values.append({"id": gid, "name": grp.name, "count": n, "reason": f"Table 18.14 在相對濕度 {rh} 沒有數值（書中此格空白），不內插"})
    if not groups:
        # 任務 P8-27：全部基團都不在表中——值 0 不是算出來的，而是沒有資料（均聚物、小分子、共聚物單元、配方成分一律缺值）
        missing_values.append({"id": None, "name": None, "count": 0, "noGroups": True, "reason": NO_GROUPS_REASON})
    if missing_values:
        return {"status": "missing", "smiles": smiles, "polymer": polymer, "rh": rh, "groups": groups, "missingValues": missing_values, "uncovered": uncovered}
    for entry in groups:
        moles = moles + entry["count"] * entry["valuePerGroup"]
        entry["contribution"] = entry["count"] * entry["valuePerGroup"]
    mass = _vm.unit_mass_of(g)
    if mass is None or mass == 0:
        return _invalid(smiles, "重複單元分子量無法計算（原子量表沒有的元素）")
    amorphous = moles * WATER_MOLAR_MASS / mass * 100
    value = amorphous if crystallinity is None else amorphous * (1 - crystallinity)
    uncertain = [e["name"] for e in groups if e["uncertain"]]
    return {
        "status": "ok",
        "smiles": smiles,
        "polymer": polymer,
        "rh": rh,
        "crystallinity": crystallinity,
        "value": value,
        "amorphousValue": amorphous,
        "molesWaterPerUnit": moles,
        "unitMass": mass,
        "groups": groups,
        "uncovered": uncovered,
        "polarUncovered": _has_polar_uncovered(mol, uncovered),
        "uncertainGroups": uncertain,
        "sources": list(dict.fromkeys(e["source"] for e in groups)),
    }



# ---------------------------------------------------------------- 共聚物與配方的質量分率加權（任務 P8-26）

WATER_COPOLYMER_NOTE = "共聚物：各單元依質量分率加權（Table 18.14 是基團加成，整條鏈的基團是各單元基團的總和）"
WATER_MIXTURE_MODEL = (
    "van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 18.3.4 節 Table 18.14（基團加成）套用到整片膜："
    "配方吸濕量 = Σ（固體成分質量分率 × 成分吸濕量）；成分吸濕量 g 水／100 g = 100·18·Σ(基團數×莫耳含水量) ÷ M"
)
WATER_MIXTURE_UNIT = "g 水／100 g"
WATER_MIXTURE_NOTES = "25 °C、非晶區、參考趨勢；書中沒有誤差資料；以硬化前的結構計算，未計入反應生成的基團"


def _uncovered_text(uncovered: list[dict[str, Any]]) -> str:
    """未涵蓋原子 → 「苯環上的碳 ×2、…」（同樣說明的合併計數）。"""
    counts: dict[str, int] = {}
    for u in uncovered:
        counts[u["text"]] = counts.get(u["text"], 0) + 1
    return "、".join(f"{d}" + (f" ×{n}" if n > 1 else "") for d, n in counts.items())


def compute_moisture_units(
    smiles: str,
    units: list[dict[str, Any]] | None,
    fraction_basis: str | None,
    rh: float,
    crystallinity: float | None = None,
    allow_polar: bool = False,
) -> dict[str, Any]:
    """成分的吸濕量。沒有 units（或只有一個單元）＝compute_moisture（值不變）；兩個以上單元＝各單元各自算 g 水／100 g，再依質量分率加權。

    質量分率由 analyze_polymer_units 的莫耳分率與單元質量換算（輸入 wt% 時換算後等於輸入）。
    任一單元算不出（書中空白格，或所有基團都不在 Table 18.14）：整個共聚物 status = "missing"，reason 寫明單元。
    """
    if not isinstance(units, list) or len(units) < 2:
        return compute_moisture(smiles, rh, crystallinity, allow_polar)
    from .copolymer import analyze_polymer_units

    try:
        analysis = analyze_polymer_units(units[0]["smiles"], {"units": list(units), "fractionBasis": fraction_basis or "mol"})
    except (KeyError, TypeError) as e:
        return _invalid(smiles, f"共聚物單元格式不合：{e}")
    if not analysis["ok"]:
        return _invalid(smiles, f"共聚物組成有問題：{analysis['problem']['message']}")
    parts = analysis["units"]
    mass_total = sum(p["molFraction"] * p["mUnit"] for p in parts)
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for i, p in enumerate(parts, start=1):
        r = compute_moisture(p["smiles"], rh, crystallinity, allow_polar)
        if r["status"] == "invalid":
            return _invalid(smiles, f"單元 {i}：{r['message']}")
        w = p["molFraction"] * p["mUnit"] / mass_total
        row: dict[str, Any] = {"index": i, "smiles": p["smiles"], "massFraction": w, "status": r["status"], "uncovered": r["uncovered"], "approximate": r.get("approximate", False)}
        if r["status"] == "missing":
            reasons.append(f"單元 {i}：" + "；".join(m["reason"] for m in r["missingValues"]))
        else:
            row.update(value=r["value"], amorphousValue=r["amorphousValue"], molesWaterPerUnit=r["molesWaterPerUnit"], unitMass=r["unitMass"],
                       groups=r["groups"], uncertainGroups=r["uncertainGroups"], sources=r["sources"])  # fmt: skip
        rows.append(row)
    uncovered = [{**u, "unit": row["index"]} for row in rows for u in row["uncovered"]]
    base = {"smiles": smiles, "polymer": True, "rh": rh, "crystallinity": crystallinity, "units": rows, "uncovered": uncovered,
            "approximate": any(row["approximate"] for row in rows)}
    if reasons:
        return {"status": "missing", **base, "missingValues": [{"reason": x} for x in reasons]}
    value = sum(row["massFraction"] * row["value"] for row in rows)
    amorphous = sum(row["massFraction"] * row["amorphousValue"] for row in rows)
    return {
        "status": "ok", **base, "value": value, "amorphousValue": amorphous,
        "uncertainGroups": list(dict.fromkeys(g for row in rows for g in row["uncertainGroups"])),
        "sources": list(dict.fromkeys(s for row in rows for s in row["sources"])),
    }  # fmt: skip


def compute_moisture_mixture(components: list[dict[str, Any]], rh: float, crystallinity: float | None = None) -> dict[str, Any]:
    """配方（固化後膜）的吸濕量 = Σ（成分質量分率 × 成分吸濕量）。components：[{name, w, smiles | units + fractionBasis}]，w 為質量分率（會正規化）。

    小分子成分同樣以分子為單位用 Table 18.14 算。任一成分算不出：status = "missing"，reason 寫明成分；各成分的值照列。
    含未涵蓋基團的成分列入 uncoveredNotes（以零計，可能偏低）。任務 P11-4：未涵蓋的是會吸水的基團、且該成分超過 5 wt% 時整體缺值。不計入硬化反應造成的基團變化。
    """
    if not components:
        raise ValueError("沒有成分")
    total = 0.0
    for c in components:
        w = c.get("w")
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not w > 0:
            raise ValueError("每個成分的質量分率 w 必須是大於 0 的數字")
        total += float(w)
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for i, c in enumerate(components, start=1):
        name = str(c.get("name") or f"成分 {i}")
        row: dict[str, Any] = {"name": name, "massFraction": float(c["w"]) / total}
        smiles = c.get("smiles")
        units = c.get("units")
        if isinstance(units, list) and len(units) > 0 and not isinstance(smiles, str):
            smiles = units[0].get("smiles") if isinstance(units[0], dict) else None
        if not isinstance(smiles, str) or smiles.strip() == "":
            row.update(status="missing", reason="沒有結構")
            reasons.append(f"「{name}」沒有結構")
            rows.append(row)
            continue
        r = compute_moisture_units(smiles, units if isinstance(units, list) else None, c.get("fractionBasis"), rh, crystallinity, allow_polar=row["massFraction"] <= MIXTURE_POLAR_LIMIT)
        row["status"] = r["status"]
        row["uncovered"] = r.get("uncovered", [])
        row["approximate"] = bool(r.get("approximate"))
        if r["status"] == "invalid":
            row.update(status="missing", reason=r["message"])
            reasons.append(f"「{name}」{r['message']}")
        elif r["status"] == "missing" and r["missingValues"][0].get("noGroups"):
            # 單一成分全部基團都不在表中（原因文字沿用 P8-26 的寫法）
            row["reason"] = NO_GROUPS_REASON.removesuffix("，算不出")
            reasons.append(f"「{name}」的{NO_GROUPS_REASON}")
        elif r["status"] == "missing":
            why = "；".join(m["reason"] for m in r["missingValues"])
            row["reason"] = why
            reasons.append(f"「{name}」算不出：{why}")
        else:
            row.update(value=r["value"], amorphousValue=r["amorphousValue"], uncertainGroups=r["uncertainGroups"], sources=r["sources"], copolymer="units" in r)
        rows.append(row)
    notes = [f"「{r['name']}」含未涵蓋基團：{_uncovered_text(r['uncovered'])}，以零計，可能偏低" for r in rows if r.get("uncovered")]
    out: dict[str, Any] = {"rh": rh, "crystallinity": crystallinity, "components": rows, "uncoveredNotes": notes}
    if reasons:
        return {"status": "missing", **out, "reason": "；".join(reasons)}
    value = sum(r["massFraction"] * r["value"] for r in rows)
    amorphous = sum(r["massFraction"] * r["amorphousValue"] for r in rows)
    return {"status": "ok", **out, "value": value, "amorphousValue": amorphous}
