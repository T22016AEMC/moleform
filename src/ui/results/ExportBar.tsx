// 結果頁狀態列右側的「匯出 PDF」「匯出 CSV」（任務 P9-1）。
// 只有分析完成而且配方沒有改過時可以按；其他時候停用，滑鼠移上去說明原因。內容來自 report.ts（和畫面同一組函式）。
import { useCallback, useRef, useState } from 'react';
import { downloadText } from '../download';
import type { AnalysisSnapshot } from './analysis';
import { DRAW_WAIT_MS, exportAvailability, saveResultMessage, visibleExportMessage, type ExportMessage, type ReportSaveResult } from './exportFlow';
import { PrintReport } from './PrintReport';
import { buildReport, reportFileBase, reportToCsv, type ReportData } from './report';
import type { PublishedResults } from './ResultsLayout';
import './report.css';

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));
// 視窗被擋住或縮小時瀏覽器不會跑 requestAnimationFrame，不能一直等：最多等 250 毫秒就繼續（列印不需要畫面可見）
const nextFrame = () =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, 250);
    requestAnimationFrame(() => {
      clearTimeout(timer);
      resolve();
    });
  });

/** 等報告掛上畫面、結構圖都畫完（最多 DRAW_WAIT_MS）；回傳是否全部畫完 */
async function waitForStructures(): Promise<boolean> {
  const t0 = Date.now();
  while (Date.now() - t0 < DRAW_WAIT_MS) {
    const root = document.querySelector('.print-report');
    if (root && root.querySelector('[data-state="loading"]') === null) return true;
    await sleep(100);
  }
  return false;
}

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: 'never' | 'current' | 'stale';
  /** 這次分析已發布的列；null＝還沒有 */
  published: PublishedResults | null;
  /** 全部項目都算完 */
  complete: boolean;
}

export function ExportBar({ snapshot, status, published, complete }: Props) {
  const runId = snapshot?.runId ?? null;
  const [stored, setStored] = useState<ExportMessage | null>(null);
  // 訊息記住匯出當時的分析編號；重新分析後舊訊息不再顯示（任務 P10-1）
  const setMessage = (m: { kind: 'info' | 'error'; text: string } | null) => setStored(m === null ? null : { ...m, runId });
  const message = visibleExportMessage(stored, runId);
  const [printing, setPrinting] = useState<{ report: ReportData; giveUp: boolean } | null>(null);
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);
  const availability = exportAvailability(status, complete, published !== null && snapshot !== null);

  const makeReport = useCallback((): ReportData | null => {
    if (!snapshot || !published) return null;
    return buildReport({ formulation: snapshot.formulation, outcome: snapshot.outcome, settings: snapshot.settings, at: snapshot.at, version: __APP_VERSION__, formula: published.formula, detail: published.detail });
  }, [snapshot, published]);

  async function exportPdf() {
    if (busy.current || !availability.enabled) return;
    const report = makeReport();
    if (!report) return;
    busy.current = true;
    setMessage(null);
    const fileName = `${reportFileBase(report.formulationName, new Date())}.pdf`;
    try {
      setPrinting({ report, giveUp: false });
      const drawn = await waitForStructures();
      if (!drawn) {
        setPrinting({ report, giveUp: true }); // 逾時的圖改寫「無法繪圖」
        await sleep(50);
      }
      await nextFrame();
      await nextFrame();
      const bridge = window.moleformReport;
      if (bridge) {
        let result: ReportSaveResult;
        try {
          result = await bridge.savePdf(fileName);
        } catch (err) {
          result = { status: 'failed', message: err instanceof Error ? err.message : '原因不明' };
        }
        setMessage(saveResultMessage(result));
      } else {
        window.print(); // 瀏覽器開發環境：用瀏覽器的列印視窗（可選「另存為 PDF」）
      }
    } finally {
      setPrinting(null);
      busy.current = false;
    }
  }

  async function exportCsv() {
    if (busy.current || !availability.enabled) return;
    const report = makeReport();
    if (!report) return;
    const fileName = `${reportFileBase(report.formulationName, new Date())}.csv`;
    const text = reportToCsv(report);
    const bridge = window.moleformReport;
    if (!bridge) {
      // 瀏覽器開發環境：照舊用下載（網頁看不到使用者有沒有取消，所以只在這裡顯示「已匯出」）
      downloadText(text, fileName, 'text/csv;charset=utf-8');
      setMessage({ kind: 'info', text: `已匯出 ${fileName}` });
      return;
    }
    busy.current = true;
    setSaving(true);
    setMessage(null);
    try {
      let result: ReportSaveResult;
      try {
        result = await bridge.saveCsv(fileName, text);
      } catch (err) {
        result = { status: 'failed', message: err instanceof Error ? err.message : '原因不明' };
      }
      setMessage(saveResultMessage(result));
    } finally {
      setSaving(false);
      busy.current = false;
    }
  }

  const title = availability.enabled ? undefined : availability.reason;
  return (
    <div className="export-bar">
      <button type="button" className="secondary" disabled={!availability.enabled || printing !== null || saving} title={title} onClick={() => void exportPdf()}>
        匯出 PDF
      </button>
      <button type="button" className="secondary" disabled={!availability.enabled || printing !== null || saving} title={title} onClick={() => void exportCsv()}>
        匯出 CSV
      </button>
      {message && (
        <span className={`export-message${message.kind === 'error' ? ' is-error' : ''}`} role="status">
          {message.text}
        </span>
      )}
      {printing && <PrintReport report={printing.report} giveUp={printing.giveUp} />}
    </div>
  );
}
