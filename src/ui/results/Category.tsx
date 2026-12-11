// 結果頁的八類（任務 P8-6，PLAN 8A.4）：每類一個可收合區塊；展開狀態記在本機（localStorage），不進配方檔。
// 任務 P8-9（D77）：「不適用」的列不顯示；選用項目沒填的列不顯示，區段最後列出「另有 N 項選用計算需要填數值」；
// 算不出的列預設隱藏，區段最後寫「另有 N 項算不出」並可展開。只負責排版，不計算。
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useState, type ReactNode } from 'react';
import { CATEGORY_OPEN_STORAGE_KEY, categoryOpenState, type CategoryDef, type CategoryId, type RowVisibility } from './vocabulary';

function readSaved(): unknown {
  try {
    const text = localStorage.getItem(CATEGORY_OPEN_STORAGE_KEY);
    return text ? JSON.parse(text) : null;
  } catch {
    return null;
  }
}

/** 八類的展開狀態（每台電腦各自記） */
export function useCategoryOpen(): { isOpen: (id: CategoryId) => boolean; toggle: (id: CategoryId) => void; setAll: (open: boolean) => void } {
  const [open, setOpen] = useState(() => categoryOpenState(readSaved()));
  const save = (next: Record<CategoryId, boolean>) => {
    try {
      localStorage.setItem(CATEGORY_OPEN_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // 無法寫入本機儲存時只在這次畫面有效
    }
    return next;
  };
  const toggle = useCallback((id: CategoryId) => setOpen((prev) => save({ ...prev, [id]: !prev[id] })), []);
  const setAll = useCallback((v: boolean) => setOpen((prev) => save(Object.fromEntries(Object.keys(prev).map((k) => [k, v])) as Record<CategoryId, boolean>)), []);
  return { isOpen: (id) => open[id], toggle, setAll };
}

type Report = (id: string, kind: RowVisibility) => void;
const RowContext = createContext<{ report: Report; showHidden: boolean } | null>(null);

/** 「前往設定」：切到配方頁並捲到分析設定（結果頁提供） */
export const GoToSettingsContext = createContext<(() => void) | null>(null);

/** 一列回報自己的顯示方式；回傳這一列要不要畫出來 */
export function useRowVisibility(kind: RowVisibility): boolean {
  const ctx = useContext(RowContext);
  const id = useId();
  const report = ctx?.report;
  useEffect(() => {
    report?.(id, kind);
  }, [report, id, kind]);
  useEffect(() => () => report?.(id, 'show'), [report, id]);
  if (kind === 'show') return true;
  if (kind === 'na') return false;
  return ctx ? ctx.showHidden : true;
}

export function CategorySection({ def, open, onToggle, children }: { def: CategoryDef; open: boolean; onToggle: () => void; children: ReactNode }) {
  const [kinds, setKinds] = useState<ReadonlyMap<string, RowVisibility>>(new Map());
  const [showHidden, setShowHidden] = useState(false);
  const goToSettings = useContext(GoToSettingsContext);
  const report = useCallback<Report>((id, kind) => {
    setKinds((prev) => {
      if ((prev.get(id) ?? 'show') === kind) return prev;
      const next = new Map(prev);
      if (kind === 'show') next.delete(id);
      else next.set(id, kind);
      return next;
    });
  }, []);
  const counts = useMemo(() => {
    let optional = 0;
    let missing = 0;
    for (const k of kinds.values()) {
      if (k === 'optional') optional += 1;
      if (k === 'missing') missing += 1;
    }
    return { optional, missing };
  }, [kinds]);
  const ctx = useMemo(() => ({ report, showHidden }), [report, showHidden]);
  const panelId = `category-${def.id}`;
  return (
    <section className="card result-block result-category" aria-labelledby={`${panelId}-title`} data-category={def.id}>
      <h2 id={`${panelId}-title`}>
        <button type="button" className="result-block-toggle" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
          <span aria-hidden="true" className="result-block-chevron">{open ? '▾' : '▸'}</span>
          {def.title}
        </button>
      </h2>
      {def.note && open && <p className="category-note">{def.note}</p>}
      <RowContext.Provider value={ctx}>
        <div id={panelId} hidden={!open}>
          {children}
          {(counts.optional > 0 || counts.missing > 0) && (
            <div className="category-hidden-rows">
              {counts.optional > 0 && (
                <p>
                  另有 {counts.optional} 項選用計算需要填數值：
                  <button type="button" className="link-button" onClick={() => goToSettings?.()}>
                    前往設定
                  </button>
                </p>
              )}
              {counts.missing > 0 && (
                <p>
                  另有 {counts.missing} 項目前算不出，{showHidden ? '已列在上方（名稱下寫原因）。' : '已隱藏。'}
                  <button type="button" className="link-button" onClick={() => setShowHidden((v) => !v)}>
                    {showHidden ? '隱藏' : '顯示'}
                  </button>
                </p>
              )}
            </div>
          )}
        </div>
      </RowContext.Provider>
    </section>
  );
}

/** 類別內的一段（小標題＋內容） */
export function SubSection({ title, children, note }: { title: string; children: ReactNode; note?: ReactNode }) {
  return (
    <div className="result-subsection">
      <h3 className="result-sub">{title}</h3>
      {note}
      {children}
    </div>
  );
}
