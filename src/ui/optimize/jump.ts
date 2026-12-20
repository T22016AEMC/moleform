// 優化頁 A「依據」的跳轉（任務 P8-31 第 5 點）：到結果頁，展開那一列所在的收合區，捲到那一列並短暫標示。
// 結果頁的列：配方物性是 <tr data-key>，成分明細的格子是 <button data-item-key>；都在 [data-results-root] 裡。

const HIGHLIGHT_MS = 2200;

function find(key: string): HTMLElement | null {
  const root = document.querySelector('[data-results-root]');
  if (!root) return null;
  const esc = (window.CSS && CSS.escape ? CSS.escape(key) : key.replace(/"/g, '\\"'));
  return root.querySelector<HTMLElement>(`[data-key="${esc}"]`) ?? root.querySelector<HTMLElement>(`[data-item-key="${esc}"]`);
}

/** 找到那一列就回傳 true；找不到（例如那一列沒有顯示）回傳 false */
export function revealResultRow(key: string): boolean {
  const el = find(key);
  if (!el) return false;
  for (let p: HTMLElement | null = el.parentElement; p; p = p.parentElement) {
    if (p instanceof HTMLDetailsElement && !p.open) p.open = true;
  }
  const target = el.closest('tr') ?? el;
  target.scrollIntoView({ block: 'center', behavior: 'smooth' });
  target.classList.add('jump-highlight');
  window.setTimeout(() => target.classList.remove('jump-highlight'), HIGHLIGHT_MS);
  return true;
}

/** 切到結果頁後再找（頁面剛顯示、收合區剛展開，等一個畫面）；最多試幾次 */
export function jumpToResultRow(key: string, goToResults: () => void, onMissing: () => void): void {
  goToResults();
  let tries = 0;
  const attempt = () => {
    if (revealResultRow(key)) return;
    tries += 1;
    if (tries >= 6) onMissing();
    else window.setTimeout(attempt, 120);
  };
  window.setTimeout(attempt, 60);
}
