// 結果頁（任務 P8-5，PLAN 8A.3；任務 P8-6 依名稱詞表重做為八類，PLAN 8A.4）：只顯示按「分析」當下的快照算出的結果。沒分析過顯示「尚未分析」；
// 分析後配方頁的設定有任何改變 → 頁首標「已過期，請重新分析」，數字保留但標示過期，不自動重算。
// 八類順序：配方組成 → 溶劑與溶解 → 熱性質 → 反應 → 密度與體積 → 機械與吸濕 → 電性 → 分子描述符；每個結果只屬於一類，一項一列。
import type { ReactNode } from 'react';
import type { FormulationIssue, FormulationOutcome, AreaResult } from '../../core/formulation/types';
import type { CalcResult } from '../../core/result';
import { confidenceLabel } from '../../core/result';
import { UnifiedNote } from '../components/UnifiedNote';
import { ReactionCategoryContent } from '../crosslink/CrosslinkPage';
import { enginePropertiesNotice, useEngineProperties } from '../engine/EnginePropertiesBlock';
import { LiquidVolumeBlock, SolubilityBlock } from '../engine/SolventBlocks';
import { SurfaceWettingBlock, ViscosityBlock } from '../engine/ViscositySurfaceBlocks';
import { STATUS_TEXT, type AnalysisSnapshot, type AnalysisStatus } from './analysis';
import { CategorySection, SubSection, useCategoryOpen } from './Category';
import { ProgressProvider, useProgressStore } from './progress';
import { ResultList, type ResultItem } from './ResultList';
import { CATEGORIES, type CategoryId } from './vocabulary';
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

function areaItems(prefix: string, result: AreaResult): ResultItem[] {
  const out: ResultItem[] = [];
  for (const c of result.components) {
    const items = [
      result.components.some((x) => x.massG !== null) ? cellItem(`${prefix}-${c.id}-mass`, `質量— ${c.name}`, c.massG, (v) => v.toFixed(3)) : null,
      cellItem(`${prefix}-${c.id}-wt`, `質量比例（wt%）— ${c.name}`, c.wtPct),
      cellItem(`${prefix}-${c.id}-mol`, `莫耳比例（mol%）— ${c.name}`, c.molPct),
      result.components.some((x) => x.phr !== null) ? cellItem(`${prefix}-${c.id}-phr`, `每百份樹脂用量（phr）— ${c.name}`, c.phr) : null,
    ];
    for (const it of items) if (it) out.push(it);
  }
  return out;
}

function CompositionContent({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { outcome, formulation } = snapshot;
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
      {solid && solid.components.length > 0 && (
        <SubSection title="固體區">
          <ResultList label="固體區組成" items={areaItems('solid', solid)} />
          {solid.polymerMolNote && <small>{solid.polymerMolNote}</small>}
        </SubSection>
      )}
      {liquid && liquid.components.length > 0 && (
        <SubSection title="溶劑區">
          <ResultList label="溶劑區組成" items={areaItems('liquid', liquid)} />
          {liquid.polymerMolNote && <small>{liquid.polymerMolNote}</small>}
        </SubSection>
      )}
      <SubSection title="整體">
        <ResultList label="整體" items={[...overall, ...target]} />
      </SubSection>
      {formulation.liquid.components.length > 0 && <LiquidVolumeBlock formulation={formulation} outcome={outcome} />}
      <UnifiedNote />
    </>
  );
}

/** 物性五類（熱性質、密度與體積、機械與吸濕、電性、分子描述符）的列 */
function PropertyContent({ items, notice, cat, before }: { items: Partial<Record<CategoryId, ResultItem[]>> | null; notice: string | null; cat: CategoryId; before?: string }) {
  return (
    <>
      {before && <small>{before}</small>}
      {notice !== null ? <p role="status">{notice}</p> : <ResultList label={CATEGORIES.find((c) => c.id === cat)?.title} items={items?.[cat] ?? []} />}
      <UnifiedNote />
    </>
  );
}

/** 一次分析的所有結果：每次按「分析」以 runId 重新掛載，全部重新計算 */
function AnalysisResults({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { formulation, outcome, mnById, settings } = snapshot;
  const props = useEngineProperties({ formulation, outcome, mnById, rh: settings.rh });
  const notice = enginePropertiesNotice(props);
  const items = props.kind === 'done' ? props.items : null;
  const open = useCategoryOpen();
  const content: Record<CategoryId, ReactNode> = {
    composition: <CompositionContent snapshot={snapshot} />,
    solvent: (
      <>
        <SolubilityBlock formulation={formulation} outcome={outcome} polymerId={settings.solubilityPolymerId} choice={settings.solubilitySolvent} />
        <ViscosityBlock formulation={formulation} mnById={mnById} temperatureText={settings.viscosityTemperatureText} andrade={settings.andrade} polymerId={settings.viscosityPolymerId} fields={settings.viscosityFields} />
        <SurfaceWettingBlock formulation={formulation} polymerId={settings.surfacePolymerId} liquidKey={settings.surfaceLiquidKey} temperatureText={settings.surfaceTemperatureText} />
      </>
    ),
    thermal: <PropertyContent items={items} notice={notice} cat="thermal" before="成分 Tg 照配方頁每個成分選的算法（簡易或相對 Tg 法）；配方 Tg 只混固體區（催化劑／起始劑與揮發／分解成分不混入）。" />,
    reaction: (
      <>
        <ReactionCategoryContent formulation={formulation} settings={settings} />
      </>
    ),
    density: <PropertyContent items={items} notice={notice} cat="density" before="成分密度取得順序：堆積係數 k（你輸入的 ＞ k 表）＞ 書的莫耳體積基團表 ＞ 你輸入的密度 ＞ 類別預設；莫耳體積與密度同一來源。配方密度只混固體區。" />,
    mechanical: <PropertyContent items={items} notice={notice} cat="mechanical" before={`吸濕量的相對濕度：${Number((settings.rh * 100).toFixed(1))}%（在配方頁的分析設定修改）。`} />,
    electrical: <PropertyContent items={items} notice={notice} cat="electrical" />,
    descriptor: <PropertyContent items={items} notice={notice} cat="descriptor" />,
  };
  return (
    <>
      {CATEGORIES.map((def) => (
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
          <div key={snapshot.runId} className="results-blocks">
            <AnalysisResults snapshot={snapshot} />
          </div>
        </ProgressProvider>
      )}
    </div>
  );
}
