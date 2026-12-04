// 介面縮放（任務 P8-6，PLAN 8A.7）：整個介面（配方頁、結果頁、資料庫、彈窗、表格）一起放大縮小，80%–150%，每次 10%。
// 設定記在本機（localStorage），下次開啟沿用；不進配方檔。純函式可在 Node 測試；套用與快捷鍵在 useZoom。
import { useCallback, useEffect, useState } from 'react';

export const ZOOM_MIN = 80;
export const ZOOM_MAX = 150;
export const ZOOM_STEP = 10;
export const ZOOM_DEFAULT = 100;
export const ZOOM_STORAGE_KEY = 'moleform.ui.zoom';

export function clampZoom(pct: number): number {
  if (!Number.isFinite(pct)) return ZOOM_DEFAULT;
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(pct / ZOOM_STEP) * ZOOM_STEP));
}

/** 存在本機的文字 → 縮放比例；沒存過或格式不合 → 100% */
export function parseSavedZoom(text: string | null): number {
  if (text === null || text.trim() === '') return ZOOM_DEFAULT;
  return clampZoom(Number(text));
}

/** 快捷鍵：Ctrl＋加號（含 = 與數字鍵盤的 +）放大、Ctrl＋減號縮小、Ctrl＋0 回到 100%；其他按鍵回傳 null */
export function zoomKeyAction(e: Pick<KeyboardEvent, 'ctrlKey' | 'metaKey' | 'altKey' | 'key' | 'code'>): 'in' | 'out' | 'reset' | null {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return null;
  if (e.key === '+' || e.key === '=' || e.code === 'NumpadAdd' || e.code === 'Equal') return 'in';
  if (e.key === '-' || e.key === '_' || e.code === 'NumpadSubtract' || e.code === 'Minus') return 'out';
  if (e.key === '0' || e.code === 'Digit0' || e.code === 'Numpad0') return 'reset';
  return null;
}

export function nextZoom(current: number, action: 'in' | 'out' | 'reset'): number {
  if (action === 'reset') return ZOOM_DEFAULT;
  return clampZoom(current + (action === 'in' ? ZOOM_STEP : -ZOOM_STEP));
}

function readSaved(): number {
  try {
    return parseSavedZoom(localStorage.getItem(ZOOM_STORAGE_KEY));
  } catch {
    return ZOOM_DEFAULT;
  }
}

/** 縮放狀態：套用到整頁（CSS zoom）、存到本機、接上 Ctrl＋加號／減號／0 */
export function useZoom(): { zoom: number; apply: (action: 'in' | 'out' | 'reset') => void } {
  const [zoom, setZoom] = useState(readSaved);
  useEffect(() => {
    document.documentElement.style.setProperty('zoom', String(zoom / 100));
    try {
      localStorage.setItem(ZOOM_STORAGE_KEY, String(zoom));
    } catch {
      // 無法寫入本機儲存時只在這次有效
    }
  }, [zoom]);
  const apply = useCallback((action: 'in' | 'out' | 'reset') => setZoom((z) => nextZoom(z, action)), []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const action = zoomKeyAction(e);
      if (!action) return;
      // 擋掉瀏覽器／桌面版本身的整頁縮放，避免兩種縮放疊加
      e.preventDefault();
      apply(action);
    };
    window.addEventListener('keydown', onKey, { capture: true });
    return () => window.removeEventListener('keydown', onKey, { capture: true });
  }, [apply]);
  return { zoom, apply };
}
