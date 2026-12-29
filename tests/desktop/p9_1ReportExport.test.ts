// 任務 P9-1：主程式的匯出 PDF 處理（檔名清理、狀態回傳、單一處理、來源檢查）。dialog、fs、printToPDF 都用假的。
import { describe, expect, it, vi } from "vitest";
import { BUSY_MESSAGE, PDF_OPTIONS, UNTRUSTED_MESSAGE, cleanFileName, createSavePdfHandler, failureMessage } from "../../desktop/report-export.cjs";

const trusted = () => true;
const makeEvent = (pdf: () => Promise<Uint8Array> = async () => new Uint8Array([37, 80, 68, 70])) => ({ sender: { printToPDF: vi.fn(pdf) } });

describe("主程式端的檔名清理", () => {
  it("只取檔名部分，不接受路徑", () => {
    expect(cleanFileName("C:\\Windows\\System32\\evil.pdf")).toBe("evil.pdf");
    expect(cleanFileName("../../x/y.pdf")).toBe("y.pdf");
    expect(cleanFileName("a/b/c")).toBe("c.pdf");
  });
  it("非法字元換成底線、去結尾的點與空白、補 .pdf", () => {
    expect(cleanFileName("A:B*C?.pdf")).toBe("A_B_C_.pdf");
    expect(cleanFileName("MoleForm_配方 . ")).toBe("MoleForm_配方.pdf");
    expect(cleanFileName("a\u0001b")).toBe("a_b.pdf");
  });
  it("空白或只剩點 → 備用名稱；超長截斷", () => {
    expect(cleanFileName("   ")).toBe("MoleForm_未命名配方.pdf");
    expect(cleanFileName("...")).toBe("MoleForm_未命名配方.pdf");
    expect((cleanFileName("x".repeat(500)) as string).length).toBeLessThanOrEqual(124);
  });
  it("不是字串 → null", () => {
    for (const v of [undefined, null, 5, {}, ["a"]]) expect(cleanFileName(v)).toBeNull();
  });
});

describe("存檔流程與狀態回傳", () => {
  it("成功：回傳 saved 與檔名（不含路徑），用 A4、含背景、頁尾頁碼、指定邊界輸出", async () => {
    const writeFile = vi.fn(async () => undefined);
    const showSaveDialog = vi.fn(async (..._args: unknown[]) => ({ canceled: false, filePath: "C:\\Users\\某人\\Documents\\報告.pdf" }));
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile } });
    const ev = makeEvent();
    const r = await handler(ev, "MoleForm_x_20261229-1530.pdf");
    expect(r).toEqual({ status: "saved", fileName: "報告.pdf" });
    expect(JSON.stringify(r)).not.toContain("Users");
    expect(writeFile).toHaveBeenCalledWith("C:\\Users\\某人\\Documents\\報告.pdf", expect.any(Uint8Array));
    expect(ev.sender.printToPDF).toHaveBeenCalledWith(PDF_OPTIONS);
    expect(PDF_OPTIONS.pageSize).toBe("A4");
    expect(PDF_OPTIONS.printBackground).toBe(true);
    expect(PDF_OPTIONS.displayHeaderFooter).toBe(true);
    expect(PDF_OPTIONS.footerTemplate).toContain("pageNumber");
    expect(PDF_OPTIONS.footerTemplate).toContain("totalPages");
    expect(PDF_OPTIONS.footerTemplate).toContain("第");
    expect(PDF_OPTIONS.margins).toEqual({ top: 0.5, bottom: 0.6, left: 0.5, right: 0.5 });
    const options = showSaveDialog.mock.calls[0][0] as { filters: { extensions: string[] }[]; defaultPath: string };
    expect(options.filters[0].extensions).toEqual(["pdf"]);
    expect(options.defaultPath).toBe("MoleForm_x_20261229-1530.pdf");
  });

  it("取消：回傳 canceled，不輸出也不寫檔", async () => {
    const writeFile = vi.fn();
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => ({ canceled: true }) }, fs: { writeFile } });
    const ev = makeEvent();
    expect(await handler(ev, "a.pdf")).toEqual({ status: "canceled" });
    expect(ev.sender.printToPDF).not.toHaveBeenCalled();
    expect(writeFile).not.toHaveBeenCalled();
  });

  it("檔案被占用（EBUSY、EPERM）：failed 與指定的訊息，之後還能再匯出", async () => {
    let n = 0;
    const writeFile = vi.fn(async () => {
      n += 1;
      if (n === 1) throw Object.assign(new Error("busy"), { code: "EBUSY" });
      if (n === 2) throw Object.assign(new Error("perm"), { code: "EPERM" });
    });
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => ({ canceled: false, filePath: "D:\\x.pdf" }) }, fs: { writeFile } });
    for (let i = 0; i < 2; i++) {
      const r = await handler(makeEvent(), "a.pdf");
      expect(r).toEqual({ status: "failed", message: "檔案正在被其他程式使用，請關閉後再試" });
    }
    expect(BUSY_MESSAGE).toBe("檔案正在被其他程式使用，請關閉後再試");
    expect((await handler(makeEvent(), "a.pdf")).status).toBe("saved");
  });

  it("其他寫檔錯誤：訊息不含路徑", () => {
    expect(failureMessage(Object.assign(new Error("EACCES: C:\\secret\\x"), { code: "EACCES" }))).not.toContain("secret");
    expect(failureMessage(new Error("C:\\secret\\x"))).not.toContain("secret");
  });

  it("產生 PDF 失敗：回傳 failed，之後還能再匯出", async () => {
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog: async () => ({ canceled: false, filePath: "D:\\x.pdf" }) }, fs: { writeFile: async () => undefined } });
    const bad = makeEvent(async () => {
      throw new Error("print failed");
    });
    expect((await handler(bad, "a.pdf")).status).toBe("failed");
    expect((await handler(makeEvent(), "a.pdf")).status).toBe("saved");
  });

  it("同一時間只處理一個", async () => {
    let release: (v: { canceled: boolean; filePath?: string }) => void = () => undefined;
    const showSaveDialog = vi.fn(() => new Promise<{ canceled: boolean; filePath?: string }>((resolve) => (release = resolve)));
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile: async () => undefined } });
    const first = handler(makeEvent(), "a.pdf");
    const second = await handler(makeEvent(), "b.pdf");
    expect(second.status).toBe("failed");
    expect(showSaveDialog).toHaveBeenCalledTimes(1);
    release({ canceled: true });
    expect(await first).toEqual({ status: "canceled" });
    release = () => undefined;
  });

  it("不受信任的來源被拒絕，不開存檔視窗", async () => {
    const showSaveDialog = vi.fn();
    const handler = createSavePdfHandler({ isTrustedSender: () => false, dialog: { showSaveDialog }, fs: { writeFile: vi.fn() } });
    expect(await handler(makeEvent(), "a.pdf")).toEqual({ status: "failed", message: UNTRUSTED_MESSAGE });
    expect(showSaveDialog).not.toHaveBeenCalled();
  });

  it("檔名不是字串：failed，不開存檔視窗", async () => {
    const showSaveDialog = vi.fn();
    const handler = createSavePdfHandler({ isTrustedSender: trusted, dialog: { showSaveDialog }, fs: { writeFile: vi.fn() } });
    expect((await handler(makeEvent(), 123 as unknown)).status).toBe("failed");
    expect(showSaveDialog).not.toHaveBeenCalled();
  });
});
