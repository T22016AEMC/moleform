// 成分與配方的物性（任務 I01；任務 P8-5 改為按「分析」才計算；任務 P8-6 取消「物性」區塊，項目依名稱詞表分到八類）。
// 按「分析」時一次算完配方（混合）與每個成分，回傳各類的列；畫面由結果頁的各類顯示。TypeScript 版物性計算不在此呼叫。
import { useEffect, useMemo, useState } from 'react';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { getBridge, type EngineReply, type EngineStatus } from './engineClient';
import { networkResinIds } from './crosslinkEngine';
import { componentDensityRequest, formulationRequests, isPolymerSmiles, thermalRequests, unitRequests, type EngineRequest } from './propertyRequests';
import { formulationRows, unitRows, type PropertyRow } from './propertyRows';
import { catalogItems } from '../results/propertyCatalog';
import type { ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import type { CategoryId } from '../results/vocabulary';
import { PROP_ITEM } from '../results/selection';

async function run(requests: EngineRequest[]): Promise<Record<string, EngineReply>> {
  const bridge = getBridge();
  if (!bridge) return {};
  const entries = await Promise.all(requests.map(async (r) => [r.path, await bridge.call(r.path, r.body)] as const));
  return Object.fromEntries(entries);
}

/** 物性列 → 條列（P8-5 的格式；保留給既有呼叫端） */
export function propertyItems(rows: PropertyRow[]): ResultItem[] {
  return rows.map((r) => {
    const missing = r.quantity.value === null;
    return {
      key: r.key,
      label: r.label,
      value: r.quantity.value === null ? null : String(Number(r.quantity.value.toPrecision(6))),
      unit: r.quantity.unit,
      status: r.quantity.status,
      ...(missing && r.reason ? { reason: r.reason } : {}),
      details: [r.quantity.source && r.quantity.source !== '—' ? `來源：${r.quantity.source}` : null, !missing ? r.reason : null],
    };
  });
}

export type EnginePropertiesState =
  | { kind: 'no-engine' }
  | { kind: 'starting' }
  | { kind: 'unavailable'; message: string }
  | { kind: 'working' }
  | { kind: 'done'; items: Partial<Record<CategoryId, ResultItem[]>> };

interface Args {
  formulation: Formulation;
  outcome: FormulationOutcome | null;
  mnById: Readonly<Record<string, number | undefined>>;
  rh: number;
  /** 任務 P8-9：「要算哪些」沒勾的項目（只影響顯示；計算照舊，因為相依的中間結果也來自這批請求） */
  deselected?: readonly string[];
}

/** 分析快照的物性：配方（混合）與每個成分各送一次請求，結果依八類整理 */
export function useEngineProperties({ formulation, outcome, mnById, rh, deselected = [] }: Args): EnginePropertiesState {
  const bridge = getBridge();
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [data, setData] = useState<{ byComponent: Record<string, PropertyRow[]>; formulation: PropertyRow[] } | null>(null);
  const components = useMemo(() => [...formulation.solid.components, ...formulation.liquid.components], [formulation]);

  useEffect(() => {
    if (!bridge) return;
    let cancelled = false;
    void bridge.status().then((s) => !cancelled && setStatus(s));
    return () => {
      cancelled = true;
    };
  }, [bridge]);

  const ready = status?.state === 'ready';
  useReportProgress('engine-properties', !!bridge && (status === null || status.state === 'starting' || (status.state === 'ready' && data === null)));
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setData(null);
    void (async () => {
      const byComponent: Record<string, PropertyRow[]> = {};
      let mix: PropertyRow[] = [];
      const req = formulationRequests(formulation, outcome, mnById);
      // 任務 P8-11：每分子官能度 ≥ 3 的交聯樹脂（熱固性預聚物）不顯示 Tm
      const resins = await networkResinIds(
        components
          .filter((c) => c.canonicalSmiles.trim() !== '')
          .map((c) => ({ id: c.id, name: c.name.trim() || c.canonicalSmiles, canonicalSmiles: c.canonicalSmiles, category: c.category, ...(c.polymer ? { polymer: c.polymer } : {}) })),
      );
      const { tgMixing, density, dielectric, mixReason } = req;
      await Promise.all([
        run([tgMixing, density, dielectric].filter((r): r is EngineRequest => r !== null)).then((replies) => {
          mix = formulationRows({
            tgMixing: replies['/tg/mixing'] ?? { ok: false, error: mixReason ?? '沒有成分' },
            ...(replies['/mixture-density'] ? { density: replies['/mixture-density'] } : {}),
            ...(replies['/mixture-dielectric'] ? { dielectric: replies['/mixture-dielectric'] } : {}),
            mixReason,
          });
        }),
        ...components.map((c) =>
          run([...unitRequests(c), ...thermalRequests(c, rh, resins.has(c.id)), componentDensityRequest(c)]).then((replies) => {
            byComponent[c.id] = unitRows(replies, isPolymerSmiles(c.canonicalSmiles));
          }),
        ),
      ]);
      if (!cancelled) setData({ byComponent, formulation: mix });
    })();
    return () => {
      cancelled = true;
    };
    // 分析快照（formulation 等）只在按「分析」時改變
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, formulation, outcome, mnById, rh]);

  const items = useMemo(() => {
    if (!data) return null;
    return catalogItems({
      components: components.map((c) => ({
        id: c.id,
        name: c.name,
        polymer: isPolymerSmiles(c.canonicalSmiles),
        copolymerUnits: (c.polymer?.units?.length ?? 0) > 1 ? c.polymer!.units!.map((u) => ({ smiles: u.smiles, fraction: u.fraction })) : null,
        fractionBasis: c.polymer?.fractionBasis ?? 'mol',
      })),
      byComponent: data.byComponent,
      formulation: data.formulation,
      rh,
      shown: (cat, prop) => {
        const id = PROP_ITEM[`${cat}/${prop}`];
        return id === undefined || !deselected.includes(id);
      },
    });
  }, [data, components, rh, deselected]);

  if (!bridge) return { kind: 'no-engine' };
  if (status === null || status.state === 'starting') return { kind: 'starting' };
  if (status.state !== 'ready') return { kind: 'unavailable', message: status.error ?? '未啟動' };
  if (items === null) return { kind: 'working' };
  return { kind: 'done', items };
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
