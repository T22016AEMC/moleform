// 固化（任務 P7-3；P8-6 併入反應區；任務 P8-16 改為交給結果頁版面：配方物性只留「完全固化 Tg」與「在硬化溫度最多反應到多少」，
// 轉化率 50、80、90、100% 的 Tg 改成點開說明後的一張曲線圖）。計算由 Python 引擎完成（`/crosslink/cure`），這裡只送請求、整理結果，不計算任何化學量。
import { useEffect, useMemo } from 'react';
import type { CrosslinkResult } from '../../core/crosslink/types';
import { computeFormulation } from '../../core/formulation/compute';
import type { Formulation } from '../../core/formulation/types';
import type { ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import { usePublishResults } from '../results/ResultsLayout';
import type { FormulaEntry, ResultsBundle } from '../results/layout';
import { sig, withPm } from '../results/numberFormat';
import { niceTicks } from '../results/ticks';
import { computeCureViaEngine, cureBody, type CureData, type CureKinetics, type CureOutcome, type CureShrinkage, type CureTdCured, type CureTemperatureRanges } from '../engine/crosslinkEngine';
import { NO_REACTION_TEXT, plainText, unsupportedKind } from '../results/vocabulary';
import { SHRINKAGE_EXCLUDED_TEXT, SHRINKAGE_KIND_DIRECT, SHRINKAGE_SIGN_TEXT, TEMP_NO_RANGE_TEXT } from './cureText';
import { ASSUMED_CURE_PLACES, withAssumption } from './assumption';
import { estimatedConversionPct, kineticsEntries } from './kineticsItems';
import { parseNumber, round, useEngineCall } from './Layer1Cards';

interface Props {
  result: CrosslinkResult;
  formulation: Formulation | null;
  /** 硬化溫度（配方頁的分析設定；任務 P8-5） */
  tempText: string;
  /** 任務 P8-40：分解溫度的定義（分析設定；99、98、95、90、50） */
  tdLevel?: number;
  /** 任務 P8-21：有配對判為「可能不反應」或「請確認」時，說明多一行「假設反應會進行」 */
  assumed?: boolean;
  /** 任務 P8-45：硬化動力學估算出的反應程度（%；算不出為 null）。凝膠與網路的說明用它與「反應完成度」設定比對 */
  onEstimate?: (pct: number | null) => void;
}

/** 固化的引擎請求與結果；交給結果頁版面 */
export function CurePublisher({ result, formulation, tempText, tdLevel, assumed = false, onEstimate }: Props) {
  const temp = parseNumber(tempText);
  const tempBlank = tempText.trim() === '';
  const tempValid = tempBlank || (Number.isFinite(temp) && temp > -273.15 && temp <= 2000);
  const body = useMemo(() => {
    if (!formulation || !tempValid) return null;
    const mw: Record<string, number | undefined> = {};
    const unitWeights: Record<string, number | undefined> = {};
    for (const c of result.components) {
      mw[c.id] = c.molarMass ?? undefined;
      if (c.distribution) unitWeights[c.id] = c.distribution.mUnit;
    }
    return cureBody(result, formulation, computeFormulation(formulation, mw, { unitWeights }), mw, tempBlank ? null : temp, tdLevel);
  }, [result, formulation, tempValid, tempBlank, temp, tdLevel]);
  const key = useMemo(() => (body === null ? null : JSON.stringify(body)), [body]);
  const state = useEngineCall<CureOutcome>(key, () => computeCureViaEngine(body as Record<string, unknown>));
  useReportProgress('cure', state !== null && state.kind === 'working');
  const kinetics = useMemo<CureKinetics | null>(() => (state !== null && state.kind === 'done' ? state.value.kinetics ?? null : null), [state]);
  const estimatePct = useMemo(() => estimatedConversionPct(kinetics), [kinetics]);
  useEffect(() => {
    onEstimate?.(estimatePct);
  }, [estimatePct, onEstimate]);
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (state === null || state.kind === 'working') return null;
    if (state.kind === 'error') return { formula: [{ place: 'cure-tg', item: { key: 'cure-tg', label: '完全固化 Tg', value: null, status: 'missing', reason: `無法計算：${state.message}` } }] };
    const v = state.value;
    if (!v.supported) {
      const kind = unsupportedKind(v.reason);
      return {
        formula: [
          {
            place: 'cure-tg',
            item: {
              key: 'cure-tg',
              label: '完全固化 Tg',
              value: null,
              status: kind === 'data' ? 'missing' : '不適用',
              reason: kind === 'system' ? `不適用：此反應體系不計算固化前後的 Tg` : kind === 'none' ? `不適用：${NO_REACTION_TEXT}` : v.reason,
              details: [`原因：${v.reason}`],
            },
          },
          ...kineticsEntries(v.kinetics ?? null),
          ...(v.temperatureRanges ? temperatureEntries(v.temperatureRanges) : []),
          ...curedTdEntries(v.tdCured),
        ],
      };
    }
    return { formula: [...cureEntries(v), ...kineticsEntries(v.kinetics ?? null, maxConversionInfo(v)), ...curedTdEntries(v.tdCured), ...temperatureEntries(v.temperatureRanges), ...shrinkageEntries(v.shrinkage)] };
  }, [state]);
  const shown = useMemo(() => withAssumption(bundle, assumed, ASSUMED_CURE_PLACES), [bundle, assumed]);
  usePublishResults('cure', shown);
  return null;
}

/** 任務 P8-44 C3：配方有環氧、環氧參與反應且占固體 ≥ 20 wt% 時，在分解溫度之外多一行「固化後（環氧網路）」；其他情況沒有這一行。任務 P8-49：理論上不會凝膠時名稱是「固化後（環氧）」（引擎給的 name） */
export const TD_CURED_KEY = 'td-cured';
export function curedTdEntries(d: CureTdCured | null | undefined): FormulaEntry[] {
  if (!d || d.status !== 'ok') return [];
  const name = d.name !== '' ? d.name : '固化後（環氧網路）';
  const lv = Object.entries(d.levels).sort((a, b) => Number(b[0]) - Number(a[0]));
  return [
    {
      place: TD_CURED_KEY,
      item: {
        key: TD_CURED_KEY,
        label: `分解溫度 ${d.levelLabel}— ${name}`,
        value: String(Number(d.tdC.toFixed(1))),
        unit: '°C',
        pm: String(Number(d.uncertainty.value.toPrecision(3))),
        status: '估算值',
        methodId: 'td.cured_epoxy',
        meta: { tdC: d.tdC, level: d.level, levelLabel: d.levelLabel },
        details: [
          `${name}：${d.levelLabel} ${sig(d.tdC)} °C ± ${Number(d.uncertainty.value.toPrecision(3))} °C`,
          `五個等級：${lv.map(([x, v]) => `Td${x} ${sig(v.tdC)} °C`).join('、')}`,
          `適用條件：環氧參與反應，環氧占固體 ${sig(d.epoxyWtPct)} wt%（門檻 ${d.minWtPct} wt%；${d.epoxyNames.join('、')}）`,
          typeof d.epoxyMolKg === 'number' && typeof d.tdShiftC === 'number'
            ? `環氧連接濃度 ${sig(d.epoxyMolKg)} mol/kg，Td95 起點 358 °C 修正 ${d.tdShiftC < 0 ? '−' : '＋'}${Math.abs(d.tdShiftC).toFixed(1)} °C（最多 ± 20 °C）`
            : '環氧連接濃度算不出（缺分子量或聚合度），維持 358 °C，未依配方修正',
          plainText(d.note),
          '原本的成分分解溫度改標為「固化前各成分」；完全固化 Tg 與分解溫度的比較改拿這一行比較',
        ],
      },
    },
  ];
}

function temperatureEntries(data: CureTemperatureRanges): FormulaEntry[] {
  return data.rows.map((r, i) => ({
    place: 'rule-temp',
    sub: i,
    item: {
      key: `rule-temp-${r.ruleId}`,
      label: `文獻反應溫度— ${r.label}`,
      value: r.text,
      status: '文獻值',
      methodId: 'reaction.rule_temperature',
      details: [
        r.conditions !== '' ? r.conditions : r.status === 'photo' ? `光觸發（${r.catalyst}），溫度不是觸發條件` : `${TEMP_NO_RANGE_TEXT}（反應規則表沒有這一項）`,
        plainText(data.note),
        `出處：${r.source}`,
      ],
    },
  }));
}

/** 固化收縮：配方物性顯示轉化率 100% 的值，其他轉化率與各反應的體積變化放說明 */
function shrinkageEntries(data: CureShrinkage): FormulaEntry[] {
  const direct = data.reactions.filter((r) => r.kind === 'direct');
  const interpreted = data.reactions.filter((r) => r.kind === 'interpreted');
  if (data.status === 'missing') return [{ place: 'shrinkage', item: { key: 'shrinkage', label: '固化收縮', value: null, status: 'missing', reason: data.reason } }];
  const full = data.table.find((r) => Math.abs(r.conversion - 1) < 1e-9) ?? data.table[data.table.length - 1];
  if (!full) return [];
  return [
    {
      place: 'shrinkage',
      item: {
        key: 'shrinkage',
        label: `固化收縮（完全反應）`,
        value: full.totalPct,
        unit: '%',
        status: '估算值',
        methodId: 'reaction.shrinkage',
        details: [
          SHRINKAGE_SIGN_TEXT,
          ...data.table.map((r) => `轉化率 ${sig(r.conversion * 100)}%：${sig(r.totalPct)} %`),
          ...direct.map((r) => `${r.name}：${SHRINKAGE_KIND_DIRECT} ΔV = ${round(r.deltaV ?? 0, 4)} cm³/mol。出處：${r.source}`),
          ...interpreted.map((r) => `${r.name}：${r.interpretation} ΔV = ${round(r.deltaV ?? 0, 4)} cm³/mol。${plainText(r.note ?? '')}出處（沿用環氧開環的值）：${r.source ?? ''}`),
          ...data.excluded.map((r) => `${r.name}：${SHRINKAGE_EXCLUDED_TEXT}（${r.reason}）`),
          `收縮換算用的配方密度 = ${round(data.density.gPerCm3, 4)} g/cm³`,
          ...(data.density.components ?? []).filter((c) => c.densitySource === 'user').map((c) => `${c.name} 的密度 ${c.density} g/cm³：${c.densitySourceLabel ?? '使用者輸入'}${c.userDensitySource ? `；來源：${c.userDensitySource}` : '；未填來源'}`),
          plainText(data.note),
        ],
      },
    },
  ];
}

function tdMethodText(method: string | undefined): string {
  if (method === 'newMethod') return '新方法';
  if (method === 'publicMeasured') return '公開實測值';
  if (method === 'phenolicPublic') return '酚醛公開值';
  return '書的基團加成';
}

/** 任務 P8-18：完全固化 Tg 的網路基準（成分的無限分子量 Tg，不套用 −K/Mn）；固化前 Tg 仍用分子量修正後的成分 Tg。任務 P8-19：寡聚物系列用系列的無限分子量 Tg */
function networkBaseLines(data: CureData): string[] {
  const nb = data.networkBase ?? (data.tg0.status === 'predicted' ? data.tg0.networkBase : undefined);
  if (!nb) return [];
  if (nb.status !== 'predicted') return [`網路基準缺值：${nb.reason}`];
  const segments = nb.segments ?? [];
  return [
    `網路基準 ${sig(nb.tgC)} °C：${nb.model}`,
    // 任務 P8-53：環氧＋硬化劑接成反應後的重複單元；多組時加占比
    ...segments.map((g) => `${g.epoxy}＋${g.hardener}：鏈段 Tg ${sig(g.tgC)} °C${segments.length > 1 ? `（占 ${sig(g.share * 100)} %）` : ''}`),
    ...nb.components.map((c) =>
      c.series
        ? `${c.name}：固化前用未硬化樹脂的文獻 Tg ${round(c.tg0K, 4)} K；網路基準用「${c.series.seriesName}」的無限分子量 Tg ${round(c.tgInfK, 4)} K（依結構屬於該系列，n = ${c.series.n}；${c.series.source}）`
        : c.kUsed !== null && c.mn !== null
          ? `${c.name}：固化前用「無限分子量 Tg − K/Mn」= ${round(c.tg0K, 4)} K；網路基準用無限分子量 Tg = ${round(c.tgInfK, 4)} K（加回 K/Mn = ${round(c.kUsed, 5)} ÷ ${round(c.mn, 4)} = ${round(c.addedBackK, 4)} K）`
          : `${c.name}：Tg ${round(c.tgInfK, 4)} K（沒有做分子量修正，固化前與網路基準相同）`,
    ),
    ...(nb.skipped.length > 0 && nb.skippedNote ? [`未計入網路基準：${nb.skipped.join('、')}（${nb.skippedNote}）`] : []),
  ];
}

/** 「在 X °C 最多反應到多少」（玻璃化限制）：任務 P8-45 起不再獨立一列，併入硬化後反應程度的說明 */
function maxConversionInfo(data: CureData): { cureTempC: number; low: number; high: number; note: string } | null {
  const pc = data.postCure;
  if (pc.status !== 'predicted' || pc.maxConversion === null) return null;
  return { cureTempC: pc.maxConversion.cureTempC, low: pc.maxConversion.high, high: pc.maxConversion.low, note: data.notes.maxConversion };
}

/**
 * 任務 P9-1：完全固化 Tg 點開後直接顯示的三行（數字用 sig；沒有的那行省略）。
 * 有 segments：「環氧與硬化劑接成的鏈段 Tg 為 131 °C，交聯後再提高 42–56 °C」；沒有：「交聯前的基準 Tg 為 X °C，交聯後再提高 A–B °C」。
 */
export function tgInfBrief(data: CureData): string[] {
  const { tgInf, postCure } = data;
  if (tgInf.status !== 'predicted') return [];
  const out: string[] = [];
  const nb = data.networkBase ?? (data.tg0.status === 'predicted' ? data.tg0.networkBase : undefined);
  if (nb && nb.status === 'predicted') {
    const rise = `交聯後再提高 ${sig(tgInf.deltaLowK)}–${sig(tgInf.deltaHighK)} °C`;
    out.push(nb.segments && nb.segments.length > 0 ? `環氧與硬化劑接成的鏈段 Tg 為 ${sig(nb.tgC)} °C，${rise}` : `交聯前的基準 Tg 為 ${sig(nb.tgC)} °C，${rise}`);
  }
  if (postCure.status === 'predicted') {
    const picks = [0.5, 0.8, 0.9].map((x) => postCure.table.find((r) => Math.abs(r.conversion - x) < 1e-9)).filter((r): r is NonNullable<typeof r> => r !== undefined);
    if (picks.length > 0) out.push(`轉化率 ${picks.map((r) => `${sig(r.conversion * 100)} %`).join('、')} 時的 Tg 約 ${picks.map((r) => `${sig(r.low.tgC)}–${sig(r.high.tgC)}`).join('、')} °C`);
    out.push(`要完全固化，硬化溫度需達 ${sig(postCure.minFullCureTemp.low.tgC)}–${sig(postCure.minFullCureTemp.high.tgC)} °C`);
  }
  return out;
}

export function cureEntries(data: CureData): FormulaEntry[] {
  const { tg0, mCrl, tgInf, postCure, td, notes } = data;
  const out: FormulaEntry[] = [];
  const est = '估算值';
  if (tgInf.status === 'predicted') {
    const curve = postCure.status === 'predicted' ? postCure.curve ?? postCure.table : null;
    out.push({
      place: 'cure-tg',
      item: {
        key: 'cure-tg',
        label: '完全固化 Tg',
        value: `${tgInf.low.tgC}～${tgInf.high.tgC}`,
        unit: '°C',
        status: est,
        ...(tgInf.uncertainty ? { pm: String(Number(tgInf.uncertainty.value.toPrecision(3))) } : {}),
        ...(tgInf.uncertainty?.basis ? { pmBasis: tgInf.uncertainty.basis } : {}),
        methodId: 'cure.tg_full',
        ...(curve && tg0.status === 'predicted' ? { chart: <CureCurve curve={curve} tg0C={tg0.tgC} cureTempC={postCure.status === 'predicted' ? postCure.maxConversion?.cureTempC ?? null : null} pm={tgInf.uncertainty?.value} /> } : {}),
        // 任務 P9-1：直接顯示三行重點；其餘收進「計算過程」（只留下限、上限、網路基準、λ、M_crl 的數值與出處）
        brief: tgInfBrief(data),
        details: [
          `下限 ${round(tgInf.low.tgC, 4)} °C（${round(tgInf.low.tgK, 4)} K）；${tgInf.low.source}`,
          `上限 ${round(tgInf.high.tgC, 4)} °C（${round(tgInf.high.tgK, 4)} K）；${tgInf.high.source}`,
          ...networkBaseLines(data),
          postCure.status === 'predicted' ? `λ = ${round(postCure.lambda.low, 3)}／${round(postCure.lambda.high, 3)}；${data.models.postCure}` : null,
          mCrl.status === 'predicted' ? `完全反應時的交聯點間分子量 M_crl = ${round(mCrl.value, 4)} g/mol` : null,
        ],
      },
    });
  } else {
    out.push({ place: 'cure-tg', item: { key: 'cure-tg', label: '完全固化 Tg', value: null, status: '缺值', reason: tgInf.reason } });
  }
  const tdRows = [
    ...(td.cured ? [`${td.cured.name}：${sig(td.cured.tdC)} °C（${round(td.cured.tdK, 4)} K，±${round(td.cured.uncertainty.value, 3)} K；${td.cured.methodLabel}）——比較時改拿這一行，不用下面各成分的值`] : []),
    ...td.components.map((c) => `${c.name}：${c.status === 'ok' && c.tdC !== null && c.tdK !== null ? `${sig(c.tdC)} °C（${round(c.tdK, 4)} K${c.uncertainty ? `，±${round(c.uncertainty.value, 3)} K` : ''}；${tdMethodText(c.method)}）` : `未比較（${c.reason ?? '—'}）`}`),
    ...td.excluded.map((c) => `${c.name}：未比較（${c.reason}）`),
  ];
  const lv = td.levelLabel ? ` ${td.levelLabel}` : '';
  const item: ResultItem = {
    key: 'tginf-td',
    label: '完全固化 Tg 與分解溫度比較',
    // 任務 P8-40：比較用分析設定選的 TdX，值裡寫出是哪一個
    value: td.warning.status === 'triggered' ? `⚠ 完全固化 Tg 高於「${td.lowest?.name ?? ''}」的分解溫度${lv}，可能先分解` : td.warning.status === 'near' ? `接近分解溫度${lv}` : td.warning.status === 'clear' ? `低於分解溫度${lv}` : null,
    status: td.warning.status === 'cannot-judge' ? '缺值' : est,
    ...(td.warning.status === 'cannot-judge' ? {} : { methodId: 'cure.td_compare' }),
    ...(td.warning.status === 'cannot-judge' ? { reason: td.warning.text } : {}),
    details: [...(td.levelLabel ? [`比較用的分解溫度：${td.levelLabel}（分析設定的「分解溫度定義」）`] : []), td.warning.text, ...tdRows, td.model, notes.td],
  };
  out.push({ place: 'tginf-td', item });
  return out;
}

// ---------- 固化曲線（轉化率 0–100% 對 Tg，含範圍帶；SVG，不使用圖表套件） ----------

const W = 520;
const H = 260;
const M = { left: 56, right: 16, top: 14, bottom: 40 };

export function CureCurve({ curve, tg0C, cureTempC, pm }: { curve: { conversion: number; low: { tgC: number }; high: { tgC: number } }[]; tg0C: number; cureTempC: number | null; pm?: number }) {
  if (curve.length < 2) return null;
  const pts = curve.some((p) => p.conversion === 0) ? curve : [{ conversion: 0, low: { tgC: tg0C }, high: { tgC: tg0C } }, ...curve];
  const ys = pts.flatMap((p) => [p.low.tgC, p.high.tgC]).concat(cureTempC !== null ? [cureTempC] : []);
  let yMin = Math.min(...ys);
  let yMax = Math.max(...ys);
  const pad = Math.max(5, (yMax - yMin) * 0.08);
  yMin -= pad;
  yMax += pad;
  const sx = (x: number) => M.left + x * (W - M.left - M.right);
  const sy = (y: number) => H - M.bottom - ((y - yMin) / (yMax - yMin)) * (H - M.top - M.bottom);
  const lo = pts.map((p) => `${sx(p.conversion).toFixed(1)},${sy(p.low.tgC).toFixed(1)}`);
  const hi = pts.map((p) => `${sx(p.conversion).toFixed(1)},${sy(p.high.tgC).toFixed(1)}`);
  const ticks = niceTicks(yMin, yMax); // 任務 P9-1：縱軸用整齊刻度（上下限不變；溫度可以是負的）
  const fmt = (v: number) => (pm ? withPm(v, pm)?.value ?? sig(v) : sig(v));
  return (
    <figure className="cure-curve">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="轉化率對 Tg 的固化曲線" preserveAspectRatio="xMidYMid meet">
        <title>轉化率對 Tg 的固化曲線</title>
        <rect x={M.left} y={M.top} width={W - M.left - M.right} height={H - M.top - M.bottom} className="chart-plot" />
        {ticks.map((v) => (
          <g key={v}>
            <line x1={M.left} x2={W - M.right} y1={sy(v)} y2={sy(v)} className="chart-grid" />
            <text x={M.left - 6} y={sy(v) + 4} textAnchor="end" className="chart-text">
              {sig(v)}
            </text>
          </g>
        ))}
        {[0, 25, 50, 75, 100].map((x) => (
          <text key={x} x={sx(x / 100)} y={H - M.bottom + 16} textAnchor="middle" className="chart-text">
            {x}
          </text>
        ))}
        <text x={(M.left + W - M.right) / 2} y={H - 6} textAnchor="middle" className="chart-text">
          轉化率（%）
        </text>
        <text transform={`translate(14 ${(M.top + H - M.bottom) / 2}) rotate(-90)`} textAnchor="middle" className="chart-text">
          Tg（°C）
        </text>
        <polygon points={[...lo, ...hi.slice().reverse()].join(' ')} className="chart-band" />
        <polyline points={lo.join(' ')} className="chart-line" fill="none" />
        <polyline points={hi.join(' ')} className="chart-line" fill="none" />
        {cureTempC !== null && (
          <g>
            <line x1={M.left} x2={W - M.right} y1={sy(cureTempC)} y2={sy(cureTempC)} className="chart-current" />
            <text x={W - M.right - 4} y={sy(cureTempC) - 4} textAnchor="end" className="chart-text">
              硬化溫度 {sig(cureTempC)} °C
            </text>
          </g>
        )}
      </svg>
      <figcaption>
        色帶＝完全固化 Tg 的下限至上限算出的範圍；轉化率 0% 為固化前 Tg（{fmt(tg0C)} °C）。{cureTempC !== null ? '虛線為硬化溫度：Tg 追上硬化溫度後反應幾乎停止（玻璃化）。' : ''}
      </figcaption>
    </figure>
  );
}
