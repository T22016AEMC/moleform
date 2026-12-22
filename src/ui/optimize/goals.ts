// 優化頁 C「目標反推」的資料與判定（任務 P8-31 第 12–15 點）：純資料與純函式，Node 即可測試；不計算任何化學量。
// 掃描點的每個物性都是結果頁同一批 ResultItem（由 PointProbe 在每個掃描點重跑結果頁的計算取得），這裡只負責讀值、比目標、整理摘要。
import type { DetailEntry, FormulaEntry } from '../results/layout';
import type { ResultItem } from '../results/ResultList';
import { displayValue, sig } from '../results/numberFormat';

export type GoalProp = 'tg' | 'cureTg' | 'epsilon' | 'moisture' | 'density' | 'cteGlassy' | 'viscosity';
export type GoalOp = 'ge' | 'le';
export type AdjustKind = 'ratio' | 'copolymer' | 'solid';

export interface GoalMeta {
  label: string;
  /** 使用者輸入目標值的單位（與結果頁顯示的單位相同） */
  unit: string;
  /** 取值對象是某個聚合物（CTE）：目標區要有「對象聚合物」選單 */
  perPolymer: boolean;
}

export const GOAL_PROPS: Readonly<Record<GoalProp, GoalMeta>> = {
  tg: { label: '配方 Tg（混合，固化前）', unit: '°C', perPolymer: false },
  cureTg: { label: '完全固化 Tg', unit: '°C', perPolymer: false },
  epsilon: { label: '介電常數 ε（混合）', unit: '', perPolymer: false },
  moisture: { label: '吸濕量（配方）', unit: 'g 水／100 g', perPolymer: false },
  density: { label: '密度（混合）', unit: 'g/cm³', perPolymer: false },
  cteGlassy: { label: '線膨脹係數 CTE（Tg 以下）', unit: 'ppm/K', perPolymer: true },
  // 任務 P8-36：溶液黏度是配方層級的一個值（所有固體成分與溶劑），不選對象聚合物
  viscosity: { label: '溶液黏度（25 °C）', unit: 'mPa·s', perPolymer: false },
};
export const GOAL_ORDER: readonly GoalProp[] = ['tg', 'cureTg', 'epsilon', 'moisture', 'density', 'cteGlassy', 'viscosity'];
export const MAX_GOALS = 4;

export const ADJUST_LABEL: Record<AdjustKind, string> = { ratio: '當量比', copolymer: '共聚物組成', solid: '固含量' };

export interface Goal {
  prop: GoalProp;
  op: GoalOp;
  /** 使用者打的原文（顯示單位）；空白或不是數字＝這個目標還沒設好 */
  valueText: string;
}

/** 優化頁 C 的目標設定（隨配方存檔；舊配方沒有這個欄位時視為未設） */
export interface GoalSettings {
  goals: Goal[];
  adjust: AdjustKind | null;
  /** CTE 的對象聚合物（Solid 區成分 id）；null＝第一個聚合物 */
  polymerId: string | null;
}

export const emptyGoals = (): GoalSettings => ({ goals: [], adjust: null, polymerId: null });

const isRec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

/** 配方檔裡存的目標設定 → GoalSettings；格式不合的欄位略過（沒有欄位＝未設） */
export function goalsFromSaved(raw: unknown): GoalSettings {
  if (!isRec(raw)) return emptyGoals();
  const goals: Goal[] = [];
  if (Array.isArray(raw.goals)) {
    for (const g of raw.goals) {
      if (!isRec(g) || typeof g.prop !== 'string' || !(g.prop in GOAL_PROPS) || (g.op !== 'ge' && g.op !== 'le')) continue;
      if (goals.some((x) => x.prop === g.prop) || goals.length >= MAX_GOALS) continue;
      goals.push({ prop: g.prop as GoalProp, op: g.op, valueText: typeof g.valueText === 'string' ? g.valueText : '' });
    }
  }
  const adjust = raw.adjust === 'ratio' || raw.adjust === 'copolymer' || raw.adjust === 'solid' ? raw.adjust : null;
  return { goals, adjust, polymerId: typeof raw.polymerId === 'string' ? raw.polymerId : null };
}

/** 目標值的數字；空白或不是有限數字為 null */
export function goalNumber(g: Goal): number | null {
  const t = g.valueText.trim();
  if (t === '') return null;
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}

/** 可以開始掃描的條件：至少一個目標、每個目標都有數字、選了調整項 */
export function goalsReady(s: GoalSettings): string | null {
  if (s.goals.length === 0) return '請先加一個目標';
  const bad = s.goals.find((g) => goalNumber(g) === null);
  if (bad) return `「${GOAL_PROPS[bad.prop].label}」的目標值要填數字`;
  if (s.adjust === null) return '請選一個調整項';
  return null;
}

// ---------- 從結果頁的列讀值 ----------

export interface Reading {
  state: 'value' | 'missing';
  /** 顯示單位的數值範圍（單一值 lo＝hi；範圍值取兩端） */
  lo?: number;
  hi?: number;
  /** 格子裡顯示的文字 */
  text: string;
  /** 缺值原因 */
  reason?: string;
}

const NUM = String.raw`-?\d+(?:\.\d+)?(?:e[-+]?\d+)?`;
const RANGE_RE = new RegExp(`^\\s*(${NUM})\\s*(?:～|~|–|—|至)\\s*(${NUM})\\s*$`, 'i');
const NUM_RE = new RegExp(`^\\s*(${NUM})\\s*$`, 'i');

function parseRange(v: number | string): { a: number; b: number } | null {
  if (typeof v === 'number') return Number.isFinite(v) ? { a: v, b: v } : null;
  const n = NUM_RE.exec(v);
  if (n) return { a: Number(n[1]), b: Number(n[1]) };
  const r = RANGE_RE.exec(v);
  return r ? { a: Number(r[1]), b: Number(r[2]) } : null;
}

/** 一個結果列 → 讀值（換成使用者輸入目標的單位） */
export function readItem(item: ResultItem | undefined, noItemReason = '結果頁沒有這一項（可能在「要算哪些」沒勾，或這個配方不適用）'): Reading {
  if (!item) return { state: 'missing', text: '缺值', reason: noItemReason };
  if (item.value === null) return { state: 'missing', text: '缺值', reason: item.reason ?? '算不出' };
  const r = parseRange(item.value);
  if (!r) return { state: 'missing', text: '缺值', reason: typeof item.value === 'string' ? item.value : '算不出' };
  const a = displayValue(r.a, item.unit);
  const b = displayValue(r.b, item.unit);
  const lo = Math.min(a.value, b.value);
  const hi = Math.max(a.value, b.value);
  return { state: 'value', lo, hi, text: lo === hi ? sig(lo) : `${sig(lo)}–${sig(hi)}` };
}

/** 每個目標在結果頁的哪一列（配方層級用鍵，聚合物層級用 id） */
export function goalItem(prop: GoalProp, polymerId: string | null, formula: readonly FormulaEntry[], detail: readonly DetailEntry[]): ResultItem | undefined {
  const byKey = (key: string) => formula.find((e) => e.item.key === key)?.item;
  switch (prop) {
    case 'tg':
      return byKey('mix-tg');
    case 'cureTg':
      return formula.find((e) => e.place === 'cure-tg')?.item;
    case 'epsilon':
      return byKey('mix-eps');
    case 'moisture':
      return byKey('mix-moisture');
    case 'density':
      return byKey('mix-density');
    case 'cteGlassy':
      return polymerId === null ? undefined : detail.find((d) => d.item.key === `${polymerId}-cte-g`)?.item;
    case 'viscosity':
      return byKey('fvisc-solution');
  }
}

// ---------- 比目標 ----------

export type Verdict = { state: 'met' } | { state: 'unmet'; gap: number } | { state: 'missing' };

/**
 * 一個目標對一個讀值的結果。整個範圍都達標才算達標（「≥」看下限、「≤」看上限）；
 * 不達標的相對差距 ＝ 離目標最近那端到目標的距離 ÷ |目標|（目標是 0 時不除）。缺值不算達標也不算不達標。
 */
export function judgeGoal(g: Goal, r: Reading): Verdict {
  const target = goalNumber(g);
  if (r.state === 'missing' || target === null) return { state: 'missing' };
  const lo = r.lo as number;
  const hi = r.hi as number;
  if (g.op === 'ge') {
    if (lo >= target) return { state: 'met' };
    return { state: 'unmet', gap: (target - hi > 0 ? target - hi : 0) / (Math.abs(target) || 1) };
  }
  if (hi <= target) return { state: 'met' };
  return { state: 'unmet', gap: (lo - target > 0 ? lo - target : 0) / (Math.abs(target) || 1) };
}

export interface PointEval {
  verdicts: Verdict[];
  /** 全部目標都有值且都達標 */
  allMet: boolean;
  anyMissing: boolean;
  unmetCount: number;
  /** 未達標目標的相對差距總和 */
  gapSum: number;
}

export function evaluatePoint(goals: readonly Goal[], readings: readonly Reading[]): PointEval {
  const verdicts = goals.map((g, i) => judgeGoal(g, readings[i]));
  const unmet = verdicts.filter((v): v is { state: 'unmet'; gap: number } => v.state === 'unmet');
  const anyMissing = verdicts.some((v) => v.state === 'missing');
  return { verdicts, allMet: !anyMissing && unmet.length === 0 && verdicts.length > 0, anyMissing, unmetCount: unmet.length, gapSum: unmet.reduce((s, v) => s + v.gap, 0) };
}

// ---------- 摘要 ----------

export interface PointX {
  x: number;
  ev: PointEval;
}

/** 連續的達標點合併成範圍（依 x 排序；重複的 x 只算一個；缺值的點不達標，把範圍切開） */
export function meetingRanges(points: readonly PointX[]): { from: number; to: number }[] {
  const sorted = [...points].sort((a, b) => a.x - b.x);
  const uniq: PointX[] = [];
  for (const p of sorted) {
    const last = uniq[uniq.length - 1];
    if (last && last.x === p.x) {
      // 同一個 x：兩個都達標才算達標
      uniq[uniq.length - 1] = { x: p.x, ev: last.ev.allMet && p.ev.allMet ? p.ev : last.ev.allMet ? p.ev : last.ev };
    } else uniq.push(p);
  }
  const out: { from: number; to: number }[] = [];
  let start: number | null = null;
  let prev: number | null = null;
  for (const p of uniq) {
    if (p.ev.allMet) {
      if (start === null) start = p.x;
      prev = p.x;
    } else if (start !== null) {
      out.push({ from: start, to: prev as number });
      start = null;
    }
  }
  if (start !== null) out.push({ from: start, to: prev as number });
  return out;
}

/**
 * 最接近的點：未達標的目標數最少；同數時，未達標目標的相對差距總和最小；再同時取 x 較小的。
 * 有缺值的點不列入比較（缺值既不是達標也不是不達標，不能拿來排名）；沒有任何可比較的點回傳 null。
 */
export function closestPoint<T extends { ev: PointEval }>(points: readonly T[]): T | null {
  const cand = points.filter((p) => !p.ev.anyMissing && p.ev.verdicts.length > 0);
  let best: T | null = null;
  for (const p of cand) {
    if (best === null || p.ev.unmetCount < best.ev.unmetCount || (p.ev.unmetCount === best.ev.unmetCount && p.ev.gapSum < best.ev.gapSum)) best = p;
  }
  return best;
}

/** 範圍文字：「30–100 mol%」「0.8–1.2」；單一點只寫一個數 */
export function rangeLabel(r: { from: number; to: number }, fmt: (x: number) => string, unit: string): string {
  const u = unit ? ` ${unit}` : '';
  return r.from === r.to ? `${fmt(r.from)}${u}` : `${fmt(r.from)}–${fmt(r.to)}${u}`;
}

/** 摘要一行：「符合全部目標的範圍：…」；沒有任何點達標時寫「沒有點符合全部目標」 */
export function summaryLine(points: readonly PointX[], fmt: (x: number) => string, unit: string): string {
  const ranges = meetingRanges(points);
  return ranges.length === 0 ? '沒有點符合全部目標' : `符合全部目標的範圍：${ranges.map((r) => rangeLabel(r, fmt, unit)).join('、')}`;
}
