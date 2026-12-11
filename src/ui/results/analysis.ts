// 「分析」按鈕與結果頁的狀態（任務 P8-5，PLAN 8A.3）：配方頁只放分析前的設定，按「分析」才計算；
// 分析當下的配方與設定存成一份快照，結果頁只用這份快照計算與顯示。之後設定改了 → 標「已過期」，不自動重算。
// 純資料與純函式，Node 即可測試；不計算任何化學量。
import { DEFAULT_CURE_TEMP_TEXT } from '../crosslink/cureText';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { defaultDeselected, deselectedFromSaved } from './selection';
import { DEFAULT_RH } from '../engine/propertyRequests';
import type { SolventChoice } from '../engine/solventRequests';
import { emptyPolymerFields, type AndradeFields, type PolymerViscosityFields } from '../engine/viscositySurfaceRequests';

/**
 * 原本放在各結果卡片裡、會改變計算結果的輸入（規則：會改變結果的輸入一律放配方頁）。
 * 成分的選擇（polymerId 等）為 null＝取第一個符合的成分（與原本卡片的預設相同）。掃描範圍的文字空白＝自動（包含目前配方的當量比）。
 */
export interface AnalysisSettings {
  /** 限量官能基轉化率（%） */
  conversionText: string;
  /** 硬化溫度（°C）；空白＝不指定 */
  cureTempText: string;
  /** 比例掃描的目標物性與方向（SCAN_OPTIONS 的索引） */
  scanOptionIndex: number;
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
  /** 吸濕性的相對濕度 */
  rh: number;
  /** 溶解性：聚合物成分與（混合）溶劑 */
  solubilityPolymerId: string | null;
  solubilitySolvent: SolventChoice;
  /** 黏度：指定溫度、各溶劑的 Andrade 參數、溶液黏度的聚合物成分與使用者輸入 */
  viscosityTemperatureText: string;
  andrade: Record<string, AndradeFields>;
  viscosityPolymerId: string | null;
  viscosityFields: PolymerViscosityFields;
  /** 表面與潤濕：聚合物成分、液體（配方的 Liquid 成分或書的液體表）、指定溫度 */
  surfacePolymerId: string | null;
  /** '' ＝預設（第一個 Liquid 成分，沒有時取書的液體表第一列） */
  surfaceLiquidKey: string;
  surfaceTemperatureText: string;
  /** 「要算哪些」沒勾的項目（任務 P8-9 第 10a 點）；舊配方沒有＝全勾（較久項目除外） */
  deselected: string[];
}

export const defaultAnalysisSettings = (): AnalysisSettings => ({
  conversionText: '100',
  cureTempText: DEFAULT_CURE_TEMP_TEXT,
  scanOptionIndex: 0,
  scanMinText: '',
  scanMaxText: '',
  scanPointsText: '',
  rh: DEFAULT_RH,
  solubilityPolymerId: null,
  solubilitySolvent: { kind: 'liquid' },
  viscosityTemperatureText: '',
  andrade: {},
  viscosityPolymerId: null,
  viscosityFields: emptyPolymerFields,
  surfacePolymerId: null,
  surfaceLiquidKey: '',
  surfaceTemperatureText: '',
  deselected: defaultDeselected(),
});

const isRec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const textOr = (v: unknown, d: string) => (typeof v === 'string' ? v : d);
const idOr = (v: unknown, d: string | null) => (typeof v === 'string' || v === null ? v : d);
function fieldsOf<T extends object>(v: unknown, d: T): T {
  if (!isRec(v)) return { ...d };
  const out = { ...d } as Record<string, unknown>;
  for (const k of Object.keys(d)) if (typeof v[k] === 'string') out[k] = v[k];
  return out as T;
}

/**
 * 配方檔裡存的分析設定（任務 P8-6）→ AnalysisSettings。舊配方沒有這個欄位、或某個欄位格式不合時，該欄位用預設值。
 * 成分的選擇（polymerId 等）存的是成分 id；配方檔保留成分 id，所以重開後仍指向同一個成分。
 */
export function settingsFromSaved(raw: unknown): AnalysisSettings {
  const d = defaultAnalysisSettings();
  if (!isRec(raw)) return d;
  const solvent = raw.solubilitySolvent;
  const andrade: Record<string, AndradeFields> = {};
  if (isRec(raw.andrade)) {
    for (const [k, v] of Object.entries(raw.andrade)) {
      const f = fieldsOf<AndradeFields>(v, { mode: 'none', b: '', e: '', t1: '', v1: '', t2: '', v2: '' });
      andrade[k] = { ...f, mode: f.mode === 'be' || f.mode === 'points' ? f.mode : 'none' };
    }
  }
  return {
    conversionText: textOr(raw.conversionText, d.conversionText),
    cureTempText: textOr(raw.cureTempText, d.cureTempText),
    scanOptionIndex: typeof raw.scanOptionIndex === 'number' && Number.isInteger(raw.scanOptionIndex) && raw.scanOptionIndex >= 0 ? raw.scanOptionIndex : d.scanOptionIndex,
    scanMinText: textOr(raw.scanMinText, d.scanMinText),
    scanMaxText: textOr(raw.scanMaxText, d.scanMaxText),
    scanPointsText: textOr(raw.scanPointsText, d.scanPointsText),
    rh: typeof raw.rh === 'number' && Number.isFinite(raw.rh) ? raw.rh : d.rh,
    solubilityPolymerId: idOr(raw.solubilityPolymerId, d.solubilityPolymerId),
    solubilitySolvent: isRec(solvent) && solvent.kind === 'solvent' && typeof solvent.id === 'string' ? { kind: 'solvent', id: solvent.id } : d.solubilitySolvent,
    viscosityTemperatureText: textOr(raw.viscosityTemperatureText, d.viscosityTemperatureText),
    andrade,
    viscosityPolymerId: idOr(raw.viscosityPolymerId, d.viscosityPolymerId),
    viscosityFields: fieldsOf(raw.viscosityFields, d.viscosityFields),
    surfacePolymerId: idOr(raw.surfacePolymerId, d.surfacePolymerId),
    surfaceLiquidKey: textOr(raw.surfaceLiquidKey, d.surfaceLiquidKey),
    surfaceTemperatureText: textOr(raw.surfaceTemperatureText, d.surfaceTemperatureText),
    deselected: deselectedFromSaved(raw.deselected),
  };
}

/** 存進配方檔的分析設定（純資料的複本） */
export const settingsForSave = (s: AnalysisSettings): Record<string, unknown> => JSON.parse(JSON.stringify(s)) as Record<string, unknown>;

/** 分析當下的快照：結果頁只用這份資料 */
export interface AnalysisSnapshot {
  /** 每按一次「分析」加一；結果頁以它重新掛載，所有項目重新計算 */
  runId: number;
  /** 分析的時間（ISO） */
  at: string;
  /** 比對「已過期」用的鍵 */
  key: string;
  formulation: Formulation;
  outcome: FormulationOutcome;
  mnById: Record<string, number | undefined>;
  settings: AnalysisSettings;
}

/** 會影響計算的內容（配方名稱不影響計算，不算在內） */
export function analysisInputKey(formulation: Formulation, settings: AnalysisSettings): string {
  const { name: _name, ...rest } = formulation;
  return JSON.stringify({ formulation: rest, settings });
}

export type AnalysisStatus = 'never' | 'current' | 'stale';

/** 尚未分析／目前的結果／已過期（分析後設定有任何改變） */
export function analysisStatus(snapshot: Pick<AnalysisSnapshot, 'key'> | null, currentKey: string): AnalysisStatus {
  if (snapshot === null) return 'never';
  return snapshot.key === currentKey ? 'current' : 'stale';
}

export const STATUS_TEXT: Record<AnalysisStatus, string> = {
  never: '尚未分析',
  current: '結果與目前的配方設定相同',
  stale: '已過期，請重新分析',
};
