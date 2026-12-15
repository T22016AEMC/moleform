// 點一個數字才顯示的說明（任務 P8-16 第 4 點）：狀態詞、方法、出處、簡式、± 的來源、限制、審核狀態，最後是模型名稱與統一備註（AGENTS 鐵則 2）。
// 純函式，Node 即可測試；內容取自各結果原本的「來源與說明」，只改擺放位置。
import { UNIFIED_NOTE } from '../../core/result';
import { formatValue } from './numberFormat';
import type { ResultItem } from './ResultList';
import { methodShort, pmText, STATUS_MEANING, statusWord } from './vocabulary';

export interface Explanation {
  title: string;
  status: string;
  method: string;
  lines: string[];
  note: string;
}

/** 格子裡的字：缺值寫「缺值」、不適用寫「—」，其餘依 P8-16 的數字格式（溫度 °C、熱膨脹 ppm/K、± 2 位有效數字） */
export function cellText(it: ResultItem): { text: string; word: ReturnType<typeof statusWord>; title?: string } {
  const missing = it.value === null;
  const word = statusWord(it.status, missing, it.reason);
  if (word === '不適用') return { text: '—', word, title: `不適用：${(it.reason ?? '').replace(/^不適用[：:]\s*/, '') || '這類成分不算這一項'}` };
  if (missing) return { text: '缺值', word };
  const raw = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const pm = it.pm ?? (word === '估算值' ? pmText(undefined, raw) : null);
  const d = formatValue(it.value as number | string, it.unit, pm, it.range);
  const unit = d.unit;
  return { text: unit ? `${d.text} ${unit}` : d.text, word };
}

export function explainItem(it: ResultItem): Explanation {
  const missing = it.value === null;
  const word = statusWord(it.status, missing, it.reason);
  const raw = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const method = methodShort(it.method, raw, word);
  const lines: string[] = [];
  if (missing && it.reason) lines.push(`${word === '不適用' ? '' : '缺值原因：'}${it.reason}`);
  if (!missing) {
    const d = formatValue(it.value as number | string, it.unit, it.pm ?? (word === '估算值' ? pmText(undefined, raw) : null), it.range);
    if (d.original) lines.push(`原單位：${d.original}`);
    if (d.rangeText) lines.push(`範圍：${d.rangeText}${d.unit ? ` ${d.unit}` : ''}`);
  }
  if (!missing && it.reason && !raw.includes(it.reason)) lines.push(it.reason);
  for (const d of raw) if (!lines.includes(d)) lines.push(d);
  return { title: it.label, status: `${word}（${STATUS_MEANING[word]}）`, method: method || '—', lines, note: UNIFIED_NOTE };
}
