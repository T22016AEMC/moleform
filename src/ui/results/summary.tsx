// 結果頁頁首的摘要卡（任務 P8-9，D77）：數字取自下面各區段已算出的結果，不另算。各區段用 usePublishSummary 交出自己的值。
// 混合折射率是已取消項目，不放。
import { SUMMARY_ITEM } from './selection';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

export type SummaryKey = 'density' | 'tg0' | 'tgInf' | 'eps' | 'gel' | 'solubility';

export interface SummaryEntry {
  value: string;
  sub?: string;
}

const ORDER: readonly [SummaryKey, string][] = [
  ['density', '混合密度'],
  ['tg0', '固化前 Tg'],
  ['tgInf', '固化後 Tg∞'],
  ['eps', '混合介電常數'],
  ['gel', '凝膠點轉化率'],
  ['solubility', '溶解性判斷'],
];

type Publish = (key: SummaryKey, entry: SummaryEntry | null) => void;
const SummaryContext = createContext<{ entries: Partial<Record<SummaryKey, SummaryEntry>>; publish: Publish } | null>(null);

export function SummaryProvider({ children }: { children: ReactNode }) {
  const [entries, setEntries] = useState<Partial<Record<SummaryKey, SummaryEntry>>>({});
  const publish = useCallback<Publish>((key, entry) => {
    setEntries((prev) => {
      const cur = prev[key];
      if ((cur === undefined && entry === null) || (cur && entry && cur.value === entry.value && cur.sub === entry.sub)) return prev;
      const next = { ...prev };
      if (entry === null) delete next[key];
      else next[key] = entry;
      return next;
    });
  }, []);
  const value = useMemo(() => ({ entries, publish }), [entries, publish]);
  return <SummaryContext.Provider value={value}>{children}</SummaryContext.Provider>;
}

/** 區段交出摘要卡的一格（null＝這次沒有值） */
export function usePublishSummary(key: SummaryKey, entry: SummaryEntry | null): void {
  const publish = useContext(SummaryContext)?.publish;
  const v = entry?.value;
  const s = entry?.sub;
  useEffect(() => {
    publish?.(key, v === undefined ? null : { value: v, ...(s ? { sub: s } : {}) });
  }, [publish, key, v, s]);
  useEffect(() => () => publish?.(key, null), [publish, key]);
}

export function SummaryCard({ deselected = [] }: { deselected?: readonly string[] }) {
  const ctx = useContext(SummaryContext);
  // 任務 P8-9：只顯示「要算哪些」有勾的項目
  const shown = ORDER.filter(([k]) => ctx?.entries[k] && !deselected.includes(SUMMARY_ITEM[k]));
  if (!ctx || shown.length === 0) return null;
  return (
    <section className="card summary-card" aria-label="重點摘要">
      <h2>重點摘要</h2>
      {shown.map(([k, label]) => {
        const e = ctx.entries[k] as SummaryEntry;
        return (
          <div key={k} className="summary-tile">
            <span className="summary-label">{label}</span>
            <span className="summary-value">{e.value}</span>
            {e.sub && <span className="summary-sub">{e.sub}</span>}
          </div>
        );
      })}
    </section>
  );
}
