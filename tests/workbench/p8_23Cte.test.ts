// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-23：結果頁熱膨脹顯示線膨脹係數 β（＝ α ÷ 3），體膨脹係數 α 放說明。只檢查程式行為（D17）；數值是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { methodOf } from "../../src/core/methods/catalog";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { unitRows } from "../../src/ui/engine/propertyRows";
import { alphaLine, catalogItems } from "../../src/ui/results/propertyCatalog";
import { explainItem } from "../../src/ui/results/explain";
import { cellText } from "../../src/ui/results/explain";

const q = (value: number | null, pct = 8) => ({
  value,
  unit: "K⁻¹",
  source: "測試",
  status: value === null ? "missing" : "predicted",
  ...(value === null ? {} : { uncertainty: { value: (Math.abs(value) * pct) / 100, unit: "", basis: "測試" } }),
});

function cteReply(alpha: { r: number; g: number; gt: number | null }): EngineReply {
  return {
    ok: true,
    status: 200,
    body: {
      ok: true,
      quantities: {
        rubberyAlpha: q(alpha.r),
        rubberyBeta: q(alpha.r / 3),
        glassyAlpha: q(alpha.g),
        glassyBeta: q(alpha.g / 3),
        glassyFromTgAlpha: q(alpha.gt),
        glassyFromTgBeta: q(alpha.gt === null ? null : alpha.gt / 3),
      },
    },
  };
}

const rowsFor = (alpha: { r: number; g: number; gt: number | null }) => unitRows({ "/cte": cteReply(alpha) }, true);
const byKey = (rows: ReturnType<typeof rowsFor>, key: string) => rows.find((r) => r.key === key)!;

describe("熱膨脹列改讀線膨脹係數 β", () => {
  it("三列的值是引擎的 Beta（＝ α ÷ 3），α 放在 alpha 欄", () => {
    const rows = rowsFor({ r: 6.25e-4, g: 2.8125e-4, gt: 2.712869e-4 });
    expect(byKey(rows, "cte-rubbery").quantity.value).toBeCloseTo(6.25e-4 / 3, 15);
    expect(byKey(rows, "cte-glassy").quantity.value).toBeCloseTo(2.8125e-4 / 3, 15);
    expect(byKey(rows, "cte-glassy-tg").quantity.value).toBeCloseTo(2.712869e-4 / 3, 15);
    expect(byKey(rows, "cte-rubbery").alpha).toBe(6.25e-4);
    expect(byKey(rows, "cte-glassy-tg").alpha).toBe(2.712869e-4);
  });
  it("± 也是 β 的（相對誤差不變，絕對值 ÷ 3）", () => {
    const rows = rowsFor({ r: 6.25e-4, g: 2.8125e-4, gt: 2.7e-4 });
    const r = byKey(rows, "cte-rubbery").quantity;
    expect((r.uncertainty as { value: number }).value / (r.value as number)).toBeCloseTo(0.08, 12);
  });
  it("缺值的列沒有 alpha", () => {
    const rows = rowsFor({ r: 6.25e-4, g: 2.8125e-4, gt: null });
    expect(byKey(rows, "cte-glassy-tg").quantity.value).toBeNull();
    expect(byKey(rows, "cte-glassy-tg").alpha).toBeUndefined();
  });
});

describe("結果頁的名稱、數字與說明", () => {
  const comp = { id: "c1", name: "樣本", polymer: true };
  const items = (alpha: { r: number; g: number; gt: number | null }) => {
    const t = catalogItems({ components: [comp], byComponent: { c1: rowsFor(alpha) }, formulation: null, rh: 0.5 }).thermal ?? [];
    return { up: t.find((i) => i.key === "c1-cte-r")!, down: t.find((i) => i.key === "c1-cte-g")! };
  };
  it("名稱「線膨脹係數 CTE（Tg 以上／以下）」，單位 ppm/K，數字是 α 的三分之一", () => {
    const { up, down } = items({ r: 6.25e-4, g: 2.8125e-4, gt: 2.71287e-4 });
    expect(up.label).toBe("線膨脹係數 CTE（Tg 以上）— 樣本");
    expect(down.label).toBe("線膨脹係數 CTE（Tg 以下）— 樣本");
    const u = cellText(up);
    expect(u.text).toBe("208 ± 17 ppm/K");
    // Tg 以下：兩種算法的範圍（90.4–93.8 ppm/K）
    expect(cellText(down).text).toContain("ppm/K");
    expect(cellText(down).text).toMatch(/^90\.4–93\.8/);
  });
  it("點數字的說明有一行體膨脹係數 α（＝ 3 × 線膨脹係數，書式 4.9）", () => {
    const { up, down } = items({ r: 6.25e-4, g: 2.8125e-4, gt: 2.71287e-4 });
    expect(explainItem(up).lines).toContain("體膨脹係數 α ＝ 625 ppm/K（＝ 3 × 線膨脹係數，書式 4.9）");
    expect(explainItem(down).lines).toContain("體膨脹係數 α ＝ 271–281 ppm/K（＝ 3 × 線膨脹係數，書式 4.9）");
  });
  it("只有一種算法有值時，α 只列那一個", () => {
    const { down } = items({ r: 6.25e-4, g: 2.8125e-4, gt: null });
    expect(explainItem(down).lines).toContain("體膨脹係數 α ＝ 281 ppm/K（＝ 3 × 線膨脹係數，書式 4.9）");
  });
  it("alphaLine：沒有值不寫", () => {
    expect(alphaLine([undefined])).toBeNull();
  });
});

describe("方法目錄", () => {
  it("cte.rubbery、cte.glassy 的名稱與算式寫明 β ＝ α ÷ 3，畫面顯示 β", () => {
    for (const id of ["cte.rubbery", "cte.glassy"]) {
      const m = methodOf(id)!;
      expect(m.prop).toMatch(/^線膨脹係數 CTE（Tg 以[上下]）$/);
      expect(m.formula).toContain("β ＝ α ÷ 3，畫面顯示 β");
    }
  });
});
