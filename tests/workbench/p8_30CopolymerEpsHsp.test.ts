// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-30：共聚物的介電常數與 HSP 改為各單元分別算再依體積分率合併——請求帶成分名稱與使用者的 k（只有共聚物），
// 結果頁的 ε 列與 HSP 讀到引擎的新方法並帶方法目錄 id。回覆數字是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { Component } from "../../src/core/formulation/types";
import { idFor, methodName } from "../../src/core/methods/catalog";
import { copolymerVolumeFields, unitRequests } from "../../src/ui/engine/propertyRequests";
import { unitRows } from "../../src/ui/engine/propertyRows";
import { hspMethodText } from "../../src/ui/engine/SolventBlocks";
import { polymerHspRequest, solubilityRequest } from "../../src/ui/engine/solventRequests";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { explainItem } from "../../src/ui/results/explain";

const ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23";
const MMA = "[*:1]CC([*:2])(C)C(=O)OC";
const units = [
  { smiles: ACE, fraction: 30 },
  { smiles: MMA, fraction: 70 },
];
const copolymer = { id: "acm", name: "公開共聚物", canonicalSmiles: ACE, category: "Resin", amount: 25, packingK: 0.62, polymer: { units, fractionBasis: "mol" } } as unknown as Component;
const homo = { id: "pm", name: "公開均聚物", canonicalSmiles: MMA, category: "Resin", amount: 25, packingK: 0.62 } as unknown as Component;

describe("共聚物的 ε、HSP 請求帶成分名稱與 k（體積分率用的莫耳體積走成分密度那條路徑）", () => {
  it("copolymerVolumeFields：只有共聚物帶；沒有 k 只帶名稱；無效 k 不送", () => {
    expect(copolymerVolumeFields(copolymer)).toEqual({ name: "公開共聚物", packingK: 0.62 });
    expect(copolymerVolumeFields({ ...copolymer, packingK: undefined } as Component)).toEqual({ name: "公開共聚物" });
    expect(copolymerVolumeFields({ ...copolymer, packingK: 5 } as Component)).toEqual({ name: "公開共聚物" });
    expect(copolymerVolumeFields(homo)).toEqual({});
  });

  it("/dielectric、/hsp、/solubility：共聚物帶；均聚物的 /dielectric 與 /hsp 不變", () => {
    expect(unitRequests(copolymer).find((r) => r.path === "/dielectric")?.body).toEqual({ smiles: ACE, units, fractionBasis: "mol", name: "公開共聚物", packingK: 0.62 });
    expect(unitRequests(homo).find((r) => r.path === "/dielectric")?.body).toEqual({ smiles: MMA });
    expect(polymerHspRequest(copolymer).body).toMatchObject({ units, name: "公開共聚物", packingK: 0.62 });
    expect(polymerHspRequest(homo).body).toEqual({ smiles: MMA });
  });

  it("/solubility 的聚合物若是共聚物也帶", () => {
    const formulation = { solid: { components: [copolymer] }, liquid: { components: [] } } as never;
    const planned = solubilityRequest(formulation, null, "acm", { kind: "solvent", id: "acetone" });
    expect(planned.request?.body).toMatchObject({ smiles: ACE, units, name: "公開共聚物", packingK: 0.62 });
  });
});

describe("結果頁：共聚物 ε 與 HSP 的方法 id 與說明", () => {
  const NOTE = "共聚物：各單元分別算 ε，再依體積分率以 Clausius–Mossotti 合併；單元 1（體積分率 38.9 %）：ε 2.9（± 1.53；新方法）；單元 2（體積分率 61.1 %）：ε 3.14（± 0.11；書的方法）";
  const reply = {
    ok: true as const,
    status: 200,
    body: {
      ok: true,
      quantities: {
        epsilon: { value: 3.04, unit: "", source: "Clausius–Mossotti 混合", status: "predicted", methodId: "epsilon.copolymer_cm" },
        refractiveIndex: { value: 1.6, unit: "", source: "新方法", status: "predicted" },
      },
      epsilonMethod: "copolymerCM",
      epsilonNote: NOTE,
    },
  };

  it("ε 列：說明欄列出各單元；點開的說明帶方法目錄的名稱", () => {
    const rows = unitRows({ "/dielectric": reply }, true);
    const eps = rows.find((r) => r.key === "epsilon")!;
    expect(eps.reason).toContain("共聚物：各單元分別算 ε，再依體積分率以 Clausius–Mossotti 合併");
    expect(eps.reason).toContain("單元 1");
    expect(eps.reason).toContain("單元 2");
    const items = catalogItems({ components: [{ id: "a", name: "共聚物", polymer: true }], byComponent: { a: rows }, formulation: null, rh: 0.7 });
    const item = Object.values(items).flat().find((i) => i.key === "a-eps")!;
    expect(item.methodId).toBe("epsilon.copolymer_cm");
    expect(explainItem(item).lines.some((l) => l.includes("單元 1") && l.includes("單元 2"))).toBe(true);
  });

  it("方法目錄有對應：引擎代號 → id → 名稱", () => {
    expect(idFor("epsilon", "copolymerCM")).toBe("epsilon.copolymer_cm");
    expect(idFor("hsp", "copolymerUnits", "polymer")).toBe("hsp.copolymer_units");
    expect(methodName("epsilon.copolymer_cm")).toBe("共聚物：各單元 ε 合併");
    expect(methodName("hsp.copolymer_units")).toBe("共聚物：各單元體積分率合併");
    expect(hspMethodText("copolymerUnits")).toContain("共聚物各單元分別算");
  });
});
