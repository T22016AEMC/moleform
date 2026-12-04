// 配方工作台右欄的交聯第 1 層與理論配比區塊（任務 017，D11、D40、D41、D44；任務 018 改為可收合區塊）。
// 依 D09，不顯示各成分的官能基數量、當量與分子量；網路計算結果（成鍵數、交聯密度、Mc 等）照常顯示（D44）。
// I05：第 1 層、理論配比與比例掃描的計算由 Python 引擎完成（經桌面橋接）；引擎不可用時顯示原因，不退回 TypeScript。
// 仍在 TypeScript 的只有 B 類：配方換算（computeFormulation）、官能基總量（groupTotals，決定掃描範圍預設值）、
// 掃描範圍輸入的即時檢查（checkScanSettings）與用量換回使用者單位（describeAmounts）。
import { useEffect, useMemo, useState } from 'react';
import {
  LAYER1_DIRECT_MODEL_NAME,
  LAYER1_MODEL_NAME,
  MESSAGE_NEVER_GELS,
  MESSAGE_NOT_GELLED,
  NOTE_M06,
  NOTE_MASS_BASIS,
  NOTE_MC_DEFINITION,
  NOTE_COPOLYMER,
  NOTE_DISTRIBUTION,
  NOTE_LOW_MW,
  NOTE_NON_INTEGER,
  groupTotals,
} from '../../core/crosslink/layer1/layer1';
import { describeAmounts, type PrepareOutcome } from '../../core/crosslink/layer1/prepare';
import {
  SCAN_DISCLAIMER,
  SCAN_MODEL_NAME,
  SCAN_OPTIONS,
  checkScanSettings,
  defaultScanSettings,
  type ScanResult,
} from '../../core/crosslink/layer1/stoich';
import type { CrosslinkResult } from '../../core/crosslink/types';
import { computeFormulation } from '../../core/formulation/compute';
import type { Formulation } from '../../core/formulation/types';
import { confidenceLabel, type CalcResult, type Confidence } from '../../core/result';
import { ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import type { CrosslinkSettings } from './CrosslinkPage';
import { UnifiedNote } from '../components/UnifiedNote';
import { ResultBlock } from '../workbench/ResultBlock';
import { computeLayer1ViaEngine, prepareBody, prepareLayer1ViaEngine, scanLayer1ViaEngine, type Layer1Computed } from '../engine/crosslinkEngine';

const UNIT_LABEL: Record<string, string> = { g: 'g', parts: '重量份', wt: 'wt%', mol: 'mol%', phr: 'phr' };

export const round = (v: number, digits = 4) => Number(v.toPrecision(digits));

export function calc(value: number | null, unit: string, modelName: string, confidence: Confidence, notApplicable?: string): CalcResult {
  return { value: value === null ? null : round(value), unit, modelName, confidence, sources: [], ...(notApplicable ? { notApplicable } : {}) };
}

/** CalcResult → 一列（任務 P8-5 條列）：名稱、數值、單位、可信度；不適用的原因在名稱下一行，模型與說明放可展開處 */
export function calcItem(key: string, label: string, r: CalcResult, note?: string): ResultItem {
  const na = r.notApplicable !== undefined || r.value === null;
  return {
    key,
    label,
    value: na ? null : r.value,
    unit: na ? '' : r.unit,
    status: confidenceLabel(r.confidence),
    ...(r.notApplicable !== undefined ? { reason: `不適用：${r.notApplicable}` } : {}),
    details: [`模型：${r.modelName}`, note, ...r.sources],
  };
}

/** 引擎呼叫的狀態：計算中、失敗（附原因）、完成 */
export type Remote<T> = { kind: 'working' } | { kind: 'error'; message: string } | { kind: 'done'; value: T };

/** 輸入連續改變（打字）時，等這麼久沒有新輸入才呼叫引擎 */
const ENGINE_DEBOUNCE_MS = 200;

/** 引擎請求的共用流程：key 不變不重算；重算期間保留上一次的結果（避免畫面閃爍）。key 為 null 表示不需要請求 */
export function useEngineCall<T>(key: string | null, run: () => Promise<{ ok: true; value: T } | { ok: false; error: string }>): Remote<T> | null {
  const [state, setState] = useState<Remote<T> | null>(null);
  useEffect(() => {
    if (key === null) {
      setState(null);
      return;
    }
    let cancelled = false;
    setState((s) => (s && s.kind === 'done' ? s : { kind: 'working' }));
    const timer = setTimeout(() => {
      void run().then((r) => {
        if (!cancelled) setState(r.ok ? { kind: 'done', value: r.value } : { kind: 'error', message: r.error });
      });
    }, ENGINE_DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // key 代表請求的全部內容
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state;
}

/** 讀取畫面上左欄的配方，由引擎整理第 1 層的輸入；沒有配方時為 null */
function usePrepared(result: CrosslinkResult, formulation: Formulation | null): Remote<PrepareOutcome> | null {
  // 配方換算（B 類）沿用 TypeScript 的 computeFormulation；結果以質量百分比傳給引擎（D04）
  const body = useMemo(() => {
    if (!formulation) return null;
    const mw: Record<string, number | undefined> = {};
    const unitWeights: Record<string, number | undefined> = {};
    for (const c of result.components) {
      mw[c.id] = c.molarMass ?? undefined;
      if (c.distribution) unitWeights[c.id] = c.distribution.mUnit;
    }
    return prepareBody(result, formulation, computeFormulation(formulation, mw, { unitWeights }));
  }, [result, formulation]);
  const key = useMemo(() => (body === null ? null : JSON.stringify(body)), [body]);
  return useEngineCall(key, () => prepareLayer1ViaEngine(body as Record<string, unknown>));
}

export function parseNumber(text: string): number {
  const t = text.trim();
  return t === '' ? Number.NaN : Number(t);
}

interface Props {
  result: CrosslinkResult;
  formulation: Formulation | null;
  /** 配方頁的分析設定（轉化率、比例掃描；任務 P8-5） */
  settings: CrosslinkSettings;
}

/** 第 1 層與理論配比共用同一份轉化率輸入，所以由這個元件一併提供兩張卡片 */
export function Layer1Section({ result, formulation, settings }: Props) {
  const prepState = usePrepared(result, formulation);
  const convText = settings.conversionText;
  const conv = parseNumber(convText);
  const convValid = Number.isFinite(conv) && conv >= 0 && conv <= 100;
  const prep = prepState !== null && prepState.kind === 'done' && prepState.value.ok ? prepState.value : null;
  const layer1State = useEngineCall<Layer1Computed>(
    prep !== null && convValid ? JSON.stringify([prep.setup, conv / 100]) : null,
    () => computeLayer1ViaEngine((prep as Extract<PrepareOutcome, { ok: true }>).setup, conv / 100),
  );
  const working = (st: Remote<unknown> | null) => st !== null && st.kind === 'working';
  useReportProgress('layer1', working(prepState) || working(layer1State));

  return (
    <>
      <ResultBlock id="layer1" title="交聯第 1 層">
        <p>
          依目前配方的用量，算出反應官能基比、過量官能基、理論最大成鍵數，以及指定轉化率下的凝膠點、溶膠分率、交聯密度、網目分子量 Mc 與殘留官能基。
        </p>
        {prepState === null ? (
          <p className="structure-placeholder">配方裡還沒有成分。</p>
        ) : prepState.kind === 'working' ? (
          <p role="status">引擎計算中…</p>
        ) : prepState.kind === 'error' ? (
          <p className="structure-notice" role="status">
            第 1 層無法計算：{prepState.message}
          </p>
        ) : !prepState.value.ok ? (
          <p className="structure-notice" role="status">
            第 1 層無法計算：{prepState.value.reason}
          </p>
        ) : (
          <>
            <p className="crosslink-notes">限量官能基轉化率：{convText.trim() === '' ? '—' : `${convText.trim()}%`}（在配方頁的分析設定修改；兩類官能基的轉化率依化學計量關係換算）</p>
            {!convValid && (
              <div className="error" role="alert">
                <p>轉化率必須是 0–100 的數字（請在配方頁的分析設定修改後重新分析）。</p>
              </div>
            )}
            {convValid && prep !== null && <Layer1Output prep={prep} conv={conv / 100} state={layer1State} />}
          </>
        )}
      </ResultBlock>

      {prep !== null && convValid && <TheoryCard prep={prep} conv={conv / 100} layer1State={layer1State} settings={settings} />}
    </>
  );
}

function Layer1Output({ prep, conv, state }: { prep: Extract<PrepareOutcome, { ok: true }>; conv: number; state: Remote<Layer1Computed> | null }) {
  if (state === null || state.kind === 'working') return <p role="status">引擎計算中…</p>;
  if (state.kind === 'error') return <p className="structure-notice" role="status">第 1 層無法計算：{state.message}</p>;
  const r = state.value.result;
  if (!r) return <p className="structure-notice">兩類官能基必須都有，才能計算。</p>;
  const { setup } = prep;
  const name = (side: 'A' | 'B' | null) => (side === 'A' ? setup.nameA : side === 'B' ? setup.nameB : '');
  const direct = LAYER1_DIRECT_MODEL_NAME;
  const mm = LAYER1_MODEL_NAME;
  const notes = [r.usedMixtureApprox ? NOTE_NON_INTEGER : null, r.hasPolymer ? NOTE_DISTRIBUTION : null, r.usedLowMwCorrection ? NOTE_LOW_MW : null, r.hasCopolymer ? NOTE_COPOLYMER : null, NOTE_MASS_BASIS].filter((n): n is string => n !== null);

  return (
    <>
      <h3>直接計算</h3>
      <ResultList
        label="直接計算"
        items={[
          { key: 'ratio', label: '反應官能基比', value: r.ratioText, status: confidenceLabel('direct'), details: [`模型：${direct}`] },
          {
            key: 'limiting',
            label: '限量官能基',
            value: r.limiting === 'equal' ? '兩者等量' : name(r.limiting),
            status: confidenceLabel('direct'),
            details: [r.excess ? `過量官能基：${name(r.excess)}` : null],
          },
          calcItem('excess', '過量百分比', calc(r.excess ? r.excessPct : 0, '%', direct, 'direct')),
          calcItem('max-bonds', '理論最大成鍵數（限量官能基完全反應）', calc(r.maxBondsMolPerKg, 'mol/kg 固體', direct, 'direct')),
          calcItem('bonds', '已形成的鍵（指定轉化率）', calc(r.bondsFormedMolPerKg, 'mol/kg 固體', direct, 'direct')),
          calcItem('res-a', `殘留${setup.nameA}`, calc(r.residualAPct, '%（相對初始量）', direct, 'direct')),
          calcItem('res-b', `殘留${setup.nameB}`, calc(r.residualBPct, '%（相對初始量）', direct, 'direct')),
        ]}
      />

      <h3>Miller–Macosko（指定轉化率 {round(conv * 100, 4)}%）</h3>
      <ResultList
        label="Miller–Macosko"
        items={[
          calcItem('gel', '凝膠點（限量官能基轉化率）', calc(r.gelConversion === null ? null : r.gelConversion * 100, '%', mm, 'estimate', r.gelConversion === null ? MESSAGE_NEVER_GELS : undefined)),
          calcItem('sol', '溶膠分率', calc(r.solFraction * 100, '%', mm, 'estimate')),
          calcItem('xlink', '交聯密度', calc(r.effectiveChainsMolPerKg, 'mol/kg 固體', mm, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), '網中撐住網路的有效網目鏈濃度（彈性有效）'),
          calcItem('mc', '網目分子量 Mc', calc(r.mcGPerMol, 'g/mol', mm, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), '數字越小，網越密'),
        ]}
      />
      <details className="crosslink-details">
        <summary>詳細</summary>
        <ResultList
          label="詳細"
          items={[
            calcItem('junctions', '連入網路的分子數', calc(r.junctionsMolPerKg, 'mol/kg 固體', mm, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), 'Miller–Macosko 將每個多官能分子計為一個交聯點；聚合物對聚合物的體系中，此值不等於交聯鍵數'),
          ]}
        />
      </details>
      <ul className="crosslink-notes">
        {notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
        <li>{NOTE_MC_DEFINITION}</li>
      </ul>
      <p className="crosslink-m06" role="note">
        {NOTE_M06}
      </p>
      <UnifiedNote />
    </>
  );
}

// ---------- 理論配比與比例掃描 ----------

function TheoryCard({ prep, conv, layer1State, settings: s }: { prep: Extract<PrepareOutcome, { ok: true }>; conv: number; layer1State: Remote<Layer1Computed> | null; settings: CrosslinkSettings }) {
  const optionIndex = SCAN_OPTIONS[s.scanOptionIndex] ? s.scanOptionIndex : 0;
  // 配方頁的掃描範圍留空＝自動（包含目前配方的當量比，與原本的預設相同）
  const totals = groupTotals(prep.setup);
  const auto = defaultScanSettings(totals.nA > 0 ? totals.nB / totals.nA : 1);
  const minText = s.scanMinText.trim() !== '' ? s.scanMinText : String(round(auto.min, 6));
  const maxText = s.scanMaxText.trim() !== '' ? s.scanMaxText : String(round(auto.max, 6));
  const pointsText = s.scanPointsText.trim() !== '' ? s.scanPointsText : String(auto.points);
  const option = SCAN_OPTIONS[optionIndex];
  const settings = { min: parseNumber(minText), max: parseNumber(maxText), points: parseNumber(pointsText) };
  const settingsError = checkScanSettings(settings);

  // 理論配比由引擎隨第 1 層一併算出；用量換回使用者單位（B 類）仍在 TypeScript
  const stoich = useMemo(() => {
    const st = layer1State !== null && layer1State.kind === 'done' ? layer1State.value.stoichiometric : null;
    return st ? describeAmounts(prep, st.setup) : null;
  }, [prep, layer1State]);
  // settings 由三個輸入文字決定
  const scanState = useEngineCall<ScanResult | null>(
    settingsError === null ? JSON.stringify([prep.setup, conv, option.property, option.direction, minText, maxText, pointsText]) : null,
    () => scanLayer1ViaEngine(prep.setup, conv, option, settings),
  );
  const scan = settingsError === null && scanState !== null && scanState.kind === 'done' ? scanState.value : null;
  const best = scan && scan.bestSetup ? describeAmounts(prep, scan.bestSetup) : null;
  const atBoundary = scan?.bestIndex != null && (scan.bestIndex === 0 || scan.bestIndex === scan.points.length - 1);
  useReportProgress('theory', settingsError === null && scanState !== null && scanState.kind === 'working');

  return (
    <ResultBlock id="theory" title="理論配比與比例掃描">
      <h3>化學計量配比</h3>
      <p>
        保持「{prep.setup.nameA}」一側的用量不變，按比例調整「{prep.setup.nameB}」一側所有成分（成分之間的相對比例不變），使兩類官能基等量。
        <span className="confidence-tag confidence-direct">{confidenceLabel('direct')}</span>
      </p>
      {layer1State === null || layer1State.kind === 'working' ? (
        <p role="status">引擎計算中…</p>
      ) : layer1State.kind === 'error' ? (
        <p className="structure-notice" role="status">無法計算化學計量配比：{layer1State.message}</p>
      ) : stoich ? (
        <AmountTable data={stoich} current={prep} />
      ) : (
        <p className="structure-placeholder">無法計算化學計量配比。</p>
      )}

      <h3>比例掃描</h3>
      <p>
        在當量比（{prep.setup.nameB}／{prep.setup.nameA}）範圍內掃描，畫出所選物性的變化並標出模型下的最佳點。轉化率使用上方的「限量官能基轉化率」。
        <span className="confidence-tag confidence-trend">{confidenceLabel('trend')}</span>
      </p>
      <p className="crosslink-notes" id="scan-description">
        目標物性與方向：{option.label}：{option.description}；當量比範圍 {minText} 至 {maxText}，{pointsText} 點{s.scanMinText.trim() === '' && s.scanMaxText.trim() === '' ? '（自動，包含目前配方的當量比）' : ''}（在配方頁的分析設定修改）
      </p>
      {settingsError && (
        <div className="error" role="alert">
          <p>{settingsError}（請在配方頁的分析設定修改後重新分析）</p>
        </div>
      )}
      {settingsError === null && scanState !== null && scanState.kind === 'working' && <p role="status">引擎計算中…</p>}
      {settingsError === null && scanState !== null && scanState.kind === 'error' && (
        <p className="structure-notice" role="status">比例掃描無法計算：{scanState.message}</p>
      )}
      {scan && (
        <>
          <ScanChart scan={scan} option={option} nameA={prep.setup.nameA} nameB={prep.setup.nameB} />
          {scan.bestIndex === null ? (
            <p className="structure-notice">掃描範圍內此物性都不適用（例如都未凝膠），沒有最佳點。</p>
          ) : (
            <div>
              <ResultList
                label="比例掃描的最佳點"
                items={[
                  {
                    key: 'best-ratio',
                    label: '模型下的最佳當量比',
                    value: round(scan.points[scan.bestIndex].ratio, 4),
                    status: confidenceLabel('trend'),
                    details: [`模型：${SCAN_MODEL_NAME}（${LAYER1_MODEL_NAME}）`],
                  },
                  { key: 'best-value', label: `最佳點的${option.label}`, value: round(scan.points[scan.bestIndex].value as number), unit: option.unit, status: confidenceLabel('trend') },
                  { key: 'current-ratio', label: '目前配方的當量比', value: round(scan.currentRatio, 4), status: confidenceLabel('direct') },
                ]}
              />
              {atBoundary && <p className="crosslink-m06">最佳點位於掃描範圍的邊界，範圍外可能更佳；請調整範圍。</p>}
              {best && (
                <>
                  <p>最佳點對應的各成分用量：</p>
                  <AmountTable data={best} current={prep} />
                </>
              )}
            </div>
          )}
        </>
      )}
      <p className="crosslink-m06" role="note">
        {SCAN_DISCLAIMER}。
      </p>
      <UnifiedNote />
    </ResultBlock>
  );
}

function AmountTable({ data, current }: { data: ReturnType<typeof describeAmounts>; current: Extract<PrepareOutcome, { ok: true }> }) {
  const unit = UNIT_LABEL[data.unit] ?? data.unit;
  const showParts = data.unit === 'wt' || data.unit === 'mol' || data.unit === 'phr';
  const fmt = (v: number | null) => (v === null ? '—' : String(round(v, 4)));
  return (
    <>
      <ResultList
        label="各成分用量"
        items={data.rows.map((row) => {
          const old = current.items.find((i) => i.id === row.id);
          return {
            key: row.id,
            label: `${row.name}：調整後用量`,
            value: row.amount === null ? null : round(row.amount, 4),
            unit,
            reason: `目前用量 ${fmt(old ? old.amountOld : null)} ${unit}`,
            details: [showParts ? `調整後（重量份）：${fmt(row.parts)}` : null],
          };
        })}
      />
      {showParts && <small>重量份：以目前固體總量為 100 份計（在每列的「來源與說明」）。</small>}
    </>
  );
}

// ---------- SVG 曲線（不使用圖表套件） ----------

const W = 640;
const H = 300;
const M = { left: 64, right: 16, top: 16, bottom: 44 };

function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) return [lo];
  return Array.from({ length: count }, (_, i) => lo + ((hi - lo) * i) / (count - 1));
}

function ScanChart({ scan, option, nameA, nameB }: { scan: ScanResult; option: (typeof SCAN_OPTIONS)[number]; nameA: string; nameB: string }) {
  const xs = scan.points.map((p) => p.ratio);
  const xMin = xs[0];
  const xMax = xs[xs.length - 1];
  const vals = scan.points.map((p) => p.value).filter((v): v is number => v !== null);
  if (vals.length === 0) return null;
  let yMin = Math.min(...vals);
  let yMax = Math.max(...vals);
  if (yMax - yMin < 1e-12) {
    yMin -= 1;
    yMax += 1;
  }
  const pad = (yMax - yMin) * 0.08;
  yMin -= pad;
  yMax += pad;
  const sx = (x: number) => M.left + ((x - xMin) / (xMax - xMin)) * (W - M.left - M.right);
  const sy = (y: number) => H - M.bottom - ((y - yMin) / (yMax - yMin)) * (H - M.top - M.bottom);

  // 值為 null 的點（不適用）把曲線切成幾段
  const segments: string[] = [];
  let cur: string[] = [];
  for (const p of scan.points) {
    if (p.value === null) {
      if (cur.length) segments.push(cur.join(' '));
      cur = [];
    } else cur.push(`${sx(p.ratio).toFixed(1)},${sy(p.value).toFixed(1)}`);
  }
  if (cur.length) segments.push(cur.join(' '));

  const best = scan.bestIndex === null ? null : scan.points[scan.bestIndex];
  const currentInRange = scan.currentRatio >= xMin && scan.currentRatio <= xMax;
  const fmtY = (v: number) => String(Number(v.toPrecision(3)));

  return (
    <figure className="crosslink-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${option.label}隨當量比變化的曲線`} preserveAspectRatio="xMidYMid meet">
        <title>{option.label}隨當量比變化的曲線</title>
        <rect x={M.left} y={M.top} width={W - M.left - M.right} height={H - M.top - M.bottom} className="chart-plot" />
        {niceTicks(yMin, yMax).map((v) => (
          <g key={`y${v}`}>
            <line x1={M.left} x2={W - M.right} y1={sy(v)} y2={sy(v)} className="chart-grid" />
            <text x={M.left - 6} y={sy(v) + 4} textAnchor="end" className="chart-text">
              {fmtY(v)}
            </text>
          </g>
        ))}
        {niceTicks(xMin, xMax).map((v) => (
          <text key={`x${v}`} x={sx(v)} y={H - M.bottom + 16} textAnchor="middle" className="chart-text">
            {String(Number(v.toFixed(3)))}
          </text>
        ))}
        <text x={(M.left + W - M.right) / 2} y={H - 6} textAnchor="middle" className="chart-text">
          當量比（{nameB}／{nameA}）
        </text>
        <text transform={`translate(14 ${(M.top + H - M.bottom) / 2}) rotate(-90)`} textAnchor="middle" className="chart-text">
          {option.label.replace(/（.*）/, '')}（{option.unit}）
        </text>
        {currentInRange && (
          <g>
            <line x1={sx(scan.currentRatio)} x2={sx(scan.currentRatio)} y1={M.top} y2={H - M.bottom} className="chart-current" />
            <text x={sx(scan.currentRatio) + 4} y={M.top + 12} className="chart-text">
              目前
            </text>
          </g>
        )}
        {segments.map((pts) => (
          <polyline key={pts} points={pts} className="chart-line" fill="none" />
        ))}
        {best && best.value !== null && (
          <g>
            <circle cx={sx(best.ratio)} cy={sy(best.value)} r={5} className="chart-best" />
            <text x={sx(best.ratio)} y={sy(best.value) - 10} textAnchor="middle" className="chart-text">
              最佳
            </text>
          </g>
        )}
      </svg>
      <figcaption>
        實線為所選物性；虛線為目前配方的當量比{currentInRange ? '' : `（${String(Number(scan.currentRatio.toFixed(3)))}，在掃描範圍外）`}；圓點為模型最佳點。
      </figcaption>
    </figure>
  );
}
