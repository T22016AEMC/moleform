// 任務 P9-2：空白配方頁不顯示紅字；有成分時檢查與訊息照舊；引擎未就緒的訊息優先。只測顯示規則，檢查函式不變。
import { describe, expect, it } from "vitest";
import { computeFormulation } from "../../src/core/formulation/compute";
import type { Component, Formulation } from "../../src/core/formulation/types";
import { visibleIssues } from "../../src/ui/formulation/model";
import { analyzeBarState } from "../../src/ui/workbench/analyzeBar";

const comp = (amount: number | null): Component => ({ id: "a", name: "甲", canonicalSmiles: "CCO", category: "Solvent", amount: amount as number }) as Component;
const formulation = (solid: Component[], liquid: Component[]): Formulation => ({ schemaVersion: 1, name: "x", solid: { unit: "g", components: solid }, liquid: { unit: "g", components: liquid } }) as Formulation;
const issuesOf = (f: Formulation) => {
  const o = computeFormulation(f, { a: 46 });
  return [...o.errors.map((i) => ({ ...i, severity: "error" as const })), ...o.warnings.map((i) => ({ ...i, severity: "warning" as const }))];
};

describe("檢查函式不變（只改顯示）", () => {
  it("兩區都空：計算仍回報「質量合計為 0」", () => {
    const issues = issuesOf(formulation([], []));
    expect(issues.some((i) => i.message.includes("質量合計為 0"))).toBe(true);
  });
});

describe("visibleIssues：兩區都沒有成分時不顯示任何問題", () => {
  it("空白頁：全部濾掉（不論 pending）", () => {
    const issues = issuesOf(formulation([], []));
    expect(issues.length).toBeGreaterThan(0);
    expect(visibleIssues(issues, new Set(), 0)).toEqual([]);
  });
  it("有一個成分但沒填用量：照舊顯示錯誤（填過或離開欄位後）", () => {
    const issues = issuesOf(formulation([], [comp(null)]));
    const shown = visibleIssues(issues, new Set(), 1);
    expect(shown).toEqual(issues);
    expect(shown.some((i) => i.severity === "error")).toBe(true);
  });
  it("有成分但還沒輸入過用量（pending）：照舊只濾掉該成分的數值錯誤", () => {
    const issues = issuesOf(formulation([], [comp(null)]));
    const shown = visibleIssues(issues, new Set(["a"]), 1);
    expect(shown.every((i) => !(i.code === "INVALID_AMOUNT" && i.componentId === "a"))).toBe(true);
    expect(shown.length).toBe(issues.filter((i) => !(i.code === "INVALID_AMOUNT" && i.componentId === "a")).length);
  });
  it("沒傳成分數（舊的呼叫方式）：行為與之前相同", () => {
    const issues = issuesOf(formulation([], []));
    expect(visibleIssues(issues, new Set())).toEqual(issues);
  });
});

const base = { engineBlock: null, fieldErrors: [], componentCount: 0, outcomeReady: true, status: "never" as const };

describe("「分析」旁的狀態文字", () => {
  it("空白頁：停用、一般文字「請先加入成分」（不是紅字）", () => {
    expect(analyzeBarState(base)).toEqual({ text: "請先加入成分", isError: false, disabled: true });
  });
  it("空白頁的錯誤被濾掉後沒有欄位問題 → 仍是一般文字", () => {
    const shown = visibleIssues(issuesOf(formulation([], [])), new Set(), 0).filter((i) => i.severity === "error");
    const s = analyzeBarState({ ...base, fieldErrors: shown.map((i) => ({ where: "配方", label: "用量", message: i.message })) });
    expect(s.isError).toBe(false);
    expect(s.text).toBe("請先加入成分");
  });
  it("有成分沒填用量：紅字、分析停用、寫出原因", () => {
    const s = analyzeBarState({ ...base, componentCount: 1, fieldErrors: [{ where: "甲", label: "用量", message: "請填用量" }] });
    expect(s).toEqual({ text: "「分析」已停用：甲的「用量」——請填用量", isError: true, disabled: true });
    expect(analyzeBarState({ ...base, componentCount: 1, fieldErrors: [{ where: "甲", label: "用量", message: "m" }, { where: "乙", label: "用量", message: "n" }] }).text).toContain("（另有 1 欄有問題）");
  });
  it("引擎未就緒：優先顯示（空白頁、有成分、有欄位問題都一樣）", () => {
    const eng = "計算環境正在準備";
    expect(analyzeBarState({ ...base, engineBlock: eng })).toEqual({ text: `「分析」已停用：${eng}`, isError: true, disabled: true });
    const s = analyzeBarState({ ...base, engineBlock: eng, componentCount: 2, fieldErrors: [{ where: "甲", label: "用量", message: "m" }] });
    expect(s.text).toBe(`「分析」已停用：${eng}`);
    expect(s.isError).toBe(true);
  });
  it("其他狀態照舊", () => {
    const ok = { ...base, componentCount: 1 };
    expect(analyzeBarState({ ...ok, outcomeReady: false })).toEqual({ text: "正在讀取成分的結構資料…", isError: false, disabled: true });
    expect(analyzeBarState(ok)).toEqual({ text: "按「分析」一次計算全部結果，結果顯示在結果頁", isError: false, disabled: false });
    expect(analyzeBarState({ ...ok, status: "stale" }).text).toBe("設定在上次分析之後改過：結果頁已標「已過期」，請重新分析");
    expect(analyzeBarState({ ...ok, status: "current" }).text).toBe("結果頁的內容就是目前的設定");
  });
});
