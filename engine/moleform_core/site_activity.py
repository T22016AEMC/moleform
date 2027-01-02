"""反應位點相對活性排序（任務 P7-5，PLAN 7.3，D38、D39、D66；任務 P8-14 改電子效應為 Fukui 指數）。

對交聯第 0 層命中的反應位點（`crosslink.find_group_sites` 的結果）產生**兩個分開的排序，不合成單一分數**：
1. 電子效應排序（P8-14 起）：同一成分、同一官能基類別（groupId）、**同一角色**的各位點，依 xtb（GFN2-xTB）的凝聚 Fukui 指數排序。
   角色（親電或親核）由反應規則表導出（`site_roles.py`，不另寫逐基團的判斷）：親電位點（例如環氧碳、酸酐羰基碳、丙烯酸酯的 β 碳）用 f(+)，
   親核位點（例如酚氧、胺氮）用 f(−)；位點裡有幾個該角色的原子時取最大值。指數愈大排名愈前（排名 1 ＝ 最容易反應的位點）。
   拓撲對稱等價的位點（例如雙酚 A 二縮水甘油醚的兩個環氧）取同一個值（等價位點的平均）、同名次，避免構象的小差異造成假排名。
   有 pKa 的位點照樣顯示 pKa（pkasolver 優先、Hammett／Taft 退路，`pka.py`），作為另一列參考值，**不參與電子效應排序**。
   聚合物用重複單元片段（連接點 `*` 換成甲基，端基不計）。可信度「參考趨勢」。
2. 空間位阻排序：以 3D 構型算反應原子的相對可及表面積（SASA）。**這是幾何描述量，不是文獻公式。**
   參數固定（可重現）：RDKit ETKDGv3、randomSeed = 42、10 個構型、MMFF94 最佳化（maxIters = 2000）、探針半徑 1.4 Å、
   RDKit 的 Lee–Richards SASA（rdFreeSASA.CalcSASA）、原子半徑取 RDKit 週期表的 vdW 半徑（含氫）、各構型取平均。
   相對 SASA ＝ 位點反應原子的 SASA 合計 ÷ 這些原子各自「單獨存在」時的球面積 4π(r + 1.4)² 合計（0 ＝ 完全被遮蔽，1 ＝ 完全暴露）。
   排名 1 ＝ 相對 SASA 最大（最不受阻）；相對 SASA 相差不到 0.01 視為同名次（對稱位點的構型雜訊）。
   聚合物成分沿用任務 024 的重複單元片段做法（連接點 `*` 換成甲基、端基不計）；做不到的成分回報 missing。
兩個排序各自附「參考趨勢」，不合併、不自訂權重。
"""

from __future__ import annotations

import math
import time
from typing import Any, Mapping, Sequence

from rdkit import Chem
from rdkit.Chem import AllChem, rdDistGeom, rdFreeSASA

from . import crosslink, pka, site_roles, xtb_fukui


def _group_names() -> dict[str, str]:
    """官能基 id → 中文名。任務 P11-4：補上由 reactive_motifs.csv 併入的官能基（例如羧酸）；光起始劑有好幾種結構，用總稱。"""
    from . import reactive_motifs as rm

    names = {x["id"]: x["name_zh"] for x in crosslink.load_functional_groups()}
    for m in rm.load_motifs():
        names.setdefault(m["treat_as_group"] or m["id"], m["name_zh"])
    return {**names, "initiator.photo": "光自由基起始劑"}

SASA_SEED = 42
SASA_CONFORMERS = 10
SASA_MMFF_ITERS = 2000
SASA_PROBE = 1.4
SASA_TIE = 0.01
SASA_MAX_HEAVY_ATOMS = 150
MAX_COMPONENTS = 200

SITE_MODEL = "反應位點相對活性排序（電子效應：xtb GFN2-xTB 的 Fukui 指數；位阻：3D 構型的相對可及表面積）"
ELECTRONIC_TREND = "參考趨勢：xtb GFN2-xTB 的凝聚 Fukui 指數排序（f(+) 親電位點、f(−) 親核位點），不是定量的反應速率"
STERIC_TREND = "參考趨勢：幾何描述量（不是文獻公式），依單一固定種子的構型估算"
ELECTROPHILE = site_roles.ELECTROPHILE
NUCLEOPHILE = site_roles.NUCLEOPHILE
FUKUI_DIRECTION = {
    ELECTROPHILE: "親電位點（被親核試劑攻擊的原子）：用 f(+)；f(+) 愈大排名愈前；排名 1 ＝ 最容易被攻擊",
    NUCLEOPHILE: "親核位點（提供電子的原子）：用 f(−)；f(−) 愈大排名愈前；排名 1 ＝ 最容易反應",
}
FUKUI_INDEX = {ELECTROPHILE: "f(+)", NUCLEOPHILE: "f(−)"}
ROLE_ZH = {ELECTROPHILE: "親電", NUCLEOPHILE: "親核"}
SASA_PARAMS = {
    "forceField": "MMFF94", "embedding": "ETKDGv3", "randomSeed": SASA_SEED, "conformers": SASA_CONFORMERS, "maxIters": SASA_MMFF_ITERS,
    "probeRadius": SASA_PROBE, "algorithm": "LeeRichards", "radii": "RDKit 週期表 vdW 半徑（含氫）", "average": "各構型取平均", "tieTolerance": SASA_TIE,
}
NOT_APPLICABLE_PKA = "這個官能基不是 pka_equations 涵蓋的可解離基團，沒有 pKa（電子效應排序不適用）"


def compute_sasa_per_atom(mol: Chem.Mol) -> tuple[list[float] | None, list[float] | None, str | None]:
    """整個分子各重原子的平均 SASA 與「單獨存在」球面積（Å²）。回傳 (sasa, free, 原因)；做不到時前兩者為 None。"""
    if mol.GetNumHeavyAtoms() > SASA_MAX_HEAVY_ATOMS:
        return None, None, f"分子太大（重原子超過 {SASA_MAX_HEAVY_ATOMS}），不做 3D"
    mh = Chem.AddHs(mol)
    ps = rdDistGeom.ETKDGv3()
    ps.randomSeed = SASA_SEED
    ps.numThreads = 1
    cids = list(rdDistGeom.EmbedMultipleConfs(mh, SASA_CONFORMERS, ps))
    if not cids:
        return None, None, "無法產生 3D 構型"
    if not AllChem.MMFFHasAllMoleculeParams(mh):
        return None, None, "MMFF94 沒有這個分子的全部參數，不做 3D（不改用其他力場）"
    AllChem.MMFFOptimizeMoleculeConfs(mh, maxIters=SASA_MMFF_ITERS, numThreads=1, mmffVariant="MMFF94")
    pt = Chem.GetPeriodicTable()
    radii = [pt.GetRvdw(a.GetAtomicNum()) for a in mh.GetAtoms()]
    opts = rdFreeSASA.SASAOpts()
    opts.algorithm = rdFreeSASA.SASAAlgorithm.LeeRichards
    opts.probeRadius = SASA_PROBE
    n_heavy = mol.GetNumAtoms()
    sums = [0.0] * n_heavy
    for cid in cids:
        rdFreeSASA.CalcSASA(mh, radii, confIdx=cid, opts=opts)
        for i in range(n_heavy):
            sums[i] += float(mh.GetAtomWithIdx(i).GetProp("SASA"))
    sasa = [s / len(cids) for s in sums]
    free = [4.0 * math.pi * (radii[i] + SASA_PROBE) ** 2 for i in range(n_heavy)]
    return sasa, free, None


def _rank(values: Sequence[float], descending: bool, tol: float) -> list[int]:
    """競賽排名（1、1、3…）；相差不超過 tol 視為同名次。"""
    order = sorted(range(len(values)), key=lambda i: -values[i] if descending else values[i])
    ranks = [0] * len(values)
    for pos, i in enumerate(order):
        if pos > 0 and abs(values[i] - values[order[pos - 1]]) <= tol:
            ranks[i] = ranks[order[pos - 1]]
        else:
            ranks[i] = pos + 1
    return ranks


def _site_pka(groups: Sequence[Mapping[str, Any]], site: Sequence[int]) -> dict[str, Any]:
    """位點對應的 pKa 基團：基團的反應中心（或共振等價的酸根氧）落在位點原子內。
    位點裡有多個時（任務 P8-15）：先取算得出的、再取 Hammett／Taft 的值（使用順序 Hammett／Taft ＞ pkasolver）、再取書的式子認得的基團類別
    （classId 不是 pkasolver.generic）、最後取 pkasolver 模型間標準差最小者。"""
    site_set = set(site)
    cands = [g for g in groups if g["keyAtom"] in site_set or site_set & set(g.get("atoms", ()))]
    if cands:
        best = min(cands, key=lambda g: (g["quantity"]["status"] != "predicted", g.get("method") != pka.HT_METHOD, g["classId"] == "pkasolver.generic",
                                         g.get("ensembleStd") if g.get("ensembleStd") is not None else 0.0, g["keyAtom"]))
        return {**best, "applicable": True, "otherCandidates": len(cands) - 1}
    return {
        "applicable": False,
        "quantity": {"value": None, "unit": pka.PKA_UNIT, "source": pka.PKA_MODEL, "status": "missing"},
        "reason": NOT_APPLICABLE_PKA,
        "sigmaDetails": [],
        "className": None,
        "classId": None,
        "role": None,
        "note": pka.PKA_NOTE,
        "method": None,
        "uncertainty": None,
    }


def _site_sasa(sasa: list[float] | None, free: list[float] | None, why: str | None, site: Sequence[int]) -> dict[str, Any]:
    unit = "無單位（0–1）"
    source = "RDKit rdFreeSASA（幾何描述量，非文獻公式）；參數見 sasaParams"
    if sasa is None or free is None:
        return {"relative": None, "absolute": None, "unit": unit, "source": source, "status": "missing", "reason": why or "沒有 3D 構型"}
    if any(a < 0 or a >= len(sasa) for a in site):
        return {"relative": None, "absolute": None, "unit": unit, "source": source, "status": "missing", "reason": "位點的原子編號不在結構內"}
    absolute = sum(sasa[a] for a in site)
    rel = absolute / sum(free[a] for a in site)
    return {"relative": rel, "absolute": absolute, "unit": unit, "source": source, "status": "predicted", "reason": None}


def _fukui_entries(group_id: str, fk: dict[str, Any], site: Sequence[int], canon: Sequence[int] | None, unit_index: int | None) -> list[dict[str, Any]]:
    """一個位點的電子效應項目：每個主要角色一項（親電用 f(+)、親核用 f(−)），值＝該角色的原子中最大的 Fukui 指數。"""
    roles = site_roles.role_positions(group_id)
    if not roles:
        return [{
            "role": None, "index": None, "atoms": [], "value": None, "status": "missing", "rank": None, "of": 0, "atomValues": [],
            "reason": "反應規則表的新鍵沒有判定出這個官能基的親電或親核角色（例如自由基加成或同類元素之間成鍵），不排序", "trend": ELECTRONIC_TREND, "classKey": None,
        }]
    out: list[dict[str, Any]] = []
    for role, positions in roles.items():
        atoms = [int(site[p]) for p in positions if p < len(site)]
        entry: dict[str, Any] = {
            "role": role, "index": FUKUI_INDEX[role], "atoms": atoms, "value": None, "status": "missing", "rank": None, "of": 0,
            "atomValues": [], "reason": None, "direction": FUKUI_DIRECTION[role], "trend": ELECTRONIC_TREND, "classKey": None,
        }
        if canon is not None and atoms and all(0 <= a < len(canon) for a in atoms):
            entry["classKey"] = (unit_index, tuple(sorted(canon[a] for a in atoms)))  # 對稱等價類別（RDKit CanonicalRankAtoms，breakTies = False）
        if fk.get("status") != "ok":
            entry["reason"] = fk.get("reason") or "xtb 沒有算出 Fukui 指數"
        elif not atoms or any(a < 0 or a >= len(fk["fPlus"]) for a in atoms):
            entry["reason"] = "位點的原子編號不在結構內"
        else:
            arr = fk["fPlus"] if role == ELECTROPHILE else fk["fMinus"]
            vals = [float(arr[a]) for a in atoms]
            entry.update(value=max(vals), status="predicted", atomValues=vals)
        out.append(entry)
    return out


def _unit_rows(label: str | None, smiles: str, groups: Sequence[Mapping[str, Any]], unit_index: int | None, timing: dict[str, float]) -> tuple[list[dict[str, Any]], str | None]:
    """一個結構（小分子或一種重複單元）的所有位點列。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return [], "無法解析這個結構"
    capped = pka.cap_attachments(mol)
    any_sites = any(g["sites"] for g in groups)
    pka_groups: list[dict[str, Any]] = []
    sasa = free = None
    why: str | None = None
    fk: dict[str, Any] = {"status": "missing", "reason": "這個結構沒有反應位點"}
    canon: list[int] | None = None
    if any_sites:
        t = time.monotonic()
        pka_groups, pinfo = pka.groups_auto(capped)
        timing["pkaSeconds"] += time.monotonic() - t
        timing["pkasolverSeconds"] += float(pinfo.get("seconds") or 0.0)
        t = time.monotonic()
        sasa, free, why = compute_sasa_per_atom(capped)
        timing["sasaSeconds"] += time.monotonic() - t
        if any(site_roles.role_positions(g["groupId"]) for g in groups if g["sites"]):
            fk = xtb_fukui.compute_fukui(capped)
            timing["xtbSeconds"] += float(fk.get("xtbSeconds") or 0.0)
            timing["fukuiSeconds"] += 0.0 if fk.get("cached") else float(fk.get("seconds") or 0.0)
            timing["xtbVersion"] = fk.get("version") or timing.get("xtbVersion")  # type: ignore[assignment]
        canon = list(Chem.CanonicalRankAtoms(capped, breakTies=False))
    names = _group_names()
    rows: list[dict[str, Any]] = []
    for g in groups:
        for site in g["sites"]:
            site_ids = [int(a) for a in site]
            rows.append({
                "groupId": g["groupId"],
                "groupName": names.get(g["groupId"], g["groupId"]),
                "unitIndex": unit_index,
                "atoms": site_ids,
                "pka": _site_pka(pka_groups, site_ids),
                "sasa": _site_sasa(sasa, free, why, site_ids),
                "electronic": _fukui_entries(g["groupId"], fk, site_ids, canon, unit_index),
                "steric": None,
            })
    return rows, None


def _apply_rankings(rows: list[dict[str, Any]]) -> None:
    by_group: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_group.setdefault(r["groupId"], []).append(r)
    for pool in by_group.values():
        n = len(pool)
        # 電子效應：同官能基、同角色；對稱等價的位點共用最大值（最先反應的位點；任務 P8-16 起不取平均，同名次）
        roles = sorted({e["role"] for r in pool for e in r["electronic"] if e["role"] is not None})
        for role in roles:
            members = [e for r in pool for e in r["electronic"] if e["role"] == role]
            for e in members:
                e["of"] = len(members)
            # 對稱等價的位點共用數值（任務 P8-15）：同一類別的位點只要有一個算得出，其餘就用同一個值
            # 任務 P8-16（D77 補註）：與 pKa 同一規則，不取平均，取代表起始反應的值（Fukui 指數最大者＝最容易反應）
            classes: dict[Any, list[dict[str, Any]]] = {}
            for e in members:
                classes.setdefault(e["classKey"] if e["classKey"] is not None else id(e), []).append(e)
            for cl in classes.values():
                ok = [x for x in cl if x["status"] == "predicted"]
                if not ok:
                    continue
                mean = max(x["value"] for x in ok)
                for x in cl:
                    if x["status"] != "predicted":
                        x.update(status="predicted", reason=None, atomValues=list(ok[0]["atomValues"]), symmetryShared=True)
                    x["ownValue"] = x["value"] if x.get("value") is not None else None
                    x["value"] = mean
                    x["rankValue"] = mean
                    x["equivalentSites"] = len(cl)
            if any(e["status"] != "predicted" for e in members):
                for e in members:
                    if e["status"] == "predicted":
                        e["reason"] = "同類位點有 Fukui 缺值（missing），不排序（缺值的位點列出原因）"
                continue
            ranks = _rank([e["rankValue"] for e in members], descending=True, tol=1e-9)
            for e, k in zip(members, ranks):
                e["rank"] = k
        for r in pool:
            for e in r["electronic"]:
                e.pop("classKey", None)
        # 空間位阻：全部位點都有 SASA 才排
        bad_s = [r for r in pool if r["sasa"]["status"] != "predicted"]
        if bad_s:
            for r in pool:
                r["steric"] = {"rank": None, "of": n, "reason": "同類位點有 3D 缺值（missing），不排序", "trend": STERIC_TREND}
        else:
            ranks_s = _rank([r["sasa"]["relative"] for r in pool], descending=True, tol=SASA_TIE)
            for r, k in zip(pool, ranks_s):
                r["steric"] = {"rank": k, "of": n, "reason": None, "direction": "相對可及表面積愈大（愈不受阻）排名愈前；排名 1 ＝ 最暴露", "trend": STERIC_TREND}


def compute_site_activity(components: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """`POST /crosslink/site-activity` 的計算。`components` 是 `/crosslink/analyze` 回應中 components 的項目
    （只用 id、name、isPolymer、source、groups、units、problem）。電子排序與位阻排序是兩個分開的結果，不合併。"""
    out_components: list[dict[str, Any]] = []
    timing: dict[str, Any] = {"pkaSeconds": 0.0, "pkasolverSeconds": 0.0, "sasaSeconds": 0.0, "xtbSeconds": 0.0, "fukuiSeconds": 0.0, "xtbVersion": None}
    t_all = time.monotonic()
    for c in components:
        entry: dict[str, Any] = {"id": c["id"], "name": c["name"], "isPolymer": bool(c.get("isPolymer")), "status": "ok", "reason": None, "sites": []}
        if c.get("problem"):
            entry.update(status="missing", reason=f"第 0 層對這個成分有問題：{c['problem']}")
            out_components.append(entry)
            continue
        rows: list[dict[str, Any]] = []
        if c.get("isPolymer"):
            units = c.get("units") or []
            if not units:
                entry.update(status="missing", reason="聚合物沒有可用的重複單元分析，無法做單元片段")
                out_components.append(entry)
                continue
            for i, u in enumerate(units):
                unit_rows, why = _unit_rows(None, u["smiles"], u.get("groups") or [], i, timing)
                if why:
                    entry.update(status="missing", reason=f"單元 {i + 1}：{why}")
                    break
                rows.extend(unit_rows)
        else:
            rows, why = _unit_rows(None, c["source"], c.get("groups") or [], None, timing)
            if why:
                entry.update(status="missing", reason=why)
        if entry["status"] == "ok":
            _apply_rankings(rows)
            entry["sites"] = rows
            if not rows:
                entry["reason"] = "第 0 層沒有命中這個成分的反應位點"
        out_components.append(entry)
    timing["totalSeconds"] = time.monotonic() - t_all
    return {
        "model": SITE_MODEL,
        "electronicTrend": ELECTRONIC_TREND,
        "stericTrend": STERIC_TREND,
        "fukuiModel": xtb_fukui.FUKUI_MODEL,
        "sasaParams": SASA_PARAMS,
        "pkaModel": pka.PKA_MODEL,
        "pkaNote": pka.PKA_NOTE,
        "polymerNote": "聚合物成分以重複單元片段計算（連接點 * 換成甲基；端基不計，D05、任務 024）",
        "disclaimer": pka.PKA_DISCLAIMER,
        "timings": timing,
        "components": out_components,
    }
