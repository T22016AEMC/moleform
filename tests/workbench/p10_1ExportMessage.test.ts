// 任務 P10-1：匯出訊息只屬於匯出當時的那次分析，重新分析後不再顯示。
import { describe, expect, it } from "vitest";
import { visibleExportMessage, type ExportMessage } from "../../src/ui/results/exportFlow";

const saved: ExportMessage = { runId: 3, kind: "info", text: "已匯出：C:\\a.pdf" };

describe("匯出訊息跟著分析編號", () => {
  it("同一次分析：照常顯示", () => expect(visibleExportMessage(saved, 3)).toBe(saved));
  it("重新分析後：不顯示舊訊息", () => expect(visibleExportMessage(saved, 4)).toBeNull());
  it("失敗訊息也一樣", () => expect(visibleExportMessage({ ...saved, kind: "error" }, 4)).toBeNull());
  it("還沒匯出過、結果已清空：沒有訊息", () => {
    expect(visibleExportMessage(null, 3)).toBeNull();
    expect(visibleExportMessage(saved, null)).toBeNull();
  });
});
