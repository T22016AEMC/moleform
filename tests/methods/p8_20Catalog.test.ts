// @ts-nocheck 專案沒有安裝 @types/node（其他測試不用 node 內建模組）；本檔要掃描原始碼與檢查 docs/references，所以用 node:fs 等，型別檢查略過。
// 注意：本檔一律使用雙引號（scripts/golden/export-molGraph.ts 會掃描單引號字串）。
// 任務 P8-20：方法目錄（src/data/method_catalog.json）的結構、結果頁每個方法都有目錄 id（卡片測試 10）、
// 目錄指到的 docs/references/ 檔案存在（11）、目錄不含手打的 ± 數字（12）。只檢查程式與資料結構（D17），不檢查化學數值。
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  METHOD_CATEGORIES,
  METHODS,
  errorRow,
  idFor,
  methodName,
  methodOf,
  pmDetail,
  pmLine,
  searchMethods,
  singlePm,
  uncertaintyRows,
} from "../../src/core/methods/catalog";
import { unitRows, formulationRows, type PropertyRow } from "../../src/ui/engine/propertyRows";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { explainItem } from "../../src/ui/results/explain";
import catalogJson from "../../src/data/method_catalog.json";

const ROOT = process.cwd();
const ids = new Set(METHODS.map((m) => m.id));

function walk(dir: string, out: string[] = []): string[] {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, out);
    else if (/\.(ts|tsx)$/.test(e.name)) out.push(p);
  }
  return out;
}

describe("方法目錄的結構", () => {
  it("id 不重複；八類與結果頁相同；方法名稱 20 字以內；每項都有算式、出處、限制", () => {
    expect(ids.size).toBe(METHODS.length);
    expect(METHOD_CATEGORIES.map((c) => c.title)).toEqual(["配方組成", "溶劑與溶解", "熱性質", "反應", "密度與體積", "機械與吸濕", "電性", "分子描述符"]);
    const cats = new Set(METHOD_CATEGORIES.map((c) => c.id));
    for (const m of METHODS) {
      expect(cats.has(m.cat), m.id).toBe(true);
      expect(m.name.length, m.id).toBeGreaterThan(0);
      expect(m.name.length, m.id).toBeLessThanOrEqual(20);
      for (const f of ["formula", "ref", "source", "scope", "prop"] as const) expect(m[f].trim(), `${m.id}.${f}`).not.toBe("");
    }
  });
  it("畫面上會顯示的欄位不出現檔名、決定編號、任務編號（使用者看不懂的內部字眼）", () => {
    for (const m of METHODS) {
      for (const f of ["name", "prop", "formula", "ref", "source", "limit", "scope", "priority"] as const) {
        expect(/\.(csv|json|md|py|ts)\b|docs\/|任務|\bD\d{2}\b|P8-\d+/.test(m[f]), `${m.id}.${f}：${m[f]}`).toBe(false);
      }
    }
  });
  it("引擎的方法代號（物性、method 值、大小）對到目錄，且沒有重複", () => {
    const seen = new Set<string>();
    for (const m of METHODS) {
      for (const e of m.engine ?? []) {
        const k = `${e.p}|${e.k}|${e.size ?? ""}`;
        expect(seen.has(k), k).toBe(false);
        seen.add(k);
        expect(idFor(e.p, e.k, e.size), k).toBe(m.id);
      }
    }
  });
  it("名稱與搜尋：依物性或方法名稱篩選", () => {
    expect(methodName("tg.fox_mix")).toBe("Fox 混合");
    expect(methodName("nope")).toBe("");
    expect(searchMethods("Fox").map((m) => m.id)).toContain("tg.fox_mix");
    expect(searchMethods("玻璃轉移").length).toBeGreaterThan(3);
    expect(searchMethods("").length).toBe(METHODS.length);
    expect(searchMethods("這個字不存在").length).toBe(0);
  });
});

describe("測試 10：結果頁每個「物性×方法」都有目錄 id", () => {
  it("程式裡寫的方法 id 字串都在目錄裡；目錄的每個 id 都有人用（引擎代號或程式碼）", () => {
    const prefixes = new Set(METHODS.map((m) => m.id.split(".")[0]));
    const used = new Set<string>();
    const anywhere = new Set<string>();
    const pattern = /["'`]([a-z][a-z0-9]*)\.([a-z][a-z0-9_]*)["'`]/g;
    for (const file of walk(path.join(ROOT, "src/ui"))) {
      const text = fs.readFileSync(file, "utf8");
      for (const m of text.matchAll(pattern)) {
        anywhere.add(`${m[1]}.${m[2]}`);
        if (prefixes.has(m[1]) && /^[a-z]+\.[a-z0-9_]+$/.test(`${m[1]}.${m[2]}`)) {
          const id = `${m[1]}.${m[2]}`;
          // 像檔名或屬性存取的字串（例如 "result.value"）不算：只看前綴是目錄前綴、且跟在 methodId／withId／id 附近
          const around = text.slice(Math.max(0, m.index! - 120), m.index!);
          if (/(methodId|withId\()[^;\n]*$/.test(around)) used.add(id);
        }
      }
    }
    for (const id of used) expect(ids.has(id), `程式裡的方法 id「${id}」不在目錄`).toBe(true);
    const fromEngine = new Set(METHODS.filter((m) => (m.engine ?? []).length > 0).map((m) => m.id));
    const unused = METHODS.filter((m) => !used.has(m.id) && !anywhere.has(m.id) && !fromEngine.has(m.id)).map((m) => m.id);
    expect(unused, "目錄裡有沒有人用的方法").toEqual([]);
  });

  const q = (value: number | null, unit: string, status: string, methodId?: string) => ({ value, unit, source: "test", status, ...(methodId ? { methodId } : {}) });
  const ok = (body: Record<string, unknown>) => ({ ok: true as const, status: 200, body: { ok: true, ...body } });

  it("聚合物成分：引擎帶 id 的列與固定 id 的列，點開都有方法名稱", () => {
    const replies = {
      "/vw": ok({ quantity: q(60, "cm³/mol", "predicted", "vw.book") }),
      "/tg": ok({ quantity: q(380, "K", "predicted", "tg.book_yg"), method: "book" }),
      "/vm": ok({ quantity: q(100, "cm³/mol", "predicted"), density: q(1.05, "g/cm³", "predicted") }),
      "/cte": ok({ quantities: { rubberyAlpha: q(2e-4, "K⁻¹", "predicted"), glassyAlpha: q(6e-5, "K⁻¹", "predicted"), glassyFromTgAlpha: q(7e-5, "K⁻¹", "predicted") } }),
      "/free-volume": ok({ quantity: q(30, "cm³/mol", "predicted") }),
      "/dielectric": ok({ quantities: { epsilon: q(2.6, "", "predicted", "epsilon.book"), refractiveIndex: q(1.59, "", "predicted", "ri.descriptor") } }),
      "/joback": ok({ quantities: { tb: q(400, "K", "predicted", "tb.joback"), tf: q(300, "K", "predicted", "tm.joback") } }),
      "/tpsa-logp": ok({ quantities: { tpsa: q(0, "Å²", "predicted"), logP: q(2.5, "", "predicted") } }),
    };
    const rows = unitRows(replies, true);
    const items = catalogItems({ components: [{ id: "a", name: "樹脂", polymer: true }], byComponent: { a: rows }, formulation: null, rh: 0.5 });
    const all = Object.values(items).flat();
    const shown = all.filter((i) => i.value !== null);
    expect(shown.length).toBeGreaterThan(8);
    for (const it of shown) {
      expect(it.methodId, `${it.label} 沒有方法 id`).toBeTruthy();
      expect(ids.has(it.methodId as string), `${it.label} 的 id ${it.methodId} 不在目錄`).toBe(true);
      expect(explainItem(it).method, it.label).not.toBe("");
    }
  });

  it("配方（混合）的列：混合 Tg、密度、介電", () => {
    const rows: PropertyRow[] = formulationRows({
      tgMix: ok({ quantity: q(350, "K", "predicted") }),
    } as never);
    const keys = rows.map((r) => r.key);
    expect(keys.length).toBeGreaterThan(0);
    for (const r of rows) if (r.quantity.value !== null) expect(r.methodId, r.key).toBeTruthy();
  });
});

describe("測試 11：目錄指到的 docs/references/ 檔案存在", () => {
  const dir = path.join(ROOT, "docs/references");
  // docs/references/ 的論文與書因著作權不進版本庫（資料夾裡只有說明檔）：沒有任何 PDF（例如 CI）就略過
  const hasPdfs = fs.existsSync(dir) && fs.readdirSync(dir).some((f: string) => f.toLowerCase().endsWith(".pdf"));
  it.skipIf(!hasPdfs)("files 內的檔名都找得到", () => {
    for (const m of METHODS) for (const f of m.files ?? []) expect(fs.existsSync(path.join(dir, f)), `${m.id}：${f}`).toBe(true);
  });
  it("files 只寫檔名（不含路徑），且畫面上不會顯示", () => {
    for (const m of METHODS) for (const f of m.files ?? []) expect(f.includes("/") || f.includes("\\"), `${m.id}：${f}`).toBe(false);
  });
});

describe("測試 12：目錄沒有手打的 ± 數字", () => {
  const SOURCES = new Set(["test_errors", "pka_errors", "propagated", "none"]);
  it("pm 欄只有指向校準結果檔的參照；參照的列都存在", () => {
    for (const m of METHODS) {
      const pm = m.pm as unknown as Record<string, unknown>;
      expect(SOURCES.has(pm.source as string), m.id).toBe(true);
      // pm 物件裡不得出現數字型別的值（± 的數字只能從校準結果檔讀）
      expect(JSON.stringify(pm).match(/:\s*-?\d/), `${m.id} 的 pm 含數字`).toBeNull();
      if (m.pm.source === "test_errors") {
        expect(m.pm.rows.length, m.id).toBeGreaterThan(0);
        for (const ref of m.pm.rows) expect(errorRow(ref), `${m.id}：${ref.t}/${ref.p}/${ref.v}`).toBeDefined();
        expect(uncertaintyRows(m).length, m.id).toBe(m.pm.rows.length);
      }
      if (m.pm.source === "pka_errors") expect(uncertaintyRows(m).length, m.id).toBe(m.pm.methods.length);
      if (m.pm.source === "propagated") for (const from of m.pm.from) expect(ids.has(from), `${m.id} ← ${from}`).toBe(true);
    }
  });
  it("其餘欄位不寫「± 數字」（算式、限制、適用範圍、出處、優先順序）", () => {
    for (const m of METHODS) for (const f of ["formula", "ref", "source", "scope", "priority", "name"] as const) expect(/±\s*[0-9]/.test(m[f]), `${m.id}.${f}`).toBe(false);
    expect(/±\s*[0-9]/.test(JSON.stringify((catalogJson as { note: string }).note))).toBe(false);
  });
  it("顯示的 ± 等於校準結果檔的值（重新校準後自動跟著變）", () => {
    const joback = methodOf("tb.joback");
    expect(joback).toBeDefined();
    const row = errorRow({ t: "joback", p: "tb", v: "joback" });
    expect(row).toBeDefined();
    expect(singlePm("tb.joback")).toBe(Number(row?.["平均絕對誤差"]));
    expect(pmLine(joback!)).toBe(`± ${Number(Number(row?.["平均絕對誤差"]).toPrecision(3))} K`);
    expect(pmDetail(joback!)[0]).toContain("依 ");
  });
});
