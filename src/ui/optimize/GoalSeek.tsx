// 優化頁 C「目標反推」（任務 P8-31 第 12–15 點）：設 1～4 個目標，選一個調整項，按「開始掃描」後在每個點重跑結果頁的同一批計算，
// 列出每個點各目標達標／未達標／缺值，整理出符合全部目標的範圍與最接近的點；按一列可預覽並套用。
// 不另寫任何物性公式：每個點的數值都是結果頁同一批 ResultItem（PointProbe）；「目前」那一列直接用結果頁已發布的列。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { solubilityPolymers } from '../engine/solventRequests';
import { useBridgeStatus } from '../engine/useBridgeStatus';
import type { EditorState } from '../formulation/model';
import type { AnalysisSnapshot, AnalysisStatus } from '../results/analysis';
import { cellText } from '../results/explain';
import type { PublishedResults } from '../results/ResultsLayout';
import { ExplainPanel, StatusLegend } from '../results/ResultsLayout';
import type { ProbeParts, ResultsPublished } from '../results/ResultsPage';
import type { ResultItem } from '../results/ResultList';
import { PointProbe } from '../results/PointProbe';
import type { PendingChange } from './ChangePreview';
import { mergeFormulation } from './changes';
import {
  ADJUST_LABEL,
  closestPoint,
  evaluatePoint,
  GOAL_ORDER,
  GOAL_PROPS,
  goalItem,
  goalNumber,
  goalsReady,
  MAX_GOALS,
  readItem,
  summaryLine,
  type AdjustKind,
  type Goal,
  type GoalOp,
  type GoalProp,
  type GoalSettings,
  type PointEval,
  type Reading,
} from './goals';
import { plainText } from '../results/vocabulary';
import { snapshotFor } from './pointSnapshot';
import { AXIS, copolymerPoints, copolymerTarget, ratioPoints, ratioPrep, ratioScanSettings, solidPoints, type Planned, type RatioPrep, type ScanPointDef } from './scanAdjust';
import { SCAN_POINT_LIMIT_MS } from './scanPoints';
import './optimize.css';

interface ScanSettingsText {
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
}

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: AnalysisStatus;
  published: ResultsPublished | null;
  goals: GoalSettings;
  onGoals: (g: GoalSettings) => void;
  scan: ScanSettingsText;
  state: EditorState;
  onPropose: (change: PendingChange) => void;
}

interface RowResult {
  def: Pick<ScanPointDef, 'key' | 'kind' | 'x'>;
  /** 套用用：這一點的配方（沒有保存完整結果，只留配方） */
  formulation: ScanPointDef['formulation'];
  items: (ResultItem | undefined)[];
  readings: Reading[];
  ev: PointEval;
  ms: number;
}

interface RunResult {
  /** 掃描當時的設定摘要；和目前設定不同 → 結果是舊的 */
  key: string;
  adjust: AdjustKind;
  goals: Goal[];
  rows: RowResult[];
  totalMs: number;
  maxMs: number;
  /** 「目前」那一點和結果頁讀值不同的目標（理論上不會有；有就要回報） */
  mismatches: string[];
}

const unitOf = (g: Goal) => GOAL_PROPS[g.prop].unit;
const goalLabel = (g: Goal) => `${GOAL_PROPS[g.prop].label}${g.op === 'ge' ? ' ≥ ' : ' ≤ '}${g.valueText.trim()}${unitOf(g) ? ` ${unitOf(g)}` : ''}`;

function runKey(snapshot: AnalysisSnapshot, g: GoalSettings, polymerId: string | null, scan: ScanSettingsText): string {
  return JSON.stringify({
    run: snapshot.runId,
    goals: g.goals.map((x) => [x.prop, x.op, x.valueText.trim()]),
    adjust: g.adjust,
    polymer: polymerId,
    ...(g.adjust === 'ratio' ? { scan: [scan.scanMinText.trim(), scan.scanMaxText.trim(), scan.scanPointsText.trim()] } : {}),
  });
}

export function GoalSeek({ snapshot, status, published, goals, onGoals, scan, state, onPropose }: Props) {
  const { bridge, status: engine } = useBridgeStatus();
  const engineReady = engine?.state === 'ready';
  const polymers = useMemo(() => (snapshot ? solubilityPolymers(snapshot.formulation) : []), [snapshot]);
  const polymerId = polymers.find((p) => p.id === goals.polymerId)?.id ?? polymers[0]?.id ?? null;
  const needPolymer = goals.goals.some((g) => GOAL_PROPS[g.prop].perPolymer);
  const resultsReady = !!snapshot && !!published && published.complete && published.runId === snapshot.runId;

  // 各調整項能不能用（不能用要寫原因）
  const [ratioInfo, setRatioInfo] = useState<{ runId: number; plan: Planned<RatioPrep> } | null>(null);
  useEffect(() => {
    if (!snapshot || !resultsReady || !engineReady || snapshot.settings.deselected.includes('reaction.stoich')) return;
    if (ratioInfo?.runId === snapshot.runId) return;
    let cancelled = false;
    void ratioPrep(snapshot).then((plan) => !cancelled && setRatioInfo({ runId: snapshot.runId, plan }));
    return () => {
      cancelled = true;
    };
    // 同一次分析只問一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot, resultsReady, engineReady]);
  const blocked = useMemo<Record<AdjustKind, string | null>>(() => {
    if (!snapshot) return { ratio: '請先在配方頁按「分析」', copolymer: '請先在配方頁按「分析」', solid: '請先在配方頁按「分析」' };
    const ratio = snapshot.settings.deselected.includes('reaction.stoich')
      ? '「要算哪些」沒有勾「配比」'
      : ratioInfo?.runId !== snapshot.runId
        ? '正在確認配方能不能掃描當量比…'
        : ratioInfo.plan.ok
          ? null
          : ratioInfo.plan.reason;
    const copolymer = copolymerTarget(snapshot.formulation, polymerId) ? null : '配方沒有兩個單元的共聚物';
    const solid = solidPoints(snapshot.formulation, snapshot.outcome);
    return { ratio, copolymer, solid: solid.ok ? null : solid.reason };
  }, [snapshot, ratioInfo, polymerId]);

  // ---------- 目標設定 ----------
  const setGoal = (i: number, patch: Partial<Goal>) => onGoals({ ...goals, goals: goals.goals.map((g, j) => (j === i ? { ...g, ...patch } : g)) });
  const taken = new Set(goals.goals.map((g) => g.prop));
  const addGoal = () => {
    const prop = GOAL_ORDER.find((p) => !taken.has(p));
    if (prop) onGoals({ ...goals, goals: [...goals.goals, { prop, op: 'ge', valueText: '' }] });
  };

  // ---------- 掃描 ----------
  const [run, setRun] = useState<RunResult | null>(null);
  const [scanning, setScanning] = useState<{ done: number; total: number; label: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [probe, setProbe] = useState<{ id: number; snap: AnalysisSnapshot; parts: ProbeParts; expected: (p: PublishedResults) => boolean } | null>(null);
  const resolver = useRef<((p: PublishedResults | null) => void) | null>(null);
  const cancelled = useRef(false);
  const counter = useRef(0);
  useEffect(
    () => () => {
      cancelled.current = true;
      resolver.current?.(null);
    },
    [],
  );
  const reason = !snapshot ? '請先在配方頁按「分析」' : !resultsReady ? '結果頁還在計算' : !bridge || !engineReady ? '計算程式還沒準備好' : goalsReady(goals) ?? (goals.adjust ? blocked[goals.adjust] : null);

  const probeOne = useCallback((snap: AnalysisSnapshot, parts: ProbeParts, expected: (p: PublishedResults) => boolean) => {
    return new Promise<PublishedResults | null>((resolve) => {
      resolver.current = resolve;
      counter.current += 1;
      setProbe({ id: counter.current, snap, parts, expected });
    });
  }, []);

  const start = async () => {
    if (!snapshot || !published || !goals.adjust || reason !== null) return;
    const adjust = goals.adjust;
    const useGoals = goals.goals.map((g) => ({ ...g }));
    const key = runKey(snapshot, goals, polymerId, scan);
    cancelled.current = false;
    setError(null);
    setRun(null);
    setScanning({ done: 0, total: 0, label: '準備掃描點…' });
    try {
      let defs: ScanPointDef[];
      if (adjust === 'ratio') {
        const prep = ratioInfo?.runId === snapshot.runId && ratioInfo.plan.ok ? ratioInfo.plan.value : null;
        if (!prep) throw new Error('當量比的輸入還沒整理好');
        const s = ratioScanSettings(scan, prep);
        if (!s.ok) throw new Error(s.reason);
        const p = await ratioPoints(snapshot.formulation, prep, s.value);
        if (!p.ok) throw new Error(p.reason);
        defs = p.value;
      } else if (adjust === 'copolymer') {
        const t = copolymerTarget(snapshot.formulation, polymerId);
        if (!t) throw new Error('配方沒有兩個單元的共聚物');
        const p = await copolymerPoints(snapshot.formulation, t);
        if (!p.ok) throw new Error(p.reason);
        defs = p.value;
      } else {
        const p = solidPoints(snapshot.formulation, snapshot.outcome);
        if (!p.ok) throw new Error(p.reason);
        defs = p.value;
      }
      const parts: ProbeParts = { viscosity: useGoals.some((g) => g.prop === 'viscosity'), reaction: useGoals.some((g) => g.prop === 'cureTg') };
      // 結果頁本來就有的列，掃描點也一定要有（還沒出現就多等一會兒）
      const wanted = useGoals.filter((g) => goalItem(g.prop, polymerId, published.formula, published.detail) !== undefined);
      const expected = (pub: PublishedResults) => wanted.every((g) => goalItem(g.prop, polymerId, pub.formula, pub.detail) !== undefined);
      const rows: RowResult[] = [];
      const t0 = performance.now();
      const mismatches: string[] = [];
      for (let i = 0; i < defs.length; i++) {
        if (cancelled.current) break;
        const def = defs[i];
        setScanning({ done: i, total: defs.length, label: `${AXIS[adjust].name} ${AXIS[adjust].fmt(def.x)}${AXIS[adjust].unit ? ` ${AXIS[adjust].unit}` : ''}${def.kind === 'current' ? '（目前）' : ''}` });
        const started = performance.now();
        const snap = await snapshotFor(snapshot, def.formulation, 1_000_000 + counter.current + 1);
        const pub = await probeOne(snap, parts, expected);
        setProbe(null);
        if (pub === null || cancelled.current) break;
        const ms = performance.now() - started;
        const probed = useGoals.map((g) => goalItem(g.prop, polymerId, pub.formula, pub.detail));
        let items = probed;
        if (def.kind === 'current') {
          // 「目前」那一列用結果頁已發布的列（逐字相同）；掃描點算出來的值只拿來核對
          items = useGoals.map((g) => goalItem(g.prop, polymerId, published.formula, published.detail));
          useGoals.forEach((g, k) => {
            const a = items[k] ? cellText(items[k] as ResultItem).text : '—';
            const b = probed[k] ? cellText(probed[k] as ResultItem).text : '—';
            if (a !== b) mismatches.push(`${GOAL_PROPS[g.prop].label}：結果頁 ${a}，掃描點 ${b}`);
          });
        }
        const readings = items.map((it) => readItem(it));
        rows.push({ def: { key: def.key, kind: def.kind, x: def.x }, formulation: def.formulation, items, readings, ev: evaluatePoint(useGoals, readings), ms });
      }
      if (!cancelled.current) {
        rows.sort((a, b) => a.def.x - b.def.x);
        setRun({ key, adjust, goals: useGoals, rows, totalMs: performance.now() - t0, maxMs: Math.max(0, ...rows.map((r) => r.ms)), mismatches });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setProbe(null);
      setScanning(null);
    }
  };
  const cancel = () => {
    cancelled.current = true;
    resolver.current?.(null);
  };

  const stale = run !== null && snapshot !== null && run.key !== runKey(snapshot, goals, polymerId, scan);
  const [sel, setSel] = useState<ResultItem | null>(null);
  const [selReason, setSelReason] = useState<string | null>(null);
  // 換了一份掃描結果（或沒有結果了），舊的說明面板就不屬於它
  useEffect(() => {
    setSel(null);
    setSelReason(null);
  }, [run]);
  const applyBlock = status === 'stale' ? '配方在上次分析之後改過，請先重新分析再套用' : null;
  const propose = (r: RowResult, adjust: AdjustKind) => {
    const a = AXIS[adjust];
    onPropose({ label: `${a.name}改為 ${a.fmt(r.def.x)}${a.unit ? ` ${a.unit}` : ''}`, next: mergeFormulation(state, r.formulation) });
  };

  const summary = useMemo(() => {
    if (!run) return null;
    const pts = run.rows.map((r) => ({ x: r.def.x, ev: r.ev }));
    const a = AXIS[run.adjust];
    const line = summaryLine(pts, a.fmt, a.unit);
    const none = !run.rows.some((r) => r.ev.allMet);
    const close = none ? closestPoint(run.rows) : null;
    return { line, none, close };
  }, [run]);

  return (
    <section className="card" aria-labelledby="goal-seek-title">
      <h2 id="goal-seek-title">目標反推</h2>
      <p className="settings-lead">
        設 1～{MAX_GOALS} 個物性目標，選一個調整項；按「開始掃描」後，每個點都重跑結果頁同一批計算，列出哪些點達標。用的是上次按「分析」時的配方，目標與調整項會跟著配方存檔。
      </p>
      {status === 'stale' && <p className="form-warning" role="status">配方在上次分析之後改過：掃描用的是改之前的配方，要套用請先重新分析。</p>}
      {snapshot === null ? (
        <p role="status">請先在配方頁按「分析」。</p>
      ) : (
        <>
          <fieldset className="goal-fieldset">
            <legend>目標（最多 {MAX_GOALS} 個）</legend>
            {goals.goals.length === 0 && <p role="status">還沒有目標，按「新增目標」。</p>}
            {goals.goals.map((g, i) => (
              <div className="goal-row" key={g.prop} data-goal={g.prop}>
                <select aria-label={`目標 ${i + 1} 的物性`} value={g.prop} onChange={(e) => setGoal(i, { prop: e.target.value as GoalProp })}>
                  {GOAL_ORDER.filter((p) => p === g.prop || !taken.has(p)).map((p) => (
                    <option key={p} value={p}>{GOAL_PROPS[p].label}</option>
                  ))}
                </select>
                <select aria-label={`目標 ${i + 1} 的方向`} value={g.op} onChange={(e) => setGoal(i, { op: e.target.value as GoalOp })}>
                  <option value="ge">≥</option>
                  <option value="le">≤</option>
                </select>
                <input aria-label={`目標 ${i + 1} 的數值`} type="text" inputMode="decimal" value={g.valueText} onChange={(e) => setGoal(i, { valueText: e.target.value })} />
                <span className="amount-unit">{unitOf(g)}</span>
                {g.valueText.trim() !== '' && goalNumber(g) === null && <span className="form-error">要填數字</span>}
                <button type="button" onClick={() => onGoals({ ...goals, goals: goals.goals.filter((_, j) => j !== i) })}>移除</button>
              </div>
            ))}
            <button type="button" disabled={goals.goals.length >= MAX_GOALS} onClick={addGoal}>新增目標</button>
          </fieldset>
          {needPolymer && polymers.length > 1 && (
            <div className="form-row-inline">
              <label htmlFor="goal-polymer">對象聚合物（CTE）</label>
              <select id="goal-polymer" value={polymerId ?? ''} onChange={(e) => onGoals({ ...goals, polymerId: e.target.value })}>
                {polymers.map((p) => (
                  <option key={p.id} value={p.id}>{p.name.trim() || '（未命名）'}</option>
                ))}
              </select>
            </div>
          )}
          <fieldset className="goal-fieldset" role="radiogroup" aria-label="調整項">
            <legend>調整項（一次調一個）</legend>
            {(['ratio', 'copolymer', 'solid'] as const).map((k) => (
              <label key={k} className={`check goal-adjust${blocked[k] ? ' is-disabled' : ''}`}>
                <input type="radio" name="goal-adjust" disabled={blocked[k] !== null} checked={goals.adjust === k} onChange={() => onGoals({ ...goals, adjust: k })} />
                {ADJUST_LABEL[k]}
                {blocked[k] && <small className="suggest-note">　不能用：{plainText(blocked[k] as string)}</small>}
                {!blocked[k] && k === 'ratio' && <small className="suggest-note">　範圍與點數用下方「找最佳配比」的設定</small>}
                {!blocked[k] && k === 'copolymer' && <small className="suggest-note">　單元 1 的莫耳分率 0–100 %，每 10 % 一點加目前組成</small>}
                {!blocked[k] && k === 'solid' && <small className="suggest-note">　Solid 不變、改 Liquid 總量：固含量 10–90 % 每 10 % 一點加目前；溶劑間比例不變</small>}
              </label>
            ))}
          </fieldset>
          <div className="form-row-inline">
            <button type="button" className="analyze-button" disabled={reason !== null || scanning !== null} title={reason !== null ? plainText(reason) : undefined} onClick={() => void start()}>
              開始掃描
            </button>
            {scanning !== null && <button type="button" onClick={cancel}>取消</button>}
            <span role="status" className={reason !== null && scanning === null ? 'form-error' : undefined}>
              {scanning !== null ? `掃描中 ${scanning.done}／${scanning.total || '…'}：${scanning.label}` : reason !== null ? `「開始掃描」已停用：${plainText(reason)}` : ''}
            </span>
          </div>
          {error && <p className="error" role="alert">無法掃描：{error}</p>}
          {run && (
            <div className={`goal-result${stale ? ' is-old' : ''}`}>
              {stale && <p className="form-warning" role="status">目標或調整項在掃描之後改過：下面是舊設定的結果，請按「開始掃描」重新掃描。</p>}
              {summary && (
                <p className="goal-summary" role="status">
                  <strong>{summary.line}</strong>
                  {summary.none && summary.close && (
                    <>
                      <br />
                      最接近的點：{AXIS[run.adjust].name} {AXIS[run.adjust].fmt(summary.close.def.x)}
                      {AXIS[run.adjust].unit ? ` ${AXIS[run.adjust].unit}` : ''}（未達標 {summary.close.ev.unmetCount} 個目標）
                    </>
                  )}
                  {summary.none && !summary.close && (
                    <>
                      <br />
                      最接近的點：缺值太多，沒有可比較的點
                    </>
                  )}
                </p>
              )}
              <StatusLegend />
              <div className="detail-table-wrap">
                <div className="table-scroll">
                  <table className="detail-table scan-table goal-table">
                    <thead>
                      <tr>
                        <th scope="col">{AXIS[run.adjust].name}{AXIS[run.adjust].unit ? `（${AXIS[run.adjust].unit}）` : ''}</th>
                        {run.goals.map((g) => (
                          <th key={g.prop} scope="col">{goalLabel(g)}</th>
                        ))}
                        <th scope="col">全部目標</th>
                        <th scope="col">套用</th>
                      </tr>
                    </thead>
                    <tbody>
                      {run.rows.map((r) => (
                        <tr key={r.def.key} className={r.def.kind === 'current' ? 'scan-current-row' : r.ev.allMet ? 'goal-met-row' : undefined} data-kind={r.def.kind} data-met={r.ev.allMet ? 'yes' : 'no'}>
                          <th scope="row">
                            {AXIS[run.adjust].fmt(r.def.x)}
                            {r.def.kind === 'current' && <span className="scan-current-tag">目前</span>}
                          </th>
                          {run.goals.map((g, k) => {
                            const v = r.ev.verdicts[k];
                            const mark = v.state === 'met' ? '✓' : v.state === 'unmet' ? '✗' : '';
                            const it = r.items[k];
                            const word = v.state === 'missing' ? '缺值' : it ? cellText(it).text : r.readings[k].text;
                            return (
                              <td key={g.prop} data-verdict={v.state}>
                                <button
                                  type="button"
                                  className={`cell-button goal-cell is-${v.state}${v.state === 'missing' ? ' is-missing' : ''}`}
                                  aria-label={`${goalLabel(g)}：${word}，${v.state === 'met' ? '達標' : v.state === 'unmet' ? '未達標' : '缺值'}`}
                                  onClick={() => {
                                    setSel(it ?? null);
                                    setSelReason(it ? null : r.readings[k].reason ?? '算不出');
                                  }}
                                >
                                  {word}
                                  {mark && <span className={`goal-mark is-${v.state}`}>{mark}</span>}
                                </button>
                              </td>
                            );
                          })}
                          <td>{r.ev.allMet ? '全部達標' : r.ev.anyMissing ? '有缺值' : `未達標 ${r.ev.unmetCount} 個`}</td>
                          <td>
                            <button type="button" disabled={r.def.kind === 'current' || applyBlock !== null || stale} title={r.def.kind === 'current' ? '這就是目前的配方' : applyBlock ?? (stale ? '設定改過，請重新掃描' : undefined)} onClick={() => propose(r, run.adjust)}>
                              預覽並套用
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {sel ? <ExplainPanel item={sel} onClose={() => setSel(null)} /> : selReason ? (
                  <div className="explain-panel" role="region" aria-label="缺值原因">
                    <strong>缺值</strong>
                    <p>{plainText(selReason)}</p>
                    <button type="button" onClick={() => setSelReason(null)}>關閉</button>
                  </div>
                ) : null}
              </div>
              {run.mismatches.length > 0 && (
                <p className="form-warning" role="alert">「目前」那一點重算的值和結果頁不同：{run.mismatches.join('；')}</p>
              )}
              <small>
                計算時間：全部 {Number((run.totalMs / 1000).toFixed(1))} 秒，單點最慢 {Number((run.maxMs / 1000).toFixed(1))} 秒。
                {run.maxMs > SCAN_POINT_LIMIT_MS ? '單點超過 5 分鐘，這類計算屬於「強力計算」。' : ''}
                缺值（沒有結果）既不算達標也不算未達標，格子按下去看原因。範圍目標（例如完全固化 Tg 的範圍）要整個範圍都達標才算達標。
              </small>
            </div>
          )}
          {probe && (
            <div hidden aria-hidden="true">
              <PointProbe key={probe.id} snapshot={probe.snap} parts={probe.parts} expected={probe.expected} onDone={(p) => resolver.current?.(p)} />
            </div>
          )}
        </>
      )}
      <details className="explain-details">
        <summary>方法與出處</summary>
        <p>每個掃描點都把「改過的配方」交給結果頁同一批計算（同一個函式、同一組引擎請求）；「目前」那一列就是結果頁的數值。共聚物組成用「共聚物組成掃描」同一組點；當量比用「找最佳配比」的範圍與點數；固含量只改 Liquid 總量。符合範圍與最接近的點是對這些格點的整理，格點之間沒有計算（參考趨勢）。</p>
        <p className="unified-note">本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。</p>
      </details>
    </section>
  );
}
