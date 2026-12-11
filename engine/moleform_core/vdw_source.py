"""凡德瓦體積的來源順序（任務 P8-9；DECISIONS D77；使用者 2026-12-04 已定的順序）。

自由體積（Vf ＝ 凡德瓦體積 × 使用者的經驗係數）與相對 Tg 法用到的凡德瓦體積：
1. `/descriptors` 的 3D 凡德瓦體積（RDKit 3D，`descriptors.compute_descriptors` 的 vdwVolume3d；重複單元為（三聚體 − 單體）÷ 2）；
2. 算不出時用使用者的 Vω 表（`free_volume.compute_free_volume_unit`）。
係數表與係數的判定規則不改（`free_volume._pick_coefficient`）。`free_volume.py`、`relative_tg.py` 本身不改（與 TypeScript 黃金檔一致）：
自由體積由本模組重新組合；相對 Tg 法以 `relative_tg.VDW_PROVIDER`（ContextVar，預設不用）注入。
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Mapping

from . import free_volume as fv

A3_TO_CM3_PER_MOL = 0.602214076
"""1 Å³／分子 × N_A ＝ 0.602214076 cm³/mol"""
LABEL_3D = "3D 凡德瓦體積（RDKit 3D 構象，ComputeMolVolume）"
LABEL_VOMEGA = "使用者的 Vω 表（3D 體積算不出時的退路）"


def vdw_3d(smiles: str) -> tuple[float | None, str]:
    """3D 凡德瓦體積（cm³/mol，每單元或每分子）；算不出時回傳 (None, 原因)。不用 xtb（體積只用 RDKit）。"""
    from . import descriptors as ds

    try:
        d = ds.compute_descriptors(smiles, use_xtb=False, use_cache=True)
    except Exception as e:  # noqa: BLE001
        return None, f"3D 體積算不出：{e}"
    v = d["descriptors"]["vdwVolume3d"]["value"]
    if v is None or not v > 0:
        return None, "3D 體積算不出"
    return v * A3_TO_CM3_PER_MOL, ""


def vdw_volume(smiles: str) -> dict[str, Any]:
    """{value, source: '3d'|'vomega'|None, label, reason}。"""
    v, why = vdw_3d(smiles)
    if v is not None:
        return {"value": v, "source": "3d", "label": LABEL_3D, "reason": ""}
    u = fv.compute_free_volume_unit(smiles)
    if u["status"] == "ok":
        return {"value": u["vomega"], "source": "vomega", "label": LABEL_VOMEGA, "reason": why}
    return {"value": None, "source": None, "label": "", "reason": f"{why}；Vω 表也缺基團"}


# ---------------------------------------------------------------- 自由體積


def _unit_free_volume(smiles: str) -> dict[str, Any]:
    from .mol_graph import mol_from_smiles, read_graph

    unit = fv.compute_free_volume_unit(smiles)
    if unit["status"] == "invalid":
        return unit
    v, why = vdw_3d(smiles)
    if v is None:
        if unit["status"] == "ok":
            return {**unit, "volumeSource": "vomega", "volumeLabel": LABEL_VOMEGA, "volume3dReason": why}
        return {**unit, "volumeSource": None, "volume3dReason": why}
    mol = mol_from_smiles(smiles)
    coef = fv._pick_coefficient(mol, read_graph(mol), fv.load_free_volume_coefficients())
    return {
        "status": "ok", "smiles": smiles, "polymer": "*" in smiles, "volume": v, "vomega": unit.get("vomega"), "coefficient": coef,
        "vf": v * coef["coefficient"], "volumeSource": "3d", "volumeLabel": LABEL_3D, "sources": unit.get("sources", []),
    }  # fmt: skip


def compute_free_volume(smiles: str, spec: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Vf ＝ 凡德瓦體積（3D 優先、Vω 表退路）× 經驗係數；共聚物按莫耳分率加權（同 free_volume.compute_free_volume）。"""
    from .copolymer import analyze_polymer_units

    spec_units = spec.get("units") if spec is not None else None
    multi = spec_units is not None and len(spec_units) > 1
    if multi:
        analysis = analyze_polymer_units(smiles, spec)
        if not analysis["ok"]:
            return {"status": "invalid", "smiles": smiles, "message": analysis["problem"]["message"]}
        parts = [(u["smiles"], u["molFraction"]) for u in analysis["units"]]
    else:
        only = spec_units[0]["smiles"] if spec_units is not None and len(spec_units) == 1 else smiles
        parts = [(only, 1.0)]
    comps = []
    for s, x in parts:
        u = _unit_free_volume(s)
        if u["status"] == "invalid":
            return {"status": "invalid", "smiles": smiles, "message": u["message"]}
        comps.append({"smiles": s, "molFraction": x, "unit": u})
    bad = [c for c in comps if c["unit"]["status"] != "ok"]
    if bad:
        return {"status": "missing", "smiles": smiles, "components": comps,
                "message": "3D 體積算不出，Vω 表也缺基團：" + "、".join(f"「{c['smiles']}」" for c in bad)}
    vf = sum(c["molFraction"] * c["unit"]["vf"] for c in comps)
    vol = sum(c["molFraction"] * (c["unit"]["volume"] if c["unit"]["volumeSource"] == "3d" else c["unit"]["vomega"]) for c in comps)
    srcs = list(dict.fromkeys(c["unit"]["volumeLabel"] for c in comps))
    return {
        "status": "ok", "smiles": smiles, "polymer": any(c["unit"]["polymer"] for c in comps), "copolymer": multi, "vf": vf, "volume": vol,
        "effectiveCoefficient": vf / vol, "components": comps, "volumeSources": srcs,
        "model": "使用者定義的經驗自由體積法：Vf ＝ 凡德瓦體積 × 經驗係數（係數表與判定規則同 free_volume_coefficients.csv）；凡德瓦體積來源："
                 + "、".join(srcs) + "（任務 P8-9，D77：3D 優先，算不出才用 Vω 表）",
    }  # fmt: skip


# ---------------------------------------------------------------- 相對 Tg 法


def _relative_tg_provider(smiles: str) -> dict[str, Any] | None:
    r = vdw_volume(smiles)
    if r["value"] is None:
        return None
    return {"vw": r["value"], "note": f"VvdW 來源：{r['label']}"}


@contextmanager
def relative_tg_volumes() -> Iterator[None]:
    """在這個範圍內，相對 Tg 法的 VvdW 改用 3D ＞ Vω 表（取代書的 VW；D77）。"""
    from . import relative_tg as rt

    token = rt.VDW_PROVIDER.set(_relative_tg_provider)
    try:
        yield
    finally:
        rt.VDW_PROVIDER.reset(token)
