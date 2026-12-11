// xtb 路徑設定（任務 P8-8，選配）：每台電腦各自記（localStorage，不進配方檔）。引擎就緒時把路徑送到 /settings/xtb；
// 空白或找不到檔案時引擎改用 RDKit 估算，不顯示錯誤。預設安裝檔不打包 xtb。
import { useEffect, useState } from 'react';
import { getBridge } from './engineClient';
import { useEngineStatus } from './SolventBlocks';

export const XTB_STORAGE_KEY = 'moleform.settings.xtbPath';

/** 存檔內容 → 路徑（不是字串時當空白） */
export function parseSavedXtbPath(raw: string | null): string {
  return typeof raw === 'string' ? raw.trim() : '';
}

export function xtbRequestBody(path: string): { path: string } {
  return { path: path.trim().replace(/^"(.*)"$/, '$1') };
}

export function loadXtbPath(): string {
  try {
    return parseSavedXtbPath(typeof localStorage === 'undefined' ? null : localStorage.getItem(XTB_STORAGE_KEY));
  } catch {
    return '';
  }
}

export interface XtbState {
  enabled: boolean;
  message: string;
}

/** 把路徑送給引擎；回傳引擎的說明（失敗時回傳 null，不丟例外） */
export async function applyXtbPath(path: string): Promise<XtbState | null> {
  const bridge = getBridge();
  if (!bridge) return null;
  const reply = await bridge.call('/settings/xtb', xtbRequestBody(path));
  if (!reply.ok || reply.status !== 200) return null;
  return { enabled: reply.body.enabled === true, message: typeof reply.body.message === 'string' ? reply.body.message : '' };
}

/** 引擎就緒時套用已存的路徑（App 層呼叫一次） */
export function useApplySavedXtbPath(): void {
  const { status } = useEngineStatus();
  const ready = status?.state === 'ready';
  useEffect(() => {
    if (ready) void applyXtbPath(loadXtbPath());
  }, [ready]);
}

/** 設定欄位用：目前路徑、儲存並套用、引擎回覆 */
export function useXtbSetting(): { path: string; setPath: (p: string) => void; save: () => void; state: XtbState | null } {
  const [path, setPath] = useState(loadXtbPath);
  const [state, setState] = useState<XtbState | null>(null);
  const save = () => {
    try {
      localStorage.setItem(XTB_STORAGE_KEY, path.trim());
    } catch {
      // 無法存檔時只套用這一次
    }
    void applyXtbPath(path).then(setState);
  };
  return { path, setPath, save, state };
}
