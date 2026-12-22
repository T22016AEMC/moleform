// 任務 P8-31 優化頁 C「目標反推」：目標的存檔與讀回、讀值（單位換算、範圍、缺值）、達標判定、符合範圍摘要、最接近的點。
// 純函式測試；數字是測試輸入，不是材料數據。不釘任何 3D 描述子相關的數值（P8-29）。
import { describe, expect, it } from "vitest";
import { defaultAnalysisSettings, settingsForSave, settingsFromSaved } from "../../src/ui/results/analysis";
import type { ResultItem } from "../../src/ui/results/ResultList";
import {
  closestPoint,
  emptyGoals,
  evaluatePoint,
  goalItem,
  goalsFromSaved,
  goalsReady,
  judgeGoal,
  meetingRanges,
  readItem,
  summaryLine,
  type Goal,
  type PointX,
} from "../../src/ui/optimize/goals";

const ge = (v: string, prop: Goal["prop"] = "tg"): Goal => ({ prop, op: "ge", valueText: v });
const le = (v: string, prop: Goal["prop"] = "density"): Goal => ({ prop, op: "le", valueText: v });
const item = (value: number | string | null, unit?: string, reason?: string): ResultItem => ({ key: "k", label: "L", value, unit, reason });
const pt = (x: number, goals: Goal[], vals: (number | null)[]): PointX => ({ x, ev: evaluatePoint(goals, vals.map((v) => readItem(v === null ? item(null, undefined, "算不出") : item(v)))) });

describe("目標隨配方存檔", () => {
  it("存檔後讀回相同；舊配方沒有 goals 欄位＝未設，不報錯", () => {
    const s = { ...defaultAnalysisSettings(), goals: { goals: [ge("120"), le("1.2")], adjust: "copolymer" as const, polymerId: "p1" } };
    const back = settingsFromSaved(JSON.parse(JSON.stringify(settingsForSave(s))));
    expect(back.goals).toEqual(s.goals);
    const { goals: _g, ...old } = settingsForSave(s);
    expect(settingsFromSaved(old).goals).toEqual(emptyGoals());
    expect(settingsFromSaved(undefined).goals).toEqual(emptyGoals());
  });
  it("格式不合的項目略過；同一物性只留第一個；最多 4 個", () => {
    const g = goalsFromSaved({ goals: [{ prop: "nope", op: "ge", valueText: "1" }, { prop: "tg", op: "ge", valueText: "1" }, { prop: "tg", op: "le", valueText: "2" }, { prop: "cureTg", op: "ge" }, { prop: "epsilon", op: "ge", valueText: "3" }, { prop: "moisture", op: "le", valueText: "1" }, { prop: "density", op: "le", valueText: "1" }], adjust: "bad", polymerId: 5 });
    expect(g.goals.map((x) => x.prop)).toEqual(["tg", "cureTg", "epsilon", "moisture"]);
    expect(g.adjust).toBeNull();
    expect(g.polymerId).toBeNull();
  });
  it("可以開始的條件：要有目標、每個目標有數字、選了調整項", () => {
    expect(goalsReady(emptyGoals())).toContain("目標");
    expect(goalsReady({ goals: [ge("")], adjust: "ratio", polymerId: null })).toContain("數字");
    expect(goalsReady({ goals: [ge("120")], adjust: null, polymerId: null })).toContain("調整項");
    expect(goalsReady({ goals: [ge("120")], adjust: "ratio", polymerId: null })).toBeNull();
  });
});

describe("讀值", () => {
  it("K 換成 °C（與結果頁顯示同一個換算）；範圍字串取兩端；缺值給原因", () => {
    const k = readItem(item(393.15, "K"));
    expect(k.state).toBe("value");
    expect(k.lo).toBeCloseTo(120, 6);
    const r = readItem(item("100～130", "°C"));
    expect([r.lo, r.hi]).toEqual([100, 130]);
    const m = readItem(item(null, undefined, "缺少分子量"));
    expect(m.state).toBe("missing");
    expect(m.text).toBe("缺值");
    expect(m.reason).toBe("缺少分子量");
    expect(readItem(undefined).state).toBe("missing");
  });
  it("goalItem 取結果頁的同一列：配方層級用鍵，聚合物層級用成分 id", () => {
    const formula = [
      { place: "tg0", item: { ...item(300, "K"), key: "mix-tg" } },
      { place: "cure-tg", item: { ...item("100～130", "°C"), key: "cure-tg" } },
      { place: "solution-viscosity", item: { ...item(5), key: "fvisc-solution" } },
    ];
    const detail = [{ group: "thermal" as const, table: "main", row: "r", rowOrder: 0, col: "p1", colLabel: "P", colOrder: 0, item: { ...item(5e-5, "1/K"), key: "p1-cte-g" } }];
    expect(goalItem("tg", null, formula, detail)?.key).toBe("mix-tg");
    expect(goalItem("cureTg", null, formula, detail)?.key).toBe("cure-tg");
    // 任務 P8-36：溶液黏度是配方層級的一列，不選對象聚合物
    expect(goalItem("viscosity", "p1", formula, detail)?.key).toBe("fvisc-solution");
    expect(goalItem("viscosity", null, formula, detail)?.key).toBe("fvisc-solution");
    expect(goalItem("cteGlassy", "p1", formula, detail)?.key).toBe("p1-cte-g");
    expect(goalItem("cteGlassy", null, formula, detail)).toBeUndefined();
    expect(goalItem("epsilon", null, formula, detail)).toBeUndefined();
  });
});

describe("達標判定", () => {
  it("≥ 與 ≤；等於目標算達標", () => {
    expect(judgeGoal(ge("120"), readItem(item(120, "°C"))).state).toBe("met");
    expect(judgeGoal(ge("120"), readItem(item(119.9, "°C"))).state).toBe("unmet");
    expect(judgeGoal(le("1.2"), readItem(item(1.2))).state).toBe("met");
    expect(judgeGoal(le("1.2"), readItem(item(1.3))).state).toBe("unmet");
  });
  it("範圍值要整個範圍都達標（≥ 看下限、≤ 看上限）", () => {
    expect(judgeGoal(ge("110", "cureTg"), readItem(item("100～130", "°C"))).state).toBe("unmet");
    expect(judgeGoal(ge("100", "cureTg"), readItem(item("100～130", "°C"))).state).toBe("met");
    expect(judgeGoal(le("125", "cureTg"), readItem(item("100～130", "°C"))).state).toBe("unmet");
  });
  it("缺值既不達標也不算未達標", () => {
    const ev = evaluatePoint([ge("120"), le("1.2")], [readItem(item(null)), readItem(item(1.0))]);
    expect(ev.verdicts.map((v) => v.state)).toEqual(["missing", "met"]);
    expect(ev.allMet).toBe(false);
    expect(ev.unmetCount).toBe(0);
    expect(ev.anyMissing).toBe(true);
  });
  it("全部達標才是 allMet", () => {
    expect(evaluatePoint([ge("120"), le("1.2")], [readItem(item(130, "°C")), readItem(item(1.0))]).allMet).toBe(true);
    expect(evaluatePoint([ge("120"), le("1.2")], [readItem(item(130, "°C")), readItem(item(1.5))]).allMet).toBe(false);
  });
});

describe("符合全部目標的範圍", () => {
  const goals = [ge("120")];
  const fmt = (x: number) => String(x);
  it("連續達標的點合併成一個範圍（配方③ 的情形：30 到 100 mol%）", () => {
    const pts = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map((x) => pt(x, goals, [x >= 30 ? 123.8 : 117.8]));
    // 數值是測試輸入；單位 °C，不經 K 換算
    const pts2 = pts.map((p) => ({ x: p.x, ev: p.ev }));
    expect(meetingRanges(pts2)).toEqual([{ from: 30, to: 100 }]);
    expect(summaryLine(pts2, fmt, "mol%")).toBe("符合全部目標的範圍：30–100 mol%");
  });
  it("中間斷開就是兩段；單一點只寫一個數；缺值的點把範圍切開", () => {
    const g = [ge("1")];
    const mk = (v: (number | null)[]) => v.map((x, i) => pt(i + 1, g, [x]));
    expect(meetingRanges(mk([2, 2, 0, 2, 2]))).toEqual([{ from: 1, to: 2 }, { from: 4, to: 5 }]);
    expect(summaryLine(mk([0, 2, 0]), fmt, "")).toBe("符合全部目標的範圍：2");
    expect(meetingRanges(mk([2, null, 2]))).toEqual([{ from: 1, to: 1 }, { from: 3, to: 3 }]);
  });
  it("都不達標：寫「沒有點符合全部目標」", () => {
    expect(summaryLine([pt(1, [ge("5")], [1]), pt(2, [ge("5")], [2])], fmt, "")).toBe("沒有點符合全部目標");
  });
  it("「目前」與格點 x 相同時只算一個點", () => {
    const g = [ge("1")];
    expect(meetingRanges([pt(10, g, [2]), pt(10, g, [2]), pt(20, g, [2])])).toEqual([{ from: 10, to: 20 }]);
  });
});

describe("最接近的點", () => {
  const goals = [ge("100", "tg"), le("1.2", "density")];
  const p = (x: number, tg: number | null, d: number | null): PointX => ({ x, ev: evaluatePoint(goals, [readItem(item(tg, "°C")), readItem(item(d))]) });
  it("未達標目標數最少的點；同數時相對差距總和最小的；再同時取 x 較小的", () => {
    const a = p(1, 90, 1.0); // 1 個未達標（差 10 %）
    const b = p(2, 99, 1.5); // 1 個未達標（差 25 %）
    const c = p(3, 50, 2.4); // 2 個未達標
    const d = p(4, 90, 1.0); // 與 a 完全相同
    expect(closestPoint([c, b, a, d])?.x).toBe(1);
    expect(closestPoint([c])?.x).toBe(3);
  });
  it("有缺值的點不列入；全部都有缺值時回傳 null", () => {
    expect(closestPoint([p(1, null, 1.0), p(2, 90, 1.0)])?.x).toBe(2);
    expect(closestPoint([p(1, null, 1.0), p(2, 90, null)])).toBeNull();
    expect(closestPoint([])).toBeNull();
  });
});
