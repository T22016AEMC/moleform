// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-6：結果頁八類順序與預設展開、狀態詞對應、反應區不支援凝膠時的文字、分析設定存讀、A 優先規則的請求、字體設定存讀、合併列只改顯示。
// 只檢查程式行為（D17）；數值是測試用的輸入，不是材料數據。A 優先規則的計算由引擎測試 test_p8_6_reference_a_priority.py 檢查。
import { afterEach, describe, expect, it } from "vitest";
import { prepareLayer1ViaEngine } from "../../src/ui/engine/crosslinkEngine";
import { importFormulationsJson, exportFormulationsJson, saveFormulation } from "../../src/core/formulation/library";
import type { Formulation } from "../../src/core/formulation/types";
import type { PropertyRow } from "../../src/ui/engine/propertyRows";
import { tgChoiceFields } from "../../src/ui/engine/propertyRequests";
import { libraryInputFromRow, librarySaveProblem } from "../../src/ui/workbench/model";
import { emptyPolymerEdit } from "../../src/ui/polymer/model";
import { defaultAnalysisSettings, settingsForSave, settingsFromSaved } from "../../src/ui/results/analysis";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { CATEGORIES, categoryOpenState, GEL_NOT_COMPUTED, REACTION_SEGMENTS, statusWord, unsupportedKind } from "../../src/ui/results/vocabulary";
import { clampZoom, nextZoom, parseSavedZoom, zoomKeyAction } from "../../src/ui/zoom";

describe("八類順序與預設展開", () => {
  it("順序照使用者決定，預設展開配方組成、熱性質、反應", () => {
    expect(CATEGORIES.map((c) => c.title)).toEqual(["配方組成", "溶劑與溶解", "熱性質", "反應", "密度與體積", "機械與吸濕", "電性", "分子描述符"]);
    expect(CATEGORIES.filter((c) => c.open).map((c) => c.title)).toEqual(["配方組成", "熱性質", "反應"]);
  });
  it("記住的展開狀態蓋過預設，沒記過的用預設", () => {
    const s = categoryOpenState({ solvent: true, thermal: false, junk: 1 });
    expect(s.solvent).toBe(true);
    expect(s.thermal).toBe(false);
    expect(s.composition).toBe(true);
    expect(categoryOpenState(null).density).toBe(false);
  });
  it("反應區五段", () => {
    expect([...REACTION_SEGMENTS]).toEqual(["反應判定", "配比", "凝膠與網路", "固化", "位點活性（Fukui 指數、pKa、位阻）"]);
  });
});

describe("狀態詞對應", () => {
  it("引擎與舊字樣只會變成七個詞", () => {
    expect(statusWord("predicted", false)).toBe("估算值");
    expect(statusWord("fitted", false)).toBe("估算值");
    expect(statusWord("literature", false)).toBe("文獻值");
    expect(statusWord("assumed", false)).toBe("預設值");
    expect(statusWord("直接計算", false)).toBe("換算值");
    expect(statusWord("理論估算", false)).toBe("估算值");
    expect(statusWord("參考趨勢", false)).toBe("估算值");
    expect(statusWord("missing", true)).toBe("缺值");
    expect(statusWord("missing", true, "不適用：小分子不計算 Tg")).toBe("不適用");
    expect(statusWord("使用者輸入", false)).toBe("使用者輸入");
    expect(statusWord("something-unknown", false)).toBe("估算值");
  });
});

describe("反應區：不支援凝膠計算的體系", () => {
  it("鏈增長等體系歸為「反應體系不適用」，沒有配對與缺資料分開", () => {
    expect(unsupportedKind("此體系的凝膠點與當量計算尚未支援：自由基鏈增長聚合（熱起始劑觸發），不是逐步聚合（規則 acrylate+initiator.thermal）")).toBe("system");
    expect(unsupportedKind("第 1 層只支援兩類不同官能基互相反應的規則（自反應或同類官能基暫不支援）")).toBe("system");
    expect(unsupportedKind("配方中沒有反應配對")).toBe("none");
    expect(unsupportedKind("「樹脂」缺少計算所需的資料（聚合物需 Mw、Mn 或 DP）")).toBe("data");
    expect(GEL_NOT_COMPUTED).toBe("此反應體系不計算凝膠點");
  });
});

describe("分析設定存進配方檔", () => {
  const f: Formulation = { schemaVersion: 1, name: "測試配方", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };
  it("存檔、匯出、匯入後讀回與存檔時相同", () => {
    const settings = { ...defaultAnalysisSettings(), conversionText: "85", cureTempText: "150", rh: 0.5, scanMinText: "0.5", solubilitySolvent: { kind: "solvent" as const, id: "s1" } };
    const saved = saveFormulation([], f, undefined, new Date("2026-12-04T00:00:00Z"), settingsForSave(settings));
    expect(saved.ok).toBe(true);
    if (!saved.ok) return;
    const text = exportFormulationsJson(saved.value.library);
    const back = importFormulationsJson([], text);
    expect(back.library).toHaveLength(1);
    expect(settingsFromSaved(back.library[0].analysisSettings)).toEqual(settings);
  });
  it("舊配方沒有分析設定、或欄位格式不合 → 預設值", () => {
    expect(settingsFromSaved(undefined)).toEqual(defaultAnalysisSettings());
    const odd = settingsFromSaved({ conversionText: 85, rh: "x", cureTempText: "120" });
    expect(odd.conversionText).toBe(defaultAnalysisSettings().conversionText);
    expect(odd.rh).toBe(defaultAnalysisSettings().rh);
    expect(odd.cureTempText).toBe("120");
  });
});

describe("相對 Tg 法：送出使用者選的參考材料 A", () => {
  it("選相對 Tg 法時，A 隨請求送出（引擎依 A 優先）", () => {
    const fields = tgChoiceFields({ canonicalSmiles: "*CC(*)(C)C(=O)OC", tgChoice: "relative", referencePolymer: { tableId: "PK01" } });
    expect(fields).toEqual({ tgChoice: "relative", referencePolymer: { tableId: "PK01" } });
  });
});

describe("字體設定存讀", () => {
  it("範圍 80%–150%，每次 10%，Ctrl＋加號／減號／0", () => {
    expect(parseSavedZoom(null)).toBe(100);
    expect(parseSavedZoom("150")).toBe(150);
    expect(parseSavedZoom("300")).toBe(150);
    expect(parseSavedZoom("abc")).toBe(100);
    expect(clampZoom(50)).toBe(80);
    expect(nextZoom(150, "in")).toBe(150);
    expect(nextZoom(80, "out")).toBe(80);
    expect(nextZoom(120, "reset")).toBe(100);
    expect(zoomKeyAction({ ctrlKey: true, metaKey: false, altKey: false, key: "=", code: "Equal" })).toBe("in");
    expect(zoomKeyAction({ ctrlKey: true, metaKey: false, altKey: false, key: "-", code: "Minus" })).toBe("out");
    expect(zoomKeyAction({ ctrlKey: true, metaKey: false, altKey: false, key: "0", code: "Digit0" })).toBe("reset");
    expect(zoomKeyAction({ ctrlKey: false, metaKey: false, altKey: false, key: "=", code: "Equal" })).toBeNull();
  });
});

describe("合併列只改顯示", () => {
  const q = (value: number | null, unit: string, status: PropertyRow["quantity"]["status"] = "predicted", source = "書") => ({ value, unit, source, status });
  it("介電（配方）以 Lichtenecker 為主值、Wiener 為範圍；密度用採用值、莫耳體積同一來源；數字不變", () => {
    const items = catalogItems({
      components: [{ id: "a", name: "樹脂", polymer: true }],
      byComponent: {
        a: [
          { key: "density", label: "", quantity: q(1.0993411661359391, "g/cm³") },
          { key: "density-used", label: "", quantity: q(1.16067, "g/cm³", "predicted", "堆積係數 k"), vm: 86.25 },
          { key: "vm", label: "", quantity: q(91.06, "cm³/mol") },
        ],
      },
      formulation: [
        { key: "mix-eps-lich", label: "", quantity: q(3.0185, "") },
        { key: "mix-eps-upper", label: "", quantity: q(3.00937, "") },
        { key: "mix-eps-lower", label: "", quantity: q(2.99959, "") },
      ],
      rh: 0.7,
    });
    const eps = items.electrical?.find((i) => i.label === "介電常數（ε）— 配方");
    expect(eps?.value).toBe("3.0185");
    expect(eps?.range).toBe("2.99959～3.00937");
    const density = items.density?.find((i) => i.label === "密度— 樹脂");
    expect(density?.value).toBe("1.16067");
    const vm = items.density?.find((i) => i.label === "莫耳體積（Vm）— 樹脂");
    expect(vm?.value).toBe("86.25");
    expect(items.density?.filter((i) => i.label.startsWith("密度"))).toHaveLength(1);
  });
});

describe("反應區：引擎回報不支援時帶回原因", () => {
  afterEach(() => {
    delete (globalThis as unknown as { window?: unknown }).window;
  });
  it("/crosslink/prepare 回 HTTP 200、ok = false、supported = false → 顯示引擎的原因，不是呼叫錯誤", async () => {
    const reason = "此體系的凝膠點與當量計算尚未支援：自由基鏈增長聚合";
    const fake = { call: async () => ({ ok: true, status: 200, body: { ok: false, supported: false, reason } }), status: async () => ({ state: "ready" }) };
    (globalThis as unknown as { window: unknown }).window = { moleformEngine: fake };
    const out = await prepareLayer1ViaEngine({});
    expect(out).toEqual({ ok: true, value: { ok: false, reason } });
    expect(unsupportedKind(reason)).toBe("system");
  });
});

describe("資料庫頁「＋新增結構」：名稱必填、分子量可留空", () => {
  it("沒有名稱不能存；聚合物不填分子量也能存（單元設定存成一筆）", () => {
    const row = { name: "", canonicalSmiles: "*CC(*)C(=O)OCC", polymerEdit: emptyPolymerEdit() };
    expect(librarySaveProblem(row)).toBe("請先填名稱（名稱必填）");
    const named = { ...row, name: "測試聚合物" };
    expect(librarySaveProblem(named)).toBeNull();
    const input = libraryInputFromRow(named);
    expect(input.name).toBe("測試聚合物");
    expect(input.polymer).toBeUndefined();
  });
});
