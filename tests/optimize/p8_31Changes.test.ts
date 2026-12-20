// 任務 P8-31 優化頁 B、C 的「套用」：預覽的改前改後、沒改的成分保持原狀、復原回到逐欄相同；溶劑換算的質量守恆；固含量掃描點。
// 公開代表結構（D75）；不經過 Worker 與引擎（不釘 3D 描述子相關的數值）。
import { describe, expect, it } from "vitest";
import { computeFormulation } from "../../src/core/formulation/compute";
import type { Formulation } from "../../src/core/formulation/types";
import { fromFormulation, toFormulation } from "../../src/ui/formulation/model";
import { canUndo, describeChange, mergeFormulation, type AppliedChange } from "../../src/ui/optimize/changes";
import { solidPoints } from "../../src/ui/optimize/scanAdjust";
import { suggestKey, suggestName, swapMasses, topRows, type SuggestRow } from "../../src/ui/optimize/solventSuggest";

const base = (): Formulation => ({
  schemaVersion: 1,
  name: "測試",
  solid: {
    unit: "g",
    components: [
      { id: "r1", name: "樹脂", canonicalSmiles: "CCO", category: "Resin", amount: 20, isResin: true },
      { id: "r2", name: "硬化劑", canonicalSmiles: "CCN", category: "Crosslinker", amount: 5 },
    ],
  },
  liquid: {
    unit: "g",
    components: [
      { id: "s1", name: "丙酮", canonicalSmiles: "CC(C)=O", category: "Solvent", amount: 60 },
      { id: "s2", name: "甲苯", canonicalSmiles: "Cc1ccccc1", category: "Co-solvent", amount: 15 },
    ],
  },
});

const mw: Record<string, number> = { CCO: 46.07, CCN: 45.08, "CC(C)=O": 58.08, Cc1ccccc1: 92.14 };
const outcomeOf = (f: Formulation) => computeFormulation(f, Object.fromEntries([...f.solid.components, ...f.liquid.components].map((c) => [c.id, mw[c.canonicalSmiles]])), {});

describe("套用與復原", () => {
  it("沒改的成分沿用原本的列（逐欄不變）；改過的才重建", () => {
    const state = fromFormulation(base());
    const next = toFormulation(state); // 實際用法：改過的配方由目前編輯狀態的配方改出來
    next.liquid.components = [{ ...next.liquid.components[0], amount: 40 }, next.liquid.components[1]];
    const merged = mergeFormulation(state, next);
    expect(merged.solidRows).toEqual(state.solidRows);
    expect(merged.solidRows[0]).toBe(state.solidRows[0]);
    expect(merged.liquidRows[1]).toBe(state.liquidRows[1]);
    expect(merged.liquidRows[0]).not.toBe(state.liquidRows[0]);
    expect(toFormulation(merged).liquid.components[0].amount).toBe(40);
  });
  it("預覽只標有改的列；單位與總重等整體設定改變列在 notes", () => {
    const state = fromFormulation(base());
    const next = toFormulation(state);
    next.liquid.components = [{ ...next.liquid.components[0], amount: 40 }, next.liquid.components[1]];
    const s = describeChange(state, mergeFormulation(state, next));
    expect(s.rows.filter((r) => r.changed).map((r) => r.name)).toEqual(["丙酮"]);
    const changed = s.rows.find((r) => r.name === "丙酮")!;
    expect(changed.before).toContain("60");
    expect(changed.after).toContain("40");
    expect(s.notes).toEqual([]);
    // 沒有任何改變
    expect(describeChange(state, state).rows.every((r) => !r.changed)).toBe(true);
  });
  it("復原＝換回套用前的整份編輯狀態（同一個物件）；套用後又改了配方就不再提供復原", () => {
    const before = fromFormulation(base());
    const next = base();
    next.liquid.components = [{ ...next.liquid.components[0], amount: 40 }, next.liquid.components[1]];
    const after = mergeFormulation(before, next);
    const applied: AppliedChange = { label: "x", before, after };
    expect(canUndo(applied, after)).toBe(true);
    expect(canUndo(applied, { ...after })).toBe(false);
    expect(canUndo(null, after)).toBe(false);
    // 復原後逐欄相同
    expect(toFormulation(applied.before)).toEqual(base());
  });
});

describe("B 溶劑建議的排序與名稱", () => {
  const row = (ids: string[], pct: number[], red: number, bp: (number | null)[], visc: number | null): SuggestRow => ({
    kind: ids.length === 1 ? "single" : "pair",
    solvents: ids.map((id) => ({ id, nameZh: id, nameEn: id })),
    volumePct: pct,
    ra: 1,
    red,
    hsp: { deltaD: 1, deltaP: 1, deltaH: 1 },
    boilingPoint: bp.map((value) => ({ value, unit: "°C" })),
    viscosity: { value: visc },
    reviewStatus: "pending",
  });
  const rows = [row(["a"], [100], 0.5, [100], 1), row(["b"], [100], 0.2, [80], 3), row(["c"], [100], 0.9, [60], null), row(["a", "b"], [30, 70], 0.4, [100, 80], 2)];
  it("RED、沸點（雙溶劑取較低）、黏度（缺值排最後）各自由小到大；只取前 N 個", () => {
    expect(topRows(rows, "red").map(suggestName)).toEqual(["b", "a ＋ b（30:70）", "a", "c"]);
    expect(topRows(rows, "boiling").map(suggestName)).toEqual(["c", "b", "a ＋ b（30:70）", "a"]);
    expect(topRows(rows, "viscosity").map(suggestName)).toEqual(["a", "a ＋ b（30:70）", "b", "c"]);
    expect(topRows(rows, "red", 2)).toHaveLength(2);
  });
  it("候選的鍵含溶劑與比例", () => {
    expect(suggestKey(rows[3])).toBe("a+b@30:70");
  });
});

describe("套用溶劑：Liquid 總質量不變", () => {
  it("雙溶劑依體積比與密度換成質量，加總等於原總質量；單一溶劑就是總質量", () => {
    const m = swapMasses(75, [30, 70], [0.79, 0.87]);
    expect(m[0] + m[1]).toBeCloseTo(75, 9);
    expect(m[0] / m[1]).toBeCloseTo((0.3 * 0.79) / (0.7 * 0.87), 9);
    expect(swapMasses(75, [100], [0.95])).toEqual([75]);
  });
});

describe("固含量掃描點", () => {
  it("Solid 不變、Liquid 總量改變；溶劑間比例不變；固含量 10–90 % 九點加目前", () => {
    const f = base();
    const out = outcomeOf(f);
    const r = solidPoints(f, out);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.value.map((p) => p.x).slice(0, 9)).toEqual([10, 20, 30, 40, 50, 60, 70, 80, 90]);
    const last = r.value[r.value.length - 1];
    expect(last.kind).toBe("current");
    expect(last.x).toBeCloseTo(25 / 100 * 100, 6); // 25 g 固體 ÷ 100 g 總量
    for (const p of r.value.filter((q) => q.kind === "grid")) {
      const liquid = p.formulation.liquid.components.map((c) => c.amount);
      const sum = liquid[0] + liquid[1];
      expect(25 / (25 + sum)).toBeCloseTo(p.x / 100, 4);
      expect(liquid[0] / liquid[1]).toBeCloseTo(4, 3);
      expect(p.formulation.solid).toEqual(f.solid);
    }
  });
  it("沒有 Liquid 或沒有實際用量時給原因，不給點", () => {
    const f = base();
    f.liquid.components = [];
    const r = solidPoints(f, outcomeOf(f));
    expect(r.ok).toBe(false);
  });
});
