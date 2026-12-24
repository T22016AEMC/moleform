// @ts-nocheck 沿用 p8-21.test.ts 的做法（結果物件用部分欄位組裝）。本檔一律使用雙引號，避免 scripts/golden/export-molGraph.ts 掃描到單引號 SMILES。
// 任務 P8-46：反應判定一列、優化頁「問題提示」與畫面用字在「沒有配對」「缺搭配成分」「尚未支援的反應基團」「真的沒有反應基團」時的呈現。
// 判定文字本身由引擎產生（engine/tests/test_p8_46.py 檢查）；這裡只檢查介面照引擎的文字顯示、不自己改寫，且「不會反應」只在第 3 種出現。
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { CrosslinkResult } from "../../src/core/crosslink/types";
import { MOTIF_LEGEND, verdictItem } from "../../src/ui/crosslink/CrosslinkPage";
import { analyzeBody, crosslinkComponentsOf } from "../../src/ui/engine/crosslinkEngine";
import { evaluateRules as buildSuggestions } from "../../src/ui/optimize/suggestions";
import { NO_REACTION_TEXT } from "../../src/ui/results/vocabulary";

function base(text: string, unpaired: object, over: Partial<CrosslinkResult> = {}): CrosslinkResult {
  return {
    modelName: "反應規則表（交聯第 0 層）",
    confidence: "direct",
    verdict: "none",
    reactionJudgement: { text, cureTempC: null, assumed: false, unpaired },
    pairs: [],
    nonParticipants: [],
    components: [],
    markedAtoms: {},
    markedUnitAtoms: {},
    markedEndAtoms: {},
    warnings: [],
    pendingReview: { rules: [], groups: [] },
    reactiveMotifs: [],
    ...over,
  } as CrosslinkResult;
}

const MISSING = { componentId: "a", componentName: "DCPA", groupId: "acrylate", groupName: "丙烯酸酯基", needs: "自由基起始劑（熱或光）", tag: "radical", clause: "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）", item: "x" };

describe("反應判定一列（沒有配對）", () => {
  it("值照引擎的判定文字；說明列出引擎的提醒；方法是反應規則表", () => {
    const text = "缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）；有尚未支援的反應基團：環內雙鍵（DCPA）";
    const item = verdictItem(base(text, { kind: "missing_partner", missing: [MISSING], unsupported: [], notes: ["DCPA：環內雙鍵——高溫、氧氣或自由基可能使它進一步交聯；程式還沒有這個反應的規則，沒有計入凝膠與網路。"] }), {});
    expect(item.value).toBe(text);
    expect(item.value).not.toContain("不會反應");
    expect(item.methodId).toBe("reaction.rule_table");
    const d = (item.details ?? []).filter((x) => typeof x === "string").join("\n");
    expect(d).toContain("沒有計入凝膠與網路");
    expect(d).not.toContain("不會反應");
    expect(d).not.toContain("沒有會發生的反應");
  });
  it("真的沒有反應基團：引擎寫「沒有反應基團，不會反應」，介面照寫", () => {
    const item = verdictItem(base("沒有反應基團，不會反應", { kind: "none", missing: [], unsupported: [], notes: [] }), {});
    expect(item.value).toBe("沒有反應基團，不會反應");
  });
  it("優化頁的建議交給 meta：只有「缺少搭配成分」那一種進去", () => {
    const withClause = { ...MISSING, clause: "配方有光起始劑（醯基膦氧），但程式還沒支援這種起始劑", needs: "x2", groupName: "環氧基" };
    const item = verdictItem(base("t", { kind: "missing_partner", missing: [MISSING, withClause], unsupported: [], notes: [] }), {});
    const parsed = JSON.parse(String(item.meta.missingPartners));
    expect(parsed.map((m) => m.group)).toEqual(["丙烯酸酯基"]);
    expect(item.meta.unpairedKind).toBe("missing_partner");
  });
  it("反應位置圖的圖說說明淡色標記", () => {
    expect(MOTIF_LEGEND).toContain("淡色標記");
    expect(MOTIF_LEGEND).toContain("尚未計入");
  });
});

describe("優化頁「問題提示」A1：缺搭配成分", () => {
  const input = (verdict) => ({ formula: [{ place: "verdict", item: verdict }], detail: [], conversionText: "", cureTempText: "", solidIds: new Set() });
  it("給建議「加入{搭配}」；同一個搭配已有建議時不重複", () => {
    const item = verdictItem(base("缺少搭配成分：丙烯酸酯基需要自由基起始劑（熱或光）", { kind: "missing_partner", missing: [MISSING], unsupported: [], notes: [] }), {});
    const s = buildSuggestions(input(item)).filter((x) => x.rule === "A1");
    expect(s).toHaveLength(1);
    expect(s[0].advice).toBe("加入自由基起始劑（熱或光）");
    expect(s[0].problem).toContain("丙烯酸酯基");
  });
  it("「配方有…但程式還沒支援」「真的沒有反應基團」不建議", () => {
    const item = verdictItem(base("沒有反應基團，不會反應", { kind: "none", missing: [], unsupported: [], notes: [] }), {});
    expect(buildSuggestions(input(item)).filter((x) => x.rule === "A1")).toEqual([]);
  });
});

describe("用字", () => {
  it("沒有可計算配對的說明不再說「沒有會發生的反應」", () => {
    expect(NO_REACTION_TEXT).toBe("配方中沒有可計算的反應配對");
  });
  it("Liquid 區的成分送進引擎時帶 liquid（引擎不檢查它的尚未計入反應基團）", () => {
    const f = {
      solid: { components: [{ id: "s", name: "固", canonicalSmiles: "C=CC(=O)O", category: "Resin" }] },
      liquid: { components: [{ id: "l", name: "液", canonicalSmiles: "O=C1OCCO1", category: "Solvent" }] },
    };
    const comps = crosslinkComponentsOf(f);
    expect(comps.map((c) => [c.id, c.liquid === true])).toEqual([["s", false], ["l", true]]);
    const body = analyzeBody(comps, {});
    expect(body.components.map((c) => c.liquid ?? false)).toEqual([false, true]);
  });
  it("src 裡沒有任何寫死的「不會反應」「沒有會發生的反應」（只由引擎的判定文字顯示）", () => {
    const hits = [];
    const walk = (dir) => {
      for (const n of readdirSync(dir)) {
        const p = join(dir, n);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.(ts|tsx)$/.test(n)) {
          const text = readFileSync(p, "utf8");
          // 只看會顯示在畫面上的字串：略過註解行
          for (const line of text.split("\n")) {
            if (/^\s*(\/\/|\*|\/\*)/.test(line)) continue;
            // 行尾註解不算；「可能不會反應」是某個配對判為「可能不反應」時的優化頁問題提示，不是「不會反應」的結論
            const code = line.replace(/\s\/\/.*$/, "").replace(/可能不會反應/g, "");
            if (code.includes("不會反應") || code.includes("沒有會發生的反應")) hits.push(`${p.replace(/\\/g, "/").replace(/^.*\/src\//, "src/")}: ${line.trim()}`);
          }
        }
      }
    };
    walk("src");
    expect(hits).toEqual([]);
  });
});
