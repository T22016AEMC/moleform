// 結果頁的八類（任務 P8-6，PLAN 8A.4）：每類一個可收合區塊，標題旁顯示缺值項數與固定提醒；展開狀態記在本機（localStorage），不進配方檔。
// 只負責排版，不計算。
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useState, type ReactNode } from 'react';
import { CATEGORY_OPEN_STORAGE_KEY, categoryOpenState, missingCountText, type CategoryDef, type CategoryId } from './vocabulary';

function readSaved(): unknown {
  try {
    const text = localStorage.getItem(CATEGORY_OPEN_STORAGE_KEY);
    return text ? JSON.parse(text) : null;
  } catch {
    return null;
  }
}

/** 八類的展開狀態（每台電腦各自記） */
export function useCategoryOpen(): { isOpen: (id: CategoryId) => boolean; toggle: (id: CategoryId) => void } {
  const [open, setOpen] = useState(() => categoryOpenState(readSaved()));
  const toggle = useCallback((id: CategoryId) => {
    setOpen((prev) => {
      const next = { ...prev, [id]: !prev[id] };
      try {
        localStorage.setItem(CATEGORY_OPEN_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // 無法寫入本機儲存時只在這次畫面有效
      }
      return next;
    });
  }, []);
  return { isOpen: (id) => open[id], toggle };
}

type Report = (id: string, n: number) => void;
const MissingContext = createContext<Report | null>(null);

/** 一列回報自己是否缺值（類別標題旁的「n 項缺值」） */
export function useReportMissing(missing: boolean): void {
  const report = useContext(MissingContext);
  const id = useId();
  useEffect(() => {
    report?.(id, missing ? 1 : 0);
  }, [report, id, missing]);
  useEffect(() => () => report?.(id, 0), [report, id]);
}

export function CategorySection({ def, open, onToggle, children }: { def: CategoryDef; open: boolean; onToggle: () => void; children: ReactNode }) {
  const [counts, setCounts] = useState<ReadonlyMap<string, number>>(new Map());
  const report = useCallback<Report>((id, n) => {
    setCounts((prev) => {
      if ((prev.get(id) ?? 0) === n) return prev;
      const next = new Map(prev);
      if (n === 0) next.delete(id);
      else next.set(id, n);
      return next;
    });
  }, []);
  const missing = useMemo(() => [...counts.values()].reduce((s, n) => s + n, 0), [counts]);
  const panelId = `category-${def.id}`;
  return (
    <section className="card result-block result-category" aria-labelledby={`${panelId}-title`} data-category={def.id}>
      <h2 id={`${panelId}-title`}>
        <button type="button" className="result-block-toggle" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
          <span aria-hidden="true" className="result-block-chevron">{open ? '▾' : '▸'}</span>
          {def.title}
        </button>
        {missing > 0 && <span className="category-missing">{missingCountText(missing)}</span>}
      </h2>
      {def.note && <p className="category-note">{def.note}</p>}
      <MissingContext.Provider value={report}>
        <div id={panelId} hidden={!open}>
          {children}
        </div>
      </MissingContext.Provider>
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
