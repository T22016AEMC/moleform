// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-52：聚合物的表面張力只顯示 gamma（值與 ±），說明不列三組 Parachor；共聚物請求附全部單元。
import { describe, expect, it } from "vitest";
import { liquidSurfaceItem, polymerSurfaceItem } from "../../src/ui/engine/ViscositySurfaceBlocks";
import { liquidSurfaceRequest, surfaceTensionRequest } from "../../src/ui/engine/viscositySurfaceRequests";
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

describe("小分子的表面張力（任務 P11-3）：和混合計算用同一個值", () => {
  const reply = (gamma: number, gammaMethod: string, gammaSource: string) =>
    ({ reason: null, components: [{ name: "溶劑", zone: "liquid", solvent: true, volumeFraction: 1, gamma, gammaMethod, gammaSource, dgdt: -0.1, dgdtBasis: "" }] }) as never;

  it("請求：單獨問一個成分；沒有密度時送 null", () => {
    const c = { id: "S", name: "PGMEA", canonicalSmiles: "COCC(C)OC(C)=O", category: "Solvent", amount: 90 } as never;
    expect(liquidSurfaceRequest(c, 0.96)).toEqual({ path: "/surface-gradient", body: { components: [{ name: "PGMEA", smiles: "COCC(C)OC(C)=O", zone: "liquid", massG: 1, density: 0.96 }] } });
    expect((liquidSurfaceRequest(c, null)?.body as { components: { density: unknown }[] }).components[0].density).toBeNull();
  });

  it("文獻值、換算值、估算值分開標示", () => {
    const lit = liquidSurfaceItem("k", "表面張力", reply(23.97, "solvent", "溶劑資料表（mek）：出處 X"));
    expect(cellText(lit)).toMatchObject({ text: "24 mN/m", word: "文獻值" });
    expect(lit.methodId).toBe("surface.literature");
    const conv = liquidSurfaceItem("k", "表面張力", reply(27.63, "solvent", "溶劑資料表（pgmea）：出處 Y；文獻溫度 20 °C，以溫度係數換算到 25 °C（文獻值 28.2 mN/m）"));
    expect(cellText(conv)).toMatchObject({ text: "27.6 mN/m", word: "換算值" });
    expect(conv.methodId).toBe("surface.literature_converted");
    expect(allExplainLines(explainItem(conv)).join("\n")).toContain("文獻值 28.2 mN/m");
    const est = liquidSurfaceItem("k", "表面張力", reply(28.55, "parachor", "Parachor 三組的平均"));
    expect(cellText(est).word).toBe("估算值");
    expect(est.methodId).toBe("surface.parachor");
  });

  it("算不出時寫明原因", () => {
    const item = liquidSurfaceItem("k", "表面張力", { reason: "「溶劑」缺密度" } as never);
    expect(item.value).toBeNull();
    expect(item.reason).toContain("缺密度");
  });
});
