// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-28 第 18～23 點：共聚物組成掃描——掃描點走與結果頁成分明細相同的請求與列；「目前組成」＝結果頁的值（逐字）；兩端＝均聚物。
// 公開代表結構（D75）；回覆數字是測試用的輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import type { Component, Formulation } from "../../src/core/formulation/types";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { componentDensityRequest, formulationRequests, thermalRequests, unitRequests } from "../../src/ui/engine/propertyRequests";
import { formulationRows, unitRows } from "../../src/ui/engine/propertyRows";
import { cellText } from "../../src/ui/results/explain";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { rowLabel, tgPoints } from "../../src/ui/optimize/CopolymerScan";
import { catalogComponent, pointCells, pointComponent, pointRequests, polymerMn, scanTargets, SCAN_POINT_LIMIT_MS, SCAN_THREE_UNITS_NOTE, SCAN_X_PERCENT, unitFractions } from "../../src/ui/optimize/scanPoints";

const ACE = "[*:1]C1C([*:2])c2cccc3cccc1c23";
const MMA = "[*:1]CC([*:2])(C)C(=O)OC";
const STY = "[*:1]CC([*:2])c1ccccc1";

const copolymer = (extra: Partial<Component> = {}): Component => ({
  id: "acm",
  name: "共聚物",
  canonicalSmiles: ACE,
  category: "Resin",
  amount: 25,
  polymer: { mwInput: 30000, units: [{ smiles: ACE, fraction: 30 }, { smiles: MMA, fraction: 70 }], fractionBasis: "mol" },
  tgChoice: "relative",
  referencePolymer: { tableId: "PK01" },
  packingK: 0.68,
  density: 1.1,
  ...extra,
});

describe("掃描對象", () => {
  it("只有兩單元共聚物可掃描；三個以上單元只顯示不提供的說明；均聚物與小分子不列", () => {
    const three = copolymer({ id: "three", polymer: { mwInput: 1, units: [{ smiles: ACE, fraction: 30 }, { smiles: MMA, fraction: 40 }, { smiles: STY, fraction: 30 }], fractionBasis: "mol" } });
    const homo = copolymer({ id: "homo", polymer: { mwInput: 1 } });
    const small = { ...copolymer({ id: "small", canonicalSmiles: "CCO" }), polymer: undefined };
    const t = scanTargets([copolymer(), three, homo, small]);
    expect(t.scannable.map((c) => c.id)).toEqual(["acm"]);
    expect(t.tooMany.map((c) => c.id)).toEqual(["three"]);
    expect(scanTargets([homo, small]).scannable).toHaveLength(0); // 配方①②這類沒有共聚物：整段不顯示
    expect(SCAN_THREE_UNITS_NOTE).toBe("三個以上單元的共聚物不提供組成掃描");
  });

  it("掃描點：0、10、20…100 %，共 11 點；單點時間上限 5 分鐘", () => {
    expect(SCAN_X_PERCENT).toEqual([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]);
    expect(SCAN_POINT_LIMIT_MS).toBe(300000);
  });
});

describe("掃描點的成分：同一個成分換了組成，其餘設定不變", () => {
  it("中間點：兩單元、莫耳基準、比例合計 100；名稱、Tg 算法、參考材料、k、密度、Mw 都沿用", () => {
    const p = pointComponent(copolymer(), 0.3);
    expect(p.polymer?.units).toEqual([{ smiles: ACE, fraction: 30 }, { smiles: MMA, fraction: 70 }]);
    expect(p.polymer?.fractionBasis).toBe("mol");
    expect(p.polymer?.mwInput).toBe(30000);
    expect(p).toMatchObject({ name: "共聚物", category: "Resin", tgChoice: "relative", referencePolymer: { tableId: "PK01" }, packingK: 0.68, density: 1.1 });
    const q = pointComponent(copolymer(), 0.1).polymer!.units!;
    expect(q[0].fraction + q[1].fraction).toBeCloseTo(100, 9);
  });

  it("原本是 wt% 基準的成分，掃描點仍以 mol% 掃", () => {
    const wt = copolymer({ polymer: { mwInput: 30000, units: [{ smiles: ACE, fraction: 20 }, { smiles: MMA, fraction: 80 }], fractionBasis: "wt" } });
    expect(pointComponent(wt, 0.5).polymer?.fractionBasis).toBe("mol");
  });

  it("兩端（0 與 100 %）是兩個均聚物：結構是單元 2 或單元 1，沒有 units", () => {
    const at0 = pointComponent(copolymer(), 0);
    const at100 = pointComponent(copolymer(), 1);
    expect(at0.canonicalSmiles).toBe(MMA);
    expect(at100.canonicalSmiles).toBe(ACE);
    expect(at0.polymer?.units).toBeUndefined();
    expect(at100.polymer?.units).toBeUndefined();
    expect(at0.polymer?.mwInput).toBe(30000);
    // 請求與「直接把均聚物放進配方」逐項相同
    const homo = copolymer({ canonicalSmiles: MMA, polymer: { mwInput: 30000 } });
    expect(pointRequests(at0, 15000, 0.7, "solid")).toEqual(pointRequests(homo, 15000, 0.7, "solid"));
    expect(unitRequests(at0).find((r) => r.path === "/dielectric")?.body).toEqual({ smiles: MMA });
  });
});

describe("每個點的請求＝結果頁成分明細的請求", () => {
  const fullFormulation = (c: Component): Formulation => ({ schemaVersion: 1, name: "t", solid: { unit: "g", components: [c as Component<"Resin">] }, liquid: { unit: "g", components: [] } });

  it("目前組成：Tg、密度、介電、吸濕的請求本文與結果頁完全相同", () => {
    const c = copolymer();
    const rh = 0.7;
    const page = formulationRequests(fullFormulation(c), null, { acm: 15000 }, rh);
    const scan = pointRequests(c, 15000, rh, "solid");
    // 成分 Tg：同一個 tgMixingComponent
    expect((scan.tgMixing?.body.components as unknown[])[0]).toEqual((page.tgMixing?.body.components as unknown[])[0]);
    expect(scan.tgMixing?.body.mn).toEqual({ acm: 15000 });
    // 其餘三項：與結果頁每個成分各送的請求相同
    const dielectric = unitRequests(c).find((r) => r.path === "/dielectric");
    const moisture = thermalRequests(c, rh).find((r) => r.path === "/moisture");
    const density = componentDensityRequest(c);
    expect(scan.others).toEqual([dielectric, moisture, density]);
  });

  it("Liquid 區的成分：不送成分 Tg（只算固體區）與吸濕量（與結果頁相同）", () => {
    const scan = pointRequests(copolymer(), 15000, 0.7, "liquid");
    expect(scan.tgMixing).toBeNull();
    expect(scan.others.map((r) => r.path)).toEqual(["/dielectric", "/mixture-density"]);
  });

  it("Mn 修正：與配方頁同一個換算（Mw 輸入＋各單元平均質量）", () => {
    const analysis = { ok: true as const, attachmentCount: 2 as const, attachmentOrder: [1, 2] as [1, 2], mUnit: 100, formula: "", mEnds: 0, endsFilled: [false, false] as [boolean, boolean] };
    const r = polymerMn({ mwInput: 30000 }, analysis);
    expect(r.mn).toBe(15000); // PDI 預設 2
    expect(r.unitWeight).toBe(100);
    expect(polymerMn(undefined, analysis)).toEqual({ mn: undefined, unitWeight: undefined });
  });
});

describe("掃描的格子＝結果頁成分明細的格子（逐字）", () => {
  const ok = (body: Record<string, unknown>): EngineReply => ({ ok: true, status: 200, body: { ok: true, ...body } });
  const q = (value: number | null, unit: string, source: string, extra: Record<string, unknown> = {}) => ({ value, unit, source, status: value === null ? "missing" : "predicted", ...extra });
  const replies = {
    tgMixing: ok({
      quantity: q(433.4, "K", "Fox"),
      components: [{ id: "acm", name: "共聚物", status: "ok", tgK: 433.4, tgModel: "測試模型", tgSource: "book", tgSourceLabel: "書的基團加成" }],
    }),
    byPath: {
      "/mixture-density": ok({ components: [{ name: "共聚物", density: 1.1823, densitySource: "predicted", vm: 123.4 }] }),
      "/dielectric": ok({ quantities: { epsilon: q(2.9876, "", "式 11.8", { uncertainty: { value: 0.234, unit: "" } }) } }),
      "/moisture": ok({ rh: 0.7, quantity: q(0.8321, "g 水／100 g", "Table 18.14") }),
    } as Record<string, EngineReply>,
  };

  it("pointCells 與結果頁路徑（unitRows＋formulationRows＋catalogItems）的四個格子文字相同", () => {
    const c = copolymer();
    const cells = pointCells(c, replies, 0.7);
    // 結果頁路徑
    const rows = unitRows(replies.byPath, true);
    const page = catalogItems({ components: [catalogComponent(c)], byComponent: { acm: rows }, formulation: formulationRows({ tgMixing: replies.tgMixing, mixReason: null }), rh: 0.7 });
    const all = Object.values(page).flat();
    const pick = (suffix: string) => all.find((i) => i.key === `acm-${suffix}`)!;
    expect(cellText(cells.tg!)).toEqual(cellText(pick("tg")));
    expect(cellText(cells.density!)).toEqual(cellText(pick("density")));
    expect(cellText(cells.epsilon!)).toEqual(cellText(pick("eps")));
    expect(cellText(cells.moisture!)).toEqual(cellText(pick("moisture")));
    // 具體文字（P8-16 數字格式：K→°C、± 取 2 位有效數字）
    expect(cellText(cells.tg!).text).toBe("160 °C");
    expect(cellText(cells.epsilon!).text).toBe("2.99 ± 0.23");
    expect(cellText(cells.moisture!).text).toContain("0.832");
  });

  it("算不出的格寫缺值，點開有原因", () => {
    const c = copolymer();
    const cells = pointCells(c, { tgMixing: ok({ components: [{ id: "acm", name: "共聚物", status: "missing", tgK: null, missingReason: "缺基團，算不出無限分子量 Tg" }], quantity: q(null, "K", "Fox") }), byPath: {} }, 0.7);
    expect(cellText(cells.tg!).text).toBe("缺值");
    expect(cells.tg?.reason).toContain("缺基團");
  });
});

describe("組成與圖", () => {
  it("單元的質量分率由各單元質量換算；質量不明時 wt 為 null", () => {
    expect(unitFractions(0.5, 100, 300).wt).toBeCloseTo(0.25, 12);
    expect(unitFractions(0, 100, 300).wt).toBe(0);
    expect(unitFractions(1, 100, 300).wt).toBe(1);
    expect(unitFractions(0.5, null, 300).wt).toBeNull();
  });

  it("每列同時顯示 mol% 與 wt%", () => {
    expect(rowLabel({ xMol: 0.3, wt: 0.4231, kind: "grid" })).toBe("30 mol%（42.3 wt%）");
    expect(rowLabel({ xMol: 0.3, wt: null, kind: "current" })).toBe("30 mol%");
  });

  it("Tg 折線圖的點：°C、目前組成另標、缺值為 null", () => {
    const mk = (xMol: number, kind: "grid" | "current", tgK: string | null) => ({ key: `${kind}${xMol}`, kind, xMol, wt: null, ms: 1, cells: tgK === null ? {} : { tg: { key: "k", label: "", value: tgK, unit: "K", status: "predicted" } } });
    const pts = tgPoints([mk(0, "grid", "400"), mk(0.3, "current", "420"), mk(0.5, "grid", null)]);
    expect(pts.map((p) => p.x)).toEqual([0, 30, 50]);
    expect(pts[0].y).toBeCloseTo(126.85, 2);
    expect(pts[1].current).toBe(true);
    expect(pts[2].y).toBeNull();
  });
});
