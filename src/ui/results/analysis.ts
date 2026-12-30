// 「分析」按鈕與結果頁的狀態（任務 P8-5，PLAN 8A.3）：配方頁只放分析前的設定，按「分析」才計算；
// 分析當下的配方與設定存成一份快照，結果頁只用這份快照計算與顯示。之後設定改了 → 標「已過期」，不自動重算。
// 純資料與純函式，Node 即可測試；不計算任何化學量。
import { cureTimeSecTextFromSaved, DEFAULT_CURE_TEMP_TEXT, DEFAULT_CURE_TIME_SEC_TEXT, DEFAULT_DSC_RATE_TEXT } from '../crosslink/cureText';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { defaultDeselected, deselectedFromSaved } from './selection';
import { DEFAULT_RH, DEFAULT_TD_LEVEL, isTdLevel, type TdLevel } from '../engine/propertyRequests';
import { emptyAndrade, emptyPolymerFields, type AndradeFields, type PolymerViscosityFields } from '../engine/viscositySurfaceRequests';
import { coatingFromSaved, defaultCoating, type CoatingSettings } from '../workbench/coatingSettings';
import { emptyGoals, goalsFromSaved, type GoalSettings } from '../optimize/goals';

/**
 * 分析設定（任務 P8-16 第 8–11 點）：只留製程條件（硬化溫度、硬化時間、反應完成度、使用環境濕度、分解溫度定義）與「要算哪些」；
 * 找最佳配比的設定也存在這裡（隨配方存檔），但在優化頁編輯、改了不會讓結果過期（不在 analysisInputKey 裡）。
 * 黏度、表面張力、潤濕不再要使用者選成分或溫度；要使用者填材料數字的欄位移到成分設定的進階區（Component.solutionViscosity、Component.andrade）。
 */
export interface AnalysisSettings {
  /** 限量官能基轉化率（%）＝反應完成度 */
  conversionText: string;
  /** 硬化溫度（°C）；空白＝不指定 */
  cureTempText: string;
  /** 硬化時間（秒；任務 P8-45，原本是分鐘的 cureTimeText）：換算恆溫起始溫度、算反應程度與凝膠時間；舊專案檔只有分鐘欄位時讀檔換成秒，之後只存這一欄 */
  cureTimeSecText: string;
  /** 實測 DSC 校正（任務 P8-44 B5，選填）：DSC 起始溫度（°C；空白＝不校正）、升溫速率（°C/min，預設 10）、屬於哪個反應（反應規則 id；空白＝第一個反應）。舊專案檔沒有這三欄用預設值 */
  dscOnsetText: string;
  dscRateText: string;
  dscRuleId: string;
  /** 任務 P8-45：第二個 DSC 起始溫度與升溫速率（選填，兩格一起填）：由兩種升溫速率算出這個配方自己的活化能；舊專案檔沒有這兩欄＝空白 */
  dscOnset2Text: string;
  dscRate2Text: string;
  /** 找最佳配比的目標物性與方向（SCAN_OPTIONS 的索引）與當量比範圍、點數；空白＝自動 */
  scanOptionIndex: number;
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
  /** 吸濕性的相對濕度 */
  rh: number;
  /** 分解溫度的定義 TdX（任務 P8-40）：99、98、95、90、50；舊專案檔沒有這欄用 95 */
  tdLevel: TdLevel;
  /** 「要算哪些」沒勾的項目（任務 P8-9 第 10a 點）；舊配方沒有＝全勾（較久項目除外） */
  deselected: string[];
  /** 優化頁 C「目標反推」的目標與調整項（任務 P8-31）：隨配方存檔，改了不會讓結果過期；舊配方沒有這個欄位＝未設 */
  goals: GoalSettings;
  /** 塗佈預測的底材、膜的條件與選填實測值（任務 P11-1）；舊配方沒有這個欄位＝只勾矽晶圓、全部留空 */
  coating: CoatingSettings;
}

export const defaultAnalysisSettings = (): AnalysisSettings => ({
  conversionText: '100',
  cureTempText: DEFAULT_CURE_TEMP_TEXT,
  cureTimeSecText: DEFAULT_CURE_TIME_SEC_TEXT,
  dscOnsetText: '',
  dscRateText: DEFAULT_DSC_RATE_TEXT,
  dscRuleId: '',
  dscOnset2Text: '',
  dscRate2Text: '',
  scanOptionIndex: 0,
  scanMinText: '',
  scanMaxText: '',
  scanPointsText: '',
  rh: DEFAULT_RH,
  tdLevel: DEFAULT_TD_LEVEL,
  deselected: defaultDeselected(),
  goals: emptyGoals(),
  coating: defaultCoating(),
});

const isRec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const textOr = (v: unknown, d: string) => (typeof v === 'string' ? v : d);
function fieldsOf<T extends object>(v: unknown, d: T): T {
  if (!isRec(v)) return { ...d };
  const out = { ...d } as Record<string, unknown>;
  for (const k of Object.keys(d)) if (typeof v[k] === 'string') out[k] = v[k];
  return out as T;
}

/** 配方檔裡存的分析設定（任務 P8-6）→ AnalysisSettings。舊配方沒有這個欄位、或某個欄位格式不合時，該欄位用預設值；已移走的欄位略過。 */
export function settingsFromSaved(raw: unknown): AnalysisSettings {
  const d = defaultAnalysisSettings();
  if (!isRec(raw)) return d;
  return {
    conversionText: textOr(raw.conversionText, d.conversionText),
    cureTempText: textOr(raw.cureTempText, d.cureTempText),
    cureTimeSecText: cureTimeSecTextFromSaved(raw),
    dscOnsetText: textOr(raw.dscOnsetText, d.dscOnsetText),
    dscRateText: textOr(raw.dscRateText, d.dscRateText),
    dscRuleId: textOr(raw.dscRuleId, d.dscRuleId),
    dscOnset2Text: textOr(raw.dscOnset2Text, d.dscOnset2Text),
    dscRate2Text: textOr(raw.dscRate2Text, d.dscRate2Text),
    scanOptionIndex: typeof raw.scanOptionIndex === 'number' && Number.isInteger(raw.scanOptionIndex) && raw.scanOptionIndex >= 0 ? raw.scanOptionIndex : d.scanOptionIndex,
    scanMinText: textOr(raw.scanMinText, d.scanMinText),
    scanMaxText: textOr(raw.scanMaxText, d.scanMaxText),
    scanPointsText: textOr(raw.scanPointsText, d.scanPointsText),
    rh: typeof raw.rh === 'number' && Number.isFinite(raw.rh) ? raw.rh : d.rh,
    tdLevel: isTdLevel(raw.tdLevel) ? raw.tdLevel : d.tdLevel,
    deselected: deselectedFromSaved(raw.deselected),
    goals: goalsFromSaved(raw.goals),
    coating: coatingFromSaved(raw.coating),
  };
}

/**
 * 舊配方（P8-16 以前）存在分析設定裡的材料數值 → 成分上的欄位（讀檔時搬過去，數值不變）。
 * viscosityFields 屬於當時選的聚合物（沒選＝第一個聚合物，由呼叫端決定）；濃度 c 不再由使用者填，略過。
 */
export function legacyMaterialInputs(raw: unknown): { andrade: Record<string, AndradeFields>; viscosity: { polymerId: string | null; fields: PolymerViscosityFields } | null } {
  const out: { andrade: Record<string, AndradeFields>; viscosity: { polymerId: string | null; fields: PolymerViscosityFields } | null } = { andrade: {}, viscosity: null };
  if (!isRec(raw)) return out;
  if (isRec(raw.andrade)) {
    for (const [k, v] of Object.entries(raw.andrade)) {
      const f = fieldsOf<AndradeFields>(v, emptyAndrade);
      if (f.mode === 'be' || f.mode === 'points') out.andrade[k] = f;
    }
  }
  const f = fieldsOf<PolymerViscosityFields>(raw.viscosityFields, emptyPolymerFields);
  if (Object.values(f).some((x) => x.trim() !== '')) out.viscosity = { polymerId: typeof raw.viscosityPolymerId === 'string' ? raw.viscosityPolymerId : null, fields: f };
  return out;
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
  // 任務 P8-16：找最佳配比在優化頁，改了直接重算，不讓結果頁過期
  // 任務 P8-31：目標反推的目標與調整項也在優化頁，同樣不讓結果過期
  const { scanOptionIndex: _o, scanMinText: _a, scanMaxText: _b, scanPointsText: _p, goals: _g, ...rest2 } = settings;
  return JSON.stringify({ formulation: rest, settings: rest2 });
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
