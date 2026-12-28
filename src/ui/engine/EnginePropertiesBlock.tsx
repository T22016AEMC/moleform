// 成分與配方的物性（任務 I01；任務 P8-5 改為按「分析」才計算；任務 P8-6 取消「物性」區塊，項目依名稱詞表分到八類）。
// 按「分析」時一次算完配方（混合）與每個成分，回傳各類的列；畫面由結果頁的各類顯示。TypeScript 版物性計算不在此呼叫。
import { useEffect, useMemo, useState } from 'react';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { getBridge, type EngineReply } from './engineClient';
import { useBridgeStatus } from './useBridgeStatus';
import { networkResinIds } from './crosslinkEngine';
import { DEFAULT_TD_LEVEL, type CureForMoisture, adoptedTgFromReply, componentDensityRequest, formulationRequests, isMixed, isPolymerSmiles, thermalRequests, unitRequests, type AdoptedTg, type EngineRequest } from './propertyRequests';
import { formulationRows, isOligomerReply, unitRows, type PropertyRow } from './propertyRows';
import { catalogItems } from '../results/propertyCatalog';
import type { ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import type { CategoryId } from '../results/vocabulary';
import { PROP_ITEM } from '../results/selection';
import { catalogComponent } from '../optimize/scanPoints';

async function run(requests: EngineRequest[]): Promise<Record<string, EngineReply>> {
  const bridge = getBridge();
  if (!bridge) return {};
  const entries = await Promise.all(requests.map(async (r) => [r.path, await bridge.call(r.path, r.body)] as const));
  return Object.fromEntries(entries);
}

export type EnginePropertiesState =
  | { kind: 'no-engine' }
  | { kind: 'starting' }
  | { kind: 'unavailable'; message: string }
  | { kind: 'working' }
  | { kind: 'done'; items: Partial<Record<CategoryId, ResultItem[]>>; densities: Record<string, number | null> };

interface Args {
  formulation: Formulation;
  outcome: FormulationOutcome | null;
  mnById: Readonly<Record<string, number | undefined>>;
  rh: number;
  /** 任務 P8-40：分解溫度的定義（99、98、95、90、50；沒給＝95） */
  tdLevel?: number;
  /** 任務 P8-51：硬化溫度與時間（配方吸濕量用固化後的結構）；沒給＝沒設定 */
  cure?: CureForMoisture;
  /** 任務 P8-9：「要算哪些」沒勾的項目（只影響顯示；計算照舊，因為相依的中間結果也來自這批請求） */
  deselected?: readonly string[];
}

/** 分析快照的物性：配方（混合）與每個成分各送一次請求，結果依八類整理 */
export function useEngineProperties({ formulation, outcome, mnById, rh, tdLevel = DEFAULT_TD_LEVEL, cure, deselected = [] }: Args): EnginePropertiesState {
  const { bridge, status } = useBridgeStatus();
  const [data, setData] = useState<{ byComponent: Record<string, PropertyRow[]>; formulation: PropertyRow[]; oligomers: Set<string>; showMixedEpsilon: boolean } | null>(null);
  const components = useMemo(() => [...formulation.solid.components, ...formulation.liquid.components], [formulation]);

  const ready = status?.state === 'ready';
  useReportProgress('engine-properties', !!bridge && (status === null || status.state === 'starting' || status.state === 'preparing' || (status.state === 'ready' && data === null)));
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setData(null);
    void (async () => {
      const byComponent: Record<string, PropertyRow[]> = {};
      const oligomers = new Set<string>();
      let mix: PropertyRow[] = [];
      const req = formulationRequests(formulation, outcome, mnById, rh, cure);
      // 任務 P8-11：每分子官能度 ≥ 3 的交聯樹脂（熱固性預聚物）不顯示 Tm
      const resins = await networkResinIds(
        components
          .filter((c) => c.canonicalSmiles.trim() !== '')
          .map((c) => ({ id: c.id, name: c.name.trim() || c.canonicalSmiles, canonicalSmiles: c.canonicalSmiles, category: c.category, ...(c.polymer ? { polymer: c.polymer } : {}) })),
      );
      const { tgMixing, density, dielectric, moisture, mixReason } = req;
      // 任務 P8-21：熱膨脹（Tg 以下）要用成分明細採用的 Tg，所以先算配方（含成分 Tg），再算各成分
      let adopted: Record<string, AdoptedTg> = {};
      await run([tgMixing, density, dielectric, moisture].filter((r): r is EngineRequest => r !== null)).then((replies) => {
        adopted = adoptedTgFromReply(replies['/tg/mixing']);
        mix = formulationRows({
          tgMixing: replies['/tg/mixing'] ?? { ok: false, error: mixReason ?? '沒有成分' },
          ...(replies['/mixture-density'] ? { density: replies['/mixture-density'] } : {}),
          ...(replies['/mixture-dielectric'] ? { dielectric: replies['/mixture-dielectric'] } : {}),
          ...(replies['/mixture-moisture'] ? { moisture: replies['/mixture-moisture'] } : {}),
          mixReason,
        });
      });
      // 任務 P8-27：吸濕量只算 Solid 區成分（Liquid 區不送 /moisture，該列顯示不適用）
      const liquidIds = new Set(formulation.liquid.components.map((c) => c.id));
      await Promise.all(
        components.map((c) =>
          run([
            ...unitRequests(c, isPolymerSmiles(c.canonicalSmiles) ? adopted[c.id] ?? null : null),
            ...thermalRequests(c, rh, resins.has(c.id), tdLevel).filter((r) => !(liquidIds.has(c.id) && r.path === '/moisture')),
            componentDensityRequest(c),
          ]).then((replies) => {
            byComponent[c.id] = unitRows(replies, isPolymerSmiles(c.canonicalSmiles));
            if (isOligomerReply(replies)) oligomers.add(c.id);
          }),
        ),
      );
      // 任務 P8-51：混合介電常數只在 Solid（混合的成分）全是聚合物、每個 ε 都來自書或文獻值、而且沒有反應配對時顯示
      const mixedComps = formulation.solid.components.filter(isMixed);
      const pairCount = mix.find((r) => r.key === 'mix-moisture')?.pairCount;
      const showMixedEpsilon =
        mixedComps.length > 0 &&
        pairCount === 0 &&
        mixedComps.every((c) => isPolymerSmiles(c.canonicalSmiles) && byComponent[c.id]?.find((r) => r.key === 'epsilon')?.epsFromBookOrLiterature === true);
      if (!cancelled) setData({ byComponent, formulation: mix, oligomers, showMixedEpsilon });
    })();
    return () => {
      cancelled = true;
    };
    // 分析快照（formulation 等）只在按「分析」時改變
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, formulation, outcome, mnById, rh, tdLevel, cure?.tempC, cure?.timeMin]);

  const items = useMemo(() => {
    if (!data) return null;
    return catalogItems({
      components: components.map((c) => catalogComponent(c, data.oligomers.has(c.id))),
      byComponent: data.byComponent,
      formulation: data.formulation,
      rh,
      tdLevel,
      showMixedEpsilon: data.showMixedEpsilon,
      shown: (cat, prop) => {
        const id = PROP_ITEM[`${cat}/${prop}`];
        return id === undefined || !deselected.includes(id);
      },
    });
  }, [data, components, rh, tdLevel, deselected]);

  // 任務 P8-16：各成分採用的密度（與混合密度同一順序；算溶液濃度 c 用）
  const densities = useMemo(() => {
    if (!data) return null;
    return Object.fromEntries(components.map((c) => {
      const row = data.byComponent[c.id]?.find((r) => r.key === 'density-used');
      return [c.id, row && row.quantity.value !== null ? row.quantity.value : null];
    }));
  }, [data, components]);

  if (!bridge) return { kind: 'no-engine' };
  if (status === null || status.state === 'starting') return { kind: 'starting' };
  if (status.state !== 'ready') return { kind: 'unavailable', message: status.error ?? '未啟動' };
  if (items === null || densities === null) return { kind: 'working' };
  return { kind: 'done', items, densities };
}

/** 引擎還不能給結果時，各類顯示的一行說明；可以顯示時為 null */
export function enginePropertiesNotice(state: EnginePropertiesState): string | null {
  switch (state.kind) {
    case 'no-engine':
      return '需要桌面版的計算程式';
    case 'starting':
      return '計算程式啟動中…';
    case 'unavailable':
      return `計算程式無法使用：${state.message}。其餘功能不受影響。`;
    case 'working':
      return '計算中…';
    default:
      return null;
  }
}
