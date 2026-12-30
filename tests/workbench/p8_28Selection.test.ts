// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 任務 P8-28 第 1～4 點：「要算哪些」改條列——類別列三態、整組切換；存檔格式（deselected）、相依規則、舊配方讀檔不變。
import { describe, expect, it } from "vitest";
import { CATEGORIES } from "../../src/ui/results/vocabulary";
import { allIds, categoryState, deselectedFromSaved, itemsOf, neededItems, SELECTION_ITEMS, setItem, toggleCategory } from "../../src/ui/results/selection";

describe("條列結構：8 個類別列、27 個單項全部攤開", () => {
  it("八類各有單項，合計 27 項", () => {
    expect(CATEGORIES).toHaveLength(8);
    expect(SELECTION_ITEMS).toHaveLength(27); // 任務 P8-41：新增「表面張力梯度」；任務 P11-1：新增「塗佈預測」
    expect(CATEGORIES.reduce((n, c) => n + itemsOf(c.id).length, 0)).toBe(27);
    for (const c of CATEGORIES) expect(itemsOf(c.id).length).toBeGreaterThan(0);
  });
});

describe("類別列的三態與整組切換", () => {
  const thermal = itemsOf("thermal").map((i) => i.id);

  it("全勾＝all、全不勾＝none、其餘＝partial", () => {
    expect(categoryState([], "thermal")).toMatchObject({ state: "all", on: thermal.length, total: thermal.length });
    expect(categoryState(thermal, "thermal")).toMatchObject({ state: "none", on: 0 });
    expect(categoryState([thermal[0]], "thermal")).toMatchObject({ state: "partial", on: thermal.length - 1 });
  });

  it("勾類別列＝整組切換：全勾時整組取消、部分或全不勾時整組勾起來", () => {
    const off = toggleCategory([], "thermal");
    expect(off).toEqual(thermal);
    expect(toggleCategory(off, "thermal")).toEqual([]);
    expect(toggleCategory([thermal[1]], "thermal")).toEqual([]); // 部分 → 整組勾起來
  });

  it("切換類別列不動其他類別的勾選", () => {
    const other = itemsOf("density")[0].id;
    expect(toggleCategory([other], "thermal")).toEqual(SELECTION_ITEMS.map((i) => i.id).filter((id) => id === other || thermal.includes(id)));
    expect(categoryState(toggleCategory([other], "thermal"), "density").state).toBe("partial");
  });

  it("單項切換後類別列顯示部分狀態；回到全勾後是全勾", () => {
    const one = setItem([], thermal[0], false);
    expect(one).toEqual([thermal[0]]);
    expect(categoryState(one, "thermal").state).toBe("partial");
    expect(categoryState(setItem(one, thermal[0], true), "thermal").state).toBe("all");
  });

  it("全選、全不選與類別列結果一致", () => {
    expect(allIds()).toHaveLength(27);
    for (const c of CATEGORIES) expect(categoryState(allIds(), c.id).state).toBe("none");
  });
});

describe("存檔格式、相依規則、舊配方讀檔不變", () => {
  it("存的是沒勾的項目 id（依項目順序）；未知 id 讀檔時略過", () => {
    const saved = toggleCategory(toggleCategory([], "thermal"), "density");
    expect(saved.every((id) => SELECTION_ITEMS.some((i) => i.id === id))).toBe(true);
    expect(deselectedFromSaved([...saved, "no.such.item"])).toEqual(saved);
  });

  it("舊配方沒有這個欄位或格式不合 → 全勾", () => {
    expect(deselectedFromSaved(undefined)).toEqual([]);
    expect(deselectedFromSaved("x")).toEqual([]);
  });

  it("相依規則照舊：只勾固化時，Tg 與密度也要算", () => {
    const only = allIds().filter((id) => id !== "reaction.cure");
    const need = neededItems(only);
    expect(need.has("reaction.cure")).toBe(true);
    expect(need.has("thermal.tg")).toBe(true);
    expect(need.has("density.density")).toBe(true);
    expect(need.has("electrical.epsilon")).toBe(false);
  });
});
