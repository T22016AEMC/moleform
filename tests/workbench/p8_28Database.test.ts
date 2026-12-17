// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-28 第 5～11 點、第 17 點：連接點 * 的說明與範例、資料庫溶劑與堆積係數 k 分頁、結構預覽框舊字。
import { beforeAll, describe, expect, it } from "vitest";
import { createElement, isValidElement, type ReactElement, type ReactNode } from "react";
import { bundledTexts, loadTables } from "../../src/core/data/load";
import { filterPackingK, filterSolvents, packingKTableRows, solventReviewText, solventSummaries } from "../../src/core/data/databaseTables";
import { PACKING_K_ROWS } from "../../src/core/data/packingCoefficientK";
import { densitySourceText, solventOptions } from "../../src/core/data/solventOptions";
import { getRDKit } from "../../src/core/rdkit/loader";
import type { RDKitModule } from "../../src/core/rdkit/types";
import { connectionPointNotice } from "../../src/core/structure/inputErrors";
import { validateStructure } from "../../src/core/structure/validate";
import { StarHelp } from "../../src/ui/polymer/StarHelp";
import { STAR_EXAMPLES, STAR_FIGURE_NOTE, STAR_HELP, STAR_UNIT_HELP } from "../../src/ui/polymer/starText";
import { candidateFromSolvent } from "../../src/ui/workbench/model";

let RDKit: RDKitModule;
beforeAll(async () => {
  RDKit = await getRDKit();
});

const solventRows = loadTables(bundledTexts).tables.solvents.rows;

/** 走訪 React 元素樹，收集有 onClick 的元素 */
function clickables(node: ReactNode, out: ReactElement<{ onClick?: () => void; children?: ReactNode }>[] = []) {
  if (Array.isArray(node)) node.forEach((n) => clickables(n, out));
  else if (isValidElement(node)) {
    const el = node as ReactElement<{ onClick?: () => void; children?: ReactNode }>;
    if (typeof el.props.onClick === "function") out.push(el);
    clickables(el.props.children, out);
  }
  return out;
}

describe("連接點 * 的說明與範例", () => {
  it("三個範例：聚乙烯、聚苯乙烯、聚甲基丙烯酸甲酯；都是兩個 * 的合法重複單元", () => {
    expect(STAR_EXAMPLES.map((e) => [e.name, e.smiles])).toEqual([
      ["聚乙烯", "*CC*"],
      ["聚苯乙烯", "*CC(*)c1ccccc1"],
      ["聚甲基丙烯酸甲酯", "*CC(*)(C)C(=O)OC"],
    ]);
    for (const e of STAR_EXAMPLES) {
      const v = validateStructure(RDKit, e.smiles);
      expect(v.valid).toBe(true);
      expect(e.smiles.split("*").length - 1).toBe(2);
    }
  });

  it("點範例只把文字填進輸入框（onPick 收到的就是範例 SMILES），不加入配方", () => {
    const picked: string[] = [];
    const tree = createElement(StarHelp, { onPick: (s: string) => picked.push(s) });
    const rendered = (StarHelp as (p: { onPick: (s: string) => void }) => ReactElement)({ onPick: (s) => picked.push(s) });
    expect(isValidElement(tree)).toBe(true);
    const buttons = clickables(rendered);
    expect(buttons).toHaveLength(3);
    buttons.forEach((b) => b.props.onClick?.());
    expect(picked).toEqual(STAR_EXAMPLES.map((e) => e.smiles));
  });

  it("固定說明文字", () => {
    expect(STAR_HELP).toBe("聚合物請輸入重複單元，兩端各放一個 *（連接點，代表接到相鄰的單元）");
    expect(STAR_UNIT_HELP).toBe("每個單元都是一個重複單元，兩端各一個 *");
    expect(STAR_FIGURE_NOTE).toBe("* ＝ 重複單元的連接點");
  });
});

describe("結構預覽框舊字（P8-6 第 56 點）", () => {
  it("提示改成描述目前功能的白話，不再有階段名稱", () => {
    expect(connectionPointNotice).toBe("含連接點 *；可在「聚合物設定」填入 Mw 與 PDI（或改填 Mn、DP），也可新增單元成為共聚物");
    expect(connectionPointNotice).not.toMatch(/Phase|階段/);
    expect(validateStructure(RDKit, "*CC*").problems[0].message).toBe(connectionPointNotice);
  });
});

describe("資料庫「溶劑」分頁", () => {
  const all = solventSummaries(solventRows);

  it("列數＝溶劑資料表的溶劑數", () => {
    expect(all.length).toBe(new Set(solventRows.map((r) => r.solvent_id)).size);
    expect(all.reduce((n, s) => n + s.rows.length, 0)).toBe(solventRows.length); // 每一列資料都在展開裡，不複製、不漏
  });

  it("欄位直接取自資料表：沸點、密度、黏度（附溫度）、表面張力、δD／δP／δH", () => {
    for (const s of all) {
      const find = (property: string) => solventRows.filter((r) => r.solvent_id === s.id && r.property === property && r.value !== null);
      for (const [got, property] of [[s.boilingPoint, "boiling_point"], [s.density, "density"], [s.viscosity, "viscosity"], [s.surfaceTension, "surface_tension"], [s.hspD, "hsp_d"], [s.hspP, "hsp_p"], [s.hspH, "hsp_h"]] as const) {
        const rows = find(property);
        if (rows.length === 0) expect(got).toBeNull();
        else {
          expect(got).not.toBeNull();
          expect(rows.some((r) => r.value === got!.value && r.temperature_c === got!.temperatureC)).toBe(true);
        }
      }
    }
  });

  it("「只看待審」：只留有待審列的溶劑；名稱（中英文）與 CAS 搜尋", () => {
    const pending = filterSolvents(all, "", true);
    expect(pending.every((s) => s.rows.some((r) => r.review_status === "pending"))).toBe(true);
    expect(pending.length).toBe(all.filter((s) => s.rows.some((r) => r.review_status === "pending")).length);
    const first = all[0];
    expect(filterSolvents(all, first.nameZh.slice(0, 2), false).some((s) => s.id === first.id)).toBe(true);
    expect(filterSolvents(all, first.nameEn.toUpperCase(), false).some((s) => s.id === first.id)).toBe(true);
    expect(filterSolvents(all, "沒有這個溶劑zzz", false)).toHaveLength(0);
    expect(solventReviewText(first)).toMatch(/^(已審核|待審)/);
  });

  it("從溶劑分頁加入配方：結構與密度和加入成分視窗「從溶劑資料表選取」相同", () => {
    const options = solventOptions(solventRows);
    expect(options.length).toBe(all.length);
    for (const s of all) {
      const o = options.find((x) => x.id === s.id)!;
      expect(o.smiles).toBe(s.smiles);
      expect(o.density?.value ?? null).toBe(s.density?.value ?? null);
      expect(o.density?.temperatureC ?? null).toBe(s.density?.temperatureC ?? null);
    }
    // 視窗以預先選好的溶劑 id 走同一條 candidateFromSolvent
    const o = options[0];
    const v = validateStructure(RDKit, o.smiles);
    const cand = candidateFromSolvent(v, o, densitySourceText(o));
    expect(cand?.canonicalSmiles).toBe(v.canonicalSmiles);
    expect(cand?.density).toBe(o.density?.value);
  });
});

describe("資料庫「堆積係數 k」分頁", () => {
  const rows = packingKTableRows();
  it("列數＝k 表筆數（50），欄位直接取自 k 表", () => {
    expect(rows).toHaveLength(PACKING_K_ROWS.length);
    expect(rows).toHaveLength(50);
    rows.forEach((r, i) => {
      expect(r.row).toBe(PACKING_K_ROWS[i]);
    });
  });
  it("結構取自結構附表；沒有結構的列不畫圖", () => {
    expect(rows.filter((r) => r.smiles !== "").length).toBeGreaterThan(0);
    for (const r of rows.filter((x) => x.smiles === "")) expect(r.smilesNote.length).toBeGreaterThan(0);
  });
  it("名稱搜尋", () => {
    const name = PACKING_K_ROWS[3].name;
    expect(filterPackingK(rows, name).some((r) => r.row.id === PACKING_K_ROWS[3].id)).toBe(true);
    expect(filterPackingK(rows, "")).toHaveLength(50);
    expect(filterPackingK(rows, "沒有這個聚合物zzz")).toHaveLength(0);
  });
});
