// 任務 P8-31 優化頁 A「問題提示」：每條規則各測「觸發」與「不觸發」，並確認依據的鍵指向結果頁那一列。
// 規則只讀結果頁已發布的列（ResultItem 與 meta）；這裡用手造的列當輸入（數字是測試輸入，不是材料數據）。
import { describe, expect, it } from "vitest";
import type { DetailEntry, FormulaEntry } from "../../src/ui/results/layout";
import type { ResultItem } from "../../src/ui/results/ResultList";
import { evaluateRules, NO_ISSUE_TEXT, THRESHOLDS, type RuleInput } from "../../src/ui/optimize/suggestions";

const formula = (place: string, item: ResultItem): FormulaEntry => ({ place, item });
const detail = (item: ResultItem, col: string, colLabel: string): DetailEntry => ({ group: "thermal", table: "main", row: "x", rowOrder: 0, col, colLabel, colOrder: 0, item });
const input = (f: FormulaEntry[] = [], d: DetailEntry[] = [], over: Partial<RuleInput> = {}): RuleInput => ({ formula: f, detail: d, conversionText: "100", cureTempText: "", solidIds: new Set(["p1"]), ...over });
const rules = (i: RuleInput) => evaluateRules(i).map((s) => s.rule);

const sol = (red: number | null, r0Default = false, id = "p1"): FormulaEntry =>
  formula("solubility", { key: `sol-f-${id}`, label: "溶解性", value: red === null ? null : `（RED ${red.toFixed(2)}）`, meta: { red, r0Default, polymerId: id } });
const hsp = (hasPm: boolean, id = "p1"): DetailEntry => detail({ key: `hsp-${id}`, label: "HSP", value: "1", meta: { hasPm } }, id, "聚合物");

describe("A1 反應", () => {
  const pair = (level: string, extra: Record<string, string | boolean | number | null> = {}): FormulaEntry =>
    formula("rxn-pair", { key: "rxn-pair-r1-0", label: "配對", value: "x", meta: { level, text: "環氧＋胺", reactionName: "環氧—胺", catalystRole: "加速", catalystClass: "三級胺", catalystAdded: false, onsetC: 120, cureTempC: 100, ...extra } });
  it("配對判定「可能不反應」時觸發，依據指向那個配對列，建議用催化劑類別與起始溫度", () => {
    const s = evaluateRules(input([pair("warn")]));
    expect(s.map((x) => x.rule)).toEqual(["A1"]);
    expect(s[0].basis.key).toBe("rxn-pair-r1-0");
    expect(s[0].advice).toContain("三級胺");
    expect(s[0].advice).toContain("120");
  });
  it("配對正常時不觸發", () => {
    expect(rules(input([pair("ok")]))).toEqual([]);
  });
});

describe("A2 溶解性 RED ≥ 1", () => {
  it("RED 1.17 觸發 A2；依據是結果頁溶解性那一列", () => {
    const s = evaluateRules(input([sol(1.17)]));
    expect(s.map((x) => x.rule)).toContain("A2");
    expect(s.find((x) => x.rule === "A2")!.basis.key).toBe("sol-f-p1");
  });
  it("RED 0.5 不觸發；RED 缺值也不觸發", () => {
    expect(rules(input([sol(0.5)]))).not.toContain("A2");
    expect(rules(input([sol(null)]))).toEqual([]);
  });
});

describe("A3 溶解性邊界", () => {
  it("RED 在 0.9–1.1 觸發；0.8 與 1.3 不因邊界觸發", () => {
    expect(rules(input([sol(0.95)]))).toContain("A3");
    expect(rules(input([sol(1.1)]))).toContain("A3");
    expect(rules(input([sol(0.8)], [hsp(true)]))).not.toContain("A3");
    expect(rules(input([sol(1.3)], [hsp(true)]))).not.toContain("A3");
  });
  it("HSP 沒有 ± 觸發；有 ± 不觸發", () => {
    expect(rules(input([sol(0.5)], [hsp(false)]))).toContain("A3");
    expect(rules(input([sol(0.5)], [hsp(true)]))).not.toContain("A3");
  });
  it("R0 是預設值觸發", () => {
    expect(rules(input([sol(0.5, true)], [hsp(true)]))).toContain("A3");
  });
  it("說明寫明門檻是經驗門檻", () => {
    expect(evaluateRules(input([sol(0.95)]))[0].note).toContain("經驗門檻");
  });
});

describe("A4 當量比", () => {
  const excess = (ratio: number | null): FormulaEntry => formula("excess", { key: "excess", label: "過量", value: "x", meta: { ratio } });
  it("偏離 1 超過 10 % 觸發（0.85、1.2）；剛好 10 % 以內不觸發（0.95、1.1）", () => {
    expect(rules(input([excess(0.85)]))).toEqual(["A4"]);
    expect(rules(input([excess(1.2)]))).toEqual(["A4"]);
    expect(rules(input([excess(0.95)]))).toEqual([]);
    expect(rules(input([excess(1.1)]))).toEqual([]);
    expect(THRESHOLDS.ratioDeviation).toBe(0.1);
  });
  it("沒有當量比（null）不觸發", () => {
    expect(rules(input([excess(null)]))).toEqual([]);
  });
});

describe("A5 凝膠點", () => {
  const gel = (gelPct: number | null): FormulaEntry => formula("gel", { key: "gel", label: "凝膠點", value: "x", meta: { gelPct } });
  it("反應完成度低於凝膠點觸發；高於或等於不觸發；不會凝膠的體系不觸發", () => {
    expect(rules(input([gel(70)], [], { conversionText: "60" }))).toEqual(["A5"]);
    expect(rules(input([gel(70)], [], { conversionText: "90" }))).toEqual([]);
    expect(rules(input([gel(70)], [], { conversionText: "70" }))).toEqual([]);
    expect(rules(input([gel(null)], [], { conversionText: "60" }))).toEqual([]);
  });
});

describe("A6 固化溫度接近 Td", () => {
  const td = (k: number, id = "p1"): DetailEntry => detail({ key: `${id}-td`, label: "Td", value: k, unit: "K" }, id, "樹脂");
  it("固化溫度 ≥ Td(1/2) − 100 °C 觸發（Td 300 °C、固化 200 °C 剛好觸發）", () => {
    expect(rules(input([], [td(300 + 273.15)], { cureTempText: "200" }))).toEqual(["A6"]);
    expect(rules(input([], [td(300 + 273.15)], { cureTempText: "250" }))).toEqual(["A6"]);
  });
  it("說明文字寫出用的是哪一個 TdX；名稱不含 TdX 時只寫「分解溫度」", () => {
    const named = detail({ key: "p1-td", label: "分解溫度 Td95（失重 5 %）— 樹脂", value: 300 + 273.15, unit: "K" }, "p1", "樹脂");
    const out = evaluateRules(input([], [named], { cureTempText: "250" }));
    expect(out[0].problem).toContain("分解溫度 Td95（失重 5 %）");
    expect(out[0].basis.text).toContain("分解溫度 Td95（失重 5 %） 300");
    expect(out[0].advice).toContain("Td95（失重 5 %）");
    expect(out[0].note).toContain("分解溫度 Td95（失重 5 %） − 100");
    const plain = evaluateRules(input([], [td(300 + 273.15)], { cureTempText: "250" }));
    expect(plain[0].problem).toContain("的分解溫度");
  });
  it("離 Td 夠遠、沒設固化溫度、或不是 Solid 成分不觸發", () => {
    expect(rules(input([], [td(300 + 273.15)], { cureTempText: "150" }))).toEqual([]);
    expect(rules(input([], [td(300 + 273.15)], { cureTempText: "" }))).toEqual([]);
    expect(rules(input([], [td(300 + 273.15, "liq")], { cureTempText: "290" }))).toEqual([]);
  });
});

describe("A7 不確定度", () => {
  const mixTg = (v: number, pm: string): FormulaEntry => formula("tg0", { key: "mix-tg", label: "Tg", value: v, unit: "K", pm });
  it("± 超過值的 20 % 觸發；以 K 計算（350 K ± 80 觸發、350 K ± 50 不觸發）", () => {
    expect(rules(input([mixTg(350, "80")]))).toEqual(["A7"]);
    expect(rules(input([mixTg(350, "50")]))).toEqual([]);
  });
  it("沒有 ± 不觸發；成分的密度、ε 也看", () => {
    expect(rules(input([formula("tg0", { key: "mix-tg", label: "Tg", value: 350, unit: "K" })]))).toEqual([]);
    expect(rules(input([], [detail({ key: "p1-eps", label: "ε", value: 3, pm: "1" }, "p1", "樹脂")]))).toEqual(["A7"]);
    expect(rules(input([], [detail({ key: "p1-density", label: "ρ", value: 1.2, pm: "0.1" }, "p1", "樹脂")]))).toEqual([]);
  });
});

describe("都沒有問題", () => {
  it("沒有任何規則觸發時是空陣列，畫面寫「沒有發現需要處理的問題」", () => {
    expect(evaluateRules(input([sol(0.5)], [hsp(true)]))).toEqual([]);
    expect(NO_ISSUE_TEXT).toBe("沒有發現需要處理的問題");
  });
});
