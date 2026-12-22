// 優化頁 B「溶劑建議」（任務 P8-31 第 7–11 點）：對 Solid 區的聚合物，列出溶劑資料表中 RED < 1 的單一溶劑與雙溶劑（體積比 10:90…90:10）。
// RED、HSP（雙溶劑按體積分率線性混合）、R0 都由引擎用結果頁溶解性的同一批函式算；「目前溶劑」列直接用結果頁發布的那一列。
import { useEffect, useMemo, useState } from 'react';
import type { SolventOption } from '../../core/data/solventOptions';
import { CARBOXYL_SOLUBILITY_NOTE, hasStrongHbaSolvent } from '../../core/polymer/acidSolubility';
import { replyBody } from '../engine/SolventBlocks';
import { solubilityPolymers } from '../engine/solventRequests';
import { useBridgeStatus } from '../engine/useBridgeStatus';
import type { EditorState } from '../formulation/model';
import type { AnalysisSnapshot, AnalysisStatus } from '../results/analysis';
import { sig } from '../results/numberFormat';
import type { ResultsPublished } from '../results/ResultsPage';
import { plainText } from '../results/vocabulary';
import type { PendingChange } from './ChangePreview';
import { planSolventSwap, SORT_LABEL, solventSuggestRequest, suggestKey, suggestName, topRows, type SortKey, type SuggestReply, type SuggestRow } from './solventSuggest';
import { THRESHOLDS } from './suggestions';
import './optimize.css';

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: AnalysisStatus;
  published: ResultsPublished | null;
  state: EditorState;
  options: readonly SolventOption[];
  onPropose: (change: PendingChange) => void;
  /** 點目前溶劑列的 RED：跳到結果頁那一列 */
  onJump: (key: string) => void;
}

interface Hsp {
  deltaD: number;
  deltaP: number;
  deltaH: number;
}

const bpText = (r: SuggestRow): string => r.boilingPoint.map((b) => (b.value === null ? '缺值' : `${sig(b.value)}`)).join(' / ') + ' °C';
const viscText = (r: SuggestRow): string => (r.viscosity.value === null ? '缺值' : `${sig(r.viscosity.value)} ${r.viscosity.unit ?? 'mPa·s'}`);
const reviewText = (r: SuggestRow): string => (r.reviewStatus === 'approved' ? '已審核' : '待審核');

/** 任務 P8-33：含羧酸聚合物遇到強氫鍵受體溶劑的列旁標記；點開看說明文字（只是提示，RED 與排序都不變） */
export function CarboxylMark() {
  const [open, setOpen] = useState(false);
  return (
    <span className="carboxyl-mark">
      <button type="button" className="link-button" aria-expanded={open} title="含羧酸聚合物的溶解性提示" onClick={() => setOpen((v) => !v)}>
        {open ? '▾ 含羧酸' : '▸ 含羧酸'}
      </button>
      {open && <small className="suggest-note carboxyl-note" role="note"> {CARBOXYL_SOLUBILITY_NOTE}</small>}
    </span>
  );
}

/** 邊界提醒：RED 0.9–1（接近 1）；R0 用預設值時所有 RED 都只是參考 */
const nearBoundary = (red: number): boolean => red >= THRESHOLDS.redBoundary[0] && red < 1;

export function SolventSuggest({ snapshot, status, published, state, options, onPropose, onJump }: Props) {
  const { bridge, status: engine } = useBridgeStatus();
  const ready = engine?.state === 'ready';
  const polymers = useMemo(() => (snapshot ? solubilityPolymers(snapshot.formulation) : []), [snapshot]);
  const [pickedId, setPickedId] = useState('');
  const polymer = polymers.find((p) => p.id === pickedId) ?? polymers[0] ?? null;
  const [sort, setSort] = useState<SortKey>('red');
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  // 聚合物 HSP＝結果頁成分明細「溶解度參數 HSP」那一格的數值（分析時算好的）
  const hsp = useMemo<Hsp | null>(() => {
    if (!polymer || !published || !published.complete || !snapshot || published.runId !== snapshot.runId) return null;
    const m = published.detail.find((d) => d.item.key === `hsp-${polymer.id}`)?.item.meta;
    const n = (k: string) => (typeof m?.[k] === 'number' ? (m[k] as number) : null);
    const [d, p, h] = [n('deltaD'), n('deltaP'), n('deltaH')];
    return d === null || p === null || h === null ? null : { deltaD: d, deltaP: p, deltaH: h };
  }, [polymer, published, snapshot]);
  const solubilityOn = !!snapshot && !snapshot.settings.deselected.includes('solvent.solubility');

  const reqKey = snapshot && polymer && hsp ? `${snapshot.runId}|${polymer.id}` : '';
  const [reply, setReply] = useState<{ key: string; body: SuggestReply | null; error: string | null } | null>(null);
  useEffect(() => {
    if (!reqKey || !bridge || !ready || !polymer || !hsp || reply?.key === reqKey) return;
    let cancelled = false;
    const r = solventSuggestRequest(polymer.canonicalSmiles, hsp);
    void bridge.call(r.path, r.body).then((res) => {
      if (cancelled) return;
      const { body, error } = replyBody(res);
      setReply({ key: reqKey, body: body as unknown as SuggestReply | null, error });
    });
    return () => {
      cancelled = true;
    };
    // reply 以 key 判斷是否已算過
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reqKey, bridge, ready]);
  const got = reply?.key === reqKey ? reply : null;

  const singles = useMemo(() => (got?.body ? topRows(got.body.singles, sort) : []), [got, sort]);
  const pairs = useMemo(() => (got?.body ? topRows(got.body.pairs, sort) : []), [got, sort]);
  const current = polymer && published ? published.formula.find((e) => e.item.key === `sol-f-${polymer.id}`)?.item : undefined;
  const currentRed = typeof current?.meta?.red === 'number' ? (current.meta.red as number) : null;
  const r0Default = got?.body?.r0Default === true || current?.meta?.r0Default === true;
  // 聚合物含羧酸（結果頁 HSP 那一格的 meta）；候選列含強氫鍵受體溶劑時加標記
  const acid = polymer && published ? published.detail.find((d) => d.item.key === `hsp-${polymer.id}`)?.item.meta?.hasCarboxylicAcid === true : false;
  const currentNote = current?.meta?.carboxylNote === true;

  const propose = async (row: SuggestRow) => {
    if (!snapshot) return;
    setBusyKey(suggestKey(row));
    setProblem(null);
    try {
      const plan = await planSolventSwap(state, snapshot.outcome, row, options);
      if (plan.ok) onPropose({ label: `溶劑改為 ${suggestName(row)}`, next: plan.value });
      else setProblem(plan.reason);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    } finally {
      setBusyKey(null);
    }
  };
  const applyBlock = status === 'stale' ? '配方在上次分析之後改過，請先重新分析再套用' : null;

  const table = (rows: readonly SuggestRow[], title: string) => (
    <div className="suggest-block" data-kind={title}>
      <h3>{title}</h3>
      {rows.length === 0 ? (
        <p role="status">沒有 RED 小於 1 的候選。</p>
      ) : (
        <div className="table-scroll">
          <table className="detail-table suggest-table">
            <thead>
              <tr>
                <th scope="col">溶劑（體積比）</th>
                <th scope="col">RED</th>
                <th scope="col">沸點</th>
                <th scope="col">25 °C 黏度</th>
                <th scope="col">審核狀態</th>
                <th scope="col">套用</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={suggestKey(r)}>
                  <th scope="row">
                    {suggestName(r)}
                    {acid && hasStrongHbaSolvent(r.solvents.map((s) => s.id)) && <CarboxylMark />}
                  </th>
                  <td>
                    {r.red.toFixed(2)}
                    {nearBoundary(r.red) && <span className="suggest-caveat">　接近邊界，僅供參考</span>}
                  </td>
                  <td>{bpText(r)}</td>
                  <td title={r.viscosity.reason ? plainText(r.viscosity.reason) : r.viscosity.method}>{viscText(r)}</td>
                  <td>{reviewText(r)}</td>
                  <td>
                    <button type="button" disabled={applyBlock !== null || busyKey !== null} title={applyBlock ?? undefined} onClick={() => void propose(r)}>
                      {busyKey === suggestKey(r) ? '準備中…' : '預覽並套用'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  return (
    <section className="card" aria-labelledby="solvent-suggest-title">
      <h2 id="solvent-suggest-title">溶劑建議</h2>
      <p className="settings-lead">
        針對 Solid 區的聚合物，從溶劑資料表的 23 種溶劑與所有兩兩雙溶劑（體積比 10:90 到 90:10，溶解度參數按體積分率線性混合）中，列出 RED 小於 1（可能可溶（參考））的前 10 名；可改依沸點或黏度排序。用的是上次按「分析」時算好的聚合物溶解度參數。
      </p>
      {status === 'stale' && <p className="form-warning" role="status">配方在上次分析之後改過：下面是改之前的配方，請到配方頁重新分析。</p>}
      {snapshot === null ? (
        <p role="status">請先在配方頁按「分析」。</p>
      ) : polymers.length === 0 ? (
        <p role="status">配方中沒有聚合物，不提供溶劑建議</p>
      ) : !solubilityOn ? (
        <p role="status">「要算哪些」沒有勾「溶解性」，不計算。</p>
      ) : (
        <>
          <div className="form-row-inline">
            {polymers.length > 1 && (
              <>
                <label htmlFor="suggest-polymer">聚合物</label>
                <select id="suggest-polymer" value={polymer?.id ?? ''} onChange={(e) => setPickedId(e.target.value)}>
                  {polymers.map((p) => (
                    <option key={p.id} value={p.id}>{p.name.trim() || '（未命名）'}</option>
                  ))}
                </select>
              </>
            )}
            <label htmlFor="suggest-sort">排序</label>
            <select id="suggest-sort" value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
              {(Object.keys(SORT_LABEL) as SortKey[]).map((k) => (
                <option key={k} value={k}>{SORT_LABEL[k]}</option>
              ))}
            </select>
          </div>
          {!bridge ? (
            <p role="status">需要桌面版的計算程式。</p>
          ) : !ready ? (
            <p role="status">計算程式啟動中…</p>
          ) : !published || !published.complete ? (
            <p role="status">結果頁還在計算，算完才會列出候選…</p>
          ) : hsp === null ? (
            <p role="status">缺值：這個聚合物的溶解度參數算不出，沒辦法列溶劑建議（結果頁成分明細的 HSP 那一格有原因）。</p>
          ) : got === null ? (
            <p role="status">計算中…</p>
          ) : !got.body ? (
            <p className="structure-notice">算不出：{plainText(got.error ?? '溶劑建議算不出')}</p>
          ) : (
            <>
              <div className="table-scroll">
                <table className="detail-table suggest-table suggest-current">
                  <thead>
                    <tr>
                      <th scope="col">目前溶劑</th>
                      <th scope="col">RED</th>
                      <th scope="col">結果頁的判斷</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr data-current-solvent>
                      <th scope="row">
                        {state.liquidRows.length === 0 ? '（沒有溶劑）' : state.liquidRows.map((r) => r.name.trim() || '（未命名）').join(' ＋ ')}
                        {currentNote && <CarboxylMark />}
                      </th>
                      <td>
                        {currentRed === null ? (
                          <span title={current?.reason ?? '結果頁沒有這一列'}>缺值</span>
                        ) : (
                          <button type="button" className="link-button" onClick={() => onJump(`sol-f-${polymer?.id}`)}>{currentRed.toFixed(2)}</button>
                        )}
                      </td>
                      <td>{current && typeof current.value === 'string' ? current.value : current?.reason ?? '缺值'}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              {r0Default && <p className="form-warning" role="status">這個聚合物的 R0 是預設值（不是它自己的值）：下面的 RED 與「可能可溶（參考）」結論只供參考，建議實際溶解確認。</p>}
              {table(singles, '單一溶劑（RED < 1）')}
              {table(pairs, '雙溶劑（RED < 1）')}
              {problem && <p className="form-warning" role="status">{problem}</p>}
              <small>
                候選共 {got.body.counts.solvents} 種溶劑、{got.body.counts.pairCandidates} 個雙溶劑組合。R0 ＝ {got.body.r0.value === null ? '缺值' : `${sig(got.body.r0.value)} ${got.body.r0.unit}`}
                {got.body.r0Default ? '（預設值，非該聚合物的值）' : ''}。雙溶劑只依溶解度參數計算；含水的雙溶劑只列與水互溶的溶劑。套用時 Liquid 區改成選定的溶劑，Liquid 總質量不變（雙溶劑依體積比與各自密度換算成質量）。
              </small>
            </>
          )}
        </>
      )}
      <details className="explain-details">
        <summary>方法與出處</summary>
        <p>Hansen 溶解球：Ra² ＝ 4(ΔδD)² ＋ (ΔδP)² ＋ (ΔδH)²，RED ＝ Ra ÷ R0（參考趨勢）。雙溶劑的 HSP 是兩個溶劑 HSP 按體積分率的線性加權；R0 的取法與結果頁溶解性相同。沸點與 25 °C 黏度取自溶劑資料表（雙溶劑黏度用 Grunberg–Nissan 混合式，相互作用項取 0）。RED 在 {THRESHOLDS.redBoundary[0]}–1 之間，或 R0 為預設值時，結論可靠度低（經驗門檻）。HSP 為經驗估算，僅供參考，實際溶解性請以試溶為準。</p>
        <p className="unified-note">本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。</p>
      </details>
    </section>
  );
}
