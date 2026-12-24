// 優化頁 A「問題提示」的規則（任務 P8-31 第 5、6 點）：只讀結果頁已發布的列（ResultItem 與它的 meta），不另寫任何物性公式。
// 純資料與純函式，Node 即可測試。門檻（10 %、0.9–1.1、100 °C、20 %）是程式的經驗門檻，不是文獻依據，說明裡寫明。
import { CARBOXYL_A2_ADVICE, CARBOXYL_SOLUBILITY_NOTE } from '../../core/polymer/acidSolubility';
import type { DetailEntry, FormulaEntry } from '../results/layout';
import type { ResultItem } from '../results/ResultList';
import { sig } from '../results/numberFormat';
import { durationText } from '../crosslink/kineticsItems';

export type RuleId = 'A1' | 'A2' | 'A3' | 'A4' | 'A5' | 'A6' | 'A7' | 'A8';

/** 經驗門檻（程式的規則，不是文獻值）；改這裡就改了規則 */
export const THRESHOLDS = {
  /** A4：當量比偏離 1 超過這個比例 */
  ratioDeviation: 0.1,
  /** A3：RED 在這個範圍內視為邊界 */
  redBoundary: [0.9, 1.1] as const,
  /** A6：固化溫度 ≥ 分解溫度（分析設定選的 TdX）− 這個值（°C） */
  tdMarginC: 100,
  /** A7：± 超過值的這個比例 */
  uncertaintyRatio: 0.2,
  /** A8（任務 P8-45）：估算的硬化後反應程度低於這個值（%） */
  conversionLowPct: 80,
} as const;

export const EMPIRICAL_NOTE = '經驗門檻：這是程式的經驗規則，不是文獻依據';

export interface Suggestion {
  rule: RuleId;
  /** 同一條規則可有多列（每個聚合物或成分一列） */
  id: string;
  /** 問題（白話） */
  problem: string;
  /** 依據：結果頁哪一列、什麼數值；key 是結果頁那一列（ResultItem.key），點了跳過去 */
  basis: { label: string; text: string; key: string | null };
  /** 建議（白話） */
  advice: string;
  /** 補充說明（A3 的加註、經驗門檻） */
  note?: string;
}

export interface RuleInput {
  formula: readonly FormulaEntry[];
  detail: readonly DetailEntry[];
  /** 上次分析時的設定文字（反應完成度、硬化溫度） */
  conversionText: string;
  cureTempText: string;
  /** Solid 區的成分 id（A6 只比 Solid 成分） */
  solidIds: ReadonlySet<string>;
  /** 聚合物成分 id → 名稱（問題的說明用；沒有就用結果頁列名） */
  polymerNames?: Readonly<Record<string, string>>;
}

const num = (v: unknown): number | null => {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  if (typeof v === 'string' && v.trim() !== '') {
    const x = Number(v);
    return Number.isFinite(x) ? x : null;
  }
  return null;
};

const metaNum = (it: ResultItem, k: string) => num(it.meta?.[k]);

function formulaItems(input: RuleInput, place: string): ResultItem[] {
  return input.formula.filter((e) => e.place === place).map((e) => e.item);
}

// ---------- 各規則 ----------

/** 反應判定那一列的 meta.missingPartners（JSON 字串，meta 只放純量）；格式不對回空陣列 */
function parseMissingPartners(v: unknown): { group?: unknown; needs?: unknown }[] {
  if (typeof v !== 'string') return [];
  try {
    const x: unknown = JSON.parse(v);
    return Array.isArray(x) ? (x as { group?: unknown; needs?: unknown }[]) : [];
  } catch {
    return [];
  }
}

/** A1 反應：反應判定「可能不反應」，或催化劑檢查判定缺催化劑；建議用催化劑檢查已有的類別與起始溫度 */
function ruleA1(input: RuleInput): Suggestion[] {
  const out: Suggestion[] = [];
  const pairs = formulaItems(input, 'rxn-pair');
  for (const it of pairs) {
    if (it.meta?.level !== 'warn') continue;
    const cls = String(it.meta.catalystClass ?? '');
    const role = String(it.meta.catalystRole ?? '');
    const added = it.meta.catalystAdded === true;
    const onset = metaNum(it, 'onsetC');
    // 任務 P8-39：起始溫度是依硬化時間換算過的值（結果頁「交聯起始溫度」同一個）；換算過的附 ± 15 °C
    const onsetPm = metaNum(it, 'onsetPmC');
    const onsetText = onset === null ? null : `約 ${sig(onset)}${onsetPm === null ? '' : ` ± ${sig(onsetPm)}`} °C`;
    const name = String(it.meta.reactionName ?? it.label);
    let advice: string;
    if (role === '必需' && !added) advice = `加入「${cls}」類的成分（這個反應需要它）`;
    else if (role === '加速' && !added) advice = onsetText ? `加入「${cls}」類的成分，或把硬化溫度提高到 ${onsetText}以上` : `加入「${cls}」類的成分`;
    else advice = onsetText ? `把硬化溫度提高到 ${onsetText}以上` : '確認這個反應的起始溫度後調整硬化溫度';
    out.push({
      rule: 'A1',
      id: `A1-${it.key}`,
      problem: `「${name}」可能不會反應`,
      basis: { label: '反應細節— 反應配對', text: String(it.meta.text ?? it.value ?? ''), key: it.key },
      advice,
    });
  }
  // 任務 P8-46：有已認出、但缺搭配成分的官能基（沒有配對，或有配對但另有一部分沒配到）：建議加入搭配成分；已有同義的建議（同一個搭配）不重複
  const verdict = formulaItems(input, 'verdict')[0];
  const missing = parseMissingPartners(verdict?.meta?.missingPartners);
  const seen = new Set<string>();
  for (const m of missing) {
    const group = String(m.group ?? '');
    const needs = String(m.needs ?? '');
    if (group === '' || needs === '' || seen.has(group) || out.some((s) => s.advice.includes(needs))) continue;
    seen.add(group);
    out.push({
      rule: 'A1',
      id: `A1-missing-${group}`,
      problem: `「${group}」缺少搭配成分，不會進入反應`,
      basis: { label: '反應判定', text: String(verdict.value ?? ''), key: verdict.key },
      advice: `加入${needs}`,
    });
  }
  if (out.length === 0) {
    const v = verdict;
    if (v && typeof v.value === 'string' && v.value.includes('可能不反應')) {
      out.push({ rule: 'A1', id: 'A1-verdict', problem: '反應判定是「可能不反應」', basis: { label: '反應判定', text: v.value, key: v.key }, advice: '看反應細節裡每個配對的判定，補上缺少的催化劑或調整硬化溫度' });
    }
  }
  return out;
}

interface SolRow {
  key: string;
  polymerId: string | null;
  name: string;
  red: number;
  r0Default: boolean;
  text: string;
  /** 任務 P8-33：含羧酸的聚合物遇到強氫鍵受體溶劑（結果頁溶解性那一格的 meta） */
  carboxylNote: boolean;
}

function solubilityRows(input: RuleInput): SolRow[] {
  const rows: SolRow[] = [];
  for (const it of formulaItems(input, 'solubility')) {
    const red = metaNum(it, 'red');
    if (red === null) continue;
    const pid = typeof it.meta?.polymerId === 'string' ? it.meta.polymerId : null;
    const name = (pid !== null ? input.polymerNames?.[pid] : undefined) ?? it.label.replace(/^溶解性—\s*/, '').replace(/^溶解性$/, '聚合物');
    rows.push({ key: it.key, polymerId: pid, name, red, r0Default: it.meta?.r0Default === true, text: typeof it.value === 'string' ? it.value : `RED ${sig(red)}`, carboxylNote: it.meta?.carboxylNote === true });
  }
  return rows;
}

/** A2 溶解性：任一聚合物對配方溶劑的 RED ≥ 1 */
function ruleA2(input: RuleInput): Suggestion[] {
  return solubilityRows(input)
    .filter((r) => r.red >= 1)
    .map((r) => ({
      rule: 'A2' as const,
      id: `A2-${r.key}`,
      problem: `配方的溶劑可能溶不了「${r.name}」`,
      basis: { label: '溶解性', text: `RED ${r.red.toFixed(2)}（1 以上可能不易溶解（參考））`, key: r.key },
      // 任務 P8-33：含羧酸的聚合物遇到強氫鍵受體溶劑時，HSP 的 RED 可能明顯偏大：建議改成實際溶解確認，不再寫「換溶劑」
      advice: r.carboxylNote ? CARBOXYL_A2_ADVICE : '這個溶劑可能溶不了，見下方 B 溶劑建議',
      ...(r.carboxylNote ? { note: CARBOXYL_SOLUBILITY_NOTE } : {}),
    }));
}

/** A3 溶解性邊界：RED 在 0.9–1.1，或該聚合物的 HSP 沒有 ±，或 R0 是預設值 */
function ruleA3(input: RuleInput): Suggestion[] {
  const out: Suggestion[] = [];
  const [lo, hi] = THRESHOLDS.redBoundary;
  for (const r of solubilityRows(input)) {
    const hsp = r.polymerId === null ? undefined : input.detail.find((d) => d.item.key === `hsp-${r.polymerId}`)?.item;
    const noPm = hsp !== undefined && hsp.meta?.hasPm === false;
    const boundary = r.red >= lo && r.red <= hi;
    if (!boundary && !noPm && !r.r0Default) continue;
    const why = [boundary ? `RED ${r.red.toFixed(2)} 在 ${lo}–${hi} 之間` : null, noPm ? '聚合物的 HSP 沒有 ±' : null, r.r0Default ? 'R0 是預設值（不是這個聚合物的值）' : null].filter((x): x is string => x !== null);
    out.push({
      rule: 'A3',
      id: `A3-${r.key}`,
      problem: `「${r.name}」的溶解性結論在邊界或依賴預設值`,
      basis: { label: '溶解性', text: why.join('；'), key: r.key },
      advice: '結論在邊界或依賴預設值，僅供參考，建議實際溶解確認',
      note: `${EMPIRICAL_NOTE}（RED ${lo}–${hi} 的邊界帶）`,
    });
  }
  return out;
}

/** A4 配比：當量比（B 側／A 側）偏離 1 超過 10 % */
function ruleA4(input: RuleInput): Suggestion[] {
  const it = formulaItems(input, 'excess')[0];
  const ratio = it ? metaNum(it, 'ratio') : null;
  if (!it || ratio === null || !(Math.abs(ratio - 1) > THRESHOLDS.ratioDeviation + 1e-9)) return [];
  return [
    {
      rule: 'A4',
      id: 'A4',
      problem: '兩類反應官能基的量差太多',
      basis: { label: it.label, text: `當量比 ${sig(ratio)}（偏離 1 約 ${sig(Math.abs(ratio - 1) * 100)} %）`, key: it.key },
      advice: '殘留官能基較多，可用下方 D 找最佳配比調整',
      note: `${EMPIRICAL_NOTE}（偏離 1 超過 ${THRESHOLDS.ratioDeviation * 100} %）`,
    },
  ];
}

/** A5 凝膠：設定的反應完成度低於理論凝膠點。不會凝膠的體系（沒有凝膠點）不觸發 */
function ruleA5(input: RuleInput): Suggestion[] {
  const it = formulaItems(input, 'gel')[0];
  const gel = it ? metaNum(it, 'gelPct') : null;
  const conv = num(input.conversionText);
  if (!it || gel === null || conv === null || !(conv < gel)) return [];
  return [
    {
      rule: 'A5',
      id: 'A5',
      problem: '反應做不到凝膠點，不會形成網路',
      basis: { label: '凝膠點轉化率', text: `設定的反應完成度 ${sig(conv)} %，理論凝膠點 ${sig(gel)} %`, key: it.key },
      advice: '在這個完成度下不會形成網路',
    },
  ];
}

/** 溫度欄位的文字 → °C；空白或不合規定為 null（同反應判定的 cureTempOf） */
export function parseCureTemp(text: string): number | null {
  if (text.trim() === '') return null;
  const v = Number(text.trim());
  return Number.isFinite(v) && v > -273.15 && v <= 2000 ? v : null;
}

const toC = (v: number, unit: string | undefined): number => (unit === 'K' ? v - 273.15 : v);

/** A6 熱：有設固化溫度，且固化溫度 ≥ 任一固體成分的分解溫度 − 100 °C（任務 P8-40：分解溫度用分析設定選的 TdX，預設 Td95） */
function ruleA6(input: RuleInput): Suggestion[] {
  const cure = parseCureTemp(input.cureTempText);
  if (cure === null) return [];
  const out: Suggestion[] = [];
  // 任務 P8-44 C3：有「固化後（環氧網路）」的分解溫度時改用它，沒有時照舊（比各固體成分）
  const cured = input.formula.find((e) => e.place === 'td-cured')?.item;
  const curedC = cured ? metaNum(cured, 'tdC') : null;
  if (cured && curedC !== null) {
    if (!(cure >= curedC - THRESHOLDS.tdMarginC)) return [];
    const tdName = typeof cured.meta?.levelLabel === 'string' ? cured.meta.levelLabel : '';
    const tdText = tdName === '' ? '分解溫度' : `分解溫度 ${tdName}`;
    return [
      {
        rule: 'A6',
        id: 'A6-td-cured',
        problem: `固化溫度接近「固化後（環氧網路）」的${tdText}`,
        basis: { label: cured.label, text: `${tdText} ${sig(curedC)} °C，硬化溫度 ${sig(cure)} °C`, key: cured.key },
        advice: `固化溫度接近固化後環氧網路的${tdText}，建議降低固化溫度，或確認網路在固化溫度下是否穩定`,
        note: `${EMPIRICAL_NOTE}（固化溫度 ≥ ${tdText} − ${THRESHOLDS.tdMarginC} °C）`,
      },
    ];
  }
  for (const d of input.detail) {
    if (!d.item.key.endsWith('-td') || !input.solidIds.has(d.col)) continue;
    const v = num(d.item.value);
    if (v === null) continue;
    const td = toC(v, d.item.unit);
    if (!(cure >= td - THRESHOLDS.tdMarginC)) continue;
    // 分解溫度的名稱（例「Td95（失重 5 %）」）取自結果列名稱，讓說明寫出用的是哪一個
    const tdName = /Td\d+（[^）]*）/.exec(d.item.label)?.[0] ?? '';
    const tdText = tdName === '' ? '分解溫度' : `分解溫度 ${tdName}`;
    out.push({
      rule: 'A6',
      id: `A6-${d.item.key}`,
      problem: `固化溫度接近「${d.colLabel}」的${tdText}`,
      basis: { label: d.item.label, text: `${tdText} ${sig(td)} °C，硬化溫度 ${sig(cure)} °C`, key: d.item.key },
      advice: `固化溫度接近${tdText}，建議降低固化溫度，或確認這個成分在固化溫度下是否穩定`,
      note: `${EMPIRICAL_NOTE}（固化溫度 ≥ ${tdText} − ${THRESHOLDS.tdMarginC} °C）`,
    });
  }
  return out;
}

const UNCERTAIN_KEYS: readonly { suffix: string; mix: string; label: string }[] = [
  { suffix: '-tg', mix: 'mix-tg', label: 'Tg' },
  { suffix: '-density', mix: 'mix-density', label: '密度' },
  { suffix: '-eps', mix: 'mix-eps', label: '介電常數 ε' },
];

/** A7 不確定度：Tg、密度、ε 任一個的 ± 超過值的 20 %（Tg 以 K 計） */
function ruleA7(input: RuleInput): Suggestion[] {
  const out: Suggestion[] = [];
  const items: { item: ResultItem; where: string }[] = [
    ...input.formula.filter((e) => UNCERTAIN_KEYS.some((u) => e.item.key === u.mix)).map((e) => ({ item: e.item, where: '配方' })),
    ...input.detail.filter((d) => UNCERTAIN_KEYS.some((u) => d.item.key.endsWith(u.suffix))).map((d) => ({ item: d.item, where: d.colLabel })),
  ];
  for (const { item, where } of items) {
    const u = UNCERTAIN_KEYS.find((k) => item.key === k.mix || item.key.endsWith(k.suffix));
    let v = num(item.value);
    const pm = num(item.pm);
    if (!u || v === null || pm === null) continue;
    if (u.label === 'Tg' && item.unit === '°C') v += 273.15;
    if (!(v > 0) || !(Math.abs(pm) > THRESHOLDS.uncertaintyRatio * v)) continue;
    out.push({
      rule: 'A7',
      id: `A7-${item.key}`,
      problem: `「${where}」的 ${u.label} 不確定度大`,
      basis: { label: `${u.label}— ${where}`, text: `${sig(v)}${item.unit ? ` ${item.unit === '°C' ? 'K' : item.unit}` : ''} ± ${sig(pm)}（± 是值的 ${sig((Math.abs(pm) / v) * 100)} %）`, key: item.key },
      advice: '這個值的不確定度大，如有文獻值或實測可在成分設定輸入',
      note: `${EMPIRICAL_NOTE}（± 超過值的 ${THRESHOLDS.uncertaintyRatio * 100} %）`,
    });
  }
  return out;
}

/**
 * A8 硬化條件（任務 P8-45）：估算的硬化後反應程度低於 80 %。已玻璃化（Tg 追上硬化溫度）就建議把硬化溫度提高到完全固化 Tg 以上，
 * 否則建議提高硬化溫度，或把硬化時間延長到反應到 95 % 所需的時間（36,000 秒內到不了就只建議提高溫度）。數字取自結果頁「硬化後反應程度」與「反應到 95 % 約需」兩列。
 */
function ruleA8(input: RuleInput): Suggestion[] {
  const it = formulaItems(input, 'cure-conv')[0];
  if (!it || it.value === null) return [];
  const pct = metaNum(it, 'conversionPct');
  if (pct === null || !(pct < THRESHOLDS.conversionLowPct)) return [];
  const lo = metaNum(it, 'fullCureLowC');
  const hi = metaNum(it, 'fullCureHighC');
  const t95 = formulaItems(input, 'cure-t95')[0];
  const t95Sec = t95 ? metaNum(t95, 't95Sec') : null;
  let advice: string;
  if (it.meta?.vitrified === true) {
    advice = lo !== null && hi !== null ? `已玻璃化，延長時間幫助很小：把硬化溫度提高到完全固化 Tg 以上（約 ${Math.round(lo)}–${Math.round(hi)} °C 以上）` : '已玻璃化，延長時間幫助很小：把硬化溫度提高到完全固化 Tg 以上';
  } else if (t95Sec !== null) {
    advice = `提高硬化溫度，或把硬化時間延長到反應到 95 % 所需的時間（約 ${durationText(t95Sec)}）`;
  } else {
    advice = '提高硬化溫度（目前溫度下 36,000 秒內到不了 95 %）';
  }
  return [
    {
      rule: 'A8',
      id: `A8-${it.key}`,
      problem: `依硬化條件估計只反應到約 ${sig(pct)} %`,
      basis: { label: it.label, text: String(it.value), key: it.key },
      advice,
      note: `${EMPIRICAL_NOTE}（估算的反應程度低於 ${THRESHOLDS.conversionLowPct} %）`,
    },
  ];
}

/** 全部規則；沒有觸發任何規則時回傳空陣列 */
export function evaluateRules(input: RuleInput): Suggestion[] {
  return [...ruleA1(input), ...ruleA2(input), ...ruleA3(input), ...ruleA4(input), ...ruleA5(input), ...ruleA6(input), ...ruleA7(input), ...ruleA8(input)];
}

export const NO_ISSUE_TEXT = '沒有發現需要處理的問題';
