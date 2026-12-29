// 優化頁「共聚物組成掃描」（任務 P8-28 第 18～23 點）：看 Tg、密度、介電常數、吸濕量隨共聚物組成（單元 1 的莫耳分率）的變化。
// 用上次分析的配方計算；每個掃描點都走與結果頁成分明細相同的引擎請求（見 copolymerScan.ts）。
import { useEffect, useMemo, useState } from 'react';
import type { Component } from '../../core/formulation/types';
import { getBridge } from '../engine/engineClient';
import { useBridgeStatus } from '../engine/useBridgeStatus';
import type { AnalysisSnapshot, AnalysisStatus } from '../results/analysis';
import { cellText } from '../results/explain';
import { Cell, ExplainPanel, StatusLegend } from '../results/ResultsLayout';
import type { ResultItem } from '../results/ResultList';
import { plainText } from '../results/vocabulary';
import { SCAN_PROPS, SCAN_THREE_UNITS_NOTE, scanTargets } from './scanPoints';
import { propSelected, runCopolymerScan, type ScanResult, type ScanRow } from './runScan';

const pctText = (v: number) => `${Number((v * 100).toFixed(1))}`;

/** 一列的組成說明：「單元 1 30 mol%（42.3 wt%）」 */
export function rowLabel(r: Pick<ScanRow, 'xMol' | 'wt' | 'kind'>): string {
  return `${pctText(r.xMol)} mol%${r.wt === null ? '' : `（${pctText(r.wt)} wt%）`}`;
}

/** Tg 折線圖的點：單元 1 的莫耳分率（%）與 Tg（°C，取自結果列的數值 K）；缺值為 null */
export function tgPoints(rows: readonly ScanRow[]): { x: number; y: number | null; current: boolean; label: string }[] {
  return rows.map((r) => {
    const it = r.cells.tg;
    const k = it && it.value !== null ? Number(it.value) : NaN;
    return { x: r.xMol * 100, y: Number.isFinite(k) ? k - 273.15 : null, current: r.kind === 'current', label: it ? cellText(it).text : '缺值' };
  });
}

const W = 520;
const H = 220;
const PAD = { l: 52, r: 16, t: 14, b: 36 };

function TgChart({ rows }: { rows: readonly ScanRow[] }) {
  const pts = tgPoints(rows);
  const ys = pts.map((p) => p.y).filter((y): y is number => y !== null);
  if (ys.length === 0) return <p role="status">Tg 全部缺值，沒有圖可畫。</p>;
  let lo = Math.min(...ys);
  let hi = Math.max(...ys);
  if (hi - lo < 1) {
    lo -= 5;
    hi += 5;
  }
  const pad = (hi - lo) * 0.08;
  lo -= pad;
  hi += pad;
  const sx = (x: number) => PAD.l + (x / 100) * (W - PAD.l - PAD.r);
  const sy = (y: number) => PAD.t + (1 - (y - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
  // 折線只連格點（目前組成只用標記點）；缺值的點斷線
  const grid = pts.filter((p) => !p.current);
  const segments: string[] = [];
  let cur: string[] = [];
  for (const p of grid) {
    if (p.y === null) {
      if (cur.length) segments.push(cur.join(' '));
      cur = [];
    } else cur.push(`${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`);
  }
  if (cur.length) segments.push(cur.join(' '));
  const ticks = [lo + pad, (lo + hi) / 2, hi - pad];
  return (
    <figure className="scan-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Tg 對單元 1 莫耳分率的折線圖" preserveAspectRatio="xMidYMid meet">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.l} x2={W - PAD.r} y1={sy(t)} y2={sy(t)} className="scan-grid" />
            <text x={PAD.l - 6} y={sy(t) + 4} textAnchor="end" className="scan-axis">{Math.round(t)}</text>
          </g>
        ))}
        {[0, 20, 40, 60, 80, 100].map((x) => (
          <text key={x} x={sx(x)} y={H - PAD.b + 16} textAnchor="middle" className="scan-axis">{x}</text>
        ))}
        <line x1={PAD.l} x2={W - PAD.r} y1={H - PAD.b} y2={H - PAD.b} className="scan-baseline" />
        <text x={(PAD.l + W - PAD.r) / 2} y={H - 4} textAnchor="middle" className="scan-axis">單元 1 的莫耳分率（mol%）</text>
        <text x={12} y={(PAD.t + H - PAD.b) / 2} textAnchor="middle" className="scan-axis" transform={`rotate(-90 12 ${(PAD.t + H - PAD.b) / 2})`}>Tg（°C）</text>
        {segments.map((s) => (
          <polyline key={s} points={s} className="scan-line" />
        ))}
        {grid.map((p) => p.y !== null && (
          <circle key={p.x} cx={sx(p.x)} cy={sy(p.y)} r={4} className="scan-dot">
            <title>{`${p.x} mol%：Tg ${p.label}`}</title>
          </circle>
        ))}
        {pts.filter((p) => p.current && p.y !== null).map((p) => (
          <g key="current">
            <circle cx={sx(p.x)} cy={sy(p.y as number)} r={7} className="scan-current" />
            <title>{`目前組成 ${Number(p.x.toFixed(1))} mol%：Tg ${p.label}`}</title>
          </g>
        ))}
      </svg>
      <figcaption>
        折線＝格點（每 10 mol%）；空心大圈＝目前組成。缺值的點不畫。
      </figcaption>
    </figure>
  );
}

function ScanTable({ rows, deselected }: { rows: readonly ScanRow[]; deselected: readonly string[] }) {
  const [sel, setSel] = useState<ResultItem | null>(null);
  const cols = SCAN_PROPS.filter((p) => propSelected(deselected, p.prop));
  const current = sel ? rows.flatMap((r) => Object.values(r.cells)).find((it) => it && it.key === sel.key) ?? sel : null;
  return (
    <div className="detail-table-wrap">
      <div className="table-scroll">
        <table className="detail-table scan-table">
          <thead>
            <tr>
              <th scope="col">單元 1 的組成</th>
              {cols.map((c) => (
                <th key={c.prop} scope="col">{c.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className={r.kind === 'current' ? 'scan-current-row' : undefined} data-kind={r.kind}>
                <th scope="row">
                  {rowLabel(r)}
                  {r.kind === 'current' && <span className="scan-current-tag">目前組成</span>}
                </th>
                {cols.map((c) => (
                  <td key={c.prop}>
                    <Cell item={r.cells[c.prop]} selected={!!current && r.cells[c.prop]?.key === current.key} onSelect={(it) => setSel((cur) => (cur && cur.key === it.key ? null : it))} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {current && <ExplainPanel item={current} onClose={() => setSel(null)} />}
    </div>
  );
}

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: AnalysisStatus;
  /** 優化頁正在顯示時才算（沒開到這頁不佔用計算程式） */
  active: boolean;
}

export function CopolymerScan({ snapshot, status, active }: Props) {
  const { bridge, status: engine } = useBridgeStatus();
  const targets = useMemo(() => {
    if (!snapshot) return { scannable: [] as { c: Component; area: 'solid' | 'liquid' }[], tooMany: [] as Component[] };
    const solid = snapshot.formulation.solid.components;
    const liquid = snapshot.formulation.liquid.components;
    const t = scanTargets([...solid, ...liquid]);
    return { scannable: t.scannable.map((c) => ({ c, area: (solid as Component[]).includes(c) ? ('solid' as const) : ('liquid' as const) })), tooMany: t.tooMany };
  }, [snapshot]);
  const [pickedId, setPickedId] = useState<string>('');
  const current = targets.scannable.find((t) => t.c.id === pickedId) ?? targets.scannable[0] ?? null;
  const [result, setResult] = useState<{ key: string; value: ScanResult | { error: string } } | null>(null);
  const key = snapshot && current ? `${snapshot.runId}|${current.c.id}` : '';
  const ready = engine?.state === 'ready';

  useEffect(() => {
    if (!active || !snapshot || !current || !ready || !getBridge()) return;
    if (result?.key === key) return;
    let cancelled = false;
    void runCopolymerScan(current.c, current.area, snapshot.settings.rh, snapshot.settings.deselected)
      .then((value) => !cancelled && setResult({ key, value }))
      .catch((e: unknown) => !cancelled && setResult({ key, value: { error: e instanceof Error ? e.message : String(e) } }));
    return () => {
      cancelled = true;
    };
    // result 以 key 判斷是否已算過
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, key, ready]);

  // 沒有兩單元共聚物、也沒有三單元以上的共聚物：整段不顯示
  if (targets.scannable.length === 0 && targets.tooMany.length === 0) return null;
  const done = result?.key === key ? result.value : null;
  return (
    <section className="card" aria-labelledby="copolymer-scan-title">
      <h2 id="copolymer-scan-title">共聚物組成掃描</h2>
      <p className="settings-lead">
        看共聚物的 Tg、密度、介電常數與吸濕量隨組成（單元 1 的莫耳分率，每 10 mol% 一點）的變化；用的是上次按「分析」時的配方，相對濕度用分析設定的「使用環境濕度」。每個點都和結果頁成分明細走同一條計算（含你選的 Tg 算法與參考材料、Mn 修正）。
      </p>
      {status === 'stale' && <p className="form-warning" role="status">配方在上次分析之後改過：下面是改之前的配方，請到配方頁重新分析。</p>}
      {targets.tooMany.length > 0 && (
        <p role="status">{targets.tooMany.map((c) => c.name || '（未命名）').join('、')}：{SCAN_THREE_UNITS_NOTE}。</p>
      )}
      {targets.scannable.length > 1 && (
        <div className="field">
          <label htmlFor="scan-component">掃描的成分</label>
          <select id="scan-component" value={current?.c.id ?? ''} onChange={(e) => setPickedId(e.target.value)}>
            {targets.scannable.map((t) => (
              <option key={t.c.id} value={t.c.id}>{t.c.name || '（未命名）'}</option>
            ))}
          </select>
        </div>
      )}
      {current && (
        <>
          {!bridge ? (
            <p role="status">需要桌面版的計算程式。</p>
          ) : !ready ? (
            <p role="status">計算程式啟動中…</p>
          ) : done === null ? (
            <p role="status">正在掃描「{current.c.name || '（未命名）'}」的組成…</p>
          ) : 'error' in done ? (
            <p className="error" role="alert">無法掃描：{plainText(done.error)}</p>
          ) : (
            <>
              <StatusLegend />
              <ScanTable rows={done.rows} deselected={snapshot?.settings.deselected ?? []} />
              {propSelected(snapshot?.settings.deselected ?? [], 'tg') && <TgChart rows={done.rows} />}
              <small>
                計算時間：全部 {Number((done.totalMs / 1000).toFixed(1))} 秒，單點最慢 {Number((done.maxPointMs / 1000).toFixed(1))} 秒。
                「缺值」的格點開看原因。0 mol% 與 100 mol% 是單元 2 與單元 1 各自的均聚物。
              </small>
            </>
          )}
        </>
      )}
    </section>
  );
}
