// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-29：共聚物成分 Tg 改為各單元分別算再以 Fox 式合併——結果頁成分明細讀到引擎的 copolymerFox 結果：說明欄列出各單元、± 來自引擎、方法目錄有對應。
// 回覆數字是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { idFor, methodName } from "../../src/core/methods/catalog";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { formulationRows } from "../../src/ui/engine/propertyRows";
import { cellText, explainItem } from "../../src/ui/results/explain";
import { catalogItems } from "../../src/ui/results/propertyCatalog";

const NOTE =
  "共聚物：各單元分別算 Tg，再依質量分率以 Fox 式合併；單元 1（質量分率 39.4 %）：Tg 157.7 °C（± 34.2 K；新方法補）；單元 2（質量分率 60.6 %）：Tg 104.5 °C（± 21 K；書的基團加成）；預估誤差 ±18.1 K（由各單元誤差以 Fox 式傳遞）";
const ok = (body: Record<string, unknown>): EngineReply => ({ ok: true, status: 200, body: { ok: true, ...body } });
const tgMixing = ok({
  quantity: { value: 397, unit: "K", source: "Fox", status: "predicted" },
  components: [
    {
      id: "acm",
      name: "共聚物",
      status: "ok",
      tgK: 397,
      tgSource: "copolymerFox",
      tgSourceLabel: "共聚物：各單元分別算 Tg，再依質量分率以 Fox 式合併",
      tgModel: "共聚物模型",
      tgNote: NOTE,
      methodId: "tg.copolymer_fox",
      flags: ["參考趨勢"],
    },
  ],
  componentSources: [{ id: "acm", name: "共聚物", source: "copolymerFox", label: "共聚物各單元的 Tg 以 Fox 式合併", status: "ok" }],
});

describe("共聚物成分 Tg（各單元 Fox 合併）在結果頁", () => {
  const rows = formulationRows({ tgMixing, mixReason: null });
  const row = rows.find((r) => r.key === "tg-acm")!;

  it("成分 Tg 列：說明列出各單元的 Tg 與方法，帶方法 id", () => {
    expect(row.quantity.value).toBe(397);
    expect(row.methodId).toBe("tg.copolymer_fox");
    expect(row.reason).toContain("共聚物：各單元分別算 Tg，再依質量分率以 Fox 式合併");
    expect(row.reason).toContain("單元 1");
    expect(row.reason).toContain("單元 2");
  });

  it("方法目錄有對應：引擎代號 → id → 名稱", () => {
    expect(idFor("tg_source", "copolymerFox")).toBe("tg.copolymer_fox");
    expect(methodName("tg.copolymer_fox")).toBe("共聚物：各單元 Fox 合併");
  });

  it("成分明細的格子：± 取自引擎傳遞的預估誤差；點開的說明保留各單元的行", () => {
    const items = catalogItems({ components: [{ id: "acm", name: "共聚物", polymer: true }], byComponent: { acm: [] }, formulation: rows, rh: 0.7 });
    const tg = Object.values(items).flat().find((i) => i.key === "acm-tg")!;
    expect(cellText(tg).text).toContain("± 18");
    const ex = explainItem(tg);
    expect(ex.methodId).toBe("tg.copolymer_fox");
    expect(ex.lines.some((l) => l.includes("單元 1") && l.includes("單元 2"))).toBe(true);
  });
});
