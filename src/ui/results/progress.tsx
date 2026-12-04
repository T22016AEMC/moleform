// 「分析中」的進度（任務 P8-5）：結果頁的每個項目回報自己是否還在計算，頁首顯示「已完成 x／y 項」。只記狀態，不計算。
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

interface Progress {
  report: (id: string, busy: boolean) => void;
  remove: (id: string) => void;
}

const ProgressContext = createContext<Progress | null>(null);

export function useProgressStore(): { progress: Progress; total: number; done: number } {
  const [states, setStates] = useState<ReadonlyMap<string, boolean>>(new Map());
  const report = useCallback((id: string, busy: boolean) => {
    setStates((prev) => (prev.get(id) === busy ? prev : new Map(prev).set(id, busy)));
  }, []);
  const remove = useCallback((id: string) => {
    setStates((prev) => {
      if (!prev.has(id)) return prev;
      const next = new Map(prev);
      next.delete(id);
      return next;
    });
  }, []);
  const progress = useMemo(() => ({ report, remove }), [report, remove]);
  const total = states.size;
  const done = [...states.values()].filter((busy) => !busy).length;
  return { progress, total, done };
}

export function ProgressProvider({ value, children }: { value: Progress; children: ReactNode }) {
  return <ProgressContext.Provider value={value}>{children}</ProgressContext.Provider>;
}

/** 結果頁的項目回報計算中（busy）或已完成；沒有提供進度（例如單獨預覽）時不做事 */
export function useReportProgress(id: string, busy: boolean): void {
  const progress = useContext(ProgressContext);
  useEffect(() => {
    progress?.report(id, busy);
  }, [progress, id, busy]);
  useEffect(() => () => progress?.remove(id), [progress, id]);
}
