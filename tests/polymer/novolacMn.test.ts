// @ts-nocheck 專案沒有安裝 @types/node；本檔要讀資料表，所以用 node:fs 等，型別檢查略過（同 tests/crosslink/p8-21.test.ts）。
// 注意：本檔含 SMILES，一律使用雙引號。
// 任務 P8-42 A：酚醛與酚醛環氧沒填 PDI 時由 Mw 估 Mn。只檢查程式有沒有照任務卡的公式與條件運作（D17）；只用公開代表結構（D75）。
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeAll, describe, expect, it } from "vitest";
import type { Formulation } from "../../src/core/formulation/types";
import { resolvePolymer } from "../../src/core/polymer/convert";
import { analyzePolymerUnits } from "../../src/core/polymer/copolymer";
import {
  NOVOLAC_MN_A,
  NOVOLAC_MN_B,
  NOVOLAC_MW_MAX,
  NOVOLAC_MW_MIN,
  NOVOLAC_SMARTS,
  estimateMnFromMw,
  estimatePdiFromMw,
  isNovolacLikeUnit,
  withEstimatedPdi,
  withoutEstimatedPdi,
} from "../../src/core/polymer/novolacMn";
import type { PolymerSpec, RepeatUnitAnalysis } from "../../src/core/polymer/types";
import { getRDKit } from "../../src/core/rdkit/loader";
import type { RDKitModule } from "../../src/core/rdkit/types";
import { emptyPolymerEdit, type PolymerEdit } from "../../src/ui/polymer/model";
import { estimatedPdi, estimatedPdiText } from "../../src/ui/polymer/PolymerFields";
import { analysisKey } from "../../src/ui/polymer/model";
import { fromFormulation } from "../../src/ui/formulation/model";
import { outcomeFor } from "../../src/ui/optimize/pointSnapshot";
import { polymerMn } from "../../src/ui/optimize/scanPoints";

let RDKit: RDKitModule;
beforeAll(async () => {
  RDKit = await getRDKit();
});

const PHENOL_NOVOLAC = "[*:1]Cc1cc([*:2])ccc1O";
const OTHER_WRITING = "[*:1]c1ccc(O)c(C[*:2])c1";
const ORTHO_CRESOL = "[*:1]Cc1cc([*:2])cc(C)c1O";
const ECN_UNIT = "[*:1]Cc1cc([*:2])cc(C)c1OCC1CO1";
const POLYSTYRENE = "[*:1]CC([*:2])c1ccccc1";

// ---------- 資料表與係數 ----------

function fitRows(): { mw: number; mn: number; use: string }[] {
  const text = readFileSync(resolve(process.cwd(), "src/data/novolac_mn_mw.csv"), "utf-8").replace(/\r/g, "");
  const [head, ...lines] = text.trim().split("\n");
  const cols = head.split(",");
  const at = (name: string) => cols.indexOf(name);
  return lines.map((l) => {
    const f = l.split(",");
    return { mw: Number(f[at("Mw")]), mn: Number(f[at("Mn")]), use: f[at("use")] };
  });
}

describe("Mn ＝ 10.46 × Mw^0.581 的係數來自資料表", () => {
  it("由 use=fit 的 11 列重新擬合：10.46（±0.05）與 0.581（±0.002）", () => {
    const rows = fitRows().filter((r) => r.use === "fit");
    expect(rows).toHaveLength(11);
    const x = rows.map((r) => Math.log(r.mw));
    const y = rows.map((r) => Math.log(r.mn));
    const n = rows.length;
    const mx = x.reduce((a, b) => a + b, 0) / n;
    const my = y.reduce((a, b) => a + b, 0) / n;
    const b = x.reduce((s, xi, i) => s + (xi - mx) * (y[i] - my), 0) / x.reduce((s, xi) => s + (xi - mx) ** 2, 0);
    const a = Math.exp(my - b * mx);
    expect(Math.abs(a - 10.46)).toBeLessThanOrEqual(0.05);
    expect(Math.abs(b - 0.581)).toBeLessThanOrEqual(0.002);
    expect(NOVOLAC_MN_A).toBe(10.46);
    expect(NOVOLAC_MN_B).toBe(0.581);
  });

  it("擬合資料的 Mw 範圍是 595–19,738；NM15、NM16 排除、NM12–NM14 是獨立檢驗", () => {
    const fit = fitRows().filter((r) => r.use === "fit");
    expect(Math.min(...fit.map((r) => r.mw))).toBe(NOVOLAC_MW_MIN);
    expect(Math.max(...fit.map((r) => r.mw))).toBe(NOVOLAC_MW_MAX);
    const use = fitRows().map((r) => r.use);
    expect(use.filter((u) => u === "check")).toHaveLength(3);
    expect(use.filter((u) => u === "exclude")).toHaveLength(2);
  });
});

describe("由 Mw 估 Mn", () => {
  it("甲：苯酚酚醛 Mw 5000 → Mn 約 1475、PDI 約 3.39", () => {
    expect(estimateMnFromMw(5000)).toBeCloseTo(1475, -0.5);
    expect(Math.abs(estimateMnFromMw(5000) - 1475)).toBeLessThan(1);
    expect(estimatePdiFromMw(5000).pdi).toBeCloseTo(3.39, 2);
  });

  it("丁：苯酚酚醛環氧 Mw 1123 → Mn 619 ± 5（實測 618）", () => {
    expect(Math.abs(estimateMnFromMw(1123) - 619)).toBeLessThanOrEqual(5);
  });

  it("Mn 不得大於 Mw（Mw 很小時 PDI ＝ 1）", () => {
    expect(estimateMnFromMw(20)).toBe(20);
    expect(estimatePdiFromMw(20).pdi).toBe(1);
  });

  it("Mw 在 595–19,738 之外標外推", () => {
    expect(estimatePdiFromMw(595).extrapolated).toBe(false);
    expect(estimatePdiFromMw(19738).extrapolated).toBe(false);
    expect(estimatePdiFromMw(594).extrapolated).toBe(true);
    expect(estimatePdiFromMw(19739).extrapolated).toBe(true);
  });
});

// ---------- 結構條件 ----------

describe("適用條件只依結構判斷", () => {
  it("圖樣 12 個，與引擎（uncured_tg.py）的第一個圖樣逐字相同", () => {
    expect(NOVOLAC_SMARTS).toHaveLength(12);
    expect(NOVOLAC_SMARTS[0]).toBe("[#0]-[CX4]-c1:c(-[#0]):c(-[OX2]):c:c:c:1");
  });

  it.each([
    ["苯酚酚醛", PHENOL_NOVOLAC],
    ["連接點另一種寫法", OTHER_WRITING],
    ["鄰甲酚酚醛", ORTHO_CRESOL],
    ["酚醛環氧（O 取代是 OR）", ECN_UNIT],
  ])("符合：%s", (_name, smiles) => {
    expect(isNovolacLikeUnit(RDKit, smiles)).toBe(true);
  });

  it.each([
    ["聚苯乙烯", POLYSTYRENE],
    ["環上沒有 O", "[*:1]Cc1ccc([*:2])cc1"],
    ["連接點都在 sp3", "[*:1]CC([*:2])c1ccc(O)cc1"],
    ["苯氧樹脂", "[*:1]Oc1ccc(cc1)C(C)(C)c1ccc(cc1)OCC(O)C[*:2]"],
    ["兩個連接點在不同的環", "[*:1]Cc1cc(ccc1O)C(C)(C)c1ccc(O)c([*:2])c1"],
  ])("不符合：%s", (_name, smiles) => {
    expect(isNovolacLikeUnit(RDKit, smiles)).toBe(false);
  });

  it("共聚物每一個單元都要符合", () => {
    const spec = (u: string): PolymerSpec => ({ mwInput: 5000, units: [{ smiles: PHENOL_NOVOLAC, fraction: 50 }, { smiles: u, fraction: 50 }], fractionBasis: "mol" });
    const yes = analyzePolymerUnits(RDKit, PHENOL_NOVOLAC, spec(ORTHO_CRESOL));
    const no = analyzePolymerUnits(RDKit, PHENOL_NOVOLAC, spec(POLYSTYRENE));
    expect(yes.ok && yes.novolacLike).toBe(true);
    expect(no.ok && no.novolacLike).toBe(false);
    const homo = analyzePolymerUnits(RDKit, PHENOL_NOVOLAC, { mwInput: 5000 });
    expect(homo.ok && homo.novolacLike).toBe(true);
  });
});

// ---------- 補 PDI ----------

const analysisOf = (smiles: string, spec: PolymerSpec): RepeatUnitAnalysis => analyzePolymerUnits(RDKit, smiles, spec);

describe("只在輸入 Mw 而且 PDI 空白時補", () => {
  it("補成估計值並標 pdiEstimated；超出範圍多標 pdiExtrapolated", () => {
    const spec: PolymerSpec = { mwInput: 5000 };
    const out = withEstimatedPdi(spec, analysisOf(PHENOL_NOVOLAC, spec));
    expect(out?.pdiEstimated).toBe(true);
    expect(out?.pdiInput).toBeCloseTo(3.39, 2);
    expect(out?.pdiExtrapolated).toBeUndefined();
    const far: PolymerSpec = { mwInput: 50000 };
    expect(withEstimatedPdi(far, analysisOf(PHENOL_NOVOLAC, far))?.pdiExtrapolated).toBe(true);
    expect(spec).toEqual({ mwInput: 5000 }); // 不改輸入
  });

  it("使用者填了 PDI、Mn 或 DP，一律照使用者的", () => {
    for (const spec of [{ mwInput: 5000, pdiInput: 2 }, { mnInput: 1500 }, { dpInput: 14 }] as PolymerSpec[]) {
      expect(withEstimatedPdi(spec, analysisOf(PHENOL_NOVOLAC, spec))).toBe(spec);
    }
  });

  it("結構不符合時不補（預設 PDI 2 照舊）", () => {
    const spec: PolymerSpec = { mwInput: 50000 };
    expect(withEstimatedPdi(spec, analysisOf(POLYSTYRENE, spec))).toBe(spec);
    expect(withEstimatedPdi(undefined, null)).toBeUndefined();
    expect(withEstimatedPdi(spec, null)).toBe(spec);
  });

  it("舊的估計值先去掉再依現在的結構重判", () => {
    const stale: PolymerSpec = { mwInput: 5000, pdiInput: 3.39, pdiEstimated: true };
    const out = withEstimatedPdi(stale, analysisOf(POLYSTYRENE, stale));
    expect(out).toEqual({ mwInput: 5000 });
    expect(withoutEstimatedPdi({ mwInput: 5000, pdiInput: 2 })).toEqual({ mwInput: 5000, pdiInput: 2 }); // 使用者填的 PDI 不動
  });

  it("甲、乙：Mn 約 1475；使用者填 PDI 2 則 2500（與舊值相同）", () => {
    const spec: PolymerSpec = { mwInput: 5000 };
    expect(Math.abs((polymerMn(spec, analysisOf(PHENOL_NOVOLAC, spec)).mn as number) - 1475)).toBeLessThan(1);
    const filled: PolymerSpec = { mwInput: 5000, pdiInput: 2 };
    expect(polymerMn(filled, analysisOf(PHENOL_NOVOLAC, filled)).mn).toBe(2500);
  });

  it("resolvePolymer 本身不變：沒填 PDI 仍用預設 2（黃金檔與其他呼叫端不受影響）", () => {
    const r = resolvePolymer({ mwInput: 5000 }, 106.12);
    expect(r.ok && r.mn).toBe(2500);
    expect(r.ok && r.pdiIsDefault).toBe(true);
  });
});

// ---------- 單一位置：Tg、mol%、交聯用同一個 Mn ----------

describe("outcomeFor：計算用的配方帶補好的 PDI，Mn 與 mol% 用同一個值", () => {
  const formulation = (polymer: PolymerSpec): Formulation => ({
    schemaVersion: 1,
    name: "t",
    solid: { unit: "g", components: [{ id: "n", name: "酚醛", canonicalSmiles: PHENOL_NOVOLAC, category: "Resin", amount: 10, polymer }, { id: "s", name: "小分子", canonicalSmiles: "CCO", category: "Small Molecule", amount: 1 }] },
    liquid: { unit: "g", components: [] },
  });
  const units = (f: Formulation) => ({ [analysisKey(PHENOL_NOVOLAC, f.solid.components[0].polymer)]: analysisOf(PHENOL_NOVOLAC, f.solid.components[0].polymer as PolymerSpec) });

  it("沒填 PDI：配方內的 polymer 帶估計值，mnById 與 resolvePolymer 的 Mn 相同", () => {
    const f = formulation({ mwInput: 5000 });
    const r = outcomeFor(f, { CCO: 46.07 }, units(f));
    const eff = r.formulation.solid.components[0].polymer as PolymerSpec;
    expect(eff.pdiEstimated).toBe(true);
    const mn = resolvePolymer(eff, 106.12);
    expect(mn.ok && mn.mn).toBeCloseTo(r.mnById["n"] as number, 6);
    expect(Math.abs((r.mnById["n"] as number) - 1475)).toBeLessThan(1);
    expect(f.solid.components[0].polymer).toEqual({ mwInput: 5000 }); // 使用者的配方不變
    expect(r.outcome.errors).toEqual([]);
  });

  it("使用者填 PDI 2：配方不變、Mn 2500", () => {
    const f = formulation({ mwInput: 5000, pdiInput: 2 });
    const r = outcomeFor(f, { CCO: 46.07 }, units(f));
    expect(r.formulation.solid.components[0].polymer).toEqual({ mwInput: 5000, pdiInput: 2 });
    expect(r.mnById["n"]).toBe(2500);
  });

  it("沒有補的成分與整份配方的其他部分沿用原物件", () => {
    const f = formulation({ mwInput: 5000, pdiInput: 2 });
    const r = outcomeFor(f, { CCO: 46.07 }, units(f));
    expect(r.formulation.solid.components[1]).toBe(f.solid.components[1]);
  });

  it("mol%：用補後的 Mn（Mn 變小，聚合物的莫耳分率變大）", () => {
    const f = formulation({ mwInput: 5000 });
    const g = formulation({ mwInput: 5000, pdiInput: 2 });
    const est = outcomeFor(f, { CCO: 46.07 }, units(f));
    const fixed = outcomeFor(g, { CCO: 46.07 }, units(g));
    const mol = (r: typeof est) => r.outcome.results.solid?.components.find((c) => c.id === "n")?.molPct.value as number;
    expect(mol(est)).toBeGreaterThan(mol(fixed));
  });

  it("計算用的配方寫回編輯狀態時不帶程式補的 PDI", () => {
    const f = formulation({ mwInput: 5000 });
    const r = outcomeFor(f, { CCO: 46.07 }, units(f));
    expect(r.formulation.solid.components[0].polymer?.pdiInput).toBeGreaterThan(3);
    const edit = fromFormulation(r.formulation).solidRows[0].polymerEdit as PolymerEdit;
    expect(edit.pdiText).toBe("");
  });
});

// ---------- 畫面提示 ----------

describe("PDI 欄的提示", () => {
  const edit = (text: string, pdiText = ""): PolymerEdit => ({ ...emptyPolymerEdit(), basis: "mw", text, pdiText });
  const analysis = () => analysisOf(PHENOL_NOVOLAC, { mwInput: 5000 }); // RDKit 在 beforeAll 才載入，不能在收集階段呼叫

  it("未填時依 Mw 估算約 3.4（數字隨 Mw 變動）", () => {
    const e = estimatedPdi(edit("5000"), analysis(), PHENOL_NOVOLAC);
    expect(e && estimatedPdiText(e)).toBe("選填；未填時依 Mw 估算約 3.4");
    const e2 = estimatedPdi(edit("1000"), analysis(), PHENOL_NOVOLAC);
    expect(e2 && estimatedPdiText(e2)).toBe(`選填；未填時依 Mw 估算約 ${estimatePdiFromMw(1000).pdi.toFixed(1)}`);
  });

  it("Mw 在範圍外多寫外推；使用者填了 PDI 就不顯示估算", () => {
    const far = estimatedPdi(edit("50000"), analysis(), PHENOL_NOVOLAC);
    expect(far && estimatedPdiText(far)).toContain("外推");
    expect(estimatedPdi(edit("5000", "2"), analysis(), PHENOL_NOVOLAC)).toBeNull();
    expect(estimatedPdi({ ...edit("5000"), basis: "mn" }, analysis(), PHENOL_NOVOLAC)).toBeNull();
    expect(estimatedPdi(edit("5000"), analysisOf(POLYSTYRENE, { mwInput: 5000 }), POLYSTYRENE)).toBeNull();
  });
});
