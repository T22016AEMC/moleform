// @ts-nocheck 專案沒有安裝 @types/node；本檔要掃描原始碼與方法目錄，所以用 node:fs 等，型別檢查略過（同 tests/methods/p8_20Catalog.test.ts）。
// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號，避免動到黃金檔。
// 任務 P8-21：硬化溫度送進反應分析、反應判定一列的文字與反應細節、「假設反應會進行」說明、熱膨脹用成分採用的 Tg、方法目錄與介面字串沒有「Tg∞」。
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { CrosslinkResult, PairResult } from "../../src/core/crosslink/types";
import { ASSUMED_CURE_PLACES, ASSUMED_LAYER1_PLACES, ASSUMED_REACTION_TEXT, withAssumption } from "../../src/ui/crosslink/assumption";
import { cureTempOf, pairDetailEntries, verdictItem } from "../../src/ui/crosslink/CrosslinkPage";
import { analyzeBody } from "../../src/ui/engine/crosslinkEngine";
import { adoptedTgFromReply, unitRequests } from "../../src/ui/engine/propertyRequests";
import { FORMULA_PLACEMENT } from "../../src/ui/results/layout";

const COMP = { id: "a", name: "A", canonicalSmiles: "CCO", category: "Resin" };

function pair(over: Partial<PairResult> = {}, text = "可能不反應：未加三級胺、咪唑或膦，無催化時約需 230 °C 以上", level: "ok" | "warn" | "confirm" = "warn"): PairResult {
  return {
    ruleId: "epoxy+phenol",
    reactionLabel: "環氧基–酚羥基 開環加成",
    groupAName: "環氧基",
    groupBName: "酚羥基",
    a: { componentId: "a", name: "環氧樹脂", groupId: "ether.epoxide", isPolymer: false, f: 2, perUnit: null, perChain: null },
    b: { componentId: "b", name: "酚醛", groupId: "hydroxyl.phenolic", isPolymer: false, f: 3, perUnit: null, perChain: null },
    self: false,
    kind: "network",
    catalyst: { status: "missing", message: "可用三級胺、咪唑或膦加速，但配方沒有這一類成分", role: "加速", className: "三級胺、咪唑或膦", hits: [], categoryNote: "配方有催化劑類成分，但結構不屬於三級胺、咪唑或膦" },
    temperature: "尚無文獻資料",
    judgement: {
      text,
      level,
      onsetC: 230,
      onsetKind: "uncatalyzed",
      reactionName: "環氧基＋酚羥基",
      catalystRole: "加速",
      catalystClass: "三級胺、咪唑或膦",
      catalystAdded: false,
      catalystHits: [],
      basis: "無催化：DSC 起始溫度",
      source: "某專利 Table 2",
      notes: "加催化劑時的起始溫度未找到",
      reviewStatus: "pending",
      cureTempC: 150,
    },
    ...over,
  };
}

function result(pairs: PairResult[], over: Partial<CrosslinkResult> = {}): CrosslinkResult {
  return {
    modelName: "反應規則表（交聯第 0 層）",
    confidence: "direct",
    verdict: "network",
    ...(pairs.length > 0 ? { reactionJudgement: { text: pairs[0].judgement?.text ?? "", cureTempC: 150, assumed: true } } : {}),
    pairs,
    nonParticipants: [],
    components: [],
    markedAtoms: {},
    markedUnitAtoms: {},
    markedEndAtoms: {},
    warnings: [],
    pendingReview: { rules: [], groups: [] },
    ...over,
  } as CrosslinkResult;
}

describe("硬化溫度送進反應分析", () => {
  it("有溫度才送 cureTempC；沒設定不送", () => {
    expect(analyzeBody([COMP], { a: 46 }, 150).cureTempC).toBe(150);
    expect("cureTempC" in analyzeBody([COMP], { a: 46 })).toBe(false);
    expect("cureTempC" in analyzeBody([COMP], { a: 46 }, null)).toBe(false);
  });
  it("分析設定的硬化溫度：留空或不合規定都視為沒設定", () => {
    expect(cureTempOf("")).toBeNull();
    expect(cureTempOf("  ")).toBeNull();
    expect(cureTempOf("abc")).toBeNull();
    expect(cureTempOf("150")).toBe(150);
    expect(cureTempOf("-300")).toBeNull();
    expect(cureTempOf("5000")).toBeNull();
  });
});

describe("反應判定一列與反應細節", () => {
  it("一列的值是引擎給的一句話；沒有配對也沒有引擎的判定文字時用備用文字（任務 P8-46：不再寫「不會反應」）", () => {
    const item = verdictItem(result([pair()]), {});
    expect(item.value).toBe("可能不反應：未加三級胺、咪唑或膦，無催化時約需 230 °C 以上");
    expect(item.methodId).toBe("reaction.temperature_check");
    expect(item.status).toBe("換算值"); // 狀態點照原本規則，不新增警示色（使用者 2026-12-16）
    const none = verdictItem(result([], { verdict: "none" }), {});
    expect(none.value).toBe("沒有反應配對"); // 舊期望值「不會反應」：只有引擎確認沒有任何反應基團時才寫（見 p8-46.test.ts）
    expect(none.methodId).toBe("reaction.rule_table");
  });
  it("反應細節：每個配對一列，列出判定、起始溫度與代表什麼、出處、備註、催化劑是否已加入", () => {
    const entries = pairDetailEntries(result([pair(), pair({}, "會反應（未加三級胺、咪唑或膦，速度較慢）", "ok")]));
    expect(entries.map((e) => e.place)).toEqual(["rxn-pair", "rxn-pair"]);
    expect(entries.map((e) => e.sub)).toEqual([0, 1]);
    const d = (entries[0].item.details ?? []).filter((x): x is string => typeof x === "string").join("\n");
    expect(d).toContain("判定：可能不反應");
    expect(d).toContain("硬化溫度：150 °C");
    expect(d).toContain("無催化時的起始溫度 230 °C：無催化：DSC 起始溫度");
    expect(d).toContain("起始溫度的出處：某專利 Table 2");
    // 說明面板會濾掉「出處：」開頭的通用行，所以配對的出處不能用這個開頭
    expect((entries[0].item.details ?? []).some((x) => typeof x === "string" && /^(方法|模型|來源|估算方法|公式|出處|誤差)/.test(x))).toBe(false);
    expect(d).toContain("備註：加催化劑時的起始溫度未找到");
    expect(d).toContain("可加速「三級胺、咪唑或膦」；配方沒有這一類成分");
    expect(d).toContain("配方有催化劑類成分，但結構不屬於三級胺、咪唑或膦");
    // 任務 P8-53：不顯示審核狀態與反應規則代號
    expect(d).not.toContain("審核狀態：pending");
    expect(d.includes("反應規則：")).toBe(false);
    expect(FORMULA_PLACEMENT["rxn-pair"].section).toBe("other");
  });
  it("沒有判定資料的配對（自訂規則）不列", () => {
    expect(pairDetailEntries(result([pair({ judgement: undefined })]))).toEqual([]);
  });
});

describe("假設反應會進行", () => {
  const bundle = { formula: [{ place: "gel", item: { key: "gel", label: "凝膠點轉化率", value: 1, details: ["x"] } }, { place: "excess", item: { key: "excess", label: "過量百分比", value: 0 } }] };
  it("只在有配對判為可能不反應或請確認時，凝膠點、交聯密度、網目分子量與固化預測多一行說明", () => {
    const out = withAssumption(bundle, true, ASSUMED_LAYER1_PLACES)!;
    expect(out.formula![0].item.details).toEqual(["x", ASSUMED_REACTION_TEXT]);
    expect(out.formula![1].item.details).toBeUndefined();
    expect(withAssumption(bundle, false, ASSUMED_LAYER1_PLACES)).toBe(bundle);
    expect(ASSUMED_LAYER1_PLACES).toEqual(["gel", "xlink", "mc"]);
    expect(ASSUMED_CURE_PLACES).toEqual(["cure-tg", "cure-conv", "cure-gel", "cure-tg-after", "cure-t95"]);
    expect(withAssumption(null, true, ASSUMED_CURE_PLACES)).toBeNull();
  });
});

describe("熱膨脹（Tg 以下）用成分採用的 Tg", () => {
  const UNIT = "[*:1]CC([*:2])c1ccccc1";
  it("從 /tg/mixing 的回覆取算得出的成分 Tg；缺值的不取", () => {
    const reply = {
      ok: true,
      body: {
        components: [
          { id: "p", status: "ok", tgK: 380.5, tgSourceLabel: "k／Tg 表的值" },
          { id: "q", status: "missing", tgK: null },
          { id: "r", status: "ok", tgK: 0 },
        ],
      },
    };
    expect(adoptedTgFromReply(reply)).toEqual({ p: { tgK: 380.5, label: "k／Tg 表的值" } });
    expect(adoptedTgFromReply({ ok: false })).toEqual({});
    expect(adoptedTgFromReply(undefined)).toEqual({});
  });
  it("有採用值就帶進 /cte；沒有就不帶", () => {
    const cte = (r: ReturnType<typeof unitRequests>) => r.find((x) => x.path === "/cte")!.body;
    expect(cte(unitRequests({ canonicalSmiles: UNIT }, { tgK: 380.5, label: "書的基團加成" }))).toMatchObject({ smiles: UNIT, tgK: 380.5, tgSourceLabel: "書的基團加成" });
    expect("tgK" in cte(unitRequests({ canonicalSmiles: UNIT }))).toBe(false);
    expect("tgK" in cte(unitRequests({ canonicalSmiles: UNIT }, null))).toBe(false);
  });
});

describe("「Tg∞」用語", () => {
  const ROOT = process.cwd();
  it("方法目錄沒有「Tg∞」，並有 reaction.temperature_check", () => {
    const text = readFileSync(join(ROOT, "src", "data", "method_catalog.json"), "utf8");
    expect(text.includes("Tg∞")).toBe(false);
    const cat = JSON.parse(text) as { methods: { id: string; cat: string; ref: string; pm: { source: string; why?: string } }[] };
    const m = cat.methods.find((x) => x.id === "reaction.temperature_check")!;
    expect(m.cat).toBe("reaction");
    expect(m.ref).toBe("各規則見反應溫度資料表");
    expect(m.pm.why).toBe("不適用");
  });
  it("src 的程式字串（不含註解）沒有「Tg∞」；資料表的欄位名稱（CSV 標題）不能改，除外", () => {
    const hits: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const p = join(dir, name);
        if (statSync(p).isDirectory()) {
          if (name !== "data") walk(p);
        } else if (/\.(ts|tsx)$/.test(name)) {
          const code = readFileSync(p, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
          for (const m of code.matchAll(/.*Tg∞.*/g)) {
            if (/^\s*'Tg∞(固定值_K|來源|不確定度_K)',?\s*$/.test(m[0])) continue; // 欄位名稱清單
            if (/addK\(no, 'Tg∞(固定值_K|來源|不確定度_K)',/.test(m[0]) && !/Tg∞.*Tg∞/.test(m[0].replace(/addK\(no, 'Tg∞[^']*',/, ""))) continue; // 欄位名稱作為參數
            hits.push(`${p}: ${m[0].trim()}`);
          }
        }
      }
    };
    walk(join(ROOT, "src"));
    expect(hits).toEqual([]);
  });
});
