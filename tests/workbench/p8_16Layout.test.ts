// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-16：結果頁第二版（配方物性在最上方、成分明細列是物性欄是成分、說明點了才顯示）、數字格式、設定頁只留製程三欄。
// 只檢查程式行為（D17）；數值是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { UNIFIED_NOTE } from "../../src/core/result";
import { analysisInputKey, defaultAnalysisSettings, legacyMaterialInputs, settingsFromSaved } from "../../src/ui/results/analysis";
import { cellText, explainItem } from "../../src/ui/results/explain";
import { DETAIL_GROUPS, detailTables, FORMULA_PLACEMENT, FORMULA_SECTIONS, formulaModel, rowLabelOf, type DetailEntry } from "../../src/ui/results/layout";
import { formatNumber, formatRange, formatValue, sig, withPm } from "../../src/ui/results/numberFormat";
import type { ResultItem } from "../../src/ui/results/ResultList";
import type { Formulation } from "../../src/core/formulation/types";

describe("數字格式（第 7 點）", () => {
  it("有 ±：± 取 2 位有效數字，數值取到同一位", () => {
    expect(withPm(427.3, 34.2)).toEqual({ value: "427", pm: "34" });
    expect(withPm(15.234, 1.63)).toEqual({ value: "15.2", pm: "1.6" });
    expect(withPm(1.1423, 0.0514)).toEqual({ value: "1.142", pm: "0.051" });
    expect(withPm(7.371, 1.72)).toEqual({ value: "7.4", pm: "1.7" });
    expect(withPm(4567, 123)).toEqual({ value: "4570", pm: "120" });
    expect(withPm(5, 0)).toBeNull();
  });
  it("沒有 ±：最多 3 位有效數字；百分比最多 1 位小數", () => {
    expect(sig(186.48)).toBe("186");
    expect(sig(72.9367)).toBe("72.9");
    expect(sig(0.000271287)).toBe("0.000271");
    expect(sig(66.6667, 3, true)).toBe("66.7");
    expect(sig(5.234, 3, true)).toBe("5.2");
    expect(sig(29.59, 3, true)).toBe("29.6");
  });
  it("溫度一律 °C（K 只放說明），熱膨脹用 ppm/K", () => {
    expect(formatNumber(700.15, "K", 34)).toMatchObject({ text: "427 ± 34", unit: "°C" });
    expect(formatNumber(700.15, "K", 34).original).toMatch(/^700\.\d ± 34 K$/);
    expect(formatNumber(459.67, "K").text).toBe("187");
    expect(formatNumber(0.000625, "K⁻¹", 0.000043)).toMatchObject({ text: "625 ± 43", unit: "ppm/K" });
    expect(formatNumber(1.142, "g/cm³", 0.051)).toEqual({ text: "1.142 ± 0.051", unit: "g/cm³" });
  });
  it("範圍值照同樣規則取位，連接號用「–」", () => {
    expect(formatRange(525.15, 558.15, "K").text).toBe("252–285");
    expect(formatRange(189.3, 205.1, "°C", 21).text).toBe("189–205 ± 21");
    expect(formatValue("0.000271287～0.00028125", "K⁻¹")).toMatchObject({ text: "271–281", unit: "ppm/K" });
    expect(formatValue("87.34～92.18", "%").text).toBe("87.3–92.2");
    expect(formatValue("可溶（RED 0.71）", "").text).toBe("可溶（RED 0.71）");
  });
});

const item = (over: Partial<ResultItem> & Pick<ResultItem, "key" | "label" | "value">): ResultItem => ({ status: "predicted", ...over });

describe("格子與說明（第 3、4 點）", () => {
  it("不適用顯示「—」並附原因；缺值寫「缺值」；數字前有狀態詞", () => {
    expect(cellText(item({ key: "a", label: "x", value: null, status: "不適用", reason: "不適用：小分子不計算 Tg" }))).toEqual({ text: "—", word: "不適用", title: "不適用：小分子不計算 Tg" });
    expect(cellText(item({ key: "b", label: "x", value: null, status: "missing", reason: "缺基團" })).text).toBe("缺值");
    const t = cellText(item({ key: "c", label: "x", value: "416.123", unit: "K", pm: "21" }));
    expect(t).toEqual({ text: "143 ± 21 °C", word: "估算值" });
  });
  it("說明：狀態詞、方法名稱（取自方法目錄）、數字自己的資訊、原單位與統一備註（鐵則 2）", () => {
    const e = explainItem(item({ key: "c", label: "Tg", value: 416.15, unit: "K", pm: "21", methodId: "tg.fox_mix", details: ["來源：書 Table 1", "已代入：成分 A 的 Tg 300 K"] }));
    expect(e.status.startsWith("估算值")).toBe(true);
    expect(e.method).toBe("Fox 混合");
    expect(e.methodId).toBe("tg.fox_mix");
    expect(e.limit).not.toBe("");
    // 通用的來源文字搬到「計算方法」頁；這個數字自己的資訊留下
    expect(e.lines).not.toContain("來源：書 Table 1");
    expect(e.lines).toContain("已代入：成分 A 的 Tg 300 K");
    expect(e.lines.some((l) => /原單位：416\.\d ± 21 K/.test(l))).toBe(true);
    expect(e.note).toBe(UNIFIED_NOTE);
  });
});

describe("配方物性（第 1 點）", () => {
  it("五小段依使用順序；每個配方層級結果都有段落；算不出隱藏、不適用不顯示", () => {
    expect(FORMULA_SECTIONS.map((s) => s[1])).toEqual(["熱性質", "反應", "溶液與塗佈", "固化後膜", "反應細節"]);
    const m = formulaModel([
      { place: "mix-density", item: item({ key: "d", label: "混合密度", value: 1.1, unit: "g/cm³" }) },
      { place: "tg0", item: item({ key: "t", label: "固化前 Tg", value: 400, unit: "K" }) },
      { place: "gel", item: item({ key: "g", label: "凝膠點轉化率", value: null, status: "missing", reason: "缺資料" }) },
      { place: "mc", item: item({ key: "m", label: "Mc", value: null, status: "不適用", reason: "不適用：未凝膠" }) },
      { place: "unknown-place", item: item({ key: "u", label: "其他結果", value: 1 }) },
    ]);
    expect(m.sections.find((s) => s.id === "thermal")?.rows.map((r) => r.key)).toEqual(["t"]);
    expect(m.sections.find((s) => s.id === "film")?.rows.map((r) => r.key)).toEqual(["d"]);
    expect(m.sections.find((s) => s.id === "other")?.rows.map((r) => r.key)).toEqual(["u"]);
    expect(m.missing.map((r) => r.key)).toEqual(["g"]);
    expect(m.sections.flatMap((s) => s.rows).some((r) => r.key === "m")).toBe(false);
  });
  it("主畫面的段落與列名沒有表號、式號、英文欄位名稱、pending", () => {
    const labels = [...FORMULA_SECTIONS.map((s) => s[1]), ...DETAIL_GROUPS.map((g) => g[1]), ...Object.values(FORMULA_PLACEMENT).map((p) => p.label)];
    // 任務 P8-41：「表面張力溫度梯度（dγ/dT）」的 dγ/dT 是任務卡指定的物理符號，不是欄位名稱
    for (const l of labels) expect(l.replaceAll("dγ/dT", "")).not.toMatch(/pending|Table|表\s*\d|式\s*\d|[a-z][A-Z]|_[a-z]/);
  });
});

describe("成分明細（第 2 點）：列是物性、欄是成分", () => {
  const cols = [["A", "環氧樹脂", 0], ["B", "硬化劑", 1], ["S", "溶劑", 2]] as const;
  const e = (row: string, col: number, it: ResultItem): DetailEntry => ({ group: "thermal", table: "main", row, rowOrder: row === "Tg" ? 0 : 1, col: cols[col][0], colLabel: cols[col][1], colOrder: cols[col][2], item: it });
  it("一個物性一列；整列不適用不畫；整列算不出標為隱藏", () => {
    const t = detailTables(
      [
        e("Tg", 1, item({ key: "1", label: "Tg— 硬化劑", value: 400, unit: "K" })),
        e("Tg", 0, item({ key: "2", label: "Tg— 環氧樹脂", value: null, status: "不適用", reason: "不適用：小分子" })),
        e("Td", 0, item({ key: "3", label: "Td— 環氧樹脂", value: null, status: "missing", reason: "缺基團" })),
        e("Tm", 2, item({ key: "4", label: "Tm— 溶劑", value: null, status: "不適用", reason: "不適用：x" })),
      ],
      "thermal",
    );
    expect(t).toHaveLength(1);
    expect(t[0].cols.map((c) => c.label)).toEqual(["環氧樹脂", "硬化劑"]);
    expect(t[0].rows.map((r) => [r.label, r.hidden])).toEqual([["Tg", null], ["Td", "missing"]]);
  });
  it("舊名稱「性質— 成分名」→ 列名「性質」", () => {
    expect(rowLabelOf("玻璃轉移溫度（Tg）— 苯酚酚醛（Mn 700）")).toBe("玻璃轉移溫度（Tg）");
  });
});

describe("設定頁（第 8–11 點）", () => {
  const f: Formulation = { schemaVersion: 1, name: "x", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };
  it("分析設定只剩製程五欄（任務 P8-39 加硬化時間、任務 P8-40 加分解溫度定義）與要算哪些；找最佳配比的設定不讓結果過期", () => {
    expect(Object.keys(defaultAnalysisSettings()).sort()).toEqual(["coating", "conversionText", "cureTempText", "cureTimeSecText", "deselected", "dscOnset2Text", "dscOnsetText", "dscRate2Text", "dscRateText", "dscRuleId", "goals", "rh", "scanMaxText", "scanMinText", "scanOptionIndex", "scanPointsText", "tdLevel"]);
    const s = defaultAnalysisSettings();
    expect(analysisInputKey(f, { ...s, scanMinText: "0.5", scanOptionIndex: 1 })).toBe(analysisInputKey(f, s));
    // 任務 P8-31：目標反推的目標與調整項也不讓結果過期
    expect(analysisInputKey(f, { ...s, goals: { goals: [{ prop: "tg", op: "ge", valueText: "120" }], adjust: "ratio", polymerId: null } })).toBe(analysisInputKey(f, s));
    expect(analysisInputKey(f, { ...s, cureTempText: "150" })).not.toBe(analysisInputKey(f, s));
    // 任務 P8-39：硬化時間會改變起始溫度的換算，改了讓結果過期
    expect(analysisInputKey(f, { ...s, cureTimeSecText: "120" })).not.toBe(analysisInputKey(f, s));
  });
  it("舊配方存在分析設定的材料數值搬到成分上；溫度、濃度 c 與成分選擇不再保留", () => {
    const raw = {
      conversionText: "90",
      viscosityTemperatureText: "30",
      viscosityPolymerId: "P",
      viscosityFields: { mhK: "0.01", mhA: "0.7", mhSource: "測試", mhSolvent: "", mhTemperature: "", b: "", concK: "", concC: "0.2" },
      andrade: { L1: { mode: "be", b: "0.02", e: "10", t1: "", v1: "", t2: "", v2: "" }, L2: { mode: "none" } },
    };
    const m = legacyMaterialInputs(raw);
    expect(m.viscosity).toEqual({ polymerId: "P", fields: { mhK: "0.01", mhA: "0.7", mhSource: "測試", mhSolvent: "", mhTemperature: "", b: "", concK: "" } });
    expect(Object.keys(m.andrade)).toEqual(["L1"]);
    const s = settingsFromSaved(raw);
    expect(s.conversionText).toBe("90");
    expect("viscosityTemperatureText" in s).toBe(false);
  });
});
