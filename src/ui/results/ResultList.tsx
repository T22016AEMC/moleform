// 結果頁的條列式顯示（任務 P8-5，PLAN 8A.3 第 13 項）：一個物性一列（名稱、數值、單位、狀態），來源與說明放在可展開處。
// 缺值的列照樣列出，原因寫在名稱下一行。只負責排版，不計算。
import type { ReactNode } from 'react';
import './results.css';

export interface ResultItem {
  key: string;
  label: string;
  /** 數字依 digits 格式化；文字原樣顯示；null＝缺值（顯示「—」） */
  value: number | string | null;
  unit?: string;
  /** 狀態（例如 predicted、missing、直接計算、理論估算、參考趨勢） */
  status?: string;
  /** 缺值或需要提醒時的原因（名稱下一行） */
  reason?: string;
  /** 來源、模型、說明（可展開）；空字串與 null 略過 */
  details?: (string | null | undefined | false)[];
}

const defaultFormat = (v: number) => String(Number(v.toPrecision(6)));

export function ResultList({ items, label, format = defaultFormat, children }: { items: ResultItem[]; label?: string; format?: (v: number) => string; children?: ReactNode }) {
  if (items.length === 0 && !children) return null;
  return (
    <ul className="result-list" aria-label={label}>
      {items.map((it) => (
        <ResultItemRow key={it.key} item={it} format={format} />
      ))}
      {children}
    </ul>
  );
}

/** 一列（也可直接放進 <ul className="result-list">） */
export function ResultItemRow({ item: it, format = defaultFormat }: { item: ResultItem; format?: (v: number) => string }) {
  const details = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const missing = it.value === null;
  return (
    <li className={`result-item${missing ? ' is-missing' : ''}`}>
      <div className="result-line">
        <span className="result-name">{it.label}</span>
        <span className="result-val">{missing ? '—' : typeof it.value === 'number' ? format(it.value) : it.value}</span>
        <span className="result-unit">{it.unit ?? ''}</span>
        <span className="result-status">{it.status ?? ''}</span>
      </div>
      {it.reason && <p className="result-reason">{it.reason}</p>}
      {details.length > 0 && (
        <details className="result-more">
          <summary>來源與說明</summary>
          <ul>
            {details.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

/** 引擎的量（value／unit／source／status）→ 一列；note 為有值時的補充說明（放可展開處） */
export function quantityItem(
  key: string,
  label: string,
  q: { value: number | null; unit: string; source: string; status: string; reason?: string; note?: string } | null | undefined,
  extra: { reason?: string; details?: (string | null | undefined)[] } = {},
): ResultItem | null {
  if (!q) return null;
  const missing = q.value === null;
  const reason = missing ? extra.reason ?? q.reason : undefined;
  return {
    key,
    label,
    value: q.value,
    unit: q.unit,
    status: q.status,
    ...(reason ? { reason } : {}),
    details: [q.source && q.source !== '—' ? `來源：${q.source}` : null, !missing ? q.note : null, !missing ? extra.reason : null, ...(extra.details ?? [])],
  };
}

export const present = <T,>(items: (T | null | undefined)[]): T[] => items.filter((x): x is T => x !== null && x !== undefined);
