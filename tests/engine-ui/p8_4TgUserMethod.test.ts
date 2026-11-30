// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-4：參考材料 A 從 k／Tg 表選（自動帶出、可覆寫、存檔）與面板列的白話說明。數值是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { parseFormulation, serializeFormulation } from "../../src/core/formulation/serialize";
import type { Formulation } from "../../src/core/formulation/types";
import { PACKING_K_SMILES_ROWS } from "../../src/core/data/packingCoefficientKSmiles";
import { PACKING_K_ROWS } from "../../src/core/data/packingCoefficientK";
import { fromFormulation, refEditForChoice, refFromEdit, toFormulation } from "../../src/ui/formulation/model";
import { formulationRows } from "../../src/ui/engine/propertyRows";

const PS = "[*:1]CC([*:2])c1ccccc1";

function formulation(ref: Formulation["solid"]["components"][number]["referencePolymer"]): Formulation {
  return {
    schemaVersion: 1,
    name: "t",
    solid: { unit: "wt", components: [{ id: "p", name: "樹脂", canonicalSmiles: PS, category: "Resin", amount: 100, polymer: { mnInput: 10000 }, referencePolymer: ref }] },
    liquid: { unit: "g", components: [] },
  };
}

describe("參考材料 A 從 k／Tg 表選（P8-4）", () => {
  it("結構附表與原表逐列對應、全部待審", () => {
    expect(PACKING_K_SMILES_ROWS.map((r) => r.id)).toEqual(PACKING_K_ROWS.map((r) => r.id));
    expect(PACKING_K_SMILES_ROWS.map((r) => r.name)).toEqual(PACKING_K_ROWS.map((r) => r.name));
    expect(PACKING_K_SMILES_ROWS.every((r) => r.reviewStatus === "pending")).toBe(true);
  });

  it("選了某列：自動帶出 SMILES、k；Tg 是範圍時留空；沒改就只存 tableId", () => {
    const edit = refEditForChoice("PK02");
    expect(edit.name).toBe("PMMA");
    expect(edit.smiles).toBe("*CC(*)(C)C(=O)OC");
    expect(edit.packingKText).toBe("0.660");
    expect(edit.tgText).toBe("");
    expect(refFromEdit(edit)).toEqual({ tableId: "PK02", name: "PMMA" });
    expect(refFromEdit({ ...edit, tgText: "100", packingKText: "0.65" })).toEqual({ tableId: "PK02", name: "PMMA", tgC: 100, packingK: 0.65 });
    // 單一數值的 Tg 會帶出；與表內相同時不存成覆寫值
    const single = refEditForChoice("PK18");
    expect(single.tgText).toBe("426");
    expect(refFromEdit(single)).toEqual({ tableId: "PK18", name: "6FDA-Durene" });
  });

  it("存檔再讀回：tableId 與覆寫值保留，編輯欄位重新帶出表內值", () => {
    const f = formulation({ tableId: "PK02", name: "PMMA", tgC: 100 });
    const r = parseFormulation(serializeFormulation(f));
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    const state = fromFormulation(r.formulation);
    expect(state.solidRows[0].refEdit?.tgText).toBe("100");
    expect(state.solidRows[0].refEdit?.packingKText).toBe("0.660");
    expect(toFormulation(state).solid.components[0].referencePolymer).toEqual({ tableId: "PK02", name: "PMMA", tgC: 100 });
  });

  it("面板列：表內值寫原文範圍與中點；相對 Tg 法寫 A、A 的 Tg、Δf、Δα 來源；書的值另列對照；沒選 A 有提示", () => {
    const rows = formulationRows({
      tgMixing: {
        ok: true,
        status: 200,
        body: {
          ok: true,
          quantity: { value: 300, unit: "K", source: "Fox", status: "predicted" },
          components: [
            { id: "a", name: "PMMA", tgK: 390.65, tgSource: "table", tableTg: { material: "PMMA", raw: "115–120", lowerC: 115, upperC: 120, tgC: 117.5, structureReview: "pending" } },
            {
              id: "b",
              name: "樹脂",
              tgK: 312.5,
              tgSource: "relativeTg",
              tgMethod: "bondiRelativeTg",
              relativeTg: { reference: { name: "PMMA", mode: "table" }, tgA: { tgC: 117.5, source: "table", raw: "115–120" }, deltaF: 0.12751, alphaLabel: "Δα 取自書的基團加成 CTE 模型（非實測）", warnings: ["家族不同"] },
              bookComparison: { tgK: 380, model: "Fox–Flory" },
            },
            { id: "c", name: "PS", tgK: null, missingReason: "缺 K", hint: "指定參考材料 A 可改用你的相對 Tg 法" },
          ],
          componentSources: [
            { name: "PMMA", label: "k／Tg 表的值（取範圍中點）", status: "ok" },
            { name: "樹脂", label: "相對 Tg 法", status: "ok" },
          ],
        },
      },
      mixReason: "x",
    });
    const a = rows.find((r) => r.key === "tg-a");
    expect(a?.reason).toContain("Tg 115–120 °C");
    expect(a?.reason).toContain("取範圍中點 117.5 °C");
    expect(a?.reason).toContain("結構對應待使用者審");
    const b = rows.find((r) => r.key === "tg-b");
    expect(b?.reason).toContain("參考材料 A「PMMA」（從 k／Tg 表選）");
    expect(b?.reason).toContain("A 的 Tg 117.5 °C（由 k／Tg 表帶出，原文 115–120 °C，取範圍中點）");
    expect(b?.reason).toContain("Δf = 0.1275");
    expect(b?.reason).toContain("Δα 取自書的基團加成 CTE 模型");
    expect(rows.find((r) => r.key === "tg-book-b")?.quantity.value).toBe(380);
    expect(rows.find((r) => r.key === "tg-c")?.reason).toContain("指定參考材料 A 可改用你的相對 Tg 法");
    expect(rows.find((r) => r.key === "tg-mix")?.reason).toContain("PMMA＝k／Tg 表的值（取範圍中點）");
  });
});
