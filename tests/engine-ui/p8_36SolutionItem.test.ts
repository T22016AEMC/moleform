// 任務 P8-36：溶液黏度一列的顯示（兩位有效數字、倍數範圍「約 a – b」、缺值原因、最顯眼）；只檢查整理與格式，不計算物性。
import { describe, expect, it } from "vitest";
import { solutionItem as buildItem } from "../../src/ui/engine/ViscositySurfaceBlocks";
import { allExplainLines, cellText, explainItem } from "../../src/ui/results/explain";
import { formulaModel } from "../../src/ui/results/layout";

// 引擎回覆的最小形狀（測試只放用到的欄位）
const solutionItem = (x: unknown) => buildItem(x as Parameters<typeof buildItem>[0]);

const ok = {
  status: "ok",
  reason: null,
  viscosity: { value: 189.379, unit: "mPa·s", status: "predicted", low: 75.75, high: 473.45, methodId: "viscosity.solution" },
  x: 8.87,
  phi: 0.3075,
  etaS: 1.1,
  etaSBasis: "單一溶劑",
  warnings: ["固含量很高，為外插值"],
  components: [{ name: "樹脂", kind: "polymer" as const, concentration: 0.2876, density: 1.17, molarMass: 200000, kTheta: 0.0587, intrinsic: 26.2, basis: "式 9.45、9.49、9.52（a ＝ 0.7）", solubility: "可溶" }],
};

describe("溶液黏度一列", () => {
  it("主值與範圍都是兩位有效數字；格子顯示「190 mPa·s（約 76 – 470 mPa·s）」；狀態詞是估算值", () => {
    const item = solutionItem(ok);
    expect(item.value).toBe(190);
    expect(item.approx).toBe("76 – 470");
    expect(item.key).toBe("fvisc-solution");
    expect(item.label).toBe("溶液黏度（25 °C）");
    expect(item.headline).toBe(true);
    expect(item.methodId).toBe("viscosity.solution");
    expect(item.pm).toBeUndefined(); // 誤差是倍數，不是 ±
    const t = cellText(item);
    expect(t.text).toBe("190 mPa·s（約 76 – 470 mPa·s）");
    expect(t.word).toBe("估算值");
    const e = explainItem(item);
    expect(e.method).not.toBe("");
    expect(allExplainLines(e).join("\n")).toContain("約 76 – 470 mPa·s");
    expect(allExplainLines(e).join("\n")).toContain("固含量很高，為外插值");
    expect(allExplainLines(e).join("\n")).toContain("ηs = 1.1");
  });

  it("缺值：寫明原因，狀態是缺值", () => {
    const item = solutionItem({ status: "missing", reason: "請在「樹脂」填分子量", viscosity: { value: null, unit: "mPa·s", status: "missing" } });
    expect(item.value).toBeNull();
    expect(item.reason).toBe("請在「樹脂」填分子量");
    expect(cellText(item).word).toBe("缺值");
  });

  it("配方物性：溶液黏度排在「溶液與塗佈」的第一列，在純溶劑黏度之前", () => {
    const solvent = { key: "fvisc-solvent", label: "純溶劑黏度（25 °C）", value: 0.9, unit: "mPa·s", status: "literature" };
    const model = formulaModel([{ place: "solvent-viscosity", item: solvent }, { place: "solution-viscosity", item: solutionItem(ok) }]);
    const rows = model.sections.find((s) => s.id === "solution")?.rows ?? [];
    expect(rows.map((r) => r.key)).toEqual(["fvisc-solution", "fvisc-solvent"]);
  });
});
