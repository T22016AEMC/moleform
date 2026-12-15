// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-17：成分類型（寡聚物路徑）的請求與顯示、配方物性「反應細節」、聚合物 HSP 與溶劑篩選的請求。只檢查程式行為（D17）。
import { describe, expect, it } from "vitest";
import type { Component, Formulation } from "../../src/core/formulation/types";
import { parseFormulation, serializeFormulation } from "../../src/core/formulation/serialize";
import { componentKindFields, formulationRequests, unitRequests } from "../../src/ui/engine/propertyRequests";
import { isOligomerReply, unitRows } from "../../src/ui/engine/propertyRows";
import { polymerHspRequest, solventScreenRequest } from "../../src/ui/engine/solventRequests";
import { COLLAPSED_SECTIONS, FORMULA_PLACEMENT, FORMULA_SECTIONS, formulaModel } from "../../src/ui/results/layout";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import type { ResultItem } from "../../src/ui/results/ResultList";

const DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1";
const NOVOLAC = "[*:1]c1cc(C[*:2])ccc1O";
const comp = (over: Partial<Component>): Component => ({ id: "c1", name: "DGEBA", canonicalSmiles: DGEBA, category: "Resin", amount: 60, ...over });

describe("成分類型（第 1 點）", () => {
  it("只有不含 * 且使用者指定時才送 componentKind；自動不送", () => {
    expect(componentKindFields(comp({}))).toEqual({});
    expect(componentKindFields(comp({ componentKind: "oligomer" }))).toEqual({ componentKind: "oligomer" });
    expect(componentKindFields(comp({ componentKind: "small", canonicalSmiles: NOVOLAC }))).toEqual({});
    const joback = unitRequests(comp({ componentKind: "small" })).find((r) => r.path === "/joback");
    expect(joback?.body).toEqual({ smiles: DGEBA, componentKind: "small" });
  });
  it("配方 Tg 的請求帶 componentKind", () => {
    const f: Formulation = { schemaVersion: 1, name: "t", solid: { unit: "g", components: [comp({ componentKind: "oligomer" })] }, liquid: { unit: "g", components: [] } } as unknown as Formulation;
    const req = formulationRequests(f, null, {});
    const c = (req.tgMixing?.body.components as Record<string, unknown>[])[0];
    expect(c.componentKind).toBe("oligomer");
  });
  it("存檔與讀檔保留 componentKind；不合法的值略過", () => {
    const f = { schemaVersion: 1, name: "t", solid: { unit: "g", components: [comp({ componentKind: "small" })] }, liquid: { unit: "g", components: [] } } as unknown as Formulation;
    const back = parseFormulation(serializeFormulation(f));
    expect(back.ok && back.formulation.solid.components[0].componentKind).toBe("small");
    const bad = parseFormulation(serializeFormulation(f).replace("\"small\"", "\"weird\""));
    expect(bad.ok && bad.formulation.solid.components[0].componentKind).toBeUndefined();
  });
});

describe("寡聚物的熱性質顯示（第 2 點）", () => {
  const jobackOligomer = {
    ok: true as const,
    status: 200,
    body: { ok: true, componentKind: "oligomer", quantities: { tb: { value: null, unit: "K", source: "x", status: "missing" }, tf: { value: null, unit: "K", source: "x", status: "missing" } }, tbReason: "不適用：會先分解", tfReason: "不適用：沒有文獻熔點" },
  };
  it("引擎回 oligomer 時：沸點、熔點不顯示（不適用），Tg 用配方 Tg 的成分列", () => {
    const replies = { "/joback": jobackOligomer };
    expect(isOligomerReply(replies)).toBe(true);
    const rows = unitRows(replies, false);
    expect(rows.find((r) => r.key === "tb")?.reason).toBe("不適用：會先分解");
    const tgRow = { key: "tg-c1", label: "成分 Tg：DGEBA", quantity: { value: 253.15, unit: "K", source: "文獻值（未硬化樹脂）：測試", status: "predicted" as const } };
    const out = catalogItems({ components: [{ id: "c1", name: "DGEBA", polymer: false, oligomer: true }], byComponent: { c1: rows }, formulation: [tgRow], rh: 0.7 });
    const thermal = out.thermal ?? [];
    const tg = thermal.find((x) => x.key === "c1-tg") as ResultItem;
    expect(tg.value).toBe("253.15");
    const tb = thermal.find((x) => x.key === "c1-tb") as ResultItem;
    const tm = thermal.find((x) => x.key === "c1-tm") as ResultItem;
    expect(tb.value).toBeNull();
    expect(tb.reason?.startsWith("不適用")).toBe(true);
    expect(tm.value).toBeNull();
    expect(tm.reason?.startsWith("不適用")).toBe(true);
  });
});

describe("配方物性的小修（第 12 點）", () => {
  it("反應判定是「反應」第一列；固體區質量、溶劑區質量、總重不再列；其餘收成預設收合的「反應細節」", () => {
    expect(FORMULA_PLACEMENT.verdict).toMatchObject({ section: "reaction", order: 0 });
    expect(Math.min(...Object.values(FORMULA_PLACEMENT).filter((p) => p.section === "reaction").map((p) => p.order))).toBe(0);
    for (const k of ["solid-mass", "liquid-mass", "total-mass"]) expect(FORMULA_PLACEMENT[k]).toBeUndefined();
    expect(FORMULA_SECTIONS.find((s) => s[0] === "other")?.[1]).toBe("反應細節");
    expect(COLLAPSED_SECTIONS).toEqual(["other"]);
    const m = formulaModel([
      { place: "verdict", item: { key: "verdict", label: "反應判定", value: "會反應", status: "predicted" } },
      { place: "gel", item: { key: "gel", label: "凝膠點轉化率", value: 29.6, unit: "%", status: "predicted" } },
    ]);
    expect(m.sections.find((s) => s.id === "reaction")?.rows.map((r) => r.key)).toEqual(["verdict", "gel"]);
  });
});

describe("聚合物 HSP 與溶劑篩選（第 13、14 點）", () => {
  const polymer = comp({ id: "p", name: "苯酚酚醛", canonicalSmiles: NOVOLAC, category: "Crosslinker", polymer: { mnInput: 700 } });
  it("聚合物 HSP 用 /hsp，不需要溶劑", () => {
    expect(polymerHspRequest(polymer)).toEqual({ path: "/hsp", body: { smiles: NOVOLAC } });
    expect(polymerHspRequest({ ...polymer, density: 1.2 }).body.density).toBe(1.2);
  });
  it("溶劑篩選送分析時算好的 HSP，前 10 名", () => {
    expect(solventScreenRequest(polymer, { deltaD: 19.7, deltaP: 8.1, deltaH: 13.5 })).toEqual({
      path: "/solvent-screen",
      body: { smiles: NOVOLAC, polymerHsp: { deltaD: 19.7, deltaP: 8.1, deltaH: 13.5 }, top: 10 },
    });
  });
});
