// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-40：分解溫度定義設定、/td 請求與結果列名稱、說明列出五個值、固化比較的請求、HSP 三列與溶解性小字、催化劑用量（Solid ＋ Liquid）。只檢查程式與資料結構（D17）。
import { describe, expect, it } from "vitest";
import type { CrosslinkResult } from "../../src/core/crosslink/types";
import { cureBody, compositionMassRel } from "../../src/ui/engine/crosslinkEngine";
import { DEFAULT_TD_LEVEL, TD_LEVELS, tdLevelText, thermalRequests } from "../../src/ui/engine/propertyRequests";
import { tdLevelsText, unitRows } from "../../src/ui/engine/propertyRows";
import { hspSubText, polymerHspItems } from "../../src/ui/engine/SolventBlocks";
import { analysisInputKey, defaultAnalysisSettings, settingsForSave, settingsFromSaved } from "../../src/ui/results/analysis";
import { cellText, explainItem } from "../../src/ui/results/explain";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { checkField, fieldShown, FIELD_RULES } from "../../src/ui/workbench/fieldRules";
import { settingsFieldErrors } from "../../src/ui/workbench/AnalysisSettingsPanel";
import { methodOf } from "../../src/core/methods/catalog";
import type { Formulation } from "../../src/core/formulation/types";

const f0: Formulation = { schemaVersion: 1, name: "x", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };

describe("分析設定「分解溫度定義」", () => {
  it("可選 Td99、Td98、Td95、Td90、Td50，預設 Td95；名稱寫出失重百分比", () => {
    expect([...TD_LEVELS]).toEqual([99, 98, 95, 90, 50]);
    expect(DEFAULT_TD_LEVEL).toBe(95);
    expect(defaultAnalysisSettings().tdLevel).toBe(95);
    expect(TD_LEVELS.map(tdLevelText)).toEqual(["Td99（失重 1 %）", "Td98（失重 2 %）", "Td95（失重 5 %）", "Td90（失重 10 %）", "Td50（失重 50 %）"]);
  });
  it("存檔再開啟仍保留；舊專案檔沒有這欄或格式不合用 Td95", () => {
    const s = { ...defaultAnalysisSettings(), tdLevel: 98 as const };
    expect(settingsFromSaved(settingsForSave(s)).tdLevel).toBe(98);
    const old = settingsForSave(defaultAnalysisSettings());
    delete old.tdLevel;
    expect(settingsFromSaved(old).tdLevel).toBe(95);
    expect(settingsFromSaved({ ...old, tdLevel: 97 }).tdLevel).toBe(95);
    expect(settingsFromSaved({ ...old, tdLevel: "98" }).tdLevel).toBe(95);
  });
  it("改了設定結果就標已過期（在比對鍵裡）", () => {
    const s = defaultAnalysisSettings();
    expect(analysisInputKey(f0, { ...s, tdLevel: 90 })).not.toBe(analysisInputKey(f0, s));
  });
  it("欄位規則：用在分解溫度與固化比較；兩項都沒勾才不顯示；不是數字欄位，不會產生錯誤", () => {
    const r = FIELD_RULES.tdLevel;
    expect(r.items).toEqual(["thermal.td", "reaction.cure"]);
    expect(r.usedIn).toContain("完全固化 Tg 與分解溫度比較");
    expect(fieldShown("tdLevel", [])).toBe(true);
    expect(fieldShown("tdLevel", ["thermal.td"])).toBe(true);
    expect(fieldShown("tdLevel", ["thermal.td", "reaction.cure"])).toBe(false);
    expect(checkField("tdLevel", "")).toBeNull();
    expect(settingsFieldErrors(defaultAnalysisSettings())).toEqual([]);
  });
});

describe("請求", () => {
  const c = { canonicalSmiles: "*CC(*)(C)C(=O)OC", polymer: undefined, crystallizable: undefined } as never;
  it("/td 帶 tdLevel（沒給＝95）", () => {
    const body = (level?: number) => (level === undefined ? thermalRequests(c) : thermalRequests(c, 0.7, false, level)).find((r) => r.path === "/td")?.body as { tdLevel: number };
    expect(body().tdLevel).toBe(95);
    expect(body(98).tdLevel).toBe(98);
  });
  it("固化的請求帶 tdLevel；沒給就不帶（引擎預設 95）", () => {
    const result = { pairs: [], components: [] } as unknown as CrosslinkResult;
    const f: Formulation = { ...f0, solid: { unit: "g", components: [] } };
    expect((cureBody(result, f, null, {}, null, 90) as { tdLevel?: number }).tdLevel).toBe(90);
    expect("tdLevel" in cureBody(result, f, null, {}, null)).toBe(false);
  });
});

describe("結果頁「分解溫度」列", () => {
  const levels = { "99": { tdK: 559.65, tdC: 286.5 }, "98": { tdK: 569.35, tdC: 296.2 }, "95": { tdK: 582.85, tdC: 309.7 }, "90": { tdK: 593.65, tdC: 320.5 }, "50": { tdK: 624.05, tdC: 350.9 } };
  const reply = (level: number) => ({
    ok: true as const,
    status: 200,
    body: {
      ok: true,
      tdLevel: level,
      method: "book",
      quantity: { value: levels[String(level) as keyof typeof levels].tdK, unit: "K", source: "s", status: "predicted", methodId: "td.book_yd", t0K: 604.29, level, levels, uncertainty: { value: level === 50 ? 54 : 50, unit: "K", n: 25, basis: "b" } },
    },
  });
  const items = (level: number, tdLevel?: number) =>
    catalogItems({ components: [{ id: "a", name: "樹脂", polymer: true }], byComponent: { a: unitRows({ "/td": reply(level) }, true) }, formulation: null, rh: 0.7, ...(tdLevel === undefined ? {} : { tdLevel }) }).thermal ?? [];
  it("名稱依設定：分解溫度 Td95（失重 5 %）等；舊呼叫沒給設定用 Td95", () => {
    expect(items(98, 98).find((i) => i.key === "a-td")?.label).toBe("分解溫度 Td98（失重 2 %）— 樹脂");
    expect(items(95).find((i) => i.key === "a-td")?.label).toBe("分解溫度 Td95（失重 5 %）— 樹脂");
    expect(items(50, 50).find((i) => i.key === "a-td")?.label).toBe("分解溫度 Td50（失重 50 %）— 樹脂");
  });
  it("數值與 ±：Td95 ± 50 K（顯示 °C）；Td50 ± 54 K", () => {
    const t95 = items(95, 95).find((i) => i.key === "a-td");
    expect(cellText(t95!).text).toBe("310 ± 50 °C");
    expect(items(50, 50).find((i) => i.key === "a-td")?.pm).toBe("54");
  });
  it("點開的說明一律列出五個值與換算的起點，不用改設定也看得到", () => {
    for (const level of [95, 50]) {
      const lines = explainItem(items(level, level).find((i) => i.key === "a-td")!).lines.join("\n");
      for (const x of ["Td99 286.5 °C", "Td98 296.2 °C", "Td95 309.7 °C", "Td90 320.5 °C", "Td50 350.9 °C"]) expect(lines).toContain(x);
      expect(lines).toContain("Td,1/2 331.1 °C");
    }
    expect(tdLevelsText(undefined)).toBe("");
    expect(tdLevelsText({ value: 1 })).toBe("");
  });
});

describe("催化劑用量：Solid ＋ Liquid 全部成分（第 14–16 點）", () => {
  const MW = { dgeba: 340.4, tpp: 262.29 };
  const solidComps = [
    { id: "dgeba", name: "DGEBA", canonicalSmiles: "C1OC1", category: "Resin", amount: 60, isResin: true },
    { id: "novolac", name: "苯酚酚醛", canonicalSmiles: "[*:1]c1cc(C[*:2])ccc1O", category: "Crosslinker", amount: 40, polymer: { mnInput: 700 } },
  ];
  const tppG = 0.01 * 2 * (60 / MW.dgeba) * MW.tpp; // 對環氧基 1 mol%
  const recipe = (where: "solid" | "liquid"): Formulation =>
    ({
      schemaVersion: 1,
      name: "x",
      solid: { unit: "g", components: where === "solid" ? [...solidComps, { id: "tpp", name: "三苯基膦", canonicalSmiles: "P", category: "Catalyst/Initiator", amount: tppG }] : solidComps },
      liquid: { unit: "g", components: [{ id: "mek", name: "MEK", canonicalSmiles: "CCC(C)=O", category: "Solvent", amount: 50 }, ...(where === "liquid" ? [{ id: "tpp", name: "三苯基膦", canonicalSmiles: "P", category: "Other Liquid", amount: tppG }] : [])] },
    }) as unknown as Formulation;
  const molPct = (rel: Record<string, number>) => (rel.tpp / MW.tpp / ((2 * rel.dgeba) / MW.dgeba)) * 100;

  it("催化劑放 Solid 或 Liquid，相對質量都算得出，用量都是對環氧基 1 mol%（引擎算出 66.9 °C 見 engine/tests/test_p8_40.py）", () => {
    for (const where of ["solid", "liquid"] as const) {
      const rel = compositionMassRel(recipe(where), MW);
      expect(rel.dgeba).toBe(60);
      expect(rel.tpp).toBeCloseTo(tppG, 12);
      expect(rel.mek).toBe(50);
      expect(molPct(rel)).toBeCloseTo(1, 9);
    }
  });
  it("Solid 用 mol%（用量不是質量百分比）：用各相組成表換算出的質量，同一基準", () => {
    const f = { ...recipe("solid"), solid: { unit: "mol", components: [{ ...solidComps[0], amount: 90 }, { id: "tpp", name: "三苯基膦", canonicalSmiles: "P", category: "Catalyst/Initiator", amount: 10 }] } } as unknown as Formulation;
    const rel = compositionMassRel(f, MW);
    // 莫耳比 90 : 10 → 質量比 90 × 340.4 : 10 × 262.29
    expect(rel.tpp / rel.dgeba).toBeCloseTo((10 * MW.tpp) / (90 * MW.dgeba), 12);
  });
  it("Solid 是質量百分比、沒有總重，Liquid 用 g：兩區沒有共同基準，Liquid 不計入（引擎寫「未依催化劑用量修正」）", () => {
    const f = { ...recipe("liquid"), solid: { unit: "wt", components: [{ ...solidComps[0], amount: 60 }, { ...solidComps[1], amount: 40 }] } } as unknown as Formulation;
    const rel = compositionMassRel(f, MW);
    expect(rel).toEqual({ dgeba: 60, novolac: 40 });
  });
  it("Solid 用 wt% 並由目標固含量算 Liquid（每 100 份固體）：兩區同一基準，Liquid 的催化劑也計入", () => {
    const f = {
      schemaVersion: 1,
      name: "x",
      solid: { unit: "wt", components: [{ ...solidComps[0], amount: 60 }, { ...solidComps[1], amount: 40 }] },
      liquid: { unit: "g", components: [{ id: "tpp", name: "三苯基膦", canonicalSmiles: "P", category: "Other Liquid", amount: 1 }] },
      liquidFromTarget: true,
      targetSolidContentPct: 50,
    } as unknown as Formulation;
    const rel = compositionMassRel(f, MW);
    expect(rel).toEqual({ dgeba: 60, novolac: 40, tpp: 100 }); // 固含 50 %：每 100 份固體配 100 份 Liquid
  });
  it("沒有配方、算不出時回空物件", () => {
    expect(compositionMassRel(null, {})).toEqual({});
  });
});

describe("HSP 參數分開顯示（第 11–13 點；任務 P8-52 加總和 δ）", () => {
  const q = (value: number | null, pm?: number) => ({ value, unit: "MPa^0.5", source: "書 Table 7.8", status: "文獻值", ...(pm ? { uncertainty: { value: pm, basis: "b" } } : {}) });
  const polymer = {
    status: "ok",
    method: "table7.8",
    quantities: { deltaD: q(18.6, 1.2), deltaP: q(10.5, 1.9), deltaH: q(7.5, 2.1), delta: q(22.5) },
    reasons: {},
  } as never;
  it("δD、δP、δH、總和 δ 各一格：名稱、單位 MPa^½、各自附 ±；出處留在說明", () => {
    const items = polymerHspItems("hsp-p", "樹脂", { polymer }, false);
    expect(items.map((i) => i.label)).toEqual(["分散 δD— 樹脂", "極性 δP— 樹脂", "氫鍵 δH— 樹脂", "總和 δ— 樹脂"]);
    expect(items.map((i) => i.key)).toEqual(["hsp-p", "hsp-p-p", "hsp-p-h", "hsp-p-t"]);
    expect(items.map((i) => i.value)).toEqual([18.6, 10.5, 7.5, 22.5]);
    expect(items.every((i) => i.unit === "MPa^½")).toBe(true);
    expect(items.map((i) => i.pm)).toEqual(["1.2", "1.9", "2.1", undefined]);
    expect(items.map((i) => cellText(i).text)).toEqual(["18.6 ± 1.2 MPa^½", "10.5 ± 1.9 MPa^½", "7.5 ± 2.1 MPa^½", "22.5 MPa^½"]);
    const lines = explainItem(items[0]).lines.join("\n");
    expect(lines).toContain("總和 δ：22.5");
    expect(lines).toContain("來源：書 Table 7.8");
  });
  it("meta 與優化頁讀的數值不變（key hsp-<id> 的那格有 deltaD、deltaP、deltaH、hasPm）", () => {
    const items = polymerHspItems("hsp-p", "樹脂", { polymer }, true);
    expect(items[0].meta).toEqual({ hasPm: true, hasCarboxylicAcid: true, deltaD: 18.6, deltaP: 10.5, deltaH: 7.5 });
    const noPm = polymerHspItems("hsp-p", "樹脂", { polymer: { ...(polymer as object), quantities: { deltaD: q(18.6), deltaP: q(10.5), deltaH: q(7.5), delta: q(22.5) } } as never }, false);
    expect(noPm[0].meta?.hasPm).toBe(false);
    expect(noPm.map((i) => i.pm)).toEqual([undefined, undefined, undefined, undefined]);
  });
  it("缺值：該格缺值並附原因", () => {
    const items = polymerHspItems("hsp-p", "樹脂", { polymer: { ...(polymer as object), quantities: { deltaD: q(18.6), deltaP: q(null), deltaH: q(7.5), delta: q(null) }, reasons: { deltaP: "缺基團" } } as never }, false);
    expect(items[1].value).toBeNull();
    expect(items[1].reason).toBe("缺基團");
    expect(items[0].meta).not.toHaveProperty("deltaD"); // 三個分量不齊就不給數值
  });
  it("溶解性下方的小字：樹脂 δD／δP／δH a／b／c；溶劑 a／b／c", () => {
    expect(hspSubText({ deltaD: 18.6, deltaP: 10.5, deltaH: 7.5 }, { deltaD: 15.8, deltaP: 5.3, deltaH: 7.2 })).toBe("樹脂 δD／δP／δH 18.6／10.5／7.5；溶劑 15.8／5.3／7.2");
    expect(hspSubText({ deltaD: 18.6, deltaP: null, deltaH: 7.5 }, null)).toBe("樹脂 δD／δP／δH 18.6／—／7.5；溶劑 —");
  });
});

describe("方法目錄", () => {
  it("分解溫度的方法寫出換算、依據與限制；固化比較寫出 X 取自設定", () => {
    for (const id of ["td.book_yd", "td.descriptor"]) {
      const m = methodOf(id)!;
      expect(m.formula).toContain("ln(10/3)");
      expect(m.formula).toContain("423");
      expect(m.limit).toContain("Td95");
      expect(m.scope).toContain("Td50 平均差 40 °C、Td95 平均差 40 °C");
      expect(m.scope).toContain("18 °C");
      expect(m.scope).toContain("酚醛、聚醯亞胺");
      expect(m.scope).toContain("殘留溶劑");
      expect(m.scope).toContain("空氣中");
      expect(m.source).toContain("DOT/FAA/AR-05/14");
    }
    expect(methodOf("cure.td_compare")!.formula).toContain("分解溫度定義");
  });
});
