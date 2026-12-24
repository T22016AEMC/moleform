// 注意：本檔含 SMILES 與引擎回應樣本，一律使用雙引號。
// 任務 P8-42：D（仍有成分沒算進混合 Tg 時寫「約 X °C 以下」）、F（無結構成分的表面張力梯度寫「未計入」）、請求不帶程式補的欄位到存檔。
import { describe, expect, it } from "vitest";
import type { EngineReply } from "../../src/ui/engine/engineClient";
import { formulationRows } from "../../src/ui/engine/propertyRows";
import { gradientItems } from "../../src/ui/engine/ViscositySurfaceBlocks";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import { cellText } from "../../src/ui/results/explain";
import type { ResultItem } from "../../src/ui/results/ResultList";

const tgReply = (extra: Record<string, unknown>): EngineReply => ({
  ok: true,
  status: 200,
  body: {
    ok: true,
    quantity: { value: 323.85, unit: "K", source: "Fox 混合式", status: "predicted", uncertainty: { value: 12, unit: "K" } },
    status: "complete",
    components: [],
    messages: [],
    componentSources: [],
    ...extra,
  },
});

const mixItem = (extra: Record<string, unknown>): ResultItem => {
  const rows = formulationRows({ tgMixing: tgReply(extra) });
  const items = catalogItems({ components: [], byComponent: {}, formulation: rows, rh: 0.5 });
  const item = (items.thermal ?? []).find((i) => i.key === "mix-tg");
  if (!item) throw new Error("沒有 mix-tg");
  return item;
};

describe("D：未計入的成分", () => {
  it("合計 ≥ 5 wt%：寫「約 X °C 以下」，不顯示 ±，下方小字列出名稱與 wt%", () => {
    const item = mixItem({ belowOnly: true, unaccounted: [{ id: "f", name: "填料", wtPct: 12 }, { id: "g", name: "增塑劑", wtPct: 3.5 }], unaccountedWtPct: 15.5 });
    expect(item.belowOnly).toBe(true);
    expect(item.pm).toBeUndefined();
    expect(cellText(item).text).toBe("約 50.7 °C 以下");
    expect(item.subText).toBe("未計入：填料（12 wt%）、增塑劑（3.5 wt%），實際會更低");
  });

  it("< 5 wt%：照舊（有 ±、沒有小字）", () => {
    const item = mixItem({ belowOnly: false, unaccounted: [{ id: "f", name: "填料", wtPct: 4 }], unaccountedWtPct: 4 });
    expect(item.belowOnly).toBeUndefined();
    expect(item.subText).toBeUndefined();
    expect(cellText(item).text).toMatch(/^50\.7 °C|^51 °C|± /);
    expect(item.pm).toBe("12");
  });

  it("引擎沒有回這些欄位（舊回應）：照舊", () => {
    const item = mixItem({});
    expect(item.belowOnly).toBeUndefined();
    expect(cellText(item).text).not.toContain("以下");
  });
});

describe("F：無結構成分的表面張力梯度", () => {
  const grad = (x: unknown) => gradientItems(x as Parameters<typeof gradientItems>[0]);
  const ok = {
    status: "ok",
    reason: null,
    temperatureGradient: { value: -0.105, unit: "mN/m·K", source: "m", status: "predicted", uncertainty: { value: 0.02, basis: "約 20 %" } },
    concentrationGradient: { value: 0.079, unit: "mN/m", source: "m", status: "predicted" },
    skipped: ["填料"],
  };

  it("有數值，說明列出「未計入：名稱」", () => {
    const r = grad(ok);
    expect(r.temperature?.value).toBe(-0.105);
    expect(r.temperature?.details?.some((d) => typeof d === "string" && d.startsWith("未計入：填料"))).toBe(true);
    expect(r.concentration?.details?.some((d) => typeof d === "string" && d.startsWith("未計入：填料"))).toBe(true);
  });

  it("沒有略過的成分：不出現這一行", () => {
    const r = grad({ ...ok, skipped: [] });
    expect(r.temperature?.details?.some((d) => typeof d === "string" && d.startsWith("未計入"))).toBe(false);
  });

  it("全部成分都沒有結構：缺值，原因附未計入的名稱", () => {
    const r = grad({ status: "missing", reason: "全部成分都沒有結構（SMILES）", skipped: ["填料", "填料 2"], temperatureGradient: {}, concentrationGradient: {} });
    expect(r.temperature?.value).toBeNull();
    expect(r.temperature?.reason).toContain("未計入：填料、填料 2");
  });
});
