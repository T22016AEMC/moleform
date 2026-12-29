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
  /** 任務 P9-1：直接顯示的說明行 */
  lines: string[];
  /** 任務 P9-1：收進「計算過程」（預設收合）的說明行；沒有就是空陣列 */
  process: string[];
  note: string;
}

/** 任務 P9-1：說明的全部行（直接顯示的＋收進「計算過程」的）；測試與搜尋用 */
export const allExplainLines = (e: Pick<Explanation, 'lines' | 'process'>): string[] => [...e.lines, ...e.process];

/** 任務 P9-1：沒有 brief 時，說明超過 4 行就只直接顯示前 3 行 */
export const EXPLAIN_MAX_LINES = 4;
export const EXPLAIN_SHOWN_WHEN_LONG = 3;

/**
 * 任務 P9-1：說明行的分法。缺值：全部直接顯示。有 brief：顯示 brief，其餘收進計算過程。
 * 沒有 brief：4 行以內全部顯示；超過 4 行顯示前 3 行，其餘收進計算過程。
 */
export function splitExplainLines(lines: readonly string[], brief: readonly string[] | undefined, missing: boolean): { lines: string[]; process: string[] } {
  if (missing) return { lines: [...lines], process: [] };
  if (brief && brief.length > 0) return { lines: [...brief], process: [...lines] };
  if (lines.length <= EXPLAIN_MAX_LINES) return { lines: [...lines], process: [] };
  return { lines: lines.slice(0, EXPLAIN_SHOWN_WHEN_LONG), process: lines.slice(EXPLAIN_SHOWN_WHEN_LONG) };
}

/** 任務 P9-1：「預估誤差」那一行。有 pm 又有 pmBasis：「± 15 °C（依 10 個公開環氧網路檢驗）」；否則照舊用目錄的文字 */
export function pmExplainText(it: Pick<ResultItem, 'pm' | 'pmBasis' | 'unit'>, catalogLine: string): string {
  const pm = it.pm !== undefined ? Number(it.pm) : NaN;
  if (Number.isFinite(pm) && it.pmBasis !== undefined && it.pmBasis.trim() !== '') {
    const unit = it.unit ? ` ${it.unit}` : '';
    return `± ${String(Number(pm.toPrecision(3)))}${unit}（${it.pmBasis.trim()}）`;
  }
  return catalogLine;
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

const SINGLE_NUMBER = /^(-?\d+(?:\.\d+)?(?:e[-+]?\d+)?)(?: ± (\d+(?:\.\d+)?(?:e[-+]?\d+)?))?$/i;

/**
 * 任務 P9-1（匯出 CSV）：一格的「數值」「誤差」「單位」，取 formatValue 轉換後的值（和畫面同一套換算與取位）。
 * 不是單一數字（範圍、文字、倍數誤差、只有上限）時「數值」「誤差」留空；缺值與不適用三欄都空。
 */
export function cellParts(it: ResultItem): { value: string; pm: string; unit: string } {
  const none = { value: '', pm: '', unit: '' };
  const missing = it.value === null;
  const word = statusWord(it.status, missing, it.reason);
  if (word === '不適用' || missing) return none;
  const raw = (it.details ?? []).filter((d): d is string => typeof d === 'string' && d.trim() !== '');
  const pm = it.belowOnly ? null : it.pm ?? (word === '估算值' ? pmText(undefined, raw) : null);
  const d = formatValue(it.value as number | string, it.unit, pm, it.range);
  if (it.belowOnly || it.approx) return { value: '', pm: '', unit: d.unit };
  const m = SINGLE_NUMBER.exec(d.text);
  return { value: m ? m[1] : '', pm: m && m[2] ? m[2] : '', unit: d.unit };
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
  const catalogPm = m ? pmLine(m) : '';
  const pm = pmExplainText(it, catalogPm === '—' ? '' : catalogPm);
  const clean = lines.map(scrubText).filter((l): l is string => l !== null); // 任務 P8-51：不放任務編號、檔名、「參考趨勢」「待審」
  const split = splitExplainLines(clean, it.brief, missing);
  return {
    title: it.label,
    status: `${word}（${STATUS_MEANING[word]}）`,
    method: m?.name ?? '',
    methodId: m?.id,
    pm,
    limit: m?.limit ?? '',
    lines: split.lines,
    process: split.process,
    note: UNIFIED_NOTE,
  };
}
