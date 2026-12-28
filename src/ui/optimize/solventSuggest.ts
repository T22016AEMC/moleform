// 優化頁 B「溶劑建議」（任務 P8-31 第 7–11 點）：請求、排序與「套用」（把 Liquid 區換成選定的溶劑）。
// RED、雙溶劑 HSP、沸點、黏度全部由引擎的 /solvent-suggest 算（同結果頁溶解性的函式）；這裡只整理與換算用量。
import type { FormulationOutcome } from '../../core/formulation/types';
import { densitySourceText, type SolventOption } from '../../core/data/solventOptions';
import { validateInput } from '../../worker/client';
import { emptyPolymerEdit } from '../polymer/model';
import type { EditorState, Row } from '../formulation/model';
import type { EngineRequest } from '../engine/propertyRequests';
import { targetActive } from '../formulation/model';
import { candidateFromSolvent, rowFromCandidate } from '../workbench/model';
import type { Planned } from './scanAdjust';
import { roundAmount } from './scanAdjust';

export const SUGGEST_TOP = 10;

export interface SuggestRow {
  kind: 'single' | 'pair';
  solvents: { id: string; nameZh: string; nameEn: string }[];
  /** 各溶劑的體積百分比（單一溶劑為 [100]；雙溶劑加起來 100） */
  volumePct: number[];
  ra: number;
  red: number;
  hsp: { deltaD: number; deltaP: number; deltaH: number };
  boilingPoint: { value: number | null; unit: string }[];
  viscosity: { value: number | null; unit?: string; status?: string; reason?: string; method?: string };
  reviewStatus: 'pending' | 'approved';
  /** 任務 P8-52：含羧酸的聚合物在這個單一溶劑裡靠酸鹼作用溶解（引擎判定）；RED 欄顯示「酸鹼作用」，排在最前面 */
  acidBase?: boolean;
}

export interface SuggestReply {
  r0: { value: number | null; unit: string; source: string };
  r0Default: boolean;
  singles: SuggestRow[];
  pairs: SuggestRow[];
  counts: { solvents: number; pairCandidates: number };
}

/** 共聚物附全部單元（引擎用單元組成算羧酸含量，任務 P8-52） */
export const solventSuggestRequest = (
  smiles: string,
  hsp: { deltaD: number; deltaP: number; deltaH: number },
  polymer?: { units?: readonly { smiles: string; fraction: number }[]; fractionBasis?: string } | null,
): EngineRequest => ({
  path: '/solvent-suggest',
  body: { smiles, polymerHsp: hsp, ...((polymer?.units?.length ?? 0) > 1 ? { units: polymer!.units, ...(polymer!.fractionBasis ? { fractionBasis: polymer!.fractionBasis } : {}) } : {}) },
});

export type SortKey = 'red' | 'boiling' | 'viscosity';
export const SORT_LABEL: Record<SortKey, string> = { red: 'RED（小到大）', boiling: '沸點（低到高）', viscosity: '黏度（低到高）' };

/** 排序用的數字：沸點雙溶劑取較低的那個；缺值排最後 */
function sortValue(r: SuggestRow, key: SortKey): number {
  if (key === 'red') return r.red;
  if (key === 'viscosity') return r.viscosity.value ?? Number.POSITIVE_INFINITY;
  const bps = r.boilingPoint.map((b) => b.value).filter((v): v is number => v !== null);
  return bps.length === r.boilingPoint.length && bps.length > 0 ? Math.min(...bps) : Number.POSITIVE_INFINITY;
}

/** 依選的欄位由小到大排，取前 top 名（同值時依 RED 再依名稱，結果固定）；酸鹼作用的單一溶劑（引擎判定）永遠排在最前面 */
export function topRows(rows: readonly SuggestRow[], key: SortKey, top = SUGGEST_TOP): SuggestRow[] {
  return [...rows]
    .sort((a, b) => Number(b.acidBase === true) - Number(a.acidBase === true) || sortValue(a, key) - sortValue(b, key) || a.red - b.red || a.solvents.map((s) => s.id).join().localeCompare(b.solvents.map((s) => s.id).join()) || a.volumePct[0] - b.volumePct[0])
    .slice(0, top);
}

/** 候選的名稱：「環己酮」「丙酮 ＋ 甲苯（30:70）」 */
export function suggestName(r: SuggestRow): string {
  const names = r.solvents.map((s) => s.nameZh || s.nameEn);
  return r.kind === 'single' ? names[0] : `${names.join(' ＋ ')}（${r.volumePct.join(':')}）`;
}

/** 候選的唯一鍵 */
export const suggestKey = (r: SuggestRow): string => `${r.solvents.map((s) => s.id).join('+')}@${r.volumePct.join(':')}`;

/** 雙溶劑（或單一溶劑）的質量：總質量 × 各溶劑「體積百分比 × 密度」的占比；加起來等於 total（四捨五入到 6 位有效數字之前） */
export function swapMasses(total: number, volumePct: readonly number[], densities: readonly number[]): number[] {
  const weights = volumePct.map((v, i) => (v / 100) * densities[i]);
  const sum = weights.reduce((s, w) => s + w, 0);
  return weights.map((w) => (total * w) / sum);
}

/** 套用：把 Liquid 區換成選定的溶劑；總質量不變，雙溶劑依體積比與各自密度換算成質量。其他成分不動 */
export async function planSolventSwap(state: EditorState, outcome: FormulationOutcome, pick: SuggestRow, options: readonly SolventOption[]): Promise<Planned<EditorState>> {
  const opts = pick.solvents.map((s) => options.find((o) => o.id === s.id));
  if (opts.some((o) => o === undefined)) return { ok: false, reason: '溶劑資料表找不到選定的溶劑' };
  const chosen = opts as SolventOption[];
  if (chosen.some((o) => o.density === null)) return { ok: false, reason: `「${chosen.find((o) => o.density === null)!.nameZh}」沒有密度，雙溶劑的體積比換不成質量` };
  // Liquid 總質量：目前配方的 Liquid 區總量；用目標固含量時用量只是相對比例（總量由目標決定，不會變），任意基準即可
  const relative = targetActive(state);
  const total = relative ? 100 : outcome.results.overall.liquidMass.value;
  if (typeof total !== 'number' || !(total > 0)) return { ok: false, reason: 'Liquid 區沒有實際總質量（請在配方頁填 g 或 Liquid 總重），沒辦法保持總質量不變' };
  const masses = swapMasses(total, pick.volumePct, chosen.map((o) => (o.density as NonNullable<SolventOption['density']>).value));
  const rows: Row[] = [];
  for (let i = 0; i < chosen.length; i++) {
    const o = chosen[i];
    const checked = await validateInput(o.smiles);
    const cand = checked.ok ? candidateFromSolvent(checked.result, o, densitySourceText(o)) : null;
    if (!cand) return { ok: false, reason: `「${o.nameZh || o.nameEn}」的結構驗證沒有完成，請稍後再試` };
    const row = rowFromCandidate('liquid', cand, { name: cand.name ?? o.nameZh, category: 'Solvent', polymerEdit: emptyPolymerEdit() }, state.solidRows.length + state.liquidRows.length);
    rows.push({ ...row, category: i === 0 ? 'Solvent' : 'Co-solvent', amountText: String(roundAmount(masses[i])), amountTouched: true });
  }
  return { ok: true, value: { ...state, liquidUnit: 'g', liquidRows: rows, liquidTotalText: '' } };
}
