// 桌面版 preload 暴露的引擎橋接（任務 I01）。純網頁（npm run dev、GitHub Pages）沒有它，getBridge() 回傳 null。
// 網頁只拿得到 call／status 兩個函式；權杖、埠、白名單檢查都在桌面主程式端（desktop/bridge.cjs）。

/** 引擎「值、單位、來源、狀態」物件（D62） */
export interface EngineQuantity {
  value: number | null;
  unit: string;
  source: string;
  status: 'measured' | 'literature' | 'fitted' | 'predicted' | 'assumed' | 'missing';
  /** 任務 P8-9：預估誤差（檢驗組平均絕對誤差）；沒有檢驗值時省略或為 null */
  uncertainty?: { value: number; unit?: string; n?: number; basis?: string } | null;
  /** 任務 P8-20：所用方法的目錄 id（引擎回傳；固定方法的物性沒有） */
  methodId?: string;
}

export type EngineReply = { ok: true; status: number; body: Record<string, unknown> } | { ok: false; error: string };

/** 首次啟動解壓計算環境的進度（任務 P8-15） */
export interface EnginePrepareProgress {
  phase: 'verify' | 'extract' | 'finish';
  doneBytes: number;
  totalBytes: number;
  doneFiles: number;
  totalFiles: number;
}

export interface EngineStatus {
  /** preparing：首次啟動，正在把計算環境解壓到本機（任務 P8-15）；之後啟動不會出現 */
  state: 'not-started' | 'preparing' | 'starting' | 'ready' | 'unavailable';
  error?: string;
  progress?: EnginePrepareProgress;
  /** unavailable 時可以按「重試」 */
  canRetry?: boolean;
  /** true：失敗發生在準備（解壓）階段 */
  prepareFailed?: boolean;
}

export interface MoleformEngineBridge {
  call(path: string, body: Record<string, unknown>): Promise<EngineReply>;
  /** 立刻回傳目前狀態（不等引擎啟動完成）；畫面自己輪詢 */
  status(): Promise<EngineStatus>;
  /** 準備或啟動失敗後重試 */
  retry?(): Promise<EngineStatus>;
}

declare global {
  interface Window {
    moleformEngine?: MoleformEngineBridge;
  }
}

/**
 * 同時送給引擎的請求上限（任務 P8-5）：按「分析」會一次送出所有項目的請求；全部同時送會讓引擎在單一請求的等候時限內來不及回應，
 * 所以排隊、一次送一個（引擎實際上一次只算一個）。只影響送出的時機，不影響請求內容與計算結果。
 */
export const MAX_CONCURRENT_ENGINE_CALLS = 1;

let active = 0;
const waiting: (() => void)[] = [];
let limited: { raw: MoleformEngineBridge; bridge: MoleformEngineBridge } | null = null;

async function withSlot<T>(run: () => Promise<T>): Promise<T> {
  // 有空位就佔用；沒有就排隊，前一個做完時直接把位子交給下一個（不先釋放，避免新請求插隊超過上限）
  if (active < MAX_CONCURRENT_ENGINE_CALLS) active += 1;
  else await new Promise<void>((resolve) => waiting.push(resolve));
  try {
    return await run();
  } finally {
    const next = waiting.shift();
    if (next) next();
    else active -= 1;
  }
}

export function getBridge(): MoleformEngineBridge | null {
  const raw = typeof window !== 'undefined' && window.moleformEngine ? window.moleformEngine : null;
  if (!raw) return null;
  if (limited?.raw !== raw) limited = { raw, bridge: { call: (path, body) => withSlot(() => raw.call(path, body)), status: () => raw.status(), retry: raw.retry ? () => raw.retry!() : undefined } };
  return limited.bridge;
}
