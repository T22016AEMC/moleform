// 共聚物組成掃描的執行（任務 P8-28）：逐點送現有的引擎端點（與結果頁成分明細相同的請求），不改引擎、不另寫計算。
import type { Component } from '../../core/formulation/types';
import { withEstimatedPdi } from '../../core/polymer/novolacMn';
import { analyzeRepeatUnitInWorker } from '../../worker/client';
import { getBridge, type EngineReply } from '../engine/engineClient';
import { isSelected } from '../results/selection';
import { pointCells, pointComponent, pointRequests, polymerMn, SCAN_X_PERCENT, unitFractions, type ScanCells, type ScanPropKey } from './scanPoints';

export interface ScanRow {
  key: string;
  kind: 'grid' | 'current';
  /** 單元 1 的莫耳分率（0–1）與質量分率（0–1；算不出為 null） */
  xMol: number;
  wt: number | null;
  cells: ScanCells;
  /** 這一點花的時間（毫秒） */
  ms: number;
}

export interface ScanResult {
  rows: ScanRow[];
  /** 全部點花的時間（毫秒，含排隊） */
  totalMs: number;
  /** 最慢的單點（毫秒） */
  maxPointMs: number;
}

/** 掃描項目 ↔ 「要算哪些」的勾選項目 */
const PROP_SELECTION: Record<ScanPropKey, string> = { tg: 'thermal.tg', density: 'density.density', epsilon: 'electrical.epsilon', moisture: 'mechanical.moisture' };
export const propSelected = (deselected: readonly string[], prop: ScanPropKey): boolean => isSelected(deselected, PROP_SELECTION[prop]);

const noReply: EngineReply = { ok: false, error: '沒有送出這項計算（「要算哪些」沒有勾選）' };

async function onePoint(point: Component, rh: number, area: 'solid' | 'liquid', deselected: readonly string[]): Promise<{ cells: ScanCells; ms: number }> {
  const bridge = getBridge();
  if (!bridge) throw new Error('需要桌面版的計算程式');
  const t0 = performance.now();
  // Mn 修正：與配方頁換算相同（Workbench 的 mnById）
  const analysis = await analyzeRepeatUnitInWorker(point.canonicalSmiles, point.polymer);
  const { mn } = polymerMn(point.polymer, analysis);
  // 任務 P8-42 A：這個組成若符合酚醛條件，PDI 同樣由 Mw 補成估計值（與配方頁相同的函式）
  const spec = withEstimatedPdi(point.polymer, analysis);
  const { tgMixing, others } = pointRequests(spec === point.polymer ? point : { ...point, polymer: spec }, mn, rh, area);
  const wanted = (path: string) => (path === '/dielectric' ? propSelected(deselected, 'epsilon') : path === '/moisture' ? propSelected(deselected, 'moisture') : propSelected(deselected, 'density'));
  const byPath: Record<string, EngineReply> = {};
  await Promise.all([
    ...others.map(async (r) => {
      byPath[r.path] = wanted(r.path) ? await bridge.call(r.path, r.body) : noReply;
    }),
    (async () => {
      if (tgMixing && propSelected(deselected, 'tg')) byPath['/tg/mixing'] = await bridge.call(tgMixing.path, tgMixing.body);
    })(),
  ]);
  const tgReply = byPath['/tg/mixing'];
  delete byPath['/tg/mixing'];
  return { cells: pointCells(point, { ...(tgReply ? { tgMixing: tgReply } : {}), byPath }, rh), ms: performance.now() - t0 };
}

/** 掃描一個兩單元共聚物成分：11 個格點＋目前組成 */
export async function runCopolymerScan(c: Component, area: 'solid' | 'liquid', rh: number, deselected: readonly string[]): Promise<ScanResult> {
  const t0 = performance.now();
  // 目前組成的單元質量與莫耳分率（wt% 與目前組成列的位置用）
  const now = await analyzeRepeatUnitInWorker(c.canonicalSmiles, c.polymer);
  const comp = now?.ok ? now.units : undefined;
  const m1 = comp && comp.length === 2 ? comp[0].mUnit : null;
  const m2 = comp && comp.length === 2 ? comp[1].mUnit : null;
  const xNow = comp && comp.length === 2 ? comp[0].molFraction : null;
  if (xNow === null) throw new Error('目前的共聚物組成無法分析（單元結構或比例有問題），請先在配方頁修正');

  const jobs = [
    ...SCAN_X_PERCENT.map((pct) => ({ key: `${c.id}~scan-${pct}`, kind: 'grid' as const, x: pct / 100, point: { ...pointComponent(c, pct / 100), id: `${c.id}~scan-${pct}` } })),
    { key: `${c.id}`, kind: 'current' as const, x: xNow, point: c },
  ];
  // 引擎一次只處理一個請求（MAX_CONCURRENT_ENGINE_CALLS = 1）；逐點算才量得到每一點自己的時間（同時送出的話，後面的點會把排隊時間也算進去）
  const done: ScanRow[] = [];
  const pointMs: number[] = [];
  for (const j of jobs) {
    const r = await onePoint(j.point, rh, area, deselected);
    const f = unitFractions(j.x, m1, m2);
    done.push({ key: j.key, kind: j.kind, xMol: j.x, wt: f.wt, cells: r.cells, ms: r.ms } satisfies ScanRow);
    pointMs.push(r.ms);
  }
  // 依單元 1 的莫耳分率排序；目前組成排在同組成的格點之後
  const rows = [...done].sort((a, b) => a.xMol - b.xMol || (a.kind === 'current' ? 1 : 0) - (b.kind === 'current' ? 1 : 0));
  return { rows, totalMs: performance.now() - t0, maxPointMs: Math.max(...pointMs) };
}
