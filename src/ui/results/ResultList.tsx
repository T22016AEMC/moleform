// 結果頁的條列式顯示（任務 P8-5，PLAN 8A.3 第 13 項；任務 P8-6 改為詞表的狀態）：一項一列（名稱、數值含單位、狀態），來源與說明放在可展開處。
// 缺值的列照樣列出，名稱下一行用白話寫缺什麼、怎麼補（原文放「來源與說明」）。狀態只用詞表的七個詞。只負責排版，不計算。
import type { ReactNode } from 'react';
import { useReportMissing } from './Category';
import { plainText, STATUS_MEANING, statusWord } from './vocabulary';
import './results.css';

export interface ResultItem {
  key: string;
  label: string;
  /** 數字依 digits 格式化；文字原樣顯示；null＝缺值（顯示「—」） */
  value: number | string | null;
  unit?: string;
  /** 狀態：詞表的詞，或引擎／舊卡片的字樣（顯示時一律換成詞表的七個詞，見 vocabulary.ts） */
  status?: string;
  /** 範圍（例如「2.99～3.01」）；數值後面括號顯示 */
  range?: string;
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
  const missing = it.value === null;
  const word = statusWord(it.status, missing, it.reason);
  const reason = it.reason ? plainText(it.reason) : '';
  const details = [
    `狀態：${word}（${STATUS_MEANING[word]}）`,
    ...(it.reason && reason !== it.reason ? [`完整說明：${it.reason}`] : []),
    ...(it.details ?? []),
  ].filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  useReportMissing(word === '缺值');
  const valueText = missing ? '—' : typeof it.value === 'number' ? format(it.value) : it.value;
  return (
    <li className={`result-item${missing ? ' is-missing' : ''}`} data-status={word}>
      <div className="result-line">
        <span className="result-name">{it.label}</span>
        <span className="result-val">
          {valueText}
          {!missing && it.unit ? <span className="result-unit"> {it.unit}</span> : null}
          {it.range ? <span className="result-range">（範圍 {it.range}{it.unit && !missing ? ` ${it.unit}` : ''}）</span> : null}
        </span>
        <span className="result-status">{word}</span>
      </div>
      {reason && <p className="result-reason">{reason}</p>}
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
