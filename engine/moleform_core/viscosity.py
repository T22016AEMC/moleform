"""黏度：溶劑與溫度依賴、聚合物溶液（任務 P8-2，PLAN 8.4、8.5）。直接寫在 Python（D62）。

出處：van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009)。
- 8.4 溶劑黏度：純溶劑黏度取自 solvents.csv（含溫度與來源）；溫度依賴用式 16.15a（Andrade）η = B·exp(Eη/RT)：使用者給兩個溫度的黏度，或 B 與 Eη；
  書只給「多數溶劑 Eη 在 7–14 kJ/mol」（書頁 608）這個範圍，**不當預設值**，只作範圍檢查（超出給 assumed 警示）；（任務 P8-25 起，只有一個溫度的資料時改用 Joback 的溫度係數換算，見下）。
- 任務 P8-25（D73 補註，使用者決定「目標是不能缺值」）：任何溶劑、任何溫度都算得出黏度。順序：① 溶劑資料表同溫度的文獻值 → 使用者輸入的 Andrade 參數 →
  ② 資料表有值但溫度不同：以資料表值為基準、溫度係數取 Joback 式 12（換算值）→ ③ 資料表沒有：Joback 式 12（估算值，± 取 engine/scripts/p8_25_joback_viscosity_check.py 的 18 筆平均絕對百分比誤差）
  → ④ Joback 有基團沒有 ηA、ηB：缺值並寫明基團。
- **混合溶劑黏度**：書中沒有混合規則（第 8、9、15、16 章與索引逐章查證；8.2.2 節的 Grunberg–Nissan 式 8.3 是表面張力的內聚功 Wcoh，不是混合黏度式，不可挪用）；
  改用 Grunberg & Nissan (1949, Nature 164, 799) 的混合黏度式，交互作用參數 Gij 一律取 0（D73 補註）。
- 8.5 聚合物溶液：Θ 條件 [η]Θ = KΘ·M^½（式 9.34），KΘ 由式 9.42（J = KΘ^½·M − 4.2Z，書頁 253；任務卡寫成 KΘ·M^½ 與書不符，以書為準，並與 Table 9.4 的算值互證）與
  Table 9.3 基團 J 求得；Z 為每結構單元的主鏈原子數（沿用既有主鏈判定）。Mark–Houwink（式 9.32、9.33）K 與 a 一律由使用者輸入，**不內建任何 K、a**；
  Stockmayer–Fixman（式 9.38）B 由使用者輸入；濃溶液（式 16.21）K 由使用者輸入，沒有 K 時只輸出指數關係。書給特定系統的實驗圖（PVC–環己酮 Fig. 16.2）不當通用公式。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from rdkit import Chem
from rdkit.Chem import Descriptors

from . import joback as _jb
from . import method_catalog as _mc
from . import solvents as _sv
from . import tg as _tg
from . import vm as _vm
from .csv_reader import js_trim
from .mol_graph import mol_from_smiles, read_graph
from .tables import read_data_file
from .y_tables import _records, parse_book_number

J_GROUPS_FILE = "viscosity_j_groups.csv"
J_GROUPS_COLUMNS = ["id", "group", "smarts", "j", "source", "review_status", "positives", "negatives", "notes"]
ACRYLIC_ROW = "J18"
ESTER_ROW = "J17"

GAS_CONSTANT = 8.314462618  # J/(mol·K)（CODATA 2018，SI 定義值）
ANDRADE_MODEL = "Andrade 式 η = B·exp(Eη/RT)（van Krevelen & te Nijenhuis 4th ed. (2009)，式 16.15a，書頁 608；式 15.32 同形）"
THETA_MODEL = "Θ 條件極限黏度數：[η]Θ = KΘ·M^½（式 9.34）；KΘ 由 J = KΘ^½·M − 4.2Z（式 9.42）與 Table 9.3 基團貢獻求得（van Krevelen & te Nijenhuis 4th ed. (2009)，9.3.3 節，書頁 253）"
MH_MODEL = "Mark–Houwink 式 [η] = K·M^a（van Krevelen & te Nijenhuis 4th ed. (2009)，式 9.32、9.33，書頁 252）；K 與 a 由使用者輸入"
SF_MODEL = "Stockmayer–Fixman 式 [η] = KΘ·M^½ + B·M（式 9.38，書頁 252）；B 由使用者輸入"
CONC_MODEL = "濃溶液冪律式 η = K·c^a·M^b（式 16.21，書頁 607；書的算例 PVC–環己酮 a = 5.4、b = 3.4，書頁 608）；K 由使用者輸入"
JOBACK_ETA_MODEL = (
    "Joback & Reid (1987) 液體黏度式 ηL = MW·exp{[Σ(ηA) − 597.82]/T + Σ(ηB) − 11.202}（Chem. Eng. Commun. 57, 233–243，Table II 式 12，書頁 234；"
    "基團值 Table III，書頁 237–238）"
)
JOBACK_ANCHOR_MODEL = (
    "以資料表的文獻值為基準，溫度依賴取 Joback 式 12：η(T) = η表 × exp{[Σ(ηA) − 597.82] × (1/T − 1/T表)}（Joback & Reid 1987，Table II 式 12，書頁 234；基團值 Table III，書頁 237–238）"
)
GRUNBERG_MODEL = (
    "Grunberg & Nissan (1949) 混合黏度式 ln η混 = Σ xi·ln ηi + Σi<j xi·xj·Gij（Nature 164, 799–800）；xi 為莫耳分率，交互作用參數 Gij 未校正，一律取 0"
)
GRUNBERG_G = 0.0  # 交互作用參數 Gij（D73 補註：未校正，一律 0）
JOBACK_ETA_C1 = 597.82  # 式 12 的常數
JOBACK_ETA_C2 = 11.202
JOBACK_TC_A = 0.584  # 式 4 的常數
JOBACK_TC_B = 0.965
JOBACK_RANGE_TR = 0.7  # 論文書頁 238：黏度式適用到對比溫度約 0.7
TREND_NOTE = "參考趨勢，非定量保證；書公式預估誤差見 MODELS.md"
VISCOSITY_DISCLAIMER = (
    "本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。"
)
ETA_UNIT = "mPa·s"
LVN_UNIT = "cm³/g"
KTHETA_UNIT = "cm³·mol^½/g^(3/2)"
E_LOW_KJ = 7.0  # 書頁 608：「for most solvents between 7 and 14 kJ/mol」
E_HIGH_KJ = 14.0
A_THETA = 0.5  # 式 9.34、9.36：Θ 條件 a = ½，剛棒 a = 2
A_ROD = 2.0
A_GOOD_SOLVENT_NOTE = "書頁 255：良溶劑中 a ≈ 0.8"
TEMPERATURE_MATCH_TOL_C = 0.01
THETA_NUMBER_NOTE = "Table 9.3 的括號值書標為不確定，可信度較低"


class ViscosityTableError(Exception):
    """Table 9.3 資料表格式錯誤（D22：不靜默略過）。"""

    def __init__(self, issues: list[str]):
        super().__init__("；".join(issues))
        self.issues = issues


@dataclass(frozen=True)
class JGroupRow:
    id: str
    name: str
    smarts: str
    j: float
    tentative: bool
    source: str
    positives: tuple[str, ...]
    negatives: tuple[str, ...]
    notes: str

    def usable(self) -> bool:
        return self.smarts != ""

    def to_yg_row(self) -> _tg.YgGroupRow:
        return _tg.YgGroupRow(
            id=self.id, name=self.name, smarts=self.smarts, ygi=self.j, mi=0.0, tentative=self.tentative, state="",
            section="Table 9.3", kind="單一基團", condition="", source=self.source, audit="pending",
            positives=self.positives, negatives=self.negatives, notes=self.notes,
        )  # fmt: skip


@lru_cache(maxsize=1)
def load_j_groups() -> tuple[JGroupRow, ...]:
    issues: list[str] = []
    rows: list[JGroupRow] = []
    for no, c in enumerate(_records(read_data_file(J_GROUPS_FILE), J_GROUPS_FILE, J_GROUPS_COLUMNS), start=2):
        id_, name, smarts, j, source, status, pos, neg, notes = c
        where = f"{J_GROUPS_FILE} 第 {no} 列"
        try:
            parsed = parse_book_number(j)
        except ValueError as e:
            issues.append(f"{where}：{e}")
            continue
        if parsed is None:
            issues.append(f"{where}：J 不可空白")
            continue
        if id_ == "" or name == "":
            issues.append(f"{where}：id、group 不可空白")
        if "Table 9.3" not in source or "頁" not in source:
            issues.append(f"{where}：出處需寫明書名、表號（Table 9.3）與書頁碼（D22）")
        if status != "pending":
            issues.append(f"{where}：review_status 必須是 pending")
        if smarts != "" and (js_trim(pos) == "" or js_trim(neg) == ""):
            issues.append(f"{where}：有 SMARTS 的列需要正例與反例（D22）")
        rows.append(
            JGroupRow(id_, name, smarts, parsed[0], parsed[1], source, _tg._split_list(pos), _tg._split_list(neg), notes)
        )  # fmt: skip
    ids = [r.id for r in rows]
    for dup in {i for i in ids if ids.count(i) > 1}:
        issues.append(f"{J_GROUPS_FILE}：id 重複：{dup}")
    if ACRYLIC_ROW not in ids or ESTER_ROW not in ids:
        issues.append(f"{J_GROUPS_FILE}：缺少 {ESTER_ROW} 或 {ACRYLIC_ROW}")
    if issues:
        raise ViscosityTableError(issues)
    return tuple(rows)


@lru_cache(maxsize=1)
def j_yg_rows() -> tuple[_tg.YgGroupRow, ...]:
    return tuple(r.to_yg_row() for r in load_j_groups() if r.usable())


def _q(value: float | None, unit: str, source: str, status: str = "predicted", **extra: Any) -> dict[str, Any]:
    if value is None:
        return {"value": None, "unit": unit, "source": source, "status": "missing", **extra}
    return {"value": value, "unit": unit, "source": source, "status": status, **extra}


def _positive(v: object, label: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not v > 0:
        raise ValueError(f"{label} 必須是大於 0 的有限數字")
    return float(v)


def _finite(v: object, label: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{label} 必須是有限數字")
    return float(v)


# ---------- 8.4 溶劑黏度與溫度依賴 ----------


def andrade_from_points(t1_c: float, eta1: float, t2_c: float, eta2: float) -> tuple[float, float]:
    """兩個溫度的黏度 → (Eη 單位 J/mol, B 單位同 η)。式 16.15a：ln η = ln B + Eη/(R·T)。"""
    t1, t2 = t1_c + 273.15, t2_c + 273.15
    if t1 == t2:
        raise ValueError("兩個溫度不可相同")
    e = GAS_CONSTANT * math.log(eta1 / eta2) / (1 / t1 - 1 / t2)
    b = eta1 / math.exp(e / (GAS_CONSTANT * t1))
    return e, b


def andrade_eta(b: float, e_j_mol: float, temperature_c: float) -> float:
    """式 16.15a：η = B·exp(Eη/(R·T))。"""
    return b * math.exp(e_j_mol / (GAS_CONSTANT * (temperature_c + 273.15)))


# ---------- 任務 P8-25：Joback 液體黏度與混合黏度 ----------


@lru_cache(maxsize=512)
def joback_viscosity_basis(smiles: str) -> dict[str, Any]:
    """一個小分子的 Joback 基團加總：Σ(ηA)、Σ(ηB)、Σ(tc)、MW、Joback 的 Tb／Tf。
    status＝ok；或 missing（原因寫明：結構不適用、基團表沒涵蓋的原子、或哪些基團的 ηA／ηB 在表 III 為「—」）。"""
    res = _jb.compute_joback(smiles)
    st = res["status"]
    if st == "invalid":
        return {"status": "missing", "reason": f"Joback 法無法處理這個結構：{res['message']}"}
    if st == "not-applicable":
        return {"status": "missing", "reason": f"Joback 法不適用：{res['reason']}"}
    if st == "missing":
        desc = "；".join(m["description"] for m in res["missing"][:3])
        return {"status": "missing", "reason": f"Joback 基團表（Table III）沒有涵蓋的原子：{desc}"}
    rows = {r.id: r for r in _jb.load_joback_groups()}
    lacking: list[str] = []
    sum_a = 0.0
    sum_b = 0.0
    sum_tc = 0.0
    counts: dict[str, int] = {}
    for g in res["groups"]:
        r = rows[g["id"]]
        counts[r.id] = counts.get(r.id, 0) + 1
        if r.eta_a is None or r.eta_b is None or r.tc is None:
            lacking.append(r.name)
            continue
        sum_a = sum_a + r.eta_a
        sum_b = sum_b + r.eta_b
        sum_tc = sum_tc + r.tc
    if lacking:
        names = "、".join(dict.fromkeys(lacking))
        return {"status": "missing", "reason": f"Joback 表 III 沒有這些基團的液體黏度值（ηA、ηB 為「—」）：{names}"}
    mol = Chem.MolFromSmiles(smiles)
    mw = float(Descriptors.MolWt(mol))
    groups = [{"id": i, "name": rows[i].name, "count": n} for i, n in sorted(counts.items())]
    return {"status": "ok", "sumA": sum_a, "sumB": sum_b, "sumTc": sum_tc, "mw": mw, "tbK": res["tbK"], "tfK": res["tfK"], "groups": groups}


def joback_eta_mpas(basis: Mapping[str, Any], t_k: float) -> float:
    """式 12：ηL = MW·exp{[Σ(ηA) − 597.82]/T + Σ(ηB) − 11.202}，單位 Pa·s → 換成 mPa·s。"""
    pa_s = basis["mw"] * math.exp((basis["sumA"] - JOBACK_ETA_C1) / t_k + basis["sumB"] - JOBACK_ETA_C2)
    return pa_s * 1000.0


def joback_critical_temperature(sum_tc: float, tb_k: float) -> float | None:
    """式 4：Tc = Tb·[0.584 + 0.965·Σ(tc) − (Σ(tc))²]⁻¹；括號內不是正數時回傳 None。"""
    denom = JOBACK_TC_A + JOBACK_TC_B * sum_tc - sum_tc * sum_tc
    if not denom > 0:
        return None
    return tb_k / denom


def _joback_range(basis: Mapping[str, Any], s: _sv.Solvent | None, t_k: float) -> dict[str, Any]:
    """適用範圍（論文書頁 238）：熔點（資料表或 Joback Tf）到 0.7 × Tc；Tb 取資料表沸點，沒有時用 Joback Tb。"""
    tb_row = None if s is None else s.pick("boiling_point")
    tf_row = None if s is None else s.pick("melting_point")
    tb_k = basis["tbK"] if tb_row is None else tb_row.value + 273.15
    tf_k = basis["tfK"] if tf_row is None else tf_row.value + 273.15
    tc_k = joback_critical_temperature(basis["sumTc"], tb_k)
    upper = None if tc_k is None else JOBACK_RANGE_TR * tc_k
    below = tf_k is not None and t_k < tf_k
    above = upper is not None and t_k > upper
    in_range: bool | None = None if (tf_k is None and upper is None) else not (below or above)
    out: dict[str, Any] = {"tbK": tb_k, "tfK": tf_k, "tcK": tc_k, "upperK": upper, "inRange": in_range}
    if in_range is False:
        out["note"] = "超出 Joback 黏度式的適用範圍（熔點至 0.7 Tc），為外插值"
    return out


def _with_joback_unc(q: dict[str, Any]) -> dict[str, Any]:
    from . import fill_p8_10 as fill

    if q.get("value") is None:
        return q
    return fill.with_unc(q, fill.unc("solvent", "viscosity", "joback", value=q["value"], relative=True))


def _molar_mass_of(smiles: str | None) -> float | None:
    if not smiles:
        return None
    mol = Chem.MolFromSmiles(smiles)
    return None if mol is None else float(Descriptors.MolWt(mol))


# ---------- 任務 P8-41：（甲基）丙烯酸酯單體的黏度（單體文獻表、校準式）----------

ACRYLATE_SMARTS = "[CH2]=[C;$([CH1]),$(C[CH3])]C(=O)O"
_ACRYLATE_PATTERN = Chem.MolFromSmarts(ACRYLATE_SMARTS)
_ESTER_PATTERN = Chem.MolFromSmarts("C(=O)O[#6]")
# 校準式：ln η（mPa·s，25 °C）＝ 截距 ＋ 環數 ＋ 芳香環數 ＋ 酯基數 ＋ 氫鍵給體數 × M ÷ 100 ＋ 可旋轉鍵數 ÷ 重原子數（各乘係數）
MONOMER_FIT_COEFFICIENTS = {"intercept": -2.2754, "rings": 1.0803, "aromaticRings": 0.9551, "esters": 1.5110, "hbdMass": 1.0878, "rotatableFraction": 3.2332}
MONOMER_FIT_FACTOR = 2.5  # 誤差是倍數：× ÷ 2.5
MONOMER_FIT_MODEL = (
    "（甲基）丙烯酸酯單體的黏度校準式：ln η ＝ −2.2754 ＋ 1.0803·環數 ＋ 0.9551·芳香環數 ＋ 1.5110·酯基數 ＋ 1.0878·（氫鍵給體數 × M ÷ 100）"
    "＋ 3.2332·（可旋轉鍵數 ÷ 重原子數）；25 °C，mPa·s。"
    "依據：單體文獻表 37 個型錄單體（used_in_fit ＝ yes），留一驗證平均差 1.55 倍、90 % 在 2.5 倍內、最大 4.0 倍（任務 P8-41 附件）"
)
MONOMER_TABLE_MODEL = "單體文獻表（src/data/monomer_literature.csv，公開型錄的黏度，25 °C，待使用者審）"
MONOMER_TEMPERATURE_C = 25.0
MONOMER_FIT_EVIDENCE = "校準式只適用 25 °C"


def is_acrylate(smiles: str | None) -> bool:
    """小分子含丙烯酸酯或甲基丙烯酸酯（SMARTS：[CH2]=[C;$([CH1]),$(C[CH3])]C(=O)O）。含連接點（*）的重複單元不算。"""
    if not smiles or "*" in smiles:
        return False
    mol = Chem.MolFromSmiles(smiles)
    return mol is not None and mol.HasSubstructMatch(_ACRYLATE_PATTERN)


def monomer_fit_descriptors(smiles: str) -> dict[str, float] | None:
    from rdkit.Chem import rdMolDescriptors as rd

    mol = Chem.MolFromSmiles(smiles)
    if mol is None or mol.GetNumHeavyAtoms() == 0:
        return None
    return {
        "rings": float(rd.CalcNumRings(mol)),
        "aromaticRings": float(rd.CalcNumAromaticRings(mol)),
        "esters": float(len(mol.GetSubstructMatches(_ESTER_PATTERN))),
        "hbd": float(rd.CalcNumHBD(mol)),
        "molarMass": float(Descriptors.MolWt(mol)),
        "rotatableBonds": float(rd.CalcNumRotatableBonds(mol)),
        "heavyAtoms": float(mol.GetNumHeavyAtoms()),
    }


def monomer_fit_eta(smiles: str) -> float | None:
    """校準式的黏度（mPa·s，25 °C）；結構無法解析回傳 None。"""
    d = monomer_fit_descriptors(smiles)
    if d is None:
        return None
    c = MONOMER_FIT_COEFFICIENTS
    ln_eta = (
        c["intercept"] + c["rings"] * d["rings"] + c["aromaticRings"] * d["aromaticRings"] + c["esters"] * d["esters"]
        + c["hbdMass"] * (d["hbd"] * d["molarMass"] / 100.0) + c["rotatableFraction"] * (d["rotatableBonds"] / d["heavyAtoms"])
    )  # fmt: skip
    return math.exp(ln_eta)


def _monomer_row(smiles: str | None) -> _sv.SolventValue | None:
    """單體文獻表的黏度，包成跟溶劑資料表一樣的列（沿用溫度換算的程式）。"""
    from . import monomer_literature as ml

    if not smiles:
        return None
    m = ml.lookup(smiles, "viscosity")
    if m is None:
        return None
    return _sv.SolventValue("viscosity", m.value, m.unit, m.temperature_c, "package", m.label, MONOMER_TABLE_MODEL, "", m.review_status, m.notes)


def _solvent_for(item: Mapping[str, Any]) -> _sv.Solvent | None:
    if isinstance(item.get("solventId"), str):
        s = _sv.get_solvent(item["solventId"])
        if s is None:
            raise ValueError(f"溶劑資料表沒有這個溶劑：{item['solventId']}")
        return s
    smiles = item.get("smiles")
    if isinstance(smiles, str) and js_trim(smiles) != "":
        if Chem.MolFromSmiles(smiles) is None:
            raise ValueError("RDKit 無法解析這個 SMILES")
        sid = _sv.solvent_id_for_smiles(smiles)
        return _sv.get_solvent(sid) if sid else None
    raise ValueError("每個溶劑需要 solventId 或 smiles")


def solvent_viscosity(item: Mapping[str, Any], temperature_c: float | None) -> dict[str, Any]:
    """單一溶劑的黏度與溫度依賴。item：{solventId | smiles, andrade?: {points?: [{temperatureC, viscosityMPas} ×2], B?, energyKjMol?}}。"""
    s = _solvent_for(item)
    label = s.name_en if s is not None else str(item.get("smiles") or "")
    row = None if s is None else s.pick("viscosity")
    out: dict[str, Any] = {
        "solventId": None if s is None else s.id, "name": label, "nameZh": None if s is None else s.name_zh, "smiles": None if s is None else s.smiles,
        "warnings": [],
    }  # fmt: skip
    if row is None:
        out["tableValue"] = _q(None, ETA_UNIT, "溶劑資料表", reason="溶劑資料表沒有這個溶劑的黏度（找不到可引用且標明溫度的值，維持 missing）" if s is not None else "這個結構不在溶劑資料表內")
    else:
        out["tableValue"] = _q(
            row.value, row.unit, f"{row.source}；{row.source_detail}", "literature", temperatureC=row.temperature_c, sourceOriginal=row.source_original, notes=row.notes
        )  # fmt: skip

    # ---- Andrade 參數（使用者輸入）----
    andrade = item.get("andrade")
    e_j: float | None = None
    b_val: float | None = None
    andrade_out: dict[str, Any] | None = None
    if andrade is not None:
        if not isinstance(andrade, Mapping):
            raise ValueError("andrade 必須是 JSON 物件")
        points = andrade.get("points")
        if points is not None:
            if not isinstance(points, list) or len(points) != 2 or not all(isinstance(p, Mapping) for p in points):
                raise ValueError("andrade.points 必須是兩個 {temperatureC, viscosityMPas} 的陣列")
            t1, t2 = _finite(points[0].get("temperatureC"), "temperatureC"), _finite(points[1].get("temperatureC"), "temperatureC")
            e1, e2 = _positive(points[0].get("viscosityMPas"), "viscosityMPas"), _positive(points[1].get("viscosityMPas"), "viscosityMPas")
            e_j, b_val = andrade_from_points(t1, e1, t2, e2)
            andrade_out = {"basis": "使用者輸入的兩個溫度的黏度", "points": [{"temperatureC": t1, "viscosityMPas": e1}, {"temperatureC": t2, "viscosityMPas": e2}]}
        elif andrade.get("B") is not None or andrade.get("energyKjMol") is not None:
            b_val = _positive(andrade.get("B"), "andrade.B")
            e_j = _finite(andrade.get("energyKjMol"), "andrade.energyKjMol") * 1000.0
            andrade_out = {"basis": "使用者輸入的 B 與 Eη"}
        else:
            raise ValueError("andrade 需要 points（兩個溫度的黏度）或 B 與 energyKjMol")
    if andrade_out is not None and e_j is not None and b_val is not None:
        e_kj = e_j / 1000.0
        in_range = E_LOW_KJ <= e_kj <= E_HIGH_KJ
        andrade_out["energyKjMol"] = _q(e_kj, "kJ/mol", ANDRADE_MODEL, "fitted" if andrade_out["basis"].startswith("使用者輸入的兩個") else "assumed")
        andrade_out["B"] = _q(b_val, ETA_UNIT, ANDRADE_MODEL, "fitted" if andrade_out["basis"].startswith("使用者輸入的兩個") else "assumed")
        andrade_out["inBookRange"] = in_range
        if not in_range:
            out["warnings"].append(
                f"Eη = {e_kj:.2f} kJ/mol 不在書頁 608 所述「多數溶劑 7–14 kJ/mol」的範圍內（僅為範圍提示，不是預設值）；請確認輸入的黏度與溫度"
            )
    out["andrade"] = andrade_out

    # ---- 指定溫度的黏度 ----
    unit_src = ANDRADE_MODEL
    smiles = s.smiles if s is not None else (item.get("smiles") if isinstance(item.get("smiles"), str) else None)
    out["molarMass"] = _molar_mass_of(smiles)
    mono = _monomer_row(smiles) if row is None else None  # 任務 P8-41：溶劑資料表沒有黏度時，查單體文獻表（排在使用者填的 Andrade 參數之後）
    if mono is not None:
        out["monomerValue"] = _q(mono.value, mono.unit, f"{mono.source}；{mono.source_detail}", "literature", temperatureC=mono.temperature_c)
    if temperature_c is None:
        if row is not None:
            out["atTemperature"] = _q(row.value, row.unit, "溶劑資料表（資料表的溫度）", "literature", temperatureC=row.temperature_c)
        elif mono is not None:
            out["atTemperature"] = _q(mono.value, mono.unit, f"{mono.source}；{mono.source_detail}（單體文獻表的溫度）", "literature", temperatureC=mono.temperature_c)
        else:
            out["atTemperature"] = _q(None, ETA_UNIT, unit_src, reason="沒有指定溫度，且溶劑資料表沒有黏度")
        return out
    # 任務 P8-42 E：順序是 使用者填的值 ＞ 內建表的同溫度值 ＞ 其他來源（使用者的 Andrade 參數算得出該溫度才用，否則往下找）
    if e_j is not None and b_val is not None:
        eta = andrade_eta(b_val, e_j, temperature_c)
        status = "predicted" if E_LOW_KJ <= e_j / 1000.0 <= E_HIGH_KJ else "assumed"
        out["atTemperature"] = _q(eta, ETA_UNIT, unit_src, status, temperatureC=temperature_c, methodId=_mc.method_id("solvent_viscosity", "andrade"), method="andrade")
        if status == "assumed":
            out["atTemperature"]["note"] = "Eη 超出書所述 7–14 kJ/mol，標為 assumed"
        return out
    if row is not None and row.temperature_c is not None and abs(row.temperature_c - temperature_c) <= TEMPERATURE_MATCH_TOL_C:
        out["atTemperature"] = _q(row.value, row.unit, f"{row.source}；{row.source_detail}", "literature", temperatureC=row.temperature_c, methodId=_mc.method_id("solvent_viscosity", "literature"), method="literature")
        return out
    anchor_origin = "solvents"
    if mono is not None:
        if mono.temperature_c is not None and abs(mono.temperature_c - temperature_c) <= TEMPERATURE_MATCH_TOL_C:
            out["atTemperature"] = _q(mono.value, mono.unit, f"{mono.source}；{mono.source_detail}", "literature", temperatureC=mono.temperature_c,
                                      methodId=_mc.method_id("solvent_viscosity", "monomer_table"), method="monomer_table")  # fmt: skip
            return out
        row, anchor_origin = mono, "monomer"  # 溫度不同：以單體文獻表的值為基準，走下面的換算
    if row is not None and row.temperature_c is None:
        out["atTemperature"] = _q(row.value, row.unit, f"{row.source}；{row.source_detail}", "literature", methodId=_mc.method_id("solvent_viscosity", "literature"), method="literature",
                                  note="資料表的黏度沒有標溫度，照原值使用，不換算")  # fmt: skip
        return out

    # ---- 任務 P8-41：（甲基）丙烯酸酯單體，表裡沒有黏度：校準式（取代 Joback）----
    t_k = temperature_c + 273.15
    if row is None and smiles and is_acrylate(smiles):
        eta25 = monomer_fit_eta(smiles)
        if eta25 is not None:
            note = "誤差是倍數：約 ÷ × 2.5（留一驗證 37 個型錄單體）"
            if abs(temperature_c - MONOMER_TEMPERATURE_C) <= TEMPERATURE_MATCH_TOL_C:
                out["atTemperature"] = _q(eta25, ETA_UNIT, MONOMER_FIT_MODEL, "predicted", temperatureC=temperature_c,
                                          methodId=_mc.method_id("solvent_viscosity", "monomer_fit"), method="monomer_fit", factor=MONOMER_FIT_FACTOR, note=note)  # fmt: skip
                return out
            fit_basis = joback_viscosity_basis(smiles)
            if fit_basis["status"] != "ok":
                out["atTemperature"] = _q(None, ETA_UNIT, MONOMER_FIT_MODEL, reason=f"校準式只適用 25 °C，換算到 {temperature_c:g} °C 需要 Joback 的溫度係數，但{fit_basis['reason']}", temperatureC=temperature_c)
                return out
            eta_t = eta25 * math.exp((fit_basis["sumA"] - JOBACK_ETA_C1) * (1.0 / t_k - 1.0 / (MONOMER_TEMPERATURE_C + 273.15)))
            out["atTemperature"] = _q(eta_t, ETA_UNIT, MONOMER_FIT_MODEL, "predicted", temperatureC=temperature_c, methodId=_mc.method_id("solvent_viscosity", "monomer_fit"),
                                      method="monomer_fit", factor=MONOMER_FIT_FACTOR, note=f"{note}；以 25 °C 的校準值為基準，溫度依賴取 Joback 式 12")  # fmt: skip
            return out

    # ---- 任務 P8-25：Joback 式 12（② 以文獻值為基準換算、③ 直接估算）----
    basis = joback_viscosity_basis(smiles) if smiles else {"status": "missing", "reason": "沒有結構（SMILES）"}
    if basis["status"] != "ok":
        if row is not None:
            why = f"溶劑資料表有 {row.temperature_c:g} °C 的文獻值，換算到 {temperature_c:g} °C 需要 Joback 的溫度係數，但{basis['reason']}"
        else:
            why = f"溶劑資料表沒有這個溶劑的黏度，Joback 式 12 也算不出：{basis['reason']}"
        out["atTemperature"] = _q(None, ETA_UNIT, JOBACK_ETA_MODEL, reason=why, temperatureC=temperature_c)
        return out
    rng = _joback_range(basis, s, t_k)
    out["joback"] = {"sumA": basis["sumA"], "sumB": basis["sumB"], "sumTc": basis["sumTc"], "mw": basis["mw"], "groups": basis["groups"], **rng}
    notes = [rng["note"]] if "note" in rng else []
    if row is not None:
        t_ref = row.temperature_c + 273.15
        eta = row.value * math.exp((basis["sumA"] - JOBACK_ETA_C1) * (1.0 / t_k - 1.0 / t_ref))
        notes.insert(0, f"以 {row.temperature_c:g} °C 文獻值（{row.value:g} mPa·s）為基準，溫度依賴取 Joback 式 12")
        out["atTemperature"] = _q(
            eta, ETA_UNIT, f"{row.source}；{row.source_detail}（基準值）；{JOBACK_ANCHOR_MODEL}", "換算值", temperatureC=temperature_c,
            methodId=_mc.method_id("solvent_viscosity", "joback_anchor"), method="joback_anchor", anchorTemperatureC=row.temperature_c, anchorValue=row.value,
            anchorOrigin=anchor_origin, note="；".join(notes),
        )  # fmt: skip
        return out
    eta = joback_eta_mpas(basis, t_k)
    q = _q(eta, ETA_UNIT, JOBACK_ETA_MODEL, "predicted", temperatureC=temperature_c, methodId=_mc.method_id("solvent_viscosity", "joback"), method="joback", note="；".join(notes))
    out["atTemperature"] = _with_joback_unc(q)
    return out


def mixture_viscosity(solvents: list[dict[str, Any]], items: list[Mapping[str, Any]], temperature_c: float | None) -> dict[str, Any]:
    """任務 P8-25：Grunberg & Nissan (1949) ln η混 = Σ xi·ln ηi + Σi<j xi·xj·Gij（Gij 一律 0，D73 補註）。
    xi 為各溶劑的莫耳分率（請求的 massG ÷ 分子量）；任一溶劑缺值或缺質量時混合黏度缺值並寫明哪個溶劑。
    ±：各溶劑 ± 的百分比依莫耳分率加權（文獻值與換算值成分算 0），不含交互作用參數的誤差。"""
    def missing(reason: str) -> dict[str, Any]:
        return {"viscosity": _q(None, ETA_UNIT, GRUNBERG_MODEL, reason=reason, temperatureC=temperature_c), "reason": reason, "fractions": []}

    if temperature_c is None:
        return missing("沒有指定溫度")
    masses: list[float | None] = []
    for it in items:
        m = it.get("massG")
        masses.append(None if m is None else _finite(m, "massG"))
    parts: list[dict[str, Any]] = []
    for sv, m in zip(solvents, masses):
        if m is None:
            return missing(f"溶劑「{sv['name']}」沒有質量，莫耳分率算不出")
        if m < 0:
            raise ValueError("massG 不可為負數")
        if m == 0:
            continue
        if sv.get("molarMass") is None:
            return missing(f"溶劑「{sv['name']}」算不出分子量，莫耳分率算不出")
        q = sv["atTemperature"]
        if q["value"] is None:
            return missing(f"溶劑「{sv['name']}」缺黏度：{q.get('reason', '算不出')}")
        parts.append({"name": sv["name"], "massG": m, "molarMass": sv["molarMass"], "eta": q["value"], "pct": (q.get("uncertainty") or {}).get("relativePercent", 0.0)})
    if not parts:
        return missing("所有溶劑的質量都是 0")
    total_mol = 0.0
    for p in parts:
        p["mol"] = p["massG"] / p["molarMass"]
        total_mol = total_mol + p["mol"]
    ln_eta = 0.0
    for p in parts:
        p["x"] = p["mol"] / total_mol
        ln_eta = ln_eta + p["x"] * math.log(p["eta"])
    for i in range(len(parts)):  # 交互作用項逐對相加；Gij = 0
        for j in range(i + 1, len(parts)):
            ln_eta = ln_eta + parts[i]["x"] * parts[j]["x"] * GRUNBERG_G
    eta = math.exp(ln_eta)
    pct = 0.0
    for p in parts:
        pct = pct + p["x"] * p["pct"]
    note = "交互作用參數未校正（Gij ＝ 0）" if len(parts) > 1 else "配方中只有一種溶劑有用量，等於該溶劑的值"
    q = _q(eta, ETA_UNIT, GRUNBERG_MODEL, "predicted", temperatureC=temperature_c, methodId=_mc.method_id("solvent_viscosity", "grunberg_nissan"), method="grunberg_nissan", note=note)
    if pct > 0:
        u = {"value": eta * pct / 100.0, "unit": "", "relativePercent": pct, "n": 0,
             "basis": f"各溶劑 ± 依莫耳分率加權（文獻值與換算值成分算 0）；平均相對誤差 {pct:.3g}%；未含交互作用參數的誤差", "source": "各溶劑的 ±"}  # fmt: skip
        q = {**q, "uncertainty": u, "note": f"{note}；預估誤差 ±{u['value']:.3g}（{u['basis']}）"}
    fractions = [{"name": p["name"], "moleFraction": p["x"], "massG": p["massG"], "molarMass": p["molarMass"], "viscosityMPas": p["eta"]} for p in parts]
    return {"viscosity": q, "fractions": fractions, "reason": None, "note": note}


# ---------- 8.5 聚合物溶液 ----------


def _neighbors_periodic(g: Any, i: int, partner: Mapping[int, int]) -> list[int]:
    out: list[int] = []
    for nb in g.neighbors[i]:
        if g.z[nb] == 0:
            p = partner.get(nb)
            if p is not None:
                out.append(p)
        else:
            out.append(nb)
    return out


def compute_theta(smiles: str, molar_mass: float | None = None) -> dict[str, Any]:
    """Θ 條件：ΣJ、Z、KΘ（式 9.42 反解）與 [η]Θ（式 9.34，需 M）。status：ok／missing／invalid。"""
    text = js_trim(smiles)
    if text == "":
        return {"status": "invalid", "smiles": smiles, "message": "沒有結構（SMILES 是空的）"}
    try:
        mol = mol_from_smiles(text)
    except Exception:  # noqa: BLE001
        mol = None
    if mol is None:
        return {"status": "invalid", "smiles": smiles, "message": "RDKit 無法解析這個 SMILES"}
    if mol.GetNumAtoms() == 0:
        return {"status": "invalid", "smiles": smiles, "message": "分子沒有任何原子"}
    g = read_graph(mol)
    dummies = [i for i, z in enumerate(g.z) if z == 0]
    absent = {"kTheta": _q(None, KTHETA_UNIT, THETA_MODEL), "etaTheta": _q(None, LVN_UNIT, THETA_MODEL)}
    base: dict[str, Any] = {"smiles": text, "model": THETA_MODEL, "confidence": "參考趨勢", "trend": TREND_NOTE}
    if len(dummies) != 2:
        return {**base, "status": "missing", "quantities": absent, "groups": [], "missing": [], "reasons": {"kTheta": "需要含兩個連接點（*）的重複單元：Z 是每結構單元的主鏈原子數"}}
    res = _tg.compute_tg_book(text, j_yg_rows())
    if res["status"] == "invalid":
        return {"status": "invalid", "smiles": smiles, "message": res.get("message", "無法解析")}
    if res["status"] != "ok":
        miss = list(res.get("missing", []))
        return {
            **base, "status": "missing", "quantities": absent, "groups": [], "missing": miss,
            "reasons": {"kTheta": f"Table 9.3 沒有涵蓋的基團（{len(miss)} 個原子）：" + "；".join(m["description"] for m in miss[:6])},
        }  # fmt: skip
    mass = _vm.unit_mass_of(g)
    main_chain = _tg.main_chain_atoms(g, dummies)
    if mass is None or main_chain is None:
        return {**base, "status": "missing", "quantities": absent, "groups": [], "missing": [], "reasons": {"kTheta": "分子量或主鏈無法判定（原子量表沒有的元素、兩個連接點之間沒有路徑）"}}
    z_count = len(main_chain)
    partner = {dummies[0]: next(x for x in g.neighbors[dummies[1]] if g.z[x] != 0), dummies[1]: next(x for x in g.neighbors[dummies[0]] if g.z[x] != 0)}
    rows = {r.id: r for r in load_j_groups()}
    groups: list[dict[str, Any]] = []
    total = 0.0
    tentative: list[str] = []
    notes: list[str] = []
    for h in res["groups"]:
        row = rows[h["rowId"]]
        used = row
        context = None
        if row.id == ESTER_ROW:
            carbonyl = next(a for a in h["atoms"] if g.z[a] == 6)
            c_nb = [x for x in _neighbors_periodic(g, carbonyl, partner) if g.z[x] == 6]
            if carbonyl not in main_chain and any(x in main_chain for x in c_nb):
                used = rows[ACRYLIC_ROW]
                context = "側鏈酯，羰基碳接在主鏈上（acrylic）"
        total = total + used.j
        if used.tentative:
            tentative.append(used.name)
        groups.append({
            "rowId": used.id, "name": used.name, "j": used.j, "tentative": used.tentative, "atoms": h["atoms"], "source": used.source,
            "context": context,
        })  # fmt: skip
    if tentative:
        notes.append(f"含書中以括號標示的 Ji（{THETA_NUMBER_NOTE}）：{'、'.join(dict.fromkeys(tentative))}")
    if any(gr["rowId"] == ACRYLIC_ROW for gr in groups) or any(gr["rowId"] == ESTER_ROW for gr in groups):
        notes.append("書沒有定義 –COO–（acrylic）；程式的判定規則見 viscosity_j_groups.csv 的 J18（解讀，待使用者審）")
    k_theta = ((total + 4.2 * z_count) / mass) ** 2
    q: dict[str, Any] = {"kTheta": _q(k_theta, KTHETA_UNIT, THETA_MODEL, "predicted" if not tentative else "predicted", **({"note": "書中以括號標示，可信度較低"} if tentative else {}))}
    if molar_mass is None:
        q["etaTheta"] = _q(None, LVN_UNIT, THETA_MODEL, reason="沒有分子量 M")
    else:
        eta = k_theta * math.sqrt(molar_mass)
        q["etaTheta"] = _q(eta, LVN_UNIT, THETA_MODEL, "predicted", valueDlPerG=eta / 100.0, molarMass=molar_mass,
                           **({"note": "書中以括號標示，可信度較低"} if tentative else {}))  # fmt: skip
    return {
        **base, "status": "ok", "quantities": q, "groups": groups, "missing": [], "sumJ": total, "z": z_count, "unitMass": mass,
        "notes": notes, "reasons": {} if molar_mass is not None else {"etaTheta": "沒有分子量 M"},
    }  # fmt: skip


def mark_houwink(request: Mapping[str, Any] | None, molar_mass: float | None) -> dict[str, Any]:
    """式 9.32、9.33：[η] = K·M^a。K 與 a 一律由使用者輸入，附來源（必填）、溫度、溶劑；缺任一 → missing。**不內建任何 K、a**。"""
    out: dict[str, Any] = {"model": MH_MODEL, "warnings": []}
    why = None
    if not isinstance(request, Mapping):
        why = "沒有輸入 K 與 a；本引擎不內建任何 Mark–Houwink 的 K、a（書 9.3 節沒有給 K、a 表），請由使用者輸入並附來源、溫度、溶劑"
    elif request.get("K") is None or request.get("a") is None:
        why = "K 與 a 兩者都要由使用者輸入（本引擎不內建）"
    elif not isinstance(request.get("source"), str) or js_trim(request["source"]) == "":
        why = "K 與 a 需附來源（文獻、書名或論文、表號與頁碼）"
    elif molar_mass is None:
        why = "沒有分子量 M（Mv）"
    if why is not None:
        out["quantity"] = _q(None, LVN_UNIT, MH_MODEL, reason=why)
        out["status"] = "missing"
        return out
    assert isinstance(request, Mapping) and molar_mass is not None
    k = _positive(request["K"], "K")
    a = _positive(request["a"], "a")
    eta = k * molar_mass**a
    extra: dict[str, Any] = {
        "K": k, "a": a, "molarMass": molar_mass, "kaSource": request["source"], "temperatureC": request.get("temperatureC"), "solvent": request.get("solvent"),
        "valueDlPerG": eta / 100.0,
    }  # fmt: skip
    if request.get("temperatureC") is None:
        out["warnings"].append("沒有附溫度：K、a 依溫度與溶劑而定")
    if not isinstance(request.get("solvent"), str) or js_trim(str(request.get("solvent"))) == "":
        out["warnings"].append("沒有附溶劑：K、a 依溶劑而定")
    if a < A_THETA or a > A_ROD:
        out["warnings"].append(
            f"a = {a:g} 不在書所述的範圍（Θ 條件 a = ½，式 9.34；剛棒 a = 2，式 9.36）；{A_GOOD_SOLVENT_NOTE}；請確認輸入"
        )
    out["quantity"] = _q(eta, LVN_UNIT, MH_MODEL, "predicted", **extra)
    out["status"] = "ok"
    out["molarMassNote"] = "式 9.33 的 M 是黏度平均分子量 Mv（介於 Mn 與 Mw 之間）；這裡以輸入的分子量代入"
    return out


def stockmayer_fixman(k_theta: float | None, b: object, molar_mass: float | None) -> dict[str, Any]:
    """式 9.38：[η] = KΘ·M^½ + B·M。使用者給 B 時才算（KΘ 取 Table 9.3 的算值）。"""
    out: dict[str, Any] = {"model": SF_MODEL}
    why = None
    if b is None:
        why = "沒有輸入 B（使用者輸入的溶劑—聚合物交互作用參數）"
    elif k_theta is None:
        why = "KΘ 算不出（Table 9.3 缺基團）"
    elif molar_mass is None:
        why = "沒有分子量 M"
    if why is not None:
        out["quantity"] = _q(None, LVN_UNIT, SF_MODEL, reason=why)
        out["status"] = "missing"
        return out
    assert k_theta is not None and molar_mass is not None
    bv = _finite(b, "B")
    eta = k_theta * math.sqrt(molar_mass) + bv * molar_mass
    out["quantity"] = _q(eta, LVN_UNIT, SF_MODEL, "predicted", B=bv, molarMass=molar_mass)
    out["status"] = "ok"
    return out


def concentrated(request: Mapping[str, Any] | None, molar_mass: float | None) -> dict[str, Any]:
    """式 16.21：η = K·c^a·M^b（書的算例 a = 5.4、b = 3.4；a 在文獻中 4.0–5.6、b 接近 3.4）。K 由使用者輸入；沒有 K 只輸出指數關係，不給黏度值。"""
    relation = "η = K·c^a·M^b；書的算例 a = 5.4、b = 3.4（取自 PVC–環己酮的實驗圖，書頁 607–608，不是通用公式）；a 在文獻中 4.0–5.6，b 接近熔體的 3.4（書頁 607）"
    out: dict[str, Any] = {"model": CONC_MODEL, "relation": relation, "warnings": []}
    why = None
    if not isinstance(request, Mapping) or request.get("K") is None:
        why = "沒有輸入 K（依體系而定的經驗常數，書沒有給通用值）；只輸出指數關係，不給黏度值"
    elif request.get("concentration") is None:
        why = "沒有濃度 c（單位由 K 決定，書未規定）"
    elif molar_mass is None and request.get("molarMass") is None:
        why = "沒有分子量 M"
    if why is not None:
        out["quantity"] = _q(None, "依 K 的單位", CONC_MODEL, reason=why)
        out["status"] = "missing"
        return out
    assert isinstance(request, Mapping)
    k = _positive(request["K"], "K")
    c = _positive(request["concentration"], "concentration")
    m = _positive(request["molarMass"], "molarMass") if request.get("molarMass") is not None else float(molar_mass)  # type: ignore[arg-type]
    a = _positive(request["a"], "a") if request.get("a") is not None else 5.4
    b = _positive(request["b"], "b") if request.get("b") is not None else 3.4
    defaults = [n for n, v in (("a", request.get("a")), ("b", request.get("b"))) if v is None]
    if defaults:
        out["warnings"].append(f"{'、'.join(defaults)} 取書的算例值（5.4、3.4，PVC–環己酮），不是通用值")
    eta = k * c**a * m**b
    out["quantity"] = _q(
        eta, "依 K 的單位（書未規定 c 與 η 的單位）", CONC_MODEL, "assumed" if defaults else "predicted", K=k, concentration=c, molarMass=m, a=a, b=b,
        kSource=request.get("source"),
    )  # fmt: skip
    out["status"] = "ok"
    return out


# ---------- 任務 P8-36：溶液黏度（依結構、分子量與固含量，25 °C）----------

SOLUTION_MODEL = (
    "溶液黏度：η ＝ ηs × {1 ＋ x·(1 ＋ 0.3·x ÷ 4)⁴ × (1 − φ)^(−2.5)}；x ＝ Σ c·[η]，φ ＝ Σ c ÷ ρ；"
    "聚合物 [η] ＝ max{KΘ·M^½，13 × 10^(13·(a − 0.5)³) × (M ÷ Mcr)^a}，a ＝ 0.7，Mcr ＝ (13 ÷ KΘ)²"
    "（van Krevelen & te Nijenhuis 4th ed. (2009)，式 9.42、9.45、9.49、9.52，式 16.21、16.32）；非聚合物固體 [η] ＝ 2.5 ÷ ρ（Einstein）"
)
SOLUTION_FACTOR = 2.5  # 誤差是倍數：約 η÷2.5 到 η×2.5（公開型錄 65 點的檢驗，見 solution_viscosity_literature.csv）
LIQUID_MIX_FACTOR = 1.1  # 任務 P8-41：Grunberg–Nissan（Gij ＝ 0）對 18 個實測點的最大差 10 %
FACTOR_MONOMER_TABLE = 1.3  # 單體文獻表的黏度（型錄值）
FACTOR_BY_METHOD = {"literature": 1.0, "andrade": 1.0, "joback_anchor": 1.0, "monomer_table": FACTOR_MONOMER_TABLE, "joback": 1.2, "monomer_fit": MONOMER_FIT_FACTOR}
SOLUTION_HUGGINS = 0.3  # 良溶劑的 Huggins 常數
SOLUTION_A = 0.7  # Mark–Houwink 指數 a：固定值（2026-12-22 修訂：不用 Δδ，書式 9.43 的 δ 尺度與程式的 HSP 平方和不同，不能代入）
SOLUTION_PHI_HIGH = 0.6
EINSTEIN = 2.5
CARBONATE_SMARTS = "[OX2]C(=O)[OX2]"
HIGH_PHI_WARNING = "固含量很高，為外插值"
INSOLUBLE_WARNING = "此溶劑可能溶不了這個樹脂，數值僅供參考"
CARBONATE_WARNING = "含碳酸酯的樹脂可能明顯高估"


def intrinsic_viscosity(k_theta: float, molar_mass: float, a: float = SOLUTION_A) -> dict[str, float]:
    """聚合物本質黏度 [η]（cm³/g）：式 9.45（Mcr ＝ (13 ÷ KΘ)²）、式 9.49 與 9.52；取 KΘ·M^½ 與 13 × 10^(13·(a − 0.5)³) × (M ÷ Mcr)^a 的較大者；a 固定 0.7。"""
    m_cr = (13.0 / k_theta) ** 2
    theta = k_theta * math.sqrt(molar_mass)
    good = 13.0 * 10.0 ** (13.0 * (a - 0.5) ** 3) * (molar_mass / m_cr) ** a
    return {"a": a, "mcr": m_cr, "theta": theta, "good": good, "value": max(theta, good)}


def solution_eta(eta_s: float, parts: list[tuple[float, float, float]]) -> dict[str, float]:
    """溶液黏度：parts ＝ [(c g/cm³, [η] cm³/g, ρ g/cm³)]；x ＝ Σ c·[η]，φ ＝ Σ c ÷ ρ，
    η ＝ ηs × {1 ＋ x·(1 ＋ 0.3·x ÷ 4)⁴ × (1 − φ)^(−2.5)}。"""
    x = 0.0
    phi = 0.0
    for c, inh, rho in parts:
        x = x + c * inh
        phi = phi + c / rho
    if not phi < 1.0:
        raise ValueError("固體的體積分率 φ 不小於 1，算不出")
    eta = eta_s * (1.0 + x * (1.0 + SOLUTION_HUGGINS * x / 4.0) ** 4 * (1.0 - phi) ** -2.5)
    return {"x": x, "phi": phi, "eta": eta}


def has_carbonate(smiles: str) -> bool:
    """重複單元含碳酸酯 –O–CO–O–（含跨越連接點的：兩端接起來再比對）。"""
    mol = mol_from_smiles(smiles)
    if mol is None:
        return False
    patt = Chem.MolFromSmarts(CARBONATE_SMARTS)
    if mol.HasSubstructMatch(patt):
        return True
    dummies = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]
    if len(dummies) != 2:
        return False
    ends = [next((n.GetIdx() for n in mol.GetAtomWithIdx(d).GetNeighbors()), None) for d in dummies]
    if ends[0] is None or ends[1] is None or ends[0] == ends[1] or mol.GetBondBetweenAtoms(ends[0], ends[1]) is not None:
        return False
    rw = Chem.RWMol(mol)
    rw.AddBond(ends[0], ends[1], Chem.BondType.SINGLE)
    for d in sorted(dummies, reverse=True):
        rw.RemoveAtom(d)
    ring = rw.GetMol()
    ring.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(ring)
    return ring.HasSubstructMatch(patt)


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _solid_label(s: Mapping[str, Any], i: int) -> str:
    for key in ("label", "name"):
        n = s.get(key)
        if isinstance(n, str) and n.strip() != "":
            return n.strip()
    return f"第 {i + 1} 個固體成分"


def _polymer_spec(s: Mapping[str, Any]) -> dict[str, Any]:
    spec: dict[str, Any] = {"smiles": s["smiles"]}
    units = s.get("units")
    if isinstance(units, list) and len(units) > 1:
        spec["units"] = units
        if isinstance(s.get("fractionBasis"), str):
            spec["fractionBasis"] = s["fractionBasis"]
        if isinstance(s.get("name"), str) and s["name"].strip() != "":
            spec["name"] = s["name"]
        if _num(s.get("packingK")) is not None:
            spec["packingK"] = s["packingK"]
    return spec


def _missing_solution(reason: str, **extra: Any) -> dict[str, Any]:
    return {"status": "missing", "reason": reason, "viscosity": _q(None, ETA_UNIT, SOLUTION_MODEL, reason=reason), **extra}


def liquid_mixture(members: list[dict[str, Any]], has_remaining: bool) -> dict[str, Any]:
    """任務 P8-41：液體混合物的黏度與誤差倍數。members：[{name, zone, mass, molarMass, eta, factor, ...}]。
    η液 ＝ exp(Σ xi·ln ηi)（Grunberg–Nissan，莫耳分率，Gij ＝ 0）；
    ln F ＝ √[ Σ(xi·ln fi)² ＋ (ln 1.1)² ＋（有「其餘固體」時）(ln 2.5)² ]。"""
    total = 0.0
    for m in members:
        m["mol"] = m["mass"] / m["molarMass"]
        total = total + m["mol"]
    ln_eta = 0.0
    sq = 0.0
    for m in members:
        m["x"] = m["mol"] / total
        ln_eta = ln_eta + m["x"] * math.log(m["eta"])
        sq = sq + (m["x"] * math.log(m["factor"])) ** 2
    for i in range(len(members)):  # 交互作用項逐對相加；Gij ＝ 0
        for j in range(i + 1, len(members)):
            ln_eta = ln_eta + members[i]["x"] * members[j]["x"] * GRUNBERG_G
    sq = sq + math.log(LIQUID_MIX_FACTOR) ** 2
    if has_remaining:
        sq = sq + math.log(SOLUTION_FACTOR) ** 2
    return {"eta": math.exp(ln_eta), "factor": math.exp(math.sqrt(sq))}


def _method_factor(q: Mapping[str, Any]) -> float:
    """單一液體成分黏度的誤差倍數 fi：使用者填的值、溶劑資料表文獻值與換算值 1.0；單體文獻表 1.3；Joback 1.2；單體校準式 2.5。"""
    method = q.get("method")
    if method == "joback_anchor" and q.get("anchorOrigin") == "monomer":
        return FACTOR_MONOMER_TABLE
    if method in FACTOR_BY_METHOD:
        return FACTOR_BY_METHOD[method]
    if method is None and q.get("status") == "literature":
        return 1.0
    raise ValueError(f"黏度的方法「{method}」沒有對應的誤差倍數")


def _liquid_member(name: str, zone: str, mass: float, out: Mapping[str, Any], acrylate: bool) -> dict[str, Any] | str:
    """液體混合物的一個成分；缺分子量或缺黏度時回傳原因（字串）。"""
    q = out["atTemperature"]
    if out.get("molarMass") is None:
        return f"液體成分「{name}」算不出分子量，莫耳分率算不出"
    if q.get("value") is None:
        return f"液體成分「{name}」缺黏度：{q.get('reason', '算不出')}"
    return {
        "name": name, "zone": zone, "mass": mass, "molarMass": float(out["molarMass"]), "eta": float(q["value"]), "factor": _method_factor(q),
        "method": q.get("method"), "status": q.get("status"), "source": q.get("source"), "acrylate": acrylate,
    }  # fmt: skip


def _qualifies_as_liquid(s: Mapping[str, Any], smiles: str) -> bool:
    """Solid 區的小分子算液體成分：含（甲基）丙烯酸酯、單體文獻表有黏度、或使用者填了 Andrade 參數。"""
    from . import monomer_literature as ml

    return is_acrylate(smiles) or ml.lookup(smiles, "viscosity") is not None or isinstance(s.get("andrade"), Mapping)


def solution_viscosity(solids: object, solvents: list[Mapping[str, Any]], solvent_out: list[dict[str, Any]], mixture: Mapping[str, Any] | None = None,
                       temperature_c: float | None = None) -> dict[str, Any]:
    """任務 P8-36、P8-41：含固體成分的溶液在 25 °C 的黏度（只用結構、分子量、固含量與溶劑）。兩步：
    ① 液體混合物（Liquid 區全部有結構的成分，加上 Solid 區中含（甲基）丙烯酸酯、單體文獻表有黏度、使用者填了 Andrade 參數的小分子）→ η液（Grunberg–Nissan）；
    ② 其餘固體（聚合物、其他小分子固體、沒有結構的填料）照 P8-36 的式子，ηs 改用 η液；沒有其餘固體時溶液黏度 ＝ η液。
    solids：[{name, smiles?, units?, fractionBasis?, packingK?, molarMass?, massG, density, userDensity?, andrade?, markHouwink?: {K, a}}]；
    solvents：請求的 Liquid 成分（smiles、massG、density、userDensity?）；solvent_out：`solvent_viscosity` 的結果（與 solvents 同順序）。
    缺值：成分缺用量或密度、聚合物沒有分子量、液體成分缺黏度；Liquid 區只有溶劑、Solid 區沒有成分時不輸出（status ＝ none）。"""
    from . import hsp as _hsp
    from . import method_resolve as _mr

    if not isinstance(solids, list) or not all(isinstance(x, Mapping) for x in solids):
        raise ValueError("solids 必須是物件陣列")
    if len(solids) > 40:
        raise ValueError("solids 太多（上限 40）")
    t_c = 25.0 if temperature_c is None else temperature_c
    problems: list[str] = []
    # ---- 成分的質量與密度（溶液體積 ＝ Σ 質量 ÷ 密度，與 solutionConcentration 同一算法）----
    volume = 0.0
    solid_rows: list[dict[str, Any]] = []
    for i, s in enumerate(solids):
        label = _solid_label(s, i)
        m = _num(s.get("massG"))
        rho = _num(s.get("density"))
        if m is None or m < 0:
            problems.append(f"「{label}」缺用量")
            continue
        if m == 0:
            continue
        if rho is None or rho <= 0:
            problems.append(f"「{label}」缺密度")
            continue
        volume = volume + m / rho
        solid_rows.append({"item": s, "label": label, "mass": m, "rho": rho})
    liquid_rows: list[dict[str, Any]] = []
    for i, sv in enumerate(solvents):
        label = str(sv.get("name") or (solvent_out[i]["name"] if i < len(solvent_out) else f"第 {i + 1} 個溶劑"))
        m = _num(sv.get("massG"))
        rho = _num(sv.get("density"))
        if m is None or m < 0:
            problems.append(f"溶劑「{label}」缺用量")
            continue
        if m == 0:
            continue
        if rho is None or rho <= 0:
            problems.append(f"溶劑「{label}」缺密度")
            continue
        volume = volume + m / rho
        liquid_rows.append({"index": i, "label": label, "mass": m})
    # ---- 聚合物沒有分子量 ----
    for r in solid_rows:
        s = r["item"]
        smiles = s.get("smiles") if isinstance(s.get("smiles"), str) else ""
        r["polymer"] = "*" in smiles
        if r["polymer"] and (_num(s.get("molarMass")) is None or s["molarMass"] <= 0):
            problems.append(f"請在「{r['label']}」填分子量")
    if problems:
        return _missing_solution("；".join(problems))
    # ---- ① 液體混合物：Liquid 區的成分＋Solid 區的液態單體 ----
    members: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    for lr in liquid_rows:
        smiles = solvent_out[lr["index"]].get("smiles") or solvents[lr["index"]].get("smiles")
        got = _liquid_member(lr["label"], "liquid", lr["mass"], solvent_out[lr["index"]], is_acrylate(smiles if isinstance(smiles, str) else None))
        if isinstance(got, str):
            return _missing_solution(got)
        members.append(got)
    for r in solid_rows:
        s = r["item"]
        smiles = s.get("smiles") if isinstance(s.get("smiles"), str) else ""
        if smiles.strip() != "" and not r["polymer"] and _qualifies_as_liquid(s, smiles):
            out = solvent_viscosity({"smiles": smiles, **({"andrade": s["andrade"]} if isinstance(s.get("andrade"), Mapping) else {})}, t_c)
            got = _liquid_member(r["label"], "solid", r["mass"], out, is_acrylate(smiles))
            if isinstance(got, str):
                return _missing_solution(got)
            members.append(got)
        else:
            remaining.append(r)
    extra = [m for m in members if m["zone"] == "solid" or m["acrylate"]]
    if not remaining and not extra:
        return {"status": "none", "reason": "Liquid 區只有溶劑、Solid 區沒有成分：沒有溶液黏度（只有純溶劑黏度）", "viscosity": _q(None, ETA_UNIT, SOLUTION_MODEL, reason="不適用")}
    if not members:
        return _missing_solution("沒有有用量的液體成分")
    mix = liquid_mixture(members, bool(remaining))
    eta_liq = mix["eta"]
    liquid_parts = [
        {"name": m["name"], "zone": m["zone"], "moleFraction": m["x"], "viscosityMPas": m["eta"], "method": m["method"], "status": m["status"], "source": m["source"], "factor": m["factor"]}
        for m in members
    ]  # fmt: skip
    eta_s_src = "單一液體成分" if len(members) == 1 else "液體混合物（Grunberg–Nissan）"
    # ---- ② 其餘固體：聚合物的 Δδ（與溶解性同一組 HSP）、KΘ、[η] ----
    mix_items = [
        {"smiles": sv.get("smiles"), "amount": float(sv["massG"]), **({"name": sv["name"]} if isinstance(sv.get("name"), str) else {}),
         **({"userDensity": sv["userDensity"]} if _num(sv.get("userDensity")) is not None else {}),
         **({"userDensitySource": sv["userDensitySource"]} if isinstance(sv.get("userDensitySource"), str) else {})}
        for sv in solvents if float(sv["massG"]) > 0
    ]  # fmt: skip
    parts: list[tuple[float, float, float]] = []
    comps: list[dict[str, Any]] = []
    warnings: list[str] = []
    for r in remaining:
        s = r["item"]
        c = r["mass"] / volume
        row: dict[str, Any] = {"name": r["label"], "concentration": c, "density": r["rho"], "massG": r["mass"]}
        if not r["polymer"]:
            inh = EINSTEIN / r["rho"]
            row.update({"kind": "solid", "intrinsic": inh, "basis": "Einstein 稀懸浮式 [η] ＝ 2.5 ÷ ρ"})
        else:
            smiles = s["smiles"]
            mm = float(s["molarMass"])
            row.update({"kind": "polymer", "molarMass": mm})
            mh = s.get("markHouwink")
            try:
                theta0 = compute_theta(smiles, mm)
                if theta0["status"] == "invalid":
                    raise ValueError(theta0["message"])
                theta = _fill_theta(theta0, _polymer_spec(s), mm)
                k_theta = theta["quantities"]["kTheta"]["value"]
            except Exception as e:  # noqa: BLE001
                return _missing_solution(f"「{r['label']}」的聚合物黏度常數（KΘ）算不出：{e}")
            row["kTheta"] = k_theta
            row["kThetaMethod"] = theta.get("method", "book")
            if isinstance(mh, Mapping) and _num(mh.get("K")) is not None and _num(mh.get("a")) is not None and mh["K"] > 0 and mh["a"] > 0:
                inh = float(mh["K"]) * mm ** float(mh["a"])
                row.update({"intrinsic": inh, "basis": "使用者輸入的 Mark–Houwink K、a（式 9.32）", "markHouwink": {"K": float(mh["K"]), "a": float(mh["a"])}})
            else:
                iv = intrinsic_viscosity(k_theta, mm)
                row.update({"intrinsic": iv["value"], "a": iv["a"], "mcr": iv["mcr"], "thetaTerm": iv["theta"], "goodTerm": iv["good"], "basis": "式 9.45、9.49、9.52（a ＝ 0.7）"})
            # 溶解性只用來加提醒，不改 a
            try:
                poly_hsp = _mr.resolve_hsp(smiles, {**_polymer_spec(s)}, None, _num(s.get("userDensity")))
                poly_res = {**poly_hsp, "smiles": smiles, "reasons": poly_hsp.get("reasons", {})}
                sol = _hsp.compute_solubility(smiles, mix_items, "mass", _hsp.DEFAULT_TEMPERATURE_K, None, _num(s.get("userDensity")), polymer_result=poly_res, default_r0=True)
                judge = sol["judgement"]["overall"]
                red_value = sol["red"]["value"]
            except Exception as e:  # noqa: BLE001
                judge = f"算不出：{e}"
                sol = None
                red_value = None
            row["solubility"] = judge
            units = s.get("units")
            smiles_list = [u["smiles"] for u in units if isinstance(u, Mapping) and isinstance(u.get("smiles"), str)] if isinstance(units, list) and len(units) > 1 else [smiles]
            # 任務 P8-37：三個條件都成立才提醒（用 RED 數值判斷，不比對文字）：RED ≥ 1；R0 是該聚合物自己的值（不是類別或全表中位數）；
            # 沒有命中 P8-33 的含羧酸聚合物／醯胺類溶劑註記
            if sol is not None and red_value is not None and red_value >= 1.0 and not sol.get("r0Default"):
                solvent_ids = [c.get("solventId") for c in sol["solvent"].get("components", [])]
                if not _hsp.carboxyl_note_applies(smiles_list, solvent_ids):
                    warnings.append(INSOLUBLE_WARNING)
            if any(has_carbonate(x) for x in smiles_list):
                warnings.append(CARBONATE_WARNING)
        parts.append((c, row["intrinsic"], r["rho"]))
        comps.append(row)
    x_val: float | None = None
    phi_val: float | None = None
    eta = eta_liq
    if parts:
        try:
            res = solution_eta(float(eta_liq), parts)
        except ValueError as e:
            return _missing_solution(str(e))
        x_val, phi_val, eta = res["x"], res["phi"], res["eta"]
        if phi_val > SOLUTION_PHI_HIGH:
            warnings.append(HIGH_PHI_WARNING)
    factor = mix["factor"]
    low, high = eta / factor, eta * factor
    t_q = solvent_out[liquid_rows[0]["index"]]["atTemperature"].get("temperatureC") if liquid_rows else t_c
    q = _q(eta, ETA_UNIT, SOLUTION_MODEL, "predicted", temperatureC=t_q, methodId=_mc.method_id("solution_viscosity", "estimate"), method="estimate",
           low=low, high=high, factor=factor)  # fmt: skip
    return {
        "status": "ok", "viscosity": q, "x": x_val, "phi": phi_val, "etaS": float(eta_liq), "etaSBasis": eta_s_src, "etaLiquid": float(eta_liq), "liquidParts": liquid_parts,
        "hasRemainingSolids": bool(parts), "components": comps, "warnings": list(dict.fromkeys(warnings)), "volumeCm3": volume, "reason": None,
    }  # fmt: skip


# ---------- 端點邏輯 ----------


def _fill_theta(theta: dict[str, Any], pol: Mapping[str, Any], molar_mass: float | None) -> dict[str, Any]:
    """任務 P8-10：書算得出的 KΘ 不變，加預估誤差（書 Table 9.4）；書缺基團或共聚物（units 兩種以上）時用 fill_p8_10.resolve_ktheta。"""
    from . import fill_p8_10 as fill

    units = pol.get("units")
    copolymer = isinstance(units, list) and len(units) > 1
    if theta["status"] == "ok" and not copolymer:
        u = fill.unc("book", "ktheta", "book")
        q = dict(theta["quantities"])
        q["kTheta"] = fill.with_unc(dict(q["kTheta"]), u)
        if q["etaTheta"].get("value") is not None and u is not None and molar_mass is not None:
            q["etaTheta"] = fill.with_unc(dict(q["etaTheta"]), {**u, "value": u["value"] * math.sqrt(molar_mass), "unit": LVN_UNIT, "basis": f"{u['basis']}；由 KΘ 的誤差乘 M^½"})
        return {**theta, "quantities": q}
    spec: dict[str, Any] = {"smiles": pol["smiles"]}
    if copolymer:
        spec["units"] = units
        if isinstance(pol.get("fractionBasis"), str):
            spec["fractionBasis"] = pol["fractionBasis"]
    q = fill.resolve_ktheta(spec, molar_mass)
    reasons = {} if molar_mass is not None else {"etaTheta": "沒有分子量 M"}
    return {**theta, "status": "ok", "quantities": q, "reasons": reasons, "method": q["kTheta"]["method"],
            "notes": list(theta.get("notes", [])) + ([q["kTheta"]["note"]] if q["kTheta"].get("note") else []),
            "bookMissing": theta.get("missing", []) if theta["status"] != "ok" else []}


def compute_viscosity(request: Mapping[str, Any]) -> dict[str, Any]:
    """POST /viscosity 的計算。請求見 handler 說明。"""
    t = request.get("temperatureC")
    temperature_c = None if t is None else _finite(t, "temperatureC")
    out: dict[str, Any] = {"status": "ok", "trend": TREND_NOTE, "confidence": "參考趨勢"}
    solvents = request.get("solvents")
    if solvents is not None:
        if not isinstance(solvents, list) or len(solvents) > 20 or not all(isinstance(x, Mapping) for x in solvents):
            raise ValueError("solvents 必須是物件陣列（上限 20 項）")
        out["solvents"] = [solvent_viscosity(x, temperature_c) for x in solvents]
        for s_out, item in zip(out["solvents"], solvents):  # 任務 P8-41：含（甲基）丙烯酸酯的不算「溶劑」
            smi = s_out.get("smiles") or (item.get("smiles") if isinstance(item.get("smiles"), str) else None)
            s_out["acrylate"] = is_acrylate(smi)
        pure = [(s_out, item) for s_out, item in zip(out["solvents"], solvents) if not s_out["acrylate"]]
        if len(pure) > 1:  # 純溶劑黏度只算 Liquid 區中不含（甲基）丙烯酸酯的成分
            out["mixture"] = mixture_viscosity([a for a, _ in pure], [b for _, b in pure], temperature_c)
    pol = request.get("polymer")
    if pol is not None:
        if not isinstance(pol, Mapping) or not isinstance(pol.get("smiles"), str):
            raise ValueError("polymer 需要字串欄位 smiles（重複單元，含 *）")
        mm = pol.get("molarMass")
        molar_mass = None if mm is None else _positive(mm, "molarMass")
        theta = compute_theta(pol["smiles"], molar_mass)
        if theta["status"] == "invalid":
            raise ValueError(theta["message"])
        theta = _fill_theta(theta, pol, molar_mass)
        k_theta = theta["quantities"]["kTheta"]["value"]
        pout: dict[str, Any] = {"theta": theta}
        pout["markHouwink"] = mark_houwink(pol.get("markHouwink"), molar_mass)
        b_term = pol.get("B")
        pout["stockmayerFixman"] = stockmayer_fixman(k_theta, b_term, molar_mass)
        pout["concentrated"] = concentrated(pol.get("concentrated"), molar_mass)
        out["polymer"] = pout
    if solvents is None and pol is None:
        raise ValueError("請求需要 solvents 或 polymer")
    solids = request.get("solids")
    if solids is not None and solvents:  # 任務 P8-36：沒有溶劑時不輸出溶液黏度
        out["solution"] = solution_viscosity(solids, solvents, out["solvents"], out.get("mixture"), temperature_c)
    return out
