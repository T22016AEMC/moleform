// 任務 P8-53：畫面端——完全固化 Tg 的鏈段說明、固化後密度、沒填硬化溫度的四列、沒有溶劑時不送表面張力梯度、整齊刻度、
// 內部字樣、溶劑建議的標題、成分明細不重複列。只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import { niceTicks } from "../../src/ui/results/ticks";
import { cureEntries } from "../../src/ui/crosslink/CureCard";
import { kineticsEntries } from "../../src/ui/crosslink/kineticsItems";
import type { CureData, CureKinetics } from "../../src/ui/engine/crosslinkEngine";
import { surfaceGradientRequest } from "../../src/ui/engine/viscositySurfaceRequests";
import type { Formulation } from "../../src/core/formulation/types";
import { formulaModel, withCuredDensity, type FormulaEntry } from "../../src/ui/results/layout";
import { plainText } from "../../src/ui/results/vocabulary";

const END = (tgC: number) => ({ tgK: tgC + 273.15, tgC, source: "式 (6.13)" });

function cureData(networkBase: unknown, tg0Status: "predicted" | "missing" = "predicted"): CureData {
  return {
    supported: true,
    ruleId: "epoxy+amine.primary.aromatic",
    networkBase,
    tg0: tg0Status === "predicted" ? { status: "predicted", tgK: 300, tgC: 26.85, model: "Fox", messages: [] } : { status: "missing", reason: "沒有成分 Tg", model: "Fox", messages: [] },
    mCrl: { status: "predicted", value: 300, unit: "g/mol" },
    tgInf: { status: "predicted", low: END(173.4), high: END(187.4), deltaLowK: 1, deltaHighK: 2, uncertainty: { value: 15, basis: "依 10 個公開環氧網路檢驗" } },
    eq614: { status: "missing", reason: "不計算", model: "x" },
    postCure: { status: "missing", reason: "沒有固化前 Tg" },
    td: { warning: { status: "cannot-judge", text: "缺" }, components: [], excluded: [], model: "x" },
    models: { tg0: "", tgInf: "", eq614: "", postCure: "" },
    notes: { tgInf: "", kUnit: "", mCrl: "", lambda: "", fullCure: "", maxConversion: "", td: "", temperature: "", shrinkage: "" },
  } as unknown as CureData;
}

const details = (d: CureData): string[] => (cureEntries(d)[0].item.details ?? []).filter((x): x is string => typeof x === "string");

describe("完全固化 Tg 的說明（networkBase 在最外層）", () => {
  const seg = (epoxy: string, hardener: string, tgC: number, share: number) => ({ epoxy, hardener, tgK: tgC + 273.15, tgC, share });
  const base = (segments: ReturnType<typeof seg>[]) => ({ status: "predicted", tgK: 400, tgC: 126.85, model: "鏈段模型", components: [], skipped: [], segments });

  it("有 segments：一組只列鏈段 Tg，不寫占比", () => {
    const lines = details(cureData(base([seg("DGEBA", "DDS", 131.4, 1)])));
    expect(lines).toContain("網路基準 127 °C：鏈段模型");
    expect(lines).toContain("DGEBA＋DDS：鏈段 Tg 131 °C");
  });
  it("多組：每組加占比", () => {
    const lines = details(cureData(base([seg("DGEBA", "IPDA", 120, 0.6), seg("DGEBA", "D230", 36.7, 0.4)])));
    expect(lines).toContain("DGEBA＋IPDA：鏈段 Tg 120 °C（占 60 %）");
    expect(lines).toContain("DGEBA＋D230：鏈段 Tg 36.7 °C（占 40 %）");
  });
  it("沒有 segments：與原本相同（逐成分的說明）", () => {
    const lines = details(cureData({ status: "predicted", tgK: 400, tgC: 126.85, model: "Fox", components: [{ id: "a", name: "樹脂", tg0K: 300, tgInfK: 369.15, kUsed: null, mn: null, addedBackK: 0 }], skipped: [] }));
    expect(lines.some((l) => l.includes("鏈段 Tg"))).toBe(false);
    expect(lines).toContain("樹脂：Tg 369.1 K（沒有做分子量修正，固化前與網路基準相同）");
  });
  it("網路基準缺值時寫缺值原因；固化前 Tg 缺值仍列完全固化 Tg（任務 P9-1：不再另寫固化前 Tg 的說明行）", () => {
    const d = cureData({ status: "missing", reason: "公開資料中沒有夠相似的結構（A＋B）", model: "m" }, "missing");
    expect(cureEntries(d)[0].item.value).toBe("173.4～187.4");
    expect(details(d)).toContain("網路基準缺值：公開資料中沒有夠相似的結構（A＋B）");
    expect(details(d).some((l) => l.startsWith("固化前 Tg"))).toBe(false);
  });
});

describe("固化後密度（只改顯示）", () => {
  const entry = (place: string, key: string, label: string, value: number | null, unit: string, extra: Record<string, unknown> = {}): FormulaEntry => ({
    place,
    item: { key, label, value: value === null ? null : String(value), unit, status: "估算值", ...extra },
  });
  const dens = (v: number | null = 1.1, pm = "0.05") => entry("mix-density", "mix-density", "混合密度", v, "g/cm³", { pm, details: ["來源：體積加成"] });

  it("兩者都有值：改成固化後密度＝混合密度 ÷ (1 − 收縮率/100)，± 同倍數，說明最前面加一行", () => {
    const out = withCuredDensity([dens(1.1, "0.05"), entry("shrinkage", "shrinkage", "固化收縮（完全反應）", 12.5, "%")]);
    const it = out.find((e) => e.place === "mix-density")!.item;
    expect(it.label).toBe("固化後密度");
    expect(Number(it.value)).toBeCloseTo(1.1 / 0.875, 4);
    expect(Number(it.pm)).toBeCloseTo(0.05 / 0.875, 3);
    expect((it.details ?? [])[0]).toBe("固化前混合密度 1.1 g/cm³；固化收縮 12.5 %");
    expect(it.key).toBe("mix-density");
  });
  it("輸入的列不被改動（優化頁還在用）", () => {
    const d = dens();
    const s = entry("shrinkage", "shrinkage", "固化收縮（完全反應）", 5, "%");
    withCuredDensity([d, s]);
    expect(d.item.label).toBe("混合密度");
    expect(d.item.value).toBe("1.1");
  });
  it("缺收縮、收縮缺值、密度缺值：照舊顯示混合密度", () => {
    expect(withCuredDensity([dens()])[0].item.label).toBe("混合密度");
    expect(withCuredDensity([dens(), entry("shrinkage", "shrinkage", "固化收縮", null, "%")])[0].item.label).toBe("混合密度");
    expect(withCuredDensity([dens(null), entry("shrinkage", "shrinkage", "固化收縮", 5, "%")])[0].item.label).toBe("混合密度");
  });
  it("進到配方物性的膜段，列名是固化後密度", () => {
    const m = formulaModel(withCuredDensity([dens(), entry("shrinkage", "shrinkage", "固化收縮（完全反應）", 5, "%")]));
    const film = m.sections.find((s) => s.id === "film")!;
    expect(film.rows.map((r) => r.label)).toContain("固化後密度");
  });
});

describe("沒填硬化溫度：四列選填", () => {
  const k = (over: Partial<CureKinetics>): CureKinetics => ({ status: "missing", reason: "請輸入硬化溫度", ...over }) as CureKinetics;
  it("needs = cureTemp：四列都標 optional，不算進目前算不出", () => {
    const rows = kineticsEntries(k({ needs: "cureTemp" }));
    expect(rows).toHaveLength(4);
    expect(rows.every((r) => r.item.optional === true)).toBe(true);
    const m = formulaModel(rows);
    expect(m.optional).toBe(4);
    expect(m.missing).toHaveLength(0);
  });
  it("缺別的（活化能）：維持算不出", () => {
    const rows = kineticsEntries(k({ needs: "ea", reason: "缺活化能" }));
    expect(rows.some((r) => r.item.optional)).toBe(false);
    expect(formulaModel(rows).missing).toHaveLength(4);
  });
});

describe("沒有溶劑時不送表面張力梯度", () => {
  const comp = (id: string, smiles: string) => ({ id, name: id, canonicalSmiles: smiles, category: "Resin", amount: 10 });
  const f = (liquid: unknown[]): Formulation => ({ schemaVersion: 1, name: "x", solid: { unit: "g", components: [comp("a", "CCO")] }, liquid: { unit: "g", components: liquid } }) as unknown as Formulation;
  it("Liquid 區沒有成分：回 null", () => {
    expect(surfaceGradientRequest(f([]), { a: 10 }, { a: 1 })).toBeNull();
  });
  it("有溶劑：照送", () => {
    expect(surfaceGradientRequest(f([comp("s", "CCC(C)=O")]), { a: 10, s: 50 }, { a: 1, s: 0.8 })?.path).toBe("/surface-gradient");
  });
});

describe("找最佳配比的整齊刻度", () => {
  it("間距取 1、2、2.5、5 × 10ⁿ，刻度是間距的整數倍並落在範圍內", () => {
    expect(niceTicks(0, 1)).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(niceTicks(-0.0256, 1.0256)).toEqual([0, 0.5, 1]);
    expect(niceTicks(0.4, 0.9)).toEqual([0.4, 0.6, 0.8]);
    expect(niceTicks(0, 100)).toEqual([0, 25, 50, 75, 100]);
    expect(niceTicks(23, 311)).toEqual([100, 200, 300]);
  });
  it("沒有浮點尾數；範圍太小退成單點", () => {
    for (const t of niceTicks(0.1, 0.7, 5)) expect(String(t).length).toBeLessThan(6);
    expect(niceTicks(3, 3)).toEqual([3]);
  });
  it("間距不小於 (上限−下限)/(count−1)", () => {
    for (const [lo, hi] of [[0, 0.93], [12, 47], [-3, 8.8], [0.001, 0.0043]] as const) {
      const t = niceTicks(lo, hi);
      expect(t.length).toBeGreaterThanOrEqual(2);
      expect(t[1] - t[0]).toBeGreaterThanOrEqual((hi - lo) / 4 - 1e-12);
      expect(t[0]).toBeGreaterThanOrEqual(lo);
      expect(t[t.length - 1]).toBeLessThanOrEqual(hi);
    }
  });
});

describe("內部字樣", () => {
  it("plainText 不留規則代號：「沿用規則 x.y 的」→「沿用規則表中的」", () => {
    expect(plainText("沿用規則 epoxy+pag.cationic 的環氧開環值")).toBe("沿用規則表中的環氧開環值");
  });

  it("plainText 去掉「（規則 英數代號）」", () => {
    expect(plainText("聚醯胺酸環化（規則 polyamic.imidization）不是交聯")).toBe("聚醯胺酸環化不是交聯");
    expect(plainText("成分 A（規則 epoxy+amine.primary.aromatic）與 B")).toBe("成分 A與 B");
    expect(plainText("沒有括號的規則說明")).toBe("沒有括號的規則說明");
  });
});
