// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-18 第 7 點：成分的「可結晶」設定存檔後讀檔要還原。只檢查程式行為（D17）；只用公開代表結構（D75）。
import { describe, expect, it } from "vitest";
import type { Component, Formulation } from "../../src/core/formulation/types";
import { parseFormulation, serializeFormulation } from "../../src/core/formulation/serialize";

const PS = "[*:1]CC([*:2])c1ccccc1";
const comp = (over: Partial<Component>): Component => ({ id: "c1", name: "PS", canonicalSmiles: PS, category: "Resin", amount: 100, ...over });
const formulation = (c: Component): Formulation =>
  ({ schemaVersion: 1, name: "t", solid: { unit: "g", components: [c] }, liquid: { unit: "g", components: [] } }) as unknown as Formulation;

describe("可結晶設定的存檔與讀檔（第 7 點）", () => {
  it.each(["yes", "no"] as const)("指定為 %s 時讀檔還原", (v) => {
    const back = parseFormulation(serializeFormulation(formulation(comp({ crystallizable: v }))));
    expect(back.ok && back.formulation.solid.components[0].crystallizable).toBe(v);
  });
  it("沒設定（自動）讀回仍是自動；不合法的值略過、不拒絕讀取", () => {
    const auto = parseFormulation(serializeFormulation(formulation(comp({}))));
    expect(auto.ok && auto.formulation.solid.components[0].crystallizable).toBeUndefined();
    const bad = parseFormulation(serializeFormulation(formulation(comp({ crystallizable: "yes" }))).replace("\"yes\"", "\"maybe\""));
    expect(bad.ok).toBe(true);
    expect(bad.ok && bad.formulation.solid.components[0].crystallizable).toBeUndefined();
  });
});
