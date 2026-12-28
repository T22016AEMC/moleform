// 任務 P8-47：畫面端——反應溫度與固化後 Td 的配方濃度修正文字。
// 只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, OnsetEstimate } from "../../src/core/crosslink/types";
import type { Formulation } from "../../src/core/formulation/types";
import { ONSET_CONC_LIMIT_NOTE, ONSET_PKA_NOTE, onsetDetailLines } from "../../src/ui/crosslink/onsetItem";
import { curedTdEntries } from "../../src/ui/crosslink/CureCard";
import { cureBody, type CureTdCured } from "../../src/ui/engine/crosslinkEngine";

const est = (over: Partial<OnsetEstimate> = {}): OnsetEstimate => ({
  onsetC: 210.6, pmC: 30, converted: true, kind: "uncatalyzed", basisType: "DSC", dscC: 230, rateKMin: 10, eaKJMol: 130,
  correctedC: null, catMolPct: null, refMolPct: null, order: null, ratio: null, isothermalC: 210.6, equivalentTimeMin: 1.62, cureTimeMin: 3,
  notes: [], t95C: 270, ...over,
});

describe("反應溫度的配方濃度修正說明", () => {
  it("寫出酚 OH 濃度與修正了幾度，並附限制", () => {
    const lines = onsetDetailLines("酚＋環氧", { source: "", onsetEstimate: est({ phenolOhMolKg: 4.711, alcoholOhMolKg: 0, concFactor: 1.88, concShiftC: -9.6 }) });
    expect(lines).toContain("酚 OH 4.71 mol/kg，反應溫度修正 −9.6 °C");
    expect(lines).toContain(ONSET_CONC_LIMIT_NOTE);
    expect(ONSET_CONC_LIMIT_NOTE).toBe("酚越多、脂肪族 OH 越多，反應越快；方向有公開數據支持，幅度尚未用樹脂的 DSC 數據驗證。修正最多 ± 25 °C。");
  });
  it("有脂肪族 OH 時一併寫出；到上限時註明", () => {
    const lines = onsetDetailLines("酚＋環氧", { source: "", onsetEstimate: est({ phenolOhMolKg: 0.471, alcoholOhMolKg: 0.8, concFactor: 0.2, concShiftC: 25 }) });
    expect(lines.some((l) => l === "酚 OH 0.471 mol/kg、脂肪族 OH 0.8 mol/kg，反應溫度修正 ＋25.0 °C（已到修正上限 ± 25 °C）")).toBe(true);
  });
  it("沒有修正（催化劑、實測 DSC、缺資料）就沒有這一行", () => {
    const lines = onsetDetailLines("酚＋環氧", { source: "", onsetEstimate: est({ notes: ["未依配方濃度修正"] }) });
    expect(lines.some((l) => l.includes("反應溫度修正"))).toBe(false);
    expect(lines).toContain("未依配方濃度修正");
  });
  it("pKa 的說明改為酸性影響會反過來", () => {
    expect(ONSET_PKA_NOTE).toBe("酚的 pKa 沒有計入：酸性對速率的影響會隨環境與催化劑反過來（Ishii 等 1963），未加催化劑的樹脂沒有足夠公開數據。");
  });
});

describe("固化後 Td 的環氧連接濃度說明", () => {
  const cured = (over: Partial<Extract<CureTdCured, { status: "ok" }>> = {}): CureTdCured => ({
    status: "ok", name: "固化後（環氧網路）", tdK: 633.9, tdC: 360.76, level: 95, levelLabel: "Td95（失重 5 %）", uncertainty: { value: 50 }, note: "公開值平均",
    levels: { "95": { tdK: 633.9, tdC: 360.76 } }, t0K: 700, method: "curedEpoxy", methodLabel: "環氧網路公開值", epoxyWtPct: 50, epoxyNames: ["環氧"], minWtPct: 20,
    epoxyMolKg: 2.938, tdShiftC: 2.76, ...over,
  });
  it("寫出環氧連接濃度與修正了幾度；± 為 50", () => {
    const item = curedTdEntries(cured())[0].item;
    expect(item.pm).toBe("50");
    expect(item.details?.some((l) => l === "環氧連接濃度 2.94 mol/kg，Td95 起點 358 °C 修正 ＋2.8 °C（最多 ± 20 °C）")).toBe(true);
  });
  it("算不出濃度時維持 358 °C 並說明未依配方修正", () => {
    const item = curedTdEntries(cured({ epoxyMolKg: null, tdShiftC: null, tdC: 358 }))[0].item;
    expect(item.details?.some((l) => typeof l === "string" && l.includes("維持 358 °C") && l.includes("未依配方修正"))).toBe(true);
  });
});

describe("固化預測請求：固化後 Td 需要的官能基資料", () => {
  const result = {
    pairs: [],
    components: [
      { id: "e", name: "e", isPolymer: false, dp: null, molarMass: 340.4, distribution: null, problem: null, units: null, groups: [{ groupId: "ether.epoxide", sites: [[0, 1, 2], [3, 4, 5]] }], unitGroupCounts: {}, endGroupCounts: {}, source: "x" },
      { id: "p", name: "p", isPolymer: true, dp: 9, molarMass: 1000, distribution: null, problem: null, units: [{ smiles: "[*:1]C[*:2]", molFraction: 1 }], groups: [{ groupId: "hydroxyl.phenolic", sites: [[0, 1]] }], unitGroupCounts: { "hydroxyl.phenolic": 1 }, endGroupCounts: {}, source: "y" },
    ],
  } as unknown as CrosslinkResult;
  const f = { solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } } as unknown as Formulation;
  it("成分帶官能基位點（groupId、sites）、每單元與端基的官能基數；位點內容不變", () => {
    const body = cureBody(result, f, null, {}, 250) as { result: { components: Record<string, unknown>[] } };
    expect(body.result.components[0].groups).toEqual([{ groupId: "ether.epoxide", sites: [[0, 1, 2], [3, 4, 5]] }]);
    expect(body.result.components[1].unitGroupCounts).toEqual({ "hydroxyl.phenolic": 1 });
    expect(body.result.components[1].endGroupCounts).toEqual({});
    expect(body.result.components[0].molarMass).toBe(340.4);
    expect(body.result.components[1].dp).toBe(9);
  });
});
