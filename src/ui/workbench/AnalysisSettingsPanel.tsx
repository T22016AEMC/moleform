// 配方頁的「分析設定」（任務 P8-5）：原本放在各結果卡片裡、會改變計算結果的輸入，一律搬到這裡（規則：會改變結果的輸入放配方頁）。
// 改了任何一項，結果頁就標「已過期」，按「分析」才重新計算。這裡只收輸入，不計算。
import { SCAN_OPTIONS } from '../../core/crosslink/layer1/stoich';
import { useEffect, useMemo, useState } from 'react';
import type { Component, Formulation } from '../../core/formulation/types';
import { crosslinkComponentsOf, reactionChoicesViaEngine } from '../engine/crosslinkEngine';
import { MOISTURE_RH, TD_LEVELS, tdLevelText } from '../engine/propertyRequests';
import { emptyAndrade, emptyPolymerFields } from '../engine/viscositySurfaceRequests';
import type { AnalysisSettings } from '../results/analysis';
import { dscPairError, kasCheckOfFields } from '../crosslink/cureText';
import { anglePairError, emptySubstrateInputs, substrateOf } from './coatingSettings';
import { CoatingSection } from './CoatingSection';
import { FieldNote } from './FieldNote';
import { checkField, checkScanRange, fieldShown, type FieldError, type FieldKey } from './fieldRules';

export { FieldNote };

/** 分析設定的欄位錯誤（任務 P8-9：超出範圍時「分析」停用，並寫出是哪一欄；任務 P8-16 起只有製程條件） */
export function settingsFieldErrors(s: AnalysisSettings): FieldError[] {
  const out: FieldError[] = [];
  const add = (key: FieldKey, where: string, message: string | null) => {
    if (message && fieldShown(key, s.deselected)) out.push({ key, where, message });
  };
  add('conversion', '分析設定', s.conversionText.trim() === '' ? '反應完成度必填（0–100 %）' : checkField('conversion', s.conversionText));
  add('cureTemp', '分析設定', checkField('cureTemp', s.cureTempText));
  add('cureTime', '分析設定', checkField('cureTime', s.cureTimeSecText));
  // 任務 P8-44 B5：實測 DSC 校正（選填）；兩欄各自檢查範圍
  add('dscOnset', '分析設定', checkField('dscOnset', s.dscOnsetText));
  add('dscRate', '分析設定', checkField('dscRate', s.dscRateText));
  // 任務 P8-45：第二組（選填，兩格一起填）
  add('dscOnset2', '分析設定', checkField('dscOnset2', s.dscOnset2Text) ?? dscPairError(s.dscOnset2Text, s.dscRate2Text));
  add('dscRate2', '分析設定', checkField('dscRate2', s.dscRate2Text));
  // 任務 P11-1：塗佈預測（沒勾底材就不檢查）；每種底材各自檢查
  const c = s.coating;
  if (c.substrates.length > 0) {
    add('coatFilmNm', '分析設定', checkField('coatFilmNm', c.filmNmText));
    add('coatBake', '分析設定', checkField('coatBake', c.bakeText));
    add('coatFilmN', '分析設定', checkField('coatFilmN', c.filmNText));
    add('coatGamma', '分析設定', checkField('coatGamma', c.solutionGammaText));
    for (const id of c.substrates) {
      const where = substrateOf(id)?.name ?? id;
      const f = c.inputs[id] ?? emptySubstrateInputs;
      add('coatWater', where, checkField('coatWater', f.water) ?? anglePairError(f));
      add('coatDiiodo', where, checkField('coatDiiodo', f.diiodo));
      add('coatSolution', where, checkField('coatSolution', f.solution));
      if (!substrateOf(id)?.metal) add('coatSubN', where, checkField('coatSubN', f.n));
      if (substrateOf(id)?.layerLabel) add('coatLayer', where, checkField('coatLayer', f.layer));
    }
  }
  return out;
}

/** 找最佳配比（優化頁）的欄位錯誤：只影響找最佳配比，不擋「分析」 */
export function scanFieldErrors(s: Pick<AnalysisSettings, 'scanMinText' | 'scanMaxText' | 'scanPointsText'>): FieldError[] {
  const out: FieldError[] = [];
  const r = checkScanRange(s.scanMinText, s.scanMaxText);
  if (r) out.push({ key: 'scanRange', where: '找最佳配比', message: r });
  const p = checkField('scanPoints', s.scanPointsText);
  if (p) out.push({ key: 'scanPoints', where: '找最佳配比', message: p });
  return out;
}

/** 成分進階區（溶液黏度的材料數值、Andrade 參數）的欄位錯誤（任務 P8-16：從分析設定移過來） */
export function componentMaterialErrors(c: Pick<Component, 'solutionViscosity' | 'andrade'>, where: string): FieldError[] {
  const out: FieldError[] = [];
  const add = (key: FieldKey, message: string | null) => {
    if (message) out.push({ key, where, message });
  };
  const f = c.andrade ?? emptyAndrade;
  if (f.mode === 'be') {
    add('andradeB', checkField('andradeB', f.b));
    add('andradeE', checkField('andradeE', f.e));
  } else if (f.mode === 'points') {
    add('andradeT', checkField('andradeT', f.t1) ?? checkField('andradeT', f.t2) ?? (f.t1.trim() !== '' && f.t1.trim() === f.t2.trim() ? '兩個溫度必須不同' : null));
    add('andradeEta', checkField('andradeEta', f.v1) ?? checkField('andradeEta', f.v2));
  }
  const v = c.solutionViscosity ?? emptyPolymerFields;
  add('mhK', checkField('mhK', v.mhK));
  add('mhA', checkField('mhA', v.mhA));
  add('sfB', checkField('sfB', v.b));
  add('concK', checkField('concK', v.concK));
  return out;
}

interface Props {
  settings: AnalysisSettings;
  onChange: (patch: Partial<AnalysisSettings>) => void;
  /** 目前的配方（實測 DSC 校正的「這個值屬於哪個反應」選單用；沒給＝沒有選單） */
  formulation?: Formulation | null;
}

const REACTION_LIST_DELAY_MS = 600;

/**
 * 用實測 DSC 校正（任務 P8-44 B5，選填，預設收合）：DSC 起始溫度、升溫速率（任務 P8-45：另有選填的第二組，兩種升溫速率算出活化能）；配方有一種以上有起始溫度資料的反應時，多一個選單，選這個值屬於哪個反應（預設第一個）。
 * 有填時，該反應的起始溫度以此取代資料表的值（活化能照表），不再做催化劑用量修正與鄰位取代修正，± 10 °C。
 * 展開時才向引擎查配方裡有哪些反應。
 */
export function DscCalibrationSection({ settings: s, onChange, formulation = null, error }: Props & { error: (k: FieldKey) => string | null }) {
  const [open, setOpen] = useState(false);
  const components = useMemo(() => crosslinkComponentsOf(formulation), [formulation]);
  const compKey = useMemo(() => JSON.stringify(components), [components]);
  const [reactions, setReactions] = useState<{ ruleId: string; name: string }[]>([]);
  useEffect(() => {
    if (!open || components.length === 0) {
      setReactions([]);
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      void reactionChoicesViaEngine(components).then((r) => {
        if (!cancelled) setReactions(r);
      });
    }, REACTION_LIST_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // components 的內容由 compKey 決定
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, compKey]);
  const filled = s.dscOnsetText.trim() !== '';
  const kas = kasCheckOfFields(s.dscOnsetText, s.dscRateText, s.dscOnset2Text, s.dscRate2Text);
  const selected = reactions.some((r) => r.ruleId === s.dscRuleId) ? s.dscRuleId : '';
  return (
    <details className="dsc-calibration" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>用實測 DSC 校正（選填）{filled ? '：已填' : ''}</summary>
      <div className="process-grid">
        <div className="process-field">
          <label htmlFor="dsc-onset-input">DSC 起始溫度（°C）</label>
          <div className="amount-input">
            <input id="dsc-onset-input" type="text" inputMode="decimal" value={s.dscOnsetText} aria-invalid={error('dscOnset') !== null} onChange={(e) => onChange({ dscOnsetText: e.target.value })} />
            <span className="amount-unit">°C</span>
          </div>
          <FieldNote k="dscOnset" error={error('dscOnset')} />
        </div>
        <div className="process-field">
          <label htmlFor="dsc-rate-input">升溫速率（°C/min，預設 10）</label>
          <div className="amount-input">
            <input id="dsc-rate-input" type="text" inputMode="decimal" value={s.dscRateText} aria-invalid={error('dscRate') !== null} onChange={(e) => onChange({ dscRateText: e.target.value })} />
            <span className="amount-unit">°C/min</span>
          </div>
          <FieldNote k="dscRate" error={error('dscRate')} />
        </div>
        <div className="process-field">
          <label htmlFor="dsc-onset2-input">第二個 DSC 起始溫度（選填）</label>
          <div className="amount-input">
            <input id="dsc-onset2-input" type="text" inputMode="decimal" value={s.dscOnset2Text} aria-invalid={error('dscOnset2') !== null} onChange={(e) => onChange({ dscOnset2Text: e.target.value })} />
            <span className="amount-unit">°C</span>
          </div>
          <FieldNote k="dscOnset2" error={error('dscOnset2')} />
        </div>
        <div className="process-field">
          <label htmlFor="dsc-rate2-input">第二個升溫速率（選填）</label>
          <div className="amount-input">
            <input id="dsc-rate2-input" type="text" inputMode="decimal" value={s.dscRate2Text} aria-invalid={error('dscRate2') !== null} onChange={(e) => onChange({ dscRate2Text: e.target.value })} />
            <span className="amount-unit">°C/min</span>
          </div>
          <FieldNote k="dscRate2" error={error('dscRate2')} />
          {kas !== null && kas.reason !== null && (
            <p className="form-error field-error" role="alert">
              {kas.reason}；活化能改用資料表的值
            </p>
          )}
          {kas !== null && kas.eKJMol !== null && <small className="field-range">由兩種升溫速率算出的活化能約 {Number(kas.eKJMol.toPrecision(3))} kJ/mol</small>}
        </div>
        {reactions.length > 1 && (
          <div className="process-field">
            <label htmlFor="dsc-rule-select">這個值屬於哪個反應</label>
            <select id="dsc-rule-select" value={selected} onChange={(e) => onChange({ dscRuleId: e.target.value })}>
              {reactions.map((r, i) => (
                <option key={r.ruleId} value={i === 0 ? '' : r.ruleId}>
                  {r.name}{i === 0 ? '（預設）' : ''}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>
      <small className="field-range">填了之後，該反應的起始溫度改用你的實測值（活化能照資料表），不再做催化劑用量修正與鄰位取代修正，± 10 °C；沒填就用資料表的值。</small>
      <small className="field-range">填兩種升溫速率，程式就能算出你這個配方自己的活化能。起始溫度高的配方，活化能大時在高溫反而可能更快。</small>
    </details>
  );
}

/** 找最佳配比的目標（白話，第 14 點）；索引同 SCAN_OPTIONS */
export function scanOptionText(i: number): string {
  const o = SCAN_OPTIONS[i];
  if (!o) return '';
  if (o.property === 'crosslinkDensity') return '交聯最密';
  if (o.property === 'residualTotal') return '當量剛好平衡（兩類官能基合計殘留最少）';
  return o.description;
}

/** 相對濕度顯示成百分比（0.7 → 70 %） */
export const rhText = (v: number) => `${Number((v * 100).toFixed(1))} %`;

/**
 * 分析設定（任務 P8-16 第 8 點）：只留「製程條件」五欄（任務 P8-39 起加硬化時間、任務 P8-40 起加分解溫度定義；版面照 P8-9 第 14 點）。
 * 找最佳配比移到優化頁；黏度、表面張力、潤濕不再要選成分或溫度；材料數值移到成分設定的進階區（選填）。
 */
export function AnalysisSettingsPanel({ settings: s, onChange, formulation = null }: Props) {
  const errors = settingsFieldErrors(s);
  const err = (k: FieldKey) => errors.find((e) => e.key === k)?.message ?? null;
  const shown = (k: FieldKey) => fieldShown(k, s.deselected);
  const numInput = (id: string, value: string, onValue: (v: string) => void, k: FieldKey) => (
    <input id={id} type="text" inputMode="decimal" value={value} aria-invalid={err(k) !== null} onChange={(e) => onValue(e.target.value)} />
  );
  const processShown = (['cureTemp', 'cureTime', 'dscOnset', 'conversion', 'rh', 'tdLevel'] as FieldKey[]).some(shown);
  return (
    <section className="card" aria-labelledby="analysis-settings-title" id="field-analysis-settings">
      <h2 id="analysis-settings-title">分析設定</h2>
      <p className="settings-lead">都有預設值，不填也能分析。依你的製程改這幾項，結果會更貼近實際。</p>
      {!processShown && !shown('coatFilmNm') && <p role="status">目前勾選的項目不需要額外設定。</p>}
      {processShown && (
        <div className="settings-group process-card" role="group" aria-label="製程條件">
          <h3>製程條件</h3>
          <div className="process-grid">
            {shown('cureTemp') && (
              <div className="process-field">
                <label htmlFor="cure-temp-input">硬化溫度（選填）</label>
                <div className="amount-input">
                  {numInput('cure-temp-input', s.cureTempText, (v) => onChange({ cureTempText: v }), 'cureTemp')}
                  <span className="amount-unit">°C</span>
                </div>
                <FieldNote k="cureTemp" error={err('cureTemp')} />
              </div>
            )}
            {shown('cureTime') && (
              <div className="process-field">
                <label htmlFor="cure-time-input">硬化時間</label>
                <div className="amount-input">
                  {numInput('cure-time-input', s.cureTimeSecText, (v) => onChange({ cureTimeSecText: v }), 'cureTime')}
                  <span className="amount-unit">秒</span>
                </div>
                <FieldNote k="cureTime" error={err('cureTime')} extra="從膜到達硬化溫度開始算，不含升溫時間" />
              </div>
            )}
            {shown('dscOnset') && (
              <div className="process-field process-field-wide">
                <DscCalibrationSection settings={s} onChange={onChange} formulation={formulation} error={err} />
              </div>
            )}
            {shown('conversion') && (
              <div className="process-field">
                <label htmlFor="conversion-input">反應完成度</label>
                <div className="amount-input">
                  {numInput('conversion-input', s.conversionText, (v) => onChange({ conversionText: v }), 'conversion')}
                  <span className="amount-unit">%</span>
                </div>
                <FieldNote k="conversion" error={err('conversion')} extra="用量較少那一方的官能基反應掉多少" />
              </div>
            )}
            {shown('rh') && (
              <div className="process-field">
                <label htmlFor="engine-rh">使用環境濕度</label>
                <select id="engine-rh" value={s.rh} onChange={(e) => onChange({ rh: Number(e.target.value) })}>
                  {MOISTURE_RH.map((v) => (
                    <option key={v} value={v}>
                      {rhText(v)}
                    </option>
                  ))}
                </select>
                <FieldNote k="rh" />
              </div>
            )}
            {shown('tdLevel') && (
              <div className="process-field">
                <label htmlFor="engine-td-level">分解溫度定義</label>
                <select id="engine-td-level" value={s.tdLevel} onChange={(e) => onChange({ tdLevel: Number(e.target.value) as AnalysisSettings['tdLevel'] })}>
                  {TD_LEVELS.map((v) => (
                    <option key={v} value={v}>
                      {tdLevelText(v)}
                    </option>
                  ))}
                </select>
                <FieldNote k="tdLevel" extra="TdX：升溫到剩下 X % 重量時的溫度（氮氣，10 °C/min）" />
              </div>
            )}
          </div>
        </div>
      )}
      {shown('coatFilmNm') && <CoatingSection coating={s.coating} onChange={(coating) => onChange({ coating })} error={(k, where = '分析設定') => errors.find((e) => e.key === k && e.where === where)?.message ?? null} />}
    </section>
  );
}

/** 優化頁的「找最佳配比」設定（任務 P8-16 第 9 點：從分析設定移過來；改了直接重算，不讓結果過期） */
export function ScanSettingsFields({ settings: s, onChange }: Props) {
  const errors = scanFieldErrors(s);
  const err = (k: FieldKey) => errors.find((e) => e.key === k)?.message ?? null;
  const numInput = (id: string, value: string, onValue: (v: string) => void, k: FieldKey, extra: { placeholder?: string; label?: string } = {}) => (
    <input id={id} type="text" inputMode="decimal" value={value} placeholder={extra.placeholder} aria-label={extra.label} aria-invalid={err(k) !== null} onChange={(e) => onValue(e.target.value)} />
  );
  return (
    <div className="settings-group" role="group" aria-label="找最佳配比的設定">
      <div className="form-row-inline">
        <label htmlFor="scan-property">目標</label>
        <select id="scan-property" value={s.scanOptionIndex} onChange={(e) => onChange({ scanOptionIndex: Number(e.target.value) })}>
          {SCAN_OPTIONS.map((o, i) => (
            <option key={o.label} value={i}>
              {scanOptionText(i)}
            </option>
          ))}
        </select>
      </div>
      <div className="form-row-inline">
        <label htmlFor="scan-min">當量比範圍</label>
        {numInput('scan-min', s.scanMinText, (v) => onChange({ scanMinText: v }), 'scanRange', { placeholder: '自動', label: '當量比下限' })}
        <span>至</span>
        {numInput('scan-max', s.scanMaxText, (v) => onChange({ scanMaxText: v }), 'scanRange', { placeholder: '自動', label: '當量比上限' })}
        <FieldNote k="scanRange" error={err('scanRange')} />
      </div>
      <div className="form-row-inline">
        <label htmlFor="scan-points">點數</label>
        {numInput('scan-points', s.scanPointsText, (v) => onChange({ scanPointsText: v }), 'scanPoints', { placeholder: '自動' })}
        <FieldNote k="scanPoints" error={err('scanPoints')} />
      </div>
    </div>
  );
}
