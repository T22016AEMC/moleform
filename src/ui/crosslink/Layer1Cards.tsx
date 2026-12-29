// 反應區的「配比」與「凝膠與網路」兩段（任務 017，D11、D40、D41、D44；任務 P8-6 取消原本的兩個區塊，內容併入反應區）。
// 依 D09，不顯示各成分的官能基數量、當量與分子量；網路計算結果（成鍵數、交聯密度、Mc 等）照常顯示（D44）。
// I05：第 1 層、理論配比與比例掃描的計算由 Python 引擎完成（經桌面橋接）；引擎不可用時顯示原因，不退回 TypeScript。
// 仍在 TypeScript 的只有 B 類：配方換算（computeFormulation）、官能基總量（groupTotals，決定掃描範圍預設值）、
// 掃描範圍輸入的即時檢查（checkScanSettings）與用量換回使用者單位（describeAmounts）。
import { useEffect, useMemo, useState } from 'react';
import {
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
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import { componentCols, type DetailEntry, type FormulaEntry, type ResultsBundle } from '../results/layout';
import { sig } from '../results/numberFormat';
import { GEL_NOT_COMPUTED, NO_REACTION_TEXT, unsupportedKind } from '../results/vocabulary';
import { useReportProgress } from '../results/progress';
import { ASSUMED_LAYER1_PLACES, CONVERSION_NOTE_PLACES, withAssumption, withNote } from './assumption';
import type { CrosslinkSettings } from './CrosslinkPage';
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
    ...(!na ? { methodId: r.modelName === LAYER1_MODEL_NAME ? 'reaction.miller_macosko' : 'reaction.stoichiometry' } : {}),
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

/** 凝膠與網路、配比共用的計算（任務 P8-6：原「交聯第 1 層」「理論配比與比例掃描」兩個區塊併入反應區） */
export interface Layer1State {
  prepState: Remote<PrepareOutcome> | null;
  prep: Extract<PrepareOutcome, { ok: true }> | null;
  convText: string;
  conv: number;
  convValid: boolean;
  layer1State: Remote<Layer1Computed> | null;
}

export function useLayer1(result: CrosslinkResult, formulation: Formulation | null, settings: CrosslinkSettings): Layer1State {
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
  return { prepState, prep, convText, conv, convValid, layer1State };
}

/** 不能計算時的原因（引擎回報的不支援原因或呼叫錯誤）；計算中或可以計算時為 null */
export function layer1Problem(l: Layer1State): string | null {
  if (l.prepState === null) return '配方裡還沒有成分';
  if (l.prepState.kind === 'error') return l.prepState.message;
  if (l.prepState.kind === 'done' && !l.prepState.value.ok) return l.prepState.value.reason;
  return null;
}

const DIRECT = '官能基計量（由用量與官能基數直接換算）';
const MM = LAYER1_MODEL_NAME;

/** 不能計算時：反應體系不適用／沒有反應 → 不適用；缺資料 → 缺值並寫怎麼補 */
function notComputedItem(key: string, label: string, reason: string, systemText: string): ResultItem {
  const kind = unsupportedKind(reason);
  const text = kind === 'system' ? systemText : kind === 'none' ? `${NO_REACTION_TEXT}，不計算` : reason;
  return { key, label, value: null, status: kind === 'data' ? 'missing' : '不適用', reason: kind === 'data' ? text : `不適用：${text}`, details: [`原因：${reason}`] };
}

/**
 * 凝膠與網路、配比（任務 P8-16：交給結果頁版面）。配方物性：凝膠點轉化率、交聯密度、網目分子量、過量百分比、完全反應後殘留；
 * 其餘（官能基比、限量官能基、成鍵數、溶膠分率、連入網路的分子數）放「其他」；理論配比的各成分用量放成分明細「其他」。
 */
export function Layer1Publisher({ l, problem, formulation, showStoich, showNetwork, assumed = false, conversionNote = null }: { l: Layer1State; problem: string | null; formulation: Formulation | null; showStoich: boolean; showNetwork: boolean; assumed?: boolean; conversionNote?: string | null }) {
  const { prep, conv, convValid, layer1State: state } = l;
  const stoich = useMemo(() => {
    const st = state !== null && state.kind === 'done' ? state.value.stoichiometric : null;
    return st && prep ? describeAmounts(prep, st.setup) : null;
  }, [prep, state]);
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (problem !== null) {
      return { formula: showNetwork ? [{ place: 'gel', item: notComputedItem('gel', '凝膠點轉化率', problem, GEL_NOT_COMPUTED) }] : [] };
    }
    if (!convValid) return { formula: [{ place: 'gel', item: { key: 'gel', label: '凝膠點轉化率', value: null, status: 'missing', reason: '反應完成度必須是 0–100 的數字（請在配方頁的分析設定修改後重新分析）' } }] };
    if (prep === null || state === null || state.kind === 'working') return null;
    if (state.kind === 'error') return { formula: [{ place: 'gel', item: { key: 'gel', label: '凝膠點轉化率', value: null, status: 'missing', reason: `無法計算：${state.message}` } }] };
    const r = state.value.result;
    if (!r) return { formula: [{ place: 'gel', item: { key: 'gel', label: '凝膠點轉化率', value: null, status: 'missing', reason: '兩類官能基必須都有，才能計算' } }] };
    const { setup } = prep;
    const notes = [r.usedMixtureApprox ? NOTE_NON_INTEGER : null, r.hasPolymer ? NOTE_DISTRIBUTION : null, r.usedLowMwCorrection ? NOTE_LOW_MW : null, r.hasCopolymer ? NOTE_COPOLYMER : null, NOTE_MASS_BASIS, NOTE_MC_DEFINITION, NOTE_M06].filter((n): n is string => n !== null);
    const pct = round(conv, 4);
    const convNote = `限量官能基轉化率 ${pct}%（分析設定的反應完成度；兩類官能基的轉化率依化學計量關係換算）`;
    const name = (side: 'A' | 'B' | null) => (side === 'A' ? setup.nameA : side === 'B' ? setup.nameB : '');
    const formula: FormulaEntry[] = [];
    if (showNetwork) {
      formula.push(
        { place: 'gel', item: r.gelConversion === null ? { key: 'gel', label: '凝膠點轉化率', value: MESSAGE_NEVER_GELS, status: '估算值', methodId: 'reaction.miller_macosko', meta: { gelPct: null }, details: ['以限量官能基的轉化率表示', ...notes] } : { ...calcItem('gel', '凝膠點轉化率', calc(r.gelConversion * 100, '%', MM, 'estimate'), '以限量官能基的轉化率表示'), meta: { gelPct: r.gelConversion * 100 }, details: [`模型：${MM}`, '以限量官能基的轉化率表示', ...notes] } },
        { place: 'xlink', item: { ...calcItem('xlink', `交聯密度（轉化率 ${pct}%）`, calc(r.effectiveChainsMolPerKg, 'mol/kg 固體', MM, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), '撐住網路的有效網目鏈濃度（彈性有效）'), details: [`模型：${MM}`, '撐住網路的有效網目鏈濃度（彈性有效）', convNote, ...notes] } },
        { place: 'mc', item: { ...calcItem('mc', `網目分子量（Mc，轉化率 ${pct}%）`, calc(r.mcGPerMol, 'g/mol', MM, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), '數字越小，網越密'), details: [`模型：${MM}`, '交聯點間分子量；數字越小，網越密', convNote, ...notes] } },
        { place: 'res-a', item: calcItem('res-a', `完全反應後殘留— ${setup.nameA}`, calc(r.residualAPct, '%（相對初始量）', DIRECT, 'direct'), convNote) },
        { place: 'res-b', item: calcItem('res-b', `完全反應後殘留— ${setup.nameB}`, calc(r.residualBPct, '%（相對初始量）', DIRECT, 'direct'), convNote) },
        { place: 'max-bonds', item: calcItem('max-bonds', '最多可形成的鍵數', calc(r.maxBondsMolPerKg, 'mol/kg 固體', DIRECT, 'direct'), '限量官能基完全反應時') },
        { place: 'bonds', item: calcItem('bonds', `已形成的鍵數（轉化率 ${pct}%）`, calc(r.bondsFormedMolPerKg, 'mol/kg 固體', DIRECT, 'direct'), convNote) },
        { place: 'sol', item: calcItem('sol', '未連入網路的比例（溶膠分率）', calc(r.solFraction * 100, '%', MM, 'estimate'), convNote) },
        { place: 'junctions', item: calcItem('junctions', '連入網路的分子數', calc(r.junctionsMolPerKg, 'mol/kg 固體', MM, 'estimate', r.gelled ? undefined : MESSAGE_NOT_GELLED), '每個多官能分子計為一個交聯點；聚合物對聚合物的體系中，此值不等於交聯鍵數') },
      );
    }
    const detail: DetailEntry[] = [];
    if (showStoich) {
      const totals = groupTotals(setup);
      formula.push(
        { place: 'excess', item: { ...calcItem('excess', `過量百分比${r.excess ? `（${name(r.excess)} 過量）` : ''}`, calc(r.excess ? r.excessPct : 0, '%', DIRECT, 'direct')), meta: { ratio: totals.nA > 0 ? totals.nB / totals.nA : null } } },
        { place: 'ratio', item: { key: 'ratio', label: '反應官能基比', value: r.ratioText, status: '換算值', methodId: 'reaction.stoichiometry', details: [`方法：${DIRECT}`] } },
        { place: 'limiting', item: { key: 'limiting', label: '限量官能基', value: r.limiting === 'equal' ? '兩者等量' : name(r.limiting), status: '換算值', methodId: 'reaction.stoichiometry', details: [r.excess ? `過量官能基：${name(r.excess)}` : null, `方法：${DIRECT}`] } },
      );
      if (stoich) {
        const cols = componentCols(formulation);
        const unit = UNIT_LABEL[stoich.unit] ?? stoich.unit;
        const how = `保持「${setup.nameA}」一側的用量不變，按比例調整「${setup.nameB}」一側所有成分（成分之間的相對比例不變），使兩類官能基等量`;
        for (const row of stoich.rows) {
          const col = cols.get(row.id);
          if (!col) continue;
          const old = prep.items.find((i) => i.id === row.id);
          const base = { group: 'other' as const, table: 'main', col: row.id, colLabel: col.label, colOrder: col.order };
          detail.push({ ...base, row: `理論配比用量（${unit}）`, rowOrder: 900, item: { key: `stoich-${row.id}`, label: `理論配比用量— ${col.label}`, value: row.amount === null ? null : round(row.amount, 4), unit, status: '換算值', reason: row.amount === null ? '算不出' : undefined, methodId: 'reaction.stoichiometry', details: [how, row.parts !== null && row.parts !== undefined ? `調整後（重量份，以目前固體總量為 100 份計）：${round(row.parts, 4)}` : null, `方法：${DIRECT}`] } });
          if (stoich.unit === 'g') continue; // 任務 P8-53：用量單位是 g 時，「目前用量（g）」與成分明細的「質量（g）」相同，不重複列
          detail.push({ ...base, row: `目前用量（${unit}）`, rowOrder: 901, item: { key: `current-${row.id}`, label: `目前用量— ${col.label}`, value: old && old.amountOld !== null ? round(old.amountOld, 4) : null, unit, status: '使用者輸入', methodId: 'composition.user_input', details: ['配方頁輸入的用量'] } });
        }
      }
    }
    return { formula, detail };
  }, [problem, convValid, prep, state, conv, stoich, formulation, showStoich, showNetwork]);
  const shown = useMemo(() => withNote(withAssumption(bundle, assumed, ASSUMED_LAYER1_PLACES), conversionNote, CONVERSION_NOTE_PLACES), [bundle, assumed, conversionNote]);
  usePublishResults('layer1', shown);
  return null;
}

/** 優化頁的「找最佳配比」設定（任務 P8-16：從分析設定移過來；改了直接重算，不必重新分析） */
export interface ScanSettingsInput {
  scanOptionIndex: number;
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
}

/** 任務 P8-49 第四節 1：掃描目標的名稱（TypeScript 的 SCAN_OPTIONS 與黃金檔不改）在畫面上也用「完全反應後殘留」 */
export const scanLabel = (label: string): string => label.replace('殘留官能基', '完全反應後殘留');

/** 找最佳配比（配比掃描）：用上次分析的配方與反應完成度，依優化頁的設定計算 */
export function ScanSection({ l, s }: { l: Layer1State; s: ScanSettingsInput }) {
  const { prep, conv, convValid } = l;
  const optionIndex = SCAN_OPTIONS[s.scanOptionIndex] ? s.scanOptionIndex : 0;
  const totals = prep ? groupTotals(prep.setup) : null;
  const auto = defaultScanSettings(totals && totals.nA > 0 ? totals.nB / totals.nA : 1);
  const minText = s.scanMinText.trim() !== '' ? s.scanMinText : String(round(auto.min, 6));
  const maxText = s.scanMaxText.trim() !== '' ? s.scanMaxText : String(round(auto.max, 6));
  const pointsText = s.scanPointsText.trim() !== '' ? s.scanPointsText : String(auto.points);
  const option = SCAN_OPTIONS[optionIndex];
  const settings = { min: parseNumber(minText), max: parseNumber(maxText), points: parseNumber(pointsText) };
  const settingsError = checkScanSettings(settings);
  const scanState = useEngineCall<ScanResult | null>(
    prep !== null && convValid && settingsError === null ? JSON.stringify([prep.setup, conv / 100, option.property, option.direction, minText, maxText, pointsText]) : null,
    () => scanLayer1ViaEngine((prep as Extract<PrepareOutcome, { ok: true }>).setup, conv / 100, option, settings),
  );
  const scan = settingsError === null && scanState !== null && scanState.kind === 'done' ? scanState.value : null;
  const best = scan && scan.bestSetup && prep ? describeAmounts(prep, scan.bestSetup) : null;
  const atBoundary = scan?.bestIndex != null && (scan.bestIndex === 0 || scan.bestIndex === scan.points.length - 1);
  useReportProgress('theory', settingsError === null && scanState !== null && scanState.kind === 'working');
  if (prep === null) return <p role="status">計算中…</p>;
  if (!convValid) return <p className="form-error" role="alert">反應完成度必須是 0–100 的數字（請在配方頁的分析設定修改後重新分析）。</p>;
  const unit = best ? UNIT_LABEL[best.unit] ?? best.unit : '';
  return (
    <>
      <p className="crosslink-notes" id="scan-description">
        目標：{scanLabel(option.label)}（{option.description}）；當量比（{prep.setup.nameB}／{prep.setup.nameA}）範圍 {minText} 至 {maxText}，{pointsText} 點{s.scanMinText.trim() === '' && s.scanMaxText.trim() === '' ? '（自動，包含目前配方的當量比）' : ''}。反應完成度用分析設定的值（{round(conv, 4)}%）。狀態：估算值。
      </p>
      {settingsError && (
        <div className="error" role="alert">
          <p>{settingsError}</p>
        </div>
      )}
      {settingsError === null && scanState !== null && scanState.kind === 'working' && <p role="status">計算中…</p>}
      {settingsError === null && scanState !== null && scanState.kind === 'error' && <p className="structure-notice" role="status">無法計算：{scanState.message}</p>}
      {scan && (
        <>
          <ScanChart scan={scan} option={option} nameA={prep.setup.nameA} nameB={prep.setup.nameB} />
          {scan.bestIndex === null ? (
            <p className="structure-notice">掃描範圍內此物性都不適用（例如都未凝膠），沒有最佳點。</p>
          ) : (
            <table className="formula-table scan-best">
              <tbody>
                <tr>
                  <th scope="row">模型下的最佳當量比</th>
                  <td>{sig(scan.points[scan.bestIndex].ratio)}</td>
                </tr>
                <tr>
                  <th scope="row">最佳點的{scanLabel(option.label)}</th>
                  <td>
                    {sig(scan.points[scan.bestIndex].value as number)} {option.unit}
                  </td>
                </tr>
                <tr>
                  <th scope="row">目前配方的當量比</th>
                  <td>{sig(scan.currentRatio)}</td>
                </tr>
                {best?.rows.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">最佳點的用量— {row.name}</th>
                    <td>{row.amount === null ? '缺值' : `${sig(row.amount)} ${unit}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {atBoundary && <p className="crosslink-m06">最佳點位於掃描範圍的邊界，範圍外可能更佳；請調整範圍。</p>}
        </>
      )}
      <p className="crosslink-m06" role="note">
        {SCAN_DISCLAIMER}。方法：{SCAN_MODEL_NAME}（{LAYER1_MODEL_NAME}）。
      </p>
    </>
  );
}

// ---------- SVG 曲線（不使用圖表套件） ----------

const W = 640;
const H = 300;
const M = { left: 64, right: 16, top: 16, bottom: 44 };

/** 任務 P8-53：整齊刻度。間距取 1、2、2.5、5 × 10ⁿ 中不小於 (上限−下限)/(count−1) 且最接近的；刻度是間距的整數倍並落在範圍內 */
export function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / (count - 1);
  const base = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * base).find((s) => s >= raw * (1 - 1e-9)) as number;
  const first = Math.ceil(lo / step - 1e-9);
  const last = Math.floor(hi / step + 1e-9);
  const out: number[] = [];
  for (let i = first; i <= last; i += 1) out.push(Number((i * step).toPrecision(12)));
  return out.length > 0 ? out : [lo];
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
  const allNonNegative = Math.min(...vals) >= 0;
  const pad = (yMax - yMin) * 0.08;
  yMin -= pad;
  yMax += pad;
  if (allNonNegative && yMin < 0) yMin = 0; // 任務 P8-53：數值都不小於 0 時縱軸不往下超過 0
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
  const bestX = best && best.value !== null ? sx(best.ratio) : null;
  const currentLabelLeft = bestX !== null && bestX >= sx(scan.currentRatio) - 1 && sx(scan.currentRatio) - M.left >= 40;

  return (
    <figure className="crosslink-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${scanLabel(option.label)}隨當量比變化的曲線`} preserveAspectRatio="xMidYMid meet">
        <title>{scanLabel(option.label)}隨當量比變化的曲線</title>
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
          {scanLabel(option.label).replace(/（.*）/, '')}（{option.unit}）
        </text>
        {currentInRange && (
          <g>
            <line x1={sx(scan.currentRatio)} x2={sx(scan.currentRatio)} y1={M.top} y2={H - M.bottom} className="chart-current" />
            {/* 任務 P8-53：「目前」標在虛線下端（圖框內靠底）；最佳點在虛線右側（或在左側靠邊）時改放另一側，不與圓點與「最佳」重疊 */}
            <text
              x={sx(scan.currentRatio) + (currentLabelLeft ? -8 : 8)}
              y={H - M.bottom - 6}
              textAnchor={currentLabelLeft ? 'end' : 'start'}
              className="chart-text"
            >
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
