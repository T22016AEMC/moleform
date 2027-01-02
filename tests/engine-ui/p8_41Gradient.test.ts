// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-41：表面張力梯度請求與兩列的顯示；溶液黏度（液態單體）的說明；Solid 區小分子的 Andrade 參數。只檢查整理與格式，不計算物性。
import { describe, expect, it } from "vitest";
import { ALLOWED_PATHS } from "../../desktop/bridge.cjs";
import type { Component, Formulation } from "../../src/core/formulation/types";
import { gradientItems, solutionItem as buildItem, solutionSurfaceItem } from "../../src/ui/engine/ViscositySurfaceBlocks";
import { emptyAndrade, solidBody, surfaceGradientRequest } from "../../src/ui/engine/viscositySurfaceRequests";
import { allExplainLines, cellText, explainItem } from "../../src/ui/results/explain";
import { FORMULA_PLACEMENT, formulaModel } from "../../src/ui/results/layout";
import { DEPENDS, SELECTION_ITEMS, neededItems } from "../../src/ui/results/selection";

const solutionItem = (x: unknown) => buildItem(x as Parameters<typeof buildItem>[0]);
const gradient = (x: unknown) => gradientItems(x as Parameters<typeof gradientItems>[0]);

const component = (over: Partial<Component> & Pick<Component, "id" | "name" | "canonicalSmiles" | "category" | "amount">): Component => ({ ...over });

const monomer = component({ id: "M", name: "單體", canonicalSmiles: "C=CC(=O)OC1CC2CC1C1C=CCC21", category: "Resin", amount: 40 });
const polymer = component({ id: "P", name: "樹脂", canonicalSmiles: "*CC(*)(C)C(=O)OC", category: "Resin", amount: 10, polymer: { mwInput: 20000 } });
const solvent = component({ id: "S", name: "PGMEA", canonicalSmiles: "COCC(C)OC(C)=O", category: "Solvent", amount: 60 });
const formulation = { name: "測試", solid: { unit: "g", components: [monomer, polymer] }, liquid: { unit: "g", components: [solvent] } } as unknown as Formulation;

describe("橋接與請求", () => {
  it("/surface-gradient 在橋接白名單內", () => {
    expect(ALLOWED_PATHS).toContain("/surface-gradient");
  });

  it("表面張力梯度請求：全部成分（Solid 區在前），附區別、質量與密度；缺值送 null；聚合物單元只在共聚物時送", () => {
    const r = surfaceGradientRequest(formulation, { M: 40, P: 10, S: 60 }, { M: 1.07, P: 1.17, S: null });
    expect(r?.path).toBe("/surface-gradient");
    expect(r?.body).toEqual({
      components: [
        { name: "單體", smiles: "C=CC(=O)OC1CC2CC1C1C=CCC21", zone: "solid", massG: 40, density: 1.07 },
        { name: "樹脂", smiles: "*CC(*)(C)C(=O)OC", zone: "solid", massG: 10, density: 1.17 },
        { name: "PGMEA", smiles: "COCC(C)OC(C)=O", zone: "liquid", massG: 60, density: null },
      ],
    });
    const user = { ...formulation, liquid: { ...formulation.liquid, components: formulation.liquid.components.map((x) => ({ ...x, density: 0.81 })) } } as Formulation;
    expect((surfaceGradientRequest(user, { M: 40, P: 10, S: 60 }, { M: 1.07, P: 1.17, S: 0.81 })?.body as { components: Record<string, unknown>[] }).components.some((x) => x.userDensity === 0.81)).toBe(true); // 任務 P11-5
    const none = surfaceGradientRequest(formulation, null, null);
    expect((none?.body as { components: { massG: unknown }[] }).components.every((c) => c.massG === null)).toBe(true);
    expect(surfaceGradientRequest({ ...formulation, solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } } as unknown as Formulation, {}, {})).toBeNull();
  });

  it("Solid 區的小分子填了 Andrade 參數才送 andrade；聚合物不送", () => {
    const inputs = { polymerId: null, mnById: {}, concentration: null, solution: { masses: { M: 40, P: 10 }, densities: { M: 1.07, P: 1.17 } } };
    expect(solidBody(monomer, inputs).andrade).toBeUndefined();
    const withAndrade = { ...monomer, andrade: { ...emptyAndrade, mode: "be" as const, b: "0.02", e: "10" } };
    expect(solidBody(withAndrade, inputs).andrade).toEqual({ B: 0.02, energyKjMol: 10 });
    expect(solidBody({ ...polymer, andrade: { ...emptyAndrade, mode: "be" as const, b: "0.02", e: "10" } }, inputs).andrade).toBeUndefined();
  });
});

const okGradient = {
  status: "ok",
  reason: null,
  temperatureGradient: { value: -0.1052, unit: "mN/m·K", status: "predicted", uncertainty: { value: 0.02104, basis: "約 20 %" } },
  concentrationGradient: { value: 0.0792, unit: "mN/m", status: "predicted" },
  gammaMix: { value: 30.56, unit: "mN/m", status: "predicted" },
  evaporation: [
    { nonSolventWtPct: 40, gamma: 30.56, current: true },
    { nonSolventWtPct: 60, gamma: 32.2, current: false },
    { nonSolventWtPct: 80, gamma: 33.99, current: false },
    { nonSolventWtPct: 100, gamma: 35.93, current: false },
  ],
  verdict: { direction: "thicker", text: "乾得快的地方表面張力變高，會把周圍液體拉過去，邊緣容易變厚", D: 5.37 },
  surfactantNote: "有加界面活性劑（流平劑）時，表面張力由它主導，這裡沒有計入",
  components: [{ name: "單體", zone: "solid", solvent: false, volumeFraction: 0.376, gamma: 35.9, gammaSource: "Parachor 三組的平均", dgdt: -0.0909, dgdtBasis: "Tc = 780.9 K" }],
};

describe("表面張力梯度兩列", () => {
  it("溫度梯度：值 ± 誤差與單位；方法 id 在目錄裡", () => {
    const { temperature } = gradient(okGradient);
    expect(temperature?.label).toBe("表面張力溫度梯度（dγ/dT）");
    expect(temperature?.methodId).toBe("surface.gradient_temperature");
    expect(cellText(temperature!).text).toBe("-0.105 ± 0.021 mN/m·K");
    expect(explainItem(temperature!).method).not.toBe("");
  });

  it("濃度梯度：「＋0.079 mN/m（非溶劑每增加 1 wt%）」，下方一行「溶劑揮發後 31 → 36 mN/m」；判斷與界面活性劑提醒在說明", () => {
    const { concentration } = gradient(okGradient);
    expect(concentration?.label).toBe("表面張力濃度梯度");
    expect(cellText(concentration!).text).toBe("＋0.079 mN/m（非溶劑每增加 1 wt%）");
    expect(concentration?.subText).toBe("溶劑揮發後 31 → 36 mN/m");
    expect(concentration?.methodId).toBe("surface.gradient_concentration");
    const lines = allExplainLines(explainItem(concentration!)).join("\n");
    expect(lines).toContain("邊緣容易變厚");
    expect(lines).toContain("有加界面活性劑（流平劑）時，表面張力由它主導，這裡沒有計入");
    expect(lines).toContain("非溶劑 60 wt%");
    expect(lines).toContain("非溶劑 100 wt%");
  });

  it("沒有溶劑或沒有非溶劑（status none）不顯示；缺值寫明原因", () => {
    expect(gradient({ status: "none", reason: "沒有溶劑" })).toEqual({ temperature: null, concentration: null });
    const missing = gradient({ status: "missing", reason: "「填料」沒有結構（SMILES），表面張力算不出" });
    expect(missing.temperature?.value).toBeNull();
    expect(missing.temperature?.reason).toContain("「填料」沒有結構");
    expect(cellText(missing.concentration!).word).toBe("缺值");
  });

  it("溶液表面張力：取全部成分混合後的 γ混；沒有濃度梯度時也有值；算不出時寫明原因", () => {
    const surface = (x: unknown) => solutionSurfaceItem(x as Parameters<typeof solutionSurfaceItem>[0]);
    const item = surface(okGradient);
    expect(item.label).toBe("溶液表面張力");
    expect(cellText(item).text).toBe("30.6 mN/m");
    expect(item.methodId).toBe("surface.gradient_concentration");
    expect(allExplainLines(explainItem(item)).join("\n")).toContain("單體：體積分率 0.376，表面張力 35.9 mN/m");
    expect(surface({ ...okGradient, status: "none", reason: "配方只有溶劑，沒有非溶劑成分：不算濃度梯度" }).value).toBe(30.56);
    const missing = surface({ status: "missing", reason: "「樹脂」缺密度" });
    expect(missing.value).toBeNull();
    expect(missing.reason).toContain("「樹脂」缺密度");
  });

  it("要算哪些：只勾「表面張力與潤濕」時，成分密度也要算", () => {
    expect(DEPENDS["solvent.surface"]).toContain("density.density");
    expect(neededItems(SELECTION_ITEMS.map((i) => i.id).filter((id) => id !== "solvent.surface"))).toContain("density.density");
  });

  it("配方物性：排在溶液表面張力之後、潤濕之前", () => {
    const rows = ["solution-surface", "surface-gradient-temp", "surface-gradient-conc", "wetting"].map((k) => FORMULA_PLACEMENT[k]);
    expect(rows.every((r) => r?.section === "solution")).toBe(true);
    expect(rows.map((r) => r.order)).toEqual([...rows.map((r) => r.order)].sort((a, b) => a - b));
    const { temperature, concentration } = gradient(okGradient);
    const model = formulaModel([
      { place: "surface-gradient-conc", item: concentration! },
      { place: "surface-gradient-temp", item: temperature! },
    ]);
    expect((model.sections.find((s) => s.id === "solution")?.rows ?? []).map((r) => r.key)).toEqual(["fsurf-grad-temp", "fsurf-grad-conc"]);
  });

  it("要算哪些：有「表面張力梯度」一項，需要成分密度", () => {
    expect(SELECTION_ITEMS.find((i) => i.id === "solvent.gradient")).toMatchObject({ category: "solvent", label: "表面張力梯度" });
    expect(DEPENDS["solvent.gradient"]).toContain("density.density");
    // 只勾「表面張力梯度」時，成分密度也要算（不顯示）
    expect(neededItems(SELECTION_ITEMS.map((i) => i.id).filter((id) => id !== "solvent.gradient"))).toContain("density.density");
  });
});

describe("溶液黏度：液態單體", () => {
  const monomerOnly = {
    status: "ok",
    reason: null,
    viscosity: { value: 2.3153, unit: "mPa·s", status: "predicted", low: 2.046, high: 2.62, factor: 1.1318, methodId: "viscosity.solution" },
    x: null,
    phi: null,
    etaS: 2.3153,
    etaSBasis: "液體混合物（Grunberg–Nissan）",
    etaLiquid: 2.3153,
    hasRemainingSolids: false,
    liquidParts: [
      { name: "單體", zone: "solid", moleFraction: 0.3014, viscosityMPas: 13, method: "monomer_table", source: "單體文獻表（DCPA）", factor: 1.3 },
      { name: "PGMEA", zone: "liquid", moleFraction: 0.6986, viscosityMPas: 1.1, method: "literature", source: "溶劑資料表", factor: 1 },
    ],
    components: [],
    warnings: [],
  };

  it("沒有其餘固體：溶液黏度就是 η液；範圍用 F（約 2.0 – 2.6）；說明列出各成分的莫耳分率、黏度與來源", () => {
    const item = solutionItem(monomerOnly);
    expect(item.value).toBe(2.3);
    expect(item.approx).toBe("2 – 2.6");
    expect(item.approxFactor).toBe("1.13");
    const e = explainItem(item);
    const text = allExplainLines(e).join("\n");
    expect(text).toContain("除以 1.13 到乘以 1.13");
    expect(text).toContain("單體（Solid 區）：莫耳分率 0.301，黏度 13 mPa·s（單體文獻表的文獻值；誤差倍數 1.3）；來源：單體文獻表（DCPA）");
    expect(text).toContain("PGMEA（Liquid 區）：莫耳分率 0.699，黏度 1.1 mPa·s（溶劑資料表的文獻值；誤差倍數 1）");
    expect(text).toContain("沒有其餘固體，溶液黏度就是 η液");
    expect(text).not.toContain("x = Σ");
  });

  it("有其餘固體：x、φ 照舊列出", () => {
    const item = solutionItem({ ...monomerOnly, x: 1.8, phi: 0.175, hasRemainingSolids: true });
    expect(allExplainLines(explainItem(item)).join("\n")).toContain("其餘固體：x = Σ c·[η] = 1.8；固體體積分率 φ = 0.175");
  });
});
