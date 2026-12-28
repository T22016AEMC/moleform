// @ts-nocheck 專案沒有安裝 @types/node；沿用 p8-21.test.ts 的做法，型別檢查略過。
// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-50：畫面端——由起始劑計算的起始溫度說明、「溫度沿用」說明、起始溫度說明最後一句。
// 只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, PairResult } from "../../src/core/crosslink/types";
import { pairDetailEntries } from "../../src/ui/crosslink/CrosslinkPage";
import { ONSET_RADICAL_SOURCE, onsetDetailLines, onsetEntries } from "../../src/ui/crosslink/onsetItem";

const RADICAL = {
  monomerId: "acrylate",
  initiatorId: "azo.nitrile",
  initiatorClass: "腈型偶氮",
  initiatorName: "AIBN",
  concMolKg: 0.0609,
  concDefault: false,
  eKJMol: 94.235,
};

function estimate(over: Record<string, unknown> = {}) {
  return {
    onsetC: 50.4,
    pmC: 20,
    converted: true,
    kind: "catalyzed",
    basisType: "起始劑",
    dscC: null,
    rateKMin: null,
    eaKJMol: 94.235,
    correctedC: null,
    catMolPct: null,
    refMolPct: null,
    order: null,
    ratio: null,
    isothermalC: 50.4,
    equivalentTimeMin: null,
    cureTimeMin: 3,
    notes: [],
    t95C: 99.6,
    userDsc: false,
    radical: RADICAL,
    ...over,
  };
}

function pair(est: unknown, over: Record<string, unknown> = {}): PairResult {
  return {
    ruleId: "acrylate+initiator.thermal",
    reactionLabel: "丙烯酸酯基 自由基聚合",
    groupAName: "丙烯酸酯",
    groupBName: "熱自由基起始劑",
    a: { componentId: "h", name: "HDDA", groupId: "acrylate", isPolymer: false, f: 2, perUnit: null, perChain: null },
    b: { componentId: "i", name: "AIBN", groupId: "initiator.thermal", isPolymer: false, f: 1, perUnit: null, perChain: null },
    self: false,
    kind: "catalyst",
    catalyst: { status: "present", message: "需要熱自由基起始劑；配方含：AIBN", role: "必需", className: "熱自由基起始劑", hits: [{ id: "i", name: "AIBN" }] },
    temperature: "尚無文獻資料",
    judgement: {
      text: "會反應",
      level: "ok",
      onsetC: 50.4,
      onsetKind: "catalyzed",
      reactionName: "丙烯酸酯＋熱自由基起始劑",
      catalystRole: "必需",
      catalystClass: "熱自由基起始劑",
      catalystAdded: true,
      catalystHits: [{ id: "i", name: "AIBN" }],
      basis: "",
      source: "",
      notes: "",
      reviewStatus: "pending",
      cureTempC: 100,
      cureTimeMin: 3,
      onsetEstimate: est,
      ...over,
    },
  };
}

function result(pairs: PairResult[]): CrosslinkResult {
  return { modelName: "x", confidence: "direct", verdict: "catalyst", pairs, nonParticipants: [], components: [], markedAtoms: {}, markedUnitAtoms: {}, markedEndAtoms: {}, warnings: [] } as unknown as CrosslinkResult;
}

describe("由起始劑計算的起始溫度說明", () => {
  it("顯示起始劑類別、用量、活化能與限制；不顯示 DSC 欄位", () => {
    const text = onsetDetailLines("丙烯酸酯＋熱自由基起始劑", pair(estimate()).judgement).join("\n");
    expect(text).toContain("由起始劑分解速率計算");
    expect(text).toContain("AIBN（腈型偶氮）");
    expect(text).toContain("0.0609 mol/kg 固體");
    expect(text).toMatch(/活化能：94\.2\d kJ\/mol/);
    expect(text).toContain("反應達 95 % 約需 100 ± 20 °C");
    expect(text).not.toContain("未計入阻聚劑");
    expect(text).not.toContain("DSC 起始溫度");
    expect(text).not.toContain("表中起始溫度");
    expect(text).toContain(`起始溫度的出處：${ONSET_RADICAL_SOURCE}`);
    expect(ONSET_RADICAL_SOURCE).toBe("IUPAC、Tefera 1997、Nouryon；逐項見計算方法頁");
    expect(text).not.toContain("資料表沒有填");
    expect(text).not.toMatch(/\.csv|same_as/); // 畫面上不出現檔名與欄位名
  });
  it("用量用預設值時說明寫出來", () => {
    const e = estimate({ radical: { ...RADICAL, concMolKg: 0.06, concDefault: true }, notes: ["起始劑用量未知，以 0.06 mol/kg 計"] });
    const text = onsetDetailLines("x", pair(e).judgement).join("\n");
    expect(text).toContain("0.06 mol/kg 固體（預設值）");
  });
  it("使用者填實測 DSC 時照 DSC 的寫法", () => {
    const e = estimate({ basisType: "DSC", dscC: 120, rateKMin: 10, userDsc: true, radical: undefined, tableOnsetC: null });
    const text = onsetDetailLines("x", pair(e).judgement).join("\n");
    expect(text).toContain("DSC 起始溫度 120 °C");
    expect(text).not.toContain("由起始劑分解速率計算");
  });
});

describe("任務 P8-51：點開的說明不含換任何配方都一樣的句子", () => {
  const dsc = estimate({ basisType: "DSC", dscC: 203, rateKMin: 10, eaKJMol: 81, radical: undefined });
  const REMOVED = ["開始反應不等於固化完全", "起始溫度是反應達 5 % 的溫度，不是固化完全", "酚的 pKa 沒有計入", "兩個反應的起始溫度相差小於", "酚越多、脂肪族 OH 越多，反應越快", "未計入阻聚劑、氧氣與自動加速", "溫度沿用"];
  it("sameAs 有值時詳細說明不再加「溫度沿用」", () => {
    const p = pair(dsc, { sameAs: { ruleId: "benzoxazine.ring_opening", name: "苯并㗁𠯤開環" }, text: "接近起始溫度（約 197 ± 30 °C，180 秒），請確認（未加酸）" });
    const d = (pairDetailEntries(result([p]))[0].item.details ?? []).filter((x) => typeof x === "string").join("\n");
    expect(d).not.toContain("溫度沿用");
  });
  it("起始溫度的詳細說明不含被刪掉的句子；由起始劑計算的 9 條說明只剩規定的幾行", () => {
    for (const est of [estimate(), dsc]) {
      const item = onsetEntries(result([pair(est)]))[0].item;
      const text = item.details.filter((x) => typeof x === "string").join("\n");
      for (const s of REMOVED) expect(text).not.toContain(s);
    }
    const lines = onsetDetailLines("丙烯酸酯＋熱自由基起始劑", pair(estimate()).judgement);
    expect(lines.length).toBeLessThanOrEqual(6); // 反應名稱、起始劑與用量、恆溫起始溫度、95 % 溫度、活化能、出處
  });
});
