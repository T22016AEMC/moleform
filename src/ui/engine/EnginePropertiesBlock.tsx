// 最小「物性」面板（任務 I01；任務 P8-5 改為按「分析」才計算、條列顯示）：呼叫桌面版的 Python 引擎，顯示單一聚合物單元／小分子，或配方（混合）的物性。
// 沿用工作台右欄的 ResultBlock 與既有表格樣式；TypeScript 版物性計算不在此呼叫。純網頁沒有引擎：顯示「需要桌面版與引擎」。
import { useEffect, useMemo, useState } from 'react';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { UnifiedNote } from '../components/UnifiedNote';
import { ResultBlock } from '../workbench/ResultBlock';
import { getBridge, type EngineReply, type EngineStatus } from './engineClient';
import { componentDensityRequest, formulationRequests, isCopolymer, isPolymerSmiles, thermalRequests, unitRequests, type EngineRequest } from './propertyRequests';
import { DENSITY_ORDER_NOTE, formulationRows, unitRows, type PropertyRow } from './propertyRows';
import { ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';

const FORMULATION = '__formulation__';

function fmtValue(v: number): string {
  return String(Number(v.toPrecision(6)));
}

async function run(requests: EngineRequest[]): Promise<Record<string, EngineReply>> {
  const bridge = getBridge();
  if (!bridge) return {};
  const entries = await Promise.all(requests.map(async (r) => [r.path, await bridge.call(r.path, r.body)] as const));
  return Object.fromEntries(entries);
}

/** 物性列 → 條列（任務 P8-5）：一個物性一列；來源與說明放可展開處 */
export function propertyItems(rows: PropertyRow[]): ResultItem[] {
  return rows.map((r) => {
    const missing = r.quantity.value === null;
    return {
      key: r.key,
      label: r.label,
      value: r.quantity.value === null ? null : fmtValue(r.quantity.value),
      unit: r.quantity.unit,
      status: r.quantity.status,
      ...(missing && r.reason ? { reason: r.reason } : {}),
      details: [r.quantity.source && r.quantity.source !== '—' ? `來源：${r.quantity.source}` : null, !missing ? r.reason : null],
    };
  });
}

interface Props {
  /** 分析當下的配方（與換算結果同一份） */
  formulation: Formulation;
  outcome: FormulationOutcome | null;
  /** 成分 id → 每分子質量（小分子）或 Mn（聚合物）；由 formulation/compute 的呼叫端換算 */
  mnById: Readonly<Record<string, number | undefined>>;
  /** 吸濕性的相對濕度（配方頁的分析設定） */
  rh: number;
}

/** 按「分析」時一次算完配方（混合）與每個成分；「對象」選單只切換顯示，不重新計算（任務 P8-5） */
export function EnginePropertiesBlock({ formulation, outcome, mnById, rh }: Props) {
  const bridge = getBridge();
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [target, setTarget] = useState<string>(FORMULATION);
  const [rowsById, setRowsById] = useState<Record<string, PropertyRow[]> | null>(null);

  const components = useMemo(() => [...formulation.solid.components, ...formulation.liquid.components], [formulation]);
  const selected = components.find((c) => c.id === target) ?? null;

  useEffect(() => {
    if (!bridge) return;
    let cancelled = false;
    void bridge.status().then((s) => !cancelled && setStatus(s));
    return () => {
      cancelled = true;
    };
  }, [bridge]);

  const ready = status?.state === 'ready';
  useReportProgress('engine-properties', !!bridge && (status === null || status.state === 'starting' || (status.state === 'ready' && rowsById === null)));
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    setRowsById(null);
    void (async () => {
      const out: Record<string, PropertyRow[]> = {};
      const req = formulationRequests(formulation, outcome, mnById);
      const { tgMixing, density, dielectric, mixReason } = req;
      const jobs: Promise<void>[] = [
        run([tgMixing, density, dielectric].filter((r): r is EngineRequest => r !== null)).then((replies) => {
          out[FORMULATION] = formulationRows({
            tgMixing: replies['/tg/mixing'] ?? { ok: false, error: mixReason ?? '沒有成分' },
            ...(replies['/mixture-density'] ? { density: replies['/mixture-density'] } : {}),
            ...(replies['/mixture-dielectric'] ? { dielectric: replies['/mixture-dielectric'] } : {}),
            mixReason,
          });
        }),
        ...components.map((c) =>
          run([...unitRequests(c), ...thermalRequests(c, rh), componentDensityRequest(c)]).then((replies) => {
            out[c.id] = unitRows(replies, isPolymerSmiles(c.canonicalSmiles));
          }),
        ),
      ];
      await Promise.all(jobs);
      if (!cancelled) setRowsById(out);
    })();
    return () => {
      cancelled = true;
    };
    // 分析快照（formulation 等）只在按「分析」時改變
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, formulation, outcome, mnById, rh]);

  const rows = rowsById ? rowsById[selected ? selected.id : FORMULATION] ?? [] : null;
  let body;
  if (!bridge) body = <p role="status">需要桌面版與引擎</p>;
  else if (status === null || status.state === 'starting') body = <p role="status">引擎啟動中…</p>;
  else if (status.state !== 'ready') {
    body = <p className="form-error" role="alert">引擎無法使用：{status.error ?? '未啟動'}。其餘功能不受影響。</p>;
  } else {
    body = (
      <>
        <div className="form-row-inline">
          <label htmlFor="engine-target">顯示對象</label>
          <select id="engine-target" value={selected ? selected.id : FORMULATION} onChange={(e) => setTarget(e.target.value)}>
            <option value={FORMULATION}>配方（混合）</option>
            {components.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name || '（未命名）'}
              </option>
            ))}
          </select>
        </div>
        {selected && isPolymerSmiles(selected.canonicalSmiles) && <small>吸濕性的相對濕度：{rh}（在配方頁的分析設定修改）</small>}
        {selected && isCopolymer(selected) && <small>共聚物：自由體積與「密度（採用值）」按莫耳分率加權各單元；其餘單一對象物性以第一種單元計算。</small>}
        {!selected && <small>配方混合只混 Solid 區成分（Catalyst/Initiator 與揮發／分解成分不混入）。{DENSITY_ORDER_NOTE}。</small>}
        {rows === null ? <p role="status">引擎計算中…</p> : <ResultList items={propertyItems(rows)} label="物性" />}
      </>
    );
  }

  return (
    <ResultBlock id="engine-properties" title="物性（Python 引擎）">
      {body}
      <UnifiedNote />
    </ResultBlock>
  );
}
