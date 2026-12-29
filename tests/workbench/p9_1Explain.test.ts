// 任務 P9-1：點開說明的精簡（brief、計算過程、pmBasis）、完全固化 Tg 的三行重點、plainText、整齊刻度含負值、欄位說明文字、匯出按鈕的可用條件。
// 只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CureCurve, cureEntries, tgInfBrief } from "../../src/ui/crosslink/CureCard";
import type { CureData } from "../../src/ui/engine/crosslinkEngine";
import { EXPORT_WAIT_ANALYSIS, EXPORT_WAIT_STALE, exportAvailability, saveResultMessage } from "../../src/ui/results/exportFlow";
import { EXPLAIN_MAX_LINES, allExplainLines, explainItem, pmExplainText, splitExplainLines } from "../../src/ui/results/explain";
import { niceTicks } from "../../src/ui/results/ticks";
import { plainText } from "../../src/ui/results/vocabulary";
import { ExplainPanel } from "../../src/ui/results/ResultsLayout";
import type { ResultItem } from "../../src/ui/results/ResultList";
import { FieldNote } from "../../src/ui/workbench/AnalysisSettingsPanel";
import catalog from "../../src/data/method_catalog.json";

const lines = (n: number) => Array.from({ length: n }, (_, i) => `第 ${i + 1} 行`);

describe("說明行的分法", () => {
  it("沒有 brief：4 行以內全部顯示", () => {
    for (const n of [0, 1, 4]) expect(splitExplainLines(lines(n), undefined, false)).toEqual({ lines: lines(n), process: [] });
    expect(EXPLAIN_MAX_LINES).toBe(4);
  });
  it("沒有 brief：超過 4 行顯示前 3 行，其餘收進計算過程", () => {
    expect(splitExplainLines(lines(5), undefined, false)).toEqual({ lines: lines(3), process: ["第 4 行", "第 5 行"] });
    expect(splitExplainLines(lines(9), undefined, false).process).toHaveLength(6);
  });
  it("有 brief：顯示 brief，其餘說明全部收進計算過程", () => {
    expect(splitExplainLines(lines(6), ["重點一", "重點二"], false)).toEqual({ lines: ["重點一", "重點二"], process: lines(6) });
  });
  it("缺值：全部直接顯示，不收合（有 brief 也一樣）", () => {
    expect(splitExplainLines(lines(8), ["重點"], true)).toEqual({ lines: lines(8), process: [] });
  });
});

const item = (over: Partial<ResultItem> = {}): ResultItem => ({ key: "k", label: "某一列", value: 100, unit: "°C", status: "估算值", details: lines(6), ...over });

describe("explainItem 與說明面板", () => {
  it("超過 4 行的說明：直接顯示 3 行，其餘在「計算過程」（details，預設收合）", () => {
    const e = explainItem(item());
    expect(e.lines).toEqual(lines(3));
    expect(e.process).toEqual(lines(6).slice(3));
    const html = renderToStaticMarkup(createElement(ExplainPanel, { item: item(), onClose: () => undefined }));
    expect(html).toContain("<details");
    expect(html).not.toMatch(/<details[^>]*\sopen/);
    expect(html).toContain("<summary>計算過程</summary>");
    // 說明不重複：直接顯示的三行不在計算過程裡
    const inside = html.slice(html.indexOf("<details"));
    expect(inside).not.toContain("第 1 行");
    expect(inside).toContain("第 6 行");
  });
  it("4 行以內沒有計算過程", () => {
    const html = renderToStaticMarkup(createElement(ExplainPanel, { item: item({ details: lines(4) }), onClose: () => undefined }));
    expect(html).not.toContain("計算過程");
  });
  it("缺值：全部顯示，沒有計算過程", () => {
    const e = explainItem(item({ value: null, status: "missing", reason: "缺資料", details: lines(7) }));
    expect(e.process).toEqual([]);
    expect(e.lines.length).toBeGreaterThanOrEqual(7);
  });
  it("有 brief：直接顯示 brief，說明全部在計算過程", () => {
    const e = explainItem(item({ brief: ["重點一", "重點二"] }));
    expect(e.lines).toEqual(["重點一", "重點二"]);
    expect(e.process).toEqual(lines(6));
    expect(allExplainLines(e)).toHaveLength(8);
  });
});

describe("預估誤差的寫法（pmBasis）", () => {
  it("有 pm 又有 pmBasis：± 15 °C（依 10 個公開環氧網路檢驗）", () => {
    expect(pmExplainText({ pm: "15", pmBasis: "依 10 個公開環氧網路檢驗", unit: "°C" }, "目錄的文字")).toBe("± 15 °C（依 10 個公開環氧網路檢驗）");
    expect(explainItem(item({ pm: "15", pmBasis: "依 10 個公開環氧網路檢驗" })).pm).toBe("± 15 °C（依 10 個公開環氧網路檢驗）");
  });
  it("沒有 pmBasis 或沒有 pm：照舊用目錄的文字", () => {
    expect(pmExplainText({ pm: "15", unit: "°C" }, "± 21 K")).toBe("± 21 K");
    expect(pmExplainText({ pmBasis: "依據", unit: "°C" }, "± 21 K")).toBe("± 21 K");
    expect(pmExplainText({ pm: "15", pmBasis: "  ", unit: "°C" }, "± 21 K")).toBe("± 21 K");
    expect(explainItem(item({ methodId: "tg.fox_mix", pm: "6" })).pm).not.toContain("（");
  });
});

// ---------- 完全固化 Tg ----------
const END = (tgC: number) => ({ tgK: tgC + 273.15, tgC, source: "式 (6.13)" });
const pt = (low: number, high: number) => ({ low: { tgK: low + 273.15, tgC: low, source: "" }, high: { tgK: high + 273.15, tgC: high, source: "" } });
function cureData(over: Record<string, unknown> = {}, segments = true): CureData {
  const nb = { status: "predicted", tgK: 404.55, tgC: 131.4, model: "鏈段模型", components: [], skipped: [], ...(segments ? { segments: [{ epoxy: "DGEBA", hardener: "DDS", tgK: 404.55, tgC: 131.4, share: 1 }] } : {}) };
  return {
    supported: true,
    ruleId: "epoxy+amine.primary.aromatic",
    networkBase: nb,
    tg0: { status: "predicted", tgK: 300, tgC: 26.85, model: "Fox", messages: [] },
    mCrl: { status: "predicted", value: 300, unit: "g/mol" },
    tgInf: { status: "predicted", low: END(173.4), high: END(187.4), deltaLowK: 42, deltaHighK: 56, uncertainty: { value: 15, basis: "依 10 個公開環氧網路檢驗" } },
    eq614: { status: "missing", reason: "不計算", model: "x" },
    postCure: {
      status: "predicted",
      lambda: { low: 0.3, high: 0.5 },
      table: [
        { conversion: 0.5, ...pt(52, 56) },
        { conversion: 0.8, ...pt(116, 124) },
        { conversion: 0.9, ...pt(142, 153) },
        { conversion: 1, ...pt(173, 187) },
      ],
      minFullCureTemp: pt(173, 187),
      maxConversion: null,
    },
    td: { warning: { status: "cannot-judge", text: "缺" }, components: [], excluded: [], model: "x" },
    models: { tg0: "", tgInf: "", eq614: "", postCure: "式 (6.15)" },
    notes: { tgInf: "備註 tgInf", kUnit: "備註 kUnit", mCrl: "備註 mCrl", lambda: "備註 lambda", fullCure: "備註 fullCure", maxConversion: "", td: "", temperature: "", shrinkage: "" },
    ...over,
  } as unknown as CureData;
}
const cureItem = (d: CureData) => cureEntries(d)[0].item;
const detailText = (d: CureData) => (cureItem(d).details ?? []).filter((x): x is string => typeof x === "string");

describe("完全固化 Tg：brief 三行、pmBasis、計算過程只留數值與出處", () => {
  it("有 segments：三行重點（數字用 sig）", () => {
    expect(tgInfBrief(cureData())).toEqual([
      "環氧與硬化劑接成的鏈段 Tg 為 131 °C，交聯後再提高 42–56 °C",
      "轉化率 50 %、80 %、90 % 時的 Tg 約 52–56、116–124、142–153 °C",
      "要完全固化，硬化溫度需達 173–187 °C",
    ]);
  });
  it("沒有 segments：交聯前的基準 Tg", () => {
    expect(tgInfBrief(cureData({}, false))[0]).toBe("交聯前的基準 Tg 為 131 °C，交聯後再提高 42–56 °C");
  });
  it("沒有的那行省略", () => {
    const noBase = tgInfBrief(cureData({ networkBase: { status: "missing", reason: "沒有", model: "m" } }));
    expect(noBase).toHaveLength(2);
    expect(noBase[0].startsWith("轉化率")).toBe(true);
    const noPost = tgInfBrief(cureData({ postCure: { status: "missing", reason: "沒有固化前 Tg" } }));
    expect(noPost).toEqual(["環氧與硬化劑接成的鏈段 Tg 為 131 °C，交聯後再提高 42–56 °C"]);
    const partial = tgInfBrief(cureData({ postCure: { status: "predicted", lambda: { low: 1, high: 1 }, table: [{ conversion: 0.5, ...pt(52, 56) }], minFullCureTemp: pt(173, 187), maxConversion: null } }));
    expect(partial[1]).toBe("轉化率 50 % 時的 Tg 約 52–56 °C");
    expect(tgInfBrief(cureData({ tgInf: { status: "missing", reason: "x" } }))).toEqual([]);
  });
  it("列有 brief 與 pmBasis；說明面板的預估誤差是「± 15 °C（依 10 個公開環氧網路檢驗）」", () => {
    const it0 = cureItem(cureData());
    expect(it0.pmBasis).toBe("依 10 個公開環氧網路檢驗");
    expect(it0.brief).toHaveLength(3);
    const e = explainItem(it0);
    expect(e.lines).toEqual(it0.brief);
    expect(e.pm).toBe("± 15 °C（依 10 個公開環氧網路檢驗）");
  });
  it("計算過程只留：下限、上限、網路基準、λ、M_crl；不帶備註、DiBenedetto、固化前 Tg 的算法說明", () => {
    const d = detailText(cureData());
    expect(d[0].startsWith("下限 173.4")).toBe(true);
    expect(d[1].startsWith("上限 187.4")).toBe(true);
    expect(d.some((l) => l.startsWith("網路基準"))).toBe(true);
    expect(d.some((l) => l.includes("DGEBA＋DDS：鏈段 Tg 131"))).toBe(true);
    expect(d).toContain("λ = 0.3／0.5；式 (6.15)");
    expect(d.some((l) => l.startsWith("完全反應時的交聯點間分子量 M_crl = 300"))).toBe(true);
    const all = d.join("\n");
    for (const gone of ["備註", "DiBenedetto", "固化前 Tg", "6.14", "ΔTg", "完全固化所需最低溫度"]) expect(all).not.toContain(gone);
    expect(d).toHaveLength(6);
  });
  it("缺值：不列 DiBenedetto", () => {
    const it0 = cureEntries(cureData({ tgInf: { status: "missing", reason: "缺資料" } }))[0].item;
    expect(it0.value).toBeNull();
    expect((it0.details ?? []).join("")).not.toContain("DiBenedetto");
    expect(it0.brief).toBeUndefined();
  });
});

describe("method_catalog.json 的 cure.tg_full", () => {
  const m = (catalog as { methods: { id: string; limit: string; scope: string }[] }).methods.find((x) => x.id === "cure.tg_full")!;
  it("limit 補兩個 K_crl 的範圍不是誤差範圍、ΔTg 約 80 K", () => {
    expect(m.limit).toContain("兩個 K_crl 算出的範圍不是誤差範圍；書中環氧以二胺或酸酐硬化時 ΔTg 約 80 K");
  });
  it("scope 補書式 6.14 不提供對照值的原因", () => {
    expect(m.scope).toContain("書式 6.14（DiBenedetto）需要網路的主鏈原子數，書沒有說明環氧、酚環怎麼算，因此不提供對照值");
  });
});

describe("plainText：固體區、溶劑區不留空格", () => {
  it("Solid 區／Liquid 區連同前後空白一起換掉", () => {
    expect(plainText("單體放 Solid 區或 Liquid 區，結果都一樣")).toBe("單體放固體區或溶劑區，結果都一樣");
    expect(plainText("只用 Solid 區")).toBe("只用固體區");
    expect(plainText("Liquid 區 內的比例")).toBe("溶劑區內的比例");
    expect(plainText("成分（Solid 區）")).toBe("成分（固體區）");
  });
});

describe("整齊刻度含負值、固化曲線縱軸", () => {
  it("niceTicks 含負值", () => {
    expect(niceTicks(-50, 150)).toEqual([-50, 0, 50, 100, 150]);
    expect(niceTicks(-30, 30)).toEqual([-20, 0, 20]);
    expect(niceTicks(-0.5, 0.5)).toEqual([-0.5, -0.25, 0, 0.25, 0.5]);
  });
  it("CureCurve 的縱軸刻度是整齊的數字，溫度為負時也可以", () => {
    const curve = [0, 0.25, 0.5, 0.75, 1].map((x) => ({ conversion: x, low: { tgC: -40 + 130 * x }, high: { tgC: -30 + 140 * x } }));
    const html = renderToStaticMarkup(createElement(CureCurve, { curve, tg0C: -40, cureTempC: null }));
    const ticks = [...html.matchAll(/text-anchor="end" class="chart-text">(-?[\d.]+)</g)].map((m) => Number(m[1]));
    expect(ticks.length).toBeGreaterThanOrEqual(3);
    expect(ticks.some((t) => t < 0)).toBe(true);
    const steps = ticks.slice(1).map((t, i) => Number((t - ticks[i]).toPrecision(8)));
    expect(new Set(steps).size).toBe(1);
    expect([1, 2, 2.5, 5].some((m) => Math.abs(Math.log10(steps[0] / m) % 1) < 1e-6 || Math.abs((Math.log10(steps[0] / m) % 1) - 1) < 1e-6)).toBe(true);
  });
});

describe("欄位說明：預設", () => {
  it("「預設 留空＝…」改成「留空＝…」", () => {
    const html = renderToStaticMarkup(createElement(FieldNote, { k: "cureTemp" }));
    expect(html).toContain("；留空＝不算硬化後的反應程度");
    expect(html).not.toContain("預設 留空");
  });
  it("預設是數值的照舊寫「預設 100」", () => {
    expect(renderToStaticMarkup(createElement(FieldNote, { k: "conversion" }))).toContain("預設 100");
  });
});

describe("匯出按鈕的可用條件與訊息", () => {
  it("只有分析完成而且配方沒改過才能按", () => {
    expect(exportAvailability("current", true, true)).toEqual({ enabled: true });
    expect(exportAvailability("never", false, false)).toEqual({ enabled: false, reason: EXPORT_WAIT_ANALYSIS });
    expect(exportAvailability("current", false, true)).toEqual({ enabled: false, reason: EXPORT_WAIT_ANALYSIS });
    expect(exportAvailability("current", true, false)).toEqual({ enabled: false, reason: EXPORT_WAIT_ANALYSIS });
    expect(exportAvailability("stale", true, true)).toEqual({ enabled: false, reason: EXPORT_WAIT_STALE });
    expect(EXPORT_WAIT_ANALYSIS).toBe("分析完成後才能匯出");
    expect(EXPORT_WAIT_STALE).toBe("配方改過，請重新分析再匯出");
  });
  it("狀態列訊息：已匯出 檔名；取消不顯示；失敗顯示原因", () => {
    expect(saveResultMessage({ status: "saved", fileName: "報告.pdf" })).toEqual({ kind: "info", text: "已匯出 報告.pdf" });
    expect(saveResultMessage({ status: "canceled" })).toBeNull();
    expect(saveResultMessage({ status: "failed", message: "檔案正在被其他程式使用，請關閉後再試" })).toEqual({ kind: "error", text: "匯出失敗：檔案正在被其他程式使用，請關閉後再試" });
  });
});
