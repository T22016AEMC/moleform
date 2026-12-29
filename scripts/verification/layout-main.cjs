// 任務 P8-23：版面檢查（layout-check.mjs）用的桌面版啟動檔。只給檢查腳本用，不是產品的一部分。
// 載入 desktop/main.cjs（照常建立視窗、啟動計算引擎、載入 dist），另外在 127.0.0.1 開一個只給腳本用的控制埠：
//   GET /save?path=<檔案|cancel>（P9-1）：指定下一次存檔的位置。
//   GET /size?w=<內容寬>&h=<內容高>  → 把「真實視窗」的內容區改成這個大小（BrowserWindow.setContentSize），回傳實際的視窗與內容大小。
// 不用 Emulation.setDeviceMetricsOverride，也不用 CSS 強制網頁寬度；視窗被系統壓小時回傳實際大小，由腳本照實際寬度判定。
'use strict';

const http = require('node:http');
const path = require('node:path');
const electron = require('electron');
const { app, BrowserWindow, screen } = electron;

// 任務 P9-1：匯出檢查用。控制埠 GET /save?path=<檔案>（或 path=cancel）設定「下一次存檔」的位置，
// 取代使用者在「另存新檔」視窗選的位置（PDF 走 dialog.showSaveDialog；CSV 走下載事件）；/save 沒設定時照常跳出視窗。
let nextSave = null;
const realShowSaveDialog = electron.dialog.showSaveDialog.bind(electron.dialog);
electron.dialog.showSaveDialog = async (...a) => {
  if (nextSave === null) return realShowSaveDialog(...a);
  const target = nextSave;
  nextSave = null;
  return target === 'cancel' ? { canceled: true, filePath: undefined } : { canceled: false, filePath: target };
};

require(path.join(__dirname, '..', '..', 'desktop', 'main.cjs'));

const port = Number(process.env.LAYOUT_CTRL_PORT || 0);
if (port > 0) {
  app.whenReady().then(() => {
    const server = http.createServer((req, res) => {
      const url = new URL(req.url, 'http://127.0.0.1');
      const win = BrowserWindow.getAllWindows()[0];
      res.setHeader('content-type', 'application/json');
      if (url.pathname === '/save') {
        nextSave = url.searchParams.get('path');
        res.end(JSON.stringify({ nextSave }));
        return;
      }
      if (url.pathname !== '/size' || !win) {
        res.statusCode = 404;
        res.end('{}');
        return;
      }
      const w = Math.round(Number(url.searchParams.get('w')));
      const h = Math.round(Number(url.searchParams.get('h')));
      if (win.isMinimized()) win.restore(); // 背景工作階段啟動時視窗可能被系統最小化（內容區讀回 0×0），量到的就不是指定寬度（P8-37）
      if (win.isMaximized()) win.unmaximize();
      if (win.isFullScreen()) win.setFullScreen(false);
      win.setContentSize(w, h);
      // 等視窗大小生效再回報
      setTimeout(() => {
        const display = screen.getDisplayMatching(win.getBounds());
        res.end(JSON.stringify({ requested: { w, h }, content: win.getContentBounds(), window: win.getBounds(), workArea: display.workArea, scaleFactor: display.scaleFactor }));
      }, 300);
    });
    electron.session.defaultSession.on('will-download', (event, item) => {
      if (nextSave === null) return;
      const target = nextSave;
      nextSave = null;
      if (target === 'cancel') item.cancel();
      else item.setSavePath(target);
    });
    server.listen(port, '127.0.0.1');
  });
}
