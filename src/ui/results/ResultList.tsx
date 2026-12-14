// 結果頁的條列式顯示（任務 P8-5；P8-6 改為詞表的狀態；任務 P8-9 精簡，D77）。
// 每一列只顯示四樣：名稱｜數值（估算值附「±預估誤差」）｜狀態詞｜一行方法名稱（20 字以內）；
// 「來源與說明」預設收合，裡面有模型名稱與統一備註（AGENTS 鐵則 2）。不適用、選用沒填、算不出的列依 Category 的規則隱藏。只負責排版，不計算。
import type { ReactNode } from 'react';
import { UNIFIED_NOTE } from '../../core/result';
import { useRowVisibility } from './Category';
import { methodShort, plainText, pmText, roundToUncertainty, rowVisibility, STATUS_MEANING, statusWord } from './vocabulary';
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
  /** 缺值或需要提醒時的原因（只在缺值時顯示在名稱下一行） */
  reason?: string;
  /** 來源、模型、說明（可展開）；空字串與 null 略過 */
  details?: (string | null | undefined | false)[];
  /** 一行方法名稱（20 字以內）；省略時由來源與說明推得 */
  method?: string;
  /** 「±預估誤差」的數字（不含單位）；省略時由說明的「預估誤差 ±X」推得 */
  pm?: string;
  /** 需要使用者另外填數字才算的選用項目（沒填時不顯示） */
  optional?: boolean;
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
  const visible = useRowVisibility(rowVisibility(word, missing, it.optional, it.reason));
  if (!visible) return null;
  const reason = it.reason ? plainText(it.reason) : '';
  const raw = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const method = methodShort(it.method, raw, word);
  const pmRaw = word === '估算值' && !missing ? pmText(it.pm, raw) : null;
  const details = [
    `狀態：${word}（${STATUS_MEANING[word]}）`,
    ...(it.reason && reason !== it.reason ? [`完整說明：${it.reason}`] : []),
    ...raw,
    UNIFIED_NOTE,
  ];
  const formatted = missing ? '—' : typeof it.value === 'number' ? format(it.value) : it.value;
  // 任務 P8-10：有 ± 時數值只顯示到 ± 所能支撐的位數
  const numeric = typeof it.value === 'number' ? it.value : typeof it.value === 'string' && /^-?[0-9.]+(e-?[0-9]+)?$/.test(it.value.trim()) ? Number(it.value) : null;
  const rounded = pmRaw !== null && numeric !== null ? roundToUncertainty(numeric, Number(pmRaw)) : null;
  const valueText = rounded ? rounded.value : formatted;
  const pm = rounded ? rounded.pm : pmRaw;
  return (
    <li className={`result-item${missing ? ' is-missing' : ''}`} data-status={word}>
      <div className="result-line">
        <span className="result-name">{it.label}</span>
        <span className="result-val">
          {valueText}
          {pm ? <span className="result-pm"> ±{pm}</span> : null}
          {!missing && it.unit ? <span className="result-unit"> {it.unit}</span> : null}
          {it.range ? <span className="result-range">（範圍 {it.range}{it.unit && !missing ? ` ${it.unit}` : ''}）</span> : null}
        </span>
        <span className="result-status">{word}</span>
        <span className="result-method">{method}</span>
      </div>
      {missing && reason && <p className="result-reason">{reason}</p>}
      <details className="result-more">
        <summary>來源與說明</summary>
        <ul>
          {details.map((d, i) => (
            <li key={i}>{d}</li>
          ))}
        </ul>
      </details>
    </li>
  );
}

/** 引擎的量（value／unit／source／status）→ 一列；note 為有值時的補充說明（放可展開處） */
export function quantityItem(
  key: string,
  label: string,
  q: { value: number | null; unit: string; source: string; status: string; reason?: string; note?: string; uncertainty?: { value: number } | null } | null | undefined,
  extra: { reason?: string; details?: (string | null | undefined)[]; optional?: boolean } = {},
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
    ...(q.uncertainty ? { pm: `${Number(q.uncertainty.value.toPrecision(3))}` } : {}),
    ...(extra.optional ? { optional: true } : {}),
    details: [q.source && q.source !== '—' ? `來源：${q.source}` : null, !missing ? q.note : null, !missing ? extra.reason : null, ...(extra.details ?? [])],
  };
}

export const present = <T,>(items: (T | null | undefined)[]): T[] => items.filter((x): x is T => x !== null && x !== undefined);
