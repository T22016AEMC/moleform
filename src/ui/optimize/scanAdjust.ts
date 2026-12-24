// 優化頁 C「目標反推」的調整項（任務 P8-31 第 13 點）：把「一個調整項的一個值」變成一份改過的配方（Formulation）。
// 當量比沿用找最佳配比的範圍與點數（用引擎的 setup_at_ratio，與每個掃描點相同）；共聚物組成沿用 P8-28 的 pointComponent（11 點加目前組成）；
// 固含量只改 Liquid 區的用量。這裡只決定「配方改成什麼」，不計算任何物性（物性由 PointProbe 重跑結果頁的計算）。
import { groupTotals } from '../../core/crosslink/layer1/layer1';
import { describeAmounts, type PrepareOutcome } from '../../core/crosslink/layer1/prepare';
import { checkScanSettings, defaultScanSettings, type ScanSettings } from '../../core/crosslink/layer1/stoich';
import { DEFAULT_MARK_COLOR } from '../../core/crosslink/draw';
import type { Component, Formulation, FormulationOutcome } from '../../core/formulation/types';
import { analyzeRepeatUnitInWorker } from '../../worker/client';
import { analyzeCrosslinkViaEngine, prepareBody, prepareLayer1ViaEngine, setupsAtRatiosViaEngine } from '../engine/crosslinkEngine';
import { componentsOf, cureTempOf } from '../crosslink/CrosslinkPage';
import { cureTimeMinOf } from '../crosslink/cureText';
import type { AnalysisSettings, AnalysisSnapshot } from '../results/analysis';
import { pointComponent, SCAN_X_PERCENT, scanTargets } from './scanPoints';
import type { AdjustKind } from './goals';

export interface ScanPointDef {
  key: string;
  kind: 'grid' | 'current';
  /** 調整項的值（當量比；單元 1 的 mol%；固含量 %） */
  x: number;
  formulation: Formulation;
}

export type Planned<T> = { ok: true; value: T } | { ok: false; reason: string };

/** 掃描點的軸：名稱、單位、數字寫法 */
export const AXIS: Record<AdjustKind, { name: string; unit: string; fmt: (x: number) => string }> = {
  ratio: { name: '當量比', unit: '', fmt: (x) => String(Number(x.toPrecision(4))) },
  copolymer: { name: '單元 1 的組成', unit: 'mol%', fmt: (x) => String(Number(x.toPrecision(4))) },
  solid: { name: '固含量', unit: '%', fmt: (x) => String(Number(x.toPrecision(4))) },
};

/** 配方裡的數值（用量）取 6 位有效數字，掃描點與「套用」用同一份數字 */
export const roundAmount = (v: number): number => Number(v.toPrecision(6));

const parseText = (t: string): number => (t.trim() === '' ? Number.NaN : Number(t.trim()));

// ---------- 當量比 ----------

export type RatioPrep = Extract<PrepareOutcome, { ok: true }>;

/** 第 1 層的輸入（與結果頁反應區同樣：第 0 層判定 → 引擎整理）；不能算時回傳原因 */
export async function ratioPrep(snapshot: Pick<AnalysisSnapshot, 'formulation' | 'outcome' | 'settings'>): Promise<Planned<RatioPrep>> {
  const comps = componentsOf(snapshot.formulation);
  if (comps.length === 0) return { ok: false, reason: '配方裡還沒有成分' };
  const analysis = await analyzeCrosslinkViaEngine(comps, DEFAULT_MARK_COLOR, cureTempOf(snapshot.settings.cureTempText), { cureTimeMin: cureTimeMinOf(snapshot.settings.cureTimeSecText), formulation: snapshot.formulation });
  if (!analysis.ok) return { ok: false, reason: analysis.error };
  const prep = await prepareLayer1ViaEngine(prepareBody(analysis.value.result, snapshot.formulation, snapshot.outcome));
  if (!prep.ok) return { ok: false, reason: prep.error };
  if (!prep.value.ok) return { ok: false, reason: prep.value.reason };
  return { ok: true, value: prep.value };
}

/** 找最佳配比的範圍與點數（優化頁的設定；空白＝自動）→ 掃描設定；有問題回傳原因 */
export function ratioScanSettings(s: Pick<AnalysisSettings, 'scanMinText' | 'scanMaxText' | 'scanPointsText'>, prep: RatioPrep): Planned<ScanSettings> {
  const { nA, nB } = groupTotals(prep.setup);
  const auto = defaultScanSettings(nA > 0 ? nB / nA : 1);
  const settings: ScanSettings = {
    min: s.scanMinText.trim() !== '' ? parseText(s.scanMinText) : auto.min,
    max: s.scanMaxText.trim() !== '' ? parseText(s.scanMaxText) : auto.max,
    points: s.scanPointsText.trim() !== '' ? parseText(s.scanPointsText) : auto.points,
  };
  const problem = checkScanSettings(settings);
  return problem === null ? { ok: true, value: settings } : { ok: false, reason: problem };
}

/** 當量比的掃描點：範圍內等間隔的點加目前配方 */
export async function ratioPoints(formulation: Formulation, prep: RatioPrep, settings: ScanSettings): Promise<Planned<ScanPointDef[]>> {
  const ratios = Array.from({ length: settings.points }, (_, i) => settings.min + ((settings.max - settings.min) * i) / (settings.points - 1));
  const r = await setupsAtRatiosViaEngine(prep.setup, ratios);
  if (!r.ok) return { ok: false, reason: r.error };
  const points: ScanPointDef[] = [];
  for (let i = 0; i < ratios.length; i++) {
    const rows = describeAmounts(prep, r.value.setups[i]).rows;
    if (rows.some((row) => row.amount === null)) return { ok: false, reason: `當量比 ${AXIS.ratio.fmt(ratios[i])} 的用量無法換回「${formulation.solid.unit}」（缺分子量或沒有勾選樹脂）` };
    const amounts = new Map(rows.map((row) => [row.id, roundAmount(row.amount as number)]));
    points.push({
      key: `ratio-${i}`,
      kind: 'grid',
      x: ratios[i],
      formulation: { ...formulation, solid: { ...formulation.solid, components: formulation.solid.components.map((c) => (amounts.has(c.id) ? { ...c, amount: amounts.get(c.id) as number } : c)) } },
    });
  }
  points.push({ key: 'ratio-current', kind: 'current', x: r.value.currentRatio, formulation });
  return { ok: true, value: points };
}

// ---------- 共聚物組成 ----------

/** 可掃描的共聚物（兩個單元；Solid 區優先，沒有指定時取第一個） */
export function copolymerTarget(formulation: Formulation, preferId: string | null): { c: Component; area: 'solid' | 'liquid' } | null {
  const solid = formulation.solid.components;
  const liquid = formulation.liquid.components;
  const t = scanTargets([...solid, ...liquid]).scannable.map((c) => ({ c, area: (solid as Component[]).includes(c) ? ('solid' as const) : ('liquid' as const) }));
  return t.find((x) => x.c.id === preferId) ?? t[0] ?? null;
}

const replaceComponent = (f: Formulation, area: 'solid' | 'liquid', id: string, next: Component): Formulation =>
  area === 'solid'
    ? { ...f, solid: { ...f.solid, components: f.solid.components.map((c) => (c.id === id ? (next as typeof c) : c)) } }
    : { ...f, liquid: { ...f.liquid, components: f.liquid.components.map((c) => (c.id === id ? (next as typeof c) : c)) } };

/** 共聚物組成的掃描點：單元 1 的莫耳分率 0、10…100 % 加目前組成（與 P8-28 的組成掃描同一組點） */
export async function copolymerPoints(formulation: Formulation, target: { c: Component; area: 'solid' | 'liquid' }): Promise<Planned<ScanPointDef[]>> {
  const now = await analyzeRepeatUnitInWorker(target.c.canonicalSmiles, target.c.polymer);
  const comp = now?.ok ? now.units : undefined;
  const xNow = comp && comp.length === 2 ? comp[0].molFraction : null;
  if (xNow === null) return { ok: false, reason: '目前的共聚物組成無法分析（單元結構或比例有問題），請先在配方頁修正' };
  const points: ScanPointDef[] = SCAN_X_PERCENT.map((pct) => ({
    key: `copolymer-${pct}`,
    kind: 'grid' as const,
    x: pct,
    formulation: replaceComponent(formulation, target.area, target.c.id, pointComponent(target.c, pct / 100)),
  }));
  points.push({ key: 'copolymer-current', kind: 'current', x: xNow * 100, formulation });
  return { ok: true, value: points };
}

// ---------- 固含量 ----------

/** 固含量的掃描點：Solid 區不變，Liquid 區總量改成使固含量為 10、20…90 %，Liquid 各溶劑的比例不變；加目前配方 */
export function solidPoints(formulation: Formulation, outcome: FormulationOutcome): Planned<ScanPointDef[]> {
  const o = outcome.results.overall;
  const solid = o.solidMass.value;
  const liquid = o.liquidMass.value;
  const sc = o.solidContent.value;
  if (formulation.liquid.components.length === 0) return { ok: false, reason: '配方沒有 Liquid 區成分' };
  if (typeof solid !== 'number' || typeof liquid !== 'number' || typeof sc !== 'number' || !(solid > 0) || !(liquid > 0)) {
    return { ok: false, reason: 'Solid 與 Liquid 都要有實際用量（g），才能算固含量；請在配方頁填 g 或總重' };
  }
  const masses = outcome.results.liquid?.components.map((c) => c.massG?.value) ?? [];
  if (masses.length !== formulation.liquid.components.length || masses.some((m) => typeof m !== 'number' || !(m >= 0))) {
    return { ok: false, reason: 'Liquid 區各溶劑的質量算不出來' };
  }
  const points: ScanPointDef[] = [10, 20, 30, 40, 50, 60, 70, 80, 90].map((s) => {
    const factor = (solid * (100 - s)) / s / liquid;
    const comps = formulation.liquid.components.map((c, i) => ({ ...c, amount: roundAmount((masses[i] as number) * factor) }));
    return {
      key: `solid-${s}`,
      kind: 'grid' as const,
      x: s,
      formulation: { ...formulation, liquid: { unit: 'g' as const, components: comps }, liquidTotalG: undefined, liquidFromTarget: undefined, targetSolidContentPct: undefined, targetSolidContentBasis: undefined },
    };
  });
  points.push({ key: 'solid-current', kind: 'current', x: sc, formulation });
  return { ok: true, value: points };
}
