// 「固化預測」卡片的硬化溫度欄位文字（任務 P7-3 追加）：硬化溫度沒有預設值，欄位空白時最大轉化率顯示提示，其餘項目照常顯示。
// 獨立成檔，讓測試不必載入 React 元件。

/** 硬化溫度欄位的初始文字：空白（沒有預設值） */
export const DEFAULT_CURE_TEMP_TEXT = '';

/** 硬化時間欄位（分鐘；任務 P8-39）：用來把 DSC 起始溫度換算成恆溫起始溫度。預設 60；舊專案檔沒有這欄用 60 */
export const DEFAULT_CURE_TIME_TEXT = '60';
export const DEFAULT_CURE_TIME_MIN = 60;
export const CURE_TIME_RANGE_MIN = { min: 1, max: 600 } as const;

/** 硬化時間欄位文字 → 分鐘；空白、不是數字或超出 1–600（設定面板另有提示）時用 60 */
export function cureTimeMinOf(text: string | undefined): number {
  if (text === undefined || text.trim() === '') return DEFAULT_CURE_TIME_MIN;
  const v = Number(text.trim().replace(/，/g, ',').replace(/,/g, ''));
  return Number.isFinite(v) && v >= CURE_TIME_RANGE_MIN.min && v <= CURE_TIME_RANGE_MIN.max ? v : DEFAULT_CURE_TIME_MIN;
}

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
}

function numberOf(text: string | undefined): number {
  if (text === undefined || text.trim() === '') return Number.NaN;
  return Number(text.trim().replace(/，/g, ',').replace(/,/g, ''));
}

/** 起始溫度或升溫速率欄位的錯誤原因；空白（沒填）或合格回 null */
export function dscFieldError(kind: 'onset' | 'rate', text: string | undefined): string | null {
  if (text === undefined || text.trim() === '') return null;
  const v = numberOf(text);
  const range = kind === 'onset' ? DSC_ONSET_RANGE : DSC_RATE_RANGE;
  const label = kind === 'onset' ? 'DSC 起始溫度' : '升溫速率';
  const unit = kind === 'onset' ? '°C' : '°C/min';
  if (!Number.isFinite(v)) return `${label}必須是數字`;
  return v >= range.min && v <= range.max ? null : `${label}超出範圍：${range.min}–${range.max} ${unit}`;
}

/**
 * 設定欄位 → 送給引擎的實測 DSC 校正。起始溫度空白、或任一欄不合格（設定面板另有提示、「分析」停用）時為 null＝不校正；
 * 升溫速率空白用 10。
 */
export function dscCalibrationOf(onsetText: string | undefined, rateText: string | undefined, ruleId: string | undefined): DscCalibration | null {
  if (onsetText === undefined || onsetText.trim() === '') return null;
  if (dscFieldError('onset', onsetText) !== null || dscFieldError('rate', rateText) !== null) return null;
  const rate = rateText === undefined || rateText.trim() === '' ? Number(DEFAULT_DSC_RATE_TEXT) : numberOf(rateText);
  return { ...(ruleId ? { ruleId } : {}), onsetC: numberOf(onsetText), rateKMin: rate };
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
