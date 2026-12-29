// preload（任務 I01）：只暴露兩個函式給網頁；權杖、埠、引擎位址都不經過這裡。
// sandbox 的 preload 只能用 contextBridge 與 ipcRenderer。路徑白名單在主程式端（bridge.cjs）檢查。
'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld(
  'moleformEngine',
  Object.freeze({
    /** call('/tg', { smiles }) → { ok, status, body } 或 { ok: false, error } */
    call: (path, body) => ipcRenderer.invoke('moleform-engine:call', path, body),
    /** → { state: 'preparing' | 'starting' | 'ready' | 'unavailable' | 'not-started', error?, progress?, canRetry?, prepareFailed? }（任務 P8-15：preparing ＝ 首次啟動解壓計算環境） */
    status: () => ipcRenderer.invoke('moleform-engine:status'),
    /** 準備或啟動失敗後重試（只有 unavailable 時動作） */
    retry: () => ipcRenderer.invoke('moleform-engine:retry'),
  }),
);

// 任務 P9-1：匯出報告。只暴露一個函式；路徑由使用者在存檔視窗選，不經過網頁。window.moleformEngine 不變。
contextBridge.exposeInMainWorld(
  'moleformReport',
  Object.freeze({
    /** savePdf('MoleForm_配方_20261229-1530.pdf') → { status: 'saved' | 'canceled' | 'failed', fileName?, message? } */
    savePdf: (fileName) => ipcRenderer.invoke('moleform-report:save-pdf', fileName),
    /** saveCsv('MoleForm_配方_20261229-1530.csv', text) → 同上（任務 P9-2；text 為字串，UTF-8 不超過 20 MB） */
    saveCsv: (fileName, text) => ipcRenderer.invoke('moleform-report:save-csv', fileName, text),
  }),
);
