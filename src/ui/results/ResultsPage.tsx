// 結果頁（任務 P8-5，PLAN 8A.3；任務 P8-6 依名稱詞表重做為八類，PLAN 8A.4）：只顯示按「分析」當下的快照算出的結果。沒分析過顯示「尚未分析」；
// 分析後配方頁的設定有任何改變 → 頁首標「已過期，請重新分析」，數字保留但標示過期，不自動重算。
// 八類順序：配方組成 → 溶劑與溶解 → 熱性質 → 反應 → 密度與體積 → 機械與吸濕 → 電性 → 分子描述符；每個結果只屬於一類，一項一列。
import { useCallback, type ReactNode } from 'react';
import type { FormulationIssue, FormulationOutcome, AreaResult } from '../../core/formulation/types';
import type { CalcResult } from '../../core/result';
import { confidenceLabel } from '../../core/result';
import { UnifiedNote } from '../components/UnifiedNote';
import { ReactionCategoryContent } from '../crosslink/CrosslinkPage';
import { enginePropertiesNotice, useEngineProperties } from '../engine/EnginePropertiesBlock';
import { LiquidVolumeBlock, SolubilityBlock } from '../engine/SolventBlocks';
import { SurfaceWettingBlock, ViscosityBlock } from '../engine/ViscositySurfaceBlocks';
import { STATUS_TEXT, type AnalysisSnapshot, type AnalysisStatus } from './analysis';
import { CategorySection, GoToSettingsContext, SubSection, useCategoryOpen } from './Category';
import { ProgressProvider, useProgressStore } from './progress';
import { ResultList, type ResultItem } from './ResultList';
import { CATEGORIES, type CategoryId } from './vocabulary';
import { SummaryCard, SummaryProvider, usePublishSummary } from './summary';
import { roundToUncertainty } from './vocabulary';
import { categoryShown, isSelected } from './selection';
import './results.css';

/** 數字顯示：一般取 2 位小數，很小的非零值取 3 位有效數字（與原本的組成表相同） */
function fmt(value: number): string {
  if (value !== 0 && Math.abs(value) < 0.01) return value.toPrecision(3);
  return value.toFixed(2);
}

function cellItem(key: string, label: string, r: CalcResult | null | undefined, digits: (v: number) => string = fmt): ResultItem | null {
  if (!r) return null;
  const na = r.value === null;
  return {
    key,
    label,
    value: na ? null : digits(r.value as number),
    unit: na ? '' : r.unit,
    status: confidenceLabel(r.confidence),
    ...(na && r.notApplicable ? { reason: r.notApplicable } : {}),
    details: [`方法：${r.modelName}`, ...r.sources],
  };
}

/** 一相一張表：一個成分一列（質量｜wt%｜mol%｜phr）；說明只放一次在表下（任務 P8-9） */
function AreaTable({ title, result }: { title: string; result: AreaResult }) {
  const hasMass = result.components.some((x) => x.massG !== null && x.massG.value !== null);
  const hasPhr = result.components.some((x) => x.phr !== null && x.phr.value !== null);
  const cell = (r: CalcResult | null | undefined, digits: (v: number) => string = fmt) => (r && r.value !== null ? digits(r.value as number) : '—');
  const models = Array.from(new Set(result.components.flatMap((c) => [c.wtPct, c.molPct, c.phr, c.massG].filter((r): r is CalcResult => !!r && r.value !== null).map((r) => r.modelName))));
  return (
    <>
      <table className="composition-table" aria-label={`${title}組成`}>
        <thead>
          <tr>
            <th scope="col">成分</th>
            {hasMass && <th scope="col">質量（g）</th>}
            <th scope="col">wt%</th>
            <th scope="col">mol%</th>
            {hasPhr && <th scope="col">phr</th>}
          </tr>
        </thead>
        <tbody>
          {result.components.map((c) => (
            <tr key={c.id}>
              <th scope="row">{c.name.trim() === '' ? '（未命名）' : c.name}</th>
              {hasMass && <td>{cell(c.massG, (v) => v.toFixed(3))}</td>}
              <td>{cell(c.wtPct)}</td>
              <td>{cell(c.molPct)}</td>
              {hasPhr && <td>{cell(c.phr)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="composition-note">
        換算值（由用量直接換算，沒有模型誤差）。方法：{models.join('；') || '比例換算'}。{result.polymerMolNote ?? ''}
      </p>
    </>
  );
}

function CompositionContent({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { outcome, formulation } = snapshot;
  const showTable = isSelected(snapshot.settings.deselected, 'composition.table');
  const showVolume = isSelected(snapshot.settings.deselected, 'composition.volume');
  const issues: (FormulationIssue & { severity: string })[] = [
    ...outcome.errors.map((i) => ({ ...i, severity: '錯誤' })),
    ...outcome.warnings.map((i) => ({ ...i, severity: '警告' })),
  ];
  const o = outcome.results.overall;
  const solid = outcome.results.solid;
  const liquid = outcome.results.liquid;
  const overall: ResultItem[] = [
    cellItem('solid-mass', '固體區質量', o.solidMass, (v) => v.toFixed(3)),
    cellItem('liquid-mass', '溶劑區質量', o.liquidMass, (v) => v.toFixed(3)),
    cellItem('total-mass', '總重', o.totalMass, (v) => v.toFixed(3)),
    cellItem('sc-all', '固含量（全部）', o.solidContent),
    cellItem('sc-ex', '固含量（扣除揮發／分解成分）', o.solidContentExcludingVolatile),
  ].filter((x): x is ResultItem => x !== null);
  const target: ResultItem[] = o.target
    ? [
        cellItem('target-total', '目標固含量所需的溶劑總量', o.target.liquidTotal, (v) => v.toFixed(3)),
        ...o.target.liquidComponents.map((c) => cellItem(`target-${c.id}`, `目標固含量所需的溶劑— ${c.name}`, c.mass, (v) => v.toFixed(3))),
      ].filter((x): x is ResultItem => x !== null)
    : [];
  return (
    <>
      {issues.length > 0 && (
        <div className="issue-summary">
          <h3>錯誤與警告（{issues.length}）</h3>
          <ul>
            {issues.map((issue, i) => (
              <li key={`${issue.code}-${issue.componentId ?? ''}-${i}`} className={issue.severity === '錯誤' ? 'form-error' : 'form-warning'}>
                {issue.severity}：{issue.message}
              </li>
            ))}
          </ul>
        </div>
      )}
      {showTable && solid && solid.components.length > 0 && (
        <SubSection title="固體區">
          <AreaTable title="固體區" result={solid} />
        </SubSection>
      )}
      {showTable && liquid && liquid.components.length > 0 && (
        <SubSection title="溶劑區">
          <AreaTable title="溶劑區" result={liquid} />
        </SubSection>
      )}
      {showTable && <SubSection title="整體">
        <ResultList label="整體" items={[...overall, ...target]} />
      </SubSection>}
      {showVolume && formulation.liquid.components.length > 0 && <LiquidVolumeBlock formulation={formulation} outcome={outcome} />}
    </>
  );
}

/** 物性五類（熱性質、密度與體積、機械與吸濕、電性、分子描述符）的列 */
function PropertyContent({ items, notice, cat, before }: { items: Partial<Record<CategoryId, ResultItem[]>> | null; notice: string | null; cat: CategoryId; before?: string }) {
  return (
    <>
      {before && <small>{before}</small>}
      {notice !== null ? <p role="status">{notice}</p> : <ResultList label={CATEGORIES.find((c) => c.id === cat)?.title} items={items?.[cat] ?? []} />}
    </>
  );
}

type SummaryItem = { value: number | string | null; unit?: string; pm?: string } | null;

/** 摘要卡的數字格（任務 P8-10）：「數值 ± 誤差 單位」，小數位固定；沒有 ± 時寫明「沒有預估誤差」 */
export function summaryNumber(it: SummaryItem, decimals: number, unit: string, method: string): { value: string; sub: string } | null {
  if (!it || it.value === null) return null;
  const v = Number(it.value);
  if (!Number.isFinite(v)) return null;
  const pm = it.pm !== undefined ? Number(it.pm) : NaN;
  const u = unit ? ` ${unit}` : '';
  return { value: Number.isFinite(pm) ? `${v.toFixed(decimals)} ± ${pm.toFixed(decimals)}${u}` : `${v.toFixed(decimals)}${u}`, sub: Number.isFinite(pm) ? `${method}；± 由成分誤差傳遞` : `${method}；沒有預估誤差` };
}

/** 固化前 Tg（配方 Fox 混合）：第一行「87 °C ± 21」，第二行「360 K；Fox 混合」；位數依 ± */
export function summaryTg(it: SummaryItem): { value: string; sub: string } | null {
  if (!it || it.value === null) return null;
  const k = Number(it.value);
  if (!Number.isFinite(k)) return null;
  const pm = it.pm !== undefined ? Number(it.pm) : NaN;
  const r = Number.isFinite(pm) ? roundToUncertainty(k - 273.15, pm) : null;
  const rk = Number.isFinite(pm) ? roundToUncertainty(k, pm) : null;
  return {
    value: r ? `${r.value} °C ± ${r.pm}` : `${(k - 273.15).toFixed(1)} °C`,
    sub: `${rk ? rk.value : k.toFixed(1)} K；Fox 混合`,
  };
}

/** 一次分析的所有結果：每次按「分析」以 runId 重新掛載，全部重新計算 */
function AnalysisResults({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { formulation, outcome, mnById, settings } = snapshot;
  const dsel = settings.deselected;
  const props = useEngineProperties({ formulation, outcome, mnById, rh: settings.rh, deselected: dsel });
  const notice = enginePropertiesNotice(props);
  const items = props.kind === 'done' ? props.items : null;
  const open = useCategoryOpen();
  const pick = (cat: CategoryId, key: string) => items?.[cat]?.find((it) => it.key === key && it.value !== null) ?? null;
  const tgMix = pick('thermal', 'mix-tg');
  // 任務 P8-10：摘要卡先寫結論、數字放下一行；位數不超過 ± 所能支撐（密度 3 位、介電常數 2 位小數，± 由成分誤差傳遞）
  usePublishSummary('density', summaryNumber(pick('density', 'mix-density'), 3, 'g/cm³', '體積加成（固體區）'));
  usePublishSummary('tg0', summaryTg(tgMix));
  usePublishSummary('eps', summaryNumber(pick('electrical', 'mix-eps'), 2, '', 'Lichtenecker 混合'));
  const content: Record<CategoryId, ReactNode> = {
    composition: <CompositionContent snapshot={snapshot} />,
    solvent: (
      <>
        {isSelected(dsel, 'solvent.solubility') && <SolubilityBlock formulation={formulation} outcome={outcome} />}
        {isSelected(dsel, 'solvent.viscosity') && <ViscosityBlock formulation={formulation} mnById={mnById} temperatureText={settings.viscosityTemperatureText} andrade={settings.andrade} polymerId={settings.viscosityPolymerId} fields={settings.viscosityFields} />}
        {isSelected(dsel, 'solvent.surface') && <SurfaceWettingBlock formulation={formulation} polymerId={settings.surfacePolymerId} liquidKey={settings.surfaceLiquidKey} temperatureText={settings.surfaceTemperatureText} />}
      </>
    ),
    thermal: <PropertyContent items={items} notice={notice} cat="thermal" />,
    reaction: (
      <>
        <ReactionCategoryContent formulation={formulation} settings={settings} />
      </>
    ),
    density: <PropertyContent items={items} notice={notice} cat="density" />,
    mechanical: <PropertyContent items={items} notice={notice} cat="mechanical" />,
    electrical: <PropertyContent items={items} notice={notice} cat="electrical" />,
    descriptor: <PropertyContent items={items} notice={notice} cat="descriptor" />,
  };
  const expandAll = (v: boolean) => {
    open.setAll(v);
    setTimeout(() => document.querySelectorAll<HTMLDetailsElement>('.results-blocks details.result-more').forEach((d) => (d.open = v)), 0);
  };
  return (
    <>
      <div className="results-head">
        <UnifiedNote />
        <button type="button" className="secondary" onClick={() => expandAll(true)}>
          全部展開
        </button>
        <button type="button" className="secondary" onClick={() => expandAll(false)}>
          全部收合
        </button>
      </div>
      <SummaryCard deselected={dsel} />
      {CATEGORIES.filter((def) => categoryShown(dsel, def.id)).map((def) => (
        <CategorySection key={def.id} def={def} open={open.isOpen(def.id)} onToggle={() => open.toggle(def.id)}>
          {content[def.id]}
        </CategorySection>
      ))}
    </>
  );
}

const timeText = (iso: string) => {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
};

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: AnalysisStatus;
  onGoToRecipe: () => void;
}

export function ResultsPage({ snapshot, status, onGoToRecipe }: Props) {
  const { progress, total, done } = useProgressStore();
  const goToSettings = useCallback(() => {
    onGoToRecipe();
    setTimeout(() => {
      const el = document.getElementById('field-analysis-settings');
      el?.querySelectorAll('details').forEach((d) => (d.open = true));
      el?.scrollIntoView({ block: 'start' });
    }, 50);
  }, [onGoToRecipe]);
  const busy = snapshot !== null && done < total;
  return (
    <div className={`results-page${status === 'stale' ? ' results-stale' : ''}`}>
      <div className={`results-status${status === 'stale' ? ' is-stale' : ''}`} role="status">
        {status === 'never' ? (
          <p>
            <strong>{STATUS_TEXT.never}</strong>：請在配方頁設定好成分與分析設定後，按「分析」。
            <button type="button" className="secondary" onClick={onGoToRecipe}>
              到配方頁
            </button>
          </p>
        ) : (
          <>
            <p>
              <strong>{status === 'stale' ? STATUS_TEXT.stale : busy ? `分析中：已完成 ${done}／${total} 項` : '分析完成'}</strong>
              {snapshot && `（分析時間 ${timeText(snapshot.at)}）`}
              {status === 'stale' && (
                <>
                  ：配方頁的設定在分析之後改過，下列數字是改之前的結果。
                  <button type="button" className="secondary" onClick={onGoToRecipe}>
                    到配方頁重新分析
                  </button>
                </>
              )}
            </p>
            {status !== 'stale' && busy && <progress max={total} value={done} aria-label="分析進度" />}
          </>
        )}
      </div>
      {snapshot && (
        <ProgressProvider value={progress}>
          <GoToSettingsContext.Provider value={goToSettings}>
            <SummaryProvider key={snapshot.runId}>
              <div className="results-blocks">
                <AnalysisResults snapshot={snapshot} />
              </div>
            </SummaryProvider>
          </GoToSettingsContext.Provider>
        </ProgressProvider>
      )}
    </div>
  );
}
