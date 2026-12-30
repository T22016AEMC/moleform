// 匯出的畫面端流程（任務 P9-1）：純函式與型別，不碰畫面；PDF 由主程式的 printToPDF 輸出（window.moleformReport）。
export interface ReportSaveResult {
  status: 'saved' | 'canceled' | 'failed';
  fileName?: string;
  message?: string;
}

export interface MoleformReportBridge {
  /** 把目前頁面（列印樣式只顯示 .print-report）輸出成 PDF；使用者在存檔視窗選位置 */
  savePdf(fileName: string): Promise<ReportSaveResult>;
  /** 把 CSV 文字存成檔案（任務 P9-2）；使用者在存檔視窗選位置，取消回 canceled */
  saveCsv(fileName: string, text: string): Promise<ReportSaveResult>;
}

declare global {
  interface Window {
    moleformReport?: MoleformReportBridge;
  }
}

export const EXPORT_WAIT_ANALYSIS = '分析完成後才能匯出';
export const EXPORT_WAIT_STALE = '配方改過，請重新分析再匯出';
/** 等結構圖畫完的上限（毫秒）；逾時的圖寫「無法繪圖」 */
export const DRAW_WAIT_MS = 10000;

export type ExportAvailability = { enabled: true } | { enabled: false; reason: string };

/** 只有分析完成而且配方沒有改過時可以匯出；其他時候停用並說明原因 */
export function exportAvailability(status: 'never' | 'current' | 'stale', complete: boolean, hasRows: boolean): ExportAvailability {
  if (status === 'stale') return { enabled: false, reason: EXPORT_WAIT_STALE };
  if (status === 'never' || !complete || !hasRows) return { enabled: false, reason: EXPORT_WAIT_ANALYSIS };
  return { enabled: true };
}

/** 存檔結果 → 狀態列文字；取消不顯示訊息（回傳 null） */
export function saveResultMessage(r: ReportSaveResult): { kind: 'info' | 'error'; text: string } | null {
  if (r.status === 'saved') return { kind: 'info', text: `已匯出 ${r.fileName ?? ''}`.trim() };
  if (r.status === 'canceled') return null;
  return { kind: 'error', text: `匯出失敗：${r.message ?? '原因不明'}` };
}

/** 匯出訊息只屬於匯出當時的那次分析（任務 P10-1）：重新分析後 runId 不同，就不再顯示 */
export interface ExportMessage {
  runId: number | null;
  kind: 'info' | 'error';
  text: string;
}

export function visibleExportMessage(message: ExportMessage | null, runId: number | null): ExportMessage | null {
  return message !== null && message.runId === runId ? message : null;
}
