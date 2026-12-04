// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-5：分析前沒有結果、設定改變後標「已過期」、Tg 算法預設簡易與舊存檔讀取、相對 Tg 法的 Tg 列含 k 與來源、
// 存進資料庫不需分子量且共聚物是一筆。只檢查程式行為（D17）；數值是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { parseFormulation, serializeFormulation } from "../../src/core/formulation/serialize";
import type { Formulation } from "../../src/core/formulation/types";
import { addCompound } from "../../src/core/library/library";
import { exportLibraryJson, importLibraryJson } from "../../src/core/library/exchange";
import { formulationRows } from "../../src/ui/engine/propertyRows";
import { cureTgChoiceFields, formulationRequests } from "../../src/ui/engine/propertyRequests";
import { fromFormulation, toFormulation } from "../../src/ui/formulation/model";
import { editFromSpec } from "../../src/ui/polymer/model";
import { analysisInputKey, analysisStatus, defaultAnalysisSettings, STATUS_TEXT } from "../../src/ui/results/analysis";
import { candidateFromCompound, initialForm, libraryInputFromRow, librarySaveProblem } from "../../src/ui/workbench/model";

const PS = "[*:1]CC([*:2])c1ccccc1";
const PMMA = "[*:1]CC([*:2])(C)C(=O)OC";

function formulation(extra: Partial<Formulation["solid"]["components"][number]> = {}): Formulation {
  return {
    schemaVersion: 1,
    name: "配方",
    solid: { unit: "wt", components: [{ id: "p", name: "樹脂", canonicalSmiles: PS, category: "Resin", amount: 100, polymer: { mwInput: 100000 }, ...extra }] },
    liquid: { unit: "g", components: [] },
  };
}

describe("分析按鈕與結果頁的狀態", () => {
  it("分析前沒有結果：結果頁顯示「尚未分析」", () => {
    const key = analysisInputKey(formulation(), defaultAnalysisSettings());
    expect(analysisStatus(null, key)).toBe("never");
    expect(STATUS_TEXT.never).toBe("尚未分析");
  });

  it("分析後改了比例或分析設定 → 已過期；只改配方名稱不算", () => {
    const settings = defaultAnalysisSettings();
    const snapshot = { key: analysisInputKey(formulation(), settings) };
    expect(analysisStatus(snapshot, analysisInputKey(formulation(), settings))).toBe("current");
    expect(analysisStatus(snapshot, analysisInputKey({ ...formulation(), name: "改名" }, settings))).toBe("current");
    expect(analysisStatus(snapshot, analysisInputKey(formulation({ amount: 80 }), settings))).toBe("stale");
    expect(analysisStatus(snapshot, analysisInputKey(formulation(), { ...settings, conversionText: "80" }))).toBe("stale");
    expect(analysisStatus(snapshot, analysisInputKey(formulation({ tgChoice: "relative" }), settings))).toBe("stale");
    expect(STATUS_TEXT.stale).toBe("已過期，請重新分析");
  });
});

describe("Tg 算法：預設簡易、舊存檔", () => {
  it("舊存檔沒有 Tg 算法欄位：讀進來是簡易；請求送 simple，固化預測不送", () => {
    const old = formulation({ referencePolymer: { tableId: "PK01", name: "PHS" } });
    const parsed = parseFormulation(serializeFormulation(old));
    expect(parsed.ok).toBe(true);
    const f = parsed.ok ? parsed.formulation : old;
    expect(f.solid.components[0].tgChoice).toBeUndefined();
    const state = fromFormulation(f);
    expect(state.solidRows[0].tgChoice).toBeUndefined();
    const req = formulationRequests(toFormulation(state), null, {});
    const comp = (req.tgMixing?.body as { components: Record<string, unknown>[] }).components[0];
    expect(comp.tgChoice).toBe("simple");
    expect(cureTgChoiceFields(f.solid.components[0])).toEqual({});
  });

  it("選了相對 Tg 法：存檔與讀回保留；簡易不寫入存檔；不認得的值拒絕讀取", () => {
    const rel = formulation({ tgChoice: "relative", referencePolymer: { tableId: "PK01", name: "PHS" } });
    const text = serializeFormulation(rel);
    const back = parseFormulation(text);
    expect(back.ok && back.formulation.solid.components[0].tgChoice).toBe("relative");
    expect(cureTgChoiceFields(rel.solid.components[0])).toEqual({ tgChoice: "relative", referencePolymer: { tableId: "PK01", name: "PHS" } });
    const state = fromFormulation(rel);
    expect(toFormulation({ ...state, solidRows: state.solidRows.map((r) => ({ ...r, tgChoice: undefined })) }).solid.components[0].tgChoice).toBeUndefined();
    const bad = JSON.parse(text) as { solid: { components: Record<string, unknown>[] } };
    bad.solid.components[0].tgChoice = "other";
    expect(parseFormulation(JSON.stringify(bad)).ok).toBe(false);
  });

  it("相對 Tg 法的 Tg 列寫出 A、A 的 Tg、各單元的 k 與來源、Δf、Δα；簡易寫明書的基團加成", () => {
    const rows = formulationRows({
      tgMixing: {
        ok: true,
        status: 200,
        body: {
          ok: true,
          quantity: { value: 309.3, unit: "K", source: "Fox", status: "predicted" },
          components: [
            {
              id: "b",
              name: "PS",
              tgK: 309.3,
              tgSource: "relativeTg",
              tgMethod: "bondiRelativeTg",
              relativeTg: {
                reference: { name: "PHS", mode: "table" },
                tgA: { tgC: 150, source: "table", raw: "150" },
                aUnits: [{ label: "PHS", packingK: 0.64, packingKSource: "table" }],
                bUnits: [{ label: "PS 單元", packingK: 0.5988, packingKSource: "class" }],
                deltaF: 0.05,
                alphaLabel: "Δα 取自書的基團加成 CTE 模型（非實測）",
              },
            },
            { id: "c", name: "PMMA", tgK: 380, tgSource: "book" },
          ],
        },
      },
      mixReason: "x",
    });
    const b = rows.find((r) => r.key === "tg-b")?.reason ?? "";
    expect(b).toContain("參考材料 A「PHS」");
    expect(b).toContain("A 的 Tg 150 °C");
    expect(b).toContain("PS 單元 k = 0.5988（類別預設，非材料值）");
    expect(b).toContain("PHS k = 0.64（表內（k／Tg 表））");
    expect(b).toContain("Δf = 0.05");
    expect(b).toContain("Δα 取自書的基團加成 CTE 模型");
    expect(rows.find((r) => r.key === "tg-c")?.reason).toContain("書的基團加成");
  });
});

describe("存進資料庫：不需分子量、共聚物一筆、舊資料可讀", () => {
  const copolymerRow = {
    name: "共聚物 X",
    canonicalSmiles: PS,
    molfile: "",
    polymerEdit: { basis: "mw" as const, text: "", pdiText: "", fractionBasis: "mol" as const, firstFractionText: "70", extraUnits: [{ smiles: PMMA, fractionText: "30" }] },
  };

  it("沒填分子量的共聚物：存成一筆（含所有單元與比例），可存進資料庫", () => {
    const input = libraryInputFromRow(copolymerRow);
    expect(input.polymer).toBeUndefined();
    expect(input.polymerSetup).toEqual({ units: [{ smiles: PS, fraction: 70 }, { smiles: PMMA, fraction: 30 }], fractionBasis: "mol" });
    const added = addCompound([], input);
    expect(added.ok).toBe(true);
    expect(added.ok && added.value.library).toHaveLength(1);
  });

  it("名稱必填；共聚物單元不完整時不能存；均聚物沒填分子量也能存", () => {
    expect(librarySaveProblem({ ...copolymerRow, name: " " })).toContain("名稱必填");
    expect(librarySaveProblem({ ...copolymerRow, polymerEdit: { ...copolymerRow.polymerEdit, extraUnits: [{ smiles: PMMA, fractionText: "" }] } })).not.toBeNull();
    const homo = { name: "PS", canonicalSmiles: PS, molfile: "", polymerEdit: { basis: "mw" as const, text: "", pdiText: "" } };
    expect(librarySaveProblem(homo)).toBeNull();
    expect(addCompound([], libraryInputFromRow(homo)).ok).toBe(true);
  });

  it("從資料庫加回配方：單元與比例帶入，分子量欄留空待填；JSON 匯出入保留", async () => {
    const added = addCompound([], libraryInputFromRow(copolymerRow));
    if (!added.ok) throw new Error(added.error);
    const form = initialForm(candidateFromCompound(added.value.compound), 0, "Resin");
    expect(form.polymerEdit.text).toBe("");
    expect(form.polymerEdit.extraUnits).toEqual([{ smiles: PMMA, fractionText: "30" }]);
    expect(form.polymerEdit.firstFractionText).toBe("70");
    const json = exportLibraryJson(added.value.library, new Date("2026-12-01T00:00:00Z"));
    const outcome = await importLibraryJson([], json, async (s) => s);
    expect(outcome.ok).toBe(true);
    expect(outcome.library[0].polymerSetup).toEqual(added.value.compound.polymerSetup);
  });

  it("舊的資料（已填分子量的聚合物）照常讀取，編輯狀態不變", () => {
    expect(editFromSpec({ mnInput: 6000 })).toEqual({ basis: "mn", text: "6000", pdiText: "" });
    const old = addCompound([], { name: "舊樹脂", canonicalSmiles: PS, polymer: { mwInput: 5000, pdiInput: 1.5 } });
    expect(old.ok && old.value.compound.polymer).toEqual({ mwInput: 5000, pdiInput: 1.5 });
    expect(old.ok && old.value.compound.polymerSetup).toBeUndefined();
  });
});
