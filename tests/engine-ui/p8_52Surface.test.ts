// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-52：聚合物的表面張力只顯示 gamma（值與 ±），說明不列三組 Parachor；共聚物請求附全部單元。
import { describe, expect, it } from "vitest";
import { polymerSurfaceItem } from "../../src/ui/engine/ViscositySurfaceBlocks";
import { surfaceTensionRequest } from "../../src/ui/engine/viscositySurfaceRequests";
import { allExplainLines, cellText, explainItem } from "../../src/ui/results/explain";

const q = (value: number | null, over: Record<string, unknown> = {}) => ({ value, unit: "mN/m", source: "出處 X", status: "predicted", ...over }) as never;

describe("表面張力請求（任務 P8-52）", () => {
  it("共聚物附全部單元與比例基準；均聚物與小分子的請求本文不變", () => {
    const units = [{ smiles: "*CC(*)c1ccccc1", fraction: 50 }, { smiles: "*CC(*)(C)C(=O)OC", fraction: 50 }];
    expect(surfaceTensionRequest("*CC(*)c1ccccc1", { polymer: { units, fractionBasis: "wt" } as never })).toEqual({
      path: "/surface-tension",
      body: { smiles: "*CC(*)c1ccccc1", temperatureC: 25, units, fractionBasis: "wt" },
    });
    expect(surfaceTensionRequest("*CC(*)c1ccccc1", { polymer: { mwInput: 100000 } as never })).toEqual({ path: "/surface-tension", body: { smiles: "*CC(*)c1ccccc1", temperatureC: 25 } });
    expect(surfaceTensionRequest("CCC(C)=O", {} as never)).toEqual({ path: "/surface-tension", body: { smiles: "CCC(C)=O", temperatureC: 25 } });
  });
});

describe("聚合物的表面張力一格（任務 P8-52）", () => {
  it("新方法：值與 ±、methodId 用 surface.solid_descriptor；說明只有數值與出處，沒有 Parachor", () => {
    const item = polymerSurfaceItem("st-p", "表面張力— 樹脂", q(42.4, { uncertainty: { value: 3.2, basis: "26 個已知聚合物留一法" } }), undefined);
    expect(item.value).toBe(42.4);
    expect(item.methodId).toBe("surface.solid_descriptor");
    expect(cellText(item).text).toBe("42.4 ± 3.2 mN/m");
    const lines = allExplainLines(explainItem(item)).join("\n");
    expect(lines).toContain("42.4 mN/m");
    expect(item.details).toContain("來源：出處 X"); // 「來源」開頭的行由說明視窗的方法欄顯示（explainItem 的通用行過濾）
    expect(lines).not.toContain("Parachor");
    expect(lines).not.toContain("Sugden");
  });
  it("書 Table 8.7 的文獻值：沒有 ±、methodId 用 surface.solid_table", () => {
    const item = polymerSurfaceItem("st-p", "表面張力— PMMA", q(41.1, { status: "literature" }), undefined);
    expect(item.methodId).toBe("surface.solid_table");
    expect(item.pm).toBeUndefined();
    expect(cellText(item).text).toBe("41.1 mN/m");
  });
  it("共聚物：說明寫單元組成", () => {
    const comp = { polymer: { units: [{ smiles: "A", fraction: 30 }, { smiles: "B", fraction: 70 }], fractionBasis: "wt" } } as never;
    const lines = allExplainLines(explainItem(polymerSurfaceItem("st-p", "表面張力— 共聚物", q(40), comp))).join("\n");
    expect(lines).toContain("單元組成（質量比例）：A 30；B 70");
  });
  it("算不出：整格缺值並寫原因", () => {
    const item = polymerSurfaceItem("st-p", "表面張力— 樹脂", q(null, { reason: "沒有結構", status: "missing" }), undefined);
    expect(item.value).toBeNull();
    expect(item.status).toBe("missing");
    expect(item.reason).toBe("沒有結構");
  });
});
