// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-51：結果頁拿掉算不準的列、說明不放程式內部字眼。只檢查程式行為（D17）；數值是測試用的輸入，不是材料數據。
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { methodOf } from "../../src/core/methods/catalog";
import type { PropertyRow } from "../../src/ui/engine/propertyRows";
import { ExplainPanel } from "../../src/ui/results/ResultsLayout";
import { explainItem } from "../../src/ui/results/explain";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import type { ResultItem } from "../../src/ui/results/ResultList";
import { hasBanned, scrubText } from "../../src/ui/results/scrub";

const quantity = (value: number | null, unit = ""): PropertyRow["quantity"] => ({ value, unit, source: "測試", status: value === null ? "missing" : "predicted" });
const row = (key: string, value: number | null, unit = "", extra: Partial<PropertyRow> = {}): PropertyRow => ({ key, label: "", quantity: quantity(value, unit), ...extra });

const poly = { id: "p", name: "聚合物", polymer: true };
const small = { id: "s", name: "小分子", polymer: false };

const allItems = (cat: ReturnType<typeof catalogItems>): ResultItem[] => Object.values(cat).flatMap((v) => v ?? []);

describe("拿掉的列（整列消失）", () => {
  const byComponent = {
    p: [
      row("cte-rubbery", 6e-4, "K⁻¹"),
      row("cte-glassy", 2.8e-4, "K⁻¹"),
      row("cte-glassy-similar", 9e-5, "K⁻¹", { methodId: "cte.glassy", alpha: 2.7e-4 }),
      row("bulk-modulus", 3.5, "GPa"),
      row("shear-modulus", 1.2, "GPa"),
      row("moisture", 1.2, "g 水／100 g"),
    ],
    s: [row("cte-glassy-similar", null, "K⁻¹"), row("moisture", 0.4, "g 水／100 g"), row("epsilon", 3.2, "", { epsMethod: "newMethod" })],
  } as Record<string, PropertyRow[]>;
  const items = allItems(catalogItems({ components: [poly, small], byComponent, formulation: null, rh: 0.7 }));
  const keys = items.map((i) => i.key);

  it("Tg 以上的熱膨脹、體積模數 K 不顯示；Tg 以下只留一列", () => {
    expect(keys).not.toContain("p-cte-r");
    expect(keys.filter((k) => k.startsWith("p-cte"))).toEqual(["p-cte-g"]);
    expect(keys.filter((k) => k.startsWith("s-cte"))).toEqual([]); // 任務 P11-4：小分子不適用，不列成缺值
    expect(items.find((i) => i.label.includes("體積模數"))).toBeUndefined();
  });

  it("小分子的吸濕量、來自描述值估算的 ε 不顯示；聚合物吸濕量照顯示", () => {
    expect(keys).not.toContain("s-moisture");
    expect(keys).not.toContain("s-eps");
    expect(keys).toContain("p-moisture");
  });

  it("小分子的 ε 若是文獻值照顯示", () => {
    const lit = allItems(catalogItems({ components: [small], byComponent: { s: [row("epsilon", 3.2, "", { epsMethod: "literature" })] }, formulation: null, rh: 0.7 }));
    expect(lit.map((i) => i.key)).toContain("s-eps");
  });
});

describe("混合介電常數只在條件成立時顯示", () => {
  const formulation = [row("mix-eps-lich", 3.0), row("mix-eps-upper", 3.1), row("mix-eps-lower", 2.9)];
  const run = (showMixedEpsilon?: boolean) => allItems(catalogItems({ components: [poly], byComponent: { p: [] }, formulation, rh: 0.7, showMixedEpsilon })).find((i) => i.key === "mix-eps");
  it("條件成立（或省略）時顯示", () => {
    expect(run(true)?.value).toBe("3");
    expect(run()?.value).toBe("3");
  });
  it("條件不成立時整列消失，不留缺值", () => {
    expect(run(false)).toBeUndefined();
  });
});

describe("點開數字的說明", () => {
  const item: ResultItem = { key: "x", label: "測試列", value: "1.0", unit: "", status: "估算值", methodId: "tg.public" } as ResultItem;
  it("ExplainPanel 沒有「限制」一欄，仍有狀態、方法與統一備註", () => {
    const html = renderToStaticMarkup(createElement(ExplainPanel, { item, onClose: () => undefined }));
    expect(html).not.toContain("限制");
    expect(html).toContain("狀態");
    expect(html).toContain("方法");
    expect(html).toContain("非實測值");
  });
  it("說明行不含任務編號、參考趨勢、待審、檔名", () => {
    const e = explainItem({ ...item, details: ["成分：A；任務 P8-42 D 的規則", "參考趨勢，未做分子量修正", "結構對應待審", "查 functional_groups.csv", "用了成分 B"] } as ResultItem);
    for (const l of e.lines) expect(hasBanned(l)).toBe(false);
    expect(e.lines.join("｜")).toContain("用了成分 B");
  });
});

describe("scrubText 拿掉代號（任務 P11-4）", () => {
  it("拿掉任務編號與反應規則代號；一般文字與化學名稱不動", () => {
    expect(scrubText("自行撰寫；P7-2（D67）單位鍵體積變化：Stansbury")).toBe("自行撰寫；單位鍵體積變化：Stansbury");
    expect(scrubText("加催化劑的值見 melamine.methylol+hydroxyl.alcohol 的出處")).toBe("加催化劑的值見同類反應的出處");
    expect(scrubText("PMMA；P3HT；Na+ 與 C+O；mol/kg")).toBe("PMMA；P3HT；Na+ 與 C+O；mol/kg");
  });
});

describe("scrubText", () => {
  it("整句只有禁字內容時回傳 null", () => {
    expect(scrubText("參考趨勢")).toBeNull();
    expect(scrubText("見 reaction_rules.csv")).toBeNull();
  });
  it("保留沒有禁字的分句與括號", () => {
    expect(scrubText("反應：A（較快）；參考趨勢")).toBe("反應：A（較快）");
  });
  it("括號內只有禁字時整組括號刪掉", () => {
    expect(scrubText("新方法（參考趨勢）")).toBe("新方法");
  });
  it("任務編號與決定編號被擋", () => {
    expect(hasBanned("任務 P8-50")).toBe(true);
    expect(hasBanned("D89")).toBe(true);
    expect(hasBanned("一般文字")).toBe(false);
  });
});

describe("方法目錄", () => {
  it("公開資料法的 Tg 有目錄項目，限制與出處寫在計算方法頁", () => {
    const m = methodOf("tg.public");
    expect(m).toBeTruthy();
    expect(JSON.stringify(m)).toContain("0.65");
  });
});
