// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-39：硬化時間設定、送進引擎的欄位、結果頁「交聯起始溫度」一列與點開的說明、要算哪些、方法目錄。只檢查程式與資料結構（D17）。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, OnsetEstimate, PairResult } from "../../src/core/crosslink/types";
import { cureTimeMinOf, cureTimeSecOf, DEFAULT_CURE_TIME_SEC_TEXT } from "../../src/ui/crosslink/cureText";
import { ONSET_CONVERSION_NOTE, ONSET_NOT_FULL_CURE, ONSET_PKA_NOTE, ONSET_SIMILAR_NOTE, onsetItem, onsetText } from "../../src/ui/crosslink/onsetItem";
import { pairDetailEntries } from "../../src/ui/crosslink/CrosslinkPage";
import { analyzeBody, compositionMassRel } from "../../src/ui/engine/crosslinkEngine";
import { defaultAnalysisSettings, settingsFromSaved } from "../../src/ui/results/analysis";
import { FORMULA_PLACEMENT } from "../../src/ui/results/layout";
import { SELECTION_ITEMS, DEPENDS } from "../../src/ui/results/selection";
import { checkField } from "../../src/ui/workbench/fieldRules";
import { METHODS, methodOf } from "../../src/core/methods/catalog";
import type { Formulation } from "../../src/core/formulation/types";

const est = (over: Partial<OnsetEstimate> = {}): OnsetEstimate => ({
  onsetC: 177.6,
  pmC: 15,
  converted: true,
  kind: "uncatalyzed",
  basisType: "DSC",
  dscC: 230,
  rateKMin: 10,
  eaKJMol: 130,
  correctedC: null,
  catMolPct: null,
  refMolPct: null,
  order: null,
  ratio: null,
  isothermalC: 177.6,
  equivalentTimeMin: 1.62,
  cureTimeMin: 60,
  notes: [],
  ...over,
});

function pair(name: string, e: OnsetEstimate | null, over: Partial<PairResult["judgement"]> = {}): PairResult {
  return {
    ruleId: name,
    reactionLabel: "環氧基–酚羥基 開環加成",
    groupAName: "環氧基",
    groupBName: "酚羥基",
    a: { componentId: "a", name: "環氧樹脂", groupId: "ether.epoxide", isPolymer: false, f: 2, perUnit: null, perChain: null },
    b: { componentId: "b", name: "酚醛", groupId: "hydroxyl.phenolic", isPolymer: false, f: 3, perUnit: null, perChain: null },
    self: false,
    kind: "network",
    catalyst: { status: "missing", message: "可用三級胺、咪唑或膦加速，但配方沒有這一類成分", role: "加速", className: "三級胺、咪唑或膦", hits: [] },
    temperature: "尚無文獻資料",
    judgement: {
      text: "可能不反應：未加三級胺、咪唑或膦，硬化 60 分鐘約需 178 ± 15 °C 以上才開始反應",
      level: "warn",
      onsetC: e === null ? null : e.onsetC,
      onsetKind: e === null ? null : e.kind,
      onsetPmC: e === null ? null : e.pmC,
      cureTimeMin: 60,
      onsetEstimate: e,
      reactionName: name,
      catalystRole: "加速",
      catalystClass: "三級胺、咪唑或膦",
      catalystAdded: false,
      catalystHits: [],
      basis: "無催化：DSC 起始溫度",
      source: "某專利 Table 2",
      notes: "",
      reviewStatus: "pending",
      cureTempC: 150,
      ...over,
    },
  };
}

function result(pairs: PairResult[]): CrosslinkResult {
  return {
    modelName: "反應規則表（交聯第 0 層）",
    confidence: "direct",
    verdict: "network",
    pairs,
    nonParticipants: [],
    components: [],
    markedAtoms: {},
    markedUnitAtoms: {},
    markedEndAtoms: {},
    warnings: [],
    pendingReview: { rules: [], groups: [] },
  } as unknown as CrosslinkResult;
}

describe("硬化時間設定（第 6 點）", () => {
  // 任務 P8-45：單位改為秒（原：預設 60 分鐘、範圍 1–600 分鐘；舊專案檔沒有這欄用 60 分鐘）。舊專案檔的分鐘換成秒（60 → 3600），結果與升級前相同
  it("預設 180 秒、範圍 1–36,000 秒；舊專案檔的分鐘換成秒，沒有這欄用 3600 秒（升級前的 60 分鐘）", () => {
    expect(DEFAULT_CURE_TIME_SEC_TEXT).toBe("180");
    expect(defaultAnalysisSettings().cureTimeSecText).toBe("180");
    expect(settingsFromSaved({ conversionText: "90", cureTempText: "150" }).cureTimeSecText).toBe("3600");
    expect(settingsFromSaved({ cureTimeText: "120" }).cureTimeSecText).toBe("7200");
    expect(settingsFromSaved({ cureTimeText: "60" }).cureTimeSecText).toBe("3600");
    expect(settingsFromSaved({ cureTimeText: "0.5" }).cureTimeSecText).toBe("30");
    expect(settingsFromSaved({ cureTimeSecText: "90", cureTimeText: "60" }).cureTimeSecText).toBe("90");
    expect(settingsFromSaved({ cureTimeText: 5 }).cureTimeSecText).toBe("3600");
    // 之後只存新欄位
    expect(Object.keys(settingsFromSaved({ cureTimeText: "60" }))).not.toContain("cureTimeText");
    expect(checkField("cureTime", "1")).toBeNull();
    expect(checkField("cureTime", "36000")).toBeNull();
    expect(checkField("cureTime", "0.5")).toContain("超出範圍");
    expect(checkField("cureTime", "36001")).toContain("超出範圍");
    expect(checkField("cureTime", "abc")).toContain("必須是數字");
  });
  it("文字轉秒與引擎的分鐘：空白、不是數字、超出範圍都用 180 秒", () => {
    expect(cureTimeSecOf("90")).toBe(90);
    expect(cureTimeSecOf(" 1,0 ")).toBe(10);
    expect(cureTimeMinOf("180")).toBe(3);
    expect(cureTimeMinOf("3600")).toBe(60);
    for (const t of [undefined, "", "  ", "x", "0", "36001", "-5"]) expect(cureTimeSecOf(t)).toBe(180);
  });
});

describe("送進引擎的欄位", () => {
  const comps = [
    { id: "a", name: "A", canonicalSmiles: "CCO", category: "Resin" },
    { id: "b", name: "B", canonicalSmiles: "CCN", category: "Catalyst/Initiator" },
  ];
  it("硬化時間與各成分的相對質量一起送；沒給就不送", () => {
    const body = analyzeBody(comps, { a: 46.07, b: 45.08 }, 150, { cureTimeMin: 90, massRel: { a: 60, b: 1.5 } }) as { cureTimeMin?: number; components: { id: string; massRel?: number }[] };
    expect(body.cureTimeMin).toBe(90);
    expect(body.components.map((c) => c.massRel)).toEqual([60, 1.5]);
    const none = analyzeBody(comps, {}, null) as { cureTimeMin?: number; components: { massRel?: number }[] };
    expect(none.cureTimeMin).toBeUndefined();
    expect(none.components.every((c) => c.massRel === undefined)).toBe(true);
    expect((analyzeBody(comps, {}, null, { cureTimeMin: 0 }) as { cureTimeMin?: number }).cureTimeMin).toBeUndefined();
  });
  it("相對質量：Solid、Liquid 都以 g 時兩區都有（任務 P8-40）；算不出時為空", () => {
    const f: Formulation = {
      schemaVersion: 1,
      name: "x",
      solid: { unit: "g", components: [{ id: "a", name: "A", canonicalSmiles: "CCO", category: "Resin", amount: 60, isResin: true }, { id: "b", name: "B", canonicalSmiles: "CCN", category: "Catalyst/Initiator", amount: 40 }] },
      liquid: { unit: "g", components: [{ id: "s", name: "S", canonicalSmiles: "CC(C)=O", category: "Solvent", amount: 50 }] },
    } as unknown as Formulation;
    expect(compositionMassRel(f, {})).toEqual({ a: 60, b: 40, s: 50 });
    expect(compositionMassRel(null, {})).toEqual({});
    const mol = { ...f, solid: { ...f.solid, unit: "mol" } } as unknown as Formulation;
    expect(compositionMassRel(mol, {})).toEqual({ s: 50 }); // mol% 需要每分子質量，缺了 Solid 區不計入（Liquid 區自己是 g，仍算得出）
    expect(compositionMassRel(mol, { a: 46.07, b: 45.08 }).a).toBeGreaterThan(0);
  });
});

describe("結果頁「交聯起始溫度」（第 9、10 點）", () => {
  it("一個反應：值是「約 T ± 15 °C（硬化 t 分鐘）」；說明依序列 DSC、修正、換算、活化能、出處，最後一句不等於固化完全", () => {
    const item = onsetItem(result([pair("環氧基＋酚羥基", est())]));
    expect(item.label).toBe("交聯起始溫度（約 5 % 反應）"); // 任務 P8-45：原為「交聯起始溫度」，值不變
    expect(item.value).toBe("約 178 ± 15 °C（硬化 60 分鐘）");
    expect(item.methodId).toBe("reaction.onset_temperature");
    expect(item.status).toBe("估算值"); // 有 ± 15 °C 的模型誤差，不能標「換算值（沒有模型誤差）」
    const d = (item.details ?? []).filter((x): x is string => typeof x === "string");
    const at = (s: string) => d.findIndex((x) => x.includes(s));
    expect(at("DSC 起始溫度 230 °C（升溫速率 10 K/min）")).toBe(0);
    expect(at("恆溫換算值：177.6 °C")).toBeGreaterThan(at("DSC 起始溫度"));
    expect(at("活化能：130 kJ/mol")).toBeGreaterThan(at("恆溫換算值"));
    expect(at("起始溫度的出處：某專利 Table 2")).toBeGreaterThan(at("活化能"));
    // 任務 P8-44：最後依序是「不等於固化完全」、5 % 轉化／95 % 的說明、pKa 不計入的說明（B3、B6）
    expect(d.slice(-4)).toEqual([ONSET_NOT_FULL_CURE, ONSET_CONVERSION_NOTE, ONSET_PKA_NOTE, ONSET_SIMILAR_NOTE]); // 任務 P8-50：最後加「兩個反應的起始溫度相差小於 ± 值時，視為差不多。」
    expect(d.some((x) => x.startsWith("出處："))).toBe(false); // 「出處：」開頭會被收進計算方法頁
  });
  it("催化劑用量修正後的值在 DSC 與恆溫換算之間", () => {
    const e = est({ kind: "catalyzed", onsetC: 77.8, isothermalC: 77.8, correctedC: 136.6, catMolPct: 0.5, refMolPct: 1, dscC: 123, eaKJMol: 69, order: 1, ratio: 0.5 });
    const d = (onsetItem(result([pair("環氧基＋酚羥基", e)])).details ?? []).filter((x): x is string => typeof x === "string");
    const i = d.findIndex((x) => x.startsWith("催化劑用量修正後：136.6 °C"));
    expect(i).toBeGreaterThan(0);
    expect(d[i]).toContain("催化劑 0.5 mol%");
    expect(d[i - 1]).toContain("DSC 起始溫度 123 °C");
    expect(d[i + 1]).toContain("恆溫換算值：77.8 °C");
  });
  it("未換算的值寫「約 T °C」，說明有「未依硬化時間換算」", () => {
    const e = est({ onsetC: 25, pmC: null, converted: false, basisType: "恆溫", dscC: 25, rateKMin: null, eaKJMol: null, isothermalC: null, notes: ["未依硬化時間換算"] });
    const item = onsetItem(result([pair("環氧基＋脂肪族一級胺", e)]));
    expect(item.value).toBe("約 25 °C");
    expect(item.status).toBe("文獻值");
    expect(onsetText(e)).toBe("約 25 °C");
    expect((item.details ?? []).join("\n")).toContain("未依硬化時間換算");
    expect((item.details ?? []).join("\n")).toContain("恆溫實驗值");
  });
  it("多個反應取最低的一個並寫出反應名稱，其餘放在說明；需照光與沒有起始溫度的不列入", () => {
    const high = pair("反應高", est({ onsetC: 178.4 }));
    const low = pair("反應低", est({ onsetC: 61.2, dscC: 123, isothermalC: 61.2 }));
    const photo = pair("光反應", est({ onsetC: 20 }), { catalystClass: "光自由基起始劑（需照光）" });
    const none = pair("沒資料", null);
    const item = onsetItem(result([high, photo, none, low]));
    expect(item.value).toBe("反應低：約 61 ± 15 °C（硬化 60 分鐘）");
    const text = (item.details ?? []).join("\n");
    expect(text).toContain("反應高");
    expect(text).not.toContain("光反應");
    expect(text).not.toContain("沒資料");
    expect(item.meta?.onsetC).toBe(61.2);
  });
  it("沒有資料時照缺值規則：有配對但沒有起始溫度＝缺值；沒有配對＝不適用", () => {
    const missing = onsetItem(result([pair("沒資料", null)]));
    expect(missing.value).toBeNull();
    expect(missing.status).toBe("missing");
    expect(missing.reason).toBeTruthy();
    const none = onsetItem(result([]));
    expect(none.value).toBeNull();
    expect(none.status).toBe("不適用");
  });
  it("同一個反應名稱與數值重複只列一次", () => {
    const item = onsetItem(result([pair("反應", est()), pair("反應", est())]));
    expect(item.value).toBe("約 178 ± 15 °C（硬化 60 分鐘）");
    expect(item.details?.some((x) => typeof x === "string" && x.startsWith("共 "))).toBe(false);
  });
  it("反應細節（每個配對）多了換算過程與硬化時間，meta 帶換算後的起始溫度給優化頁", () => {
    const entries = pairDetailEntries(result([pair("環氧基＋酚羥基", est())]));
    const item = entries[0].item;
    expect(item.meta?.onsetC).toBe(177.6);
    expect(item.meta?.onsetPmC).toBe(15);
    const text = (item.details ?? []).join("\n");
    expect(text).toContain("恆溫換算值");
    expect(text).toContain("硬化時間：60 分鐘");
  });
});

describe("要算哪些、版面、方法目錄", () => {
  it("「交聯起始溫度」在反應類，只有一項，依賴反應判定；結果頁排在反應判定之後", () => {
    const items = SELECTION_ITEMS.filter((i) => i.label === "交聯起始溫度");
    expect(items).toHaveLength(1);
    expect(items[0].category).toBe("reaction");
    expect(DEPENDS[items[0].id]).toContain("reaction.verdict");
    expect(FORMULA_PLACEMENT.onset.section).toBe("reaction");
    expect(FORMULA_PLACEMENT.onset.order).toBeGreaterThan(FORMULA_PLACEMENT.verdict.order);
    expect(FORMULA_PLACEMENT.onset.order).toBeLessThan(FORMULA_PLACEMENT.gel.order);
  });
  it("方法目錄有「起始溫度換算」，寫明誤差依據與限制", () => {
    const m = methodOf("reaction.onset_temperature");
    expect(m).toBeDefined();
    expect(METHODS.filter((x) => x.id === "reaction.onset_temperature")).toHaveLength(1);
    expect(m!.limit).toContain("3.6 °C");
    expect(m!.limit).toContain("12 °C");
    expect(m!.limit).toContain("2 °C 以內");
    expect(m!.limit).toContain("6.6 分鐘");
    expect(m!.limit).toContain("5.2 分鐘");
    expect(m!.limit).toContain("誤差會更大");
    expect(m!.formula).toContain("8.314");
  });
});
