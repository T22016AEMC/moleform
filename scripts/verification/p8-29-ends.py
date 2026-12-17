"""任務 P8-29 第四部分：共聚物其他物性的兩端檢查（只報告，不修）。
用兩個公開代表單元（苊烯單元＝單元 1、甲基丙烯酸甲酯單元＝單元 2）各組一個共聚物，比較單元 1 為 1 mol% 和 99 mol% 時的值，與對應均聚物
（1 mol% → 單元 2 的均聚物；99 mol% → 單元 1 的均聚物）的值；差距超過該物性的 ±（沒有 ± 時超過 5 %）就標出，並寫兩邊各走哪個方法。
Tg 以下的熱膨脹（式 4.27）用各自採用的成分 Tg（簡易，Mn 15000）。
執行：engine/.venv/Scripts/python scripts/verification/p8-29-ends.py [輸出 JSON 路徑]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import moleform_engine as eng  # noqa: E402

ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23"
MMA = "[*:1]CC([*:2])(C)C(=O)OC"
MN = 15000
RH = 0.7


def spec_of(x1: float) -> dict:
    """單元 1 的莫耳分率 x1（%）：0／100 是單元 2／單元 1 的均聚物（沒有 units）"""
    if x1 <= 0:
        return {"smiles": MMA}
    if x1 >= 100:
        return {"smiles": ACE}
    return {"smiles": ACE, "units": [{"smiles": ACE, "fraction": x1}, {"smiles": MMA, "fraction": 100 - x1}], "fractionBasis": "mol"}


def ok(reply: tuple[int, dict]) -> dict:
    code, body = reply
    return body if code == 200 else {}


def q(x: dict | None) -> tuple[float | None, float | None]:
    if not isinstance(x, dict) or x.get("value") is None:
        return None, None
    return x["value"], (x.get("uncertainty") or {}).get("value")


def method_of(x: dict | None, fallback: str = "") -> str:
    if not isinstance(x, dict):
        return fallback
    m = x.get("method") or x.get("methodId") or ""
    return str(m) if m else fallback


def properties(x1: float) -> dict[str, dict]:
    s = spec_of(x1)
    units = s.get("units")
    comp = {"smiles": s["smiles"], **({"units": units, "fractionBasis": "mol"} if units else {})}  # 介面送的欄位（共聚物帶 smiles 與 units）
    dens = {"units": units, "fractionBasis": "mol"} if units else {"smiles": s["smiles"]}  # 成分密度：共聚物不送 smiles
    out: dict[str, dict] = {}

    def put(name: str, unit: str, value: float | None, pm: float | None, method: str) -> None:
        out[name] = {"value": value, "pm": pm, "unit": unit, "method": method}

    # 成分 Tg（採用值）：給 Tg 以下的熱膨脹用
    tg_comp = {"id": "c", "name": "c", "category": "Resin", "canonicalSmiles": s["smiles"], "polymer": {"mwInput": 2 * MN, **({"units": units, "fractionBasis": "mol"} if units else {})}, "tgChoice": "simple"}
    tgb = ok(eng.handle_tg_mixing({"components": [tg_comp], "wtPct": {"c": 100}, "mn": {"c": MN}}))["components"][0]
    put("Tg（成分，供參考）", "K", tgb["tgK"], (tgb.get("tgUncertainty") or {}).get("value"), tgb["tgSource"])
    d = ok(eng.handle_mixture_density({"components": [{"name": "c", "w": 1, **dens}]}))
    v, u = q(d.get("quantities", {}).get("density"))
    put("密度", "g/cm³", v, u, str((d.get("components") or [{}])[0].get("densitySource", "")))
    de = ok(eng.handle_dielectric(comp))
    for key, name in (("epsilon", "介電常數 ε"), ("refractiveIndex", "折射率 n")):
        x = de.get("quantities", {}).get(key)
        v, u = q(x)
        put(name, "", v, u, method_of(x, str((x or {}).get("methodId", ""))))
    m = ok(eng.handle_moisture({**comp, "rh": RH}))
    v, u = q(m.get("quantity"))
    put("吸濕量", "g 水／100 g", v, u, "book（Table 18.14，各單元質量分率加權）" if units else "book（Table 18.14）")
    cte = ok(eng.handle_cte({**comp, "tgK": tgb["tgK"], "tgSourceLabel": tgb.get("tgSourceLabel")}))
    for key, name in (("rubberyBeta", "線膨脹係數 CTE（Tg 以上）"), ("glassyBeta", "線膨脹係數 CTE（Tg 以下，式 4.8b）"), ("glassyFromTgBeta", "線膨脹係數 CTE（Tg 以下，式 4.27）")):
        x = cte.get("quantities", {}).get(key)
        v, u = q(x)
        put(name, "K⁻¹", v, u, method_of(x, "book"))
    fv = ok(eng.handle_free_volume(comp))
    v, u = q(fv.get("quantity"))
    put("自由體積 Vf", "cm³/mol", v, u, "經驗係數法")
    hsp = ok(eng.handle_hsp(comp))
    for key, name in (("deltaD", "HSP δD"), ("deltaP", "HSP δP"), ("deltaH", "HSP δH")):
        x = hsp.get("quantities", {}).get(key)
        v, u = q(x)
        put(name, "MPa^0.5", v, u, str(hsp.get("method", "")))
    td = ok(eng.handle_td(comp))
    v, u = q(td.get("quantity"))
    put("分解溫度 Td", "K", v, u, str(td.get("method", "")))
    vis = ok(eng.handle_viscosity({"temperatureC": 25, "polymer": {**comp, "molarMass": MN}}))
    kt = (((vis.get("polymer") or {}).get("theta") or {}).get("quantities") or {}).get("kTheta")
    v, u = q(kt)
    put("聚合物黏度常數 KΘ", "cm³·mol^½/g^(3/2)", v, u, method_of(kt))
    wet = ok(eng.handle_wetting({"solid": comp, "liquid": {"smiles": "O"}}))
    g = (wet.get("solid") or {}).get("gamma")
    v, u = q(g)
    put("固體表面能 γSV", "mN/m", v, u, method_of(g, "newMethod" if g else ""))
    return out


def main() -> None:
    homo1, homo2 = properties(100), properties(0)  # 單元 1（苊烯）均聚物、單元 2（MMA）均聚物
    result: dict = {"單元 1": ACE, "單元 2": MMA, "Mn": MN, "RH": RH, "rows": []}
    for x1, homo, label in ((1, homo2, "單元 1 = 1 mol%（對照單元 2 均聚物）"), (99, homo1, "單元 1 = 99 mol%（對照單元 1 均聚物）")):
        cop = properties(x1)
        for name, c in cop.items():
            h = homo[name]
            row = {"組成": label, "物性": name, "單位": c["unit"], "共聚物": c["value"], "均聚物": h["value"], "共聚物±": c["pm"], "均聚物±": h["pm"], "共聚物方法": c["method"], "均聚物方法": h["method"]}
            if c["value"] is None or h["value"] is None:
                both = c["value"] is None and h["value"] is None
                row.update({"差": None, "門檻": None, "超過": not both, "原因": "兩邊都缺值" if both else "一邊缺值、另一邊有值"})
            else:
                diff = c["value"] - h["value"]
                pm = c["pm"] if c["pm"] is not None else h["pm"]
                limit = pm if pm is not None else 0.05 * abs(h["value"])
                row.update({"差": diff, "門檻": limit, "門檻依據": "±" if pm is not None else "5 %", "超過": abs(diff) > limit})
            result["rows"].append(row)
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "verification" / "p8-29-共聚物兩端檢查.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    flagged = [r for r in result["rows"] if r["超過"]]
    print(f"{len(result['rows'])} 項檢查，{len(flagged)} 項超過門檻 → {out}")
    for r in flagged:
        print(f"  {r['組成'][:12]} {r['物性']}：共聚物 {r['共聚物']}（{r['共聚物方法']}）／均聚物 {r['均聚物']}（{r['均聚物方法']}）差 {r['差']}／門檻 {r['門檻']}".encode("cp950", "replace").decode("cp950"))


if __name__ == "__main__":
    main()
