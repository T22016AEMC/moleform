"""MoleForm Python 引擎原型（任務 039 B-6，D62）。

握手、JSON 格式示範，以及 VW（任務 M01）、Tg（任務 M02）、Vm／密度與 CTE（任務 M03）、聚合物基礎（M04）、其餘計算模組（M05）；不含微影公式。
- 只監聽 127.0.0.1，埠由作業系統隨機指定（port 0）。
- 一次性權杖由父程式（Electron 主程式）從 stdin 第一行傳入，不放在命令列或環境變數。
- stdin 關閉（父程式結束或主動關閉）時，引擎自行結束。
- 只用 Python 標準函式庫；NumPy／SciPy／RDKit 只讀取已安裝版本（importlib.metadata），未安裝回報 null。
- 不發出任何對外連線。
- 任務 M01 起新增 POST /vw（van der Waals 體積）、任務 M02 起新增 POST /tg（Tg，Yg 基團貢獻）、任務 M03 起新增 POST /vm
  （莫耳體積與密度）與 POST /cte（熱膨脹係數）；任務 M04 起新增聚合物基礎 POST /polymer/repeat-unit、/polymer/end-groups、
  /polymer/copolymer、/polymer/convert、/polymer/distribution；任務 M05 起新增其餘計算模組 POST /free-volume、/relative-tg、/joback、
  /tg/mixing、/tg/flory-fit、/dielectric、/tpsa-logp、/crosslink/analyze、/crosslink/prepare、/crosslink/layer1、/crosslink/layer1/scan；任務 P7-3 起新增 /crosslink/cure（固化預測）；
  除此之外不含任何物性公式。尚未接到介面，TypeScript 仍是預設計算來源。
- 任務 P7-5 起新增 POST /pka（pKa 估算，Hammett／Taft）與 /crosslink/site-activity（反應位點相對活性：電子效應與空間位阻兩個分開的排序）。
- 任務 P8-7 起新增 POST /descriptors（本機計算描述值：RDKit 3D 與 xtb 子程序）、/descriptors/job、/descriptors/cancel、/descriptors/cache-clear。
- 任務 P6B 起新增 POST /tm（結晶熔點）、/td（半分解溫度）、/moisture（吸濕性）、/modulus（體積模數 K、剪切模數 G、泊松比 ν、楊氏模數 E；任務 P6E 補完）。
"""

from __future__ import annotations

import hmac
import json
import math
import os
import platform
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata

PROTOCOL_VERSION = 1
ENGINE_NAME = "moleform-engine"
MAX_BODY_BYTES = 64 * 1024
REPORTED_PACKAGES = ("numpy", "scipy", "rdkit")
STATUSES = ("measured", "literature", "fitted", "predicted", "assumed", "missing")


def package_versions() -> dict[str, str | None]:
    """已安裝套件的版本（與 pip 讀同一份安裝資訊）；未安裝回報 None。"""
    versions: dict[str, str | None] = {}
    for name in REPORTED_PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def handshake_payload() -> dict:
    return {
        "engine": ENGINE_NAME,
        "protocol": PROTOCOL_VERSION,
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "executable": sys.executable,
        "packages": package_versions(),
        "statuses": list(STATUSES),
    }


def validate_quantity(obj: object) -> list[str]:
    """檢查「值、單位、來源、狀態」格式；只檢查格式，不做任何計算。"""
    if not isinstance(obj, dict):
        return ["quantity 必須是 JSON 物件"]
    errors: list[str] = []
    expected = {"value", "unit", "source", "status"}
    missing = sorted(expected - obj.keys())
    extra = sorted(obj.keys() - expected)
    if missing:
        errors.append(f"缺少欄位：{', '.join(missing)}")
    if extra:
        errors.append(f"不認得的欄位：{', '.join(extra)}")
    status = obj.get("status")
    if status not in STATUSES:
        errors.append(f"status 必須是 {' / '.join(STATUSES)} 之一")
    value = obj.get("value")
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
        errors.append("value 必須是數字或 null")
    if status == "missing" and value is not None:
        errors.append("status 為 missing 時 value 必須是 null")
    if status != "missing" and "value" in obj and value is None:
        errors.append("value 為 null 時 status 必須是 missing")
    for key in ("unit", "source"):
        if key in obj and not isinstance(obj[key], str):
            errors.append(f"{key} 必須是字串")
    return errors


def handle_demo_quantity(request: object) -> tuple[int, dict]:
    quantity = request.get("quantity") if isinstance(request, dict) else None
    errors = validate_quantity(quantity)
    if errors:
        return 400, {"ok": False, "errors": errors}
    # 原樣回傳（格式示範）；不做任何計算
    return 200, {"ok": True, "quantity": quantity, "note": "格式示範：引擎未計算任何數值"}


ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_SMILES_CHARS = 10000
VW_UNIT = "cm³/mol"


def handle_vw(request: object) -> tuple[int, dict]:
    """van der Waals 體積（任務 M01）。請求 {"smiles": "<小分子或含 * 的重複單元 SMILES>"}。

    回應沿用「值、單位、來源、狀態」格式（quantity），另附基團、缺基團清單、Bondi 補充標示與質量核對。
    缺基團：HTTP 200，quantity.status = "missing"、value = null，missing 列出原子位置與描述（不計算、不拋例外）。
    SMILES 無法解析、含多個分子、沒有重原子：HTTP 400。只做 VW，不含其他物性公式；尚未接到介面（TypeScript 仍是預設）。
    """
    smiles = request.get("smiles") if isinstance(request, dict) else None
    if not isinstance(smiles, str):
        return 400, {"ok": False, "errors": ["請求需要字串欄位 smiles"]}
    if len(smiles) > MAX_SMILES_CHARS:
        return 400, {"ok": False, "errors": [f"smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    try:
        # 延後載入：握手不需要 RDKit。以 python -I 啟動時 sys.path 不含腳本所在目錄，所以明確加入引擎自己的目錄。
        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        from moleform_core import vw
    except ImportError as e:
        return 503, {"ok": False, "errors": [f"引擎無法載入 VW 模組（RDKit 沒有安裝？）：{e}"]}
    try:
        result = vw.compute_vdw_volume(smiles)
    except (vw.VwDataError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"VW 資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if result["status"] == "missing":
        body = {k: result[k] for k in ("polymer", "groups", "missing", "bondiSupplement")}
        # 任務 P8-9（D77）：書的 Table 4.2 缺基團時，用 3D 凡德瓦體積（RDKit 3D）補，標明來源；書算得出時照用書
        from moleform_core import vdw_source

        v3, why = vdw_source.vdw_3d(smiles)
        if v3 is not None:
            quantity = {"value": v3, "unit": VW_UNIT, "source": f"{vdw_source.LABEL_3D}；書的 Table 4.2 缺基團（{vw.VW_MODEL}）", "status": "predicted", **_mid("vw", "3d")}
            # 任務 P8-10：3D 凡德瓦體積的預估誤差＝書 Table 4.12 表列 VW 上的平均絕對誤差
            from moleform_core import fill_p8_10 as fill

            quantity = fill.with_unc(quantity, fill.unc("polymer", "vdw_3d", "rdkit"))
            return 200, {"ok": True, "quantity": quantity, **body, "vwSource": "3d", "disclaimer": vw.VW_DISCLAIMER}
        quantity = {"value": None, "unit": VW_UNIT, "source": vw.VW_MODEL, "status": "missing"}
        return 200, {"ok": True, "quantity": quantity, **body, "vwSourceReason": why, "disclaimer": vw.VW_DISCLAIMER}
    quantity = {"value": result["vw"], "unit": VW_UNIT, "source": vw.VW_MODEL, "status": "predicted", **_mid("vw", "book")}
    keys = ("polymer", "groups", "corrections", "sources", "bondiSupplement", "bondiNotes", "sumMi", "formulaMass", "massDelta", "massWithinTolerance")
    return 200, {"ok": True, "quantity": quantity, **{k: result[k] for k in keys}, "disclaimer": vw.VW_DISCLAIMER}


TG_UNIT = "K"


def handle_tg(request: object) -> tuple[int, dict]:
    """Tg（van Krevelen Yg 基團貢獻，含校準基團；任務 M02）。請求 {"smiles": "<小分子或含 * 的重複單元 SMILES>"}。

    回應沿用「值、單位、來源、狀態」格式（quantity，單位 K），另附基團、缺基團清單、是否含校準基團與質量核對。
    算得出：HTTP 200、status = "predicted"（基團增量估算，非實測）；含校準基團時 containsCalibrated = true（非書中值）。
    缺基團：HTTP 200，quantity.status = "missing"、value = null，missing 列出原子位置與描述（不計算、不拋例外）。
    SMILES 無法解析、空白、沒有可計算的基團（沒有重原子）：HTTP 400。只做 Tg，不含其他物性公式；尚未接到介面（TypeScript 仍是預設）。
    """
    smiles = request.get("smiles") if isinstance(request, dict) else None
    if not isinstance(smiles, str):
        return 400, {"ok": False, "errors": ["請求需要字串欄位 smiles"]}
    if len(smiles) > MAX_SMILES_CHARS:
        return 400, {"ok": False, "errors": [f"smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    if smiles.strip() == "":
        return 400, {"ok": False, "errors": ["沒有結構（SMILES 是空的）"]}
    try:
        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        from moleform_core import method_resolve as mr
        from moleform_core import tg
    except ImportError as e:
        return 503, {"ok": False, "errors": [f"引擎無法載入 Tg 模組（RDKit 沒有安裝？）：{e}"]}
    try:
        result = mr.book_tg(smiles)  # 任務 P8-8：同一結構不同寫法結果相同
    except tg.EmptyMoleculeError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    except (tg.TgDataError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"Tg 資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    pub = mr.public_tg(smiles) if "*" in smiles and result["status"] != "invalid" else None  # 任務 P8-51：公開資料的相似結構（相似度 ≥ 0.65）優先
    if pub is not None:
        quantity = {"value": pub["value"], "unit": TG_UNIT, "source": pub["source"], "status": "predicted", "uncertainty": pub["uncertainty"], **_mid("tg", "publicTg")}
        return 200, {"ok": True, "quantity": quantity, "method": "publicTg", "methodNote": pub["note"], "disclaimer": tg.TG_DISCLAIMER}
    if result["status"] == "missing":
        quantity = {"value": None, "unit": TG_UNIT, "source": tg.TG_MODEL, "status": "missing"}
        body = {k: result[k] for k in ("polymer", "containsCalibrated", "groups", "missing")}
        if result.get("polymer"):
            # 任務 P8-8（D74 補註）：書的基團加成算不出 → 新方法補，標參考趨勢
            try:
                nq = mr.resolve_tg({"smiles": smiles})
            except Exception:  # noqa: BLE001
                nq = None
            if nq is not None and nq["value"] is not None:
                quantity = {"value": nq["value"], "unit": TG_UNIT, "source": nq["source"], "status": "predicted", **_mid("tg", nq["method"])}
                return 200, {"ok": True, "quantity": quantity, "method": nq["method"], "methodNote": nq["note"], "confidence": "參考趨勢",
                             "bookMissing": result["missing"], **body, "disclaimer": tg.TG_DISCLAIMER}
        return 200, {"ok": True, "quantity": quantity, **body, "disclaimer": tg.TG_DISCLAIMER}
    if not math.isfinite(result["tgK"]):
        return 400, {"ok": False, "errors": ["沒有可計算的基團（沒有重原子）"]}
    quantity = {"value": result["tgK"], "unit": TG_UNIT, "source": tg.TG_MODEL, "status": "predicted", **_mid("tg", "book")}
    keys = ("polymer", "tgC", "sumYg", "sumM", "containsCalibrated", "formulaMass", "massDelta", "massWithinTolerance", "groups", "sources")
    extra = {"bookWriting": result["bookWriting"]} if "bookWriting" in result else {}
    return 200, {"ok": True, "quantity": quantity, "method": "book", **extra, **{k: result[k] for k in keys}, "disclaimer": tg.TG_DISCLAIMER}


TM_UNIT = "K"
TD_UNIT = "K"


def _load_core(*names: str):
    """載入 moleform_core 的模組；RDKit 沒有安裝時回傳 503 錯誤回應。"""
    import importlib

    if ENGINE_DIR not in sys.path:
        sys.path.insert(0, ENGINE_DIR)
    try:
        return tuple(importlib.import_module(f"moleform_core.{n}") for n in names), None
    except ImportError as e:
        return None, (503, {"ok": False, "errors": [f"引擎無法載入計算模組（RDKit 沒有安裝？）：{e}"]})


def _missing_body(result: dict) -> dict:
    return {k: result[k] for k in ("polymer", "groups", "missing") if k in result}


def _unit_spec(request: dict, smiles: str) -> dict:
    """任務 P8-10：成分結構（共聚物送 units、fractionBasis；不以第一種單元代表）。"""
    spec: dict = {"smiles": smiles}
    units = request.get("units")
    if isinstance(units, list) and units:
        spec["units"] = units
        if isinstance(request.get("fractionBasis"), str):
            spec["fractionBasis"] = request["fractionBasis"]
    return spec


def handle_tm(request: object) -> tuple[int, dict]:
    """聚合物重複單元的結晶熔點 Tm。請求 {"smiles", "crystallizable": true／false／省略（自動判斷）, "networkResin"?: true（成分在反應判定中屬於每分子官能度 ≥ 3 的交聯樹脂，任務 P8-11）, "units"?, "fractionBasis"?}。

    任務 P8-10（D77 補註）：先做可結晶判斷（fill_p8_10.crystallizable，只用書中寫明的條件並標頁碼）；判為「不能結晶」或「判斷不出」時
    Tm 為不適用（notApplicable，結果頁不顯示）。可結晶時：書（Ym 基團加成，式 6.20、6.21）＞ 新方法（Table 6.15 校準）；共聚物依 Ym 可加成。
    crystallizable 為 true／false：使用者在成分進階區的選擇，覆蓋自動判斷。SMILES 無法解析或空白：HTTP 400。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    crystallizable = request.get("crystallizable")
    if crystallizable is not None and not isinstance(crystallizable, bool):
        return 400, {"ok": False, "errors": ["crystallizable 必須是 true、false 或省略"]}
    network_resin = request.get("networkResin")
    if network_resin is not None and not isinstance(network_resin, bool):
        return 400, {"ok": False, "errors": ["networkResin 必須是 true、false 或省略"]}
    loaded, err = _load_core("tm", "mol_graph", "y_tables", "fill_p8_10", "method_resolve")
    if err is not None:
        return err
    assert loaded is not None
    tm, mol_graph, y_tables, fill, mr = loaded
    absent = {"value": None, "unit": TM_UNIT, "source": tm.TM_MODEL, "status": "missing"}
    if mol_graph.mol_from_smiles(smiles) is None:
        return 400, {"ok": False, "errors": ["RDKit 無法解析這個 SMILES"]}
    spec = _unit_spec(request, smiles)
    if crystallizable is False:
        judge = fill.crystallizable(spec, False)
        return 200, {
            "ok": True, "quantity": absent, "notApplicable": True, "crystallizable": judge,
            "message": "不適用：聚合物不可結晶（crystallizable = false），沒有結晶熔點 Tm", "disclaimer": tm.TM_DISCLAIMER,
        }  # fmt: skip
    if "*" not in smiles:
        result = tm.compute_tm(smiles)
        if result["status"] == "invalid":
            return 400, {"ok": False, "errors": [result["message"]]}
        if result["status"] != "ok":
            return 200, {"ok": True, "quantity": absent, **_missing_body(result), "disclaimer": tm.TM_DISCLAIMER}
        return 200, {"ok": True, "quantity": {"value": result["tmK"], "unit": TM_UNIT, "source": tm.TM_MODEL, "status": "predicted"},
                     "warnings": ["輸入沒有連接點 *：Tm 的方法針對聚合物重複單元；小分子的熔點請用 /joback（D56）"], "disclaimer": tm.TM_DISCLAIMER}
    try:
        q = fill.resolve_temperature("tm", spec)
        tg = mr.resolve_tg(spec)
        try:
            td_k = fill.resolve_temperature("td", spec)["value"]
        except (ValueError, OSError, y_tables.YTableError):
            td_k = None
        judge = fill.crystallizable(spec, crystallizable, tg.get("value"), q["value"], td_k, network_resin is True)
        book = tm.compute_tm(smiles) if "units" not in spec or len(spec["units"]) < 2 else None
    except (y_tables.YTableError, ValueError, OSError) as e:
        return 500 if isinstance(e, (y_tables.YTableError, OSError)) else 400, {"ok": False, "errors": [f"Tm：{e}"]}
    if judge["verdict"] != "yes":
        word = "不能結晶" if judge["verdict"] == "no" else "判斷不出能否結晶"
        return 200, {
            "ok": True, "quantity": absent, "notApplicable": True, "crystallizable": judge,
            "message": f"不適用：{word}（{judge['reason']}）；若材料可結晶，可在成分進階區把「可結晶」改成「是」", "disclaimer": tm.TM_DISCLAIMER,
        }  # fmt: skip
    warnings: list[str] = []
    if book is not None and book.get("containsTentative"):
        warnings.append("含書中括號值（暫定，不確定）的基團")
    quantity = {**{k: q[k] for k in ("value", "unit", "source", "status", "uncertainty") if k in q}, **(_mid("tm", q["method"]) if q.get("value") is not None else {})}
    body = {k: book[k] for k in ("polymer", "tmC", "sumYm", "sumM", "containsTentative", "groups", "sources", "sideChain", "formulaMass") if book and book.get("status") == "ok" and k in book}
    return 200, {"ok": True, "quantity": quantity, "method": q["method"], "methodNote": q.get("note", ""), "crystallizable": judge, **body,
                 "warnings": warnings, "notes": tm.TM_NOTES, "disclaimer": tm.TM_DISCLAIMER}


def handle_td(request: object) -> tuple[int, dict]:
    """聚合物重複單元的分解溫度 TdX。請求 {"smiles", "units"?, "fractionBasis"?, "tdLevel"?}。

    任務 P8-10：起點 Td,1/2＝書（Yd,1/2 基團加成，式 21.4）＞ 新方法（Table 21.1 校準）；共聚物依 Yd 可加成。
    任務 P8-44：均聚物重複單元與公開實測表（FAA 報告 Table A-1）結構相同時直接用實測值（± 15 °C）；單獨的酚醛 Td95 ＝ 265 °C（± 50 °C）。
    任務 P8-40：tdLevel（99、98、95、90、50；沒給＝95）→ 以 Td,1/2 為起點，依一級反應、固定升溫速率換算成 10 K/min 的 TdX（升溫到剩下 X % 重量時的溫度）；
    quantity 是選定的 TdX，另附 t0K（起點）與 levels（五個值）。SMILES 無法解析或空白、tdLevel 不合法：HTTP 400。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    loaded, err = _load_core("td", "y_tables", "fill_p8_10", "td_public")
    if err is not None:
        return err
    assert loaded is not None
    td, y_tables, fill, td_public = loaded
    try:
        level = td.check_level(request["tdLevel"]) if "tdLevel" in request and request["tdLevel"] is not None else td.DEFAULT_TD_LEVEL
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    try:
        result = td.compute_td(smiles)
    except (y_tables.YTableError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"Td 資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    spec = _unit_spec(request, smiles)
    if "*" not in smiles:
        quantity = {"value": None, "unit": TD_UNIT, "source": td.TD_MODEL, "status": "missing"}
        if result["status"] == "ok":
            levels = td.td_levels(result["tdK"])
            quantity = {"value": levels[level], "unit": TD_UNIT, "source": td.TD_MODEL, "status": "predicted", "t0K": result["tdK"], "level": level,
                        "levels": {str(x): {"tdK": v, "tdC": v - 273.15} for x, v in levels.items()}}
        return 200, {"ok": True, "quantity": quantity, "warnings": ["輸入沒有連接點 *：Td 的方法針對聚合物重複單元"], "disclaimer": td.TD_DISCLAIMER}
    try:
        q = td_public.td_level_for_spec(spec, level)  # 任務 P8-44 C1、C2：公開實測值與單獨的酚醛；其餘照原算法（P8-40）
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    warnings: list[str] = []
    if result["status"] == "ok" and result["containsTentative"]:
        warnings.append("含書中括號值（暫定，不確定）的基團")
    quantity = {**{k: q[k] for k in ("value", "unit", "source", "status", "uncertainty", "t0K", "level", "levels") if k in q}, **(_mid("td", q["method"]) if q.get("value") is not None else {})}
    single_book = result["status"] == "ok" and ("units" not in spec or len(spec["units"]) < 2)
    if q.get("value") is None:  # 任務 P11-5：算不準就缺值，寫明原因
        return 200, {"ok": True, "quantity": quantity, "method": None, "methodNote": "", "tdLevel": level, "message": q.get("reason"), "warnings": [], "notes": td.TD_NOTES, "disclaimer": td.TD_DISCLAIMER}
    keys = ("polymer", "tdC", "sumYd", "unitMass", "containsTentative", "groups", "sources")
    body = {k: result[k] for k in keys} if single_book else ({"missing": result.get("missing", [])} if result["status"] == "missing" else {})
    return 200, {"ok": True, "quantity": quantity, "method": q["method"], "methodNote": q.get("note", ""), "tdLevel": level, **body, "warnings": warnings,
                 "notes": td.TD_NOTES, "disclaimer": td.TD_DISCLAIMER}


def handle_moisture(request: object) -> tuple[int, dict]:
    """聚合物重複單元的吸濕量（van Krevelen Table 18.14，任務 P6B）。請求 {"smiles", "rh": 0.3／0.5／0.7／0.9／1.0, "crystallinity": 0～1（可省略）, "units"?, "fractionBasis"?}。

    g 水／100 g（25 °C、非晶區基團加成，參考趨勢；任務 P8-27：不含 * 的小分子也算，以分子為單位）；結晶度依式 18.15 乘 (1 − x_c)。rh 不在 Table 18.14 的五個值內：HTTP 400（拒絕）。
    表中沒有的基團列在 uncovered 並加警告；書中括號值標在 groups 的 uncertain 與 warnings；書中空白的格子（–NH3⁺、–COO⁻）回報 missing。
    任務 P8-26：共聚物（units 兩個以上）各單元各自算，依質量分率加權（units 列各單元的值與質量分率）；單元算不出時整個共聚物回報 missing。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    loaded, err = _load_core("moisture", "y_tables")
    if err is not None:
        return err
    assert loaded is not None
    moisture, y_tables = loaded
    req = request if isinstance(request, dict) else {}
    units = req.get("units")
    if units is not None and (not isinstance(units, list) or not all(isinstance(u, dict) and isinstance(u.get("smiles"), str) for u in units)):
        return 400, {"ok": False, "errors": ["units 必須是由 {smiles, fraction} 組成的陣列"]}
    if isinstance(units, list) and any(len(u["smiles"]) > MAX_SMILES_CHARS for u in units):
        return 400, {"ok": False, "errors": [f"units 的 smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    basis = req.get("fractionBasis")
    if basis is not None and basis not in ("mol", "wt"):
        return 400, {"ok": False, "errors": ["fractionBasis 必須是 mol 或 wt"]}
    try:
        rh = moisture.check_rh(req.get("rh"))
        crystallinity = moisture.check_crystallinity(req.get("crystallinity"))
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    try:
        result = moisture.compute_moisture_units(smiles, units, basis, rh, crystallinity)
    except (y_tables.YTableError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"吸濕性資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    copolymer = "units" in result
    warnings: list[str] = []
    if result["uncovered"]:
        warnings.append(f"有 {len(result['uncovered'])} 個原子不在 Table 18.14 涵蓋的基團內，視為無貢獻")
    if result.get("approximate"):
        warnings.append(moisture.APPROX_NOTE)
    if result["status"] == "missing":
        quantity = {"value": None, "unit": moisture.WATER_UNIT, "source": moisture.WATER_MODEL, "status": "missing"}
        body = {k: result[k] for k in ("polymer", "rh", "groups", "missingValues", "uncovered", "units") if k in result}
        return 200, {"ok": True, "quantity": quantity, **body, "warnings": warnings, "notes": moisture.WATER_NOTES, "disclaimer": moisture.WATER_DISCLAIMER}
    if not result["polymer"]:
        warnings.append("輸入沒有連接點 *：以分子為單位計算（小分子）")
    if result["uncertainGroups"]:
        warnings.append("書中括號值（不確定）：" + "、".join(result["uncertainGroups"]))
    from moleform_core import cured_moisture as cm

    scale = cm.SCALE  # 任務 P8-51：書的吸濕量一律除以 4.52（在端點出口做，核心函式不變）
    quantity = {"value": result["value"] / scale, "unit": moisture.WATER_UNIT, "source": moisture.WATER_MODEL, "status": "predicted"}
    result = {**result, "amorphousValue": result["amorphousValue"] / scale}
    if copolymer:
        result["units"] = [{**u, **({"value": u["value"] / scale, "amorphousValue": u["amorphousValue"] / scale} if u.get("value") is not None else {})} for u in result["units"]]
        keys = ("polymer", "rh", "crystallinity", "amorphousValue", "units", "uncovered", "uncertainGroups", "sources")
    else:
        keys = ("polymer", "rh", "crystallinity", "amorphousValue", "molesWaterPerUnit", "unitMass", "groups", "uncovered", "uncertainGroups", "sources")
    return 200, {"ok": True, "quantity": quantity, **{k: result[k] for k in keys}, "warnings": warnings, "notes": moisture.WATER_NOTES, "disclaimer": moisture.WATER_DISCLAIMER}


def _eps_from_book_or_literature(eps: dict) -> bool:
    """任務 P8-51：ε 是書的方法或文獻值（共聚物：每個單元都是）。結果頁的混合介電常數只在每個成分都是這兩種來源時顯示。"""
    ok = ("book", "literature")
    if eps.get("value") is None:
        return False
    if eps.get("method") in ok:
        return True
    units = eps.get("units")
    return isinstance(units, list) and len(units) > 0 and all(u.get("method") in ok for u in units)


def _cured_mixture_value(request: dict, uncured_value: float, rh: float) -> tuple[float, list[dict], int]:
    """任務 P8-51：配方吸濕量用固化後的結構。request["cure"] ＝ {"components": [{id, name, category, canonicalSmiles, polymer?} …（與 request["components"] 同順序）],
    "cureTempC"?, "cureTimeMin"?}。官能基莫耳數用 `cured_moisture.group_moles`；配對取 `analyze_crosslink`，同一規則只算一次，
    有硬化溫度與時間時依起始溫度由低到高（沒有起始溫度的排最後，同值依規則表順序），否則視為完全固化、依規則表順序；
    沒有配對、或規則不在 cured_moisture_reactions.csv 時吸濕基團不變。回傳（g 水／100 g 已除以 SCALE, 計入的反應, 配對數）。"""
    from rdkit import Chem
    from rdkit.Chem import Descriptors

    from moleform_core import crosslink as cl
    from moleform_core import cured_moisture as cm

    cure = request["cure"]
    cure_comps = cure["components"]
    mix = request["components"]
    if not isinstance(cure_comps, list) or len(cure_comps) != len(mix):
        raise ValueError("cure.components 要和 components 一一對應")
    total = sum(float(c["w"]) for c in mix)
    comps: list[dict] = []
    for c, m in zip(cure_comps, mix):
        d = {"id": str(c["id"]), "name": str(c["name"]), "category": str(c["category"]), "canonicalSmiles": str(c["canonicalSmiles"]), "massRel": float(m["w"]) / total}
        if isinstance(c.get("polymer"), dict):
            d["polymer"] = c["polymer"]
        elif "*" not in d["canonicalSmiles"]:
            mol = Chem.MolFromSmiles(d["canonicalSmiles"])
            if mol is not None:
                d["molarMass"] = float(Descriptors.MolWt(mol))
        comps.append(d)
    temp, time_min = cure.get("cureTempC"), cure.get("cureTimeMin")
    timed = _is_number(temp) and _is_number(time_min) and time_min > 0
    analysis = cl.analyze_crosslink(comps, cure_temp_c=float(temp) if timed else None, **({"cure_time_min": float(time_min)} if timed else {}))
    analyses = [cl.analyze_component(c, cl.load_functional_groups()) for c in comps]
    moles = cm.group_moles(comps, analyses)
    seen: dict[str, tuple] = {}
    for idx, p in enumerate(analysis["pairs"]):
        if p["ruleId"] in seen:
            continue
        onset = (p.get("judgement") or {}).get("onsetC") if timed else None
        seen[p["ruleId"]] = (onset is None, onset if onset is not None else 0.0, idx, {"ruleId": p["ruleId"], "groupA": p["a"]["groupId"], "groupB": p["b"]["groupId"] if p.get("b") else "", "label": p.get("reactionLabel")})
    pairs = [v[3] for v in sorted(seen.values(), key=lambda v: v[:3])]
    events = cm.reaction_events(pairs, moles)
    try:
        value = cm.cured_value(uncured_value, 1.0, events, rh)
    except ValueError:
        return uncured_value / cm.SCALE, [], len(analysis["pairs"])
    label = {p["ruleId"]: p["label"] for p in pairs}
    return value, [{"ruleId": rid, "label": label.get(rid), "count": n} for rid, n in events], len(analysis["pairs"])


def handle_mixture_moisture(request: object) -> tuple[int, dict]:
    """配方（固化後膜）的吸濕量（任務 P8-26）：Σ（固體成分質量分率 × 成分吸濕量），g 水／100 g。
    請求 {"rh": 0.3／0.5／0.7／0.9／1.0, "crystallinity"?, "components": [{"name"?, "w": 質量分率, "smiles"?, "units"?, "fractionBasis"?}]}。
    小分子與聚合物都用 Table 18.14 的基團加成；溶劑由呼叫端不送。任一成分算不出：quantity.status = "missing"，reason 寫明成分。
    notes 另含 uncoveredNotes（含未涵蓋基團的成分，以零計）。rh 不在表內、components 格式不合：HTTP 400。
    """
    if not isinstance(request, dict) or not isinstance(request.get("components"), list) or len(request["components"]) == 0:
        return 400, {"ok": False, "errors": ["請求需要非空陣列欄位 components"]}
    if not all(isinstance(c, dict) for c in request["components"]):
        return 400, {"ok": False, "errors": ["components 的每一項必須是物件"]}
    for c in request["components"]:
        if isinstance(c.get("smiles"), str) and len(c["smiles"]) > MAX_SMILES_CHARS:
            return 400, {"ok": False, "errors": [f"smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    loaded, err = _load_core("moisture", "y_tables")
    if err is not None:
        return err
    assert loaded is not None
    moisture, y_tables = loaded
    try:
        rh = moisture.check_rh(request.get("rh"))
        crystallinity = moisture.check_crystallinity(request.get("crystallinity"))
        result = moisture.compute_moisture_mixture(request["components"], rh, crystallinity)
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    except (y_tables.YTableError, OSError) as e:
        return 500, {"ok": False, "errors": [f"吸濕性資料表或 SMARTS 錯誤：{e}"]}
    ok = result["status"] == "ok"
    from moleform_core import cured_moisture as cm

    scale = cm.SCALE  # 任務 P8-51：書的吸濕量一律除以 4.52；有 cure 時改用固化後的結構（反應生成與消耗的吸濕基團）
    cured_value = result["value"] / scale if ok else None
    reactions: list[dict] = []
    pair_count: int | None = None
    if ok and isinstance(request.get("cure"), dict):
        try:
            cured_value, reactions, pair_count = _cured_mixture_value(request, result["value"], rh)
        except (ValueError, KeyError, TypeError) as e:
            return 400, {"ok": False, "errors": [f"cure（固化後結構）的內容不合：{e}"]}
    quantity = {"value": cured_value, "unit": moisture.WATER_MIXTURE_UNIT, "source": moisture.WATER_MIXTURE_MODEL, "status": "predicted" if ok else "missing"}
    comps = [{**c, **({"value": c["value"] / scale, "amorphousValue": c["amorphousValue"] / scale} if c.get("value") is not None else {})} for c in result["components"]]
    body = {**{k: result[k] for k in ("rh", "crystallinity", "uncoveredNotes")}, "components": comps}
    if ok:
        body["amorphousValue"] = result["amorphousValue"] / scale
        body["curedReactions"] = reactions
        if pair_count is not None:
            body["pairCount"] = pair_count
    else:
        body["reason"] = result["reason"]
    # 任務 P8-52：結果頁的說明不再放「含未涵蓋基團…以零計」與「含書中括號值…」（計算方法頁已有；uncoveredNotes 欄位照舊回傳）
    warnings: list[str] = []
    if any(c.get("approximate") for c in result["components"]):
        warnings.append(moisture.APPROX_NOTE)
    return 200, {"ok": True, "quantity": quantity, **body, "warnings": warnings, "notes": moisture.WATER_MIXTURE_NOTES, "disclaimer": moisture.WATER_DISCLAIMER}


def handle_modulus(request: object) -> tuple[int, dict]:
    """體積模數 K、剪切模數 G、泊松比 ν、楊氏模數 E（van Krevelen 13.2.4–13.2.6 節，任務 P6E）。
    請求 {"smiles": "<含 * 的重複單元 SMILES>", "density": g/cm³（可省略）, "crystallinity": 0～1（可省略）}。

    方法一（式 13.30，Rao 函數）與方法三（式 13.32，內聚能＋熔化熱；只涵蓋 Table 7.1 與 Table 5.7 基團定義可對應的基團）；方法二不做。
    G 用 Hartmann 函數（式 14.12，U_H 為書中暫定值）；ν、E 依 Table 13.2，K、G 都有才輸出。K 以 GPa 輸出：兩個以上方法時取平均，只有一個方法時標「單一方法」。
    quantity = K（缺值時 status = "missing"，原因在 moduli.bulk.reason）；moduli 含 bulk／shear／poisson／young 四個量；methods 列出各方法的值或缺的基團。
    density 省略：V 用 Vm 模組；crystallinity 省略：方法三視為 0 並加警告。SMILES 無法解析或空白、density／crystallinity 不合法：HTTP 400。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    loaded, err = _load_core("modulus", "moisture", "modulus_tables", "y_tables")
    if err is not None:
        return err
    assert loaded is not None
    modulus, moisture, modulus_tables, y_tables = loaded
    req = request if isinstance(request, dict) else {}
    try:
        density = modulus.check_density(req.get("density"))
        crystallinity = moisture.check_crystallinity(req.get("crystallinity"))
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    density_note = None
    if density is None and "*" in smiles:
        # 任務 P8-8（D08 補註 2）：沒有指定密度時，V 用新方法的密度（下游自動用新的值）
        try:
            from moleform_core import property_methods as pm

            nq = pm.new_quantity(pm.predict_unit(smiles), "density")
            density = nq["value"]
            density_note = f"V ＝ M ÷ ρ，ρ 用新方法的密度 {density:.4g} g/cm³（{nq['source']}）"
        except Exception:  # noqa: BLE001
            density_note = None
    try:
        result = modulus.compute_modulus(smiles, density, crystallinity)
    except (modulus_tables.ModulusTableError, y_tables.YTableError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"彈性模數資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["彈性模數的計算結果不是有限數值"]}
    keys = ("polymer", "unitMass", "volume", "volumeReason", "methods")
    moduli = {
        "bulk": result["bulkModulus"], "shear": result["shearModulus"], "poisson": result["poissonRatio"], "young": result["youngsModulus"],
    }
    if "*" in smiles:
        moduli = _fill_moduli(req, smiles, moduli)
    bulk = moduli["bulk"]
    quantity = {"value": bulk["value"], "unit": modulus.MODULUS_UNIT, "source": modulus.MODULUS_MODEL, "status": bulk["status"]}
    return 200, {
        "ok": True, "quantity": quantity, "moduli": moduli, **{k: result[k] for k in keys}, "warnings": [*result["warnings"], *([density_note] if density_note else [])],
        "notes": modulus.MODULUS_NOTES, "disclaimer": modulus.MODULUS_DISCLAIMER,
    }  # fmt: skip


def _fill_moduli(req: dict, smiles: str, moduli: dict) -> dict:
    """任務 P8-10：K、G 書算得出的值不變、加預估誤差（書 Table 13.5、13.6）；書缺基團的 K、G 用新方法補；ν、E 依 Table 13.2 由 K、G 算出，
    誤差由 K、G 傳遞。共聚物（units 兩種以上）整組用 fill_p8_10.resolve_moduli（不以第一種單元代表）。
    任務 P8-11：書算不出的 K、G 不再用 P8-10 的新方法補（維持缺值），ν、E 需要 K、G 都有。"""
    from moleform_core import fill_p8_10 as fill
    from moleform_core import descriptor_models_p8_10 as nm

    spec = _unit_spec(req, smiles)
    copolymer = isinstance(spec.get("units"), list) and len(spec["units"]) > 1
    try:
        res = fill.resolve_moduli(spec)
    except Exception:  # noqa: BLE001
        return moduli
    names = {"bulk": "bulk_modulus", "shear": "shear_modulus", "poisson": "poisson_ratio", "young": "young_modulus"}
    out = dict(moduli)
    if copolymer:
        for k, prop in names.items():
            out[k] = res[prop]
        return out
    for k in ("bulk", "shear"):
        q = moduli[k]
        if q.get("value") is None:
            # 任務 P8-11：書算不出時不補新方法（結果頁的使用順序移除），維持缺值並寫明原因
            out[k] = {**q, "reason": res[names[k]].get("reason", q.get("reason", ""))} if "reason" in res[names[k]] else {**res[names[k]], "basis": res[names[k]].get("note", "")}
        else:
            u = fill.unc("book", names[k], "book")
            out[k] = fill.with_unc({**q}, u)
    k_v, g_v = out["bulk"]["value"], out["shear"]["value"]
    if k_v is not None and g_v is not None:
        dk = (out["bulk"].get("uncertainty") or {}).get("value", 0.0)
        dg = (out["shear"].get("uncertainty") or {}).get("value", 0.0)
        nu, e = nm.poisson_young(k_v, g_v)
        dnu, de = nm.poisson_young_errors(k_v, g_v, dk, dg)
        basis = "由 K、G 的預估誤差一階傳遞"
        book_both = moduli["bulk"].get("value") is not None and moduli["shear"].get("value") is not None
        for key, val, err, unit in (("poisson", nu, dnu, ""), ("young", e, de, "GPa")):
            base = moduli[key] if book_both else res[names[key]]
            out[key] = {**base, "value": base["value"] if book_both else val, "uncertainty": {"value": err, "unit": unit, "n": None, "basis": basis}}
    return out


VM_UNIT = "cm³/mol"
DENSITY_UNIT = "g/cm³"
CTE_UNIT = "K⁻¹"


def _json_safe(value: object) -> bool:
    """結果裡所有數字都是有限的（JSON 不能表示 NaN／Infinity）。"""
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_json_safe(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(_json_safe(v) for v in value)
    return True


def _read_smiles(request: object) -> tuple[str | None, tuple[int, dict] | None]:
    """取出並檢查請求的 smiles；回傳 (smiles, None) 或 (None, 錯誤回應)。空白由這裡先擋下（與 /tg 相同）。"""
    smiles = request.get("smiles") if isinstance(request, dict) else None
    if not isinstance(smiles, str):
        return None, (400, {"ok": False, "errors": ["請求需要字串欄位 smiles"]})
    if len(smiles) > MAX_SMILES_CHARS:
        return None, (400, {"ok": False, "errors": [f"smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]})
    if smiles.strip() == "":
        return None, (400, {"ok": False, "errors": ["沒有結構（SMILES 是空的）"]})
    return smiles, None


def handle_vm(request: object) -> tuple[int, dict]:
    """聚合物重複單元 298 K 的莫耳體積與密度（任務 M03）。請求 {"smiles": "<含 * 的重複單元 SMILES>"}。

    回應沿用「值、單位、來源、狀態」格式（quantity：莫耳體積 Vm，cm³/mol；density：密度，g/cm³），另附結晶態、玻璃態／橡膠態、
    298 K 狀態判斷（依 Tg）、基團與來源。算得出：HTTP 200、status = "predicted"（基團增量估算，非實測）。
    缺基團：HTTP 200，quantity.status = "missing"、value = null，missing 列出原子位置、描述與補充說明。
    不含 * 的小分子：HTTP 200，quantity.status = "missing"、value = null、unsupported = true（本卡不做小分子液體法，Fedors 1974 另開任務）。
    SMILES 無法解析、空白、含多個分子、沒有重原子：HTTP 400。只做 Vm／密度；尚未接到介面（TypeScript 仍是預設）。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    try:
        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        from moleform_core import vm
    except ImportError as e:
        return 503, {"ok": False, "errors": [f"引擎無法載入 Vm 模組（RDKit 沒有安裝？）：{e}"]}
    try:
        result = vm.compute_molar_volume_density(smiles)  # 任務 P8-38：核心已自動選能保留最大基團的切點，同一結構不同寫法結果相同（書 Va 只作對照）
    except (vm.MolarVolumeDataError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"Vm 資料表或 SMARTS 錯誤：{e}"]}
    status = result["status"]
    if status == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    absent = {"value": None, "unit": VM_UNIT, "source": vm.MOLAR_VOLUME_MODEL, "status": "missing"}
    if status == "unsupported":
        return 200, {"ok": True, "quantity": absent, "unsupported": True, "message": result["message"], "disclaimer": vm.MOLAR_VOLUME_DISCLAIMER}
    if status == "missing":
        body = {k: result[k] for k in ("polymer", "groups", "missing")}
        return 200, {"ok": True, "quantity": absent, **body, "disclaimer": vm.MOLAR_VOLUME_DISCLAIMER}
    amorphous = result["amorphous"]
    if amorphous is None or not _json_safe(result):
        return 400, {"ok": False, "errors": ["沒有可計算的莫耳體積或密度（單元質量無法計算）"]}
    quantity = {"value": amorphous["vm"], "unit": VM_UNIT, "source": vm.MOLAR_VOLUME_MODEL, "status": "predicted"}
    density = {"value": amorphous["density"], "unit": DENSITY_UNIT, "source": vm.MOLAR_VOLUME_MODEL, "status": "predicted"}
    keys = ("polymer", "unitMass", "amorphous", "crystalline", "glassy", "rubbery", "state", "groups", "usesTentative", "sources")
    return 200, {"ok": True, "quantity": quantity, "density": density, **{k: result[k] for k in keys}, "disclaimer": vm.MOLAR_VOLUME_DISCLAIMER}


def handle_cte(request: object) -> tuple[int, dict]:
    """任務 P8-51：在 CTE 結果加上 Tg 以下的相似結構值（glassyAlphaSimilar／glassyBetaSimilar）；其餘照 `_handle_cte_base`。"""
    code, body = _handle_cte_base(request)
    if code != 200 or not isinstance(body, dict) or body.get("notApplicable") or not isinstance(body.get("quantities"), dict):
        return code, body
    req = request if isinstance(request, dict) else {}
    smiles = req.get("smiles")
    if not isinstance(smiles, str) or "*" not in smiles:
        return code, body
    from moleform_core import fill_p8_10 as fill

    spec = _unit_spec(req, smiles)
    try:
        alpha = fill.similar_glassy_alpha(spec)
    except (ValueError, OSError) as e:
        alpha, why = None, f"相似結構修正算不出：{e}"
    else:
        why = ""
    src = "相似結構修正（書中實測值的核嶺迴歸）；β ＝ α ÷ 3"
    unc = {"value": fill.SIMILAR_BETA_UNC, "unit": CTE_UNIT, "n": 32, "basis": "依 32 筆已知聚合物留一法檢驗", "source": "相似結構修正（見計算方法）"}
    for name, v, u in (("glassyAlphaSimilar", alpha, None), ("glassyBetaSimilar", None if alpha is None else alpha / 3.0, unc)):
        q = {"value": v, "unit": CTE_UNIT, "source": src, "status": "predicted" if v is not None else "missing"}
        if u is not None and v is not None:
            q["uncertainty"] = u
        if v is None and why:
            q["reason"] = why
        body["quantities"][name] = q
    return code, body


def _handle_cte_base(request: object) -> tuple[int, dict]:
    """聚合物重複單元的熱膨脹係數 CTE（任務 M03）。請求 {"smiles": "<含 * 的重複單元 SMILES>"}。

    CTE 沒有單一數值（書中橡膠態、玻璃態兩種，玻璃態另有兩種算法），所以 `quantities` 是一組「值、單位、來源、狀態」物件：
    rubberyAlpha／rubberyBeta／glassyAlpha／glassyBeta（式 4.8b，不需 Tg）／glassyFromTgAlpha／glassyFromTgBeta（式 4.27，需要 Tg，缺 Tg 時為 missing）。
    算得出：HTTP 200、status = "predicted"。缺 VW：HTTP 200，各 quantity 為 missing，missing 列出缺基團的原子。
    不含 * 的小分子：HTTP 200，各 quantity 為 missing、notApplicable = true（D56）。
    SMILES 無法解析、空白、含多個分子、沒有重原子：HTTP 400。只做 CTE；尚未接到介面（TypeScript 仍是預設）。
    """
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    try:
        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        from moleform_core import cte, tg, vw
    except ImportError as e:
        return 503, {"ok": False, "errors": [f"引擎無法載入 CTE 模組（RDKit 沒有安裝？）：{e}"]}
    try:
        result = cte.compute_cte(smiles)
    except (vw.VwDataError, tg.TgDataError, ValueError, OSError) as e:
        return 500, {"ok": False, "errors": [f"CTE 所需的資料表或 SMARTS 錯誤：{e}"]}
    status = result["status"]
    if status == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    names = ("rubberyAlpha", "rubberyBeta", "glassyAlpha", "glassyBeta", "glassyFromTgAlpha", "glassyFromTgBeta")
    req = request if isinstance(request, dict) else {}
    units = req.get("units")
    if status == "missing" or (isinstance(units, list) and len(units) > 1 and status == "ok"):
        filled = _cte_fill(req, smiles, cte)
        if filled is not None:
            return 200, {"ok": True, **filled, **({"missing": result["missing"]} if status == "missing" else {}), "disclaimer": cte.CTE_DISCLAIMER}
    if status in ("notApplicable", "missing"):
        absent = {n: {"value": None, "unit": CTE_UNIT, "source": cte.CTE_MODEL, "status": "missing"} for n in names}
        if status == "notApplicable":
            return 200, {"ok": True, "quantities": absent, "notApplicable": True, "message": result["message"], "disclaimer": cte.CTE_DISCLAIMER}
        return 200, {"ok": True, "quantities": absent, "message": result["message"], "missing": result["missing"], "disclaimer": cte.CTE_DISCLAIMER}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["沒有可計算的 VW（結果不是有限數字）"]}

    def q(value: float | None) -> dict:
        if value is None:
            return {"value": None, "unit": CTE_UNIT, "source": cte.CTE_MODEL, "status": "missing"}
        return {"value": value, "unit": CTE_UNIT, "source": cte.CTE_MODEL, "status": "predicted"}

    gt = result["glassyFromTg"]
    from_tg = gt["status"] == "ok"
    quantities = {
        "rubberyAlpha": q(result["rubbery"]["alpha"]),
        "rubberyBeta": q(result["rubbery"]["beta"]),
        "glassyAlpha": q(result["glassy"]["alpha"]),
        "glassyBeta": q(result["glassy"]["beta"]),
        "glassyFromTgAlpha": q(gt["alpha"] if from_tg else None),
        "glassyFromTgBeta": q(gt["beta"] if from_tg else None),
    }
    # 任務 P8-8：式 4.27 的 Tg 用「書（固定寫法）＞ 新方法」的 Tg（D74 補註）；任務 P8-21：請求帶成分採用的 Tg（tgK）時改用它（見 _cte_tg）
    tr, how = _cte_tg(req, {"smiles": smiles})
    if tr is not None and tr["value"] is not None:
        g = cte.glass_alpha_from_tg(result["vw"], tr["value"])
        gt = {"status": "ok", "tgK": tr["value"], "tgMethod": tr["method"], "tgSource": tr["source"], **g,
              "note": "；".join(x for x in (f"此算法用的 Tg：{how}", tr.get("note") or "", "Tg 低於 298 K：298 K 時已是橡膠態，V_g(298) 是外推值" if tr["value"] < 298 else "") if x)}
        result["glassyFromTg"] = gt
        cte_src = cte.CTE_MODEL if tr["method"] == "book" else f"{cte.CTE_MODEL}；Tg 用成分明細採用的 Tg" if tr["method"] == "adopted" else f"{cte.CTE_MODEL}；Tg 用新方法"
        quantities["glassyFromTgAlpha"] = {"value": gt["alpha"], "unit": CTE_UNIT, "source": cte_src, "status": "predicted"}
        quantities["glassyFromTgBeta"] = {"value": gt["beta"], "unit": CTE_UNIT, "source": cte_src, "status": "predicted"}
    from moleform_core import fill_p8_10 as fill

    for name, key in (("rubberyAlpha", "cte_rubbery"), ("rubberyBeta", "cte_rubbery"), ("glassyAlpha", "cte_glassy"), ("glassyBeta", "cte_glassy"),
                      ("glassyFromTgAlpha", "cte_glassy_tg"), ("glassyFromTgBeta", "cte_glassy_tg")):
        q = quantities[name]
        if q.get("value") is not None:
            quantities[name] = {**q, "uncertainty": fill.unc("book", key, "book", q["value"])}
    keys = ("polymer", "vw", "rubbery", "glassy", "glassyFromTg", "vwBondiSupplement", "vwBondiNotes", "sources")
    return 200, {"ok": True, "quantities": quantities, **{k: result[k] for k in keys}, "disclaimer": cte.CTE_DISCLAIMER}


def _cte_tg(req: dict, spec: dict) -> tuple[dict | None, str]:
    """任務 P8-21：熱膨脹式 4.27 用的 Tg。請求帶 tgK（K，結果頁成分明細顯示的採用值，由 /tg/mixing 回覆取得）與 tgSourceLabel 時用它；
    沒有時（成分不在固體區、或成分 Tg 缺值）退回「書的基團加成，算不出時用新方法」（method_resolve.resolve_tg，D74 補註）。
    回傳 (Tg 結果, 說明文字)；Tg 結果的 method：adopted（採用值）、book、newMethod。"""
    adopted = req.get("tgK")
    if _is_number(adopted) and adopted > 0:
        label = req.get("tgSourceLabel")
        label = label if isinstance(label, str) and label.strip() != "" else None
        return {"value": float(adopted), "method": "adopted", "source": label or "成分明細採用的 Tg", "note": ""}, f"成分明細採用的 Tg{f'（{label}）' if label else ''}"
    from moleform_core import method_resolve as mr

    try:
        tr = mr.resolve_tg(spec)
    except Exception:  # noqa: BLE001
        return None, ""
    if tr["method"] == "book":
        return tr, "Tg 用書的基團加成（成分沒有採用的 Tg）"
    if tr["method"] == "publicTg":  # 任務 P8-51
        return tr, "Tg 用公開資料的相似結構（成分沒有採用的 Tg）"
    return tr, "Tg 用新方法（書的基團加成算不出；成分沒有採用的 Tg）"


def _cte_fill(req: dict, smiles: str, cte) -> dict | None:
    """任務 P8-10（卡片第 7 點）：書的熱膨脹基團表（Table 4.2 的 VW）缺基團時，改用式 4.27（成分 Tg 與 3D 凡德瓦體積）算玻璃態 α；
    共聚物：書的 VW 每個單元都算得出時用 Σx·VW 走書的三條式子，否則 Σx·VW(3D) 只走式 4.27。Tg 用成分採用的 Tg（請求帶 tgK 時），沒有時書 ＞ 新方法（D74；任務 P8-21）。"""
    from moleform_core import fill_p8_10 as fill
    from moleform_core import property_methods as pm
    from moleform_core import vw as _vw
    from moleform_core import descriptor_models as dm

    spec = _unit_spec(req, smiles)
    parts = pm.unit_parts(spec) or [(smiles, 1.0)]
    books = [_vw.compute_vdw_volume(s) for s, _x in parts]
    tg, tg_how = _cte_tg(req, spec)
    tg = tg or {"value": None, "method": "none"}
    has_tg = tg.get("value") is not None
    if not has_tg and all(b["status"] == "ok" for b in books):
        return None
    absent = lambda: {"value": None, "unit": CTE_UNIT, "source": cte.CTE_MODEL, "status": "missing"}  # noqa: E731
    q = {n: absent() for n in ("rubberyAlpha", "rubberyBeta", "glassyAlpha", "glassyBeta", "glassyFromTgAlpha", "glassyFromTgBeta")}
    tg_how = tg_how if has_tg else ""
    if all(b["status"] == "ok" for b in books):
        vw = sum(x * b["vw"] for (_s, x), b in zip(parts, books))
        mass = sum(x * b["formulaMass"] for (_s, x), b in zip(parts, books))
        vals = cte.cte_from_vw(vw, mass)
        g = cte.glass_alpha_from_tg(vw, tg["value"])
        src = cte.CTE_MODEL + "；共聚物：各單元 VW 依莫耳分率加成"
        for n, v, key in (("rubberyAlpha", vals["rubbery"]["alpha"], "cte_rubbery"), ("rubberyBeta", vals["rubbery"]["beta"], "cte_rubbery"),
                          ("glassyAlpha", vals["glassy"]["alpha"], "cte_glassy"), ("glassyBeta", vals["glassy"]["beta"], "cte_glassy"),
                          ("glassyFromTgAlpha", g["alpha"], "cte_glassy_tg"), ("glassyFromTgBeta", g["beta"], "cte_glassy_tg")):
            q[n] = {"value": v, "unit": CTE_UNIT, "source": src, "status": "predicted", "uncertainty": fill.unc("book", key, "book", v)}
        return {"quantities": q, "vw": vw, "glassyFromTg": {"status": "ok", "tgK": tg["value"], "tgMethod": tg["method"], **g, "note": f"此算法用的 Tg：{tg_how}"}}
    vw3 = 0.0
    for s, x in parts:
        d = pm.descriptors_for(s)
        vw3 += x * float(d["descriptors"]["vdwVolume3d"]["value"]) * dm.A3_TO_CM3_MOL
    g = cte.glass_alpha_from_tg(vw3, tg["value"]) if has_tg else None
    src = cte.CTE_MODEL + "；書的 VW 基團表缺基團，VW 改用 3D 凡德瓦體積（RDKit 3D），只算式 4.27"
    note = "；".join(x for x in (f"VW ＝ {vw3:.4g} cm³/mol（3D 凡德瓦體積{'，共聚物依莫耳分率加成' if len(parts) > 1 else ''}）", f"此算法用的 Tg：{tg_how}" if has_tg else "",
                                  "Tg 低於 298 K：298 K 時已是橡膠態，V_g(298) 是外推值" if has_tg and tg["value"] < 298 else "") if x)
    if g is not None:
        for n, v in (("glassyFromTgAlpha", g["alpha"]), ("glassyFromTgBeta", g["beta"])):
            q[n] = {"value": v, "unit": CTE_UNIT, "source": src, "status": "predicted", "uncertainty": fill.unc("polymer", "cte_glassy_tg_3d", "rdkit", v), "note": note}
    # 任務 P8-11（第 4 點）：Tg 以上（橡膠態）用書式 4.17（E_l = 1.00×10⁻³·VW，書頁 91）與式 4.24（V_r(298) = 1.60·VW，書頁 95）、α = E/V（式 4.9）；
    # VW 同樣用 3D 凡德瓦體積（D77 補註 2）。α_r ＝ E_l/V_r ＝ 6.25×10⁻⁴ K⁻¹（書式 4.29 的 0.625×10⁻³，書頁 97），與 VW 的大小無關。
    rub = cte.cte_from_vw(vw3, None)["rubbery"]
    rsrc = (cte.CTE_MODEL + "；書的 VW 基團表缺基團，VW 改用 3D 凡德瓦體積；橡膠態用式 4.17、4.24（書頁 91、95）與式 4.29（書頁 97）")
    rnote = "橡膠態 α ＝ E_l/V_r ＝ 1.00×10⁻³·VW ÷ 1.60·VW（式 4.17、4.24；式 4.29 的 0.625×10⁻³），與 VW 的大小無關，所以 3D 體積的誤差不影響 α；用於 Tg 以上"
    for n, v in (("rubberyAlpha", rub["alpha"]), ("rubberyBeta", rub["beta"])):
        q[n] = {"value": v, "unit": CTE_UNIT, "source": rsrc, "status": "predicted", "uncertainty": fill.unc("book", "cte_rubbery", "book", v), "note": rnote}
    reason = "書的熱膨脹基團（Table 4.2 的 VW）缺基團：式 4.18（玻璃態）不算；玻璃態 α 改用式 4.27（3D 凡德瓦體積與成分 Tg）"
    for n in ("glassyAlpha", "glassyBeta"):
        q[n]["reason"] = reason
    out = {"quantities": q, "vw": vw3, "vwSource": "3D", "message": reason}
    if g is None:
        for n in ("glassyFromTgAlpha", "glassyFromTgBeta"):
            q[n]["reason"] = "缺成分 Tg（書的基團加成與新方法都算不出）：式 4.27 不計算"
        out["message"] = "書的熱膨脹基團（Table 4.2 的 VW）缺基團：式 4.18 不算；Tg 以上用式 4.17、4.24（3D 凡德瓦體積）；式 4.27 缺成分 Tg，不計算"
    if g is not None:
        out["glassyFromTg"] = {"status": "ok", "tgK": tg["value"], "tgMethod": tg["method"], **g, "note": note}
    return out


MASS_UNIT = "g/mol"


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _load_polymer():
    """延後載入聚合物模組（任務 M04）；RDKit 沒有安裝時回傳 503 的回應。"""
    try:
        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        from moleform_core import convert, copolymer, distribution, end_groups, polymer_types, repeat_unit
    except ImportError as e:
        return None, (503, {"ok": False, "errors": [f"引擎無法載入聚合物模組（RDKit 沒有安裝？）：{e}"]})
    return (convert, copolymer, distribution, end_groups, polymer_types, repeat_unit), None


def _mass(value: float, source: str) -> dict:
    return {"value": value, "unit": MASS_UNIT, "source": source, "status": "predicted"}


def _check_end_groups(value: object) -> str | None:
    """endGroups 的型別檢查（HTTP 層）；回傳錯誤訊息或 None。"""
    if value is None:
        return None
    if not isinstance(value, dict):
        return "endGroups 必須是物件"
    for key in ("end1", "end2"):
        end = value.get(key)
        if end is None:
            continue
        if not isinstance(end, dict) or not isinstance(end.get("smiles"), str):
            return f"endGroups.{key} 必須是含字串欄位 smiles 的物件"
        if len(end["smiles"]) > MAX_SMILES_CHARS:
            return f"endGroups.{key}.smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"
    return None


def handle_polymer_repeat_unit(request: object) -> tuple[int, dict]:
    """重複單元分析（任務 M04）。請求 {"smiles": "<含兩個 * 的重複單元 SMILES>"}。
    200：quantity＝M_unit（g/mol，RDKit 平均分子量，不含連接點、不補氫），另附 formula、attachmentCount、attachmentOrder。
    連接點不合規則、無法解析、空白：400（errors 為 TS 的中文訊息，code 為 TS 的問題代碼）。尚未接到介面（TypeScript 仍是預設）。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    mods, err = _load_polymer()
    if err is not None:
        return err
    repeat_unit, polymer_types = mods[5], mods[4]
    try:
        result = repeat_unit.analyze_repeat_unit(smiles)
    except repeat_unit.RdkitCallError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    if not result["ok"]:
        return 400, {"ok": False, "errors": [result["problem"]["message"]], "code": result["problem"]["code"]}
    return 200, {
        "ok": True,
        "quantity": _mass(result["mUnit"], polymer_types.RDKIT_AMW_SOURCE),
        "formula": result["formula"],
        "attachmentCount": result["attachmentCount"],
        "attachmentOrder": result["attachmentOrder"],
    }


def handle_polymer_end_groups(request: object) -> tuple[int, dict]:
    """端基分析（任務 M04）。請求 {"endGroups": {"end1": {"smiles": "<含一個 * 的端基>"}, "end2": {...}}}（沒填的略過）。
    200：quantity＝M_ends（已填端基的質量合計，g/mol），另附 ends（各端基 M_end）、filled、note。錯誤（指出端基 1 或 2）：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    problem = _check_end_groups(request.get("endGroups"))
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    mods, err = _load_polymer()
    if err is not None:
        return err
    end_groups, polymer_types = mods[3], mods[4]
    result = end_groups.analyze_end_groups({"endGroups": request.get("endGroups")})
    if not result["ok"]:
        return 400, {"ok": False, "errors": [result["message"]]}
    return 200, {
        "ok": True,
        "quantity": _mass(result["mEnds"], polymer_types.RDKIT_AMW_SOURCE),
        "ends": result["ends"],
        "filled": result["filled"],
        "note": end_groups.end_group_note(result["filled"]),
    }


def handle_polymer_copolymer(request: object) -> tuple[int, dict]:
    """Random 共聚物的平均重複單元（任務 M04）。請求 {"smiles": "<成分自己的重複單元 SMILES>", "units": [{"smiles", "fraction"}]?,
    "fractionBasis": "mol"|"wt"?, "endGroups": {...}?}。沒有 units ＝均聚物。
    200：quantity＝平均單元質量 M̄_unit（g/mol），另附 formula（第一種單元）、units（各單元莫耳分率）、mEnds、endsFilled；
    單元結構、比例或端基有問題：400（TS 的中文訊息與問題代碼）。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    units = request.get("units")
    if units is not None:
        if not isinstance(units, list) or not all(isinstance(u, dict) and isinstance(u.get("smiles"), str) for u in units):
            return 400, {"ok": False, "errors": ["units 必須是由 {smiles, fraction} 組成的陣列"]}
        if any(len(u["smiles"]) > MAX_SMILES_CHARS for u in units):
            return 400, {"ok": False, "errors": [f"units 的 smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    basis = request.get("fractionBasis")
    if basis is not None and basis not in ("mol", "wt"):
        return 400, {"ok": False, "errors": ["fractionBasis 必須是 mol 或 wt"]}
    problem = _check_end_groups(request.get("endGroups"))
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    mods, err = _load_polymer()
    if err is not None:
        return err
    copolymer, polymer_types, repeat_unit = mods[1], mods[4], mods[5]
    spec = {k: request[k] for k in ("units", "fractionBasis", "endGroups") if request.get(k) is not None}
    try:
        result = copolymer.analyze_polymer_units(smiles, spec)
    except repeat_unit.RdkitCallError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    if not result["ok"]:
        return 400, {"ok": False, "errors": [result["problem"]["message"]], "code": result["problem"]["code"]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    body = {k: result[k] for k in ("formula", "units", "mEnds", "endsFilled", "attachmentCount", "attachmentOrder")}
    if units is not None and len(units) > 1:
        body["note"] = polymer_types.COPOLYMER_NOTE
    return 200, {"ok": True, "quantity": _mass(result["mUnit"], polymer_types.RDKIT_AMW_SOURCE), **body}


def handle_polymer_convert(request: object) -> tuple[int, dict]:
    """Mw／Mn／DP 與 PDI 的換算（任務 M04）。請求 {"polymer": {"mwInput"|"mnInput"|"dpInput": 數字（擇一）, "pdiInput": 數字?},
    "mUnit": 平均重複單元質量, "ends": {"mEnds": 數字, "filled": [布林, 布林]}?}。
    200：quantities＝mw、mn（g/mol）、dp、dpW（重複單元數）、pdi（無單位），另附 basis、pdiIsDefault、legacy、note。輸入無效（TS 的 error 訊息）：400。"""
    if not isinstance(request, dict) or not isinstance(request.get("polymer"), dict):
        return 400, {"ok": False, "errors": ["請求需要物件欄位 polymer"]}
    polymer = request["polymer"]
    for key in ("mwInput", "mnInput", "dpInput", "pdiInput"):
        if key in polymer and polymer[key] is not None and not _is_number(polymer[key]):
            return 400, {"ok": False, "errors": [f"polymer.{key} 必須是有限數字"]}
    if not _is_number(request.get("mUnit")):
        return 400, {"ok": False, "errors": ["請求需要數字欄位 mUnit"]}
    ends = request.get("ends")
    if ends is not None:
        filled = ends.get("filled") if isinstance(ends, dict) else None
        valid = isinstance(ends, dict) and _is_number(ends.get("mEnds")) and isinstance(filled, list) and len(filled) == 2 and all(isinstance(f, bool) for f in filled)
        if not valid:
            return 400, {"ok": False, "errors": ["ends 必須是 {mEnds: 數字, filled: [布林, 布林]}"]}
    mods, err = _load_polymer()
    if err is not None:
        return err
    convert = mods[0]
    spec = {k: polymer[k] for k in ("mwInput", "mnInput", "dpInput", "pdiInput") if polymer.get(k) is not None}
    result = convert.resolve_polymer(spec, request["mUnit"], ends)
    if not result["ok"]:
        return 400, {"ok": False, "errors": [result["error"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    source = "Mn = Mw ÷ PDI；DP_n = (Mn − M_ends) ÷ M̄_unit；DP_w = (Mw − M_ends) ÷ M̄_unit（D47、D50）"

    def q(value: float, unit: str) -> dict:
        return {"value": value, "unit": unit, "source": source, "status": "predicted"}

    quantities = {
        "mw": q(result["mw"], MASS_UNIT),
        "mn": q(result["mn"], MASS_UNIT),
        "dp": q(result["dp"], "重複單元數"),
        "dpW": q(result["dpW"], "重複單元數"),
        "pdi": q(result["pdi"], ""),
    }
    return 200, {"ok": True, "quantities": quantities, **{k: result[k] for k in ("basis", "pdiIsDefault", "legacy", "note")}}


def handle_polymer_distribution(request: object) -> tuple[int, dict]:
    """分子量分布的兩成分等重量近似（任務 M04；本專案推導，非論文原式）。請求 {"mw": 數字, "mn": 數字, "mEnds": 數字?}（mEnds 預設 0，須小於 Mn）。
    200：species＝各虛擬成分 {mass（quantity，g/mol）, weightFraction}，另附 lowMw（是否使用低分子量修正）。輸入無效或找不到解：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    mw, mn = request.get("mw"), request.get("mn")
    m_ends = request.get("mEnds", 0)
    if not (_is_number(mw) and mw > 0 and _is_number(mn) and mn > 0):
        return 400, {"ok": False, "errors": ["mw 與 mn 必須是大於 0 的有限數字"]}
    if not (_is_number(m_ends) and 0 <= m_ends < mn):
        return 400, {"ok": False, "errors": ["mEnds 必須是大於或等於 0 且小於 Mn 的有限數字"]}
    mods, err = _load_polymer()
    if err is not None:
        return err
    distribution = mods[2]
    try:
        result = distribution.two_component_species(mw, mn, m_ends)
    except distribution.LowMwNoSolutionError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    source = "兩成分等重量近似：M₁,₂ = Mw ∓ √(Mw² − Mn·Mw)；含端基的低分子量修正（D47、D51；本專案推導，非論文原式）"
    species = [{"mass": {"value": s["m"], "unit": MASS_UNIT, "source": source, "status": "predicted"}, "weightFraction": s["weightFraction"]} for s in result["species"]]
    return 200, {"ok": True, "species": species, "lowMw": result["lowMw"]}


# ---------- 任務 M05：其餘計算模組 ----------

FV_UNIT = "cm³/mol"
TEMPERATURE_UNIT = "K"
AREA_UNIT = "Å²"
POLARIZABILITY_VOLUME_UNIT = "Å³"
POLARIZABILITY_SI_UNIT = "J⁻¹ C² m²"
MAX_LIST_ITEMS = 200


def _import_core(*names: str):
    """延後載入 moleform_core 的模組（RDKit 沒有安裝時回傳 503 的回應）。"""
    try:
        import importlib

        if ENGINE_DIR not in sys.path:
            sys.path.insert(0, ENGINE_DIR)
        return [importlib.import_module(f"moleform_core.{n}") for n in names], None
    except ImportError as e:
        return None, (503, {"ok": False, "errors": [f"引擎無法載入計算模組（RDKit 沒有安裝？）：{e}"]})


def _q(value: float | None, unit: str, source: str, status: str = "predicted") -> dict:
    """「值、單位、來源、狀態」物件；沒有值時為 missing（value = null）。"""
    if value is None:
        return {"value": None, "unit": unit, "source": source, "status": "missing"}
    return {"value": value, "unit": unit, "source": source, "status": status}


def _check_spec(request: dict) -> str | None:
    """共聚物組成（units／fractionBasis／endGroups）的型別檢查（HTTP 層）。"""
    units = request.get("units")
    if units is not None:
        if not isinstance(units, list) or not all(isinstance(u, dict) and isinstance(u.get("smiles"), str) for u in units):
            return "units 必須是由 {smiles, fraction} 組成的陣列"
        if any(len(u["smiles"]) > MAX_SMILES_CHARS for u in units):
            return f"units 的 smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"
    basis = request.get("fractionBasis")
    if basis is not None and basis not in ("mol", "wt"):
        return "fractionBasis 必須是 mol 或 wt"
    return _check_end_groups(request.get("endGroups"))


def _computation_error(e: Exception) -> tuple[int, dict]:
    """計算過程拋出的例外：輸入格式或數值不合法（TS 的 `throw new Error`）→ 400；資料表錯誤 → 500。"""
    from_tables = type(e).__name__ == "TableDataError" or isinstance(e, OSError)
    if from_tables:
        return 500, {"ok": False, "errors": [f"資料表或 SMARTS 錯誤：{e}"]}
    return 400, {"ok": False, "errors": [str(e) if isinstance(e, ValueError) else f"輸入格式不正確（{type(e).__name__}：{e}）"]}


def handle_free_volume(request: object) -> tuple[int, dict]:
    """使用者定義的經驗自由體積法 Vf = Vω × 經驗係數（任務 M05）。請求 {"smiles": "<重複單元或小分子 SMILES>", "units"?, "fractionBasis"?, "endGroups"?}
    （units 兩個以上＝Random 共聚物，按莫耳分率加權；wt% 先換成莫耳分率）。**不是書中的自由體積分率**。
    200：quantity＝Vf（cm³/mol，predicted）；缺基團：quantity 為 missing，附 components 與 message。SMILES 無法解析、空白、含多個分子、組成有問題：400。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    problem = _check_spec(request)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    mods, err = _import_core("free_volume", "vdw_source")
    if err is not None:
        return err
    (fv, vs) = mods
    spec = {k: request[k] for k in ("units", "fractionBasis", "endGroups") if request.get(k) is not None}
    try:
        # 任務 P8-9（D77）：凡德瓦體積 3D 優先、Vω 表退路
        result = vs.compute_free_volume(smiles, spec if spec else None)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if result["status"] == "missing":
        return 200, {"ok": True, "quantity": _q(None, FV_UNIT, fv.FREE_VOLUME_MODEL), "components": result["components"], "message": result["message"], "disclaimer": fv.FREE_VOLUME_DISCLAIMER}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    keys = ("polymer", "copolymer", "volume", "effectiveCoefficient", "components", "volumeSources")
    return 200, {"ok": True, "quantity": _q(result["vf"], FV_UNIT, result["model"]), **{k: result[k] for k in keys}, "disclaimer": fv.FREE_VOLUME_DISCLAIMER,
                 "methodNote": f"凡德瓦體積來源：{'、'.join(result['volumeSources'])}"}


def _check_composition(comp: object, name: str) -> str | None:
    if not isinstance(comp, dict) or not isinstance(comp.get("monomers"), list):
        return f"{name} 必須是含 monomers 陣列的物件"
    if len(comp["monomers"]) > MAX_LIST_ITEMS:
        return f"{name}.monomers 太多（上限 {MAX_LIST_ITEMS}）"
    for m in comp["monomers"]:
        if not isinstance(m, dict):
            return f"{name}.monomers 的每一項必須是物件"
        for key in ("name", "smiles"):
            if m.get(key) is not None and not isinstance(m[key], str):
                return f"{name}.monomers 的 {key} 必須是字串"
        if isinstance(m.get("smiles"), str) and len(m["smiles"]) > MAX_SMILES_CHARS:
            return f"{name}.monomers 的 smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"
        for key in ("amount", "packingK", "density", "densityTemperatureC"):
            if m.get(key) is not None and not _is_number(m[key]):
                return f"{name}.monomers 的 {key} 必須是有限數字"
    for key in ("mn", "referenceIndex"):
        if comp.get(key) is not None and not _is_number(comp[key]):
            return f"{name}.{key} 必須是有限數字"
    if comp.get("basis") is not None and comp["basis"] not in ("mol", "wt", "ratio"):
        return f"{name}.basis 必須是 mol、wt 或 ratio"
    return None


def _check_temperature(t: object, name: str) -> str | None:
    if not isinstance(t, dict) or not _is_number(t.get("value")) or t.get("unit") not in ("C", "K"):
        return f"{name} 必須是 {{value: 數字, unit: \"C\" 或 \"K\"}}"
    return None


def handle_relative_tg(request: object) -> tuple[int, dict]:
    """簡易 Tg 相對估算（任務 M05；Simha–Boyer 型，Bondi 型 FFV；參考趨勢）。請求 {"a": 組成, "b": 組成, "tgA"?: {value, unit}, "alphaOverride"?: 數字}，
    組成 ＝ {"monomers": [{name?, smiles?, amount?, packingK?, density?, densityTemperatureC?, homopolymerTg?}], "basis"?: "mol"|"wt"|"ratio", "referenceIndex"?, "mn"?}。
    200：quantity＝Tg_B（K）；B 是 k／Tg 表內的材料時直接用表內 Tg（literature）；缺 VW、缺莫耳體積、缺錨點時 quantity 為 missing（附原因）。
    輸入無效、基準不符、Vm 溫度不同：400（code 為 TS 的拒絕代碼）。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    for side in ("a", "b"):
        problem = _check_composition(request.get(side), side)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    if request.get("tgA") is not None:
        problem = _check_temperature(request["tgA"], "tgA")
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    if request.get("alphaOverride") is not None and not _is_number(request["alphaOverride"]):
        return 400, {"ok": False, "errors": ["alphaOverride 必須是有限數字"]}
    mods, err = _import_core("relative_tg")
    if err is not None:
        return err
    (rt,) = mods
    inp = {k: request[k] for k in ("a", "b", "tgA", "alphaOverride") if request.get(k) is not None}
    try:
        from moleform_core.vdw_source import relative_tg_volumes

        with relative_tg_volumes():  # 任務 P8-9（D77）：VvdW 用 3D ＞ Vω 表
            result = rt.relative_tg(inp)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result["status"] == "rejected":
        return 400, {"ok": False, "errors": [result["message"]], "code": result["code"]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    tg_b = result["tgB"]
    if tg_b["status"] == "ok":
        quantity = _q(tg_b["tgK"], TEMPERATURE_UNIT, rt.RELATIVE_TG_MODEL)
    elif tg_b["status"] == "table":
        quantity = _q(tg_b["tgK"], TEMPERATURE_UNIT, "使用者提供的 k／Tg 表（各材料的初始 Tg）", "literature")
    else:
        quantity = _q(None, TEMPERATURE_UNIT, rt.RELATIVE_TG_MODEL)
    keys = ("a", "b", "deltaF", "tgA", "tgB", "mnRatio", "fox", "missing", "warnings", "notes", "disclaimer", "confidence", "unifiedNote")
    return 200, {"ok": True, "quantity": quantity, "calculationStatus": result["status"], **{k: result[k] for k in keys}}


def _check_component_kind(c: object) -> str | None:
    """任務 P8-17：成分類型（選用）auto／small／oligomer。"""
    k = c.get("componentKind") if isinstance(c, dict) else None
    if k is not None and k not in ("auto", "small", "oligomer"):
        return "componentKind（成分類型，選用）必須是 auto、small 或 oligomer"
    return None


def handle_joback(request: object) -> tuple[int, dict]:
    """Joback 法的沸點 Tb 與熔點 Tf（任務 M05；小分子，基團加成估算）。請求 {"smiles": "<小分子 SMILES>"}。
    200：quantities＝tb、tf（K，predicted）；缺基團或含表 III 沒有 Tfi 的基團時對應的 quantity 為 missing；含連接點（*）：notApplicable。無法解析、空白、含多個分子：400。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    problem = _check_component_kind(request)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    mods, err = _import_core("joback", "component_kind")
    if err is not None:
        return err
    (jb, ck) = mods
    # 任務 P8-17（D77 補註）：多官能反應性單體／樹脂走寡聚物路徑：不用 Joback；熔點只有採用的文獻值才給，沸點不給
    kind = None
    if "*" not in smiles:
        try:
            kind = ck.classify(smiles, request.get("componentKind"))
        except Exception as e:  # noqa: BLE001
            return _computation_error(e)
        if kind["kind"] == "oligomer":
            mp = ck.literature(smiles, "melting_point")
            tf = _q(None, TEMPERATURE_UNIT, ck.OLIGOMER_LABEL) if mp is None else {**_q(mp["value"] + 273.15, TEMPERATURE_UNIT, f"文獻值：{mp['出處']}"), "status": "literature", **_mid("tf", "literature")}
            return 200, {"ok": True, "quantities": {"tb": _q(None, TEMPERATURE_UNIT, ck.OLIGOMER_LABEL), "tf": tf}, "componentKind": "oligomer", "kindReason": kind["reason"],
                         "tbReason": ck.NO_TB, "tfReason": None if mp is not None else ck.NO_TM, "disclaimer": jb.JOBACK_DISCLAIMER}
    kind_fields = {} if kind is None else {"componentKind": "small", "kindReason": kind["reason"]}
    try:
        result = jb.compute_joback(smiles)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    status = result["status"]
    if status == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    absent = {"tb": _q(None, TEMPERATURE_UNIT, jb.JOBACK_MODEL), "tf": _q(None, TEMPERATURE_UNIT, jb.JOBACK_MODEL)}
    if status == "not-applicable":
        return 200, {"ok": True, "quantities": absent, "notApplicable": True, "message": result["reason"], "disclaimer": jb.JOBACK_DISCLAIMER, **kind_fields}
    literature = _solvent_literature_temperatures(smiles)
    if status == "missing":
        quantities = {k: literature.get(k, v) for k, v in absent.items()}
        return 200, {"ok": True, "quantities": quantities, "groups": result["groups"], "missing": result["missing"], "disclaimer": jb.JOBACK_DISCLAIMER, **kind_fields,
                     **({"literature": sorted(literature)} if literature else {})}
    quantities = {"tb": {**_q(result["tbK"], TEMPERATURE_UNIT, jb.JOBACK_MODEL), **_mid("tb", "joback")}, "tf": {**_q(result["tfK"], TEMPERATURE_UNIT, jb.JOBACK_MODEL), **(_mid("tf", "joback") if result["tfK"] is not None else {})}}
    joback_values = dict(quantities)
    quantities.update(literature)
    keys = ("tbC", "tfC", "sumTb", "sumTf", "tfUnavailable", "groups", "sources")
    return 200, {"ok": True, "quantities": quantities, **{k: result[k] for k in keys}, "disclaimer": jb.JOBACK_DISCLAIMER, **kind_fields,
                 **({"literature": sorted(literature), "joback": {k: joback_values[k] for k in literature}} if literature else {})}


def _solvent_literature_temperatures(smiles: str) -> dict:
    """任務 P8-10（D72、D76）：溶劑資料表有沸點、熔點的文獻值時優先於 Joback（°C → K）。"""
    try:
        from moleform_core import solvents as sv
    except ImportError:
        return {}
    sid = sv.solvent_id_for_smiles(smiles)
    s = sv.get_solvent(sid) if sid else None
    out: dict = {}
    if s is None:
        return out
    for key, prop in (("tb", "boiling_point"), ("tf", "melting_point")):
        v = s.pick(prop)
        if v is None or v.unit != "°C":
            continue
        out[key] = {"value": v.value + 273.15, "unit": TEMPERATURE_UNIT, "source": f"文獻值：溶劑資料表：{v.source}；{v.source_detail}",
                    "status": "literature", "method": "literature", **_mid(key, "literature")}
    return out


def _mid(prop: str, key: str | None, size: str | None = None) -> dict:
    """任務 P8-20：引擎回傳的結果帶上所用方法的目錄 id（method_catalog；對不上時不帶，不猜）。回傳可直接併入 quantity 的小字典。"""
    if key is None:
        return {}
    from moleform_core import method_catalog as mc

    try:
        return {"methodId": mc.method_id(prop, key, size)}
    except KeyError:
        return {}


def _copolymer_density_fields(request: dict) -> dict:
    """任務 P8-30：共聚物的 ε、HSP 依體積分率合併，體積分率用各單元「當均聚物、成分密度那條路徑」的莫耳體積；
    那條路徑會看成分名稱（k 表）與使用者的堆積係數 k，所以共聚物請求可以帶 name、packingK（沒帶＝只走新方法）。只在單元數 ≥ 2 時帶進 spec。"""
    units = request.get("units")
    if not (isinstance(units, list) and len(units) > 1):
        return {}
    out: dict = {}
    if isinstance(request.get("name"), str) and request["name"].strip() != "":
        out["name"] = request["name"]
    k = request.get("packingK")
    if _is_number(k):
        out["packingK"] = k
    return out


def handle_dielectric(request: object) -> tuple[int, dict]:
    """介電常數 ε、折射率 n、莫耳折射 ΣR 與分子極化率 α（任務 M05；任務 P8-8 起依 D07、D08 補註）。
    請求 {"smiles": "<含 * 的重複單元或小分子 SMILES>", "units"?, "fractionBasis"?}（units 兩個以上＝共聚物）。
    200：quantities＝epsilon（書的式 11.8 算得出用書；算不出時小分子依序用實測值、Bouteloup 2019 片段式模型、描述值估算）、refractiveIndex（新方法；小分子有文獻值時用文獻值）、
    epsilonSecondary（式 11.7）、molarRefraction、alphaPrime、alpha（書，只作對照）；epsilonMethod 為 book／literature／bouteloup2019／newMethod、refractiveIndexMethod 為 literature／newMethod，
    epsilonNote／refractiveIndexNote 寫明方法與檢驗誤差。無法解析、空白、含多個分子：400。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    problem = _check_spec(request)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    mods, err = _import_core("dielectric", "method_resolve")
    if err is not None:
        return err
    de, mr = mods
    spec = {"smiles": smiles, **{k: request[k] for k in ("units", "fractionBasis") if request.get(k) is not None}, **_copolymer_density_fields(request)}

    try:
        both = de.compute_dielectric_refraction(smiles)  # 任務 P8-38：極化表與折射表各自選能保留最大基團的切點
        d, r = both["dielectric"], both["refraction"]
        if d["status"] == "invalid":
            return 400, {"ok": False, "errors": [d["message"]]}
        eps = mr.resolve_epsilon(spec)
        ri = mr.resolve_refractive_index(spec)
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(both):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    dm, rm = de.DIELECTRIC_MODEL, de.REFRACTION_MODEL
    size = "polymer" if ("*" in smiles or request.get("units")) else "small"
    book_ok = d["status"] == "ok"
    copolymer = request.get("units") is not None and len(request["units"]) > 1
    quantities = {
        "epsilon": {**{k: eps[k] for k in ("value", "unit", "source", "status")}, **(_mid("epsilon", eps["method"], size) if eps["value"] is not None else {})},
        "refractiveIndex": {**{k: ri[k] for k in ("value", "unit", "source", "status")}, **(_mid("refractive_index", "smallLiquid" if ri["source"] == mr.pm.SMALL_LIQUID_LABEL["refractive_index"] else ri["method"], size) if ri["value"] is not None else {})},
        "epsilonSecondary": _q(d["epsSecondary"] if book_ok and not copolymer else None, "", dm),
        "molarRefraction": _q(r["sumR"] if r["status"] == "ok" and not copolymer else None, "cm³/mol", rm),
        "alphaPrime": _q(r["alphaPrimeA3"] if r["status"] == "ok" and not copolymer else None, POLARIZABILITY_VOLUME_UNIT, rm),
        "alpha": _q(r["alphaSI"] if r["status"] == "ok" and not copolymer else None, POLARIZABILITY_SI_UNIT, rm),
    }
    body = {
        "ok": True, "quantities": quantities, "dielectric": d, "refraction": r,
        "epsilonMethod": eps["method"], "epsilonFromBookOrLiterature": _eps_from_book_or_literature(eps), "epsilonNote": eps.get("note", ""), "refractiveIndexMethod": ri["method"], "refractiveIndexNote": ri.get("note", ""),
        "disclaimer": de.DIELECTRIC_DISCLAIMER,
    }  # fmt: skip
    if eps["value"] is None:
        body["epsilonReason"] = eps.get("reason")
    if d["status"] == "unsupported":
        body["notApplicableBook"] = True
    if "bookWriting" in both:
        body["bookWriting"] = both["bookWriting"]
    return 200, body


def handle_tpsa_logp(request: object) -> tuple[int, dict]:
    """TPSA 與 Crippen LogP（任務 M05；RDKit 描述子，TPSA 只計 N、O）。請求 {"smiles": "<小分子或含 * 的重複單元 SMILES>"}。
    含 * 的單元：連接點換成甲基再計算，capped = true 並附備註。200：quantities＝tpsa（Å²）、logP（無單位）。無法解析、空白、含多個分子、只有連接點：400。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    mods, err = _import_core("tpsa_logp")
    if err is not None:
        return err
    (tl,) = mods
    try:
        result = tl.compute_tpsa_logp(smiles)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    quantities = {
        "tpsa": _q(result["tpsa"], AREA_UNIT, result["models"]["tpsa"]),
        "logP": _q(result["logP"], "", result["models"]["logP"]),
    }
    return 200, {
        "ok": True,
        "quantities": quantities,
        "capped": result["capped"],
        "computedSmiles": result["computedSmiles"],
        "note": result["note"],
        "disclaimer": tl.TPSA_LOGP_DISCLAIMER,
    }


def _check_wt_map(value: object, name: str, ids: set[str]) -> str | None:
    if not isinstance(value, dict):
        return f"{name} 必須是物件（成分 id → 數字或 null）"
    for k, v in value.items():
        if k not in ids:
            return f"{name} 有不認得的成分 id：{k}"
        if v is not None and not _is_number(v):
            return f"{name}.{k} 必須是有限數字或 null"
    return None


def _check_tg_fallback_inputs(c: dict) -> str | None:
    """任務 P8-3：成分的堆積係數 k 與參考聚合物 A（Bondi FFV 相對 Tg 的備援輸入）的型別檢查。"""
    k = c.get("packingK")
    if k is not None and not (_is_number(k) and 0 < k < 1):
        return "packingK（堆積係數 k，選用）必須是 0 與 1 之間的數字"
    # 任務 P8-5：使用者逐成分選的 Tg 算法（選用）；沒有時維持既有順序
    choice = c.get("tgChoice")
    if choice is not None and choice not in ("simple", "relative"):
        return "tgChoice（Tg 算法，選用）必須是 simple（簡易）或 relative（相對 Tg 法）"
    ref = c.get("referencePolymer")
    if ref is None:
        return None
    if not isinstance(ref, dict):
        return "referencePolymer 必須是物件 {tableId?, name?, smiles?, tgC?, packingK?}"
    # 任務 P8-4：從 k／Tg 表選的參考材料 A（id 必須在表內）
    tid = ref.get("tableId")
    if tid is not None and not (isinstance(tid, str) and 0 < len(tid) <= 32):
        return "referencePolymer.tableId 必須是 k／Tg 表內的 id（文字）"
    for key in ("name", "smiles"):
        if ref.get(key) is not None and not (isinstance(ref[key], str) and len(ref[key]) <= MAX_SMILES_CHARS):
            return f"referencePolymer.{key} 必須是文字（上限 {MAX_SMILES_CHARS} 字元）"
    if ref.get("tgC") is not None and not (_is_number(ref["tgC"]) and ref["tgC"] > -273.15):
        return "referencePolymer.tgC（參考聚合物 A 的 Tg，°C）必須是高於絕對零度的數字"
    rk = ref.get("packingK")
    if rk is not None and not (_is_number(rk) and 0 < rk < 1):
        return "referencePolymer.packingK（參考聚合物 A 的堆積係數 k）必須是 0 與 1 之間的數字"
    return None


def handle_tg_mixing(request: object) -> tuple[int, dict]:
    """成分 Tg（Fox–Flory）與配方未固化 Tg（Fox 式；參考趨勢）（任務 M05）。**不含配方換算與分子量**（formulation/compute、molecularWeight 留在 TypeScript，039a）：
    由呼叫端傳入已算好的各成分質量百分比 wtPct 與 Mn mn。請求 {"components": [{id, name, category, canonicalSmiles, polymer?, volatileFlag?}] (Solid 區),
    "wtPct": {id: 數字|null}（null＝配方換算失敗，errors 為訊息）, "mn": {id: 數字|null}, "errors"?: [字串]}。
    200：quantity＝完整配方的混合 Tg（K，predicted）；不完整時 quantity 為 missing，附部分混合值 partial。成分格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    comps = request.get("components")
    if not isinstance(comps, list) or len(comps) > MAX_LIST_ITEMS:
        return 400, {"ok": False, "errors": [f"components 必須是陣列（上限 {MAX_LIST_ITEMS} 項）"]}
    for c in comps:
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) for k in ("id", "name", "category", "canonicalSmiles")):
            return 400, {"ok": False, "errors": ["components 的每一項需要字串欄位 id、name、category、canonicalSmiles"]}
        if len(c["canonicalSmiles"]) > MAX_SMILES_CHARS:
            return 400, {"ok": False, "errors": [f"canonicalSmiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
        if c.get("polymer") is not None:
            if not isinstance(c["polymer"], dict):
                return 400, {"ok": False, "errors": ["polymer 必須是物件"]}
            problem = _check_spec(c["polymer"])
            if problem is not None:
                return 400, {"ok": False, "errors": [problem]}
        problem = _check_tg_fallback_inputs(c) or _check_component_kind(c)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    ids = {c["id"] for c in comps}
    if len(ids) != len(comps):
        return 400, {"ok": False, "errors": ["components 的 id 不可重複"]}
    wt = request.get("wtPct")
    if wt is not None:
        problem = _check_wt_map(wt, "wtPct", ids)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    problem = _check_wt_map(request.get("mn", {}), "mn", ids)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    errors = request.get("errors")
    if errors is not None and not (isinstance(errors, list) and all(isinstance(m, str) for m in errors)):
        return 400, {"ok": False, "errors": ["errors 必須是字串陣列"]}
    mods, err = _import_core("tg_mixing", "component_tg")
    if err is not None:
        return err
    (tm, ctg) = mods
    for c in comps:
        tid = c["referencePolymer"].get("tableId") if isinstance(c.get("referencePolymer"), dict) else None
        if tid is not None and ctg.find_k_row_by_id(tid) is None:
            return 400, {"ok": False, "errors": [f"referencePolymer.tableId 不在 k／Tg 表內：{tid}"]}
    try:
        # 任務 P8-4：成分 Tg 依序為 k／Tg 表的值 ＞ 相對 Tg 法（有參考材料 A）＞ 書的基團加成（component_tg.resolve_component_tg）
        # bookOnly（選用）：只用書的基團加成（實測比對腳本用；表內 Tg 不是預測值，不拿來比對，D61）
        if request.get("bookOnly") is True:
            result = tm.compute_formulation_tg(comps, wt, request.get("mn", {}), error_messages=errors)
        else:
            result = ctg.compute_panel_tg(comps, wt, request.get("mn", {}), error_messages=errors)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    quantity = _q(result["tgK"], TEMPERATURE_UNIT, result["model"])
    extra = _fox_uncertainty(result)
    if extra.get("uncertainty") and quantity["value"] is not None:
        quantity["uncertainty"] = extra["uncertainty"]
    return 200, {"ok": True, "quantity": quantity, **extra, **{k: result[k] for k in ("status", "confidence", "tgC", "components", "notCounted", "missing", "partial", "excluded", "messages", "notes", "componentSources", "unaccounted", "unaccountedWtPct", "belowOnly") if k in result}}


def _fox_uncertainty(result: dict) -> dict:
    """任務 P8-10：Fox 混合 Tg 的預估誤差（tg_mixing.fox_uncertainty）；配方不完整時不給。"""
    from moleform_core.tg_mixing import fox_uncertainty

    if result.get("status") != "complete" or result.get("tgK") is None:
        return {}
    return fox_uncertainty(result.get("components", []), result["tgK"])


def handle_tg_flory_fit(request: object) -> tuple[int, dict]:
    """Fox–Flory 的線性回歸 Tg = Tg∞ − K/Mn（任務 M05）。請求 {"points": [{"mn": 數字, "tgK": 數字}]}（至少 2 點，Mn 與 Tg 須大於 0，Mn 不可全相同）。
    200：quantities＝tgInf（K）、k（K·g/mol），另附標準誤差、R²、殘差（status = "fitted"）。輸入無效：400。"""
    if not isinstance(request, dict) or not isinstance(request.get("points"), list):
        return 400, {"ok": False, "errors": ["請求需要陣列欄位 points"]}
    pts = request["points"]
    if len(pts) > MAX_LIST_ITEMS or not all(isinstance(p, dict) and _is_number(p.get("mn")) and _is_number(p.get("tgK")) for p in pts):
        return 400, {"ok": False, "errors": [f"points 必須是 {{mn, tgK}} 數字物件的陣列（上限 {MAX_LIST_ITEMS} 點）"]}
    mods, err = _import_core("tg_fit")
    if err is not None:
        return err
    (tf,) = mods
    try:
        fit = tf.fit_flory([{"mn": p["mn"], "tgK": p["tgK"]} for p in pts])
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    source = "Fox–Flory：Tg = 無限分子量 Tg − K/Mn（van Krevelen 式 6.10）；普通最小二乘（x = 1/Mn）"
    quantities = {
        "tgInf": _q(fit["tgInfK"], TEMPERATURE_UNIT, source, "fitted"),
        "k": _q(fit["k"], "K·g/mol", source, "fitted"),
    }
    # 兩點時沒有自由度，標準誤差是 NaN（JSON 不能表示）：以 null 回報
    body = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in fit.items() if k not in ("tgInfK", "k")}
    return 200, {"ok": True, "quantities": quantities, **body}


def _check_crosslink_components(comps: object) -> str | None:
    if not isinstance(comps, list) or len(comps) > MAX_LIST_ITEMS:
        return f"components 必須是陣列（上限 {MAX_LIST_ITEMS} 項）"
    for c in comps:
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) for k in ("id", "name", "category", "canonicalSmiles")):
            return "components 的每一項需要字串欄位 id、name、category、canonicalSmiles"
        if len(c["canonicalSmiles"]) > MAX_SMILES_CHARS:
            return f"canonicalSmiles 太長（上限 {MAX_SMILES_CHARS} 字元）"
        if c.get("molarMass") is not None and not _is_number(c["molarMass"]):
            return "molarMass 必須是有限數字"
        if c.get("massRel") is not None and not (_is_number(c["massRel"]) and c["massRel"] >= 0):
            return "massRel（相對質量，催化劑用量修正用）必須是 0 以上的有限數字"
        if c.get("polymer") is not None:
            if not isinstance(c["polymer"], dict):
                return "polymer 必須是物件"
            problem = _check_spec(c["polymer"])
            if problem is not None:
                return problem
    return None


def handle_crosslink_analyze(request: object) -> tuple[int, dict]:
    """交聯第 0 層（任務 M05）：官能基辨識、配對、網路判定、催化劑與溫度、審核狀態（可信度「直接計算」）。
    請求 {"components": [{id, name, category, canonicalSmiles, polymer?, molarMass?, massRel?}], "cureTempC"?: 硬化溫度（°C）, "cureTimeMin"?: 硬化時間（分鐘，可為小數，預設 60；任務 P8-45 起介面以秒輸入再換算）}（molarMass＝小分子的每分子質量，由呼叫端傳入；只接 SMILES，D03）。
    任務 P8-21：催化劑依結構判斷，每個配對依 cureTempC（沒給＝未設定）判定會不會反應，寫在 pairs[].judgement 與 reactionJudgement。
    任務 P8-44：換算過的起始溫度附 ± 30 °C（未加催化劑）或 ± 20 °C（加催化劑）、另附反應達 95 % 的溫度；環氧＋酚未加催化劑依鄰位被取代的酚 OH 比例修正；
    "dscOnset"?: {ruleId?, onsetC（30–400 °C）, rateKMin（0.5–50 °C/min）, onsetC2?, rateKMin2?} 是使用者填的實測 DSC 起始溫度，取代該反應表中的起始溫度（± 10 °C）；
    任務 P8-45：onsetC2、rateKMin2（第二組，選填，要一起給）→ 以 Kissinger–Akahira–Sunose 算活化能，取代表中活化能（檢查不符就用表中的，原因在 onsetEstimate.kas.reason）。
    任務 P8-39：起始溫度依 cureTimeMin 換成恆溫的值（附 ± 15 °C，P8-44 起改）；massRel（成分的相對質量，同一基準）供環氧＋酚、環氧＋酸酐依催化劑用量修正，缺了就不修正。
    200：verdict、pairs、components、markedAtoms、warnings、pendingReview 等（成分的結構問題記在 warnings，不是錯誤）。成分格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    problem = _check_crosslink_components(request.get("components"))
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    temp = request.get("cureTempC")
    if temp is not None and not (_is_number(temp) and temp > -273.15):
        return 400, {"ok": False, "errors": ["cureTempC（硬化溫度，°C）必須是高於 −273.15 的有限數字"]}
    time_min = request.get("cureTimeMin")
    if time_min is not None and not (_is_number(time_min) and 0 < time_min <= 100000):
        return 400, {"ok": False, "errors": ["cureTimeMin（硬化時間，分鐘）必須是大於 0 的有限數字"]}
    dsc = request.get("dscOnset")
    if dsc is not None:
        # 任務 P8-44 B5：使用者填的實測 DSC 起始溫度（選填）；{ruleId?, onsetC, rateKMin}
        if not isinstance(dsc, dict) or (dsc.get("ruleId") is not None and not isinstance(dsc.get("ruleId"), str)):
            return 400, {"ok": False, "errors": ["dscOnset 必須是 {ruleId?, onsetC, rateKMin} 物件"]}
        from moleform_core import catalyst_check as _cc

        bad = _cc.valid_user_dsc(dsc)
        if bad is not None:
            return 400, {"ok": False, "errors": [bad]}
    mods, err = _import_core("crosslink")
    if err is not None:
        return err
    (cl,) = mods
    try:
        result = cl.analyze_crosslink(
            request["components"],
            cure_temp_c=None if temp is None else float(temp),
            **({} if time_min is None else {"cure_time_min": float(time_min)}),
            **({} if dsc is None else {"user_dsc": {"ruleId": dsc.get("ruleId"), "onsetC": float(dsc["onsetC"]), "rateKMin": float(dsc["rateKMin"]),
                                                    **({"onsetC2": float(dsc["onsetC2"]), "rateKMin2": float(dsc["rateKMin2"])} if dsc.get("onsetC2") is not None else {})}}),
        )
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def _check_setup(setup: object) -> str | None:
    if not isinstance(setup, dict) or not isinstance(setup.get("components"), list) or len(setup["components"]) > MAX_LIST_ITEMS:
        return f"setup 必須是含 components 陣列的物件（上限 {MAX_LIST_ITEMS} 項）"
    for key in ("nameA", "nameB"):
        if not isinstance(setup.get(key), str):
            return f"setup.{key} 必須是字串"
    if not _is_number(setup.get("totalMass")):
        return "setup.totalMass 必須是有限數字"
    for c in setup["components"]:
        if not isinstance(c, dict) or c.get("side") not in ("A", "B") or not all(_is_number(c.get(k)) for k in ("mass", "molarMass", "groupsPerMolecule")):
            return "setup.components 的每一項需要 side（A 或 B）與數字欄位 mass、molarMass、groupsPerMolecule"
        d = c.get("distribution")
        if d is not None and not (isinstance(d, dict) and all(_is_number(d.get(k)) for k in ("mw", "mn", "mUnit", "groupsPerUnit"))):
            return "distribution 需要數字欄位 mw、mn、mUnit、groupsPerUnit"
    return None


def _layer1_common(request: object, need_q: bool = True):
    if not isinstance(request, dict):
        return None, (400, {"ok": False, "errors": ["請求需要 JSON 物件"]})
    problem = _check_setup(request.get("setup"))
    if problem is not None:
        return None, (400, {"ok": False, "errors": [problem]})
    if need_q and not (_is_number(request.get("conversion")) and 0 <= request["conversion"] <= 1):
        return None, (400, {"ok": False, "errors": ["conversion（限量官能基轉化率）必須是 0 到 1 的數字"]})
    mods, err = _import_core("layer1")
    if err is not None:
        return None, err
    return mods[0], None


def handle_crosslink_layer1(request: object) -> tuple[int, dict]:
    """交聯第 1 層（任務 M05）：官能基比、過量、理論最大成鍵數、凝膠點、溶膠分率、交聯密度、Mc、殘留官能基（Miller–Macosko；理想模型）。
    請求 {"setup": {nameA, nameB, totalMass, components: [{id, name, side, isPolymer, mass, molarMass, groupsPerMolecule, isCopolymer?, distribution?}]},
    "conversion": 0–1, "stoichiometric"?: true（另算理論配比後的結果）}。200：result（與 TS 同欄位）。官能基或質量為 0：400。"""
    l1, err = _layer1_common(request)
    if err is not None:
        return err
    assert isinstance(request, dict)
    try:
        result = l1.compute_layer1(request["setup"], request["conversion"])
        stoich = None
        if request.get("stoichiometric") is True:
            adjusted = l1.stoichiometric_setup(request["setup"])
            stoich = None if adjusted is None else {"setup": adjusted, "result": l1.compute_layer1(adjusted, request["conversion"])}
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result is None:
        return 400, {"ok": False, "errors": ["官能基總量或固體總質量不是正數，無法計算第 1 層"]}
    if not _json_safe(result) or not _json_safe(stoich):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    quantities = {
        "ratioBToA": _q(result["ratioBToA"], "", l1.LAYER1_DIRECT_MODEL_NAME),
        "gelConversion": _q(result["gelConversion"], "", l1.LAYER1_MODEL_NAME),
        "solFraction": _q(result["solFraction"], "", l1.LAYER1_MODEL_NAME),
        "effectiveChains": _q(result["effectiveChainsMolPerKg"], "mol/kg", l1.LAYER1_MODEL_NAME),
        "mc": _q(result["mcGPerMol"], MASS_UNIT, l1.LAYER1_MODEL_NAME),
    }
    return 200, {"ok": True, "quantities": quantities, "result": result, "stoichiometric": stoich}


def handle_crosslink_layer1_scan(request: object) -> tuple[int, dict]:
    """交聯第 1 層的比例掃描（任務 M05；參考趨勢）。請求 {"setup", "conversion", "option": {"property", "direction"}, "settings"?: {min, max, points}}。
    property 是 crosslinkDensity、networkMolecules、mc、gelConversion、residualA、residualB、residualTotal 之一，direction 是 max 或 min。200：points、bestIndex、currentRatio、bestSetup。"""
    l1, err = _layer1_common(request)
    if err is not None:
        return err
    assert isinstance(request, dict)
    option = request.get("option")
    if not (isinstance(option, dict) and option.get("direction") in ("max", "min") and any(o["property"] == option.get("property") for o in l1.SCAN_OPTIONS)):
        return 400, {"ok": False, "errors": ["option 需要 property（掃描物性）與 direction（max 或 min）"]}
    settings = request.get("settings")
    if settings is not None:
        if not isinstance(settings, dict):
            return 400, {"ok": False, "errors": ["settings 必須是 {min, max, points}"]}
        problem = l1.check_scan_settings(settings) if all(k in settings for k in ("min", "max", "points")) else "settings 需要 min、max、points"
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    try:
        scan = l1.scan_ratio(request["setup"], request["conversion"], option, settings)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if scan is None:
        return 400, {"ok": False, "errors": ["官能基總量不是正數，無法掃描"]}
    if not _json_safe(scan):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, "disclaimer": l1.SCAN_DISCLAIMER, "model": l1.SCAN_MODEL_NAME, **scan}


def handle_crosslink_layer1_at_ratios(request: object) -> tuple[int, dict]:
    """指定當量比（N_B／N_A）的配方（任務 P8-31 優化頁 C 的「當量比」調整項）：{"setup", "ratios": [數字…（最多 501 個，每個 > 0）]}。
    200：currentRatio、setups（與 ratios 同順序：group_b 側所有成分的質量乘同一個係數後的配方，也就是 scan_ratio 每個點用的 setup_at_ratio）。官能基總量不是正數：400。"""
    l1, err = _layer1_common(request, need_q=False)
    if err is not None:
        return err
    assert isinstance(request, dict)
    ratios = request.get("ratios")
    if not (isinstance(ratios, list) and 1 <= len(ratios) <= 501 and all(_is_number(r) and r > 0 for r in ratios)):
        return 400, {"ok": False, "errors": ["ratios 必須是 1 到 501 個大於 0 的數字"]}
    try:
        totals = l1.group_totals(request["setup"])
        if not (totals["nA"] > 0) or not (totals["nB"] > 0):
            return 400, {"ok": False, "errors": ["官能基總量不是正數，無法調整當量比"]}
        setups = [l1.setup_at_ratio(request["setup"], r) for r in ratios]
        current = totals["nB"] / totals["nA"]
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(setups):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, "currentRatio": current, "setups": setups}


def handle_crosslink_prepare(request: object) -> tuple[int, dict]:
    """由第 0 層結果與配方換算結果整理第 1 層的輸入（任務 M05）。**不含配方換算**（留在 TypeScript，039a）：由呼叫端傳入 Solid 區成分與已算好的質量百分比。
    請求 {"result": <crosslink/analyze 的回應>, "solid": {"unit": "wt"|"g"|…, "components": [{id, name, canonicalSmiles, amount, isResin?}]}, "wtPct": {id: 數字|null}|null}。
    200：ok = true 時附 setup、ruleId、items、masses；第 1 層不支援的情況（多規則、缺資料…）ok = false 並附 reason（不是 HTTP 錯誤）。格式不合：400。"""
    if not isinstance(request, dict) or not isinstance(request.get("result"), dict):
        return 400, {"ok": False, "errors": ["請求需要物件欄位 result（交聯第 0 層的結果）"]}
    result = request["result"]
    if not (isinstance(result.get("pairs"), list) and isinstance(result.get("components"), list)):
        return 400, {"ok": False, "errors": ["result 需要 pairs 與 components 陣列"]}
    solid = request.get("solid")
    if not (isinstance(solid, dict) and isinstance(solid.get("unit"), str) and isinstance(solid.get("components"), list)):
        return 400, {"ok": False, "errors": ["solid 需要字串 unit 與 components 陣列"]}
    if len(solid["components"]) > MAX_LIST_ITEMS or not all(
        isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("id", "name", "canonicalSmiles")) and _is_number(c.get("amount")) for c in solid["components"]
    ):
        return 400, {"ok": False, "errors": ["solid.components 的每一項需要字串 id、name、canonicalSmiles 與數字 amount"]}
    ids = {c["id"] for c in solid["components"]}
    wt = request.get("wtPct")
    if wt is not None:
        problem = _check_wt_map(wt, "wtPct", ids)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    mods, err = _import_core("layer1")
    if err is not None:
        return err
    (l1,) = mods
    try:
        prep = l1.prepare_layer1(result, solid["components"], solid["unit"], wt)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(prep):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    if not prep["ok"]:
        return 200, {"ok": False, "supported": False, "reason": prep["reason"]}
    return 200, {"ok": True, "supported": True, **{k: prep[k] for k in ("setup", "ruleId", "ruleIds", "solidUnit", "items", "masses") if k in prep}}


def handle_crosslink_cure(request: object) -> tuple[int, dict]:
    """交聯第 2 層：固化預測（任務 P7-3；PLAN 7.4、7.5、7.7）。Tg,0（未交聯 Tg 估計）、Tg∞（式 6.13，兩個書中 K 值各算一次，輸出範圍）、
    式 6.14 對照（取不到 x_crl 時回報原因）、固化後 Tg 表、完全固化最低溫度、指定硬化溫度下的最大轉化率、Tg∞ 高於成分 Td,1/2 的警示。
    任務 P7-4 起加入 temperatureRanges（7.2：第 0 層命中規則的文獻溫度範圍，只顯示規則表的值，支援與否都列）與 shrinkage（7.6：固化收縮表，缺值反應列出、環氧開環沿用標「詮釋」）。
    請求 {"result": <crosslink/analyze 的回應>, "solid": {"unit", "components": [{id, name, category, canonicalSmiles, amount, polymer?, volatileFlag?, isResin?, density?（g/cm³，選用，只供固化收縮的混合密度；介面不送）}]},
    "wtPct": {id: 數字|null}|null, "mn": {id: 數字|null}, "cureTempC"?: 硬化溫度（°C）, "conversions"?: [0–1]（預設 0.5、0.8、0.9、1.0）, "tdLevel"?: 99／98／95／90／50（任務 P8-40，Tg∞ 與成分 TdX 比較用；沒給＝95）}。
    200：第 1 層不支援的體系 supported = false 並附同一個原因（不是 HTTP 錯誤）；支援時各項分別為 predicted 或 missing（附原因）。格式不合：400。"""
    if not isinstance(request, dict) or not isinstance(request.get("result"), dict):
        return 400, {"ok": False, "errors": ["請求需要物件欄位 result（交聯第 0 層的結果）"]}
    result = request["result"]
    if not (isinstance(result.get("pairs"), list) and isinstance(result.get("components"), list)):
        return 400, {"ok": False, "errors": ["result 需要 pairs 與 components 陣列"]}
    solid = request.get("solid")
    if not (isinstance(solid, dict) and isinstance(solid.get("unit"), str) and isinstance(solid.get("components"), list) and len(solid["components"]) <= MAX_LIST_ITEMS):
        return 400, {"ok": False, "errors": [f"solid 需要字串 unit 與 components 陣列（上限 {MAX_LIST_ITEMS} 項）"]}
    for c in solid["components"]:
        if not (isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("id", "name", "category", "canonicalSmiles")) and _is_number(c.get("amount"))):
            return 400, {"ok": False, "errors": ["solid.components 的每一項需要字串 id、name、category、canonicalSmiles 與數字 amount"]}
        if len(c["canonicalSmiles"]) > MAX_SMILES_CHARS:
            return 400, {"ok": False, "errors": [f"canonicalSmiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
        if c.get("polymer") is not None:
            if not isinstance(c["polymer"], dict):
                return 400, {"ok": False, "errors": ["polymer 必須是物件"]}
            problem = _check_spec(c["polymer"])
            if problem is not None:
                return 400, {"ok": False, "errors": [problem]}
        if c.get("density") is not None and not (_is_number(c["density"]) and c["density"] > 0):
            return 400, {"ok": False, "errors": ["density（g/cm³，選用）必須是大於 0 的有限數字"]}
        if c.get("userDensity") is not None and not (_is_number(c["userDensity"]) and c["userDensity"] > 0):
            return 400, {"ok": False, "errors": ["userDensity（使用者輸入的密度，g/cm³，選用）必須是大於 0 的有限數字"]}
        if c.get("userDensitySource") is not None and not (isinstance(c["userDensitySource"], str) and len(c["userDensitySource"]) <= 500):
            return 400, {"ok": False, "errors": ["userDensitySource（密度來源）必須是不超過 500 字的文字"]}
        if c.get("packingK") is not None and not (_is_number(c["packingK"]) and 0 < c["packingK"] < 1):
            return 400, {"ok": False, "errors": ["packingK（使用者輸入的堆積係數 k，選用）必須是 0 與 1 之間的數字"]}
        # 任務 P8-5：Tg 算法（tgChoice）與參考材料 A，只用於未交聯 Tg,0（與配方面板同一套檢查）
        problem = _check_tg_fallback_inputs(c) or _check_component_kind(c)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    ids = {c["id"] for c in solid["components"]}
    if len(ids) != len(solid["components"]):
        return 400, {"ok": False, "errors": ["solid.components 的 id 不可重複"]}
    wt = request.get("wtPct")
    if wt is not None:
        problem = _check_wt_map(wt, "wtPct", ids)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
    mn = request.get("mn", {})
    problem = _check_wt_map(mn, "mn", ids)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    temp = request.get("cureTempC")
    if temp is not None and not (_is_number(temp) and -273.15 < temp <= 2000):
        return 400, {"ok": False, "errors": ["cureTempC（硬化溫度，°C）必須是高於 −273.15 的有限數字"]}
    conversions = request.get("conversions")
    if conversions is not None and not (isinstance(conversions, list) and 0 < len(conversions) <= 20 and all(_is_number(x) and 0 <= x <= 1 for x in conversions)):
        return 400, {"ok": False, "errors": ["conversions 必須是由 0 到 1 的數字組成的陣列（最多 20 個）"]}
    mods, err = _import_core("cure_prediction", "td")
    if err is not None:
        return err
    (cp, td_mod) = mods
    try:
        td_level = td_mod.check_level(request["tdLevel"]) if request.get("tdLevel") is not None else td_mod.DEFAULT_TD_LEVEL
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    try:
        out = cp.compute_cure_prediction(result, solid, wt, mn, temp, tuple(conversions) if conversions is not None else cp.DEFAULT_CONVERSIONS, td_level=td_level)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(out):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    if not out["supported"]:
        return 200, {"ok": True, "supported": False, "reason": out["reason"], "temperatureRanges": out["temperatureRanges"], "tdCured": out.get("tdCured"), "kinetics": out.get("kinetics")}
    tg0, m_crl, tg_inf = out["tg0"], out["mCrl"], out["tgInf"]
    quantities = {
        "tg0": _q(tg0.get("tgK"), TEMPERATURE_UNIT, out["models"]["tg0"]),
        "mCrl": _q(m_crl.get("value"), MASS_UNIT, cp.TG_INF_MODEL),
        "tgInfLow": _q(tg_inf["low"]["tgK"] if tg_inf["status"] == "predicted" else None, TEMPERATURE_UNIT, cp.K_CRL_SOURCES["low"]),
        "tgInfHigh": _q(tg_inf["high"]["tgK"] if tg_inf["status"] == "predicted" else None, TEMPERATURE_UNIT, cp.K_CRL_SOURCES["high"]),
    }
    # 任務 P8-10：Tg,0 與 Tg∞ 的預估誤差由成分 Tg 傳遞（Tg∞ ＝ Tg,0 ＋ K/M_crl，M_crl 為直接計算，誤差同 Tg,0）
    if tg0.get("uncertainty"):
        if quantities["tg0"]["value"] is not None:
            quantities["tg0"]["uncertainty"] = tg0["uncertainty"]
    if tg_inf.get("uncertainty"):  # 任務 P8-53：完全固化 Tg 的 ± 取自實際採用的網路基準
        for k in ("tgInfLow", "tgInfHigh"):
            if quantities[k]["value"] is not None:
                quantities[k]["uncertainty"] = tg_inf["uncertainty"]
    return 200, {"ok": True, "supported": True, "quantities": quantities, **out}


def _mixing_envelope(result: dict, model: str, note: str, quantities: dict) -> tuple[int, dict]:
    """混合端點共用的回應：統一備註＋各端點備註；缺值時 quantities 內各值為 missing。"""
    from moleform_core.tg_mixing import UNIFIED_NOTE

    body = {k: v for k, v in result.items() if k not in ("model", "note")}
    return 200, {"ok": True, "quantities": quantities, **body, "model": model, "note": note, "disclaimer": UNIFIED_NOTE}


def handle_mixture_density(request: object) -> tuple[int, dict]:
    """混合密度（任務 P6A）：理想體積加成 1/ρ_mix = Σ(w_i/ρ_i)。請求 {"components": [{"name"?, "w": 質量分率, "density"?: g/cm³, "smiles"?: 含 * 的單元,
    "units"?/"fractionBasis"?: 共聚物各單元, "userDensity"?, "packingK"?}]}；成分密度順序見 `component_density.py`（任務 P8-3）。
    任一成分缺密度 → HTTP 200、status = "missing"、列出 missing，不猜值。格式不合：400。尚未接到介面。"""
    if not isinstance(request, dict) or not isinstance(request.get("components"), list):
        return 400, {"ok": False, "errors": ["請求需要陣列欄位 components"]}
    mods, err = _import_core("mixing")
    if err is not None:
        return err
    (mx,) = mods
    try:
        result = mx.compute_mixture_density(request["components"])
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    quantities = {"density": _q(result.get("density"), DENSITY_UNIT, mx.DENSITY_MODEL)}
    if result.get("uncertainty") and quantities["density"]["value"] is not None:
        quantities["density"]["uncertainty"] = result["uncertainty"]
    return _mixing_envelope(result, mx.DENSITY_MODEL, mx.DENSITY_NOTE, quantities)


def handle_mixture_dielectric(request: object) -> tuple[int, dict]:
    """混合介電常數（任務 P6A）：Wiener 上界／下界與 Lichtenecker 估計值。請求 {"basis"?: "volume"|"mass", "components": [{"name"?, "phi"|"w", "epsilon"?, "smiles"?, "density"?}]}。
    缺任一成分的 ε（mass 時含密度）→ HTTP 200、status = "missing"、列出 missing。格式不合：400。尚未接到介面。"""
    if not isinstance(request, dict) or not isinstance(request.get("components"), list):
        return 400, {"ok": False, "errors": ["請求需要陣列欄位 components"]}
    mods, err = _import_core("mixing")
    if err is not None:
        return err
    (mx,) = mods
    try:
        result = mx.compute_mixture_dielectric(request["components"], request.get("basis", "volume"))
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    quantities = {
        "wienerUpper": _q(result.get("wienerUpper"), "", mx.DIELECTRIC_MODEL),
        "wienerLower": _q(result.get("wienerLower"), "", mx.DIELECTRIC_MODEL),
        "lichtenecker": _q(result.get("lichtenecker"), "", mx.DIELECTRIC_MODEL),
    }
    if result.get("uncertainty") and quantities["lichtenecker"]["value"] is not None:
        quantities["lichtenecker"]["uncertainty"] = result["uncertainty"]
    return _mixing_envelope(result, mx.DIELECTRIC_MODEL, mx.DIELECTRIC_NOTE, quantities)


def handle_copolymer_scan(request: object) -> tuple[int, dict]:
    """共聚比例掃描（任務 P6A）。請求 {"unitA": "<含 * 的重複單元>", "unitB": "...", "grid"?: [單元 A 的莫耳分率 0–1]}（預設 0 到 1 每 0.1）。
    每列 {x, tg, density, epsilon, freeVolume}，每格為「值、單位、來源、狀態」；缺基團的格子 status = "missing"（附 reason），其餘照出。單元結構不合：400。尚未接到介面。"""
    if not isinstance(request, dict) or not isinstance(request.get("unitA"), str) or not isinstance(request.get("unitB"), str):
        return 400, {"ok": False, "errors": ["請求需要字串欄位 unitA、unitB"]}
    if len(request["unitA"]) > MAX_SMILES_CHARS or len(request["unitB"]) > MAX_SMILES_CHARS:
        return 400, {"ok": False, "errors": [f"smiles 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
    mods, err = _import_core("mixing", "tg", "vm", "dielectric", "free_volume")
    if err is not None:
        return err
    mx, tg, vm, de, fv = mods
    try:
        result = mx.compute_copolymer_scan(request["unitA"], request["unitB"], request.get("grid"))
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    cols = {
        "tg": (TG_UNIT, mx.SCAN_MODEL),
        "density": (DENSITY_UNIT, vm.MOLAR_VOLUME_MODEL),
        "epsilon": ("", de.DIELECTRIC_MODEL),
        "freeVolume": (FV_UNIT, fv.FREE_VOLUME_MODEL),
    }
    rows = []
    for r in result["rows"]:
        row: dict = {"x": r["x"]}
        for name, (unit, source) in cols.items():
            cell = r[name]
            row[name] = {**_q(cell["value"], unit, source), "reason": cell["reason"]}
        rows.append(row)
    from moleform_core.tg_mixing import UNIFIED_NOTE

    return 200, {"ok": True, "unitA": result["unitA"], "unitB": result["unitB"], "rows": rows, "model": mx.SCAN_MODEL, "note": mx.SCAN_NOTE, "disclaimer": UNIFIED_NOTE}


def handle_pka(request: object) -> tuple[int, dict]:
    """pKa 估算（任務 P7-5；PLAN 7.3a，D38、D66；任務 P8-14 起 pkasolver 優先）。請求 {"smiles": "<小分子或含 * 的重複單元 SMILES>", "method"?: "auto"（預設）｜"hammett_taft"}。
    使用順序：pkasolver（每個可解離位點一個 pKa，附 ± ＝ Perrin 實驗值檢驗的平均絕對誤差）→ Hammett／Taft 線性自由能法（Perrin 1981 Table A.1–A.5，pkasolver 沒有這個位點的值時）→ 缺值。
    "hammett_taft"：只用書的式子。

    回應的每個可解離基團（groups）各有 quantity（值、單位、來源、狀態）、所用式子（equation）與每個 σ 的明細（sigmaDetails：取代基、位置、σ 值、出處）。
    水溶液 25 °C 值，只用於比較相對強弱（參考趨勢）。缺值（取代基不在表中、該位置書沒給值、環系不涵蓋、基團沒有式子）：該基團 quantity.status = "missing"
    並附 reason，不估、不內插；沒有任何涵蓋的可解離基團：status = "no-site"。SMILES 無法解析或空白：400。含連接點 *：以甲基代替後估算。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    method = request.get("method", "auto") if isinstance(request, dict) else "auto"
    if method not in ("auto", "hammett_taft"):
        return 400, {"ok": False, "errors": ['method 必須是 "auto" 或 "hammett_taft"']}
    mods, err = _import_core("pka", "tables")
    if err is not None:
        return err
    pka, tables = mods
    try:
        result = pka.compute_pka(smiles, method)
    except (tables.TableDataError, OSError) as e:
        return 500, {"ok": False, "errors": [f"pKa 資料表或 SMARTS 錯誤：{e}"]}
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": pka.PKA_DISCLAIMER}


def handle_crosslink_site_activity(request: object) -> tuple[int, dict]:
    """反應位點相對活性排序（任務 P7-5；PLAN 7.3）。請求 {"components": [<`/crosslink/analyze` 回應 components 的項目>]}（用到 id、name、isPolymer、source、groups、units、problem）。

    每個位點兩個分開的排序，不合併：電子效應（P8-14 起 xtb GFN2-xTB 的 Fukui 指數，角色由反應規則表導出；pKa 另列為參考值；參考趨勢）與空間位阻（3D 構型的相對可及表面積；幾何描述量、不是文獻公式，參數固定、可重現）。
    同一成分同一官能基類別（同一角色）的位點只在 Fukui（或 SASA）都算得出時排序；缺值的位點列出原因。聚合物成分以重複單元片段（連接點換成甲基）計算。格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求需要 JSON 物件"]}
    comps = request.get("components")
    if not isinstance(comps, list) or len(comps) > MAX_LIST_ITEMS:
        return 400, {"ok": False, "errors": [f"components 必須是陣列（上限 {MAX_LIST_ITEMS} 項）"]}
    for c in comps:
        if not (isinstance(c, dict) and isinstance(c.get("id"), str) and isinstance(c.get("name"), str) and isinstance(c.get("source"), str)):
            return 400, {"ok": False, "errors": ["components 的每一項需要字串欄位 id、name、source"]}
        if len(c["source"]) > MAX_SMILES_CHARS:
            return 400, {"ok": False, "errors": [f"source 太長（上限 {MAX_SMILES_CHARS} 字元）"]}
        groups = c.get("groups")
        if groups is not None and not (
            isinstance(groups, list)
            and all(isinstance(g, dict) and isinstance(g.get("groupId"), str) and isinstance(g.get("sites"), list) and all(isinstance(s, list) and all(isinstance(a, int) and not isinstance(a, bool) for a in s) for s in g["sites"]) for g in groups)
        ):
            return 400, {"ok": False, "errors": ["groups 必須是 {groupId, sites: [[原子編號…]]} 的陣列"]}
        units = c.get("units")
        if units is not None and not (isinstance(units, list) and all(isinstance(u, dict) and isinstance(u.get("smiles"), str) for u in units)):
            return 400, {"ok": False, "errors": ["units 必須是含字串 smiles 的陣列"]}
    mods, err = _import_core("site_activity", "tables")
    if err is not None:
        return err
    sa, tables = mods
    try:
        result = sa.compute_site_activity(comps)
    except (tables.TableDataError, OSError) as e:
        return 500, {"ok": False, "errors": [f"pKa 資料表或 SMARTS 錯誤：{e}"]}
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def handle_hsp(request: object) -> tuple[int, dict]:
    """Hansen 溶解度參數（任務 P8-1，PLAN 8.3）。請求二擇一：
    - {"smiles": "<聚合物重複單元（含 *）或小分子 SMILES>", "volume"?: cm³/mol, "density"?: g/cm³}：Hoftyzer–Van Krevelen 基團貢獻（Table 7.10）的 δd、δp、δh 與總 δ。
      聚合物的 V 取 Vm 模組；小分子需要 volume 或 density（或在溶劑資料表內）。缺基團或缺 Fpi／Ehi：對應分量 missing 並列出缺的基團。
    - {"solventId": "<溶劑資料表的 id>"}：溶劑資料表的 HSP（Hansen 2007 Table A.1，25 °C；不是估算）。
    回傳 quantities（deltaD／deltaP／deltaH／delta，各為 value／unit／source／status）。SMILES 無法解析、格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("hsp")
    if err is not None:
        return err
    (hsp,) = mods
    try:
        if "solventId" in request:
            sid = request["solventId"]
            if not isinstance(sid, str):
                return 400, {"ok": False, "errors": ["solventId 必須是字串"]}
            result = hsp.solvent_hsp(sid)
            if result["status"] == "invalid":
                return 400, {"ok": False, "errors": [result["message"]]}
            return 200, {"ok": True, **result, "disclaimer": hsp.HSP_DISCLAIMER}
        smiles, error = _read_smiles(request)
        if error is not None:
            return error
        assert smiles is not None
        volume = request.get("volume")
        density = request.get("density")
        if volume is not None and not (_is_number(volume) and volume > 0):
            return 400, {"ok": False, "errors": ["volume 必須是大於 0 的數字（cm³/mol）"]}
        if density is not None and not (_is_number(density) and density > 0):
            return 400, {"ok": False, "errors": ["density 必須是大於 0 的數字（g/cm³）"]}
        problem = _check_spec(request)
        if problem is not None:
            return 400, {"ok": False, "errors": [problem]}
        spec = {"smiles": smiles, **{k: request[k] for k in ("units", "fractionBasis") if request.get(k) is not None}, **_copolymer_density_fields(request)}
        result = _resolved_polymer_hsp(smiles, spec, None if volume is None else float(volume), None if density is None else float(density))
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": hsp.HSP_DISCLAIMER}


def _resolved_polymer_hsp(smiles: str, spec: dict, volume: float | None, density: float | None) -> dict:
    """任務 P8-9（D77）：小分子 文獻值 ＞ SP2008；聚合物 書 Table 7.8 ＞ 書的 Hoftyzer–Van Krevelen（三分量齊全）＞ SP2008。"""
    from moleform_core import method_resolve as mr

    res = mr.resolve_hsp(smiles, spec, volume, density)
    if res.get("status") == "invalid":
        return res
    q = res["quantities"]
    return {
        **res, "smiles": smiles, "polymer": "*" in smiles,
        "quantities": {k: {f: q[k].get(f) for f in ("value", "unit", "source", "status", "uncertainty")} for k in q},
        "methodNotes": {k: q[k].get("note", "") for k in q}, "reasons": res.get("reasons", {}),
    }  # fmt: skip


def handle_solubility(request: object) -> tuple[int, dict]:
    """聚合物與（混合）溶劑的溶解性（任務 P8-1，PLAN 8.3）。請求
    {"smiles": "<聚合物重複單元>", "solvents": [{"solventId"? | "smiles"?, "amount": 質量或體積, "name"?, "userDensity"?, "userDensitySource"?}],
     "basis"?: "mass"|"volume"（預設 mass：amount 是質量，體積分率由密度算）, "temperatureK"?: 298.15, "polymerVolume"?, "polymerDensity"?}。
    回傳聚合物、溶劑（混合）HSP、Ra、R0、RED、χ、判斷；缺值（缺基團、缺密度、書 Table 7.8 沒有 R0）逐項回報 missing 與原因。格式不合：400。
    結果標示「參考趨勢，非定量保證；HSP 對聚合物分子量、結晶度、溫度未做修正」。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    if not isinstance(request.get("solvents"), list):
        return 400, {"ok": False, "errors": ["請求需要陣列欄位 solvents"]}
    for key in ("polymerVolume", "polymerDensity"):
        v = request.get(key)
        if v is not None and not (_is_number(v) and v > 0):
            return 400, {"ok": False, "errors": [f"{key} 必須是大於 0 的數字"]}
    mods, err = _import_core("hsp")
    if err is not None:
        return err
    (hsp,) = mods
    t = request.get("temperatureK", hsp.DEFAULT_TEMPERATURE_K)
    problem = _check_spec(request)
    if problem is not None:
        return 400, {"ok": False, "errors": [problem]}
    spec = {"smiles": smiles, **{k: request[k] for k in ("units", "fractionBasis") if request.get(k) is not None}, **_copolymer_density_fields(request)}
    try:
        poly = _resolved_polymer_hsp(smiles, spec, request.get("polymerVolume"), request.get("polymerDensity"))
        result = hsp.compute_solubility(
            smiles, request["solvents"], request.get("basis", "mass"), t,
            request.get("polymerVolume"), request.get("polymerDensity"), polymer_result=poly, default_r0=True, polymer_spec=spec,
        )  # fmt: skip
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def handle_solvent_screen(request: object) -> tuple[int, dict]:
    """溶劑篩選（任務 P8-17 第 14 點）：{"smiles": "<聚合物重複單元>", "polymerHsp": {deltaD, deltaP, deltaH}（分析時已算好的值）, "top"?: 1–50（預設 10）}。
    回傳溶劑資料表所有溶劑依 RED 由小到大的前 top 名（溶劑名、Ra、RED、判斷、HSP）與用的 R0。格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    ph = request.get("polymerHsp")
    if not (isinstance(ph, dict) and all(_is_number(ph.get(k)) for k in ("deltaD", "deltaP", "deltaH"))):
        return 400, {"ok": False, "errors": ["polymerHsp 需要數字欄位 deltaD、deltaP、deltaH（MPa^0.5）"]}
    top = request.get("top", 10)
    if not (isinstance(top, int) and not isinstance(top, bool) and 1 <= top <= 50):
        return 400, {"ok": False, "errors": ["top 必須是 1 到 50 的整數"]}
    mods, err = _import_core("hsp")
    if err is not None:
        return err
    (hsp,) = mods
    try:
        result = hsp.screen_solvents(smiles, ph, top)
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def handle_solvent_suggest(request: object) -> tuple[int, dict]:
    """溶劑建議（任務 P8-31 B）：{"smiles": "<聚合物重複單元>", "polymerHsp": {deltaD, deltaP, deltaH}（分析時已算好的值）}。
    回傳溶劑資料表的單一溶劑與所有兩兩雙溶劑（體積比 10:90 … 90:10）中 RED < 1 的候選（RED 由小到大；沸點、25 °C 黏度、審核狀態）與用的 R0。格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None
    ph = request.get("polymerHsp")
    if not (isinstance(ph, dict) and all(_is_number(ph.get(k)) for k in ("deltaD", "deltaP", "deltaH"))):
        return 400, {"ok": False, "errors": ["polymerHsp 需要數字欄位 deltaD、deltaP、deltaH（MPa^0.5）"]}
    mods, err = _import_core("solvent_suggest")
    if err is not None:
        return err
    (ss,) = mods
    try:
        from moleform_core import hsp as _h

        spec = {"smiles": smiles, **{k: request[k] for k in ("units", "fractionBasis") if request.get(k) is not None}}
        result = ss.suggest_solvents(smiles, ph, acid=_h.acid_polymer(_h.polymer_parts(smiles, spec)))
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def handle_liquid_volume(request: object) -> tuple[int, dict]:
    """Liquid 區 vol% 換算（任務 P8-1，PLAN 8.2）。請求 {"components": [{"id"?, "name", "amount": 質量（g）或 wt% 比例, "amountIsGram"?: bool,
    "smiles"?, "solventId"?, "userDensity"?: g/cm³, "userDensitySource"?}]}。密度：輸入優先，否則依 SMILES／solventId 取溶劑資料表。
    任一成分缺密度 → HTTP 200、status = "missing"、各成分 volPct 為 missing 並說明是誰缺。格式不合：400。"""
    if not isinstance(request, dict) or not isinstance(request.get("components"), list):
        return 400, {"ok": False, "errors": ["請求需要陣列欄位 components"]}
    mods, err = _import_core("liquid_volume")
    if err is not None:
        return err
    (lv,) = mods
    try:
        result = lv.compute_liquid_volume(request["components"])
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": "本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。"}


def _p82_table_error(e: Exception) -> tuple[int, dict] | None:
    """任務 P8-2 的資料表格式錯誤 → 500（D22：不靜默略過）；其他例外交給 _computation_error。"""
    if type(e).__name__ in ("ParachorTableError", "ViscosityTableError", "SurfaceEnergyTableError", "SolventTableError", "YTableError", "SubstrateTableError"):
        return 500, {"ok": False, "errors": [f"資料表錯誤：{e}"]}
    return None


def handle_viscosity(request: object) -> tuple[int, dict]:
    """溶劑與聚合物溶液的黏度（任務 P8-2，PLAN 8.4、8.5）。請求（至少一項）：
    - "solvents": [{"solventId"? | "smiles"?, "andrade"?: {"points": [{"temperatureC", "viscosityMPas"} ×2]} 或 {"B": mPa·s, "energyKjMol": kJ/mol}}]，"temperatureC"?: 指定溫度。
      純溶劑黏度取溶劑資料表（單一溫度）；其他溫度需使用者給 Andrade 參數（式 16.15a），只有一個溫度的資料不外推（missing）。Eη 超出書所述 7–14 kJ/mol 標 assumed。
      多於一種溶劑：混合黏度 missing（書中無溶劑混合黏度式；待使用者指定出處）。
    - "polymer": {"smiles": "<重複單元，含 *>", "molarMass"?: g/mol, "markHouwink"?: {"K","a","source","temperatureC"?,"solvent"?}, "B"?: Stockmayer–Fixman 的 B,
      "concentrated"?: {"K","concentration","molarMass"?,"a"?,"b"?,"source"?}}：Θ 條件 KΘ 與 [η]Θ（Table 9.3、式 9.42、9.34）；Mark–Houwink、含 B 項、濃溶液只在使用者輸入 K（等）時才算。
    回傳各量為 value／unit／source／status。格式不合、SMILES 無法解析：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("viscosity")
    if err is not None:
        return err
    (vis,) = mods
    try:
        result = vis.compute_viscosity(request)
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": vis.VISCOSITY_DISCLAIMER}


def handle_surface_gradient(request: object) -> tuple[int, dict]:
    """表面張力梯度（任務 P8-41）：溫度梯度 dγ/dT 與溶劑揮發時的濃度梯度（25 °C）。請求 {"components": [{"name", "smiles", "units"?, "fractionBasis"?,
    "zone": "liquid" | "solid", "massG", "density"}]}（配方的全部成分）。各成分的 γ：溶劑資料表或單體文獻表的文獻值，沒有時用 Parachor 三組的平均；聚合物用 γSV。
    缺結構、用量、密度或 γ 時 status 為 missing 並寫明原因；沒有溶劑或沒有非溶劑時 status 為 none。格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("surface_gradient")
    if err is not None:
        return err
    (sg,) = mods
    try:
        result = sg.compute_surface_gradient(request)
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def handle_coating(request: object) -> tuple[int, dict]:
    """塗佈預測（任務 P11-1）：配方在勾選的底材上的表面能、鋪展、回縮與針孔、附著（25 °C，全部是理論計算）。請求格式見 coating.compute_coating。
    某個底材或某一項算不出時該項帶 reason；格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("coating")
    if err is not None:
        return err
    (ct,) = mods
    try:
        result = ct.compute_coating(request)
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result}


def _polymer_gamma_quantity(request: dict) -> dict:
    """任務 P8-52：聚合物的表面張力 γ（書 Table 8.7 ＞ 新方法；共聚物送全部單元）。算不出時回缺值並寫原因。"""
    from moleform_core import fill_p8_10 as fill

    spec: dict = {"smiles": request["smiles"]}
    if request.get("units"):
        spec["units"] = request["units"]
        if request.get("fractionBasis"):
            spec["fractionBasis"] = request["fractionBasis"]
    try:
        q = dict(fill.polymer_surface(spec)["gamma"])
    except Exception as e:  # noqa: BLE001
        return {"value": None, "unit": "mN/m", "source": "—", "status": "missing", "reason": f"表面張力算不出：{e}"}
    if q.get("value") is None or not _is_number(q["value"]):
        return {"value": None, "unit": "mN/m", "source": q.get("source", "—"), "status": "missing", "reason": q.get("reason") or "表面張力算不出"}
    return q


def handle_surface_tension(request: object) -> tuple[int, dict]:
    """表面張力（Parachor，任務 P8-2，PLAN 8.6）。請求 {"smiles": "<小分子或重複單元（含 *）>" 或 "solventId": "<溶劑資料表 id>", "temperatureC"?, "volume"?: cm³/mol, "density"?: g/cm³}。
    Table 8.1 三組（Sugden、Mumford–Phillips、Quayle 兩端）並列，不挑一組；quantities 的 gammaMin／gammaMax 是三組範圍。
    V：聚合物取非晶莫耳體積（298 K）；溶劑取溶劑資料表 M ÷ ρ，需要有該溫度的密度，否則 missing。缺基團回報缺基團。SMILES 無法解析、格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    smiles = request.get("smiles")
    solvent_id = request.get("solventId")
    if smiles is None and solvent_id is None:
        return 400, {"ok": False, "errors": ["請求需要字串欄位 smiles 或 solventId"]}
    if smiles is not None and (not isinstance(smiles, str) or len(smiles) > MAX_SMILES_CHARS):
        return 400, {"ok": False, "errors": [f"smiles 必須是字串（上限 {MAX_SMILES_CHARS} 字元）"]}
    if solvent_id is not None and not isinstance(solvent_id, str):
        return 400, {"ok": False, "errors": ["solventId 必須是字串"]}
    for key in ("volume", "density"):
        v = request.get(key)
        if v is not None and not (_is_number(v) and v > 0):
            return 400, {"ok": False, "errors": [f"{key} 必須是大於 0 的數字"]}
    t = request.get("temperatureC")
    if t is not None and not (_is_number(t) and -273.15 < t < 1000):
        return 400, {"ok": False, "errors": ["temperatureC 必須是合理的攝氏溫度數字"]}
    mods, err = _import_core("parachor")
    if err is not None:
        return err
    (par,) = mods
    density = request.get("density")
    density_note = None
    if density is None and request.get("volume") is None and isinstance(smiles, str) and "*" in smiles:
        # 任務 P8-8（D08 補註 2）：聚合物的 V 用新方法的密度（V ＝ M ÷ ρ；下游自動用新的值）
        try:
            from moleform_core import property_methods as pm

            nq = pm.new_quantity(pm.predict_unit(smiles), "density")
            density = nq["value"]
            density_note = f"V ＝ M ÷ ρ，ρ 用新方法的密度 {density:.4g} g/cm³（298 K；{nq['source']}）"
        except Exception:  # noqa: BLE001
            density = None
    try:
        result = par.compute_surface_tension(
            smiles or "", None if t is None else float(t), request.get("volume"), density, solvent_id,
        )  # fmt: skip
        if isinstance(result, dict) and result.get("status") == "ok" and isinstance(smiles, str) and "*" in smiles:
            # 任務 P8-10：Parachor（聚合物）的預估誤差＝書 Table 8.2 上的平均絕對誤差（三組最小值與最大值的中點對實測）
            from moleform_core import fill_p8_10 as fill

            u = fill.unc("book", "surface_tension_parachor", "book")
            result["quantities"] = {k: fill.with_unc(dict(v), u) for k, v in result["quantities"].items()}
        # 任務 P8-52：聚合物、25 °C（或沒給）、沒有指定 volume 與 density 時，多回一個 gamma（結果頁顯示用；值同聚合物表面能 γ，含 ±）。其餘欄位不變
        if (
            isinstance(result, dict) and result.get("status") != "invalid" and isinstance(smiles, str) and "*" in smiles
            and (t is None or float(t) == 25.0) and request.get("volume") is None and request.get("density") is None
        ):
            result.setdefault("quantities", {})["gamma"] = _polymer_gamma_quantity(request)
        if density_note and isinstance(result, dict):
            result["densityNote"] = density_note
            if isinstance(result.get("volume"), dict):
                result["volume"] = {**result["volume"], "basis": density_note, "temperatureC": 25.0}
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if result["status"] == "invalid":
        return 400, {"ok": False, "errors": [result["message"]]}
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": par.SURFACE_DISCLAIMER}


def handle_interfacial(request: object) -> tuple[int, dict]:
    """兩物質間的界面張力 γ12（Owens–Wendt，式 8.22，任務 P8-2，PLAN 8.7）。請求 {"a": 物質, "b": 物質}，物質 = {"materialId"? | "solventId"? | "smiles"? | "name"?}，
    或 {"list": true}（列出 surface_energy.csv 的聚合物與液體）。資料只來自書 Table 8.6、8.7（pending）；沒有 γd、γp 的物質 γ12 為 missing 並說明，不補。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("interfacial")
    if err is not None:
        return err
    (itf,) = mods
    try:
        if request.get("list") is True:
            return 200, {"ok": True, **itf.list_materials()}
        if "a" not in request or "b" not in request:
            return 400, {"ok": False, "errors": ["請求需要 a 與 b 兩個物質（或 list: true）"]}
        result = itf.compute_interfacial(request["a"], request["b"])
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": itf.INTERFACIAL_DISCLAIMER}


def handle_wetting(request: object) -> tuple[int, dict]:
    """固體（聚合物）與液體的潤濕（任務 P8-2，PLAN 8.7）。請求 {"solid": 物質, "liquid": 物質}（物質格式同 /interfacial），或 {"list": true}。
    輸出 γ12（式 8.22）、cosθ 與 θ（式 8.23；cosθ > 1 為完全潤濕、< −1 θ 回 missing 並說明）、黏附張力（式 8.6）、鋪展係數 S = γLV + γSL − γSV（書：S 為負時完全潤濕）。
    液體不在 Table 8.6（沒有 γd、γp）：Owens–Wendt 相關量 missing，但 γLV（溶劑資料表的文獻值）照列。格式不合：400。"""
    if not isinstance(request, dict):
        return 400, {"ok": False, "errors": ["請求必須是 JSON 物件"]}
    mods, err = _import_core("interfacial")
    if err is not None:
        return err
    (itf,) = mods
    try:
        if request.get("list") is True:
            return 200, {"ok": True, **itf.list_materials()}
        if "solid" not in request or "liquid" not in request:
            return 400, {"ok": False, "errors": ["請求需要 solid 與 liquid 兩個物質（或 list: true）"]}
        result = itf.compute_wetting(request["solid"], request["liquid"])
    except Exception as e:  # noqa: BLE001
        return _p82_table_error(e) or _computation_error(e)
    if not _json_safe(result):
        return 400, {"ok": False, "errors": ["結果不是有限數字"]}
    return 200, {"ok": True, **result, "disclaimer": itf.INTERFACIAL_DISCLAIMER}


def handle_descriptors(request: object) -> tuple[int, dict]:
    """本機計算描述值（任務 P8-7）。請求 {"smiles": "<小分子或含 * 的重複單元>", "xtb"?: true／false, "async"?: true／false, "timeoutSeconds"?: 數字}。
    同步（預設）：直接回傳描述值。async: true：回傳 {"jobId"}，再以 /descriptors/job 查進度與結果、/descriptors/cancel 取消。
    xtb 未安裝、取消、逾時或失敗：極化率與偶極矩退回 RDKit 估算並標明，不回缺值。無法解析、空白、含多個分子：400。"""
    smiles, error = _read_smiles(request)
    if error is not None:
        return error
    assert smiles is not None and isinstance(request, dict)
    use_xtb = request.get("xtb", True)
    if not isinstance(use_xtb, bool):
        return 400, {"ok": False, "errors": ["xtb 必須是 true 或 false"]}
    timeout = request.get("timeoutSeconds")
    if timeout is not None and not (_is_number(timeout) and timeout > 0):
        return 400, {"ok": False, "errors": ["timeoutSeconds 必須是大於 0 的數字"]}
    mods, err = _import_core("descriptors")
    if err is not None:
        return err
    (ds,) = mods
    try:
        if request.get("async") is True:
            return 200, {"ok": True, "jobId": ds.start_job(smiles, use_xtb, None if timeout is None else float(timeout))}
        result = ds.compute_descriptors(smiles, use_xtb, True, None if timeout is None else float(timeout))
    except ValueError as e:
        return 400, {"ok": False, "errors": [str(e)]}
    except Exception as e:  # noqa: BLE001
        return _computation_error(e)
    return 200, {"ok": True, **result}


def handle_descriptors_job(request: object) -> tuple[int, dict]:
    """背景描述值工作的進度與結果。請求 {"jobId": "..."}；回應 {"done", "stage", "fraction", "elapsedSeconds", "result"?}。"""
    job_id = request.get("jobId") if isinstance(request, dict) else None
    if not isinstance(job_id, str):
        return 400, {"ok": False, "errors": ["請求需要字串欄位 jobId"]}
    mods, err = _import_core("descriptors")
    if err is not None:
        return err
    status = mods[0].job_status(job_id)
    if status is None:
        return 404, {"ok": False, "errors": ["找不到這個工作"]}
    return 200, {"ok": True, **status}


def handle_descriptors_cancel(request: object) -> tuple[int, dict]:
    """取消背景描述值工作的 xtb 部分（結果改用 RDKit 估算並標明）。請求 {"jobId": "..."}。"""
    job_id = request.get("jobId") if isinstance(request, dict) else None
    if not isinstance(job_id, str):
        return 400, {"ok": False, "errors": ["請求需要字串欄位 jobId"]}
    mods, err = _import_core("descriptors")
    if err is not None:
        return err
    if not mods[0].cancel_job(job_id):
        return 404, {"ok": False, "errors": ["找不到這個工作"]}
    return 200, {"ok": True, "cancelled": True}


def handle_descriptors_cache_clear(request: object) -> tuple[int, dict]:
    """清除描述值快取（使用者資料夾）。請求 {}。"""
    mods, err = _import_core("descriptors")
    if err is not None:
        return err
    return 200, {"ok": True, "removed": mods[0].cache_clear(), "cacheDir": mods[0].cache_dir()}


def handle_settings_xtb(request: object) -> tuple[int, dict]:
    """xtb 路徑設定（任務 P8-8，選配）。請求 {"path": "<xtb 執行檔>" 或 "" / null（不用 xtb）}。
    找不到檔案時不使用 xtb、回 200 與說明（新方法改用 RDKit 估算，不顯示錯誤）。"""
    path = request.get("path") if isinstance(request, dict) else None
    if path is not None and not isinstance(path, str):
        return 400, {"ok": False, "errors": ["path 必須是字串"]}
    mods, err = _import_core("property_methods")
    if err is not None:
        return err
    return 200, {"ok": True, **mods[0].set_xtb_path(path)}


POST_ROUTES = {
    "/settings/xtb": handle_settings_xtb,
    "/descriptors": handle_descriptors,
    "/descriptors/job": handle_descriptors_job,
    "/descriptors/cancel": handle_descriptors_cancel,
    "/descriptors/cache-clear": handle_descriptors_cache_clear,
    "/viscosity": handle_viscosity,
    "/surface-tension": handle_surface_tension,
    "/surface-gradient": handle_surface_gradient,
    "/coating": handle_coating,
    "/interfacial": handle_interfacial,
    "/wetting": handle_wetting,
    "/hsp": handle_hsp,
    "/solvent-screen": handle_solvent_screen,
    "/solvent-suggest": handle_solvent_suggest,
    "/solubility": handle_solubility,
    "/liquid-volume": handle_liquid_volume,
    "/pka": handle_pka,
    "/crosslink/site-activity": handle_crosslink_site_activity,
    "/mixture-density": handle_mixture_density,
    "/mixture-dielectric": handle_mixture_dielectric,
    "/copolymer-scan": handle_copolymer_scan,
    "/free-volume": handle_free_volume,
    "/relative-tg": handle_relative_tg,
    "/joback": handle_joback,
    "/tg/mixing": handle_tg_mixing,
    "/tg/flory-fit": handle_tg_flory_fit,
    "/dielectric": handle_dielectric,
    "/tpsa-logp": handle_tpsa_logp,
    "/crosslink/analyze": handle_crosslink_analyze,
    "/crosslink/prepare": handle_crosslink_prepare,
    "/crosslink/layer1": handle_crosslink_layer1,
    "/crosslink/layer1/scan": handle_crosslink_layer1_scan,
    "/crosslink/layer1/at-ratios": handle_crosslink_layer1_at_ratios,
    "/crosslink/cure": handle_crosslink_cure,
    "/demo/quantity": handle_demo_quantity,
    "/vw": handle_vw,
    "/tg": handle_tg,
    "/tm": handle_tm,
    "/td": handle_td,
    "/moisture": handle_moisture,
    "/mixture-moisture": handle_mixture_moisture,
    "/modulus": handle_modulus,
    "/vm": handle_vm,
    "/cte": handle_cte,
    "/polymer/repeat-unit": handle_polymer_repeat_unit,
    "/polymer/end-groups": handle_polymer_end_groups,
    "/polymer/copolymer": handle_polymer_copolymer,
    "/polymer/convert": handle_polymer_convert,
    "/polymer/distribution": handle_polymer_distribution,
}


class EngineServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, token: str):
        self.token = token
        super().__init__(("127.0.0.1", 0), EngineHandler)


class EngineHandler(BaseHTTPRequestHandler):
    server: EngineServer
    server_version = "MoleFormEngine/0"
    sys_version = ""

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - 標準函式庫的參數名稱
        return  # 不寫存取紀錄（避免把請求內容寫進 stderr）

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        # 瀏覽器發出的請求一律拒絕（只接受 Electron 主程式）；Host 必須是本機位址（防 DNS rebinding）
        if self.headers.get("Origin") is not None:
            self._send(403, {"error": "forbidden"})
            return False
        port = self.server.server_address[1]
        if self.headers.get("Host") != f"127.0.0.1:{port}":
            self._send(403, {"error": "forbidden"})
            return False
        auth = self.headers.get("Authorization", "")
        expected = f"Bearer {self.server.token}"
        if not hmac.compare_digest(auth.encode("utf-8"), expected.encode("utf-8")):
            self._send(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802 - 標準函式庫的方法名稱
        if not self._authorized():
            return
        if self.path == "/handshake":
            self._send(200, handshake_payload())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized():
            return
        if self.path not in POST_ROUTES:
            self._send(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self._send(413, {"error": "body too large or invalid length"})
            return
        try:
            request = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"ok": False, "errors": ["請求不是有效的 JSON"]})
            return
        code, payload = POST_ROUTES[self.path](request)
        self._send(code, payload)

    def do_PUT(self) -> None:  # noqa: N802
        self._send(405, {"error": "method not allowed"})

    do_DELETE = do_PUT
    do_PATCH = do_PUT


PRELOAD_CORE_MODULES = (
    "tables", "vm", "tg", "tg_fit", "tg_mixing", "component_tg", "relative_tg", "free_volume", "dielectric", "joback", "tpsa_logp",
    "mixing", "liquid_volume", "hsp", "viscosity", "parachor", "interfacial", "crosslink", "layer1", "cure_prediction", "pka", "site_activity",
    "descriptors", "descriptor_models", "book_writing", "property_methods", "method_resolve", "hsp_sp2008", "vdw_source", "component_kind",
)


def main() -> int:
    token = sys.stdin.readline().strip()
    if len(token) < 32:
        print(json.dumps({"event": "error", "message": "token missing or too short"}), flush=True)
        return 2
    server = EngineServer(token)
    del token
    # 任務 P8-5：計算模組在「父程式監看」執行緒開始讀 stdin 之前先全部載入。Windows 上，若另一個執行緒正卡在讀取 stdin 管線，
    # 請求中途第一次載入某些 RDKit 擴充模組（例如位點活性的 3D 相關模組）會互相卡住，之後整個引擎不再回應。
    # 結果頁按「分析」會一次送出所有項目（含位點活性），所以啟動時先載入。只影響載入時機，不影響任何計算。
    _import_core(*PRELOAD_CORE_MODULES)

    def watch_parent() -> None:
        # 父程式關閉 stdin（或父程式結束）→ 讀到 EOF → 關閉伺服器
        try:
            while sys.stdin.readline():
                pass
        finally:
            server.shutdown()

    threading.Thread(target=watch_parent, name="parent-watch", daemon=True).start()
    host, port = server.server_address[:2]
    print(json.dumps({"event": "listening", "host": host, "port": port}), flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
    print(json.dumps({"event": "stopped"}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
