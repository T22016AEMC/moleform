"""交聯第 2 層（固化預測）：Tg∞、固化後 Tg、完全固化最低溫度、指定溫度下最大轉化率、Tg∞ 高於 Td 警示。任務 P7-3（PLAN 7.4、7.5、7.7；D62：直接寫在 Python，沒有 TypeScript 版）。

方法來源（全部取自本機文獻，不憑記憶）：
- 交聯對 Tg（7.4）：van Krevelen & te Nijenhuis, Properties of Polymers 4th ed. (2009), 6.2.4.4 節（書頁 148–149，PDF 第 175–176 頁，已對原文）。
  式 (6.13)：Tg,crl = Tg,0 + K_crl / M_crl；任務 P8-18 起式中的 Tg,0 取「網路基準」＝各成分無限分子量 Tg∞ 的 Fox 混合（不套用 −K/Mn；
  Fox & Loshaek, J. Polym. Sci. 15 (1955) 371 式 (13-1)，期刊頁 376：Tg ≅ Tg(∞) − K/M + Kx·ρ，完全硬化時 M → ∞）；固化前 Tg 仍用分子量修正後的成分 Tg。本節給兩個 K_crl：3.9×10⁴（Nielsen 1969，經驗式）與 5.2×10⁴（書以 Bicerano 2002 的苯乙烯–二乙烯苯資料畫 Fig. 6.5 擬合）。
  書印的單位是「K mol g⁻¹」，但式 (6.13) 的量綱（ΔTg 為 K、M_crl 為 g/mol）要求 K_crl 的單位是 K·g/mol；本模組只取書印的數字、M_crl 以 g/mol 代入，不改數字。
  式 (6.14)（DiBenedetto 未發表式，由 Nielsen 引用）：Tg,crl = Tg,0 + 1.2·Tg,0·x_crl/(1 − x_crl)，x_crl ＝ 交聯數／主鏈原子數（4 官能交聯點計為 3 官能的兩倍）。
- 固化後 Tg（7.5）：Pascault & Williams, J. Polym. Sci. B 28 (1990) 85–95（本機 PDF，已看原圖），式 (4)（期刊頁 89）：
  (Tg − Tg0)/(Tg∞ − Tg0) = λ·x / (1 − (1 − λ)·x)，x 為官能基轉化率，λ 為 0 到 1 的可調參數；式 (11)（期刊頁 91）：若 ΔCp·Tg 近似為常數，λ = ΔCp∞/ΔCp0 = Tg0/Tg∞（S02：標示為近似）。
  原式由 DiBenedetto（J. Polym. Sci. B 25 (1987) 1949）的對應態理論經 Nielsen 引用而來，本機也有該論文，但式 (4) 的形式取自 Pascault & Williams。
- 完全固化最低溫度：T ≥ Tg∞ 才可能 100% 轉化（由式 (4) 與玻璃化推論，不是文獻原句）；指定硬化溫度 T 的最大轉化率：解 Tg(x) = T（玻璃化限制），
  令 r = (T − Tg0)/(Tg∞ − Tg0)，x_max = r / (λ + (1 − λ)·r)；T ≥ Tg∞ 時為 1，T ≤ Tg0 時為 0。
- Td 警示（7.7，S04）：Tg∞（上限）高於配方 Solid 區成分中最低的 Td,1/2 時警示（成分 Td：`fill_p8_10.resolve_temperature`，書式 21.4 ＞ 新方法；任務 P8-10）。

輸入沿用 I05 之後的做法（交聯頁走引擎）：呼叫端傳第 0 層結果、Solid 區成分與質量百分比；第 1 層不支援的體系回報同一個原因，不硬算。
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .copolymer import analyze_polymer_units
from .crosslink import load_all_reaction_rules
from .radical_onset import RULE_MONOMER as RADICAL_RULES
from .cure_shrinkage import SHRINKAGE_NOTE, TEMP_NOTE, compute_shrinkage, compute_temperature_ranges
from .layer1 import compute_layer1, prepare_layer1
from .tg import compute_tg
from .tg_mixing import CATALYST_CATEGORY, UNIFIED_NOTE, compute_formulation_tg, fox_mix

# ---------- 常數（出處見檔頭） ----------

K_CRL_NIELSEN = 3.9e4  # K·g/mol 的數字部分，書頁 149（Nielsen 1969）
K_CRL_BOOK_FIT = 5.2e4  # 書頁 149，Fig. 6.5（苯乙烯–二乙烯苯，Bicerano 2002 資料）
K_CRL_SOURCES = {
    "low": "K_crl = 3.9×10⁴（Nielsen 1969 的經驗值，引自 van Krevelen & te Nijenhuis 2009 書頁 149，式 6.13）",
    "high": "K_crl = 5.2×10⁴（van Krevelen & te Nijenhuis 2009 書頁 149、Fig. 6.5：以 Bicerano 2002 的苯乙烯–二乙烯苯資料擬合，式 6.13）",
}
DEFAULT_CONVERSIONS = (0.5, 0.8, 0.9, 1.0)
FULL_CONVERSION = 1.0

TG_INF_MODEL = "交聯對 Tg：Tg,crl = Tg,0 + K_crl / M_crl（van Krevelen 式 6.13，書頁 149）；Tg,0 取網路基準（各成分無限分子量 Tg 的 Fox 混合，不套用 −K/Mn；Fox & Loshaek 1955 式 13-1，期刊頁 376）"
EQ614_MODEL = "交聯對 Tg：Tg,crl = Tg,0 + 1.2·Tg,0·x_crl/(1 − x_crl)（DiBenedetto 式，van Krevelen 式 6.14，書頁 149）"
POST_CURE_MODEL = "固化後 Tg：(Tg − Tg0)/(完全固化 Tg − Tg0) = λx/(1 − (1 − λ)x)（Pascault & Williams 1990 式 4）；λ ≈ Tg0/完全固化 Tg（同文式 11，S02，近似）"
TD_MODEL_NOTE = (
    "起點 Td,1/2：1000·ΣYd,1/2,i ÷ M（van Krevelen 式 21.4，書頁 767）；再依一級反應、固定升溫速率換算成 10 K/min 的 TdX"
    "（升溫到剩下 X % 重量時的溫度；活化能 E ＝ T₀ − 423 kJ/mol，最小 60，式 21.3，書頁 766）"
)

NOTE_TG_INF = "參考趨勢；K_crl 依體系而異；環氧體系高交聯度時 ΔTg 趨近定值（書頁 149：環氧以二胺或酸酐硬化的資料，ΔTg 約 80 K）。以下範圍是兩個書中 K 值各算一次，不是誤差範圍，也不選其中一個。"
NOTE_K_UNIT = "書印 K_crl 單位為「K mol g⁻¹」，但式 (6.13) 的量綱要求 K·g/mol；這裡只取書印的數字，M_crl 以 g/mol 代入。"
NOTE_MCRL = (
    "M_crl 取本專案的 Mc（限量官能基 100% 反應時，Miller–Macosko 式 51 的質量基準 Mc = 1 ÷ 每克固體的有效網目鏈莫耳數；固體含不參與反應與過量的成分）。"
    "書的 x_crl 是「交聯數／主鏈原子數」，4 官能交聯點計為 3 官能的兩倍（書頁 148），書沒有給與 M_crl 的換算式；"
    "本專案的有效網目鏈對每個 m 官能交聯點計 (m−2)/2 條，兩種計數的比例關係未驗證，因此不換算、直接代入。"
)
NOTE_LAMBDA = "λ = Tg0/完全固化 Tg 為近似（Pascault & Williams 式 11 假設 ΔCp·Tg 為常數；原文建議 λ 當作可調參數，本程式不接受實驗值、不調整）。"
NOTE_FULL_CURE = "完全固化最低溫度：T ≥ 完全固化 Tg 才可能 100% 轉化（由玻璃化限制推論，非文獻原句）。"
NOTE_MAX_CONVERSION = "最大轉化率：硬化溫度 T 下 Tg(x) 到達 T 時轉化率不再上升（玻璃化限制），解式 (4) 的 Tg(x) = T；未考慮動力學、時間與後硬化。"
DEFAULT_TD_LEVEL = 95


def warning_text(level: int = DEFAULT_TD_LEVEL) -> str:
    return f"估算完全固化 Tg 高於成分 Td{level}（失重 {100 - level} %），完全固化前可能分解"


WARNING_TEXT = warning_text()


def note_td(level: int = DEFAULT_TD_LEVEL) -> str:
    return (
        f"以分析設定選的「分解溫度定義」Td{level}（升溫到剩下 {level} % 重量時的溫度，氮氣、10 °C/min；起點是書的半分解溫度 Td,1/2，依一級反應換算）"
        "與配方 Solid 區中最低的成分 TdX 比較：固化未完成時材料仍由未反應成分構成，最弱成分的分解溫度才是限制。"
        "Catalyst/Initiator 與標記揮發／分解的成分不比較；小分子成分的 Td 方法針對聚合物重複單元，不計算並列出。"
    )


NOTE_TD = note_td()
EQ614_MISSING_REASON = (
    "無法取得 x_crl：式 (6.14) 的 x_crl = 交聯數／主鏈原子數。第 1 層有交聯點資料，但引擎沒有「網路的主鏈原子數」"
    "（書也沒有說明環氧、酚環等熱固網路中哪些原子算主鏈），這裡不估。"
)


# ---------- 公式 ----------


def tg_crosslinked(tg0_k: float, k_crl: float, m_crl: float) -> float:
    """式 (6.13)：Tg,crl = Tg,0 + K_crl / M_crl（K_crl 數字取書印值、M_crl 為 g/mol）。"""
    if not (m_crl > 0):
        raise ValueError("M_crl 必須大於 0")
    return tg0_k + k_crl / m_crl


def lambda_approx(tg0_k: float, tg_inf_k: float) -> float:
    """Pascault & Williams 式 (11)：λ ≈ Tg0 / Tg∞（近似，S02）。"""
    if not (tg_inf_k > 0):
        raise ValueError("完全固化 Tg 必須大於 0")
    return tg0_k / tg_inf_k


def tg_at_conversion(tg0_k: float, tg_inf_k: float, x: float) -> float:
    """Pascault & Williams 式 (4)：Tg = Tg0 + (Tg∞ − Tg0)·λx / (1 − (1 − λ)x)，λ = Tg0/Tg∞（式 11）。x 為 0 到 1。"""
    if not (0 <= x <= 1):
        raise ValueError("轉化率必須在 0 到 1 之間")
    lam = lambda_approx(tg0_k, tg_inf_k)
    return tg0_k + (tg_inf_k - tg0_k) * (lam * x) / (1 - (1 - lam) * x)


def max_conversion_at(tg0_k: float, tg_inf_k: float, t_k: float) -> float:
    """玻璃化限制：解 Tg(x) = T。r = (T − Tg0)/(Tg∞ − Tg0)，x = r / (λ + (1 − λ)r)；T ≥ Tg∞ 為 1，T ≤ Tg0 為 0。"""
    if t_k >= tg_inf_k:
        return 1.0
    if t_k <= tg0_k:
        return 0.0
    lam = lambda_approx(tg0_k, tg_inf_k)
    r = (t_k - tg0_k) / (tg_inf_k - tg0_k)
    return r / (lam + (1 - lam) * r)


# ---------- 各項 ----------


def _missing(reason: str, **extra: Any) -> dict[str, Any]:
    return {"status": "missing", "reason": reason, **extra}


COPOLYMER_TG_MODEL = (
    "各單元均聚物的無限分子量 Tg（基團貢獻，`tg.compute_tg`）以 Fox 混合，質量分率 wᵢ ∝ xᵢ·Mᵢ（xᵢ 為單元莫耳分率、Mᵢ 為單元質量，"
    "與共聚比例掃描 `/copolymer-scan`〔任務 P6A〕同一做法；組合用法，非書中公式，待使用者審）；單元比例與質量取自 `analyze_polymer_units`（任務 M04）；"
    "不含分子量修正（沒有共聚物的 K）"
)


def _is_copolymer(c: Mapping[str, Any]) -> bool:
    polymer = c.get("polymer")
    units = polymer.get("units") if isinstance(polymer, Mapping) else None
    return isinstance(units, list) and len(units) > 1


def copolymer_component_tg(c: Mapping[str, Any]) -> dict[str, Any]:
    """共聚物成分（polymer.units 有兩種以上單元）的 Tg（K）。比例缺漏／不合規則、單元缺基團都回報 missing 與原因，不猜。"""
    spec = {k: c["polymer"][k] for k in ("units", "fractionBasis") if c["polymer"].get(k) is not None}
    try:
        info = analyze_polymer_units(c["canonicalSmiles"], spec)
    except Exception as e:  # noqa: BLE001 — RDKit 呼叫錯誤等，回報原因
        return {"status": "missing", "reason": f"共聚物單元無法解析：{e}"}
    if not info["ok"]:
        return {"status": "missing", "reason": f"共聚物組成比例有問題：{info['problem']['message']}"}
    items: list[dict[str, float]] = []
    bad: list[str] = []
    for i, u in enumerate(info["units"]):
        tg = compute_tg(u["smiles"])
        if tg["status"] != "ok":
            bad.append(f"單元 {i + 1} 缺基團，算不出 Tg" if tg["status"] == "missing" else f"單元 {i + 1}：{tg.get('message', 'Tg 無法計算')}")
            continue
        items.append({"w": u["molFraction"] * u["mUnit"], "tgK": tg["tgK"]})
    if len(bad) > 0:
        return {"status": "missing", "reason": f"共聚物 Tg 缺值：{'；'.join(bad)}"}
    from . import property_methods as pm

    return {"status": "ok", "tgK": fox_mix(items), "uncertainty": pm.uncertainty("book", "tg", "book")}


def _new_copolymer_tg(c: Mapping[str, Any], reason: str) -> dict[str, Any] | None:
    from . import property_methods as pm

    try:
        pred = pm.predict_spec({"smiles": c["canonicalSmiles"], **{k: c["polymer"][k] for k in ("units", "fractionBasis") if c["polymer"].get(k) is not None}})
    except Exception:  # noqa: BLE001
        return None
    q = pm.new_quantity(pred, "tg")
    q["note"] = "；".join(x for x in (reason, q["note"]) if x)
    return q


def _mix_with_copolymers(solid: Sequence[Mapping[str, Any]], mix: Mapping[str, Any], cop_ids: set[str]) -> dict[str, Any]:
    """把既有混合 Tg 結果中「共聚物成分缺 Tg」的成分換成 `copolymer_component_tg` 的結果，再依既有規則（Fox、質量分率正規化）重新混合。"""
    by_id = {c["id"]: c for c in solid}
    comps: list[dict[str, Any]] = []
    notes: list[str] = []
    for comp in mix["components"]:
        if comp["id"] in cop_ids and comp["status"] == "missing":
            r = copolymer_component_tg(by_id[comp["id"]])
            if r["status"] == "ok":
                comp = {**comp, "status": "ok", "tgK": r["tgK"], "missingReason": None, "flags": [*comp["flags"], "共聚物（各單元無限分子量 Tg 的 Fox 混合）"],
                        **({"tgUncertainty": r["uncertainty"]} if r.get("uncertainty") else {})}
                notes.append(f"共聚物成分 {comp['name']} 的 Tg：{COPOLYMER_TG_MODEL}")
            else:
                # 任務 P8-8（D74 補註，目標不能缺值）：單元缺基團時改用新方法（各單元加權）補，標參考趨勢
                nq = _new_copolymer_tg(by_id[comp["id"]], r["reason"])
                if nq is not None:
                    comp = {**comp, "status": "ok", "tgK": nq["value"], "missingReason": None, "tgSource": "newMethod",
                            "flags": [*comp["flags"], "參考趨勢", "新方法補（書的基團加成算不出）"], **({"tgUncertainty": nq["uncertainty"]} if nq.get("uncertainty") else {})}
                    notes.append(f"共聚物成分 {comp['name']} 的 Tg：{nq['source']}；{nq['note']}")
                else:
                    comp = {**comp, "missingReason": r["reason"]}
        comps.append(comp)
    messages = [m for m in mix["messages"] if not m.startswith(("缺成分 Tg：", "部分混合值", "所有參與混合的成分都缺 Tg"))]
    missing = [c for c in comps if c["status"] == "missing"]
    for m in missing:
        messages.append(f"缺成分 Tg：{m['name']}（{m['missingReason']}）")
    messages.extend(notes)
    usable = [c for c in comps if c["status"] == "ok" and c["solidFraction"] is not None and c["solidFraction"] > 0]
    out = {**mix, "components": comps, "messages": messages, "missing": [m["name"] for m in missing], "partial": None}
    if len(missing) > 0:
        return {**out, "status": "incomplete"}
    if len(usable) == 0:
        return {**out, "status": "unavailable", "messages": [*messages, "沒有聚合物或寡聚物成分可混合（小分子不計 Tg，D56）"]}
    tg_k = fox_mix([{"w": c["solidFraction"], "tgK": c["tgK"]} for c in usable])
    return {**out, "status": "complete", "tgK": tg_k, "tgC": tg_k - 273.15}


def compute_tg0(solid: Sequence[Mapping[str, Any]], wt_pct: Mapping[str, float | None], mn_by_id: Mapping[str, float | None]) -> dict[str, Any]:
    """Tg,0（未交聯 Tg 估計）：沿用既有的混合 Tg（Fox，`compute_formulation_tg`），不新增模型。完整才給值；缺成分 Tg 時 missing 並列出原因。

    任務 P8-29（使用者 2026-12-17 決定）：共聚物成分讀成分 Tg（`component_tg._copolymer_by_units`：各單元分別算 Tg 再以 Fox 式合併；
    沒選相對 Tg 法時照簡易）。原本的 `copolymer_component_tg`／`_mix_with_copolymers`（各單元無限分子量 Tg 的 Fox）程式保留，這裡不再用。
    其餘成分（均聚物、小分子、排除的成分）的處理與既有混合 Tg 完全相同。"""
    # 任務 P8-5：成分帶 tgChoice（使用者逐成分選的 Tg 算法）時，選「相對 Tg 法」的成分用 component_tg 的相對 Tg 法；
    # 選「簡易」或沒有 tgChoice 的成分照既有做法（書的基團加成；共聚物照下方的共聚物處理）。請求都沒有 tgChoice 時與既有結果完全相同。
    # 任務 P8-8（D74 補註）：沒選相對 Tg 法的均聚物一律照「簡易」（component_tg._simple：書的固定寫法 ＞ 書 Tg∞ ＞ 新方法）；
    # 共聚物維持下方各單元 Tg∞ 的 Fox 混合，單元缺基團時才用新方法補。
    chosen = any(c.get("tgChoice") in ("simple", "relative") for c in solid)
    from .component_tg import SOURCE_LABELS, _simple, resolve_component_tg, resolve_small_component  # 延後匯入：component_tg 也匯入 tg_mixing

    def resolver(c: Mapping[str, Any], r: dict[str, Any]) -> dict[str, Any]:
        if c.get("tgChoice") == "relative":
            return resolve_component_tg(c, r)
        if _is_copolymer(c):
            # 任務 P8-29（使用者 2026-12-17 決定）：共聚物讀成分 Tg（各單元分別算 Tg 再以 Fox 式合併），沒選算法時照「簡易」
            return resolve_component_tg({**c, "tgChoice": "simple"}, r)
        return _simple(c, r)

    # 任務 P8-17（D77 補註）：多官能反應性單體／樹脂走寡聚物路徑（文獻 Tg 計入混合 Tg，D56）
    mix = compute_formulation_tg(solid, wt_pct, mn_by_id, polymer_resolver=resolver, small_resolver=resolve_small_component)
    # 任務 P8-29：共聚物的成分 Tg 已由上面的 resolver 以各單元 Fox 合併算出（缺值就是缺值），不再用 `_mix_with_copolymers` 另補（程式保留）
    base: dict[str, Any] = {"model": mix["model"], "messages": mix["messages"]}
    if chosen:
        by_id = {c["id"]: c for c in solid}
        base["componentSources"] = [
            {
                "id": m["id"],
                "name": m["name"],
                "label": SOURCE_LABELS.get(m.get("tgSource", "book"), "書的基團加成")
                if by_id.get(m["id"], {}).get("tgChoice") == "relative"
                else (m.get("tgSourceLabel") or "書的基團加成（簡易）"),
                "status": m["status"],
            }
            for m in mix["components"]
            if m.get("kind") == "polymer"
        ]
    if mix["status"] == "complete":
        from .tg_mixing import fox_uncertainty

        return {"status": "predicted", "tgK": mix["tgK"], "tgC": mix["tgC"], **base, **fox_uncertainty(mix["components"], mix["tgK"]), "networkBase": network_base(mix["components"])}
    if mix["status"] == "incomplete":
        reason = f"配方有成分缺 Tg：{'、'.join(mix['missing'])}（詳見訊息），未交聯 Tg 不完整"
    elif mix["status"] == "unavailable":
        reason = "沒有可混合的聚合物或寡聚物成分（小分子不計 Tg，D56）"
    else:
        reason = "配方換算失敗，沒有未交聯 Tg"
    return _missing(reason, **base)


NETWORK_BASE_MODEL = (
    "完全固化 Tg 的網路基準：各成分的無限分子量 Tg（不套用 −K/Mn）以 Fox 混合。依據 Fox & Loshaek 1955（J. Polym. Sci. 15, 371）式 (13-1)（期刊頁 376）："
    "Tg ≅ 無限分子量 Tg − K/M + Kx·ρ（無限分子量 Tg 是對應的未交聯、無限鏈長聚合物的 Tg）；完全硬化時鏈端已反應掉（M → ∞），−K/M 項消失，只剩交聯項。"
    "寡聚物（多官能反應性單體／樹脂）依結構屬於某個寡聚物系列時（oligomer_series.csv，例如 DGEBA 系列的無限分子量為苯氧樹脂），用該系列的無限分子量 Tg（任務 P8-19）"
)
NETWORK_BASE_OLIGOMER_NOTE = (
    "寡聚物路徑的成分不屬於任何已收錄的寡聚物系列（oligomer_series.csv）：只有未硬化樹脂本身的文獻 Tg，這是有限分子量的值，沒有無限分子量 Tg；"
    "硬化後它連進網路，不另計入網路基準（網路基準只混有無限分子量 Tg 的成分）"
)


def network_base(components: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """任務 P8-18（D77 補註）：完全固化 Tg 的網路基準。固化前 Tg 用的成分 Tg 若做過 Fox–Flory 修正（Tg∞ − K/Mn），把 K/Mn 加回去得 Tg∞；
    沒做分子量修正的成分（書 Tg∞、相對 Tg 法、表內值、共聚物、新方法）照用；寡聚物路徑（文獻 Tg）不計入。
    任務 P8-19：寡聚物依結構屬於 oligomer_series.csv 的某個系列時（component_kind.series_tg_inf，結果在成分的 tgInfMw），
    改用該系列的無限分子量 Tg 計入；固化前 Tg 不變（仍是文獻的未硬化 Tg）。"""
    from .component_tg import FLAG_NO_MN
    from .tg_mixing import fox_uncertainty

    used: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    skipped: list[str] = []
    for c in components:
        if c.get("status") != "ok" or not (c.get("solidFraction") or 0) > 0:
            continue
        if c.get("kind") == "oligomer":
            series = c.get("tgInfMw")
            if not series:
                skipped.append(str(c["name"]))
                continue
            used.append({**c, "tgK": series["tgK"]})
            rows.append({"id": c["id"], "name": c["name"], "tg0K": c["tgK"], "tgInfK": series["tgK"], "kUsed": None, "mn": None, "addedBackK": 0.0,
                         "series": {k: series[k] for k in ("seriesId", "seriesName", "n", "source")}})
            continue
        k, mn = c.get("kUsed"), c.get("mn")
        corrected = (c.get("tgSource", "book") in ("book", "publicTg", "epoxySeries") or c.get("kAddBack") is True) and k is not None and mn is not None and mn > 0 and FLAG_NO_MN not in (c.get("flags") or [])
        tg_inf = c["tgK"] + k / mn if corrected else c["tgK"]
        used.append({**c, "tgK": tg_inf})
        rows.append({"id": c["id"], "name": c["name"], "tg0K": c["tgK"], "tgInfK": tg_inf, "kUsed": k if corrected else None, "mn": mn if corrected else None,
                     "addedBackK": k / mn if corrected else 0.0})
    if not used:
        return _missing("沒有可當網路基準的成分（寡聚物路徑的文獻 Tg 沒有無限分子量 Tg）", model=NETWORK_BASE_MODEL, skipped=skipped)
    tg_k = fox_mix([{"w": c["solidFraction"], "tgK": c["tgK"]} for c in used])
    return {"status": "predicted", "tgK": tg_k, "tgC": tg_k - 273.15, "model": NETWORK_BASE_MODEL, "components": rows, "skipped": skipped,
            **({"skippedNote": NETWORK_BASE_OLIGOMER_NOTE} if skipped else {}), **fox_uncertainty(used, tg_k)}


SEGMENT_MODEL = (
    "完全固化 Tg 的網路基準：把環氧與硬化劑接成反應後的重複單元，用公開資料的相似結構法算 Tg（任務 P8-53）；"
    "配方另有不參與反應的聚合物時，再以質量分率用 Fox 式合併"
)
SEGMENT_UNC_K = 15.0  # 10 個公開環氧網路的平均差
SEGMENT_UNC_BASIS = "依 10 個公開環氧網路檢驗"


def segment_base(prep: Mapping[str, Any], solid: Sequence[Mapping[str, Any]], wt_pct: Mapping[str, float | None], mn_by_id: Mapping[str, float | None]) -> dict[str, Any] | None:
    """任務 P8-53：環氧＋胺／酚／羧酸，而且參與反應的成分都不含連接點時的網路基準。不適用時回 None（照原本的網路基準）。"""
    from . import cured_segment as cs

    if prep["ruleId"] not in cs.RULES:
        return None
    by_id = {c["id"]: c for c in solid}
    reacting = prep["setup"]["components"]
    if any("*" in by_id[c["id"]]["canonicalSmiles"] for c in reacting):
        return None
    group = {"epoxy+phenol": "hydroxyl.phenolic", "epoxy+carboxylic": cs.ACID}.get(prep["ruleId"], prep["ruleId"].removeprefix("epoxy+"))
    if prep.get("ruleIds"):  # 任務 P10-1：一級＋二級脂肪胺合併
        group = cs.MIXED_AMINE
    side = {"A": [], "B": []}
    for c in reacting:
        side[c["side"]].append({"name": c["name"], "smiles": by_id[c["id"]]["canonicalSmiles"], "groupId": group, "equivalents": c["mass"] / c["molarMass"] * c["groupsPerMolecule"]})
    seg = cs.network_segment(side["A"], side["B"])
    if seg["status"] != "predicted":
        return _missing(seg["reason"], model=SEGMENT_MODEL)
    total = sum(p["weight"] for p in seg["pairs"])
    out = {
        "status": "predicted", "model": SEGMENT_MODEL, "components": [], "skipped": [],
        "segments": [{"epoxy": p["epoxy"], "hardener": p["hardener"], "tgK": p["tgK"], "tgC": p["tgK"] - 273.15, "share": p["weight"] / total} for p in seg["pairs"]],
    }
    tg_k = seg["tgK"]
    ids = {c["id"] for c in reacting}
    others = [c for c in solid if c["id"] not in ids and "*" in c["canonicalSmiles"]]
    if others:
        o = compute_tg0(others, wt_pct, mn_by_id)
        nb = o.get("networkBase") if o["status"] == "predicted" else o
        if nb is None or nb["status"] != "predicted":
            return _missing(f"不參與反應的聚合物缺 Tg：{(nb or o).get('reason', '')}", model=SEGMENT_MODEL)
        w_net, w_oth = sum(wt_pct[i] for i in ids), sum(wt_pct[c["id"]] for c in others)
        tg_k = fox_mix([{"w": w_net / (w_net + w_oth), "tgK": tg_k}, {"w": w_oth / (w_net + w_oth), "tgK": nb["tgK"]}])
        out["components"] = nb["components"]
    return {**out, "tgK": tg_k, "tgC": tg_k - 273.15,
            "uncertainty": {"value": SEGMENT_UNC_K, "unit": "K", "basis": SEGMENT_UNC_BASIS, "source": "見計算方法"}}


def compute_m_crl(setup: Mapping[str, Any]) -> dict[str, Any]:
    """M_crl：限量官能基轉化率 = 1 時第 1 層的 Mc（g/mol）。未凝膠、官能基為 0 時 missing 並說明。"""
    r = compute_layer1(setup, FULL_CONVERSION)
    if r is None:
        return _missing("官能基總量或固體總質量不是正數，沒有第 1 層結果")
    if not r["gelled"] or r["mcGPerMol"] is None:
        return _missing("限量官能基 100% 反應時仍未凝膠（沒有有效網目鏈），不適用交聯對 Tg 的式 (6.13)")
    return {"status": "predicted", "value": r["mcGPerMol"], "unit": "g/mol", "layer1": {"gelConversion": r["gelConversion"], "ratioText": r["ratioText"]}}


def compute_tg_inf(tg0: Mapping[str, Any], m_crl: Mapping[str, Any], base: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Tg∞ 範圍：式 (6.13) 兩個書中 K 值各算一次（下限 K = 3.9×10⁴、上限 K = 5.2×10⁴），不選單一值。"""
    if base is None and tg0["status"] != "predicted":
        return _missing(f"Tg,0 缺值：{tg0['reason']}")
    if m_crl["status"] != "predicted":
        return _missing(f"M_crl 缺值：{m_crl['reason']}")
    # 任務 P8-18：式 (6.13) 的基準改用網路基準（成分 Tg∞，不套用 −K/Mn）；呼叫端沒給網路基準時（舊的直接呼叫）退回 Tg,0
    nb = base or tg0.get("networkBase") or {"status": "predicted", "tgK": tg0["tgK"], **{k: tg0[k] for k in ("uncertainty", "uncertaintyReason") if tg0.get(k)}}
    if nb["status"] != "predicted":
        return _missing(f"網路基準缺值：{nb['reason']}")
    low = tg_crosslinked(nb["tgK"], K_CRL_NIELSEN, m_crl["value"])
    high = tg_crosslinked(nb["tgK"], K_CRL_BOOK_FIT, m_crl["value"])
    return {
        "status": "predicted",
        "low": {"tgK": low, "tgC": low - 273.15, "kCrl": K_CRL_NIELSEN, "source": K_CRL_SOURCES["low"]},
        "high": {"tgK": high, "tgC": high - 273.15, "kCrl": K_CRL_BOOK_FIT, "source": K_CRL_SOURCES["high"]},
        "baseK": nb["tgK"],
        "baseC": nb["tgK"] - 273.15,
        "deltaLowK": low - nb["tgK"],
        "deltaHighK": high - nb["tgK"],
        **({"uncertainty": nb["uncertainty"]} if nb.get("uncertainty") else {"uncertaintyReason": nb.get("uncertaintyReason")} if nb.get("uncertaintyReason") else {}),
    }


def compute_post_cure(tg0: Mapping[str, Any], tg_inf: Mapping[str, Any], conversions: Sequence[float], cure_temp_c: float | None) -> dict[str, Any]:
    """固化後 Tg 表（指定轉化率）、完全固化最低溫度、指定硬化溫度下的最大轉化率；Tg∞ 取式 (6.13) 的下限與上限各算一次（範圍）。"""
    if tg_inf["status"] != "predicted":
        return _missing(f"完全固化 Tg 缺值：{tg_inf['reason']}")
    if tg0["status"] != "predicted":
        return _missing(f"固化前 Tg 缺值：{tg0['reason']}")
    t0 = tg0["tgK"]
    ends = {"low": tg_inf["low"]["tgK"], "high": tg_inf["high"]["tgK"]}
    table = []
    for x in conversions:
        row: dict[str, Any] = {"conversion": x}
        for key, tgi in ends.items():
            tg = tg_at_conversion(t0, tgi, x)
            row[key] = {"tgK": tg, "tgC": tg - 273.15}
        table.append(row)
    out: dict[str, Any] = {
        "status": "predicted",
        "lambda": {key: lambda_approx(t0, tgi) for key, tgi in ends.items()},
        "table": table,
        # 任務 P8-16：結果頁說明裡的固化曲線（轉化率 0–100%，每 5% 一點；同一個式子，只是點比較密，範圍帶＝Tg∞ 的下限至上限）
        "curve": [
            {"conversion": i / 20, **{key: {"tgK": tg_at_conversion(t0, tgi, i / 20), "tgC": tg_at_conversion(t0, tgi, i / 20) - 273.15} for key, tgi in ends.items()}}
            for i in range(21)
        ],
        "minFullCureTemp": {key: {"tgK": tgi, "tgC": tgi - 273.15} for key, tgi in ends.items()},
        "maxConversion": None,
    }
    if cure_temp_c is not None:
        t_k = cure_temp_c + 273.15
        out["maxConversion"] = {"cureTempC": cure_temp_c, "cureTempK": t_k, **{key: max_conversion_at(t0, tgi, t_k) for key, tgi in ends.items()}}
    return out


NEAR_TEXT = "接近分解溫度"


CURED_EPOXY_MIN_WT_PCT = 20.0  # 任務 P8-44 C3：環氧占固體的最低質量百分比
EPOXIDE_GROUP_ID = "ether.epoxide"
CURED_TD_NAME = "固化後（環氧網路）"
CURED_TD_NAME_NO_GEL = "固化後（環氧）"  # 任務 P8-49 第四節 2：凝膠判定為「理論上不會凝膠」時不叫「網路」（數值不變）


def epoxy_connection_mol_kg(result: Mapping[str, Any], epoxy_ids: Sequence[str], values: Mapping[str, float], total: float) -> float | None:
    """任務 P8-47 第二節：X ＝ 環氧基莫耳數 × 1000 ÷ 固體質量（mol/kg）。只加總參與反應的環氧成分：wt% ÷ 每分子質量 × 環氧官能度
    （`_functionality_of(…, 1)`，聚合物含聚合度）；分母是全部成分 wt% 加總。任一個環氧成分缺分子量或聚合度時回 None（維持 358 °C）。"""
    from .crosslink import EPOXIDE_GROUP, _functionality_of, _moles_of

    by_id = {a["id"]: a for a in result.get("components") or []}
    moles = 0.0
    for i in epoxy_ids:
        a = by_id.get(i)
        if a is None or not any(g["groupId"] == EPOXIDE_GROUP for g in a.get("groups") or []):
            return None
        n = _moles_of({"massRel": values.get(i, 0.0)}, a)
        f = _functionality_of(a, EPOXIDE_GROUP, 1)
        if n is None or f is None:
            return None
        moles += n * f
    return moles * 1000.0 / total if total > 0 else None


def compute_td_cured(
    result: Mapping[str, Any],
    solid: Mapping[str, Any],
    wt_pct: Mapping[str, float | None] | None,
    td_level: int = DEFAULT_TD_LEVEL,
    gel_possible: bool | None = None,
) -> dict[str, Any]:
    """任務 P8-44 C3：配方有環氧、交聯判定中環氧參與反應（有以環氧基為一方的配對），且環氧占固體 ≥ 20 wt% 時，給「固化後（環氧網路）」的 TdX
    （Td95 起點 358 °C 再依環氧連接濃度修正最多 ±20 °C，± 50 °C；其他等級依原算法由反求的起點算出；任務 P8-47）。環氧占固體的質量百分比 ＝ 參與反應的含環氧基成分的 wtPct 加總 ÷ 全部成分 wtPct 加總。
    不符合時回 {"status": "none", "reason": …}（沒有這一行）。
    任務 P8-49：gel_possible 為 False（第 1 層算出理論上不會凝膠）時名稱改為「固化後（環氧）」，數值不變；None（第 1 層不支援，不知道）與 True 照舊「固化後（環氧網路）」。"""
    from . import td_public

    epoxy_ids: list[str] = []
    for p in result.get("pairs") or []:
        for side in (p.get("a"), p.get("b")):
            if side is not None and side.get("groupId") == EPOXIDE_GROUP_ID and side["componentId"] not in epoxy_ids:
                epoxy_ids.append(side["componentId"])
    if not epoxy_ids:
        return {"status": "none", "reason": "配方沒有參與反應的環氧基"}
    if wt_pct is None:
        return {"status": "none", "reason": "沒有各成分的質量百分比，無法判斷環氧占固體的比例"}
    values = {k: v for k, v in wt_pct.items() if isinstance(v, (int, float)) and v > 0}
    total = sum(values.values())
    epoxy = sum(values.get(i, 0.0) for i in epoxy_ids)
    if not total > 0:
        return {"status": "none", "reason": "沒有各成分的質量百分比，無法判斷環氧占固體的比例"}
    share = epoxy / total * 100.0
    names = [c["name"] for c in solid["components"] if c["id"] in epoxy_ids]
    if share < CURED_EPOXY_MIN_WT_PCT:
        return {"status": "none", "reason": f"環氧占固體 {share:.1f} wt%，低於 {CURED_EPOXY_MIN_WT_PCT:g} wt%", "epoxyWtPct": share}
    q = td_public.cured_td(td_level, epoxy_connection_mol_kg(result, epoxy_ids, values, total))
    return {"status": "ok", "name": CURED_TD_NAME_NO_GEL if gel_possible is False else CURED_TD_NAME, "tdK": q["value"], "tdC": q["value"] - 273.15, "level": td_level, "levelLabel": f"Td{td_level}（失重 {100 - td_level} %）",
            "uncertainty": q["uncertainty"], "note": q["note"], "levels": q["levels"], "t0K": q["t0K"], "method": q["method"], "methodLabel": q["methodLabel"],
            "epoxyWtPct": share, "epoxyNames": names, "minWtPct": CURED_EPOXY_MIN_WT_PCT, "epoxyMolKg": q["epoxyMolKg"], "tdShiftC": q["tdShiftC"]}


def compute_td_comparison(solid: Sequence[Mapping[str, Any]], tg_inf: Mapping[str, Any], td_level: int = DEFAULT_TD_LEVEL, cured: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """7.7：Tg∞（上限）高於最低的成分 TdX 時警示。任務 P8-10：成分 Td 用 fill_p8_10.resolve_temperature（書 ＞ 新方法；共聚物依 Yd 可加成）；
    Tg∞（上限）落在 Td − ΔTd 以內（ΔTd ＝ 該 Td 的預估誤差）時寫「接近分解溫度」（使用者 2026-12-14 決定）。
    任務 P8-40：X 用分析設定的「分解溫度定義」（td_level：99、98、95、90、50），成分 Td,1/2 先換算成 10 K/min 的 TdX，ΔTd 用 TdX 的預估誤差。
    任務 P8-44：成分的 TdX 用公開實測值（C1）、單獨的酚醛用 265 °C（C2）；有「固化後（環氧網路）」值（cured，C3）時，警示改拿它比較，沒有時照舊。"""
    from . import td_public

    label = f"Td{td_level}"
    rows: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for c in solid:
        if c["category"] == CATALYST_CATEGORY:
            excluded.append({"name": c["name"], "reason": "Catalyst/Initiator，不比較"})
            continue
        if c.get("volatileFlag") is True:
            excluded.append({"name": c["name"], "reason": "標記為揮發或分解，不比較"})
            continue
        row: dict[str, Any] = {"name": c["name"], "status": "missing", "tdK": None, "tdC": None, "reason": None}
        rows.append(row)
        if "*" not in c["canonicalSmiles"]:
            row["status"] = "not-applicable"
            row["reason"] = f"小分子：{label} 的方法針對聚合物重複單元，不計算"
            continue
        spec: dict[str, Any] = {"smiles": c["canonicalSmiles"]}
        poly = c.get("polymer") or {}
        if isinstance(poly.get("units"), list) and len(poly["units"]) > 1:
            spec["units"] = poly["units"]
            if poly.get("fractionBasis"):
                spec["fractionBasis"] = poly["fractionBasis"]
        try:
            q = td_public.td_level_for_spec(spec, td_level)
        except ValueError as e:
            row["reason"] = str(e)
            continue
        if q.get("value") is None:
            row["reason"] = q.get("reason") or "算不出"
            continue
        row.update(status="ok", tdK=q["value"], tdC=q["value"] - 273.15, reason=None, method=q["method"],
                   uncertainty=q.get("uncertainty"), note=q.get("note", ""), t0K=q["t0K"])
    ok = [r for r in rows if r["status"] == "ok"]
    lowest = min(ok, key=lambda r: r["tdK"]) if ok else None
    use_cured = cured is not None and cured.get("status") == "ok"
    if use_cured:
        assert cured is not None
        lowest = {"name": cured["name"], "tdK": cured["tdK"], "tdC": cured["tdC"], "method": cured["method"], "uncertainty": cured["uncertainty"]}
    not_compared = [{"name": r["name"], "reason": r["reason"]} for r in rows if r["status"] != "ok"]
    out: dict[str, Any] = {
        "model": TD_MODEL_NOTE,
        "level": td_level,
        "levelLabel": f"{label}（失重 {100 - td_level} %）",
        "components": rows,
        "lowest": None if lowest is None else {"name": lowest["name"], "tdK": lowest["tdK"], "tdC": lowest["tdC"], "method": lowest.get("method"),
                                                "uncertainty": lowest.get("uncertainty")},
        "notCompared": not_compared,
        "excluded": excluded,
        **({"cured": dict(cured)} if cured is not None and cured.get("status") == "ok" else {}),
    }
    if tg_inf["status"] != "predicted":
        out["warning"] = {"status": "cannot-judge", "text": f"無法判斷：完全固化 Tg 缺值（{tg_inf['reason']}）"}
        return out
    if lowest is None:
        out["warning"] = {"status": "cannot-judge", "text": f"無法判斷：沒有可比較的成分 {label}"}
        return out
    high = tg_inf["high"]["tgK"]
    margin = (lowest.get("uncertainty") or {}).get("value") or 0.0
    common = {"tgInfHighK": high, "lowestName": lowest["name"], "lowestTdK": lowest["tdK"], "marginK": margin}
    if high > lowest["tdK"]:
        out["warning"] = {"status": "triggered", "text": warning_text(td_level), **common}
    elif margin > 0 and high >= lowest["tdK"] - margin:
        out["warning"] = {"status": "near", "text": f"{NEAR_TEXT}：估算完全固化 Tg（上限）落在最低成分 {label} 減其預估誤差（{margin:.0f} K）以內", **common}
    else:
        out["warning"] = {"status": "clear", "text": f"估算完全固化 Tg（上限）未高於已比較成分的最低 {label}", **common}
    return out


PHOTO_ONLY_KINETICS_REASON = "需要照光，沒有計算曝光後的反應程度"  # 任務 P8-49 第二節 5
RADICAL_KINETICS_REASON = "自由基與硫醇–烯反應是連鎖聚合，不計算反應程度與凝膠時間；只給起始溫度與反應達 95 % 的溫度"  # 任務 P8-50 第一節 4


THIOL_ENE_KINETICS_RULES = frozenset({"thiol+alkene.allyl", "thiol+vinyl.ether", "thiol+norbornene"})


def _has_two_rate_ea(pairs: Sequence[Mapping[str, Any]]) -> bool:
    """任務 P8-51：配對的起始溫度是使用者填的兩種升溫速率（Kissinger–Akahira–Sunose）算出活化能。"""
    for p in pairs:
        est = (p.get("judgement") or {}).get("onsetEstimate") or {}
        kas = est.get("kas")
        if est.get("userDsc") and isinstance(kas, Mapping) and kas.get("eKJMol") is not None:
            return True
    return False


def _kinetics_na(reason: str, **extra: Any) -> dict[str, Any]:
    return {"status": "na", "reason": reason, **extra}


def compute_cure_kinetics(
    result: Mapping[str, Any],
    prep: Mapping[str, Any],
    tg0: Mapping[str, Any] | None,
    tg_inf: Mapping[str, Any] | None,
    cure_temp_c: float | None,
) -> dict[str, Any]:
    """任務 P8-45：硬化動力學（反應程度、凝膠時間、烤完 Tg、95 % 所需時間）。公式見 `cure_kinetics`。

    用第 1 層採用的那條規則（`prepare_layer1` 的 ruleId）及其判定實際採用的 `onsetEstimate`；同規則有多個配對時取恆溫起始溫度最低的。
    第 1 層不支援（`prep` 不 ok）→ status 'na'（不適用，附第 1 層的原因）；硬化溫度空白、缺活化能 → 'missing'；必需的催化劑沒加 → 'missing'（沿用既有判定文字，不給數值）；
    缺固化前或完全固化 Tg → 'no-glass'（只算速率）。"""
    from . import cure_kinetics as ck

    if not prep["ok"]:
        return _kinetics_na(prep["reason"])
    rule_id = prep["ruleId"]
    rule_ids = prep.get("ruleIds") or [rule_id]  # 任務 P10-1：一級＋二級脂肪胺合併時兩條規則都算主要反應
    same = [p for p in result["pairs"] if p["ruleId"] in rule_ids and p.get("judgement")]
    others = sorted({p["judgement"]["reactionName"] for p in result["pairs"] if p["ruleId"] not in rule_ids and p.get("judgement")})
    if not same:
        return {"status": "missing", "reason": ck.NOT_APPLICABLE_NEEDS_EA, "needs": "ea", "ruleId": rule_id}
    # 任務 P8-49 第二節 5：只有光酸、沒有強酸的配對（判定是「照光後…」）：硬化動力學不適用；凝膠點、當量、完全固化 Tg 照常計算
    if same[0]["judgement"].get("photoOnly"):
        return _kinetics_na(PHOTO_ONLY_KINETICS_REASON, ruleId=rule_id, reactionName=same[0]["judgement"]["reactionName"])
    # 任務 P8-50：由起始劑算起始溫度的 9 條規則（自由基與硫醇–烯）：硬化動力學維持不適用
    # 任務 P8-51 第六節：硫醇–烯三條（烯丙基、乙烯醚、降冰片烯），使用者填了兩種升溫速率、算得出活化能時恢復硬化動力學（P8-49 以前的算法）
    if rule_id in RADICAL_RULES and not (rule_id in THIOL_ENE_KINETICS_RULES and _has_two_rate_ea(same)):
        return _kinetics_na(RADICAL_KINETICS_REASON, ruleId=rule_id, reactionName=same[0]["judgement"]["reactionName"])
    if cure_temp_c is None:
        return {"status": "missing", "reason": ck.NOT_APPLICABLE_NEEDS_TEMP, "needs": "cureTemp", "ruleId": rule_id, "reactionName": same[0]["judgement"]["reactionName"]}
    j0 = same[0]["judgement"]
    if j0["catalystRole"] == "必需" and not j0["catalystAdded"]:
        return {"status": "missing", "reason": j0["text"], "needs": "catalyst", "ruleId": rule_id, "reactionName": j0["reactionName"]}
    with_est = [p for p in same if p["judgement"].get("onsetEstimate")]
    pool = [p for p in with_est if p["judgement"]["onsetEstimate"].get("isothermalC") is not None] or with_est
    if len(rule_ids) > 1:  # 只有其中一條規則有活化能（例如只在一條填了實測 DSC）時用那一條
        pool = [p for p in pool if p["judgement"]["onsetEstimate"].get("eaKJMol") is not None] or pool
    chosen = min(pool, key=lambda p: p["judgement"]["onsetEstimate"].get("isothermalC") if p["judgement"]["onsetEstimate"].get("isothermalC") is not None else float("inf")) if pool else None
    j = (chosen or same[0])["judgement"]
    est = j.get("onsetEstimate")
    tg0_k = tg0["tgK"] if tg0 is not None and tg0.get("status") == "predicted" else None
    tg_inf_range = (tg_inf["low"]["tgK"], tg_inf["high"]["tgK"]) if tg_inf is not None and tg_inf.get("status") == "predicted" else None
    layer1 = compute_layer1(prep["setup"], FULL_CONVERSION)
    gel_q = None if layer1 is None else layer1["gelConversion"]
    out = ck.compute_kinetics(est, cure_temp_c, tg0_k, tg_inf_range, gel_q, gel_possible=layer1 is not None)
    out.update(
        ruleId=rule_id,
        reactionName=j["reactionName"],
        onlyMainNote=f"{ck.NOTE_ONLY_MAIN}：{j['reactionName']}" if others else None,
        otherReactions=others,
        fullCureC=None if tg_inf_range is None else [tg_inf_range[0] - 273.15, tg_inf_range[1] - 273.15],
        userDsc=bool(est and est.get("userDsc")),
        kas=None if not est else est.get("kas"),
    )
    return out


def compute_cure_prediction(
    result: Mapping[str, Any],
    solid: Mapping[str, Any],
    wt_pct: Mapping[str, float | None] | None,
    mn_by_id: Mapping[str, float | None],
    cure_temp_c: float | None = None,
    conversions: Sequence[float] = DEFAULT_CONVERSIONS,
    reaction_rules: Sequence[Mapping[str, Any]] | None = None,
    td_level: int = DEFAULT_TD_LEVEL,
) -> dict[str, Any]:
    """固化預測。`result` 為第 0 層結果，`solid` 為 {unit, components:[id, name, canonicalSmiles, amount, category, polymer?, volatileFlag?, isResin?, density?]}（density：g/cm3，選用，只供固化收縮的混合密度）。
    第 1 層不支援的體系回傳 supported = False 與第 1 層同一個原因；其餘各項分別回報 predicted 或 missing（附原因）。
    反應溫度範圍（7.2，只顯示規則表的文獻值）不計算，支援與否都列；固化收縮（7.6）只對第 1 層支援的體系計算。"""
    rules = load_all_reaction_rules() if reaction_rules is None else reaction_rules  # 任務 P8-48：含 reaction_rules_extra.csv
    temperature_ranges = compute_temperature_ranges(result["pairs"], rules)
    prep = prepare_layer1(result, solid["components"], solid["unit"], wt_pct)
    full = compute_layer1(prep["setup"], FULL_CONVERSION) if prep["ok"] else None
    gel_possible = None if not prep["ok"] else (full is not None and full["gelConversion"] is not None)  # 任務 P8-49 第四節 2：理論上不會凝膠時，固化後 Td 的名稱不寫「網路」
    cured = compute_td_cured(result, solid, wt_pct, td_level, gel_possible)  # 任務 P8-44 C3
    if not prep["ok"]:
        return {"supported": False, "reason": prep["reason"], "temperatureRanges": temperature_ranges, "tdCured": cured, "kinetics": compute_cure_kinetics(result, prep, None, None, cure_temp_c)}
    assert wt_pct is not None  # prepare_layer1 在 wt_pct 為 None 時已回報 ok = False
    tg0 = compute_tg0(solid["components"], wt_pct, mn_by_id)
    m_crl = compute_m_crl(prep["setup"])
    base = segment_base(prep, solid["components"], wt_pct, mn_by_id)
    tg_inf = compute_tg_inf(tg0, m_crl, base)
    return {
        "supported": True,
        "networkBase": base or tg0.get("networkBase"),
        "ruleId": prep["ruleId"],
        **({"ruleIds": prep["ruleIds"]} if prep.get("ruleIds") else {}),
        "kinetics": compute_cure_kinetics(result, prep, tg0, tg_inf, cure_temp_c),
        "tg0": tg0,
        "mCrl": m_crl,
        "tgInf": tg_inf,
        "eq614": _missing(EQ614_MISSING_REASON, model=EQ614_MODEL),
        "postCure": compute_post_cure(tg0, tg_inf, conversions, cure_temp_c),
        "td": compute_td_comparison(solid["components"], tg_inf, td_level, cured),
        "tdCured": cured,
        "temperatureRanges": temperature_ranges,
        "shrinkage": compute_shrinkage(prep, solid["components"], wt_pct, conversions, rules, result["pairs"]),
        "models": {"tg0": tg0.get("model"), "tgInf": TG_INF_MODEL, "eq614": EQ614_MODEL, "postCure": POST_CURE_MODEL},
        "notes": {
            "tgInf": NOTE_TG_INF,
            "kUnit": NOTE_K_UNIT,
            "mCrl": NOTE_MCRL,
            "lambda": NOTE_LAMBDA,
            "fullCure": NOTE_FULL_CURE,
            "maxConversion": NOTE_MAX_CONVERSION,
            "td": note_td(td_level),
            "temperature": TEMP_NOTE,
            "shrinkage": SHRINKAGE_NOTE,
        },
        "disclaimer": UNIFIED_NOTE,
    }
