// 結果頁（任務 P8-5，PLAN 8A.3；任務 P8-6 依名稱詞表重做；任務 P8-16 第二版：配方物性在最上方、成分明細收合在下方）。
// 只顯示按「分析」當下的快照算出的結果。沒分析過顯示「尚未分析」；分析後配方頁的設定有任何改變 → 頁首標「已過期，請重新分析」，不自動重算。
// 各計算區塊只負責算與整理，交給 ResultsLayout 統一排版：配方物性（熱性質、反應、溶液與塗佈、固化後膜、其他）＋成分明細（熱性質、溶劑與溶解、反應位點、其他）。
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { FormulationIssue, AreaResult } from '../../core/formulation/types';
import type { CalcResult } from '../../core/result';
import { confidenceLabel } from '../../core/result';
import { UnifiedNote } from '../components/UnifiedNote';
import { ReactionCategoryContent, cureTempOf } from '../crosslink/CrosslinkPage';
import { cureTimeMinOf } from '../crosslink/cureText';
import type { ScanSettingsInput } from '../crosslink/Layer1Cards';
import { SitePublisher } from '../crosslink/SiteActivityCard';
import { enginePropertiesNotice, useEngineProperties } from '../engine/EnginePropertiesBlock';
import { LiquidVolumePublisher, SolubilityPublisher } from '../engine/SolventBlocks';
import { CoatingPublisher } from '../engine/CoatingBlock';
import { SurfaceGradientPublisher, SurfacePublisher, ViscosityPublisher } from '../engine/ViscositySurfaceBlocks';
import { STATUS_TEXT, type AnalysisSnapshot, type AnalysisStatus } from './analysis';
import { componentCols, mainCell, rowLabelOf, type DetailEntry, type DetailGroup, type FormulaEntry, type ResultsBundle } from './layout';
import { ProgressProvider, useProgressStore } from './progress';
import type { ResultItem } from './ResultList';
import { ExportBar } from './ExportBar';
import { CoatingTable, ComponentDetails, FormulaProperties, ResultsRegistry, ResultsTap, StatusLegend, usePublishResults, type PublishedResults } from './ResultsLayout';
import { roundToUncertainty, type CategoryId } from './vocabulary';
import { isSelected } from './selection';
import './results.css';

function cellItem(key: string, label: string, r: CalcResult | null | undefined): ResultItem | null {
  if (!r) return null;
  const na = r.value === null;
  return {
    key,
    label,
    value: na ? null : (r.value as number),
    unit: na ? '' : r.unit,
    status: confidenceLabel(r.confidence),
    ...(na && r.notApplicable ? { reason: r.notApplicable } : {}),
    ...(na ? {} : { methodId: 'composition.conversion' }),
    details: [`方法：${r.modelName}`, ...r.sources],
  };
}

/** 配方組成（任務 P8-16）：各成分的質量、wt%、mol%、phr 放成分明細「其他」；整體（總重、固含量、目標固含量）放配方物性 */
function CompositionPublisher({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { outcome, formulation, settings } = snapshot;
  const show = isSelected(settings.deselected, 'composition.table');
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (!show) return null;
    const cols = componentCols(formulation);
    const detail: DetailEntry[] = [];
    const area = (result: AreaResult | undefined | null, where: string) => {
      if (!result) return;
      const note = result.polymerMolNote ?? '';
      for (const c of result.components) {
        const add = (row: string, order: number, r: CalcResult | null | undefined) => {
          const it = cellItem(`${row}-${c.id}`, `${row}— ${c.name}`, r);
          if (!it || it.value === null) return;
          const e = mainCell('other', cols, c.id, row, order, { ...it, details: [...(it.details ?? []), `${where}內的比例`, note] });
          if (e) detail.push(e);
        };
        add('質量（g）', 1, c.massG);
        add('wt%（同一區內）', 2, c.wtPct);
        add('mol%（同一區內）', 3, c.molPct);
        add('phr', 4, c.phr);
      }
    };
    area(outcome.results.solid, '固體區');
    area(outcome.results.liquid, '溶劑區');
    const o = outcome.results.overall;
    const formula: FormulaEntry[] = [];
    const add = (place: string, label: string, r: CalcResult | null | undefined, sub = 0) => {
      const it = cellItem(place === 'target' ? `target-${sub}` : place, label, r);
      if (it) formula.push({ place, sub, item: it });
    };
    // 任務 P8-17：固體區質量、溶劑區質量、總重在配方頁已經有，結果頁不再列
    add('sc-all', '固含量', o.solidContent);
    if (o.solidContentExcludingVolatile && o.solidContent && o.solidContentExcludingVolatile.value !== o.solidContent.value) add('sc-ex', '固含量（扣除揮發／分解成分）', o.solidContentExcludingVolatile);
    if (o.target) {
      add('target', '目標固含量所需的溶劑總量', o.target.liquidTotal, 0);
      o.target.liquidComponents.forEach((c, i) => add('target', `目標固含量所需的溶劑— ${c.name}`, c.mass, i + 1));
    }
    return { formula, detail };
  }, [show, outcome, formulation]);
  usePublishResults('composition', bundle);
  return null;
}

/** 物性（熱性質、密度、機械、電性、描述符）：成分的值 → 成分明細；配方（混合）的值 → 配方物性 */
const PROP_GROUP: Partial<Record<CategoryId, { group: DetailGroup; base: number }>> = {
  thermal: { group: 'thermal', base: 0 },
  density: { group: 'other', base: 100 },
  mechanical: { group: 'other', base: 200 },
  electrical: { group: 'other', base: 300 },
  descriptor: { group: 'other', base: 400 },
};
const MIX_PLACE: Record<string, { place: string; label: string }> = {
  'mix-tg': { place: 'tg0', label: '固化前 Tg' },
  'mix-density': { place: 'mix-density', label: '混合密度' },
  'mix-eps': { place: 'mix-eps', label: '混合介電常數' },
  // 任務 P8-26：名稱帶相對濕度，由列自己的名稱決定（label 空字串＝用列名去掉「— 配方」）
  'mix-moisture': { place: 'mix-moisture', label: '' },
};

function PropertiesPublisher({ items, snapshot }: { items: Partial<Record<CategoryId, ResultItem[]>> | null; snapshot: AnalysisSnapshot }) {
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (!items) return null;
    const cols = componentCols(snapshot.formulation);
    const formula: FormulaEntry[] = [];
    const detail: DetailEntry[] = [];
    for (const [cat, list] of Object.entries(items) as [CategoryId, ResultItem[]][]) {
      const g = PROP_GROUP[cat];
      if (!g) continue;
      const order = new Map<string, number>();
      list.forEach((it) => {
        if (it.colId && it.row) {
          if (!order.has(it.row)) order.set(it.row, order.size);
          const e = mainCell(g.group, cols, it.colId, it.row, g.base + (order.get(it.row) as number), it);
          if (e) detail.push(e);
        } else if (MIX_PLACE[it.key]) {
          formula.push({ place: MIX_PLACE[it.key].place, item: { ...it, label: MIX_PLACE[it.key].label || rowLabelOf(it.label) } });
        }
      });
    }
    return { formula, detail };
  }, [items, snapshot]);
  usePublishResults('properties', bundle);
  return null;
}

/** 摘要卡的數字格（任務 P8-10；P8-16 起摘要卡由配方物性取代，函式保留給測試與其他呼叫端） */
type SummaryItem = { value: number | string | null; unit?: string; pm?: string } | null;
export function summaryNumber(it: SummaryItem, decimals: number, unit: string, method: string): { value: string; sub: string } | null {
  if (!it || it.value === null) return null;
  const v = Number(it.value);
  if (!Number.isFinite(v)) return null;
  const pm = it.pm !== undefined ? Number(it.pm) : NaN;
  const u = unit ? ` ${unit}` : '';
  return { value: Number.isFinite(pm) ? `${v.toFixed(decimals)} ± ${pm.toFixed(decimals)}${u}` : `${v.toFixed(decimals)}${u}`, sub: Number.isFinite(pm) ? `${method}；± 由成分誤差傳遞` : `${method}；沒有預估誤差` };
}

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

/** 反應位點：每個有結構的成分一個計算（表格在成分明細「反應位點」） */
function SiteList({ snapshot }: { snapshot: AnalysisSnapshot }) {
  const { formulation, settings } = snapshot;
  if (!isSelected(settings.deselected, 'reaction.pka')) return null;
  const comps = [...formulation.solid.components, ...formulation.liquid.components].filter((c) => c.canonicalSmiles.trim() !== '');
  return (
    <>
      {comps.map((c, i) => (
        <SitePublisher key={c.id} componentId={c.id} name={c.name || '（未命名）'} order={i} />
      ))}
    </>
  );
}

/** 優化頁掃描點只要算的部分（任務 P8-31）：配方與成分的物性一定要算（溶液黏度要用成分密度）；黏度、反應（完全固化 Tg）看目標要不要 */
export interface ProbeParts {
  viscosity: boolean;
  reaction: boolean;
}

/**
 * 一次分析的所有結果：每次按「分析」以 runId 重新掛載，全部重新計算。
 * probe：優化頁的目標反推在每個掃描點重跑同一批計算（不畫任何東西、不動「最近一次反應判定」的共用狀態），只掛需要的區塊。
 */
export function AnalysisResults({ snapshot, scanSlot, scanSettings, probe }: { snapshot: AnalysisSnapshot; scanSlot: HTMLElement | null; scanSettings: ScanSettingsInput; probe?: ProbeParts }) {
  const { formulation, outcome, mnById, settings } = snapshot;
  const dsel = settings.deselected;
  const cureTempC = cureTempOf(settings.cureTempText);
  const cureTimeMin = cureTimeMinOf(settings.cureTimeSecText);
  const cure = useMemo(() => ({ tempC: cureTempC, timeMin: cureTempC === null ? null : cureTimeMin }), [cureTempC, cureTimeMin]);
  const props = useEngineProperties({ formulation, outcome, mnById, rh: settings.rh, tdLevel: settings.tdLevel, cure, deselected: dsel });
  const notice = enginePropertiesNotice(props);
  const items = props.kind === 'done' ? props.items : null;
  const densities = props.kind === 'done' ? props.densities : null;
  const masses = useMemo(() => {
    const list = [...(outcome.results.solid?.components ?? []), ...(outcome.results.liquid?.components ?? [])];
    const out: Record<string, number | null> = {};
    for (const c of list) out[c.id] = c.massG && c.massG.value !== null ? c.massG.value : null;
    return list.length > 0 && Object.values(out).every((v) => v !== null) ? out : null;
  }, [outcome]);
  // 任務 P8-25：Liquid 各成分的質量（混合溶劑黏度的莫耳分率）；缺用量的成分為 null
  const liquidMasses = useMemo(() => {
    const out: Record<string, number | null> = {};
    for (const c of outcome.results.liquid?.components ?? []) out[c.id] = c.massG && c.massG.value !== null ? c.massG.value : null;
    return out;
  }, [outcome]);
  // 任務 P11-1：配方 Tg（°C），和軟烤溫度比較用；沒勾 Tg 或算不出為 null
  const filmTgC = useMemo(() => {
    const v = items?.thermal?.find((i) => i.key === 'mix-tg')?.value;
    return v === null || v === undefined || !Number.isFinite(Number(v)) ? null : Number(v) - 273.15;
  }, [items]);
  const filmTgUpperOnly = items?.thermal?.find((i) => i.key === 'mix-tg')?.belowOnly === true;
  const [openAll, setOpenAll] = useState<{ open: boolean } | null>(null);
  const issues: (FormulationIssue & { severity: string })[] = [...outcome.errors.map((i) => ({ ...i, severity: '錯誤' })), ...outcome.warnings.map((i) => ({ ...i, severity: '警告' }))];
  const { done, total } = useProgressStore();
  if (probe) {
    return (
      <>
        <PropertiesPublisher items={items} snapshot={snapshot} />
        {probe.viscosity && isSelected(dsel, 'solvent.viscosity') && <ViscosityPublisher formulation={formulation} mnById={mnById} masses={masses} densities={densities} liquidMasses={liquidMasses} />}
        {probe.reaction && <ReactionCategoryContent formulation={formulation} settings={settings} scanSlot={null} scanSettings={scanSettings} quiet />}
      </>
    );
  }
  return (
    <>
      <div className="results-head">
        <UnifiedNote />
        <StatusLegend />
      </div>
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
      {notice !== null && <p role="status">{notice}</p>}
      {/* 計算區塊：只算與整理，交給下方的版面 */}
      <CompositionPublisher snapshot={snapshot} />
      <PropertiesPublisher items={items} snapshot={snapshot} />
      {isSelected(dsel, 'composition.volume') && formulation.liquid.components.length > 0 && <LiquidVolumePublisher formulation={formulation} outcome={outcome} />}
      {isSelected(dsel, 'solvent.solubility') && <SolubilityPublisher formulation={formulation} outcome={outcome} />}
      {isSelected(dsel, 'solvent.viscosity') && <ViscosityPublisher formulation={formulation} mnById={mnById} masses={masses} densities={densities} liquidMasses={liquidMasses} />}
      {isSelected(dsel, 'solvent.surface') && <SurfacePublisher formulation={formulation} densities={densities} />}
      {(isSelected(dsel, 'solvent.surface') || isSelected(dsel, 'solvent.gradient')) && (
        <SurfaceGradientPublisher formulation={formulation} masses={masses} densities={densities} surface={isSelected(dsel, 'solvent.surface')} gradient={isSelected(dsel, 'solvent.gradient')} />
      )}
      {isSelected(dsel, 'solvent.coating') && settings.coating.substrates.length > 0 && <CoatingPublisher formulation={formulation} masses={masses} densities={densities} coating={settings.coating} filmTgC={filmTgC} filmTgUpperOnly={filmTgUpperOnly} />}
      <ReactionCategoryContent formulation={formulation} settings={settings} scanSlot={scanSlot} scanSettings={scanSettings} />
      <FormulaProperties busy={done < total} />
      <CoatingTable />
      <div className="results-head">
        <button type="button" className="secondary" onClick={() => setOpenAll({ open: true })}>
          成分明細全部展開
        </button>
        <button type="button" className="secondary" onClick={() => setOpenAll({ open: false })}>
          全部收合
        </button>
      </div>
      <ComponentDetails openAll={openAll} extra={{ site: <SiteList snapshot={snapshot} /> }} />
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
  /** 優化頁「找最佳配比」的位置與設定（任務 P8-16） */
  scanSlot?: HTMLElement | null;
  scanSettings: ScanSettingsInput;
  /** 任務 P8-31：把這次分析已發布的列交給優化頁（建議規則讀它）；complete＝全部項目都算完 */
  onPublished?: (published: ResultsPublished | null) => void;
}

/** 優化頁讀的結果頁資料：某一次分析（runId）已發布的全部列 */
export interface ResultsPublished extends PublishedResults {
  runId: number;
  complete: boolean;
}

export function ResultsPage({ snapshot, status, onGoToRecipe, scanSlot = null, scanSettings, onPublished }: Props) {
  const { progress, total, done } = useProgressStore();
  const busy = snapshot !== null && done < total;
  const runId = snapshot?.runId ?? null;
  const [pub, setPub] = useState<(PublishedResults & { runId: number }) | null>(null);
  const tap = useCallback((all: PublishedResults) => setPub(runId === null ? null : { runId, ...all }), [runId]);
  const complete = total > 0 && done >= total;
  useEffect(() => {
    onPublished?.(runId !== null && pub !== null && pub.runId === runId ? { ...pub, complete } : null);
  }, [onPublished, pub, runId, complete]);
  return (
    <div className={`results-page${status === 'stale' ? ' results-stale' : ''}`} data-results-root>
      <div className={`results-status${status === 'stale' ? ' is-stale' : ''}`}>
        <div className="results-status-main" role="status">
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
        <ExportBar snapshot={snapshot} status={status} published={pub !== null && pub.runId === runId ? pub : null} complete={complete} />
      </div>
      {snapshot && (
        <ProgressProvider value={progress}>
            <ResultsRegistry key={snapshot.runId}>
              <ResultsTap onChange={tap} />
              <div className="results-blocks">
                <AnalysisResults snapshot={snapshot} scanSlot={scanSlot} scanSettings={scanSettings} />
              </div>
            </ResultsRegistry>
        </ProgressProvider>
      )}
    </div>
  );
}
