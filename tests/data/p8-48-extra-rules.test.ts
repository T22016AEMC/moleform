// @ts-nocheck 讀檔用 node:fs（專案沒有裝 @types/node；沿用 p8-46.test.ts 的做法）。
// 任務 P8-48：src/data/reaction_rules_extra.csv（環氧＋羧酸、丙烯酸＋熱／光起始劑）用現有的規則測試方式驗證：
// 格式與出處欄位（validateReactionRules）、反應 SMARTS 能解析、should_react／should_not_react 在 RDKit.js 的結果（checkReactionSmarts）。
// 只確認「程式照規則運作」，不判斷化學正確性（D17）。本檔一律使用雙引號，避免 scripts/golden/export-molGraph.ts 掃描到單引號 SMILES。
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { checkReactionSmarts } from "../../src/core/data/chemcheck";
import { bundledTexts, loadTables } from "../../src/core/data/load";
import { readReactionRules } from "../../src/core/data/readers";
import { validateReactionRules } from "../../src/core/data/validate";
import { getRDKit } from "../../src/core/rdkit/loader";
import { describeIssues } from "./helpers";

const here = dirname(fileURLToPath(import.meta.url));
const text = readFileSync(join(here, "..", "..", "src", "data", "reaction_rules_extra.csv"), "utf8");

describe("src/data/reaction_rules_extra.csv", () => {
  it("標題列與 reaction_rules.csv 相同，五列都是 pending（P8-49 加了兩條甘脲規則）", () => {
    const t = readReactionRules(text);
    expect(describeIssues(t.issues)).toEqual([]);
    expect(t.rows.map((r) => r.id)).toEqual(["epoxy+carboxylic", "acrylic.acid+initiator.thermal", "acrylic.acid+initiator.photo", "glycoluril+hydroxyl.phenolic", "glycoluril+hydroxyl.alcohol"]);
    expect(t.rows.every((r) => r.review_status === "pending")).toBe(true);
    expect(text.split("\n")[0].replace("\ufeff", "")).toBe(bundledTexts.reactionRules.split("\n")[0].replace("\ufeff", "").replace("\r", ""));
  });

  it("格式與出處欄位通過檢查（官能基 id 含由 motif 併入的 acid.carboxylic、acrylic.acid、nalkoxymethyl.amide）", () => {
    const { tables } = loadTables(bundledTexts);
    const ids = new Set([...tables.functionalGroups.rows.map((r) => r.id), "acid.carboxylic", "acrylic.acid", "nalkoxymethyl.amide"]);
    const t = readReactionRules(text);
    expect(describeIssues(validateReactionRules(t, ids, "reaction_rules_extra.csv"))).toEqual([]);
  });

  it("反應 SMARTS 能解析，should_react 都有產物、should_not_react 都沒有", async () => {
    const RDKit = await getRDKit();
    const t = readReactionRules(text);
    expect(describeIssues(checkReactionSmarts(RDKit, t, "reaction_rules_extra.csv"))).toEqual([]);
    for (const r of t.rows) {
      expect(r.should_react.length).toBeGreaterThanOrEqual(2);
      expect(r.should_not_react.length).toBeGreaterThanOrEqual(2);
    }
  });

  it("reaction_rules.csv 沒有被動到（55 列、第一列是環氧＋酚）", () => {
    const { tables } = loadTables(bundledTexts);
    expect(tables.reactionRules.rows).toHaveLength(55);
    expect(tables.reactionRules.rows.some((r) => r.id.startsWith("epoxy+carboxylic") || r.id.startsWith("acrylic.acid"))).toBe(false);
  });
});
