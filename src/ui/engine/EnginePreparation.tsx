// 首次啟動：把計算環境解壓到本機的進度與失敗時的「重試」（任務 P8-15，D77 補註）。
// 只有桌面版第一次啟動（或版本、封存檔雜湊值改變後）才會出現；之後啟動直接使用，這個元件什麼都不顯示。
import type { EngineStatus } from './engineClient';
import { useBridgeStatus } from './useBridgeStatus';

/** 解壓進度 0–100（驗證封存檔算 0，解壓依位元組比例） */
export function prepareProgressPercent(status: EngineStatus | null): number {
  const p = status?.progress;
  if (!p || p.totalBytes <= 0) return 0;
  return Math.min(100, Math.floor((p.doneBytes / p.totalBytes) * 100));
}

/** 「分析」停用的原因；可以分析時回傳 null（沒有桌面橋接、計算程式啟動中或已就緒都不停用） */
export function analyzeBlockReason(status: EngineStatus | null): string | null {
  if (status === null) return null;
  if (status.state === 'preparing') return `首次啟動，正在準備計算環境（${prepareProgressPercent(status)} %），完成前無法分析`;
  if (status.state === 'unavailable' && status.prepareFailed) return `計算環境準備失敗，無法分析：${status.error ?? '原因不明'}（按上方「重試」）`;
  return null;
}

export function prepareStatusLine(status: EngineStatus): string {
  const p = status.progress;
  if (!p) return '正在準備…';
  if (p.phase === 'verify') return '正在檢查計算環境封存檔…';
  if (p.phase === 'finish') return '正在完成…';
  const mb = (n: number) => `${Math.round(n / 1048576)} MB`;
  return `已解壓 ${p.doneFiles} / ${p.totalFiles} 個檔案（${mb(p.doneBytes)} / ${mb(p.totalBytes)}）`;
}

export function EnginePreparation() {
  const { bridge, status, retry } = useBridgeStatus();
  if (!bridge || status === null) return null;
  if (status.state === 'preparing') {
    const pct = prepareProgressPercent(status);
    return (
      <section className="card engine-prepare" aria-label="首次啟動" role="status">
        <h2>首次啟動，正在準備計算環境</h2>
        <progress max={100} value={pct} aria-label="準備計算環境的進度" />
        <p>
          {pct} %　{prepareStatusLine(status)}
        </p>
        <p className="engine-prepare-note">只有第一次啟動需要，之後直接使用。完成前「分析」按鈕停用；其餘功能（編輯配方、儲存）照常可用。</p>
      </section>
    );
  }
  if (status.state === 'unavailable' && status.canRetry) {
    return (
      <section className="card engine-prepare" aria-label="計算環境" role="alert">
        <h2>{status.prepareFailed ? '計算環境準備失敗' : '計算程式無法使用'}</h2>
        <p className="form-error">{status.error ?? '原因不明'}</p>
        <button type="button" onClick={retry}>
          重試
        </button>
      </section>
    );
  }
  return null;
}
