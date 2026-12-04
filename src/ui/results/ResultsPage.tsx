// 結果頁（任務 P8-5，PLAN 8A.3）：只顯示按「分析」當下的快照算出的結果。沒分析過顯示「尚未分析」；
// 分析後配方頁的設定有任何改變 → 頁首標「已過期，請重新分析」，數字保留但標示過期，不自動重算。
// 結果區塊沿用原本的順序與名稱（八類分組在 8A.4），改為條列：一個物性一列。
import type { FormulationIssue, FormulationOutcome, AreaResult } from '../../core/formulation/types';
import type { CalcResult } from '../../core/result';
import { confidenceLabel } from '../../core/result';
import { UnifiedNote } from '../components/UnifiedNote';
import { CrosslinkPage } from '../crosslink/CrosslinkPage';
import { SiteActivityCard } from '../crosslink/SiteActivityCard';
import { SITE_SECTION_TITLE } from '../crosslink/siteActivityText';
import { EnginePropertiesBlock } from '../engine/EnginePropertiesBlock';
import { LiquidVolumeBlock, SolubilityBlock } from '../engine/SolventBlocks';
import { SurfaceWettingBlock, ViscosityBlock } from '../engine/ViscositySurfaceBlocks';
import { BlockStateContext, ResultBlock, useBlockStateStore } from '../workbench/ResultBlock';
import { STATUS_TEXT, type AnalysisSnapshot, type AnalysisStatus } from './analysis';
import { ProgressProvider, useProgressStore } from './progress';
import { ResultList, type ResultItem } from './ResultList';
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
    details: [`模型：${r.modelName}`, ...r.sources],
  };
}

function areaItems(prefix: string, result: AreaResult): ResultItem[] {
  const out: ResultItem[] = [];
  for (const c of result.components) {
    const items = [
      result.components.some((x) => x.massG !== null) ? cellItem(`${prefix}-${c.id}-mass`, `${c.name}：質量`, c.massG, (v) => v.toFixed(3)) : null,
      cellItem(`${prefix}-${c.id}-wt`, `${c.name}：wt%`, c.wtPct),
      cellItem(`${prefix}-${c.id}-mol`, `${c.name}：mol%`, c.molPct),
      result.components.some((x) => x.phr !== null) ? cellItem(`${prefix}-${c.id}-phr`, `${c.name}：phr`, c.phr) : null,
    ];
    for (const it of items) if (it) out.push(it);
  }
  return out;
}

function CompositionBlock({ outcome }: { outcome: FormulationOutcome }) {
  const issues: (FormulationIssue & { severity: string })[] = [
    ...outcome.errors.map((i) => ({ ...i, severity: '錯誤' })),
    ...outcome.warnings.map((i) => ({ ...i, severity: '警告' })),
  ];
  const o = outcome.results.overall;
  const solid = outcome.results.solid;
  const liquid = outcome.results.liquid;
  const overall: ResultItem[] = [
    cellItem('solid-mass', 'Solid 質量', o.solidMass, (v) => v.toFixed(3)),
    cellItem('liquid-mass', 'Liquid 質量', o.liquidMass, (v) => v.toFixed(3)),
    cellItem('total-mass', '總重', o.totalMass, (v) => v.toFixed(3)),
    cellItem('sc-all', 'Solid Content（全部）', o.solidContent),
    cellItem('sc-ex', 'Solid Content（扣除標記成分）', o.solidContentExcludingVolatile),
  ].filter((x): x is ResultItem => x !== null);
  const target: ResultItem[] = o.target
    ? [
        cellItem('target-total', '目標 Solid Content：所需 Liquid 總量', o.target.liquidTotal, (v) => v.toFixed(3)),
        ...o.target.liquidComponents.map((c) => cellItem(`target-${c.id}`, `目標 Solid Content：${c.name}`, c.mass, (v) => v.toFixed(3))),
      ].filter((x): x is ResultItem => x !== null)
    : [];
  return (
    <ResultBlock id="composition" title="組成">
      <p className="result-meta">
        模型：配方換算　<span className="confidence-tag confidence-direct">{confidenceLabel('direct')}</span>
      </p>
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
      {solid && solid.components.length > 0 && (
        <>
          <h3 className="result-sub">Solid</h3>
          <ResultList label="Solid 組成" items={areaItems('solid', solid)} />
          {solid.polymerMolNote && <small>{solid.polymerMolNote}</small>}
        </>
      )}
      {liquid && liquid.components.length > 0 && (
        <>
          <h3 className="result-sub">Liquid</h3>
          <ResultList label="Liquid 組成" items={areaItems('liquid', liquid)} />
          {liquid.polymerMolNote && <small>{liquid.polymerMolNote}</small>}
        </>
      )}
      <h3 className="result-sub">整體</h3>
      <ResultList label="整體" items={overall} />
      {target.length > 0 && <ResultList label="目標 Solid Content 反推" items={target} />}
      <UnifiedNote />
    </ResultBlock>
  );
}

function SiteActivityBlock({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const comps = [...snapshot.formulation.solid.components, ...snapshot.formulation.liquid.components].filter((c) => c.canonicalSmiles.trim() !== '');
  return (
    <ResultBlock id="site-activity" title={SITE_SECTION_TITLE}>
      {comps.length === 0 ? <p className="structure-placeholder">配方裡還沒有成分。</p> : comps.map((c) => <SiteActivityCard key={c.id} componentId={c.id} name={c.name || '（未命名）'} />)}
    </ResultBlock>
  );
}

/** 一次分析的所有結果：每次按「分析」以 runId 重新掛載，全部重新計算 */
function AnalysisResults({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { formulation, outcome, mnById, settings } = snapshot;
  return (
    <>
      <CompositionBlock outcome={outcome} />
      <EnginePropertiesBlock formulation={formulation} outcome={outcome} mnById={mnById} rh={settings.rh} />
      <LiquidVolumeBlock formulation={formulation} outcome={outcome} />
      <SolubilityBlock formulation={formulation} outcome={outcome} polymerId={settings.solubilityPolymerId} choice={settings.solubilitySolvent} />
      <ViscosityBlock
        formulation={formulation}
        mnById={mnById}
        temperatureText={settings.viscosityTemperatureText}
        andrade={settings.andrade}
        polymerId={settings.viscosityPolymerId}
        fields={settings.viscosityFields}
      />
      <SurfaceWettingBlock formulation={formulation} polymerId={settings.surfacePolymerId} liquidKey={settings.surfaceLiquidKey} temperatureText={settings.surfaceTemperatureText} />
      <CrosslinkPage formulation={formulation} settings={settings} />
      <SiteActivityBlock snapshot={snapshot} />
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
  const blocks = useBlockStateStore();
  const { progress, total, done } = useProgressStore();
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
          <BlockStateContext.Provider value={blocks}>
            <div key={snapshot.runId} className="results-blocks">
              <AnalysisResults snapshot={snapshot} />
            </div>
          </BlockStateContext.Provider>
        </ProgressProvider>
      )}
    </div>
  );
}
