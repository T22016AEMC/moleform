// 「固化預測」卡片的硬化溫度欄位文字（任務 P7-3 追加）：硬化溫度沒有預設值，欄位空白時最大轉化率顯示提示，其餘項目照常顯示。
// 獨立成檔，讓測試不必載入 React 元件。

/** 硬化溫度欄位的初始文字：空白（沒有預設值） */
export const DEFAULT_CURE_TEMP_TEXT = '';

/**
 * 硬化時間欄位（秒；任務 P8-45，原本是分鐘）：用來把 DSC 起始溫度換算成恆溫起始溫度，並算反應程度、凝膠時間。預設 180 秒、範圍 1–36,000 秒。
 * 舊專案檔只有分鐘的欄位（cureTimeText）時，讀檔換成秒（60 → 3600），結果與升級前相同。
 */
export const DEFAULT_CURE_TIME_SEC_TEXT = '180';
export const DEFAULT_CURE_TIME_SEC = 180;
export const CURE_TIME_RANGE_SEC = { min: 1, max: 36000 } as const;
/** 舊專案檔沒有硬化時間欄位時，升級前引擎用 60 分鐘 */
export const LEGACY_CURE_TIME_MIN = 60;

function plainNumber(v: number): string {
  return String(Number(v.toPrecision(12)));
}

/** 配方檔裡存的分析設定 → 硬化時間（秒）文字。新欄位優先；只有舊的分鐘欄位時換成秒；兩個都沒有＝舊預設 60 分鐘（3600 秒），讓舊配方的結果不變 */
export function cureTimeSecTextFromSaved(raw: { cureTimeSecText?: unknown; cureTimeText?: unknown }): string {
  if (typeof raw.cureTimeSecText === 'string') return raw.cureTimeSecText;
  if (typeof raw.cureTimeText === 'string') {
    const t = raw.cureTimeText.trim();
    if (t === '') return t;
    const v = Number(t.replace(/，/g, ',').replace(/,/g, ''));
    return Number.isFinite(v) ? plainNumber(v * 60) : raw.cureTimeText;
  }
  return plainNumber(LEGACY_CURE_TIME_MIN * 60);
}

/** 硬化時間欄位文字 → 秒；空白、不是數字或超出 1–36,000（設定面板另有提示）時用 180 */
export function cureTimeSecOf(text: string | undefined): number {
  if (text === undefined || text.trim() === '') return DEFAULT_CURE_TIME_SEC;
  const v = Number(text.trim().replace(/，/g, ',').replace(/,/g, ''));
  return Number.isFinite(v) && v >= CURE_TIME_RANGE_SEC.min && v <= CURE_TIME_RANGE_SEC.max ? v : DEFAULT_CURE_TIME_SEC;
}

/** 硬化時間欄位文字 → 引擎要的分鐘（可為小數） */
export function cureTimeMinOf(text: string | undefined): number {
  return cureTimeSecOf(text) / 60;
}

/** 畫面與說明的寫法：小於 600 秒寫「180 秒」；600 秒以上寫「10 分鐘」（非整數取一位小數）。與引擎 `cure_time_text` 同一規則 */
export function cureTimeLabel(seconds: number): string {
  const sec = Math.round(seconds * 1e9) / 1e9;
  const one = (v: number) => (Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(1));
  return sec < 600 ? `${one(sec)} 秒` : `${one(sec / 60)} 分鐘`;
}

/** 從引擎回傳的分鐘（可為小數）寫成畫面文字 */
export const cureTimeLabelOfMin = (minutes: number): string => cureTimeLabel(minutes * 60);

/**
 * 實測 DSC 校正（任務 P8-44 B5，選填）：DSC 起始溫度（°C）、升溫速率（°C/min，預設 10）、屬於哪個反應（反應規則 id；空白＝第一個反應）。
 * 範圍：起始溫度 30–400 °C、升溫速率 0.5–50 °C/min。隨配方存檔（分析設定）；不寫進任何記錄檔或測試檔。
 */
export const DEFAULT_DSC_RATE_TEXT = '10';
export const DSC_ONSET_RANGE = { min: 30, max: 400 } as const;
export const DSC_RATE_RANGE = { min: 0.5, max: 50 } as const;

export interface DscCalibration {
  ruleId?: string;
  onsetC: number;
  rateKMin: number;
  /** 任務 P8-45：第二組（選填，兩格一起給）；有的話活化能由兩種升溫速率算出 */
  onsetC2?: number;
  rateKMin2?: number;
}

function numberOf(text: string | undefined): number {
  if (text === undefined || text.trim() === '') return Number.NaN;
  return Number(text.trim().replace(/，/g, ',').replace(/,/g, ''));
}

/** 起始溫度或升溫速率欄位的錯誤原因；空白（沒填）或合格回 null。second＝第二組（任務 P8-45） */
export function dscFieldError(kind: 'onset' | 'rate', text: string | undefined, second = false): string | null {
  if (text === undefined || text.trim() === '') return null;
  const v = numberOf(text);
  const range = kind === 'onset' ? DSC_ONSET_RANGE : DSC_RATE_RANGE;
  const label = `${second ? '第二個' : ''}${kind === 'onset' ? 'DSC 起始溫度' : '升溫速率'}`;
  const unit = kind === 'onset' ? '°C' : '°C/min';
  if (!Number.isFinite(v)) return `${label}必須是數字`;
  return v >= range.min && v <= range.max ? null : `${label}超出範圍：${range.min}–${range.max} ${unit}`;
}

/** 第二組兩格要一起填：只填一格回原因；兩格都空白或都有填回 null */
export function dscPairError(onset2Text: string | undefined, rate2Text: string | undefined): string | null {
  const a = onset2Text !== undefined && onset2Text.trim() !== '';
  const b = rate2Text !== undefined && rate2Text.trim() !== '';
  return a === b ? null : '第二個 DSC 起始溫度與升溫速率要一起填';
}

/** 第二組有效（兩格都填、各自合格）才算數 */
function secondPairOf(onset2Text: string | undefined, rate2Text: string | undefined): { onsetC2: number; rateKMin2: number } | null {
  if (onset2Text === undefined || rate2Text === undefined || onset2Text.trim() === '' || rate2Text.trim() === '') return null;
  if (dscFieldError('onset', onset2Text, true) !== null || dscFieldError('rate', rate2Text, true) !== null) return null;
  return { onsetC2: numberOf(onset2Text), rateKMin2: numberOf(rate2Text) };
}

/**
 * 設定欄位 → 送給引擎的實測 DSC 校正。起始溫度空白、或任一欄不合格（設定面板另有提示、「分析」停用）時為 null＝不校正；
 * 升溫速率空白用 10。第二組（任務 P8-45）兩格都填且合格才帶上，只填一格時不帶（設定面板另有提示）。
 */
export function dscCalibrationOf(
  onsetText: string | undefined,
  rateText: string | undefined,
  ruleId: string | undefined,
  onset2Text?: string,
  rate2Text?: string,
): DscCalibration | null {
  if (onsetText === undefined || onsetText.trim() === '') return null;
  if (dscFieldError('onset', onsetText) !== null || dscFieldError('rate', rateText) !== null) return null;
  if (dscFieldError('onset', onset2Text, true) !== null || dscFieldError('rate', rate2Text, true) !== null || dscPairError(onset2Text, rate2Text) !== null) return null;
  const rate = rateText === undefined || rateText.trim() === '' ? Number(DEFAULT_DSC_RATE_TEXT) : numberOf(rateText);
  return { ...(ruleId ? { ruleId } : {}), onsetC: numberOf(onsetText), rateKMin: rate, ...(secondPairOf(onset2Text, rate2Text) ?? {}) };
}

/**
 * 兩種升溫速率 → 活化能（Kissinger–Akahira–Sunose；起始溫度視為等轉化率）：E ＝ R × ln[(β₂/T₂²) ÷ (β₁/T₁²)] ÷ (1/T₁ − 1/T₂)。
 * 只供設定欄位下方的提示用（不符檢查時寫出原因並改用資料表的活化能）；實際計算在引擎（catalyst_check.kas_activation_energy，兩邊同一組檢查與公式）。
 */
export const KAS_RATE_RATIO_MIN = 2;
export const KAS_EA_RANGE_KJ = { min: 30, max: 300 } as const;
export function kasCheck(onset1C: number, rate1: number, onset2C: number, rate2: number): { eKJMol: number | null; reason: string | null } {
  const R = 8.314;
  if (!(Math.min(rate1, rate2) > 0) || Math.max(rate1, rate2) / Math.min(rate1, rate2) < KAS_RATE_RATIO_MIN) return { eKJMol: null, reason: `兩個升溫速率要相差至少 ${KAS_RATE_RATIO_MIN} 倍` };
  const [lo, hi] = rate1 <= rate2 ? [{ t: onset1C + 273.15, b: rate1 }, { t: onset2C + 273.15, b: rate2 }] : [{ t: onset2C + 273.15, b: rate2 }, { t: onset1C + 273.15, b: rate1 }];
  if (hi.t <= lo.t) return { eKJMol: null, reason: '升溫速率高的起始溫度必須比較高' };
  const e = (R * Math.log(hi.b / (hi.t * hi.t) / (lo.b / (lo.t * lo.t)))) / (1 / lo.t - 1 / hi.t) / 1000;
  if (e < KAS_EA_RANGE_KJ.min || e > KAS_EA_RANGE_KJ.max) return { eKJMol: null, reason: `算出的活化能 ${Math.round(e)} kJ/mol 不在 ${KAS_EA_RANGE_KJ.min}–${KAS_EA_RANGE_KJ.max} kJ/mol 的範圍` };
  return { eKJMol: e, reason: null };
}

/** 設定欄位的第一、二組 → KAS 檢查（兩組都填且各自合格才檢查；其他情況回 null） */
export function kasCheckOfFields(onsetText: string, rateText: string, onset2Text: string, rate2Text: string): { eKJMol: number | null; reason: string | null } | null {
  const second = secondPairOf(onset2Text, rate2Text);
  if (!second || onsetText.trim() === '' || dscFieldError('onset', onsetText) !== null || dscFieldError('rate', rateText) !== null) return null;
  const rate = rateText.trim() === '' ? Number(DEFAULT_DSC_RATE_TEXT) : numberOf(rateText);
  return kasCheck(numberOf(onsetText), rate, second.onsetC2, second.rateKMin2);
}

/** 欄位空白時，最大轉化率位置顯示的提示 */
export const CURE_TEMP_REQUIRED_TEXT = '請輸入硬化溫度';

/** 反應溫度範圍區（P7-4，7.2）：只顯示規則表的文獻值，不計算 */
export const TEMP_SECTION_TITLE = '反應溫度範圍';
export const TEMP_NO_RANGE_TEXT = '無文獻範圍';

/** 固化收縮區（P7-4，7.6） */
export const SHRINKAGE_SECTION_TITLE = '固化收縮';
export const SHRINKAGE_SIGN_TEXT = '收縮率（正值＝體積減少）';
export const SHRINKAGE_KIND_DIRECT = '直接文獻值';
export const SHRINKAGE_EXCLUDED_TEXT = '不計入（規則表沒有單位鍵體積變化，不補值）';

/** 欄位旁的說明 */
export const CURE_TEMP_HINT = '沒有預設值；輸入硬化溫度後才會計算最大轉化率，其餘項目不受影響。';
