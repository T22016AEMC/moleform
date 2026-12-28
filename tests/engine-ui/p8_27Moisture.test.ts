// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-27：成分明細的吸濕列也算小分子、單位統一為 g 水／100 g、全部未涵蓋 → 缺值。公開代表結構（D75）。
import { describe, expect, it } from "vitest";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { thermalRequests } from "../../src/ui/engine/propertyRequests";
import { unitRows } from "../../src/ui/engine/propertyRows";
import { catalogItems } from "../../src/ui/results/propertyCatalog";

const DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1";
const reply = (body: Record<string, unknown>): EngineReply => ({ ok: true, status: 200, body: { ok: true, ...body } });
const q = (value: number | null) => ({ value, unit: "g 水／100 g", source: "Table 18.14", status: value === null ? "missing" : "predicted" });

describe("小分子的吸濕列", () => {
  it("只送 /moisture（Tm、Td、模數不送）", () => {
    expect(thermalRequests({ canonicalSmiles: DGEBA }, 0.7).map((r) => r.path)).toEqual(["/moisture"]);
  });

  it("名稱不寫非晶區，單位 g 水／100 g；聚合物仍寫非晶區", () => {
    const small = unitRows({ "/moisture": reply({ rh: 0.7, quantity: q(0.456) }) }, false).find((r) => r.key === "moisture");
    expect(small?.label).toBe("吸濕量（25 °C，RH 0.7）");
    expect(small?.quantity.value).toBe(0.456);
    expect(small?.quantity.unit).toBe("g 水／100 g");
    expect(small?.methodId).toBe("moisture.book");
    const poly = unitRows({ "/moisture": reply({ rh: 0.7, quantity: q(12.77) }) }, true).find((r) => r.key === "moisture");
    expect(poly?.label).toBe("吸濕量（25 °C，RH 0.7，非晶區）");
    expect(poly?.quantity.unit).toBe("g 水／100 g");
  });

  it("全部基團未涵蓋：缺值，原因寫明", () => {
    const missing = reply({ rh: 0.7, quantity: q(null), missingValues: [{ reason: "所有基團都不在 Table 18.14，算不出" }] });
    const row = unitRows({ "/moisture": missing }, false).find((r) => r.key === "moisture");
    expect(row?.quantity.value).toBeNull();
    expect(row?.reason).toContain("所有基團都不在 Table 18.14，算不出");
  });

  it("任務 P8-51：結果頁成分明細不顯示小分子的吸濕量；聚合物照顯示且說明不寫通用限制", () => {
    const rows = unitRows({ "/moisture": reply({ rh: 0.7, quantity: q(0.456) }) }, false);
    const cat = catalogItems({ components: [{ id: "a", name: "DGEBA", polymer: false }], byComponent: { a: rows }, formulation: null, rh: 0.7 });
    expect((cat.mechanical ?? []).find((i) => i.key === "a-moisture")).toBeUndefined();
    const prow = unitRows({ "/moisture": reply({ rh: 0.7, quantity: q(1.2) }) }, true);
    const pcat = catalogItems({ components: [{ id: "p", name: "P", polymer: true }], byComponent: { p: prow }, formulation: null, rh: 0.7 });
    const item = (pcat.mechanical ?? []).find((i) => i.key === "p-moisture");
    expect(item?.value).toBe("1.2");
    expect((item?.details ?? []).join("｜")).not.toContain("只計算非晶區");
  });
});
