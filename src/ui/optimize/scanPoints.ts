// 共聚物組成掃描（任務 P8-28 第 18～23 點）：純資料與純函式，Node 即可測試；不計算任何化學量。
// 每個掃描點都是「一個組成不同的共聚物成分」，走與結果頁成分明細相同的引擎請求與使用順序
// （成分 Tg 的算法與參考材料、Mn 修正、k 表、文獻值優先、新方法與 ±），不另寫計算。
import type { Component } from '../../core/formulation/types';
import { resolvePolymer } from '../../core/polymer/convert';
import { withEstimatedPdi } from '../../core/polymer/novolacMn';
import type { PolymerSpec, RepeatUnitAnalysis } from '../../core/polymer/types';
import type { EngineReply } from '../engine/engineClient';
import { componentDensityRequest, isPolymerSmiles, tgMixingComponent, thermalRequests, unitRequests, type EngineRequest } from '../engine/propertyRequests';
import { formulationRows, unitRows, type PropertyRow } from '../engine/propertyRows';
import { catalogItems, type CatalogComponent } from '../results/propertyCatalog';
import type { ResultItem } from '../results/ResultList';

/** 掃描點：單元 1 的莫耳分率 0、10、20…100 %，共 11 點 */
export const SCAN_X_PERCENT: readonly number[] = Array.from({ length: 11 }, (_, i) => i * 10);

/** 單點要算超過這個時間（毫秒）就該改歸強力計算（原則同 PLAN）；實測遠低於這個值 */
export const SCAN_POINT_LIMIT_MS = 5 * 60 * 1000;

export const SCAN_THREE_UNITS_NOTE = '三個以上單元的共聚物不提供組成掃描';

/** 掃描欄位：成分明細的四個物性（物性鍵 → 欄名） */
export const SCAN_PROPS = [
  { cat: 'thermal', prop: 'tg', label: 'Tg' },
  { cat: 'density', prop: 'density', label: '密度' },
  { cat: 'electrical', prop: 'epsilon', label: '介電常數' },
  { cat: 'mechanical', prop: 'moisture', label: '吸濕量' },
] as const;
export type ScanPropKey = (typeof SCAN_PROPS)[number]['prop'];

/** 配方裡可以掃描的共聚物：恰好兩個單元；回傳掃描對象與「三個以上單元」的成分（只顯示說明） */
export function scanTargets(components: readonly Component[]): { scannable: Component[]; tooMany: Component[] } {
  const poly = components.filter((c) => isPolymerSmiles(c.canonicalSmiles) && (c.polymer?.units?.length ?? 0) > 1);
  return { scannable: poly.filter((c) => c.polymer!.units!.length === 2), tooMany: poly.filter((c) => c.polymer!.units!.length > 2) };
}

/** 聚合物成分的 Mn（Mn 修正的輸入）與重複單元質量：與配方頁換算（Workbench）同一個函式 */
export function polymerMn(polymer: PolymerSpec | undefined, unit: RepeatUnitAnalysis | null | undefined): { mn: number | undefined; unitWeight: number | undefined } {
  // 任務 P8-42 A：酚醛沒填 PDI 時，PDI 先由 Mw 補成估計值（withEstimatedPdi），Mn、mol%、交聯、Tg 用同一個值
  const spec = withEstimatedPdi(polymer, unit);
  const resolved = spec && unit?.ok ? resolvePolymer(spec, unit.mUnit, { mEnds: unit.mEnds ?? 0, filled: unit.endsFilled ?? [false, false] }) : null;
  return { mn: resolved?.ok ? resolved.mn : undefined, unitWeight: resolved?.ok && unit?.ok ? unit.mUnit : undefined };
}

/**
 * 一個掃描點的成分：單元 1 的莫耳分率 x（0–1）。0 與 1 是均聚物（單元 2 或單元 1 單獨，其餘設定不變），
 * 其餘是同一成分換了組成（莫耳基準）。名稱、類別、Tg 算法、參考材料、k、使用者密度、Mw／Mn／DP 與 PDI、端基都沿用。
 */
export function pointComponent(c: Component, x: number): Component {
  const units = c.polymer?.units ?? [];
  if (units.length !== 2) throw new Error('組成掃描只用於兩單元共聚物');
  const { units: _units, fractionBasis: _basis, ...rest } = c.polymer as PolymerSpec;
  if (x <= 0) return { ...c, canonicalSmiles: units[1].smiles, polymer: { ...rest } };
  if (x >= 1) return { ...c, canonicalSmiles: units[0].smiles, polymer: { ...rest } };
  return {
    ...c,
    polymer: {
      ...rest,
      units: [
        { smiles: units[0].smiles, fraction: Number((x * 100).toFixed(6)) },
        { smiles: units[1].smiles, fraction: Number(((1 - x) * 100).toFixed(6)) },
      ],
      fractionBasis: 'mol',
    },
  };
}

/** 單元 1 的莫耳分率與質量分率（0–1）：由各單元的重複單元質量換算；wt 在兩個單元質量都有時才有值 */
export function unitFractions(x1Mol: number, m1: number | null, m2: number | null): { mol: number; wt: number | null } {
  if (m1 === null || m2 === null || !(m1 > 0) || !(m2 > 0)) return { mol: x1Mol, wt: null };
  const a = x1Mol * m1;
  const b = (1 - x1Mol) * m2;
  return { mol: x1Mol, wt: a + b > 0 ? a / (a + b) : null };
}

/** 一個點的引擎請求（成分 Tg、成分密度、介電常數、吸濕量）；請求內容與結果頁成分明細的相同 */
export function pointRequests(point: Component, mn: number | undefined, rh: number, area: 'solid' | 'liquid'): { tgMixing: EngineRequest | null; others: EngineRequest[] } {
  const tgMixing: EngineRequest | null =
    area === 'solid' ? { path: '/tg/mixing', body: { components: [tgMixingComponent(point)], wtPct: { [point.id]: 100 }, mn: { [point.id]: mn ?? null } } } : null;
  const others = [
    ...unitRequests(point).filter((r) => r.path === '/dielectric'),
    ...thermalRequests(point, rh).filter((r) => r.path === '/moisture' && area === 'solid'),
    componentDensityRequest(point),
  ];
  return { tgMixing, others };
}

export type ScanCells = Partial<Record<ScanPropKey, ResultItem>>;

/** 引擎回覆 → 結果頁同一個 ResultItem（用結果頁的 catalogItems，所以數字、狀態、± 與說明都相同） */
export function pointCells(point: Component, replies: { tgMixing?: EngineReply; byPath: Partial<Record<string, EngineReply>> }, rh: number): ScanCells {
  const rows: PropertyRow[] = unitRows(replies.byPath, true);
  const formulation = replies.tgMixing ? formulationRows({ tgMixing: replies.tgMixing, mixReason: null }) : null;
  const items = catalogItems({
    components: [catalogComponent(point)],
    byComponent: { [point.id]: rows },
    formulation,
    rh,
    shown: (cat, prop) => SCAN_PROPS.some((p) => p.cat === cat && p.prop === prop),
  });
  const out: ScanCells = {};
  for (const p of SCAN_PROPS) {
    const hit = (items[p.cat] ?? []).find((it) => it.colId === point.id && it.row !== undefined && !it.key.startsWith('mix-'));
    if (hit) out[p.prop] = hit;
  }
  return out;
}

/** 結果頁的 catalogItems 用的成分描述（EnginePropertiesBlock 與組成掃描共用） */
export function catalogComponent(c: Component, oligomer = false): CatalogComponent {
  return {
    id: c.id,
    name: c.name,
    polymer: isPolymerSmiles(c.canonicalSmiles),
    oligomer,
    copolymerUnits: (c.polymer?.units?.length ?? 0) > 1 ? c.polymer!.units!.map((u) => ({ smiles: u.smiles, fraction: u.fraction })) : null,
    fractionBasis: c.polymer?.fractionBasis ?? 'mol',
  };
}
