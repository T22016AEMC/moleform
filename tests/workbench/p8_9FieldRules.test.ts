// 任務 P8-9：欄位範圍、用在說明、結果列精簡的純函式。
import { describe, expect, it } from "vitest";
import { checkField, checkFractions, checkMn, checkScanRange, FIELD_RULES, fieldShown, usedInText } from "../../src/ui/workbench/fieldRules";
import { scanFieldErrors, settingsFieldErrors } from "../../src/ui/workbench/AnalysisSettingsPanel";
import { analysisInputKey, defaultAnalysisSettings, settingsFromSaved } from "../../src/ui/results/analysis";
import { categoryShown, DEPENDS, deselectedFromSaved, neededItems, SELECTION_ITEMS } from "../../src/ui/results/selection";
import { methodShort, METHOD_MAX_CHARS, pmText, rowVisibility } from "../../src/ui/results/vocabulary";

describe("fieldRules（卡片第 13 點的範圍）", () => {
  it("轉化率 0–100、硬化溫度 20–350、密度 0.5–3.0", () => {
    expect(checkField("conversion", "100")).toBeNull();
    expect(checkField("conversion", "101")).not.toBeNull();
    expect(checkField("cureTemp", "")).toBeNull();
    expect(checkField("cureTemp", "19")).not.toBeNull();
    expect(checkField("cureTemp", "350")).toBeNull();
    expect(checkField("density", "0.49")).not.toBeNull();
    expect(checkField("density", "3.0")).toBeNull();
    expect(checkField("density", "abc")).toContain("數字");
  });
  it("當量比 0.1–10 且起點小於終點；點數 3–101 的整數", () => {
    expect(checkScanRange("0.5", "2")).toBeNull();
    expect(checkScanRange("2", "0.5")).toContain("起點");
    expect(checkScanRange("0.05", "")).not.toBeNull();
    expect(checkField("scanPoints", "2")).not.toBeNull();
    expect(checkField("scanPoints", "10.5")).toContain("整數");
    expect(checkField("scanPoints", "101")).toBeNull();
  });
  it("Mn 不小於單元分子量、不大於 1e7；共聚物比例合計 100 ± 0.1", () => {
    expect(checkMn(50, 104.15)).toContain("小於一個重複單元");
    expect(checkMn(2e7, 104.15)).not.toBeNull();
    expect(checkMn(30000, 104.15)).toBeNull();
    expect(checkFractions([30, 70.05])).toBeNull();
    expect(checkFractions([30, 69.8])).toContain("100 ± 0.1");
  });
  it("每個欄位都有範圍、預設與用在", () => {
    for (const [k, r] of Object.entries(FIELD_RULES)) {
      expect(r.rangeText, k).not.toBe("");
      expect(r.defaultText, k).not.toBe("");
      expect(r.usedIn.length, k).toBeGreaterThan(0);
      expect(usedInText(k as keyof typeof FIELD_RULES)).toMatch(/^用在：/);
    }
  });
  it("分析設定超出範圍 → 回報欄位（「分析」停用）", () => {
    const s = { ...defaultAnalysisSettings(), conversionText: "120", cureTempText: "400", scanMinText: "3", scanMaxText: "1" };
    // 任務 P8-16：找最佳配比移到優化頁，它的錯誤只影響找最佳配比，不擋「分析」
    expect(settingsFieldErrors(s).map((e) => e.key)).toEqual(["conversion", "cureTemp"]);
    expect(scanFieldErrors(s).map((e) => e.key)).toEqual(["scanRange"]);
    expect(settingsFieldErrors(defaultAnalysisSettings())).toEqual([]);
  });
});

describe("結果列精簡（卡片第 10 點）", () => {
  it("方法名稱 20 字以內；±取自預估誤差", () => {
    expect(methodShort(undefined, ["來源：Stefanis–Panayiotou 基團貢獻（2008）"], "估算值")).toBe("SP2008 基團貢獻");
    expect(methodShort(undefined, ["方法：Fox 混合（只混固體區）"], "估算值")).toBe("Fox 混合");
    expect(methodShort(undefined, ["來源：某個很長很長很長很長很長很長很長很長的模型名稱"], "估算值").length).toBeLessThanOrEqual(METHOD_MAX_CHARS);
    expect(methodShort(undefined, [], "換算值")).toBe("由輸入換算");
    expect(pmText(undefined, ["新方法；預估誤差 ±0.075 g/cm³（依 22 個已知小分子檢驗）"])).toBe("0.075");
    expect(pmText(undefined, ["沒有誤差"])).toBeNull();
  });
  it("不適用不顯示；選用沒填另列；算不出預設隱藏", () => {
    expect(rowVisibility("不適用", true, false, "不適用：小分子")).toBe("na");
    expect(rowVisibility("缺值", true, true, "")).toBe("optional");
    expect(rowVisibility("缺值", true, false, "沒有輸入 K 與 a")).toBe("optional");
    expect(rowVisibility("缺值", true, false, "缺基團")).toBe("missing");
    expect(rowVisibility("估算值", false, false, undefined)).toBe("show");
  });
});


describe("要算哪些（第 10a 點）", () => {
  it("相依項目自動帶入（固化需要成分 Tg、交聯密度、反應判定）", () => {
    const onlyCure = SELECTION_ITEMS.map((i) => i.id).filter((id) => id !== "reaction.cure");
    const need = neededItems(onlyCure);
    for (const id of ["reaction.cure", "thermal.tg", "reaction.network", "reaction.verdict", "reaction.stoich", "density.density", "density.vm", "density.vw"]) expect(need.has(id), id).toBe(true);
    expect(need.has("mechanical.moisture")).toBe(false);
    expect(categoryShown(onlyCure, "thermal")).toBe(false); // 算但不顯示
    for (const [k, deps] of Object.entries(DEPENDS)) for (const d of [k, ...deps]) expect(SELECTION_ITEMS.some((i) => i.id === d), d).toBe(true);
  });
  it("舊配方檔沒有勾選欄位 → 全勾；認不得的 id 丟掉", () => {
    expect(settingsFromSaved({ conversionText: "90" }).deselected).toEqual([]);
    expect(deselectedFromSaved(["thermal.td", "no.such"])).toEqual(["thermal.td"]);
    expect(settingsFromSaved({ deselected: ["thermal.td"] }).deselected).toEqual(["thermal.td"]);
  });
  it("改了勾選 → 結果過期（分析鍵不同）", () => {
    const f = { schemaVersion: 1, name: "x", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } } as never;
    const a = settingsFromSaved({});
    expect(analysisInputKey(f, a)).not.toBe(analysisInputKey(f, { ...a, deselected: ["thermal.td"] }));
  });
  it("設定欄位隨勾選顯示或隱藏", () => {
    expect(fieldShown("cureTemp", [])).toBe(true);
    expect(fieldShown("cureTemp", ["reaction.cure"])).toBe(false);
    expect(fieldShown("rh", ["mechanical.moisture"])).toBe(false);
    expect(fieldShown("conversion", ["reaction.stoich", "reaction.network"])).toBe(true); // 固化還勾著
    expect(fieldShown("density", SELECTION_ITEMS.map((i) => i.id))).toBe(true); // 成分欄位一律顯示
    // 看不到的欄位不擋「分析」
    const s = { ...settingsFromSaved({}), cureTempText: "999", deselected: ["reaction.cure"] };
    expect(settingsFieldErrors(s)).toEqual([]);
  });
});
