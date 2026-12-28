// @ts-nocheck 專案沒有安裝 @types/node；沿用 p8-21.test.ts 的做法，型別檢查略過。
// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-49：畫面端——只有光酸時的催化劑說明、「完全反應後殘留」名稱、固化後 Td 的名稱（環氧／環氧網路）。
// 只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, PairResult } from "../../src/core/crosslink/types";
import { SCAN_OPTIONS } from "../../src/core/crosslink/layer1/stoich";
import { pairDetailEntries } from "../../src/ui/crosslink/CrosslinkPage";
import { curedTdEntries } from "../../src/ui/crosslink/CureCard";
import { scanLabel } from "../../src/ui/crosslink/Layer1Cards";
import { onsetEntries } from "../../src/ui/crosslink/onsetItem";
import { FORMULA_PLACEMENT } from "../../src/ui/results/layout";
import type { CureTdCured } from "../../src/ui/engine/crosslinkEngine";

function pair(over: Record<string, unknown> = {}, text = "照光後會反應"): PairResult {
  return {
    ruleId: "glycoluril+hydroxyl.phenolic",
    reactionLabel: "N-烷氧甲基–酚羥基 縮合",
    groupAName: "N-烷氧甲基（例如甘脲）",
    groupBName: "酚羥基",
    a: { componentId: "g", name: "甘脲", groupId: "nalkoxymethyl.amide", isPolymer: false, f: 4, perUnit: null, perChain: null },
    b: { componentId: "p", name: "酚樹脂", groupId: "hydroxyl.phenolic", isPolymer: true, f: 8, perUnit: 1, perChain: 0 },
    self: false,
    kind: "network",
    catalyst: { status: "missing", message: "需要強酸（磺酸或磷酸），但配方沒有這一類成分；有光酸，照光後會產生酸", role: "必需", className: "強酸（磺酸或磷酸）", hits: [] },
    temperature: "尚無文獻資料",
    judgement: {
      text,
      level: "ok",
      onsetC: 95,
      onsetKind: "catalyzed",
      reactionName: "N-烷氧甲基＋酚羥基",
      catalystRole: "必需",
      catalystClass: "強酸（磺酸或磷酸）",
      catalystAdded: false,
      catalystHits: [],
      basis: "有酸時 95 °C",
      source: "某專利",
      notes: "估計值",
      reviewStatus: "pending",
      cureTempC: 110,
      onsetEstimate: { onsetC: 95, pmC: null, converted: false, kind: "catalyzed", basisType: "恆溫", dscC: 95, rateKMin: null, eaKJMol: null, correctedC: null, catMolPct: null, refMolPct: null, order: null, ratio: null, isothermalC: null, equivalentTimeMin: null, cureTimeMin: 1, notes: [] },
      ...over,
    },
  };
}

function result(pairs: PairResult[]): CrosslinkResult {
  return { modelName: "x", confidence: "direct", verdict: "network", pairs, nonParticipants: [], components: [], markedAtoms: {}, markedUnitAtoms: {}, markedEndAtoms: {}, warnings: [] } as unknown as CrosslinkResult;
}

const lines = (p: PairResult) => (pairDetailEntries(result([p]))[0].item.details ?? []).filter((x): x is string => typeof x === "string");

describe("只有光酸的反應細節", () => {
  it("催化劑那一行寫「沒有強酸，但有光酸產生劑」", () => {
    const d = lines(pair({ photoOnly: true, photoHits: [{ id: "t", name: "TPS" }] })).join("\n");
    expect(d).toContain("必需「強酸（磺酸或磷酸）」；配方沒有這一類成分，但有光酸產生劑（TPS），照光後才會產生酸");
    expect(d).toContain("判定：照光後會反應");
  });
  it("兩者都沒有時（甘脲）補「也可以用光酸產生劑」；有強酸時照舊", () => {
    expect(lines(pair({ catalystNote: "也可以用光酸產生劑" }, "可能不反應：缺少強酸（磺酸或磷酸）")).join("\n")).toContain("配方沒有這一類成分；也可以用光酸產生劑");
    const hot = lines(pair({ catalystAdded: true, catalystHits: [{ id: "a", name: "PTSA" }] }, "會反應")).join("\n");
    expect(hot).toContain("已加入（PTSA）");
    expect(hot).not.toContain("光酸產生劑");
  });
  it("優化頁的建議：只有光酸時視為已有催化劑，建議改硬化溫度而不是再加強酸", () => {
    const meta = pairDetailEntries(result([pair({ photoOnly: true, photoHits: [{ id: "t", name: "TPS" }], level: "warn" }, "照光後可能不反應：硬化溫度低於約 95 °C")]))[0].item.meta;
    expect(meta.catalystAdded).toBe(true);
    expect(pairDetailEntries(result([pair({ level: "warn" }, "可能不反應：缺少強酸（磺酸或磷酸）")]))[0].item.meta.catalystAdded).toBe(false);
  });
  it("交聯起始溫度一列不列只有光酸的反應（需要照光）", () => {
    const only = onsetEntries(result([pair({ photoOnly: true, photoHits: [{ id: "t", name: "TPS" }] })]));
    expect(JSON.stringify(only)).not.toContain("N-烷氧甲基＋酚羥基：");
    const hot = onsetEntries(result([pair({ catalystAdded: true, catalystHits: [{ id: "a", name: "PTSA" }] }, "會反應")]));
    expect(JSON.stringify(hot)).toContain("95");
  });
});

describe("完全反應後殘留", () => {
  it("結果頁版面的名稱", () => {
    expect(FORMULA_PLACEMENT["res-a"].label).toBe("完全反應後殘留");
    expect(FORMULA_PLACEMENT["res-b"].label).toBe("完全反應後殘留");
  });
  it("優化頁用同樣名稱；TypeScript 的掃描選項（黃金檔對照）沒有動", () => {
    const residual = SCAN_OPTIONS.filter((o) => o.property.startsWith("residual"));
    expect(residual.map((o) => o.label)).toEqual(["殘留官能基：A 側（最小）", "殘留官能基：B 側（最小）", "殘留官能基：兩類合計（最小）"]);
    expect(residual.map((o) => scanLabel(o.label))).toEqual(["完全反應後殘留：A 側（最小）", "完全反應後殘留：B 側（最小）", "完全反應後殘留：兩類合計（最小）"]);
    expect(scanLabel("凝膠轉化率（最小）")).toBe("凝膠轉化率（最小）");
  });
});

describe("固化後 Td 的名稱", () => {
  const cured = (name: string): CureTdCured => ({
    status: "ok", name, tdK: 631.15, tdC: 358, level: 95, levelLabel: "Td95（失重 5 %）", uncertainty: { value: 30 }, note: "公開值平均",
    levels: { "95": { tdK: 631.15, tdC: 358 } }, t0K: 700, method: "curedEpoxy", methodLabel: "環氧網路公開值", epoxyWtPct: 40, epoxyNames: ["環氧"], minWtPct: 20,
  });
  it("標題與說明用引擎給的名稱，數值不變", () => {
    const a = curedTdEntries(cured("固化後（環氧網路）"))[0].item;
    const b = curedTdEntries(cured("固化後（環氧）"))[0].item;
    expect(a.label).toBe("分解溫度 Td95（失重 5 %）— 固化後（環氧網路）");
    expect(b.label).toBe("分解溫度 Td95（失重 5 %）— 固化後（環氧）");
    expect(b.details[0]).toContain("固化後（環氧）：Td95（失重 5 %）");
    expect({ ...b, label: "", details: [] }).toEqual({ ...a, label: "", details: [] });
  });
});
