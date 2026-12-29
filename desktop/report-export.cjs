// 匯出報告 PDF（任務 P9-1）：主程式端的檔名清理、存檔流程與結果回報。
// 純函式與可注入的處理器（不直接引用 electron），可直接用 vitest 測試。網頁只能呼叫 window.moleformReport.savePdf(fileName)；
// 路徑由使用者在存檔視窗選，完整路徑不傳回網頁（只回傳檔名）。
'use strict';

const path = require('node:path');

const BUSY_MESSAGE = '檔案正在被其他程式使用，請關閉後再試';
const UNTRUSTED_MESSAGE = '呼叫來源不受信任';
const BAD_NAME_MESSAGE = '檔名不正確';
const IN_PROGRESS_MESSAGE = '正在匯出另一份報告，請稍候';
const BAD_CONTENT_MESSAGE = '匯出內容不正確';
const FILE_NAME_MAX = 120;
const FALLBACK_NAME = 'MoleForm_未命名配方';
const TOO_LARGE_MESSAGE = '檔案太大，無法匯出';
/** CSV 內容上限（UTF-8 位元組，任務 P9-2） */
const CSV_MAX_BYTES = 20 * 1024 * 1024;

/** 列印設定：A4、含背景、頁尾「第 X／Y 頁」、頁首空白、邊界上 0.5、下 0.6、左右 0.5 英吋 */
const PDF_OPTIONS = Object.freeze({
  pageSize: 'A4',
  landscape: false,
  printBackground: true,
  displayHeaderFooter: true,
  headerTemplate: '<div></div>',
  footerTemplate: '<div style="width:100%;font-size:9px;text-align:center;font-family:sans-serif;">第 <span class="pageNumber"></span>／<span class="totalPages"></span> 頁</div>',
  margins: Object.freeze({ top: 0.5, bottom: 0.6, left: 0.5, right: 0.5 }),
});

/**
 * 網頁給的檔名 → 主程式端再清理一次的檔名：只取檔名部分（最後一個 / 或 \ 之後）、非法字元換成 `_`、去掉結尾的點與空白、
 * 加上副檔名（預設 pdf；任務 P9-2 起 CSV 傳 'csv'）。不是字串回傳 null。
 */
function cleanFileName(raw, ext = 'pdf') {
  if (typeof raw !== 'string') return null;
  const base = raw.split(/[\\/]/).pop() ?? '';
  // eslint-disable-next-line no-control-regex
  let name = base.replace(/[\\/:*?"<>|\u0000-\u001f\u007f]/g, '_').trim();
  name = name.replace(new RegExp(`\\.${ext}$`, 'i'), '');
  name = [...name].slice(0, FILE_NAME_MAX).join('').replace(/[.\s]+$/u, '');
  if (name === '') name = FALLBACK_NAME;
  return `${name}.${ext}`;
}

/** 寫檔失敗 → 給使用者看的原因（不含路徑）。檔案被占用（EBUSY、EPERM）有專用文字 */
function failureMessage(err) {
  const code = err && typeof err === 'object' && typeof err.code === 'string' ? err.code : '';
  if (code === 'EBUSY' || code === 'EPERM') return BUSY_MESSAGE;
  if (code === 'ENOSPC') return '磁碟空間不足，無法儲存檔案';
  if (code === 'EACCES') return '沒有權限寫入這個位置，請換一個資料夾';
  if (code === 'ENOENT') return '找不到儲存的資料夾，請重新選擇位置';
  return code ? `無法儲存檔案（${code}）` : '無法產生或儲存 PDF';
}

/**
 * 建立 'moleform-report:save-pdf' 的處理函式。同一時間只處理一個。
 * deps：isTrustedSender(event)、dialog.showSaveDialog(win, options)、fs.writeFile(path, data)、windowOf(sender)（可省略）
 */
function createSavePdfHandler(deps) {
  const lock = deps.lock ?? { busy: false };
  return async function savePdf(event, fileName) {
    if (!deps.isTrustedSender(event)) return { status: 'failed', message: UNTRUSTED_MESSAGE };
    const name = cleanFileName(fileName);
    if (name === null) return { status: 'failed', message: BAD_NAME_MESSAGE };
    if (lock.busy) return { status: 'failed', message: IN_PROGRESS_MESSAGE };
    lock.busy = true;
    try {
      const win = deps.windowOf ? deps.windowOf(event.sender) : undefined;
      const options = { title: '匯出 PDF', defaultPath: name, filters: [{ name: 'PDF', extensions: ['pdf'] }] };
      const picked = win ? await deps.dialog.showSaveDialog(win, options) : await deps.dialog.showSaveDialog(options);
      if (!picked || picked.canceled || !picked.filePath) return { status: 'canceled' };
      const data = await event.sender.printToPDF(PDF_OPTIONS);
      await deps.fs.writeFile(picked.filePath, data);
      return { status: 'saved', fileName: path.win32.basename(picked.filePath) };
    } catch (err) {
      return { status: 'failed', message: failureMessage(err) };
    } finally {
      lock.busy = false;
    }
  };
}

/**
 * 建立 'moleform-report:save-csv' 的處理函式（任務 P9-2）。來源檢查、檔名清理、同一時間只處理一個、錯誤訊息與回傳格式和 PDF 相同。
 * text 必須是字串、UTF-8 不超過 20 MB；原樣以 UTF-8 寫出（呼叫端已放開頭的 BOM，這裡不再加）。
 * deps 與 createSavePdfHandler 相同（不需要 printToPDF）；deps.lock 可與 PDF 處理器共用，兩者就不會同時存檔。
 */
function createSaveCsvHandler(deps) {
  const lock = deps.lock ?? { busy: false };
  return async function saveCsv(event, fileName, text) {
    if (!deps.isTrustedSender(event)) return { status: 'failed', message: UNTRUSTED_MESSAGE };
    const name = cleanFileName(fileName, 'csv');
    if (name === null) return { status: 'failed', message: BAD_NAME_MESSAGE };
    if (typeof text !== 'string') return { status: 'failed', message: BAD_CONTENT_MESSAGE };
    if (Buffer.byteLength(text, 'utf8') > CSV_MAX_BYTES) return { status: 'failed', message: TOO_LARGE_MESSAGE };
    if (lock.busy) return { status: 'failed', message: IN_PROGRESS_MESSAGE };
    lock.busy = true;
    try {
      const win = deps.windowOf ? deps.windowOf(event.sender) : undefined;
      const options = { title: '匯出 CSV', defaultPath: name, filters: [{ name: 'CSV', extensions: ['csv'] }] };
      const picked = win ? await deps.dialog.showSaveDialog(win, options) : await deps.dialog.showSaveDialog(options);
      if (!picked || picked.canceled || !picked.filePath) return { status: 'canceled' };
      await deps.fs.writeFile(picked.filePath, Buffer.from(text, 'utf8'));
      return { status: 'saved', fileName: path.win32.basename(picked.filePath) };
    } catch (err) {
      return { status: 'failed', message: failureMessage(err) };
    } finally {
      lock.busy = false;
    }
  };
}

module.exports = { BUSY_MESSAGE, UNTRUSTED_MESSAGE, BAD_NAME_MESSAGE, BAD_CONTENT_MESSAGE, IN_PROGRESS_MESSAGE, TOO_LARGE_MESSAGE, CSV_MAX_BYTES, PDF_OPTIONS, cleanFileName, failureMessage, createSavePdfHandler, createSaveCsvHandler };
