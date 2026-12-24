// 任務 P8-44：畫面端——DSC 校正欄的檢查與存取、「反應達 95 % 約需」一列、固化後（環氧網路）分解溫度一列與標籤、A6 用固化後的值。
// 只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, OnsetEstimate, PairResult } from "../../src/core/crosslink/types";
import { dscCalibrationOf, dscFieldError } from "../../src/ui/crosslink/cureText";
import { onsetDetailLines, onsetEntries, onsetText } from "../../src/ui/crosslink/onsetItem";
import { curedTdEntries } from "../../src/ui/crosslink/CureCard";
import { analysisInputKey, defaultAnalysisSettings, settingsFromSaved } from "../../src/ui/results/analysis";
import { labelTdBeforeCure } from "../../src/ui/results/ResultsLayout";
import { FORMULA_PLACEMENT, type DetailEntry, type FormulaEntry } from "../../src/ui/results/layout";
import { evaluateRules, type RuleInput } from "../../src/ui/optimize/suggestions";
import { checkField } from "../../src/ui/workbench/fieldRules";
import type { Formulation } from "../../src/core/formulation/types";
import type { CureTdCured } from "../../src/ui/engine/crosslinkEngine";

const est = (over: Partial<OnsetEstimate> = {}): OnsetEstimate => ({
  onsetC: 177.6, pmC: 30, converted: true, kind: "uncatalyzed", basisType: "DSC", dscC: 230, rateKMin: 10, eaKJMol: 130,
  correctedC: null, catMolPct: null, refMolPct: null, order: null, ratio: null, isothermalC: 177.6, equivalentTimeMin: 1.62, cureTimeMin: 60,
  notes: [], t95C: 237.5, ...over,
});
const result = (e: OnsetEstimate): CrosslinkResult =>
  ({
    pairs: [
      {
        ruleId: "r1",
        judgement: { text: "x", level: "ok", onsetC: e.onsetC, onsetKind: e.kind, onsetPmC: e.pmC, cureTimeMin: 60, onsetEstimate: e, reactionName: "環氧基＋酚羥基", catalystRole: "加速", catalystClass: "三級胺", catalystAdded: false, catalystHits: [], source: "某表", notes: "", reviewStatus: "x", basis: "", cureTempC: 100 },
      } as unknown as PairResult,
    ],
  }) as unknown as CrosslinkResult;

describe("B5 DSC 校正欄", () => {
  it("範圍：起始溫度 30–400，速率 0.5–50；空白起始溫度＝不校正", () => {
    expect(dscFieldError("onset", "200")).toBeNull();
    expect(dscFieldError("onset", "29")).not.toBeNull();
    expect(dscFieldError("onset", "401")).not.toBeNull();
    expect(dscFieldError("rate", "0.4")).not.toBeNull();
    expect(dscFieldError("rate", "51")).not.toBeNull();
    expect(dscCalibrationOf("", "10", "")).toBeNull();
    expect(dscCalibrationOf("200", "abc", "")).toBeNull();
    expect(dscCalibrationOf("200", "10", "r1")).toEqual({ ruleId: "r1", onsetC: 200, rateKMin: 10 });
    expect(dscCalibrationOf("200", "10", "")).toEqual({ onsetC: 200, rateKMin: 10 });
  });
  it("欄位檢查規則（工作台）與存取：預設不校正、舊存檔沒有這些欄位也能開", () => {
    expect(checkField("dscOnset", "200")).toBeNull();
    expect(checkField("dscOnset", "5")).not.toBeNull();
    const d = defaultAnalysisSettings();
    expect(d.dscOnsetText).toBe("");
    expect(d.dscRateText).toBe("10");
    expect(settingsFromSaved({ conversionText: "90" }).dscOnsetText).toBe("");
    const s = settingsFromSaved({ dscOnsetText: "200", dscRateText: "5", dscRuleId: "r1" });
    expect([s.dscOnsetText, s.dscRateText, s.dscRuleId]).toEqual(["200", "5", "r1"]);
    const f: Formulation = { schemaVersion: 1, name: "x", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };
    expect(analysisInputKey(f, { ...d, dscOnsetText: "200" })).not.toBe(analysisInputKey(f, d));
  });
});

describe("B4、B6 起始溫度與 95 %", () => {
  // 任務 P8-45：原本「反應達 95 % 約需 X °C」是獨立的一列（place onset95），改為併入起始溫度的說明；起始溫度的列名加「（約 5 % 反應）」，值不變
  it("± 用引擎給的值；反應達 95 % 約需 X °C 併入起始溫度的說明（不再獨立一列）", () => {
    expect(onsetText({ onsetC: 177.6, pmC: 30, cureTimeMin: 60 })).toBe("約 178 ± 30 °C（硬化 60 分鐘）");
    expect(onsetText({ onsetC: 177.6, pmC: 30, cureTimeMin: 3 })).toBe("約 178 ± 30 °C（硬化 180 秒）");
    const entries = onsetEntries(result(est()));
    expect(entries.map((e) => e.place)).toEqual(["onset"]);
    expect(entries[0].item.label).toBe("交聯起始溫度（約 5 % 反應）");
    expect(entries[0].item.details?.some((l) => typeof l === "string" && l.startsWith("反應達 95 % 約需 238 ± 30 °C"))).toBe(true);
    expect("onset95" in FORMULA_PLACEMENT).toBe(false);
    expect(FORMULA_PLACEMENT.onset.label).toBe("交聯起始溫度（約 5 % 反應）");
  });
  it("沒換算 95 % 時不列這一列；說明寫出鄰位修正與實測值", () => {
    expect(onsetEntries(result(est({ t95C: null, converted: false, pmC: null }))).map((e) => e.place)).toEqual(["onset"]);
    const lines = onsetDetailLines("反應", { source: "", onsetEstimate: est({ orthoShare: 1, orthoFactor: 0.28, isothermalBeforeOrthoC: 151.9, userDsc: true, tableOnsetC: 230 }) });
    expect(lines.some((l) => l.includes("兩個鄰位都被取代") && l.includes("0.28"))).toBe(true);
    expect(lines.some((l) => l.includes("你的實測 DSC"))).toBe(true);
    expect(lines.some((l) => l.includes("95 %"))).toBe(true);
  });
});

describe("C3 固化後（環氧網路）", () => {
  const cured: CureTdCured = {
    status: "ok", name: "固化後（環氧網路）", tdK: 631.15, tdC: 358, level: 95, levelLabel: "Td95（失重 5 %）", uncertainty: { value: 30 }, note: "公開值平均",
    levels: { "95": { tdK: 631.15, tdC: 358 }, "50": { tdK: 700, tdC: 427 } }, t0K: 700, method: "curedEpoxy", methodLabel: "環氧網路公開值", epoxyWtPct: 40, epoxyNames: ["環氧"], minWtPct: 20,
  };
  it("有值才有這一列；沒有（none）就沒有", () => {
    const e = curedTdEntries(cured);
    expect(e).toHaveLength(1);
    expect(e[0].place).toBe("td-cured");
    expect(e[0].item.value).toBe("358");
    expect(e[0].item.pm).toBe("30");
    expect(FORMULA_PLACEMENT["td-cured"]).toBeDefined();
    expect(curedTdEntries({ status: "none", reason: "x" })).toEqual([]);
    expect(curedTdEntries(null)).toEqual([]);
  });
  it("有這一列時，成分明細的分解溫度列標為「固化前各成分」；沒有時照舊", () => {
    const d: DetailEntry = { group: "thermal", table: "main", row: "分解溫度 Td95（失重 5 %）", rowOrder: 0, col: "a", colLabel: "A", colOrder: 0, item: { key: "a-td", label: "x", value: "300" } };
    const withCured = labelTdBeforeCure(curedTdEntries(cured), [d]);
    expect(withCured[0].row).toContain("固化前各成分");
    expect(labelTdBeforeCure([], [d])[0].row).toBe(d.row);
    expect(labelTdBeforeCure(curedTdEntries(cured), withCured)[0].row.match(/固化前各成分/g)).toHaveLength(1);
  });
  it("A6：有固化後的值就拿它比，沒有就比各成分", () => {
    const curedEntry = curedTdEntries(cured)[0] as FormulaEntry;
    const comp: DetailEntry = { group: "thermal", table: "main", row: "分解溫度", rowOrder: 0, col: "p1", colLabel: "P", colOrder: 0, item: { key: "p1-td", label: "分解溫度 Td95（失重 5 %）— P", value: "200", unit: "°C" } };
    const base = (f: FormulaEntry[]): RuleInput => ({ formula: f, detail: [comp], conversionText: "100", cureTempText: "180", solidIds: new Set(["p1"]) });
    // 各成分 200 °C 時 180 °C 已進 100 °C 內；固化後 358 °C 時 180 °C 不觸發
    expect(evaluateRules(base([])).map((s) => s.rule)).toContain("A6");
    expect(evaluateRules(base([curedEntry])).map((s) => s.rule)).not.toContain("A6");
    const hot: RuleInput = { ...base([curedEntry]), cureTempText: "300" };
    const s = evaluateRules(hot).find((x) => x.rule === "A6");
    expect(s?.basis.key).toBe("td-cured");
  });
});
