// 塗佈預測的設定（任務 P11-1）：勾選的底材、膜的條件與選填的實測值。純資料與純函式，Node 即可測試；不計算化學量。
// 存在分析設定裡，只跟著使用者自己的配方檔走。舊配方沒有這個欄位＝預設（只勾矽晶圓，全部留空）。
import substratesCsv from '../../data/substrates.csv?raw';
import { groupSubstrates, readSubstrates, type SubstrateOption } from '../../core/data/substrates';

export const SUBSTRATES = readSubstrates(substratesCsv);
export const SUBSTRATE_GROUPS = groupSubstrates(SUBSTRATES);
const ALL: readonly SubstrateOption[] = SUBSTRATES.flatMap((s) => (s.withHmds ? [s, s.withHmds] : [s]));
const BY_ID = new Map(ALL.map((s) => [s.id, s]));
export const substrateOf = (id: string): SubstrateOption | undefined => BY_ID.get(id);

/** 一種底材（含處理狀態）的選填實測值；全部是原文，空白＝用內建值或理論值 */
export interface SubstrateInputs {
  water: string;
  diiodo: string;
  n: string;
  layer: string;
  /** 目前這個配方的溶液在該底材上的接觸角 */
  solution: string;
}
export const emptySubstrateInputs: SubstrateInputs = { water: '', diiodo: '', n: '', layer: '', solution: '' };

export interface CoatingSettings {
  substrates: string[];
  filmNmText: string;
  bakeText: string;
  filmNText: string;
  solutionGammaText: string;
  inputs: Record<string, SubstrateInputs>;
}

export const DEFAULT_SUBSTRATES: readonly string[] = ['si'];
export const defaultCoating = (): CoatingSettings => ({ substrates: [...DEFAULT_SUBSTRATES], filmNmText: '', bakeText: '', filmNText: '', solutionGammaText: '', inputs: {} });

const isRec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): string => (typeof v === 'string' ? v : '');

/** 依底材表的順序排好、去掉不認得的 id */
const inOrder = (ids: ReadonlySet<string>): string[] => ALL.filter((s) => ids.has(s.id)).map((s) => s.id);

export function coatingFromSaved(raw: unknown): CoatingSettings {
  const d = defaultCoating();
  if (!isRec(raw)) return d;
  const inputs: Record<string, SubstrateInputs> = {};
  if (isRec(raw.inputs)) {
    for (const [id, v] of Object.entries(raw.inputs)) {
      if (!BY_ID.has(id) || !isRec(v)) continue;
      const f: SubstrateInputs = { water: text(v.water), diiodo: text(v.diiodo), n: text(v.n), layer: text(v.layer), solution: text(v.solution) };
      if (Object.values(f).some((x) => x.trim() !== '')) inputs[id] = f;
    }
  }
  return {
    substrates: Array.isArray(raw.substrates) ? inOrder(new Set(raw.substrates.filter((x): x is string => typeof x === 'string'))) : d.substrates,
    filmNmText: text(raw.filmNmText),
    bakeText: text(raw.bakeText),
    filmNText: text(raw.filmNText),
    solutionGammaText: text(raw.solutionGammaText),
    inputs,
  };
}

export function toggleSubstrate(s: CoatingSettings, id: string, on: boolean): CoatingSettings {
  const next = new Set(s.substrates);
  if (on) next.add(id);
  else next.delete(id);
  return { ...s, substrates: inOrder(next) };
}

export function setSubstrateInput(s: CoatingSettings, id: string, patch: Partial<SubstrateInputs>): CoatingSettings {
  return { ...s, inputs: { ...s.inputs, [id]: { ...(s.inputs[id] ?? emptySubstrateInputs), ...patch } } };
}

/** 水與二碘甲烷接觸角要一起填 */
export function anglePairError(f: SubstrateInputs): string | null {
  return (f.water.trim() === '') !== (f.diiodo.trim() === '') ? '水與二碘甲烷接觸角要一起填' : null;
}
