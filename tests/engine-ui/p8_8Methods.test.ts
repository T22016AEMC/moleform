// 注意：本檔一律使用雙引號（scripts/golden/export-molGraph.ts 會掃描單引號字串）。
// 任務 P8-8：折射率列與方法說明、共聚物送各單元、xtb 路徑設定（純函式）。
import { describe, expect, it } from "vitest";
import { ALLOWED_PATHS } from "../../desktop/bridge.cjs";
import { unitRequests } from "../../src/ui/engine/propertyRequests";
import { methodText, unitRows } from "../../src/ui/engine/propertyRows";
import { parseSavedXtbPath, xtbRequestBody } from "../../src/ui/engine/xtbSetting";
import { catalogItems } from "../../src/ui/results/propertyCatalog";

const UNIT = "*CC(*)c1ccccc1";

describe("任務 P8-8", () => {
  it("共聚物的介電請求帶各單元", () => {
    const polymer = { mnInput: 5000, units: [{ smiles: UNIT, fraction: 70 }, { smiles: "*CC(*)C#N", fraction: 30 }], fractionBasis: "mol" as const };
    const body = unitRequests({ canonicalSmiles: UNIT, polymer }).find((r) => r.path === "/dielectric")?.body;
    expect(body).toEqual({ smiles: UNIT, units: polymer.units, fractionBasis: "mol" });
  });

  it("介電回覆的折射率變成一列，說明寫出方法與檢驗誤差", () => {
    const q = (value: number, source: string) => ({ value, unit: "", source, status: "predicted" });
    const reply = {
      ok: true as const,
      status: 200,
      body: {
        ok: true,
        quantities: { epsilon: q(2.5, "新方法"), refractiveIndex: q(1.59, "新方法") },
        epsilonMethod: "newMethod",
        epsilonNote: "書的方法算不出（極化表缺基團），改用新方法補",
        refractiveIndexMethod: "newMethod",
        refractiveIndexNote: "新方法的聚合物檢驗誤差：平均 0.011",
      },
    };
    const rows = unitRows({ "/dielectric": reply }, true);
    const ri = rows.find((r) => r.key === "refractive-index");
    expect(ri?.quantity.value).toBe(1.59);
    expect(ri?.reason).toContain("新方法");
    expect(ri?.reason).toContain("檢驗誤差");
    expect(rows.find((r) => r.key === "epsilon")?.reason).toContain("改用新方法補");
    expect(methodText("book")).toBe("方法：書的方法");
    const items = catalogItems({ components: [{ id: "a", name: "樹脂", polymer: true }], byComponent: { a: rows }, formulation: null, rh: 0.7 });
    expect(items.electrical?.map((i) => i.label)).toEqual(["折射率（n）— 樹脂", "介電常數（ε）— 樹脂"]);
  });

  it("xtb 路徑：去掉引號與空白；端點在白名單", () => {
    expect(xtbRequestBody("  \"C:\\xtb\\bin\\xtb.exe\" ")).toEqual({ path: "C:\\xtb\\bin\\xtb.exe" });
    expect(parseSavedXtbPath(null)).toBe("");
    expect(ALLOWED_PATHS).toContain("/settings/xtb");
  });
});
