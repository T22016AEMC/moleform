// 配方頁的「分析設定」（任務 P8-5）：原本放在各結果卡片裡、會改變計算結果的輸入，一律搬到這裡（規則：會改變結果的輸入放配方頁）。
// 改了任何一項，結果頁就標「已過期」，按「分析」才重新計算。這裡只收輸入，不計算。
import { useMemo } from 'react';
import { SCAN_OPTIONS } from '../../core/crosslink/layer1/stoich';
import type { Formulation } from '../../core/formulation/types';
import { CURE_TEMP_HINT } from '../crosslink/cureText';
import { parseNumber } from '../crosslink/Layer1Cards';
import { MOISTURE_RH } from '../engine/propertyRequests';
import { useEngineStatus } from '../engine/SolventBlocks';
import { solubilityPolymers } from '../engine/solventRequests';
import { LIQUID_COMPONENT_PREFIX, useWettingLiquidList } from '../engine/ViscositySurfaceBlocks';
import { emptyAndrade, liquidComponents, surfacePolymers, type AndradeFields, type PolymerViscosityFields } from '../engine/viscositySurfaceRequests';
import type { AnalysisSettings } from '../results/analysis';
import { bundledSolventOptions } from './solvents';
import { useXtbSetting } from '../engine/xtbSetting';

/** 分析設定的錯誤說明（不擋「分析」：有錯的項目在結果頁各自寫原因） */
export function settingsProblems(s: AnalysisSettings): string[] {
  const out: string[] = [];
  const conv = parseNumber(s.conversionText);
  if (!(Number.isFinite(conv) && conv >= 0 && conv <= 100)) out.push('限量官能基轉化率必須是 0–100 的數字');
  if (s.cureTempText.trim() !== '') {
    const t = parseNumber(s.cureTempText);
    if (!(Number.isFinite(t) && t > -273.15 && t <= 2000)) out.push('硬化溫度必須是高於 −273.15 °C 的數字');
  }
  const filled = [s.scanMinText, s.scanMaxText, s.scanPointsText].map((t) => t.trim());
  if (filled[0] !== '' && !(parseNumber(filled[0]) > 0)) out.push('當量比下限必須大於 0');
  if (filled[0] !== '' && filled[1] !== '' && !(parseNumber(filled[1]) > parseNumber(filled[0]))) out.push('當量比上限必須大於下限');
  if (filled[2] !== '') {
    const p = parseNumber(filled[2]);
    if (!(Number.isInteger(p) && p >= 2 && p <= 501)) out.push('點數必須是 2–501 的整數');
  }
  return out;
}

interface Props {
  settings: AnalysisSettings;
  onChange: (patch: Partial<AnalysisSettings>) => void;
  /** 目前的配方（成分選單用） */
  formulation: Formulation;
}

const name = (c: { name: string }) => c.name || '（未命名）';

/** xtb 路徑（任務 P8-8，選配；每台電腦各自記，不進配方檔） */
function XtbSettingGroup() {
  const { path, setPath, save, state } = useXtbSetting();
  return (
    <div className="settings-group">
      <h3>計算程式（這台電腦）</h3>
      <div className="form-row-inline">
        <label htmlFor="xtb-path">xtb 執行檔路徑（選填）</label>
        <input id="xtb-path" type="text" value={path} placeholder="空白＝不用 xtb" onChange={(e) => setPath(e.target.value)} />
        <button type="button" onClick={save}>
          儲存並套用
        </button>
        <small>
          新方法的描述值預設用 RDKit 估算；指定 xtb（GFN2-xTB）後改用 xtb 計算極化率與偶極矩，每個結構可能要數十秒。安裝檔不含 xtb。
          {state ? `目前：${state.message}` : ''}
        </small>
      </div>
    </div>
  );
}

export function AnalysisSettingsPanel({ settings: s, onChange, formulation }: Props) {
  const { status } = useEngineStatus();
  const tableLiquids = useWettingLiquidList(status?.state === 'ready');
  const solPolymers = useMemo(() => solubilityPolymers(formulation), [formulation]);
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const liquids = useMemo(() => liquidComponents(formulation), [formulation]);
  const solvents = useMemo(() => bundledSolventOptions(), []);
  const problems = settingsProblems(s);
  const setAndrade = (id: string, patch: Partial<AndradeFields>) => onChange({ andrade: { ...s.andrade, [id]: { ...(s.andrade[id] ?? emptyAndrade), ...patch } } });
  const setFields = (patch: Partial<PolymerViscosityFields>) => onChange({ viscosityFields: { ...s.viscosityFields, ...patch } });

  return (
    <section className="card" aria-labelledby="analysis-settings-title" id="field-analysis-settings">
      <h2 id="analysis-settings-title">分析設定</h2>
      <small>這些設定會改變計算結果；改了之後要按「分析」才會更新結果頁。</small>

      <div className="settings-group">
        <h3>交聯與反應</h3>
        <div className="form-row-inline">
          <label htmlFor="conversion-input">限量官能基轉化率</label>
          <div className="amount-input">
            <input id="conversion-input" type="text" inputMode="decimal" value={s.conversionText} onChange={(e) => onChange({ conversionText: e.target.value })} />
            <span className="amount-unit">%</span>
          </div>
          <small>0–100%，預設 100%。兩類官能基的轉化率依化學計量關係換算；配比掃描也用這個轉化率。</small>
        </div>
        <div className="form-row-inline">
          <label htmlFor="cure-temp-input">硬化溫度</label>
          <div className="amount-input">
            <input id="cure-temp-input" type="text" inputMode="decimal" value={s.cureTempText} onChange={(e) => onChange({ cureTempText: e.target.value })} />
            <span className="amount-unit">°C</span>
          </div>
          <small>{CURE_TEMP_HINT}</small>
        </div>
        <div className="form-row-inline">
          <label htmlFor="scan-property">配比掃描的目標物性與方向</label>
          <select id="scan-property" value={s.scanOptionIndex} onChange={(e) => onChange({ scanOptionIndex: Number(e.target.value) })}>
            {SCAN_OPTIONS.map((o, i) => (
              <option key={o.label} value={i}>
                {o.label}：{o.description}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row-inline">
          <label htmlFor="scan-min">當量比範圍</label>
          <input id="scan-min" type="text" inputMode="decimal" value={s.scanMinText} placeholder="自動" aria-label="當量比下限" onChange={(e) => onChange({ scanMinText: e.target.value })} />
          <span>至</span>
          <input id="scan-max" type="text" inputMode="decimal" value={s.scanMaxText} placeholder="自動" aria-label="當量比上限" onChange={(e) => onChange({ scanMaxText: e.target.value })} />
          <label htmlFor="scan-points">點數</label>
          <input id="scan-points" type="text" inputMode="numeric" value={s.scanPointsText} placeholder="自動" onChange={(e) => onChange({ scanPointsText: e.target.value })} />
          <small>留空＝自動（範圍包含目前配方的當量比）。</small>
        </div>
      </div>

      <XtbSettingGroup />

      <div className="settings-group">
        <h3>其他分析設定</h3>
        <div className="form-row-inline">
          <label htmlFor="engine-rh">吸濕性的相對濕度</label>
          <select id="engine-rh" value={s.rh} onChange={(e) => onChange({ rh: Number(e.target.value) })}>
            {MOISTURE_RH.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
        </div>

        <h4>溶解性</h4>
        <div className="form-row-inline">
          <label htmlFor="sol-polymer">聚合物成分</label>
          <select id="sol-polymer" value={s.solubilityPolymerId ?? ''} disabled={solPolymers.length === 0} onChange={(e) => onChange({ solubilityPolymerId: e.target.value || null })}>
            {solPolymers.length === 0 && <option value="">（Solid 區沒有聚合物）</option>}
            {solPolymers.map((c, i) => (
              <option key={c.id} value={i === 0 && s.solubilityPolymerId === null ? '' : c.id}>
                {name(c)}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row-inline">
          <label htmlFor="sol-solvent">（混合）溶劑</label>
          <select
            id="sol-solvent"
            value={s.solubilitySolvent.kind === 'liquid' ? '__liquid__' : s.solubilitySolvent.id}
            onChange={(e) => onChange({ solubilitySolvent: e.target.value === '__liquid__' ? { kind: 'liquid' } : { kind: 'solvent', id: e.target.value } })}
          >
            <option value="__liquid__">配方的 Liquid 成分（混合溶劑，依質量比例與密度換算體積分率）</option>
            {solvents.map((o) => (
              <option key={o.id} value={o.id}>
                單一溶劑：{o.nameZh || o.nameEn}
              </option>
            ))}
          </select>
        </div>

        <h4>黏度</h4>
        <div className="form-row-inline">
          <label htmlFor="visc-temp">指定溫度（°C）</label>
          <input id="visc-temp" type="text" inputMode="decimal" value={s.viscosityTemperatureText} placeholder="例如 25" onChange={(e) => onChange({ viscosityTemperatureText: e.target.value })} />
        </div>
        {liquids.length > 0 && (
          <details>
            <summary>溶劑的 Andrade 參數（可選；式 16.15a）</summary>
            <small>書只給「多數溶劑 Eη 在 7–14 kJ/mol」這個範圍，不當預設值；請由使用者輸入「兩個溫度的黏度」或「B 與 Eη」。只有一個溫度的資料時不外推。</small>
            {liquids.map((c) => {
              const f = s.andrade[c.id] ?? emptyAndrade;
              return (
                <div key={c.id} className="form-row-inline">
                  <strong>{name(c)}</strong>
                  <select aria-label={`${c.name} 的 Andrade 參數輸入方式`} value={f.mode} onChange={(e) => setAndrade(c.id, { mode: e.target.value as AndradeFields['mode'] })}>
                    <option value="none">不輸入</option>
                    <option value="be">B（mPa·s）與 Eη（kJ/mol）</option>
                    <option value="points">兩個溫度的黏度</option>
                  </select>
                  {f.mode === 'be' && (
                    <>
                      <input aria-label="B（mPa·s）" type="text" inputMode="decimal" placeholder="B（mPa·s）" value={f.b} onChange={(e) => setAndrade(c.id, { b: e.target.value })} />
                      <input aria-label="Eη（kJ/mol）" type="text" inputMode="decimal" placeholder="Eη（kJ/mol）" value={f.e} onChange={(e) => setAndrade(c.id, { e: e.target.value })} />
                    </>
                  )}
                  {f.mode === 'points' && (
                    <>
                      <input aria-label="溫度 1（°C）" type="text" inputMode="decimal" placeholder="溫度 1（°C）" value={f.t1} onChange={(e) => setAndrade(c.id, { t1: e.target.value })} />
                      <input aria-label="黏度 1（mPa·s）" type="text" inputMode="decimal" placeholder="黏度 1（mPa·s）" value={f.v1} onChange={(e) => setAndrade(c.id, { v1: e.target.value })} />
                      <input aria-label="溫度 2（°C）" type="text" inputMode="decimal" placeholder="溫度 2（°C）" value={f.t2} onChange={(e) => setAndrade(c.id, { t2: e.target.value })} />
                      <input aria-label="黏度 2（mPa·s）" type="text" inputMode="decimal" placeholder="黏度 2（mPa·s）" value={f.v2} onChange={(e) => setAndrade(c.id, { v2: e.target.value })} />
                    </>
                  )}
                </div>
              );
            })}
          </details>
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
          <details>
            <summary>使用者輸入（Mark–Houwink 的 K 與 a、含 B 項、濃溶液）</summary>
            <small>本程式不內建任何 K、a：請由使用者輸入並附來源、溫度與溶劑（K、a 依溶劑與溫度而定）。沒有輸入時為缺值。</small>
            <div className="form-row-inline">
              <input aria-label="K（cm³/g，M 以 g/mol 計）" type="text" inputMode="decimal" placeholder="K" value={s.viscosityFields.mhK} onChange={(e) => setFields({ mhK: e.target.value })} />
              <input aria-label="a" type="text" inputMode="decimal" placeholder="a" value={s.viscosityFields.mhA} onChange={(e) => setFields({ mhA: e.target.value })} />
              <input aria-label="K、a 的來源" type="text" placeholder="來源（必填）" value={s.viscosityFields.mhSource} onChange={(e) => setFields({ mhSource: e.target.value })} />
              <input aria-label="K、a 的溶劑" type="text" placeholder="溶劑" value={s.viscosityFields.mhSolvent} onChange={(e) => setFields({ mhSolvent: e.target.value })} />
              <input aria-label="K、a 的溫度（°C）" type="text" inputMode="decimal" placeholder="溫度（°C）" value={s.viscosityFields.mhTemperature} onChange={(e) => setFields({ mhTemperature: e.target.value })} />
            </div>
            <div className="form-row-inline">
              <input aria-label="Stockmayer–Fixman 的 B（式 9.38）" type="text" inputMode="decimal" placeholder="B（式 9.38）" value={s.viscosityFields.b} onChange={(e) => setFields({ b: e.target.value })} />
              <input aria-label="濃溶液的 K（式 16.21）" type="text" inputMode="decimal" placeholder="濃溶液 K（式 16.21）" value={s.viscosityFields.concK} onChange={(e) => setFields({ concK: e.target.value })} />
              <input aria-label="濃溶液的濃度 c" type="text" inputMode="decimal" placeholder="濃度 c" value={s.viscosityFields.concC} onChange={(e) => setFields({ concC: e.target.value })} />
            </div>
          </details>
        )}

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
          <label htmlFor="surf-temp">指定溫度（°C，表面張力）</label>
          <input id="surf-temp" type="text" inputMode="decimal" value={s.surfaceTemperatureText} placeholder="預設 25；聚合物只有 25 °C 的莫耳體積" onChange={(e) => onChange({ surfaceTemperatureText: e.target.value })} />
        </div>
      </div>

      {problems.length > 0 && (
        <ul className="form-issues">
          {problems.map((p) => (
            <li key={p} className="form-warning" role="status">
              {p}（仍可分析；這一項在結果頁會寫原因）
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
