// 任務 P8-45：畫面端——硬化時間（秒）與舊存檔換算、時間文字、第二組 DSC 與 KAS 提示、硬化動力學四列的文字與位置、反應完成度差距的說明。
// 數值由引擎算好（engine/tests/test_p8_45.py 驗證公式）；這裡只檢查程式與資料結構（D17）；數字是測試輸入，不是材料數據。
import { describe, expect, it } from "vitest";
import {
  cureTimeLabel,
  cureTimeLabelOfMin,
  cureTimeSecTextFromSaved,
  dscCalibrationOf,
  dscPairError,
  kasCheck,
  kasCheckOfFields,
} from "../../src/ui/crosslink/cureText";
import {
  conversionGapNote,
  durationText,
  estimatedConversionPct,
  kineticsEntries,
  pctRangeText,
  vitrifiedText,
  KINETICS_PLACES,
} from "../../src/ui/crosslink/kineticsItems";
import { CONVERSION_NOTE_PLACES, withNote } from "../../src/ui/crosslink/assumption";
import type { CureKinetics } from "../../src/ui/engine/crosslinkEngine";
import { analysisInputKey, defaultAnalysisSettings, settingsFromSaved, settingsForSave } from "../../src/ui/results/analysis";
import { FORMULA_PLACEMENT, formulaModel } from "../../src/ui/results/layout";
import { checkField } from "../../src/ui/workbench/fieldRules";
import type { Formulation } from "../../src/core/formulation/types";

describe("硬化時間（秒）與舊存檔", () => {
  it("舊存檔分鐘 → 秒（60 → 3600）；新欄位優先；只存新欄位", () => {
    expect(cureTimeSecTextFromSaved({ cureTimeText: "60" })).toBe("3600");
    expect(cureTimeSecTextFromSaved({ cureTimeText: "1.5" })).toBe("90");
    expect(cureTimeSecTextFromSaved({ cureTimeText: "" })).toBe("");
    expect(cureTimeSecTextFromSaved({ cureTimeSecText: "180", cureTimeText: "60" })).toBe("180");
    expect(cureTimeSecTextFromSaved({})).toBe("3600");
    const saved = settingsForSave(settingsFromSaved({ cureTimeText: "60" }));
    expect(saved.cureTimeSecText).toBe("3600");
    expect("cureTimeText" in saved).toBe(false);
  });
  it("新配方預設 180 秒；改硬化時間讓結果過期", () => {
    const d = defaultAnalysisSettings();
    expect(d.cureTimeSecText).toBe("180");
    const f: Formulation = { schemaVersion: 1, name: "x", solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };
    expect(analysisInputKey(f, { ...d, cureTimeSecText: "300" })).not.toBe(analysisInputKey(f, d));
    expect(analysisInputKey(f, { ...d, dscOnset2Text: "171" })).not.toBe(analysisInputKey(f, d));
  });
  it("欄位範圍 1–36,000 秒", () => {
    expect(checkField("cureTime", "36000")).toBeNull();
    expect(checkField("cureTime", "36001")).not.toBeNull();
  });
  it("時間文字：小於 600 秒寫秒、600 秒以上寫分鐘（非整數一位小數）", () => {
    expect(cureTimeLabel(180)).toBe("180 秒");
    expect(cureTimeLabel(599)).toBe("599 秒");
    expect(cureTimeLabel(600)).toBe("10 分鐘");
    expect(cureTimeLabel(750)).toBe("12.5 分鐘");
    expect(cureTimeLabel(3600)).toBe("60 分鐘");
    expect(cureTimeLabelOfMin(3)).toBe("180 秒");
    expect(cureTimeLabelOfMin(60)).toBe("60 分鐘");
    expect(durationText(4.94)).toBe("4.9 秒");
    expect(durationText(57.2)).toBe("57 秒");
    expect(durationText(1800)).toBe("30 分鐘");
  });
});

describe("第二組 DSC 與活化能（KAS）", () => {
  it("兩格要一起填；有填且合格才帶給引擎", () => {
    expect(dscPairError("", "")).toBeNull();
    expect(dscPairError("171", "20")).toBeNull();
    expect(dscPairError("171", "")).not.toBeNull();
    expect(dscCalibrationOf("150", "5", "", "171", "20")).toEqual({ onsetC: 150, rateKMin: 5, onsetC2: 171, rateKMin2: 20 });
    expect(dscCalibrationOf("150", "5", "", "", "")).toEqual({ onsetC: 150, rateKMin: 5 });
    expect(dscCalibrationOf("150", "5", "", "171", "")).toBeNull();
    expect(dscCalibrationOf("150", "5", "", "500", "20")).toBeNull();
  });
  it("三組公開示範算例（任務卡）：95.9、53.8、126.4 kJ/mol（± 0.2）", () => {
    for (const [args, e] of [[[150, 5, 171, 20], 95.9], [[140, 5, 175, 20], 53.8], [[200, 5, 220, 20], 126.4]] as const) {
      const r = kasCheck(...(args as [number, number, number, number]));
      expect(r.reason).toBeNull();
      expect(Math.abs((r.eKJMol as number) - e)).toBeLessThanOrEqual(0.2);
    }
  });
  it("檢查：相差 2 倍、速率高的起始溫度較高、30–300 kJ/mol；不符寫原因", () => {
    expect(kasCheck(150, 10, 160, 15).reason).toContain("2 倍");
    expect(kasCheck(150, 5, 140, 20).reason).toContain("較高");
    expect(kasCheck(150, 5, 151, 20).reason).toContain("不在");
    expect(kasCheckOfFields("150", "5", "171", "20")?.eKJMol).toBeGreaterThan(95);
    expect(kasCheckOfFields("150", "5", "", "")).toBeNull();
  });
});

const okKinetics = (over: Partial<CureKinetics> = {}): CureKinetics => ({
  status: "ok", ruleId: "r1", reactionName: "環氧基＋酚羥基", cureTempC: 150, cureTimeSec: 180, isothermalC: 114.5, pmC: 20, eaKJMol: 69, glass: true,
  conversion: { value: 0.266, low: 0.103, high: 0.63 }, tgAfterC: { value: 69.1, low: 40, high: 90 }, tgInfUsedC: 200,
  gel: { state: "within", sec: 57, lowSec: 80, highSec: 40, conversion: 0.58 }, t95: { state: "unreachable", sec: null, lowSec: null, highSec: null },
  kRatio: 0.5, vitrified: false, curve: [{ sec: 1, x: 0, low: 0, high: 0 }, { sec: 10, x: 0.1, low: 0.05, high: 0.2 }, { sec: 36000, x: 0.5, low: 0.3, high: 0.9 }], startNote: "從膜到達硬化溫度開始算，不含升溫時間。",
  fullCureC: [180, 200], ...over,
});

describe("硬化動力學四列", () => {
  it("四列的位置在起始溫度之後、凝膠點之前；原本的 max-conv 與 onset95 不再獨立一列", () => {
    const sec = FORMULA_PLACEMENT["onset"].section;
    for (const p of KINETICS_PLACES) {
      expect(FORMULA_PLACEMENT[p].section).toBe(sec);
      expect(FORMULA_PLACEMENT[p].order).toBeGreaterThan(FORMULA_PLACEMENT["onset"].order);
      expect(FORMULA_PLACEMENT[p].order).toBeLessThan(FORMULA_PLACEMENT["gel"].order);
    }
    const orders = KINETICS_PLACES.map((p) => FORMULA_PLACEMENT[p].order);
    expect(orders).toEqual([...orders].sort((a, b) => a - b));
    expect("max-conv" in FORMULA_PLACEMENT).toBe(false);
    expect("onset95" in FORMULA_PLACEMENT).toBe(false);
  });
  it("文字：約 27 %（10–63 %）、150 °C、180 秒；凝膠、烤完 Tg、95 %", () => {
    const rows = kineticsEntries(okKinetics());
    expect(rows.map((r) => r.place)).toEqual([...KINETICS_PLACES]);
    const [conv, gel, tg, t95] = rows.map((r) => r.item);
    expect(conv.value).toBe("約 27 %（10–63 %）");
    expect(conv.subText).toBe("150 °C、180 秒");
    expect(gel.value).toBe("約 57 秒開始不溶");
    expect(tg.value).toBe("約 69 °C（40–90 °C）");
    expect(t95.value).toBe("此溫度達不到");
    expect(pctRangeText({ value: 0.049, low: 0.03, high: 0.1 })).toBe("約 4.9 %（3–10 %）");
    expect(conv.chart).toBeTruthy();
    // 方法 id 與不寫 Tg∞、不把凝膠寫成變慢的原因
    expect(conv.methodId).toBe("cure.kinetics");
    const all = rows.flatMap((r) => [r.item.label, String(r.item.value), ...(r.item.details ?? []).map(String)]).join("\n");
    expect(all).not.toContain("Tg∞");
    expect(all).toContain("凝膠點只標示從何時開始不溶");
    expect(all).toContain("從膜到達硬化溫度開始算，不含升溫時間");
  });
  it("凝膠的幾種寫法", () => {
    const g = (gel: CureKinetics["gel"]) => kineticsEntries(okKinetics({ gel }))[1].item.value;
    expect(g({ state: "after", sec: 207, lowSec: null, highSec: null, conversion: 0.58 })).toBe("180 秒內未凝膠（約需 207 秒）");
    expect(g({ state: "never", sec: null, lowSec: null, highSec: null, conversion: 0.58 })).toBe("此溫度下不會凝膠");
    expect(g({ state: "no-gel", text: "理論上不會凝膠" })).toBe("理論上不會凝膠");
  });
  it("95 % 約需的寫法與 600 秒以上的硬化時間", () => {
    const rows = kineticsEntries(okKinetics({ cureTimeSec: 600, t95: { state: "ok", sec: 41, lowSec: 60, highSec: 30 } }));
    expect(rows[3].item.value).toBe("約 41 秒");
    expect(rows[0].item.subText).toBe("150 °C、10 分鐘");
  });
  it("已玻璃化：反應程度下方加一行，寫出完全固化的溫度範圍", () => {
    const k = okKinetics({ vitrified: true });
    expect(vitrifiedText(k)).toBe("已玻璃化，分子難以移動，延長時間幫助很小；要完全固化約需 180–200 °C 以上");
    expect(kineticsEntries(k)[0].item.subText).toContain("已玻璃化，分子難以移動");
    expect(vitrifiedText(okKinetics())).toBeNull();
  });
  it("缺 Tg：只算速率，標「未計入玻璃化」，烤完 Tg 缺值", () => {
    const rows = kineticsEntries(okKinetics({ status: "no-glass", glass: false, tgAfterC: null, reason: "缺固化前或完全固化 Tg", vitrified: false }));
    expect(rows[0].item.subText).toContain("未計入玻璃化");
    expect(rows[2].item.value).toBeNull();
    expect(rows[2].item.reason).toContain("缺值");
  });
  it("不能算：硬化溫度空白、缺活化能、第 1 層不支援", () => {
    const blank = kineticsEntries({ status: "missing", reason: "請在分析設定填硬化溫度", needs: "cureTemp" });
    expect(blank.map((r) => r.item.value)).toEqual([null, null, null, null]);
    expect(blank[0].item.reason).toBe("請在分析設定填硬化溫度");
    const noEa = kineticsEntries({ status: "missing", reason: "缺活化能；在『用實測 DSC 校正』填兩種升溫速率就能算" });
    expect(noEa[1].item.reason).toContain("填兩種升溫速率");
    const na = kineticsEntries({ status: "na", reason: "此反應體系（自由基鏈增長聚合）第 1 層尚未支援" });
    expect(na[0].item.status).toBe("不適用");
    expect(na[0].item.reason).toContain("尚未支援");
    expect(kineticsEntries(null)).toEqual([]);
  });
  it("最多反應到多少併入反應程度的說明（不另列）", () => {
    const rows = kineticsEntries(okKinetics(), { cureTempC: 150, low: 0.6, high: 0.9, note: "x" });
    expect(rows.some((r) => r.place === "max-conv")).toBe(false);
    expect((rows[0].item.details ?? []).some((l) => typeof l === "string" && l.includes("在 150 °C 最多反應到 60–90 %"))).toBe(true);
  });
  it("沒有玻璃化限制時寫單一數字；加了催化劑（± 20）不寫「± 30 會讓範圍很寬」", () => {
    const rows = kineticsEntries(okKinetics({ pmC: 20 }), { cureTempC: 250, low: 1, high: 1, note: "x" });
    const lines = (rows[0].item.details ?? []).filter((l): l is string => typeof l === "string");
    expect(lines.some((l) => l.includes("在 250 °C 最多反應到 100 %（硬化溫度高於完全固化 Tg，沒有玻璃化限制）"))).toBe(true);
    expect(lines.some((l) => l.includes("100–100"))).toBe(false);
    expect(lines.some((l) => l.includes("± 30 °C 會讓反應程度的範圍很寬"))).toBe(false);
    const wide = kineticsEntries(okKinetics({ pmC: 30 }));
    expect((wide[0].item.details ?? []).some((l) => typeof l === "string" && l.includes("± 30 °C 會讓反應程度的範圍很寬"))).toBe(true);
  });
  it("配方只有其他反應時寫「只計入主要反應」", () => {
    const rows = kineticsEntries(okKinetics({ onlyMainNote: "只計入主要反應：環氧基＋酚羥基" }));
    expect((rows[0].item.details ?? []).some((l) => typeof l === "string" && l.includes("只計入主要反應"))).toBe(true);
  });
  it("格式模型：反應程度排在凝膠點之前、同一段", () => {
    const m = formulaModel(kineticsEntries(okKinetics()));
    const labels = m.sections.flatMap((s) => s.rows.map((r) => r.label));
    expect(labels).toEqual(["硬化後反應程度", "凝膠時間", "烤完 Tg", "反應到 95 % 約需"]);
  });
});

describe("反應完成度與估算反應程度的差距", () => {
  it("差超過 5 個百分點才加說明", () => {
    expect(conversionGapNote(100, 26.6)).toBe("以反應完成度 100 % 計算；依你的硬化條件估計約 27 %");
    expect(conversionGapNote(100, 96)).toBeNull();
    expect(conversionGapNote(100, 94.9)).not.toBeNull();
    expect(conversionGapNote(100, null)).toBeNull();
    expect(estimatedConversionPct(okKinetics())).toBeCloseTo(26.6);
    expect(estimatedConversionPct({ status: "missing" })).toBeNull();
  });
  it("說明只加在依反應完成度算出的列", () => {
    const bundle = { formula: ["gel", "xlink", "mc", "res-a"].map((place) => ({ place, item: { key: place, label: place, value: 1, details: ["a"] } })) };
    const out = withNote(bundle, "note", CONVERSION_NOTE_PLACES);
    expect(out?.formula?.map((e) => e.item.details?.length)).toEqual([1, 2, 2, 2]);
    expect(withNote(bundle, null, CONVERSION_NOTE_PLACES)).toBe(bundle);
  });
});

import { evaluateRules, type RuleInput } from "../../src/ui/optimize/suggestions";
import type { FormulaEntry } from "../../src/ui/results/layout";

describe("A8 優化頁建議：估算反應程度低於 80 %", () => {
  const input = (k: CureKinetics): RuleInput => ({ formula: kineticsEntries(k) as FormulaEntry[], detail: [], conversionText: "100", cureTempText: "150", solidIds: new Set() });
  it("已玻璃化 → 提高溫度到完全固化 Tg 以上", () => {
    const s = evaluateRules(input(okKinetics({ vitrified: true, conversion: { value: 0.5, low: 0.4, high: 0.6 } })));
    expect(s.map((x) => x.rule)).toEqual(["A8"]);
    expect(s[0].advice).toContain("完全固化 Tg 以上");
    expect(s[0].advice).toContain("180–200 °C");
  });
  it("沒玻璃化 → 提高溫度或延長到 95 % 所需時間；到不了就只建議提高溫度", () => {
    const k = okKinetics({ conversion: { value: 0.5, low: 0.4, high: 0.6 }, t95: { state: "ok", sec: 410, lowSec: null, highSec: null } });
    expect(evaluateRules(input(k))[0].advice).toBe("提高硬化溫度，或把硬化時間延長到反應到 95 % 所需的時間（約 410 秒）");
    expect(evaluateRules(input({ ...k, t95: { state: "unreachable", sec: null, lowSec: null, highSec: null } }))[0].advice).toContain("提高硬化溫度");
  });
  it("80 % 以上、算不出時不提示", () => {
    expect(evaluateRules(input(okKinetics({ conversion: { value: 0.8, low: 0.7, high: 0.9 } })))).toEqual([]);
    expect(evaluateRules(input(okKinetics({ conversion: { value: 0.95, low: 0.9, high: 0.99 } })))).toEqual([]);
    expect(evaluateRules({ formula: kineticsEntries({ status: "missing", reason: "請在分析設定填硬化溫度" }), detail: [], conversionText: "100", cureTempText: "", solidIds: new Set() })).toEqual([]);
  });
});
