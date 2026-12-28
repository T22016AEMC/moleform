// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-26：配方吸濕量（固體成分質量分率加權）與共聚物吸濕加權的介面端：請求、列、結果頁項目。公開代表結構（D75）。
import { describe, expect, it } from "vitest";
import { computeFormulation } from "../../src/core/formulation/compute";
import type { Formulation } from "../../src/core/formulation/types";
import { formulationRequests, thermalRequests } from "../../src/ui/engine/propertyRequests";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { formulationRows } from "../../src/ui/engine/propertyRows";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { rowLabelOf } from "../../src/ui/results/layout";

const NOVOLAC = "[*:1]c1ccc(O)c(C[*:2])c1";
const PS = "[*:1]CC([*:2])c1ccccc1";
const NYLON = "[*:1]C(=O)NCCCCCCNC(=O)CCCC[*:2]";
const DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1";
const mnById = { a: 1000, b: 340.4, c: 31.06, s: 72.1 };

function formulation(): Formulation {
  return {
    schemaVersion: 1,
    name: "t",
    solid: {
      unit: "wt",
      components: [
        { id: "a", name: "酚醛", canonicalSmiles: NOVOLAC, category: "Resin", amount: 60, polymer: { mnInput: 1000 } },
        { id: "b", name: "DGEBA", canonicalSmiles: DGEBA, category: "Small Molecule", amount: 30 },
        { id: "c", name: "催化劑", canonicalSmiles: "CN", category: "Catalyst/Initiator", amount: 10 },
      ],
    },
    liquid: { unit: "g", components: [{ id: "s", name: "溶劑", canonicalSmiles: "CCC(C)=O", category: "Solvent", amount: 100 }] },
  };
}

describe("配方吸濕量的請求", () => {
  const f = formulation();
  const outcome = computeFormulation(f, mnById, { unitWeights: { a: 134.15 } });

  it("只送固體成分（不含溶劑與催化劑），質量分率合計 1，帶相對濕度", () => {
    const r = formulationRequests(f, outcome, mnById, 0.5);
    expect(r.moisture?.path).toBe("/mixture-moisture");
    const body = r.moisture?.body as { rh: number; components: { name: string; w: number; smiles?: string }[] };
    expect(body.rh).toBe(0.5);
    expect(body.components.map((c) => c.name)).toEqual(["酚醛", "DGEBA"]);
    expect(body.components[0].w + body.components[1].w).toBeCloseTo(1, 12);
    expect(body.components[0].smiles).toBe(NOVOLAC);
    // 任務 P8-51：固化後結構用的成分（與上面同順序）與硬化條件
    const cure = (r.moisture?.body as { cure: { components: { id: string }[]; cureTempC?: number; cureTimeMin?: number } }).cure;
    expect(cure.components.map((c) => c.id)).toEqual(["a", "b"]);
    expect(cure.cureTempC).toBeUndefined();
    const timed = formulationRequests(f, outcome, mnById, 0.5, { tempC: 180, timeMin: 3 }).moisture?.body as { cure: { cureTempC?: number; cureTimeMin?: number } };
    expect(timed.cure.cureTempC).toBe(180);
    expect(timed.cure.cureTimeMin).toBe(3);
  });

  it("沒給相對濕度時用預設 0.7；共聚物成分送各單元，不送 smiles", () => {
    const g = formulation();
    g.solid.components[0].polymer = { mnInput: 1000, units: [{ smiles: PS, fraction: 50 }, { smiles: NYLON, fraction: 50 }], fractionBasis: "wt" };
    const out = computeFormulation(g, mnById, { unitWeights: { a: 134.15 } });
    const r = formulationRequests(g, out, mnById);
    const body = r.moisture?.body as { rh: number; components: { smiles?: string; units?: unknown[]; fractionBasis?: string }[] };
    expect(body.rh).toBe(0.7);
    expect(body.components[0].smiles).toBeUndefined();
    expect(body.components[0].units).toHaveLength(2);
    expect(body.components[0].fractionBasis).toBe("wt");
  });

  it("沒有換算結果或沒有固體成分：不送，原因同混合密度", () => {
    expect(formulationRequests(f, null, mnById).moisture).toBeNull();
    const g = formulation();
    g.solid.components = [];
    expect(formulationRequests(g, null, {}).moisture).toBeNull();
  });
});

const quantity = (value: number | null) => ({ value, unit: "g 水／100 g", source: "Table 18.14", status: value === null ? "missing" : "predicted" });
const reply = (body: Record<string, unknown>): EngineReply => ({ ok: true, status: 200, body: { ok: true, ...body } });

describe("配方吸濕量的列與結果頁項目", () => {
  const ok = reply({
    quantity: quantity(6.614),
    rh: 0.7,
    components: [
      { name: "酚醛", massFraction: 0.5, value: 12.77, status: "ok" },
      { name: "DGEBA", massFraction: 0.5, value: 0.456, status: "ok" },
    ],
    warnings: [],
    curedReactions: [{ ruleId: "epoxy+phenol", label: "環氧基–酚羥基 開環加成", count: 0.3 }],
    pairCount: 1,
  });

  it("有值：列的值照引擎，說明列出各成分、固化後計入的反應（任務 P8-52：不再寫未涵蓋基團與括號值的句子；不寫硬化前結構與沒有誤差資料）", () => {
    const rows = formulationRows({ moisture: ok, mixReason: null });
    const row = rows.find((r) => r.key === "mix-moisture");
    expect(row?.quantity.value).toBe(6.614);
    expect(row?.methodId).toBe("moisture.book");
    const text = (row?.notes ?? []).join("｜");
    expect(text).toContain("酚醛（質量分率 50 %）＝12.77 g 水／100 g");
    expect(text).not.toContain("含未涵蓋基團");
    expect(text).not.toContain("以零計");
    expect(text).not.toContain("含書中括號值");
    expect(text).toContain("固化後結構計入的反應：環氧基–酚羥基 開環加成");
    expect(text).not.toContain("未計入反應生成的基團");
    expect(text).not.toContain("書中沒有誤差資料");
    expect(row?.pairCount).toBe(1);
  });

  it("結果頁項目：名稱帶相對濕度、單位 g 水／100 g、沒有 ±、說明含各成分", () => {
    const rows = formulationRows({ moisture: ok, mixReason: null });
    const cat = catalogItems({ components: [], byComponent: {}, formulation: rows, rh: 0.7 });
    const item = (cat.mechanical ?? []).find((i) => i.key === "mix-moisture");
    expect(item?.label).toBe("吸濕量（25 °C，相對濕度 70 %）— 配方");
    expect(rowLabelOf(item?.label ?? "")).toBe("吸濕量（25 °C，相對濕度 70 %）");
    expect(item?.unit).toBe("g 水／100 g");
    expect(item?.value).toBe("6.614");
    expect(item?.pm).toBeUndefined();
    expect((item?.details ?? []).join("｜")).not.toContain("參考趨勢");
  });

  it("算不出：缺值並寫明成分；沒有送出請求時用原因", () => {
    const missing = reply({ quantity: quantity(null), reason: "「氟樹脂」的所有基團都不在 Table 18.14，算不出", components: [] });
    const row = formulationRows({ moisture: missing, mixReason: null }).find((r) => r.key === "mix-moisture");
    expect(row?.quantity.value).toBeNull();
    expect(row?.reason).toContain("氟樹脂");
    const none = formulationRows({ mixReason: "Solid 區沒有成分" }).find((r) => r.key === "mix-moisture");
    expect(none?.quantity.value).toBeNull();
    expect(none?.reason).toContain("Solid 區沒有成分");
  });
});

describe("成分吸濕量的請求（共聚物）", () => {
  it("共聚物送各單元與比例基準；均聚物仍只送 smiles 與 rh", () => {
    const units = [{ smiles: PS, fraction: 50 }, { smiles: NYLON, fraction: 50 }];
    const copo = thermalRequests({ canonicalSmiles: PS, polymer: { mnInput: 1000, units, fractionBasis: "wt" } }, 0.5).find((r) => r.path === "/moisture");
    expect(copo?.body).toEqual({ smiles: PS, units, fractionBasis: "wt", rh: 0.5 });
    expect(thermalRequests({ canonicalSmiles: PS }, 0.5).find((r) => r.path === "/moisture")?.body).toEqual({ smiles: PS, rh: 0.5 });
  });
});
