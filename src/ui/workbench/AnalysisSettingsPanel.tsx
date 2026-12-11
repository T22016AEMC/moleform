// 配方頁的「分析設定」（任務 P8-5）：原本放在各結果卡片裡、會改變計算結果的輸入，一律搬到這裡（規則：會改變結果的輸入放配方頁）。
// 改了任何一項，結果頁就標「已過期」，按「分析」才重新計算。這裡只收輸入，不計算。
import { useMemo } from 'react';
import { SCAN_OPTIONS } from '../../core/crosslink/layer1/stoich';
import type { Formulation } from '../../core/formulation/types';
import { MOISTURE_RH } from '../engine/propertyRequests';
import { useEngineStatus } from '../engine/SolventBlocks';
import { LIQUID_COMPONENT_PREFIX, useWettingLiquidList } from '../engine/ViscositySurfaceBlocks';
import { emptyAndrade, liquidComponents, surfacePolymers, type AndradeFields, type PolymerViscosityFields } from '../engine/viscositySurfaceRequests';
import type { AnalysisSettings } from '../results/analysis';
import { checkField, checkScanRange, FIELD_RULES, fieldShown, usedInText, type FieldError, type FieldKey } from './fieldRules';

/** 分析設定的欄位錯誤（任務 P8-9：超出範圍時「分析」停用，並寫出是哪一欄） */
export function settingsFieldErrors(s: AnalysisSettings): FieldError[] {
  const out: FieldError[] = [];
  // 只檢查畫面上看得到的欄位（第 14 點：欄位隨「要算哪些」勾選顯示）
  const add = (key: FieldKey, where: string, message: string | null) => {
    if (message && fieldShown(key, s.deselected)) out.push({ key, where, message });
  };
  add('conversion', '分析設定', s.conversionText.trim() === '' ? '反應完成度必填（0–100 %）' : checkField('conversion', s.conversionText));
  add('cureTemp', '分析設定', checkField('cureTemp', s.cureTempText));
  add('scanRange', '分析設定', checkScanRange(s.scanMinText, s.scanMaxText));
  add('scanPoints', '分析設定', checkField('scanPoints', s.scanPointsText));
  add('viscosityTemp', '分析設定', checkField('viscosityTemp', s.viscosityTemperatureText));
  add('surfaceTemp', '分析設定', checkField('surfaceTemp', s.surfaceTemperatureText));
  for (const [id, f] of Object.entries(s.andrade)) {
    if (f.mode === 'be') {
      add('andradeB', `Andrade（${id}）`, checkField('andradeB', f.b));
      add('andradeE', `Andrade（${id}）`, checkField('andradeE', f.e));
    } else if (f.mode === 'points') {
      add('andradeT', `Andrade（${id}）`, checkField('andradeT', f.t1) ?? checkField('andradeT', f.t2) ?? (f.t1.trim() !== '' && f.t1.trim() === f.t2.trim() ? '兩個溫度必須不同' : null));
      add('andradeEta', `Andrade（${id}）`, checkField('andradeEta', f.v1) ?? checkField('andradeEta', f.v2));
    }
  }
  const v = s.viscosityFields;
  add('mhK', '分析設定', checkField('mhK', v.mhK));
  add('mhA', '分析設定', checkField('mhA', v.mhA));
  add('sfB', '分析設定', checkField('sfB', v.b));
  add('concK', '分析設定', checkField('concK', v.concK));
  add('concC', '分析設定', checkField('concC', v.concC));
  return out;
}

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
        範圍 {r.rangeText}{r.unit && !r.unit.startsWith('依') ? ` ${r.unit}` : ''}；預設 {r.defaultText}
        {extra ? `。${extra}` : ''}
      </small>
      <small className="field-used-in">{usedInText(k)}</small>
    </>
  );
}

interface Props {
  settings: AnalysisSettings;
  onChange: (patch: Partial<AnalysisSettings>) => void;
  /** 目前的配方（成分選單用） */
  formulation: Formulation;
}

const name = (c: { name: string }) => c.name || '（未命名）';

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
 * 分析設定頁（任務 P8-9 第 14 點重排）：只留「製程條件」三欄；找最佳配比預設收合；選用計算的參數收合；
 * 每個欄位只在它「用在」的結果至少有一項被勾選（第 10a 點）時才顯示。溶解性的聚合物與溶劑選擇在結果頁。
 */
export function AnalysisSettingsPanel({ settings: s, onChange, formulation }: Props) {
  const { status } = useEngineStatus();
  const tableLiquids = useWettingLiquidList(status?.state === 'ready');
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const liquids = useMemo(() => liquidComponents(formulation), [formulation]);
  const errors = settingsFieldErrors(s);
  const err = (k: FieldKey) => errors.find((e) => e.key === k)?.message ?? null;
  const shown = (k: FieldKey) => fieldShown(k, s.deselected);
  const setAndrade = (id: string, patch: Partial<AndradeFields>) => onChange({ andrade: { ...s.andrade, [id]: { ...(s.andrade[id] ?? emptyAndrade), ...patch } } });
  const setFields = (patch: Partial<PolymerViscosityFields>) => onChange({ viscosityFields: { ...s.viscosityFields, ...patch } });
  const numInput = (id: string, value: string, onValue: (v: string) => void, k: FieldKey, extra: { placeholder?: string; label?: string } = {}) => (
    <input id={id} type="text" inputMode="decimal" value={value} placeholder={extra.placeholder} aria-label={extra.label} aria-invalid={err(k) !== null} onChange={(e) => onValue(e.target.value)} />
  );
  const processShown = (['cureTemp', 'conversion', 'rh'] as FieldKey[]).some(shown);
  const anyViscosity = shown('viscosityTemp');
  const anySurface = shown('surfaceTemp');
  const anyScan = shown('scanRange');
  const nothing = !processShown && !anyViscosity && !anySurface && !anyScan;

  return (
    <section className="card" aria-labelledby="analysis-settings-title" id="field-analysis-settings">
      <h2 id="analysis-settings-title">分析設定</h2>
      <p className="settings-lead">都有預設值，不填也能分析。依你的製程改這三項，結果會更貼近實際。</p>
      {nothing && <p role="status">目前勾選的項目不需要額外設定。</p>}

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
          </div>
        </div>
      )}

      {anyScan && (
        <details className="settings-group settings-advanced">
          <summary>
            <h3>找最佳配比</h3>
          </summary>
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
        </details>
      )}

      {(anyViscosity || anySurface) && (
        <details className="settings-group settings-advanced">
          <summary>
            <h3>選用計算的參數（黏度、表面張力）</h3>
          </summary>
          {anyViscosity && (
            <>
        <h4>黏度（選用）</h4>
        <div className="form-row-inline">
          <label htmlFor="visc-temp">指定溫度</label>
          <div className="amount-input">
            {numInput('visc-temp', s.viscosityTemperatureText, (v) => onChange({ viscosityTemperatureText: v }), 'viscosityTemp', { placeholder: '例如 25' })}
            <span className="amount-unit">°C</span>
          </div>
          <FieldNote k="viscosityTemp" error={err('viscosityTemp')} />
        </div>
        {liquids.length > 0 && (
          <div className="settings-subgroup">
            <strong>溶劑的 Andrade 參數（式 16.15a）</strong>
            <small>書只給「多數溶劑 Eη 在 7–14 kJ/mol」這個範圍，不當預設值；請輸入「兩個溫度的黏度」或「B 與 Eη」。只有一個溫度的資料時不外推。</small>
            {liquids.map((c) => {
              const f = s.andrade[c.id] ?? emptyAndrade;
              const e = (k: FieldKey) => errors.find((x) => x.key === k && x.where === `Andrade（${c.id}）`)?.message ?? null;
              return (
                <div key={c.id} className="form-row-inline">
                  <strong>{name(c)}</strong>
                  <select aria-label={`${c.name} 的 Andrade 參數輸入方式`} value={f.mode} onChange={(ev) => setAndrade(c.id, { mode: ev.target.value as AndradeFields['mode'] })}>
                    <option value="none">不輸入</option>
                    <option value="be">B（mPa·s）與 Eη（kJ/mol）</option>
                    <option value="points">兩個溫度的黏度</option>
                  </select>
                  {f.mode === 'be' && (
                    <>
                      <input aria-label="B（mPa·s）" type="text" inputMode="decimal" placeholder="B（mPa·s）" value={f.b} aria-invalid={e('andradeB') !== null} onChange={(ev) => setAndrade(c.id, { b: ev.target.value })} />
                      <input aria-label="Eη（kJ/mol）" type="text" inputMode="decimal" placeholder="Eη（kJ/mol）" value={f.e} aria-invalid={e('andradeE') !== null} onChange={(ev) => setAndrade(c.id, { e: ev.target.value })} />
                      <FieldNote k="andradeB" error={e('andradeB')} />
                      <FieldNote k="andradeE" error={e('andradeE')} />
                    </>
                  )}
                  {f.mode === 'points' && (
                    <>
                      <input aria-label="溫度 1（°C）" type="text" inputMode="decimal" placeholder="溫度 1（°C）" value={f.t1} onChange={(ev) => setAndrade(c.id, { t1: ev.target.value })} />
                      <input aria-label="黏度 1（mPa·s）" type="text" inputMode="decimal" placeholder="黏度 1（mPa·s）" value={f.v1} onChange={(ev) => setAndrade(c.id, { v1: ev.target.value })} />
                      <input aria-label="溫度 2（°C）" type="text" inputMode="decimal" placeholder="溫度 2（°C）" value={f.t2} onChange={(ev) => setAndrade(c.id, { t2: ev.target.value })} />
                      <input aria-label="黏度 2（mPa·s）" type="text" inputMode="decimal" placeholder="黏度 2（mPa·s）" value={f.v2} onChange={(ev) => setAndrade(c.id, { v2: ev.target.value })} />
                      <FieldNote k="andradeT" error={e('andradeT')} />
                      <FieldNote k="andradeEta" error={e('andradeEta')} />
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
        <div className="form-row-inline">
          <label htmlFor="visc-polymer">聚合物成分（溶液黏度）</label>
          <select id="visc-polymer" value={s.viscosityPolymerId ?? ''} disabled={polymers.length === 0} onChange={(e) => onChange({ viscosityPolymerId: e.target.value || null })}>
            {polymers.length === 0 && <option value="">（Solid 區沒有聚合物）</option>}
            {polymers.map((c, i) => (
              <option key={c.id} value={i === 0 && s.viscosityPolymerId === null ? '' : c.id}>
                {name(c)}
              </option>
            ))}
          </select>
        </div>
        {polymers.length > 0 && (
          <div className="settings-subgroup">
            <strong>Mark–Houwink 的 K 與 a、含 B 項、濃溶液</strong>
            <small>本程式不內建任何 K、a：請輸入並附來源、溫度與溶劑（K、a 依溶劑與溫度而定）。</small>
            <div className="form-row-inline">
              <input aria-label="K（cm³/g，M 以 g/mol 計）" type="text" inputMode="decimal" placeholder="K（cm³/g）" value={s.viscosityFields.mhK} aria-invalid={err('mhK') !== null} onChange={(e) => setFields({ mhK: e.target.value })} />
              <input aria-label="a" type="text" inputMode="decimal" placeholder="a" value={s.viscosityFields.mhA} aria-invalid={err('mhA') !== null} onChange={(e) => setFields({ mhA: e.target.value })} />
              <input aria-label="K、a 的來源" type="text" placeholder="來源（必填）" value={s.viscosityFields.mhSource} onChange={(e) => setFields({ mhSource: e.target.value })} />
              <input aria-label="K、a 的溶劑" type="text" placeholder="溶劑" value={s.viscosityFields.mhSolvent} onChange={(e) => setFields({ mhSolvent: e.target.value })} />
              <input aria-label="K、a 的溫度（°C）" type="text" inputMode="decimal" placeholder="溫度（°C）" value={s.viscosityFields.mhTemperature} onChange={(e) => setFields({ mhTemperature: e.target.value })} />
              <FieldNote k="mhK" error={err('mhK')} />
              <FieldNote k="mhA" error={err('mhA')} />
            </div>
            <div className="form-row-inline">
              <input aria-label="Stockmayer–Fixman 的 B（式 9.38）" type="text" inputMode="decimal" placeholder="B（式 9.38）" value={s.viscosityFields.b} aria-invalid={err('sfB') !== null} onChange={(e) => setFields({ b: e.target.value })} />
              <FieldNote k="sfB" error={err('sfB')} />
              <input aria-label="濃溶液的 K（式 16.21）" type="text" inputMode="decimal" placeholder="濃溶液 K（式 16.21）" value={s.viscosityFields.concK} aria-invalid={err('concK') !== null} onChange={(e) => setFields({ concK: e.target.value })} />
              <FieldNote k="concK" error={err('concK')} />
              <input aria-label="濃溶液的濃度 c" type="text" inputMode="decimal" placeholder="濃度 c" value={s.viscosityFields.concC} aria-invalid={err('concC') !== null} onChange={(e) => setFields({ concC: e.target.value })} />
              <FieldNote k="concC" error={err('concC')} />
            </div>
          </div>
        )}

            </>
          )}
          {anySurface && (
            <>
        <h4>表面與潤濕</h4>
        <div className="form-row-inline">
          <label htmlFor="surf-polymer">聚合物成分</label>
          <select id="surf-polymer" value={s.surfacePolymerId ?? ''} disabled={polymers.length === 0} onChange={(e) => onChange({ surfacePolymerId: e.target.value || null })}>
            {polymers.length === 0 && <option value="">（Solid 區沒有聚合物）</option>}
            {polymers.map((c, i) => (
              <option key={c.id} value={i === 0 && s.surfacePolymerId === null ? '' : c.id}>
                {name(c)}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row-inline">
          <label htmlFor="surf-liquid">液體</label>
          <select id="surf-liquid" value={s.surfaceLiquidKey} onChange={(e) => onChange({ surfaceLiquidKey: e.target.value })}>
            <option value="">預設（第一個 Liquid 成分；沒有時取書 Table 8.6 第一列）</option>
            {liquids.map((c) => (
              <option key={c.id} value={`${LIQUID_COMPONENT_PREFIX}${c.id}`}>
                配方的 Liquid 成分：{name(c)}
              </option>
            ))}
            {tableLiquids.map((l) => (
              <option key={l.id} value={l.id}>
                書 Table 8.6：{l.name}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row-inline">
          <label htmlFor="surf-temp">指定溫度</label>
          <div className="amount-input">
            {numInput('surf-temp', s.surfaceTemperatureText, (v) => onChange({ surfaceTemperatureText: v }), 'surfaceTemp', { placeholder: '預設 25' })}
            <span className="amount-unit">°C</span>
          </div>
          <FieldNote k="surfaceTemp" error={err('surfaceTemp')} extra="聚合物只有 25 °C 的莫耳體積" />
        </div>
            </>
          )}
        </details>
      )}
    </section>
  );
}
