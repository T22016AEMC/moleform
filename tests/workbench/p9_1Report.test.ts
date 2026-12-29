// 任務 P9-1：匯出報告的資料與 CSV。只檢查程式有沒有照規則整理（D17）；數值是測試輸入，不是材料數據。
// 用公開代表配方①②③與 DGEBA 100＋DDS 36.5 的假資料（D75）。本檔字串一律用雙引號。
import { describe, expect, it } from "vitest";
import { computeFormulation } from "../../src/core/formulation/compute";
import type { Component, Formulation } from "../../src/core/formulation/types";
import { methodOf } from "../../src/core/methods/catalog";
import { defaultAnalysisSettings } from "../../src/ui/results/analysis";
import { cellText } from "../../src/ui/results/explain";
import { componentCols, formulaModel, mainCell, withCuredDensity, type DetailEntry, type FormulaEntry } from "../../src/ui/results/layout";
import type { ResultItem } from "../../src/ui/results/ResultList";
import { CSV_HEADER, buildReport, chunkDetailTable, csvField, guardFormula, reportFileBase, reportToCsv, sanitizeNamePart, type ReportInput } from "../../src/ui/results/report";
import { demoFormulation } from "../../src/ui/help/demo";

const DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1";
const comp = (id: string, name: string, smiles: string, category: string, amount: number, extra: Partial<Component> = {}): Component => ({ id, name, canonicalSmiles: smiles, category, amount, ...extra }) as Component;
const formulation = (name: string, solid: Component[], liquid: Component[]): Formulation => ({ schemaVersion: 1, name, solid: { unit: "g", components: solid }, liquid: { unit: "g", components: liquid } }) as Formulation;

const recipes: Formulation[] = [
  demoFormulation(),
  formulation("配方②聚醯胺酸 NMP", [comp("paa", "PMDA–ODA 聚醯胺酸（Mw 60000）", "[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1", "Resin", 20, { polymer: { mwInput: 60000 } })], [comp("nmp", "NMP", "CN1CCCC1=O", "Solvent", 80)]),
  formulation(
    "配方③苊烯 MMA 共聚物",
    [comp("acm", "苊烯–MMA 共聚物", "[*:1]C1C([*:2])c2cccc3cccc1c23", "Resin", 25, { polymer: { mwInput: 30000, units: [{ smiles: "[*:1]C1C([*:2])c2cccc3cccc1c23", fraction: 30 }, { smiles: "[*:1]CC([*:2])(C)C(=O)OC", fraction: 70 }], fractionBasis: "mol" } })],
    [comp("chx", "環己酮", "O=C1CCCCC1", "Solvent", 75)],
  ),
  formulation("DGEBA 100＋DDS 36.5", [comp("dgeba", "DGEBA", DGEBA, "Resin", 100), comp("dds", "4,4′-DDS", "Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1", "Crosslinker", 36.5)], []),
];

const it_ = (key: string, label: string, value: number | string | null, extra: Partial<ResultItem> = {}): ResultItem => ({ key, label, value, status: "估算值", ...extra });

/** 假的「結果頁已發布的列」 */
function fakeFormula(): FormulaEntry[] {
  return [
    { place: "tg0", item: it_("mix-tg", "固化前 Tg", 300, { unit: "K", pm: "6", methodId: "tg.fox_mix" }) },
    { place: "cure-tg", item: it_("cure-tg", "完全固化 Tg", "173.4～187.4", { unit: "°C", pm: "15", methodId: "cure.tg_full", brief: ["第一行"] }) },
    { place: "verdict", item: it_("verdict", "反應判定", "會反應", { status: "直接計算" }) },
    { place: "solution-viscosity", item: it_("sv", "溶液黏度（25 °C）", 190, { unit: "mPa·s", approx: "76 – 470", headline: true, subText: "固含量 40 %" }) },
    { place: "mix-density", item: it_("mix-density", "混合密度", 1.15, { unit: "g/cm³", pm: "0.05" }) },
    { place: "shrinkage", item: it_("shrinkage", "固化收縮（完全反應）", 5, { unit: "%" }) },
    { place: "xlink", item: it_("xlink", "交聯密度", null, { status: "missing", reason: "缺資料" }) },
    { place: "mc", item: it_("mc", "網目分子量（Mc）", null, { status: "missing", reason: "缺資料" }) },
    { place: "td-cured", item: it_("td-cured", "分解溫度 Td95— 固化後", 300, { unit: "°C", pm: "50" }) },
    { place: "rxn-pair", item: it_("rxn-pair", "反應配對", "環氧基＋胺基", { status: "直接計算" }) },
  ];
}

function fakeDetail(f: Formulation): DetailEntry[] {
  const cols = componentCols(f);
  const out: DetailEntry[] = [];
  const all = [...f.solid.components, ...f.liquid.components];
  all.forEach((c, i) => {
    const push = (e: DetailEntry | null) => e && out.push(e);
    push(mainCell("thermal", cols, c.id, "Tg", 0, it_(`tg-${c.id}`, `Tg— ${c.name}`, 350 + i, { unit: "K", pm: "10" })));
    push(mainCell("thermal", cols, c.id, "分解溫度 Td95", 1, it_(`td-${c.id}`, `Td— ${c.name}`, 600 + i, { unit: "K", pm: "40" })));
    push(mainCell("other", cols, c.id, "wt%（同一區內）", 2, it_(`wt-${c.id}`, `wt— ${c.name}`, 60 - i, { unit: "%", status: "直接計算" })));
    push(mainCell("other", cols, c.id, "只有缺值的列", 3, it_(`miss-${c.id}`, `x— ${c.name}`, null, { status: "missing", reason: "缺" })));
  });
  return out;
}

function inputFor(f: Formulation, over: Partial<ReportInput> = {}): ReportInput {
  const mw: Record<string, number> = { dgeba: 340.4, dds: 248.3, mek: 72.1, nmp: 99.1, chx: 98.1 };
  return {
    formulation: f,
    outcome: computeFormulation(f, mw),
    settings: { ...defaultAnalysisSettings(), cureTempText: "150", cureTimeSecText: "3600" },
    at: "2026-12-29T07:30:00.000Z",
    version: "1.0.0",
    formula: fakeFormula(),
    detail: fakeDetail(f),
    ...over,
  };
}

describe("報告資料：每一格文字等於畫面（cellText）", () => {
  for (const f of recipes) {
    it(`${f.name}`, () => {
      const input = inputFor(f);
      const r = buildReport(input);
      const model = formulaModel(withCuredDensity(input.formula));
      const expected = model.sections.filter((s) => s.rows.length > 0);
      expect(r.properties.map((s) => s.title)).toEqual(expected.map((s) => s.title));
      expect(r.properties.map((s) => s.rows.map((x) => [x.label, x.text]))).toEqual(expected.map((s) => s.rows.map((x) => [x.label, cellText(x.item).text])));
      // 方法名稱與 subText
      const flat = r.properties.flatMap((s) => s.rows);
      expect(flat.find((x) => x.label === "固化前 Tg")?.method).toBe(methodOf("tg.fox_mix")?.name);
      expect(flat.find((x) => x.label === "溶液黏度（25 °C）")?.subText).toBe("固含量 40 %");
      // 成分明細：每一格 = cellText
      const comps = [...f.solid.components, ...f.liquid.components];
      const group = r.details.find((g) => g.id === "thermal");
      expect(group?.tables).toHaveLength(1);
      const tgRow = group?.tables[0].rows.find((x) => x.label === "Tg");
      expect(tgRow?.cells.map((c) => c.text)).toEqual(comps.map((c, i) => cellText(it_("a", "a", 350 + i, { unit: "K", pm: "10" })).text));
      // 整列只有缺值的列不列
      expect(r.details.find((g) => g.id === "other")?.tables[0].rows.map((x) => x.label)).toEqual(["wt%（同一區內）"]);
    });
  }

  it("固化後密度：混合密度 ÷（1 − 收縮率/100）；原本的混合密度列不再出現", () => {
    const r = buildReport(inputFor(recipes[3]));
    const rows = r.properties.flatMap((s) => s.rows);
    const d = rows.find((x) => x.label === "固化後密度");
    expect(d?.text.startsWith("1.2")).toBe(true);
    expect(d?.text.endsWith("g/cm³")).toBe(true);
    expect(Number(d?.value)).toBeCloseTo(1.15 / 0.95, 1);
    expect(rows.some((x) => x.label === "混合密度")).toBe(false);
  });

  it("「目前算不出：甲、乙」；沒有就是空字串", () => {
    expect(buildReport(inputFor(recipes[0])).missingLine).toBe("目前算不出：交聯密度、網目分子量（Mc）");
    const none = buildReport(inputFor(recipes[0], { formula: fakeFormula().filter((e) => e.item.value !== null) }));
    expect(none.missingLine).toBe("");
  });

  it("段落最前面是報告資訊、分析條件（硬化溫度沒填寫「未設定」）", () => {
    const r = buildReport(inputFor(recipes[0], { settings: { ...defaultAnalysisSettings(), cureTempText: "", cureTimeSecText: "180" } }));
    expect(r.title).toBe("MoleForm 配方報告");
    expect(r.version).toBe("1.0.0");
    expect(r.conditions.map((c) => c.label)).toEqual(["硬化溫度", "硬化時間", "反應完成度", "使用環境濕度", "分解溫度定義"]);
    expect(r.conditions[0].value).toBe("未設定");
    expect(r.conditions[1].value).toBe("180 秒");
    expect(r.analyzedAt).toMatch(/^\d{4}年\d{1,2}月\d{1,2}日 \d{2}:\d{2}$/);
  });

  it("配方組成：用量與單位、wt%、使用者填的分子量（Mw 或 Mn）、共聚物各單元與比例", () => {
    const r = buildReport(inputFor(recipes[0]));
    expect(r.composition.map((a) => a.title)).toEqual(["固體區", "溶劑區"]);
    const [dgeba, novolac] = r.composition[0].components;
    expect(dgeba.amountText).toBe("60 g");
    expect(dgeba.smiles).toBe(DGEBA);
    expect(dgeba.mwText).toBe("");
    expect(novolac.mwText).toBe("Mn 700 g/mol");
    expect(r.composition[1].components[0].amountText).toBe("50 g");
    const poly = buildReport(inputFor(recipes[1])).composition[0].components[0];
    expect(poly.mwText).toBe("Mw 60000 g/mol");
    const co = buildReport(inputFor(recipes[2])).composition[0].components[0];
    expect(co.units?.map((u) => u.ratioText)).toEqual(["30 mol%", "70 mol%"]);
    expect(co.units).toHaveLength(2);
  });
});

describe("成分超過 5 個時每 5 個一張表", () => {
  const six = formulation("六成分", ["a", "b", "c", "d", "e", "f"].map((id, i) => comp(id, `成分${id}`, i === 0 ? DGEBA : "CCO", "Resin", 10)), []);
  it("6 個成分 → 兩張表（5＋1），每張都有表頭與全部的列", () => {
    const r = buildReport(inputFor(six));
    const table = r.details.find((g) => g.id === "thermal")?.tables[0];
    expect(table?.cols).toHaveLength(6);
    const parts = chunkDetailTable(table!);
    expect(parts).toHaveLength(2);
    expect(parts.map((p) => p.cols.length)).toEqual([5, 1]);
    expect(parts[0].rows.map((x) => x.label)).toEqual(parts[1].rows.map((x) => x.label));
    expect(parts[1].rows[0].cells).toHaveLength(1);
    expect(parts[1].cols[0].label).toBe("成分f");
  });
  it("5 個以內仍是一張表", () => {
    const r = buildReport(inputFor(recipes[3]));
    expect(chunkDetailTable(r.details[0].tables[0])).toHaveLength(1);
  });
});

describe("檔名清理", () => {
  it("A/B:C*?. → A_B_C__", () => {
    expect(sanitizeNamePart("A/B:C*?.")).toBe("A_B_C__");
  });
  it("空白或沒有名稱 → 未命名配方", () => {
    expect(sanitizeNamePart("")).toBe("未命名配方");
    expect(sanitizeNamePart("   ")).toBe("未命名配方");
    expect(sanitizeNamePart("...")).toBe("未命名配方");
  });
  it("控制字元換成底線、結尾的點與空白去掉、超長截斷為 60 字", () => {
    expect(sanitizeNamePart("a\tb\nc")).toBe("a_b_c");
    expect(sanitizeNamePart("名稱 . ")).toBe("名稱");
    expect([...sanitizeNamePart("字".repeat(100))]).toHaveLength(60);
  });
  it("MoleForm_配方名稱_YYYYMMDD-HHmm", () => {
    expect(reportFileBase("配方①", new Date(2026, 11, 29, 9, 5))).toBe("MoleForm_配方①_20261229-0905");
    expect(reportFileBase("", new Date(2026, 0, 2, 23, 59))).toBe("MoleForm_未命名配方_20260102-2359");
  });
});

/** 很小的 CSV 解析（雙引號、逗號、換行） */
function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cur = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') {
        cur += '"';
        i++;
      } else if (ch === '"') quoted = false;
      else cur += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") {
      row.push(cur);
      cur = "";
    } else if (ch === "\r" && text[i + 1] === "\n") {
      row.push(cur);
      rows.push(row);
      row = [];
      cur = "";
      i++;
    } else cur += ch;
  }
  return rows;
}

describe("CSV", () => {
  const report = buildReport(inputFor(recipes[0]));
  const csv = reportToCsv(report);
  it("開頭有 BOM、換行都是 CRLF（沒有單獨的 LF）、結尾換行", () => {
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    expect(csv.replace(/\r\n/g, "").includes("\n")).toBe(false);
    expect(csv.endsWith("\r\n")).toBe(true);
  });
  it("欄位與表頭：區段,物性,成分,顯示,數值,誤差,單位,狀態,方法；每一列 9 欄", () => {
    expect(CSV_HEADER.join(",")).toBe("區段,物性,成分,顯示,數值,誤差,單位,狀態,方法");
    const rows = parseCsv(csv.slice(1));
    expect(rows[0]).toEqual([...CSV_HEADER]);
    expect(rows.every((r) => r.length === 9)).toBe(true);
    expect(rows.length).toBeGreaterThan(30);
  });
  it("中文與 SMILES 原樣；前面是報告資訊、分析條件、配方組成（含 SMILES）", () => {
    const rows = parseCsv(csv.slice(1));
    expect(rows[1].slice(0, 4)).toEqual(["報告資訊", "標題", "", "MoleForm 配方報告"]);
    expect(rows.some((r) => r[0] === "分析條件" && r[1] === "硬化溫度" && r[3] === "150 °C")).toBe(true);
    expect(rows.some((r) => r[0] === "配方組成／固體區" && r[1] === "SMILES" && r[2] === "DGEBA" && r[3] === DGEBA)).toBe(true);
    expect(rows.some((r) => r[0] === "配方組成／固體區" && r[1] === "分子量（使用者填寫）" && r[3] === "Mn 700 g/mol")).toBe(true);
    const firstProp = rows.findIndex((r) => r[0].startsWith("配方物性"));
    const firstDetail = rows.findIndex((r) => r[0].startsWith("成分明細"));
    expect(firstProp).toBeGreaterThan(rows.findIndex((r) => r[0] === "配方組成／固體區"));
    expect(firstDetail).toBeGreaterThan(firstProp);
  });
  it("數值、誤差、單位取 formatValue 轉換後的值（K → °C）；顯示是畫面文字", () => {
    const rows = parseCsv(csv.slice(1));
    const tg0 = rows.find((r) => r[1] === "固化前 Tg")!;
    expect(tg0[3]).toBe(cellText(it_("a", "a", 300, { unit: "K", pm: "6" })).text);
    expect(tg0[4]).toBe("26.9");
    expect(tg0[5]).toBe("6.0");
    expect(tg0[6]).toBe("°C");
    expect(tg0[7]).toBe("估算值");
    expect(tg0[8]).toBe(methodOf("tg.fox_mix")?.name);
  });
  it("範圍、文字、倍數誤差：「數值」「誤差」留空", () => {
    const rows = parseCsv(csv.slice(1));
    const range = rows.find((r) => r[1] === "完全固化 Tg")!;
    expect(range[3]).toContain("–");
    expect([range[4], range[5]]).toEqual(["", ""]);
    expect(range[6]).toBe("°C");
    const text = rows.find((r) => r[1] === "反應判定")!;
    expect([text[3], text[4], text[5], text[6]]).toEqual(["會反應", "", "", ""]);
    const visc = rows.find((r) => r[1] === "溶液黏度（25 °C）")!;
    expect(visc[3]).toContain("約 76 – 470");
    expect([visc[4], visc[5]]).toEqual(["", ""]);
  });
  it("跳脫：逗號、引號、換行", () => {
    expect(csvField("a,b")).toBe('"a,b"');
    expect(csvField('say "hi"')).toBe('"say ""hi"""');
    expect(csvField("a\nb")).toBe('"a\nb"');
    expect(csvField("plain")).toBe("plain");
    const tricky = reportToCsv({ ...report, formulationName: 'A,"B"\nC' });
    const rows = parseCsv(tricky.slice(1));
    expect(rows.find((r) => r[1] === "配方名稱")?.[3]).toBe('A,"B"\nC');
  });
  it("公式字元：配方名稱、成分名稱、SMILES 以 = + - @ Tab 開頭時前面加單引號；計算結果不加", () => {
    for (const ch of ["=", "+", "-", "@", "\t"]) expect(guardFormula(`${ch}x`)).toBe(`'${ch}x`);
    expect(guardFormula("正常")).toBe("正常");
    const f = formulation("=1+1", [comp("a", "+SUM", "-C", "Resin", 1)], []);
    const r = buildReport(inputFor(f, { detail: fakeDetail(f).concat([mainCell("thermal", componentCols(f), "a", "負值", 9, it_("neg", "負值", -20, { unit: "°C" }))!]) }));
    const rows = parseCsv(reportToCsv(r).slice(1));
    expect(rows.find((x) => x[1] === "配方名稱")?.[3]).toBe("'=1+1");
    expect(rows.find((x) => x[1] === "SMILES")?.[2]).toBe("'+SUM");
    expect(rows.find((x) => x[1] === "SMILES")?.[3]).toBe("'-C");
    const neg = rows.find((x) => x[1] === "負值")!;
    expect(neg[3]).toBe("-20 °C");
    expect(neg[4]).toBe("-20");
    expect(neg[2]).toBe("'+SUM");
  });
  it("四個公開配方都能轉成 CSV，列數與欄數正確", () => {
    for (const f of recipes) {
      const rows = parseCsv(reportToCsv(buildReport(inputFor(f))).slice(1));
      expect(rows.every((r) => r.length === 9)).toBe(true);
      expect(rows.length).toBeGreaterThan(20);
    }
  });
});
