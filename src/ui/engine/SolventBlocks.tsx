// 右欄的「Liquid 體積比（vol%）」與「溶解性」卡片（任務 P8-1，PLAN 8.2、8.3）：呼叫桌面版的 Python 引擎。
// 沿用 ResultBlock 與既有表格樣式；純網頁沒有引擎：顯示「需要桌面版與引擎」。數值由引擎計算，這裡只顯示。
import { useEffect, useMemo, useState } from 'react';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { SubSection } from '../results/Category';
import { usePublishSummary } from '../results/summary';
import { plainText } from '../results/vocabulary';
import { bundledSolventOptions } from '../workbench/solvents';
import { getBridge, type EngineQuantity, type EngineReply, type EngineStatus } from './engineClient';
import { liquidVolumeRequest, solubilityPolymers, solubilityRequest, type SolventChoice } from './solventRequests';
import { quantityItem, ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';

export function fmt(v: number, digits = 4): string {
  return String(Number(v.toPrecision(digits)));
}

export function useEngineStatus(): { bridge: ReturnType<typeof getBridge>; status: EngineStatus | null } {
  const bridge = getBridge();
  const [status, setStatus] = useState<EngineStatus | null>(null);
  useEffect(() => {
    if (!bridge) return;
    let cancelled = false;
    void bridge.status().then((s) => !cancelled && setStatus(s));
    return () => {
      cancelled = true;
    };
  }, [bridge]);
  return { bridge, status };
}

/** 引擎無法使用時的說明；可以使用（ready）回傳 null */
export function unavailable(bridge: ReturnType<typeof getBridge>, status: EngineStatus | null) {
  if (!bridge) return <p role="status">需要桌面版的計算程式</p>;
  if (status === null || status.state === 'starting') return <p role="status">計算程式啟動中…</p>;
  if (status.state !== 'ready') return <p className="form-error" role="alert">計算程式無法使用：{status.error ?? '未啟動'}。其餘功能不受影響。</p>;
  return null;
}

export function replyBody(reply: EngineReply | null): { body: Record<string, unknown> | null; error: string | null } {
  if (reply === null) return { body: null, error: null };
  if (!reply.ok) return { body: null, error: reply.error };
  if (reply.status !== 200 || reply.body.ok !== true) {
    const errors = reply.body.errors;
    return { body: null, error: Array.isArray(errors) ? errors.map(String).join('；') : '計算程式回報錯誤' };
  }
  return { body: reply.body, error: null };
}

/** 結果頁的進度：有橋接時，引擎啟動中或這個項目還在等回應就算「計算中」；引擎不可用或沒有請求時算完成 */
export function engineBusy(bridge: ReturnType<typeof getBridge>, status: EngineStatus | null, waiting: boolean): boolean {
  if (!bridge) return false;
  if (status === null || status.state === 'starting') return true;
  return status.state === 'ready' && waiting;
}

/** 依請求（JSON 字串為鍵）呼叫一次引擎；請求內容改變才重算 */
export function useEngineReply(request: { path: string; body: Record<string, unknown> } | null, ready: boolean): { reply: EngineReply | null; busy: boolean } {
  const key = JSON.stringify(request);
  const bridge = getBridge();
  const [state, setState] = useState<{ key: string; reply: EngineReply | null }>({ key: '', reply: null });
  useEffect(() => {
    if (!ready || !bridge || request === null) return;
    let cancelled = false;
    void bridge.call(request.path, request.body).then((reply) => {
      if (!cancelled) setState({ key, reply });
    });
    return () => {
      cancelled = true;
    };
    // key 代表 request 的內容
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, key]);
  return { reply: state.key === key ? state.reply : null, busy: request !== null && ready && state.key !== key };
}

// ---------- Liquid 體積比 ----------

interface LiquidRowReply {
  name: string;
  amount: number;
  density: { value: number; unit: string; source: string; temperatureC: number | null; basis: string } | null;
  densityReason: string | null;
  volPct: EngineQuantity & { reason: string | null };
}

interface Props {
  /** 已延遲重算的配方（與換算結果同一份） */
  formulation: Formulation;
  outcome: FormulationOutcome | null;
}

export function LiquidVolumeBlock({ formulation, outcome }: Props) {
  const { bridge, status } = useEngineStatus();
  const planned = useMemo(() => liquidVolumeRequest(formulation, outcome), [formulation, outcome]);
  const ready = status?.state === 'ready';
  const { reply, busy } = useEngineReply(planned.request, ready);
  const { body, error } = replyBody(reply);
  const rows = (body?.components as LiquidRowReply[] | undefined) ?? [];
  useReportProgress('liquid-volume', engineBusy(bridge, status, planned.request !== null && (busy || reply === null)));

  let content;
  const off = unavailable(bridge, status);
  if (off) content = off;
  else if (planned.request === null) content = <p role="status">{plainText(planned.reason ?? "")}</p>;
  else if (error) content = <p className="form-error" role="alert">{error}</p>;
  else if (busy || body === null) content = <p role="status">計算中…</p>;
  else {
    content = (
      <>
        <ResultList
          label="溶劑體積比例"
          format={(v) => fmt(v)}
          items={rows.map((r, i) => ({
            key: `${r.name}-${i}`,
            label: `溶劑體積比例（vol%）— ${r.name}`,
            value: r.volPct.value,
            unit: '%',
            status: r.volPct.value === null ? 'missing' : '換算值',
            ...(r.volPct.value === null && r.volPct.reason ? { reason: r.volPct.reason } : {}),
            details: [
              '方法：質量 ÷ 密度的體積加成（理想混合，無過量體積）',
              r.density
                ? `密度 ${fmt(r.density.value)} g/cm³（${r.density.basis === 'user' ? '使用者輸入' : '溶劑資料表'}${r.density.temperatureC === null ? '' : `，${r.density.temperatureC} °C`}；${r.density.source}）`
                : `密度：${r.densityReason ?? '—'}`,
              r.volPct.value !== null ? r.volPct.reason : null,
            ],
          }))}
        />
        <small>密度取成分上填的值（含從溶劑資料表帶入的），沒有時依結構對應溶劑資料表（最接近 25 °C 的一列）；缺密度的溶劑體積比例為缺值。</small>
      </>
    );
  }
  return (
    <SubSection title="溶劑體積比例（vol%）">
      {content}
    </SubSection>
  );
}

// ---------- 溶解性 ----------

interface HspSet {
  deltaD: number | null;
  deltaP: number | null;
  deltaH: number | null;
  delta: number | null;
}

type Quantity = EngineQuantity;

interface SolubilityReply {
  polymer: { status: string; quantities: Record<'deltaD' | 'deltaP' | 'deltaH' | 'delta', Quantity>; reasons: Record<string, string>; warnings?: string[]; groups?: { name: string }[]; missing?: { description: string }[]; volume?: { value: number; basis: string } | null; method?: string; methodNotes?: Record<string, string>; bookReasons?: string };
  r0Default?: boolean;
  solvent: { status: string; components: { label: string; volumeFraction?: number; density?: { value: number; source: string; temperatureC: number | null; basis: string }; hsp?: { method?: string; source?: string } }[]; hsp?: { deltaD: number; deltaP: number; deltaH: number; delta: number }; molarVolume?: number; reason?: string };
  ra: Quantity;
  r0: Quantity;
  red: Quantity;
  chi: Quantity;
  bookCenter: { ra: Quantity; red: Quantity };
  bookDistance: Quantity;
  tableMatch: { name: string; deltaD: number; deltaP: number; deltaH: number } | null;
  judgement: { overall: string; parts: { basis: string; text: string }[]; note: string; rule?: string };
  reasons: Record<string, string>;
  notes: string[];
  temperatureK: number;
}

const HSP_LABEL = { deltaD: ' δD', deltaP: ' δP', deltaH: ' δH', delta: ' 總 δ' } as const;
const HSP_NAME = { deltaD: '分散 δD', deltaP: '極性 δP', deltaH: '氫鍵 δH', delta: '總和 δ' } as const;

/** 任務 P8-8：聚合物 HSP 用了哪個方法 */
/** 任務 P8-9（D77）：小分子 文獻值 ＞ SP2008；聚合物 書 Table 7.8 ＞ 書的 Hoftyzer–Van Krevelen ＞ SP2008 */
export function hspMethodText(method: string | undefined): string {
  if (method === 'sp2008') return '方法：Stefanis–Panayiotou（2008）基團貢獻（書的方法算不出或只算出部分分量）';
  if (method === 'table7.8') return '方法：書 Table 7.8 的聚合物 HSP（文獻值）';
  if (method === 'tableA.2') return '方法：Hansen 2007 Table A.2 的聚合物 HSP（文獻值）';
  if (method === 'literature') return '方法：文獻值';
  return '方法：基團貢獻（Hoftyzer–Van Krevelen）';
}

function polymerSet(q: SolubilityReply['polymer']['quantities']): HspSet {
  return { deltaD: q.deltaD.value, deltaP: q.deltaP.value, deltaH: q.deltaH.value, delta: q.delta.value };
}

const LIQUID_KEY = '__liquid__';
const choiceKey = (c: SolventChoice) => (c.kind === 'liquid' ? LIQUID_KEY : c.id);

/**
 * 溶解性（任務 P8-9 第 14 點）：聚合物成分與溶劑的選擇在結果頁；分析時先算好所有「聚合物 × 溶劑」組合（配方的溶劑區＋溶劑資料表每一種），
 * 切換只換顯示，不必重新分析。
 */
export function SolubilityBlock({ formulation, outcome }: Props) {
  const { bridge, status } = useEngineStatus();
  const polymers = useMemo(() => solubilityPolymers(formulation), [formulation]);
  const choices = useMemo(() => bundledSolventOptions(), []);
  const allChoices = useMemo<SolventChoice[]>(() => [{ kind: 'liquid' }, ...choices.map((o) => ({ kind: 'solvent', id: o.id }) as SolventChoice)], [choices]);
  const [polymerId, setPolymerId] = useState<string | null>(null);
  const [choice, setChoice] = useState<string>(LIQUID_KEY);
  const ready = status?.state === 'ready';
  const plans = useMemo(() => polymers.flatMap((p) => allChoices.map((c) => ({ key: `${p.id}|${choiceKey(c)}`, planned: solubilityRequest(formulation, outcome, p.id, c) }))), [polymers, allChoices, formulation, outcome]);
  const [replies, setReplies] = useState<Record<string, EngineReply> | null>(null);
  useEffect(() => {
    if (!ready || !bridge) return;
    let cancelled = false;
    setReplies(null);
    void Promise.all(plans.filter((x) => x.planned.request !== null).map(async (x) => [x.key, await bridge.call(x.planned.request!.path, x.planned.request!.body)] as const)).then((entries) => {
      if (!cancelled) setReplies(Object.fromEntries(entries));
    });
    return () => {
      cancelled = true;
    };
  }, [ready, bridge, plans]);
  useReportProgress('solubility', engineBusy(bridge, status, plans.some((x) => x.planned.request !== null) && replies === null));
  const activePolymer = polymers.find((c) => c.id === polymerId) ?? polymers[0] ?? null;
  const activeKey = activePolymer ? `${activePolymer.id}|${choice}` : '';
  const planned = plans.find((x) => x.key === activeKey)?.planned ?? solubilityRequest(formulation, outcome, null, { kind: 'liquid' });
  const reply = replies?.[activeKey] ?? null;
  const { body, error } = replyBody(reply);
  const r = body as unknown as SolubilityReply | null;

  let content;
  const off = unavailable(bridge, status);
  if (off) content = off;
  else {
    content = (
      <>
        <div className="form-row-inline solubility-pickers">
          <label htmlFor="sol-polymer-view">聚合物成分</label>
          <select id="sol-polymer-view" value={activePolymer?.id ?? ''} disabled={polymers.length === 0} onChange={(e) => setPolymerId(e.target.value)}>
            {polymers.length === 0 && <option value="">（Solid 區沒有聚合物）</option>}
            {polymers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name || '（未命名）'}
              </option>
            ))}
          </select>
          <label htmlFor="sol-solvent-view">溶劑</label>
          <select id="sol-solvent-view" value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value={LIQUID_KEY}>配方的溶劑區（混合溶劑）</option>
            {choices.map((o) => (
              <option key={o.id} value={o.id}>
                {o.nameZh || o.nameEn}
              </option>
            ))}
          </select>
          <small>所有組合都已算好，切換不必重新分析。</small>
        </div>
        {planned.request === null ? (
          <p role="status">{plainText(planned.reason ?? '')}</p>
        ) : error ? (
          <p className="form-error" role="alert">{error}</p>
        ) : r === null ? (
          <p role="status">計算中…</p>
        ) : (
          <SolubilityResult r={r} polymerName={activePolymer?.name || '（未命名）'} />
        )}
      </>
    );
  }
  return <SubSection title="溶解性">{content}</SubSection>;
}

function qItem(key: string, label: string, q: Quantity, reason?: string): ResultItem {
  return quantityItem(key, label, q, reason && q.value === null ? { reason } : {}) as ResultItem;
}

/** 摘要卡的溶解性（任務 P8-10）：第一行「可溶（RED 0.78）」，R0 為預設值時附註；第二行「聚合物 ／ 溶劑」 */
export function solubilitySummary(r: Pick<SolubilityReply, 'judgement' | 'red' | 'r0Default' | 'solvent'>, polymerName: string): { value: string; sub: string } {
  const solvent = r.solvent.components.length > 1 ? '混合溶劑' : r.solvent.components[0]?.label ?? '溶劑';
  const base = r.judgement.overall.replace('（R0 為預設值）', '');
  const value = r.red.value !== null ? `${base}（RED ${r.red.value.toFixed(2)}${r.r0Default ? '；R0 為預設值' : ''}）` : r.judgement.overall;
  return { value, sub: `${polymerName} ／ ${solvent}` };
}

function SolubilityResult({ r, polymerName }: { r: SolubilityReply; polymerName: string }) {
  // 任務 P8-10：只看 RED；第一行結論（RED 數字），第二行聚合物與溶劑名稱
  usePublishSummary('solubility', solubilitySummary(r, polymerName));
  const poly = polymerSet(r.polymer.quantities);
  const sol: HspSet | null = r.solvent.hsp ?? null;
  const polyReasons = Array.from(new Set(Object.values(r.polymer.reasons)));
  const mixed = r.solvent.components.length > 1;
  const solventLabel = mixed ? '混合溶劑' : r.solvent.components[0]?.label ?? '溶劑';
  const hspText = (set: HspSet | { deltaD: number; deltaP: number; deltaH: number }, keys: readonly ('deltaD' | 'deltaP' | 'deltaH' | 'delta')[]) =>
    keys.map((k) => `${HSP_LABEL[k].trim()} ${set[k as keyof typeof set] === null || set[k as keyof typeof set] === undefined ? '—' : fmt(set[k as keyof typeof set] as number, 3)}`).join('、');
  // 名稱下的一行只寫缺什麼、能不能補；缺基團清單與完整原因放「來源與說明」
  const missingGroups = r.polymer.missing ?? [];
  const polyMissing = polyReasons.join('；') || (missingGroups.length ? '書與 SP2008 的基團表都缺此結構的部分基團' : '');
  const polyMissingDetail = [polyReasons.join('；'), missingGroups.length ? `缺基團：${missingGroups.map((m) => m.description).join('；')}` : ''].filter((x) => x !== '').join('；');
  const literature = r.tableMatch
    ? [
        `文獻 HSP 對照：書的聚合物表「${r.tableMatch.name}」${hspText(r.tableMatch, ['deltaD', 'deltaP', 'deltaH'])} MPa^0.5`,
        r.bookCenter.ra.value !== null ? `以文獻 HSP 計算的溶解度參數距離（Ra）：${fmt(r.bookCenter.ra.value, 4)} ${r.bookCenter.ra.unit}` : null,
        r.bookCenter.red.value !== null ? `以文獻 HSP 計算的相對距離（RED）：${fmt(r.bookCenter.red.value, 4)}` : null,
      ]
    : [];
  return (
    <>
      <ResultList
        label="溶解度參數"
        format={(v) => fmt(v, 3)}
        items={[
          ...(['deltaD', 'deltaP', 'deltaH', 'delta'] as const).map((k) => ({
            key: `poly-${k}`,
            label: `溶解度參數（HSP）— ${polymerName}：${HSP_NAME[k]}`,
            value: poly[k],
            unit: 'MPa^0.5',
            status: r.polymer.quantities[k].status,
            ...(poly[k] === null && polyMissing !== '' ? { reason: polyMissing } : {}),
            ...(r.polymer.quantities[k].uncertainty ? { pm: String(Number((r.polymer.quantities[k].uncertainty as { value: number }).value.toPrecision(3))) } : {}),
            method: r.polymer.method === 'sp2008' ? (/折射率/.test(r.polymer.quantities[k].source) && (k === 'deltaD' || k === 'delta') ? 'SP2008（δD 由折射率換算）' : 'SP2008 基團貢獻') : r.polymer.method === 'table7.8' ? '書的聚合物表（文獻值）' : r.polymer.method === 'tableA.2' ? 'Hansen 2007 聚合物表（文獻值）' : r.polymer.method === 'literature' ? '文獻值' : '書：HSP 基團貢獻',
            details: [
              r.polymer.quantities[k].source ? `來源：${r.polymer.quantities[k].source}` : null,
              hspMethodText(r.polymer.method),
              r.polymer.quantities[k].uncertainty ? `預估誤差 ±${Number((r.polymer.quantities[k].uncertainty as { value: number }).value.toPrecision(3))} MPa^0.5（${(r.polymer.quantities[k].uncertainty as { basis?: string }).basis ?? '檢驗平均誤差'}）` : null,
              r.polymer.methodNotes?.[k] ?? null,
              r.polymer.method === 'sp2008' && r.polymer.bookReasons ? `書的基團貢獻算不出：${r.polymer.bookReasons}` : null,
              poly[k] === null ? polyMissingDetail : null,
              ...(k === 'delta' ? literature : []),
            ],
          })),
          ...(['deltaD', 'deltaP', 'deltaH', 'delta'] as const).map((k) => ({
            key: `sol-${k}`,
            label: `溶解度參數（HSP）— ${solventLabel}：${HSP_NAME[k]}`,
            value: sol ? sol[k] : null,
            unit: 'MPa^0.5',
            status: sol ? (mixed ? '換算值' : r.solvent.components[0]?.hsp?.method === 'sp2008' ? '估算值' : '文獻值') : 'missing',
            ...(sol ? {} : { reason: r.solvent.reason ?? '溶劑的溶解度參數算不出' }),
            details: [
              mixed ? '各溶劑的值按體積分率加權' : r.solvent.components[0]?.hsp?.source ? `來源：${r.solvent.components[0].hsp.source}` : '出處：Hansen 溶解度參數手冊（2007），25 °C',
              ...r.solvent.components.filter((c) => c.hsp?.method === 'sp2008').map((c) => `${c.label}：不在溶劑資料表，HSP 用 Stefanis–Panayiotou（2008）基團貢獻估算`),
              mixed && r.solvent.status === 'ok' ? `體積分率：${r.solvent.components.map((c) => `${c.label} ${c.volumeFraction === undefined ? '—' : fmt(c.volumeFraction * 100, 3)}%`).join('、')}` : null,
            ],
          })),
        ]}
      />
      <ResultList
        label="溶解判斷"
        items={[
          qItem('ra', '溶解度參數距離（Ra）', r.ra, r.reasons.ra),
          { ...qItem('r0', '溶解球半徑（R0）', r.r0, r.reasons.r0), ...(r.r0Default ? { status: '預設值' } : {}) },
          { ...qItem('red', '相對距離（RED）', r.red, r.reasons.red), details: ['RED = Ra ÷ R0；小於 1 可溶、大於 1 不易溶', r.red.source ? `來源：${r.red.source}` : null] },
          { ...qItem('chi', `相互作用參數（χ，${fmt(r.temperatureK - 273.15, 4)} °C；參考）`, r.chi, r.reasons.chi), method: '參考，不參與判斷' },
        ]}
      />
      <div className="structure-notice" role="status">
        <p>
          <strong>判斷：{r.judgement.overall}</strong>（{plainText(r.judgement.rule ?? '只看相對距離 RED：小於 1 可溶，1 以上不易溶解')}）
        </p>
        <ul>
          {r.judgement.parts.map((p) => (
            <li key={p.basis}>{plainText(p.text)}</li>
          ))}
        </ul>
        <p>{plainText(r.judgement.note)}</p>
      </div>
      {(r.polymer.warnings ?? []).map((w) => (
        <small key={w} className="form-warning"> {plainText(w)}</small>
      ))}
    </>
  );
}
