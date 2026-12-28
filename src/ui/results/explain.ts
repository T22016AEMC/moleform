// 點一個數字才顯示的說明（任務 P8-16 第 4 點）：狀態詞、方法、出處、簡式、± 的來源、限制、審核狀態，最後是模型名稱與統一備註（AGENTS 鐵則 2）。
// 純函式，Node 即可測試；內容取自各結果原本的「來源與說明」，只改擺放位置。
import { UNIFIED_NOTE } from '../../core/result';
import { formatValue } from './numberFormat';
import type { ResultItem } from './ResultList';
import { methodOf, pmLine } from '../../core/methods/catalog';
import { pmText, STATUS_MEANING, statusWord } from './vocabulary';
import { scrubText } from './scrub';

export interface Explanation {
  title: string;
  status: string;
  /** 方法名稱（目錄）；沒有方法（缺值）為空字串 */
  method: string;
  methodId?: string;
  /** 方法的預估誤差一行（目錄，讀校準結果檔）；沒有為空字串 */
  pm: string;
  /** 方法的一行限制（目錄） */
  limit: string;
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
  const pm = it.belowOnly ? null : it.pm ?? (word === '估算值' ? pmText(undefined, raw) : null);
  const d = formatValue(it.value as number | string, it.unit, pm, it.range);
  const unit = d.unit;
  const main = unit ? `${d.text} ${unit}` : d.text;
  if (it.belowOnly) return { text: `約 ${main} 以下`, word }; // 任務 P8-42 D
  return { text: it.approx ? `${main}（約 ${it.approx}${unit ? ` ${unit}` : ''}）` : main, word };
}

/**
 * 方法的通用說明（來源、方法名稱、誤差的來源說明）搬到「計算方法」頁；結果頁只留這個數字自己的內容。
 * 這些開頭的說明行是各結果原本放在「來源與說明」的通用文字，點數字時不再重複顯示。
 */
const GENERIC_PREFIX = /^(方法|模型|來源|估算方法|公式|出處|誤差|預估誤差(\s*±|[：:]))/;
const isGeneric = (d: string) => GENERIC_PREFIX.test(d.trim());

export function explainItem(it: ResultItem): Explanation {
  const missing = it.value === null;
  const word = statusWord(it.status, missing, it.reason);
  const raw = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const m = methodOf(it.methodId);
  const lines: string[] = [];
  if (missing && it.reason) lines.push(`${word === '不適用' ? '' : '缺值原因：'}${it.reason}`);
  if (!missing) {
    const d = formatValue(it.value as number | string, it.unit, it.pm ?? (word === '估算值' ? pmText(undefined, raw) : null), it.range);
    if (d.original) lines.push(`原單位：${d.original}`);
    if (d.rangeText) lines.push(`範圍：${d.rangeText}${d.unit ? ` ${d.unit}` : ''}`);
    if (it.approx) lines.push(`誤差是倍數，不是加減：約 ${it.approx}${d.unit ? ` ${d.unit}` : ''}（算值除以 ${it.approxFactor ?? '2.5'} 到乘以 ${it.approxFactor ?? '2.5'}）`);
  }
  if (!missing && it.reason && !raw.includes(it.reason)) lines.push(it.reason);
  for (const d of raw) if (!lines.includes(d) && !isGeneric(d)) lines.push(d);
  const pm = m ? pmLine(m) : '';
  return {
    title: it.label,
    status: `${word}（${STATUS_MEANING[word]}）`,
    method: m?.name ?? '',
    methodId: m?.id,
    pm: pm === '—' ? '' : pm,
    limit: m?.limit ?? '',
    lines: lines.map(scrubText).filter((l): l is string => l !== null), // 任務 P8-51：不放任務編號、檔名、「參考趨勢」「待審」
    note: UNIFIED_NOTE,
  };
}
