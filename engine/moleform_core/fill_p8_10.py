"""任務 P8-10：補缺值與預估誤差（DECISIONS D77 補註）。

使用順序（卡片第 9 點）：書的方法 ＞ 新方法（descriptor_models_p8_10.py）；不收任何 Ym、Yd 校準基團（使用者 2026-12-14 決定）。
預估誤差：書的方法＝書中實測表上的平均絕對誤差；新方法＝檢驗組平均絕對誤差（descriptor_test_errors.csv，engine/scripts/p8_10_calibration.py 只跑一次）。

- 可結晶判斷（Tm 用）：只用書中寫明的條件，每條標頁碼：
  1. 無規共聚物（D04：共聚物固定 Random）：書頁 170（6.4.1 節）「無規共聚物因結構不規整，比各均聚物難結晶，熔點下降」→ 書沒說一定不能，判「判斷不出」。
  2. 主鏈原子帶兩個不同的非主鏈取代基（含 H），即有立體構型（tacticity）：書頁 27（2.4.2 節）「鏈單元含（側）基時，只有取代基
     排成規整（tactic）構型才能結晶」；重複單元結構無法表示立體規整性 → 判「判斷不出」。
  3. 其餘（相繼單元在結構上幾何規整）：書頁 27（2.4.2 節）「決定能否結晶的主要因素是鏈中相繼單元的構型有高度幾何規整性」→ 判「可結晶」。
  4. 判「可結晶」後，Tg/Tm ＞ 0.79：書頁 719（式 19.29 的說明）「上限 0.79 表示 Tm 不夠高時 xc,max 為 0，沒有結晶驅動力，聚合物為非晶」→ 改判「不能結晶」。
  使用者在成分進階區選「是」或「否」時覆蓋自動判斷。
  5. （任務 P8-11）以上之後再加兩條，任一條成立就判「不能結晶」：估算 Tm ≥ 估算 Td（熔融前分解）；成分是每分子官能度 ≥ 3 的交聯樹脂（熱固性預聚物，視為非晶）。
- 共聚物（D04 Random）：Tm、Td 依 Y 函數可加成（Y ＝ T·M），T ＝ Σx·T_i·M_i ÷ Σx·M_i；KΘ 依 J、M、Z 可加成；
  模數與表面能沒有書的共聚加成規則 → 各單元依體積分率簡易加權，標「簡易加權，未校正」。
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from rdkit import Chem

from . import descriptor_models_p8_10 as nm
from . import property_methods as pm

NEW_LABEL = "RDKit 3D 描述值＋書中實測表校準"
TD_BDE_VARIANT = "p8_15"
TD_BDE_ADOPTED = False
"""任務 P8-15：Td 新方法加 BDE_min（engine/scripts/p8_15_td_bde_check.py 的檢驗組誤差 52.6 K < 原式 54.7 K；結果見 docs/verification/p8-15-td-bde-結果.json）。
任務 P8-16（D77 補註）：一般分析不採用——只進步 2 K、檢驗組只有 7 筆（在雜訊範圍內），卻讓一次分析多花數十秒；
改回 P8-10 的新方法（± 原式的檢驗誤差）。斷鍵能的程式（xtb_bde.py）與校準結果保留，檢驗組擴大或做「強力計算」時再評估。"""
COPOLYMER_SIMPLE = "共聚物：各單元分別計算，依體積分率平均（簡易加權，未校正；書沒有共聚物的加成規則）"
TG_TM_LIMIT = 0.79


# ---------------------------------------------------------------- 預估誤差


def unc(target: str, prop: str, variant: str, value: float | None = None, relative: bool = False) -> dict[str, Any] | None:
    """descriptor_test_errors.csv 的一列 → uncertainty。relative：表中為百分比，依 value 換成絕對值。"""
    u = pm.uncertainty(target, prop, variant)
    if u is None:
        return None
    if relative or u["unit"] == "%":
        if value is None:
            return None
        pct = u["value"]
        return {**u, "value": abs(value) * pct / 100.0, "unit": "", "relativePercent": pct, "basis": f"{u['basis']}；平均相對誤差 {pct:.3g}%"}
    return u


def with_unc(q: dict[str, Any], u: dict[str, Any] | None) -> dict[str, Any]:
    if u is None or q.get("value") is None:
        return q
    note = "；".join(x for x in (q.get("note") or "", pm.uncertainty_text(u)) if x)
    return {**q, "uncertainty": u, "note": note}


# ---------------------------------------------------------------- 結構工具


def _units(spec: Mapping[str, Any]) -> list[tuple[str, float]]:
    parts = pm.unit_parts(spec)
    if parts is not None:
        return parts
    s = spec.get("smiles")
    if not isinstance(s, str) or s.strip() == "":
        units = spec.get("units")
        if isinstance(units, Sequence) and len(units) == 1:
            s = units[0]["smiles"]
    if not isinstance(s, str):
        raise ValueError("沒有結構")
    return [(s, 1.0)]


def _new_feats(smiles: str) -> dict[str, float]:
    return nm.features(pm.descriptors_for(smiles), smiles)


def _new_value(prop: str, smiles: str) -> float:
    return nm.predict(prop, _new_feats(smiles), nm.calibration()[prop])


def _main_chain(mol: Chem.Mol) -> list[int] | None:
    d = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]
    if len(d) != 2:
        return None
    return [i for i in Chem.GetShortestPath(mol, d[0], d[1]) if mol.GetAtomWithIdx(i).GetAtomicNum() != 0]


def _branch_smiles(mol: Chem.Mol, center: int, start: int, main: set[int]) -> str:
    seen, stack = {center}, [start]
    atoms = []
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        atoms.append(i)
        for nb in mol.GetAtomWithIdx(i).GetNeighbors():
            j = nb.GetIdx()
            if j not in seen and j not in main:
                stack.append(j)
    return Chem.MolFragmentToSmiles(mol, atoms, rootedAtAtom=start, canonical=True)


def stereo_backbone_atoms(smiles: str) -> list[int]:
    """主鏈上帶兩個不同的非主鏈取代基（含 H）的 sp3 原子（有立體構型）。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return []
    main = _main_chain(mol)
    if main is None:
        return []
    mset = set(main) | {a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0}
    out = []
    for i in main:
        a = mol.GetAtomWithIdx(i)
        if a.GetHybridization() != Chem.HybridizationType.SP3 or a.GetDegree() + a.GetTotalNumHs() != 4:
            continue
        side = [nb.GetIdx() for nb in a.GetNeighbors() if nb.GetIdx() not in mset]
        hs = a.GetTotalNumHs()
        branches = sorted(_branch_smiles(mol, i, j, mset) for j in side) + ["[H]"] * hs
        if len(branches) == 2 and branches[0] != branches[1]:
            out.append(i)
    return out


def _structure_verdict(spec: Mapping[str, Any], tg_k: float | None, tm_k: float | None) -> dict[str, Any]:
    """書中寫明的結構條件（書頁 170、27、719）。"""
    units = _units(spec)
    if len(units) > 1:
        return {"verdict": "unknown", "page": "書頁 170（6.4.1 節）", "source": "auto",
                "reason": "無規共聚物：結構不規整，比各均聚物難結晶、熔點下降（書頁 170）；書沒說一定不能，判斷不出"}
    smiles = units[0][0]
    st = stereo_backbone_atoms(smiles)
    if st:
        return {"verdict": "unknown", "page": "書頁 27（2.4.2 節）", "source": "auto",
                "reason": f"主鏈有 {len(st)} 個帶不同取代基的原子（立體構型）：只有取代基排成規整（tactic）構型才能結晶（書頁 27）；重複單元結構不含立體規整性，判斷不出"}
    if tg_k is not None and tm_k is not None and tm_k > 0 and tg_k / tm_k > TG_TM_LIMIT:
        return {"verdict": "no", "page": "書頁 719（式 19.29）", "source": "auto",
                "reason": f"結構幾何規整，但 Tg/Tm ＝ {tg_k / tm_k:.2f} ＞ {TG_TM_LIMIT}：Tm 不夠高，沒有結晶驅動力，為非晶（書頁 719）"}
    return {"verdict": "yes", "page": "書頁 27（2.4.2 節）", "source": "auto",
            "reason": "主鏈沒有帶不同取代基的原子，相繼單元幾何規整：可結晶（書頁 27：結晶的主要條件是相繼單元構型高度幾何規整）"}


def crystallizable(spec: Mapping[str, Any], override: object = None, tg_k: float | None = None, tm_k: float | None = None,
                   td_k: float | None = None, network_resin: bool = False) -> dict[str, Any]:
    """{verdict: yes／no／unknown, reason, page, source}。override：True／False（使用者在成分進階區選的）、None＝自動。

    自動判斷（任務 P8-11 第 5 點，D77 補註）：先看書中寫明的結構條件（書頁 170、27、719）；之後再加兩條，任一條成立就判為「不能結晶」，Tm 列不顯示：
    ① 熔融前會分解：估算的 Tm ≥ 估算的 Td（本程式的規則）；② 網路形成樹脂：成分在反應判定中屬於每分子官能度 ≥ 3 的交聯樹脂（熱固性預聚物，本程式的分類規則）。"""
    if override is True:
        return {"verdict": "yes", "reason": "使用者在成分進階區選「可結晶：是」", "page": None, "source": "user"}
    if override is False:
        return {"verdict": "no", "reason": "使用者在成分進階區選「可結晶：否」", "page": None, "source": "user"}
    base = _structure_verdict(spec, tg_k, tm_k)
    if base["verdict"] == "no":
        return base
    if network_resin:
        return {"verdict": "no", "page": None, "source": "rule", "rule": "network-resin", "reason": "熱固性預聚物，視為非晶（本程式的分類規則：成分在反應判定中屬於每分子官能度 ≥ 3 的交聯樹脂）",
                "structure": base}
    if tm_k is not None and td_k is not None and tm_k >= td_k:
        return {"verdict": "no", "page": None, "source": "rule", "rule": "decomposes-before-melting",
                "reason": f"預估在熔融前分解，不顯示 Tm（估算 Tm {tm_k:.0f} K ≥ 估算 Td {td_k:.0f} K；本程式的規則）", "structure": base}
    return base


# ---------------------------------------------------------------- Tm、Td


def _unit_temperature(prop: str, smiles: str) -> dict[str, Any]:
    """一個單元的 Tm 或 Td：書（Ym、Yd 基團加成）＞ 新方法。回傳 {value, M, method, reason?}。"""
    from . import td as _td
    from . import tm as _tm

    r = (_tm.compute_tm if prop == "tm" else _td.compute_td)(smiles)
    key = "tmK" if prop == "tm" else "tdK"
    if r["status"] == "invalid":
        raise ValueError(r["message"])
    if r["status"] == "ok" and math.isfinite(r[key]):
        m = r.get("sumM") or r.get("unitMass") or r.get("formulaMass")
        return {"value": r[key], "M": m, "method": "book", "book": r}
    f = _new_feats(smiles)
    miss = r.get("missing", [])
    why = f"書的 {'Ym' if prop == 'tm' else 'Yd,1/2'} 表缺基團（{len(miss)} 個原子）" if miss else "書的方法算不出"
    if prop == "td" and TD_BDE_ADOPTED and nm.TD_BDE in nm.calibration():
        # 任務 P8-15：Td 新方法加最弱鍵斷鍵能 BDE_min（xtb GFN2-xTB 單點；檢驗組誤差比原式小才採用，見 D77 補註）。xtb 算不出時退回原式（P8-10）。
        from . import xtb_bde

        b = xtb_bde.compute_unit_bde_min(smiles)
        if b["status"] == "ok":
            v = nm.predict(nm.TD_BDE, {**f, "bde": b["bdeMin"]}, nm.calibration()[nm.TD_BDE])
            return {"value": v, "M": f["M"], "method": "newMethod", "reason": why, "variant": TD_BDE_VARIANT, "model": nm.MODEL[nm.TD_BDE],
                    "bde": {"bdeMin": b["bdeMin"], "weakestBond": b["weakestBond"], "nBonds": b["nBonds"], "seconds": b["seconds"], "cached": b["cached"]}}
        why += f"；斷鍵能算不出（{b.get('reason')}），用不含斷鍵能的原式" if b["status"] != "ok" else ""
    v = nm.predict(prop, f, nm.calibration()[prop])
    return {"value": v, "M": f["M"], "method": "newMethod", "reason": why, "variant": nm.VARIANT, "model": nm.MODEL[prop]}


def resolve_temperature(prop: str, spec: Mapping[str, Any]) -> dict[str, Any]:
    """Tm 或 Td,1/2（聚合物）：書 ＞ 新方法；共聚物依 Y ＝ T·M 可加成。回傳 quantity 形式＋method。"""
    from . import td as _td
    from . import tm as _tm

    units = _units(spec)
    res = [(_unit_temperature(prop, s), x) for s, x in units]
    model = _tm.TM_MODEL if prop == "tm" else _td.TD_MODEL
    if len(res) == 1:
        u = res[0][0]
        value = u["value"]
        all_book = u["method"] == "book"
        notes = [] if all_book else [f"{u['reason']}，改用新方法補（{u['model']}）"]
    else:
        num = sum(x * u["value"] * u["M"] for u, x in res)
        den = sum(x * u["M"] for u, x in res)
        value = num / den
        all_book = all(u["method"] == "book" for u, _x in res)
        notes = [f"共聚物：Y ＝ T·M 可加成，T ＝ Σx·T_i·M_i ÷ Σx·M_i（單元：{'、'.join(('書' if u['method'] == 'book' else '新方法') for u, _x in res)}）"]
    if all_book:
        q = {"value": value, "unit": "K", "source": model, "status": "predicted", "method": "book", "note": "；".join(notes)}
        return with_unc(q, unc("book", prop, "book"))
    news = [u for u, _x in res if u["method"] != "book"]
    for u in news:
        if u.get("bde"):
            notes.append(f"含最弱鍵斷鍵能 BDE_min {u['bde']['bdeMin']:.0f} kcal/mol（xtb GFN2-xTB 單點，RDKit MMFF94 幾何、未做 xtb 最佳化，只當描述值）")
    variant = TD_BDE_VARIANT if prop == "td" and all(u.get("variant") == TD_BDE_VARIANT for u in news) else nm.VARIANT
    src_label = (NEW_LABEL + "（" + news[0]["model"] + "）") if len(res) == 1 else model + "；部分單元用新方法"
    q = {"value": value, "unit": "K", "source": src_label,
         "status": "predicted", "method": "newMethod", "note": "；".join(notes + ["參考趨勢"])}
    if prop == "td":
        bdes = [u["bde"] for u in news if u.get("bde")]
        if bdes:
            q["bde"] = bdes[0] if len(res) == 1 else bdes
    return with_unc(q, unc("polymer", prop, variant))


def td_level_quantity(q: Mapping[str, Any], level: int) -> dict[str, Any]:
    """任務 P8-40：`resolve_temperature("td", …)` 的結果（起點 Td,1/2）→ 選定的 TdX。
    value 換成 TdX（K，TGA 10 K/min）；uncertainty 換成 TdX 的預估誤差（Td50 54 K、其他 50 K，原誤差較大用原值）；
    t0K（起點 Td,1/2）、level、levels（五個 X 的 K 與 °C）另附，說明用。"""
    from . import td as _td

    t0 = q["value"]
    levels = _td.td_levels(t0)
    u0 = q.get("uncertainty")
    u = _td.level_uncertainty(level, u0)
    old = pm.uncertainty_text(u0) if u0 else ""
    note = "；".join(x for x in (p for p in str(q.get("note") or "").split("；")) if x and x != old)
    note = "；".join(x for x in (note, pm.uncertainty_text(u)) if x)
    return {**q, "value": levels[level], "uncertainty": u, "note": note, "t0K": t0, "level": level,
            "levels": {str(x): {"tdK": v, "tdC": v - 273.15} for x, v in levels.items()}}


# ---------------------------------------------------------------- 模數


MODULUS_NEW_METHOD_REASON = (
    "書的 Rao、Hartmann 方法算不出（缺基團）；P8-10 的模數新方法不採用（任務 P8-11，D77 補註：校準 R² 只有 0.27、0.38，體積模數的極化率係數為負，與物理預期相反）"
)


def _unit_moduli(smiles: str, allow_new: bool = False) -> dict[str, Any]:
    """一個單元的 K、G：書（Rao／Tobolsky、Hartmann；V 用新方法密度，同 /modulus）。書算不出時：
    任務 P8-11 起不用新方法（allow_new = False，預設），該量為 None；allow_new = True 才用 P8-10 的新方法（程式保留紀錄，結果頁不用）。"""
    from . import modulus as _mod

    pred = pm.predict_unit(smiles)
    dens = pred["values"]["density"]
    r = _mod.compute_modulus(smiles, dens, None)
    out: dict[str, Any] = {"vm": pred["vm"], "book": r}
    for key, prop in (("bulkModulus", "bulk_modulus"), ("shearModulus", "shear_modulus")):
        v = (r.get(key) or {}).get("value") if r.get("status") != "invalid" else None
        if v is not None:
            out[prop] = {"value": v, "method": "book"}
        elif allow_new:
            out[prop] = {"value": _new_value(prop, smiles), "method": "newMethod"}
        else:
            out[prop] = {"value": None, "method": None}
    return out


def resolve_moduli(spec: Mapping[str, Any], allow_new: bool = False) -> dict[str, dict[str, Any]]:
    """K、G、ν、E（quantity 形式）。K、G：書（任務 P8-11 起不補新方法，allow_new = True 才補）；ν、E 由 K、G 依 Table 13.2 算出，誤差由 K、G 傳遞。
    任一單元的 K（或 G）算不出時，該量為缺值；ν、E 需要 K、G 都有。"""
    from . import modulus as _mod

    units = _units(spec)
    res = [(_unit_moduli(s, allow_new), x) for s, x in units]
    out: dict[str, dict[str, Any]] = {}
    vals: dict[str, tuple[float, float, str]] = {}
    for prop, label in (("bulk_modulus", "體積模數"), ("shear_modulus", "剪切模數")):
        src_book = _mod.MODULUS_MODEL if prop == "bulk_modulus" else _mod.SOURCE_HARTMANN
        if any(u[prop]["value"] is None for u, _x in res):
            out[prop] = {"value": None, "unit": "GPa", "source": src_book, "status": "missing", "reason": f"{label}：{MODULUS_NEW_METHOD_REASON}"}
            continue
        if len(res) == 1:
            u = res[0][0][prop]
            v, method = u["value"], u["method"]
            notes: list[str] = [] if method == "book" else [f"書的方法缺基團，改用新方法補（{nm.MODEL[prop]}）", "參考趨勢"]
        else:
            vt = sum(x * u["vm"] for u, x in res)
            v = sum(x * u["vm"] * u[prop]["value"] for u, x in res) / vt
            method = "book" if all(u[prop]["method"] == "book" for u, _x in res) else "newMethod"
            notes = [COPOLYMER_SIMPLE]
        if method == "book":
            u_ = unc("book", prop, "book")
            src = src_book
        else:
            u_ = unc("polymer", prop, nm.VARIANT)
            src = f"{NEW_LABEL}（{nm.MODEL[prop]}）"
        q = with_unc({"value": v, "unit": "GPa", "source": src, "status": "predicted", "method": method, "note": "；".join(notes)}, u_)
        out[prop] = q
        vals[prop] = (v, (u_ or {}).get("value", 0.0) if u_ else 0.0, method)
    if len(vals) < 2:
        why = f"需要 K 與 G：{MODULUS_NEW_METHOD_REASON}"
        for prop in ("poisson_ratio", "young_modulus"):
            out[prop] = {"value": None, "unit": "" if prop == "poisson_ratio" else "GPa", "source": _mod.SOURCE_TABLE132, "status": "missing", "reason": why}
        return out
    k, dk, km = vals["bulk_modulus"]
    g, dg, gm = vals["shear_modulus"]
    nu, e = nm.poisson_young(k, g)
    dnu, de = nm.poisson_young_errors(k, g, dk, dg)
    method = "book" if km == "book" and gm == "book" else "newMethod"
    basis = "由 K、G 的預估誤差一階傳遞"
    out["poisson_ratio"] = {"value": nu, "unit": "", "source": _mod.SOURCE_TABLE132, "status": "predicted", "method": method,
                            "uncertainty": {"value": dnu, "unit": "", "n": None, "basis": basis}, "note": f"ν ＝ (3K − 2G)/(2(3K + G))（書 Table 13.2）；預估誤差 ±{dnu:.2g}（{basis}）"}
    out["young_modulus"] = {"value": e, "unit": "GPa", "source": _mod.SOURCE_TABLE132, "status": "predicted", "method": method,
                            "uncertainty": {"value": de, "unit": "GPa", "n": None, "basis": basis}, "note": f"E ＝ 9KG/(3K + G)（書 Table 13.2）；預估誤差 ±{de:.2g} GPa（{basis}）"}
    return out


# ---------------------------------------------------------------- KΘ


def resolve_ktheta(spec: Mapping[str, Any], molar_mass: float | None) -> dict[str, Any]:
    """KΘ 與 [η]Θ：書（Table 9.3）＞ 新方法（J 由結構計數）；共聚物 KΘ ＝ ((Σx·J ＋ 4.2·Σx·Z)/Σx·M)²。"""
    from . import viscosity as _v

    units = _units(spec)
    js, zs, ms, methods = [], [], [], []
    for s, x in units:
        b = _v.compute_theta(s)
        if b["status"] == "ok":
            js.append(x * b["sumJ"])
            zs.append(x * b["z"])
            ms.append(x * b["unitMass"])
            methods.append("book")
        elif b["status"] == "invalid":
            raise ValueError(b["message"])
        else:
            f = _new_feats(s)
            c = nm.calibration()["ktheta"]
            j = sum(c[name] * f[name] for name, _ in nm.TERMS["ktheta"])
            js.append(x * j)
            zs.append(x * f["Z"])
            ms.append(x * f["M"])
            methods.append("newMethod")
    kt = ((sum(js) + 4.2 * sum(zs)) / sum(ms)) ** 2
    book = all(m == "book" for m in methods)
    notes = [] if book else ["書 Table 9.3 缺基團，J 改用新方法（結構計數）補", "參考趨勢"]
    if len(units) > 1:
        notes.insert(0, "共聚物：J、Z、M 依莫耳分率加成（書式 9.42 的 J 可加成）")
    u = unc("book", "ktheta", "book") if book else unc("polymer", "ktheta", nm.VARIANT)
    src = _v.THETA_MODEL if book else f"{NEW_LABEL}（{nm.MODEL['ktheta']}）"
    q = with_unc({"value": kt, "unit": _v.KTHETA_UNIT, "source": src, "status": "predicted", "method": "book" if book else "newMethod", "note": "；".join(notes)}, u)
    out = {"kTheta": q}
    if molar_mass is None:
        out["etaTheta"] = {"value": None, "unit": _v.LVN_UNIT, "source": src, "status": "missing", "reason": "沒有分子量 M"}
    else:
        eta = kt * math.sqrt(molar_mass)
        ue = None if u is None else {**u, "value": u["value"] * math.sqrt(molar_mass), "unit": _v.LVN_UNIT, "basis": f"{u['basis']}；由 KΘ 的誤差乘 M^½"}
        out["etaTheta"] = with_unc({"value": eta, "unit": _v.LVN_UNIT, "source": src + "；[η]Θ ＝ KΘ·M^½（式 9.34）", "status": "predicted",
                                    "method": q["method"], "valueDlPerG": eta / 100.0, "molarMass": molar_mass, "note": "；".join(notes)}, ue)
    return out


# ---------------------------------------------------------------- 聚合物表面能


def polymer_surface(spec: Mapping[str, Any]) -> dict[str, Any]:
    """聚合物的 γ、γd、γp：書 Table 8.7 ＞ 新方法（Table 8.7 校準）。回傳 {status, gamma, gamma_d, gamma_p（quantity）, method, note}。"""
    from . import interfacial as itf

    units = _units(spec)
    if len(units) == 1:
        row = itf.polymer_row_for(units[0][0], "8.7")
        if row is not None and row.has_components:
            src = f"文獻值：{row.source}（{row.name_en}）"
            q = {k: {"value": v, "unit": "mN/m", "source": src, "status": "literature", "method": "literature", "note": ""}
                 for k, v in (("gamma", row.gamma_d + row.gamma_p), ("gamma_d", row.gamma_d), ("gamma_p", row.gamma_p))}
            return {"status": "ok", "method": "table8.7", **q, "row": row.id}
    parts = []
    similar = 0
    for s0, x in units:
        s = fixed_writing(s0)  # 任務 P8-52：Table 8.7 查不到時的整段計算都用固定寫法，換寫法結果才會相同
        f = _new_feats(s)
        cal = nm.calibration()
        gd, gp = nm.predict("gamma_d", f, cal["gamma_d"]), nm.predict("gamma_p", f, cal["gamma_p"])
        g = similar_surface_tension(s)  # 任務 P8-51：Parachor γ ＋ 相似結構修正；算得出時 γd、γp 乘同一個比例，使 γd ＋ γp ＝ γ
        if g is not None and gd + gp > 0:
            gd, gp, similar = gd * g / (gd + gp), gp * g / (gd + gp), similar + 1
        parts.append((gd, gp, x, pm.predict_unit(s)["vm"]))
    vt = sum(x * vm for _d, _p, x, vm in parts)
    gd = sum(x * vm * d for d, _p, x, vm in parts) / vt
    gp = sum(x * vm * p for _d, p, x, vm in parts) / vt
    all_similar = similar == len(units)
    notes = ["書 Table 8.7 沒有這個聚合物，改用新方法"] + ([] if all_similar else ["參考趨勢"]) + ([COPOLYMER_SIMPLE] if len(units) > 1 else [])
    out: dict[str, Any] = {"status": "ok", "method": "newMethod"}
    for key, v, prop in (("gamma_d", gd, "gamma_d"), ("gamma_p", gp, "gamma_p"), ("gamma", gd + gp, "gamma")):
        u = unc("polymer", prop, nm.VARIANT)
        if all_similar:
            u = {"value": SIMILAR_GAMMA_UNC, "unit": "mN/m", "n": 26, "basis": "依 26 個已知聚合物留一法檢驗", "source": "相似結構修正（見計算方法）"}
            if key != "gamma":
                u = {**u, "value": SIMILAR_GAMMA_UNC * v / (gd + gp)}
        out[key] = with_unc({"value": v, "unit": "mN/m", "source": f"{NEW_LABEL}（{nm.MODEL['gamma_d' if key == 'gamma' else key]}；γ ＝ γd ＋ γp）",
                             "status": "predicted", "method": "newMethod", "note": "；".join(notes)}, u)
    return out


SIMILAR_GAMMA_UNC = 3.6  # mN/m：26 筆留一法平均差（任務 P8-51；任務 P8-52 改用固定寫法重算為 3.6）


def fixed_writing(smiles: str) -> str:
    """任務 P8-52：同一重複單元的固定寫法（similar_structure.fixed_writing；相似結構模組晚一點才載入）。"""
    from . import similar_structure as ss

    return ss.fixed_writing(smiles)


def similar_feats(smiles: str) -> dict[str, float]:
    """相似結構修正用的特徵：新方法描述值加密度（任務 P8-51）。任務 P8-52：先換成固定寫法。"""
    smiles = fixed_writing(smiles)
    return {**_new_feats(smiles), "rho": pm.predict_unit(smiles)["values"]["density"]}


def similar_surface_tension(smiles: str) -> float | None:
    """任務 P8-51：γ ＝ Parachor γ（三組有值者的平均）＋ 相似結構修正。Parachor 沒有任何一組有值時回 None（維持現在的方法）。"""
    from . import similar_structure as ss
    from .parachor import compute_surface_tension

    smiles = fixed_writing(smiles)
    feats = similar_feats(smiles)
    r = compute_surface_tension(smiles, 25.0, density=feats["rho"])
    gs = [x["gamma"]["value"] for x in (r.get("sets") or []) if x.get("gamma", {}).get("value") is not None]
    if r.get("status") != "ok" or not gs:
        return None
    return sum(gs) / len(gs) + ss.predict("surface_tension", smiles, feats)


SIMILAR_BETA_UNC = 13e-6  # K⁻¹：α 平均差 0.38×10⁻⁴ K⁻¹ ÷ 3（任務 P8-51）


def similar_glassy_alpha(spec: Mapping[str, Any]) -> float:
    """任務 P8-51：Tg 以下的體膨脹係數 α（K⁻¹）＝ 相似結構預測值（1e-4 K⁻¹ 為單位）× 1e-4；共聚物依體積分率（x·Vm）加權。"""
    from . import similar_structure as ss

    units = _units(spec)
    units = [(fixed_writing(s), x) for s, x in units]  # 任務 P8-52：固定寫法
    parts = [(ss.predict("alpha_glassy", s, similar_feats(s)) * 1e-4, x * pm.predict_unit(s)["vm"]) for s, x in units]
    total = sum(w for _a, w in parts)
    return sum(a * w for a, w in parts) / total
