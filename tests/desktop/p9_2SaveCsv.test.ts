// 任務 P9-2：主程式端的匯出 CSV 處理（來源檢查、檔名清理、內容檢查、取消、占用、單一處理、位元組）。dialog、fs 都用假的。
import { describe, expect, it, vi } from "vitest";
import { CSV_MAX_BYTES, TOO_LARGE_MESSAGE, UNTRUSTED_MESSAGE, cleanFileName, createSaveCsvHandler, createSavePdfHandler } from "../../desktop/report-export.cjs";
import { reportToCsv } from "../../src/ui/results/report";

const trusted = () => true;
const makeEvent = () => ({ sender: { printToPDF: vi.fn(async () => new Uint8Array([37, 80, 68, 70])) } });
const picked = (filePath = "C:\\Users\\某人\\Documents\\報告.csv") => ({ canceled: false, filePath });

describe("匯出 CSV（主程式）", () => {
  it("成功：回傳實際存檔的檔名（不含路徑）；篩選為 CSV；預設檔名補 .csv", async () => {
    const writeFile = vi.fn(async (_p: string, _d: Uint8Array) => undefined);
    const showSaveDialog = vi.fn(async (..._a: unknown[]) => picked());
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile } });
    const r = await handler(makeEvent(), "MoleForm_x_20261229-1530.csv", "a,b\r\n");
    expect(r).toEqual({ status: "saved", fileName: "報告.csv" });
    expect(JSON.stringify(r)).not.toContain("Users");
    expect(writeFile.mock.calls[0][0]).toBe("C:\\Users\\某人\\Documents\\報告.csv");
    const options = showSaveDialog.mock.calls[0][0] as { filters: { extensions: string[] }[]; defaultPath: string };
    expect(options.filters[0].extensions).toEqual(["csv"]);
    expect(options.defaultPath).toBe("MoleForm_x_20261229-1530.csv");
  });

  it("寫出的位元組：UTF-8、開頭只有一個 BOM、CRLF 原樣", async () => {
    const writeFile = vi.fn(async (_p: string, _d: Uint8Array) => undefined);
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => picked() }, fs: { writeFile } });
    const csv = reportToCsv({
      title: "T", formulationName: "配方①", analyzedAt: "x", version: "1.0.0", conditions: [], composition: [], properties: [], missingLine: "", details: [],
    } as never);
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    await handler(makeEvent(), "a.csv", csv);
    const bytes = [...writeFile.mock.calls[0][1]];
    expect(bytes).toEqual([...new TextEncoder().encode(csv)]);
    expect(bytes.slice(0, 3)).toEqual([0xef, 0xbb, 0xbf]);
    expect(bytes.slice(3, 6)).not.toEqual([0xef, 0xbb, 0xbf]);
    expect(bytes).toContain(0x0d);
    // 沒有單獨的 LF
    expect(new TextDecoder().decode(new Uint8Array(bytes)).replace(/\r\n/g, "").includes("\n")).toBe(false);
  });

  it("沒有 BOM 的文字也不會被補上（BOM 只由產生 CSV 的函式放）", async () => {
    const writeFile = vi.fn(async (_p: string, _d: Uint8Array) => undefined);
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => picked() }, fs: { writeFile } });
    await handler(makeEvent(), "a.csv", "中文,b\r\n");
    expect([...writeFile.mock.calls[0][1]]).toEqual([...new TextEncoder().encode("中文,b\r\n")]);
  });

  it("取消：回傳 canceled，不寫檔", async () => {
    const writeFile = vi.fn();
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => ({ canceled: true }) }, fs: { writeFile } });
    expect(await handler(makeEvent(), "a.csv", "x")).toEqual({ status: "canceled" });
    expect(writeFile).not.toHaveBeenCalled();
  });

  it("檔案被占用：和 PDF 相同的訊息，之後還能再匯出", async () => {
    let n = 0;
    const writeFile = vi.fn(async () => {
      n += 1;
      if (n === 1) throw Object.assign(new Error("busy"), { code: "EBUSY" });
    });
    const dialog = { showSaveDialog: async () => picked("D:\\x.csv") };
    const csv = createSaveCsvHandler({ isTrustedSender: trusted, dialog, fs: { writeFile } });
    const pdfOnBusy = createSavePdfHandler({
      isTrustedSender: trusted,
      dialog: { showSaveDialog: async () => picked("D:\\x.pdf") },
      fs: { writeFile: async () => { throw Object.assign(new Error("busy"), { code: "EBUSY" }); } },
    });
    const r = await csv(makeEvent(), "a.csv", "x");
    expect(r).toEqual({ status: "failed", message: "檔案正在被其他程式使用，請關閉後再試" });
    expect(r).toEqual(await pdfOnBusy(makeEvent(), "a.pdf"));
    expect((await csv(makeEvent(), "a.csv", "x")).status).toBe("saved");
  });

  it("太大：超過 20 MB（UTF-8 位元組）回傳 failed「檔案太大，無法匯出」，不跳存檔視窗；剛好 20 MB 可以", async () => {
    const showSaveDialog = vi.fn(async (..._a: unknown[]) => picked());
    const writeFile = vi.fn(async (_p: string, _d: Uint8Array) => undefined);
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile } });
    expect(CSV_MAX_BYTES).toBe(20 * 1024 * 1024);
    expect(await handler(makeEvent(), "a.csv", "x".repeat(CSV_MAX_BYTES + 1))).toEqual({ status: "failed", message: "檔案太大，無法匯出" });
    expect(TOO_LARGE_MESSAGE).toBe("檔案太大，無法匯出");
    // 字元數沒超過、位元組超過（每個中文字 3 位元組）
    expect((await handler(makeEvent(), "a.csv", "中".repeat(Math.floor(CSV_MAX_BYTES / 3) + 1))).status).toBe("failed");
    expect(showSaveDialog).not.toHaveBeenCalled();
    expect((await handler(makeEvent(), "a.csv", "x".repeat(CSV_MAX_BYTES))).status).toBe("saved");
    expect(writeFile).toHaveBeenCalledTimes(1);
  });

  it("內容不是字串 → failed，不跳存檔視窗", async () => {
    const showSaveDialog = vi.fn(async (..._a: unknown[]) => picked());
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile: async () => undefined } });
    for (const v of [undefined, null, 5, {}, ["a"], new Uint8Array([1])]) {
      const r = await handler(makeEvent(), "a.csv", v);
      expect(r.status).toBe("failed");
    }
    expect(showSaveDialog).not.toHaveBeenCalled();
  });

  it("不受信任的來源：被拒絕，不跳存檔視窗也不寫檔", async () => {
    const showSaveDialog = vi.fn(async (..._a: unknown[]) => picked());
    const writeFile = vi.fn();
    const handler = createSaveCsvHandler({ isTrustedSender: () => false, dialog: { showSaveDialog }, fs: { writeFile } });
    expect(await handler(makeEvent(), "a.csv", "x")).toEqual({ status: "failed", message: UNTRUSTED_MESSAGE });
    expect(showSaveDialog).not.toHaveBeenCalled();
    expect(writeFile).not.toHaveBeenCalled();
  });

  it("檔名不是字串 → failed；檔名清理與 PDF 相同（副檔名 csv）", async () => {
    const handler = createSaveCsvHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => picked() }, fs: { writeFile: async () => undefined } });
    expect((await handler(makeEvent(), 5, "x")).status).toBe("failed");
    expect(cleanFileName("C:\\x\\A:B*C?.csv", "csv")).toBe("A_B_C_.csv");
    expect(cleanFileName("a/b/c", "csv")).toBe("c.csv");
    expect(cleanFileName("   ", "csv")).toBe("MoleForm_未命名配方.csv");
    expect(cleanFileName("x.pdf", "csv")).toBe("x.pdf.csv");
    expect(cleanFileName("x.PDF")).toBe("x.pdf");
  });

  it("同一時間只處理一個；與 PDF 共用鎖時，另一種匯出也被擋下", async () => {
    let release: (v: { canceled: boolean; filePath?: string }) => void = () => undefined;
    const showSaveDialog = vi.fn(() => new Promise<{ canceled: boolean; filePath?: string }>((resolve) => (release = resolve)));
    const lock = { busy: false };
    const deps = { isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile: async () => undefined }, lock };
    const csv = createSaveCsvHandler(deps);
    const pdf = createSavePdfHandler(deps);
    const first = csv(makeEvent(), "a.csv", "x");
    expect((await csv(makeEvent(), "b.csv", "y")).status).toBe("failed");
    expect((await pdf(makeEvent(), "b.pdf")).status).toBe("failed");
    expect(showSaveDialog).toHaveBeenCalledTimes(1);
    release({ canceled: true });
    expect(await first).toEqual({ status: "canceled" });
    expect(lock.busy).toBe(false);
  });
});
