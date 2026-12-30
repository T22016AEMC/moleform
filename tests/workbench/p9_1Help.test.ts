// 任務 P9-1：使用說明頁（照附錄 A 原文）、示範配方與「第一次使用？」那一行、第三方授權載入。
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DEMO_NAME, demoFormulation, demoSettings, showFirstRunHint } from "../../src/ui/help/demo";
import { HelpPage, NOTICES_MISSING_TEXT, NOTICES_URL, loadNotices } from "../../src/ui/help/HelpPage";
import { settingsFromSaved } from "../../src/ui/results/analysis";
import cardRaw from "../../docs/tasks/P9-1-release-1.0.md?raw";

const card = cardRaw.replace(/\r\n/g, "\n");
const appendixA = card.slice(card.indexOf("## 附錄 A：使用說明全文"), card.indexOf("## 附錄 B"));

/** 頁面文字（去標籤、還原字元實體、空白合併） */
const pageText = (html: string) =>
  html
    .replace(/<[^>]+>/g, "\n")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">");

const P9_1_OLD_LINE = "環氧加 DETA、TETA 這類同時有一級胺和二級胺的硬化劑，以及環氧加酸酐：凝膠點和完全固化 Tg 算不出來。";
const P10_1_NEW_LINES = ["環氧加酸酐：凝膠點和完全固化 Tg 算不出來。", "環氧同時加兩類硬化劑，例如脂肪胺加芳香胺、胺加酚：凝膠點和完全固化 Tg 算不出來。"];

/** 附錄 A 的每一行 → 去掉 markdown 記號後的純文字 */
const appendixLines = appendixA
  .split("\n")
  .slice(1)
  .map((l: string) => l.replace(/^#{1,6}\s+/, "").replace(/^- /, "").replace(/^\d+\.\s+/, "").replace(/\*\*/g, "").replace(/`/g, "").trim())
  .filter((l: string) => l !== "" && l !== "---")
  // 任務 P10-1：DETA、TETA 已能計算，這一條改寫成下面兩條（舊任務卡不改）
  .flatMap((l: string) => (l === P9_1_OLD_LINE ? P10_1_NEW_LINES : [l]));

describe("使用說明頁照附錄 A 原文", () => {
  const html = renderToStaticMarkup(createElement(HelpPage));
  const text = pageText(html);

  it("附錄 A 的每一行文字都原樣出現在頁面上（不增刪改寫）", () => {
    expect(appendixLines.length).toBeGreaterThan(30);
    for (const line of appendixLines) {
      // 一行裡有 <strong>、<code> 分段時，頁面文字被換行切開；逐段比對
      const compact = text.replace(/\n+/g, "");
      expect(compact, line).toContain(line.replace(/\s+/g, " "));
    }
  });
  it("任務 P10-1：DETA、TETA 不再列在「目前算不出來的」", () => {
    expect(appendixLines).toEqual(expect.arrayContaining(P10_1_NEW_LINES));
    expect(text).not.toContain("DETA");
  });
  it("小標題用 h3、步驟用編號清單、全部展開（沒有 details）", () => {
    for (const h of ["這個程式做什麼", "五分鐘上手", "怎麼輸入自己的配方", "怎麼看結果", "比較與優化", "匯出和備份", "目前算不出來的", "遇到問題"]) expect(html).toContain(`<h3>${h}</h3>`);
    expect(html).toContain("<h2");
    expect(html).toMatch(/<ol>(<li>.*?<\/li>){6}<\/ol>/);
    expect(html).not.toContain("<details");
  });
  it("最下方有「關於 MoleForm」：版本、建置時間、提交編號、RDKit 版本、引擎授權路徑、第三方授權按鈕", () => {
    expect(html).toContain("關於 MoleForm");
    for (const s of ["版本", "建置時間", "提交編號", "RDKit 版本", "resources\\engine\\THIRD-PARTY-LICENSES-ENGINE.txt", "第三方授權"]) expect(text).toContain(s);
    expect(html.indexOf("關於 MoleForm")).toBeGreaterThan(html.indexOf("遇到問題"));
  });
});

describe("第三方授權檔只在按了才載入；失敗寫「找不到授權檔」", () => {
  it("成功回傳全文", async () => {
    expect(await loadNotices(async () => ({ ok: true, text: async () => "OpenChemLib\nBSD" }))).toBe("OpenChemLib\nBSD");
  });
  it("找不到（404）、空檔、網路錯誤、被 SPA 換成首頁 → null", async () => {
    expect(await loadNotices(async () => ({ ok: false, text: async () => "" }))).toBeNull();
    expect(await loadNotices(async () => ({ ok: true, text: async () => "  " }))).toBeNull();
    expect(await loadNotices(async () => ({ ok: true, text: async () => "<!doctype html><html></html>" }))).toBeNull();
    expect(
      await loadNotices(async () => {
        throw new Error("net");
      }),
    ).toBeNull();
    expect(NOTICES_MISSING_TEXT).toBe("找不到授權檔");
    expect(NOTICES_URL.endsWith("THIRD-PARTY-NOTICES.txt")).toBe(true);
  });
  it("頁面一打開不載入授權全文", () => {
    expect(renderToStaticMarkup(createElement(HelpPage))).not.toContain("help-notices");
  });
});

describe("示範配方與「第一次使用？」", () => {
  it("只在固體區與溶劑區都沒有成分時出現", () => {
    expect(showFirstRunHint(0, 0)).toBe(true);
    expect(showFirstRunHint(1, 0)).toBe(false);
    expect(showFirstRunHint(0, 1)).toBe(false);
    expect(showFirstRunHint(2, 3)).toBe(false);
  });
  it("示範配方＝配方①：DGEBA 60 g、苯酚酚醛（Mn 700）40 g、MEK 50 g，名稱「示範：環氧酚醛」", () => {
    const f = demoFormulation();
    expect(DEMO_NAME).toBe("示範：環氧酚醛");
    expect(f.name).toBe("示範：環氧酚醛");
    expect(f.solid.unit).toBe("g");
    expect(f.solid.components.map((c) => [c.name, c.amount])).toEqual([["DGEBA", 60], ["苯酚酚醛（Mn 700）", 40]]);
    expect(f.solid.components[1].polymer?.mnInput).toBe(700);
    expect(f.liquid.components.map((c) => [c.name, c.amount])).toEqual([["MEK", 50]]);
  });
  it("硬化溫度 150 °C、硬化時間 3600 秒", () => {
    const s = settingsFromSaved(demoSettings());
    expect(s.cureTempText).toBe("150");
    expect(s.cureTimeSecText).toBe("3600");
  });
});
