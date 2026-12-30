// 欄位下方的說明（任務 P8-9；任務 P11-1 從 AnalysisSettingsPanel 移出，內容不變）。
import { FIELD_RULES, usedInText, type FieldKey } from './fieldRules';

/** 欄位下方：紅字原因（有錯時）＋灰字「用在：…」 */
export function FieldNote({ k, error, extra }: { k: FieldKey; error?: string | null; extra?: string }) {
  const r = FIELD_RULES[k];
  return (
    <>
      {error && (
        <p className="form-error field-error" role="alert">
          {error}
        </p>
      )}
      <small className="field-range">
        範圍 {r.rangeText}{r.unit && !r.unit.startsWith('依') ? ` ${r.unit}` : ''}；{r.defaultText.startsWith('留空') ? '' : '預設 '}{r.defaultText}
        {extra ? `。${extra}` : ''}
      </small>
      <small className="field-used-in">{usedInText(k)}</small>
    </>
  );
}
