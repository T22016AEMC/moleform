import { lazy, Suspense, useCallback, useState } from 'react';
import './theme.css';
import './base.css';
import { Header } from './Header';
import { Footer } from './Footer';
import type { Compound } from '../core/library/types';
import { CompoundLibrary } from './library/CompoundLibrary';
import { Workbench, type AddRequest, type Page } from './workbench/Workbench';
import { OptimizePage } from './optimize/OptimizePage';
import './results/results.css';
import { useZoom, ZOOM_MAX, ZOOM_MIN } from './zoom';
import { useApplySavedXtbPath } from './engine/xtbSetting';

// 只有開發模式才載入；正式建置會整段移除，示範資料不會進入 dist。
const DevPreview = import.meta.env.DEV ? lazy(() => import('./components/DevPreview')) : null;

// 頂端導覽（任務 P8-5，取代 D45 的三個分頁）：左邊是主流程「配方、結果、優化」，右側以分隔區開「資料庫」。
// 原「分子工具」併入配方頁的成分新增與編輯，不再是獨立分頁。
type Tab = Page | 'library';
const MAIN_TABS: [Page, string][] = [
  ['recipe', '配方'],
  ['results', '結果'],
  ['optimize', '優化'],
];

export function App() {
  const [tab, setTab] = useState<Tab>('recipe');
  const [addRequest, setAddRequest] = useState<AddRequest | null>(null);
  const { zoom, apply } = useZoom();
  useApplySavedXtbPath();
  // 資料庫按「加入配方」：切到配方頁，開啟加入成分視窗並預先選好那一筆
  const addToFormulation = useCallback((compound: Compound, area: 'solid' | 'liquid') => {
    setAddRequest((prev) => ({ id: (prev?.id ?? 0) + 1, area, compound }));
    setTab('recipe');
  }, []);
  const navButton = (id: Tab, label: string) => (
    <button key={id} type="button" aria-pressed={tab === id} aria-controls={`panel-${id === 'results' ? 'recipe' : id}`} onClick={() => setTab(id)}>
      {label}
    </button>
  );
  return (
    <main className={tab === 'library' ? undefined : 'main-wide'}>
      <Header />
      <nav className="top-nav" aria-label="功能分頁">
        {MAIN_TABS.map(([id, label]) => navButton(id, label))}
        <span className="nav-spacer" aria-hidden="true" />
        <span className="nav-divider" aria-hidden="true" />
        {navButton('library', '資料庫')}
        <span className="nav-divider" aria-hidden="true" />
        <span className="zoom-control" role="group" aria-label="介面大小">
          <span>字體</span>
          <button type="button" className="secondary" onClick={() => apply('out')} disabled={zoom <= ZOOM_MIN} aria-label="縮小（Ctrl＋減號）" title="縮小（Ctrl＋減號）">
            A−
          </button>
          <output aria-live="polite" title="介面大小（Ctrl＋0 回到 100%）">{zoom}%</output>
          <button type="button" className="secondary" onClick={() => apply('in')} disabled={zoom >= ZOOM_MAX} aria-label="放大（Ctrl＋加號）" title="放大（Ctrl＋加號）">
            A＋
          </button>
          <button type="button" className="secondary" onClick={() => apply('reset')} disabled={zoom === 100} title="回到 100%（Ctrl＋0）">
            重設
          </button>
        </span>
      </nav>
      {/* 各頁都保持掛載（只是隱藏），切換時不會清除內容；配方與結果兩頁共用同一份配方與分析結果 */}
      <div id="panel-recipe" hidden={tab !== 'recipe' && tab !== 'results'}>
        <Workbench page={tab === 'results' ? 'results' : 'recipe'} onNavigate={setTab} addRequest={addRequest} />
      </div>
      <div id="panel-optimize" hidden={tab !== 'optimize'}>
        <OptimizePage />
      </div>
      <div id="panel-library" hidden={tab !== 'library'}>
        <CompoundLibrary onAddToFormulation={addToFormulation} />
      </div>
      {DevPreview && (
        <Suspense fallback={null}>
          <DevPreview />
        </Suspense>
      )}
      <Footer />
    </main>
  );
}
