// 右欄的「Liquid 體積比（vol%）」與「溶解性」卡片（任務 P8-1，PLAN 8.2、8.3）：呼叫桌面版的 Python 引擎。
// 沿用 ResultBlock 與既有表格樣式；純網頁沒有引擎：顯示「需要桌面版與引擎」。數值由引擎計算，這裡只顯示。
import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Component, Formulation, FormulationOutcome } from '../../core/formulation/types';
import { idFor } from '../../core/methods/catalog';
import { CARBOXYL_SOLUBILITY_NOTE, carboxylNoteApplies } from '../../core/polymer/acidSolubility';
import { hasCarboxylicAcidInWorker } from '../../worker/client';
import { plainText } from '../results/vocabulary';
import { getBridge, type EngineQuantity, type EngineReply, type EngineStatus } from './engineClient';
import { useBridgeStatus } from './useBridgeStatus';
import { liquidVolumeRequest, polymerHspRequest, solubilityPolymers, solubilityRequest, solventScreenRequest, type SolventChoice } from './solventRequests';
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import { componentCols, mainCell, type DetailEntry, type FormulaEntry, type ResultsBundle } from '../results/layout';
import { sig } from '../results/numberFormat';
import { useReportProgress } from '../results/progress';

export function fmt(v: number, digits = 4): string {
  return String(Number(v.toPrecision(digits)));
}

export function useEngineStatus(): { bridge: ReturnType<typeof getBridge>; status: EngineStatus | null; retry: () => void } {
  return useBridgeStatus();
}

/** 引擎無法使用時的說明；可以使用（ready）回傳 null */
export function unavailable(bridge: ReturnType<typeof getBridge>, status: EngineStatus | null) {
  if (!bridge) return <p role="status">需要桌面版的計算程式</p>;
  if (status !== null && status.state === 'preparing') return <p role="status">首次啟動，正在準備計算環境…</p>;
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
  if (status === null || status.state === 'starting' || status.state === 'preparing') return true;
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

/** Liquid 體積比（任務 P8-16）：各溶劑放成分明細「溶劑與溶解」，配方物性寫一列「MEK 100 %」 */
export function LiquidVolumePublisher({ formulation, outcome }: Props) {
  const { bridge, status } = useEngineStatus();
  const planned = useMemo(() => liquidVolumeRequest(formulation, outcome), [formulation, outcome]);
  const ready = status?.state === 'ready';
  const { reply, busy } = useEngineReply(planned.request, ready);
  useReportProgress('liquid-volume', engineBusy(bridge, status, planned.request !== null && (busy || reply === null)));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (planned.request === null) return null;
    if (reply === null || busy) return null;
    const { body, error } = replyBody(reply);
    if (error) return { formula: [{ place: 'liquid-vol', item: { key: 'liquid-vol', label: 'Liquid 體積比', value: null, status: 'missing', reason: error } }] };
    const rows = (body?.components as LiquidRowReply[] | undefined) ?? [];
    const cols = componentCols(formulation);
    const how = '方法：質量 ÷ 密度的體積加成（理想混合，無過量體積）；密度取成分上填的值（含從溶劑資料表帶入的），沒有時依結構對應溶劑資料表（最接近 25 °C 的一列）';
    const items = rows.map((r, i) => {
      const id = formulation.liquid.components[i]?.id ?? '';
      const item: ResultItem = {
        key: `vol-${id}`,
        label: `Liquid 體積比（vol%）— ${r.name}`,
        value: r.volPct.value,
        unit: '%',
        status: r.volPct.value === null ? 'missing' : '換算值',
        ...(r.volPct.value === null ? {} : { methodId: 'solvent.liquid_volume' }),
        ...(r.volPct.value === null && r.volPct.reason ? { reason: r.volPct.reason } : {}),
        details: [how, r.density ? `密度 ${sig(r.density.value, 4)} g/cm³（${r.density.basis === 'user' ? '使用者輸入' : '溶劑資料表'}${r.density.temperatureC === null ? '' : `，${r.density.temperatureC} °C`}；${r.density.source}）` : `密度：${r.densityReason ?? '—'}`, r.volPct.value !== null ? r.volPct.reason : null],
      };
      return { id, item, r };
    });
    const detail = items.map((x) => mainCell('solvent', cols, x.id, 'Liquid 體積比（vol%）', 5, x.item)).filter((x): x is DetailEntry => x !== null);
    const allOk = items.length > 0 && items.every((x) => x.r.volPct.value !== null);
    const formula: FormulaEntry[] = [
      {
        place: 'liquid-vol',
        item: {
          key: 'liquid-vol',
          label: 'Liquid 體積比',
          value: allOk ? items.map((x) => `${x.r.name} ${sig(x.r.volPct.value as number, 3, true)} %`).join('；') : null,
          status: allOk ? '換算值' : 'missing',
          ...(allOk ? { methodId: 'solvent.liquid_volume' } : {}),
          ...(allOk ? {} : { reason: items.find((x) => x.r.volPct.value === null)?.r.volPct.reason ?? '缺密度' }),
          details: [how, ...items.map((x) => x.item.details?.[1] ?? null)],
        },
      },
    ];
    return { formula, detail };
  }, [planned, reply, busy, formulation]);
  usePublishResults('liquid-volume', bundle);
  return null;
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
  polymer: { status: string; quantities: Record<'deltaD' | 'deltaP' | 'deltaH' | 'delta', Quantity>; reasons: Record<string, string>; warnings?: string[]; groups?: { name: string }[]; missing?: { description: string }[]; volume?: { value: number; basis: string } | null; method?: string; methodId?: string; methodNotes?: Record<string, string>; bookReasons?: string };
  r0Default?: boolean;
  solvent: { status: string; components: { label: string; solventId?: string | null; volumeFraction?: number; density?: { value: number; source: string; temperatureC: number | null; basis: string }; hsp?: { method?: string; methodId?: string; source?: string } }[]; hsp?: { deltaD: number; deltaP: number; deltaH: number; delta: number }; molarVolume?: number; reason?: string };
  ra: Quantity;
  r0: Quantity;
  red: Quantity;
  chi: Quantity;
  bookCenter: { ra: Quantity; red: Quantity };
  bookDistance: Quantity;
  tableMatch: { name: string; deltaD: number; deltaP: number; deltaH: number } | null;
  judgement: { overall: string; parts: { basis: string; text: string }[]; note: string; rule?: string; advice?: string };
  reasons: Record<string, string>;
  notes: string[];
  temperatureK: number;
}

const HSP_NAME = { deltaD: '分散 δD', deltaP: '極性 δP', deltaH: '氫鍵 δH', delta: '總和 δ' } as const;

/** 任務 P8-8：聚合物 HSP 用了哪個方法 */
/** 任務 P8-9（D77）：小分子 文獻值 ＞ SP2008；聚合物 書 Table 7.8 ＞ 書的 Hoftyzer–Van Krevelen ＞ SP2008；共聚物（任務 P8-30）各單元分別算再依體積分率合併 */
export function hspMethodText(method: string | undefined): string {
  if (method === 'sp2008') return '方法：Stefanis–Panayiotou（2008）基團貢獻（書的方法算不出或只算出部分分量）';
  if (method === 'table7.8') return '方法：書 Table 7.8 的聚合物 HSP（文獻值）';
  if (method === 'tableA.2') return '方法：Hansen 2007 Table A.2 的聚合物 HSP（文獻值）';
  if (method === 'literature') return '方法：文獻值';
  if (method === 'copolymerUnits') return '方法：共聚物各單元分別算，再依體積分率線性合併（各單元的值與方法見各分量的說明）';
  return '方法：基團貢獻（Hoftyzer–Van Krevelen）';
}

function polymerSet(q: SolubilityReply['polymer']['quantities']): HspSet {
  return { deltaD: q.deltaD.value, deltaP: q.deltaP.value, deltaH: q.deltaH.value, delta: q.delta.value };
}


const LIQUID_KEY = '__liquid__';

/** 摘要卡的溶解性（任務 P8-10）：第一行「可能可溶（參考）（RED 0.78）」，R0 為預設值時附註；第二行「聚合物 ／ 溶劑」 */
export function solubilitySummary(r: Pick<SolubilityReply, 'judgement' | 'red' | 'r0Default' | 'solvent'>, polymerName: string): { value: string; sub: string } {
  const solvent = r.solvent.components.length > 1 ? '混合溶劑' : r.solvent.components[0]?.label ?? '溶劑';
  const base = r.judgement.overall.replace('（R0 為預設值）', '');
  const value = r.red.value !== null ? `${base}（RED ${r.red.value.toFixed(2)}${r.r0Default ? '；R0 為預設值' : ''}）` : r.judgement.overall;
  return { value, sub: `${polymerName} ／ ${solvent}` };
}


/** 任務 P8-40：HSP 三個參數分開列（成分明細各一列）；任務 P8-52：δH 之後加「總和 δ」一列；出處放點開的說明 */
const HSP_PARTS = [
  { k: 'deltaD', row: HSP_NAME.deltaD, order: 10, suffix: '' },
  { k: 'deltaP', row: HSP_NAME.deltaP, order: 11, suffix: '-p' },
  { k: 'deltaH', row: HSP_NAME.deltaH, order: 12, suffix: '-h' },
  { k: 'delta', row: HSP_NAME.delta, order: 13, suffix: '-t' },
] as const;
const HSP_UNIT = 'MPa^½';

/** 配方物性「溶解性」下方的小字：「樹脂 δD／δP／δH a／b／c；溶劑 a／b／c」（溶劑為混合溶劑時用混合後的值） */
export function hspSubText(resin: { deltaD: number | null; deltaP: number | null; deltaH: number | null } | null, solvent: { deltaD: number; deltaP: number; deltaH: number } | null): string {
  const cell = (s: { deltaD: number | null; deltaP: number | null; deltaH: number | null } | null) => (s === null ? '—' : [s.deltaD, s.deltaP, s.deltaH].map((v) => (v === null ? '—' : sig(v))).join('／'));
  return `樹脂 δD／δP／δH ${cell(resin)}；溶劑 ${cell(solvent)}`;
}

/** 溶解性一格：「可能可溶（參考）（RED 0.71）」；說明放 Ra、R0、RED、χ 與判斷依據 */
export function judgementItem(key: string, label: string, r: SolubilityReply, polymerId?: string, polymerHasAcid = false): ResultItem {
  const s = solubilitySummary(r, '');
  // 任務 P8-33：含羧酸的聚合物遇到強氫鍵受體溶劑（NMP、DMAc、DMF、DMSO，雙溶劑任一個）時加註；只加文字，數值與判定不變
  const carboxylNote = carboxylNoteApplies(polymerHasAcid, r.solvent.components.map((c) => c.solventId));
  const ok = r.red.value !== null;
  const lit = r.tableMatch
    ? [
        `文獻 HSP 對照：書的聚合物表「${r.tableMatch.name}」δD ${sig(r.tableMatch.deltaD)}、δP ${sig(r.tableMatch.deltaP)}、δH ${sig(r.tableMatch.deltaH)} MPa^0.5`,
        r.bookCenter.ra.value !== null ? `以文獻 HSP 計算的 Ra：${sig(r.bookCenter.ra.value)} ${r.bookCenter.ra.unit}` : null,
        r.bookCenter.red.value !== null ? `以文獻 HSP 計算的 RED：${sig(r.bookCenter.red.value)}` : null,
      ]
    : [];
  const q = (name: string, x: Quantity, reason?: string) => `${name}：${x.value === null ? `缺值（${plainText(reason ?? '—')}）` : `${sig(x.value)}${x.unit ? ` ${x.unit}` : ''}`}`;
  return {
    key,
    label,
    value: ok ? s.value : null,
    status: ok ? (r.r0Default ? '預設值' : '估算值') : 'missing',
    ...(ok ? { methodId: 'solubility.hansen' } : {}),
    ...(ok ? {} : { reason: r.reasons.red ?? r.judgement.overall }),
    // 任務 P8-31：優化頁的建議規則（A2、A3）讀這些數值，不從顯示用的文字猜
    meta: { red: r.red.value, r0Default: r.r0Default === true, polymerId: polymerId ?? null, ...(carboxylNote ? { carboxylNote: true } : {}) },
    details: [
      `判斷：${r.judgement.overall}（${plainText(r.judgement.rule ?? '只看相對距離 RED：小於 1 可能可溶，1 以上可能不易溶解')}）`,
      ...r.judgement.parts.map((p) => plainText(p.text)),
      ...(carboxylNote ? [CARBOXYL_SOLUBILITY_NOTE] : []),
      q('溶解度參數距離（Ra）', r.ra, r.reasons.ra),
      `${q('溶解球半徑（R0）', r.r0, r.reasons.r0)}${r.r0Default ? '（預設值，非材料值）' : ''}`,
      `${q('相對距離（RED）', r.red, r.reasons.red)}；RED = Ra ÷ R0，小於 1 可能可溶、1 以上可能不易溶解`,
      `${q(`相互作用參數（χ，${sig(r.temperatureK - 273.15)} °C；參考，不參與判斷）`, r.chi, r.reasons.chi)}`,
      r.solvent.components.length > 1 && r.solvent.status === 'ok' ? `混合溶劑的體積分率：${r.solvent.components.map((c) => `${c.label} ${c.volumeFraction === undefined ? '—' : sig(c.volumeFraction * 100)}%`).join('、')}（各溶劑的 HSP 按體積分率加權）` : null,
      ...lit,
      plainText(r.judgement.note),
      ...(r.judgement.advice ? [plainText(r.judgement.advice)] : []),
      ...(r.polymer.warnings ?? []).map((w) => plainText(w)),
      ...r.notes,
    ],
  };
}

/** 一個分量的 ± 數字（不含單位；沒有 ± 回傳 undefined） */
const pmOf = (x: Quantity): string | undefined => {
  const u = x.uncertainty as { value: number } | null | undefined;
  return u && Number.isFinite(u.value) && u.value > 0 ? String(Number(u.value.toPrecision(3))) : undefined;
};

/** 聚合物 HSP（任務 P8-17：用 /hsp 的回覆，不論有沒有溶劑）。任務 P8-40：δD、δP、δH 各一格（單位 MPa^½，各自附 ±）；總和 δ、出處在說明裡 */
export function polymerHspItems(key: string, name: string, r: Pick<SolubilityReply, 'polymer'>, hasCarboxylicAcid = false): ResultItem[] {
  const poly = polymerSet(r.polymer.quantities);
  const complete = poly.deltaD !== null && poly.deltaP !== null && poly.deltaH !== null;
  const reasons = Array.from(new Set(Object.values(r.polymer.reasons)));
  const missing = r.polymer.missing ?? [];
  // 任務 P8-31：優化頁讀的結構化數值（三格相同，不變）
  const meta = { hasPm: (['deltaD', 'deltaP', 'deltaH'] as const).every((k) => !!r.polymer.quantities[k].uncertainty), ...(hasCarboxylicAcid ? { hasCarboxylicAcid: true } : {}), ...(complete ? { deltaD: poly.deltaD as number, deltaP: poly.deltaP as number, deltaH: poly.deltaH as number } : {}) };
  const methodId = r.polymer.methodId ?? idFor('hsp', r.polymer.method ?? '', 'polymer');
  const detailLines = [
    hspMethodText(r.polymer.method),
    ...(['deltaD', 'deltaP', 'deltaH', 'delta'] as const).map((k) => {
      const x = r.polymer.quantities[k];
      const u = x.uncertainty as { value: number; basis?: string } | null | undefined;
      return `${HSP_NAME[k]}：${x.value === null ? '缺值' : `${sig(x.value)}${u ? ` ± ${sig(u.value, 2)}` : ''} ${HSP_UNIT}`}${x.source ? `（來源：${x.source}）` : ''}${u?.basis ? `；± 的來源：${u.basis}` : ''}${r.polymer.methodNotes?.[k] ? `；${r.polymer.methodNotes[k]}` : ''}`;
    }),
    r.polymer.method === 'sp2008' && r.polymer.bookReasons ? `書的基團貢獻算不出：${r.polymer.bookReasons}` : null,
    missing.length ? `缺基團：${missing.map((m) => m.description).join('；')}` : null,
  ];
  return HSP_PARTS.map((part) => {
    const x = r.polymer.quantities[part.k];
    const ok = x.value !== null;
    const pm = pmOf(x);
    return {
      key: `${key}${part.suffix}`,
      label: `${part.row}— ${name}`,
      value: ok ? x.value : null,
      unit: HSP_UNIT,
      status: ok ? x.status : 'missing',
      ...(ok ? {} : { reason: r.polymer.reasons[part.k] ?? (reasons.join('；') || '書與 SP2008 的基團表都缺此結構的部分基團') }),
      ...(ok && methodId ? { methodId } : {}),
      ...(ok && pm !== undefined ? { pm } : {}),
      meta,
      details: detailLines,
    };
  });
}

/** 溶劑 HSP（單一溶劑的請求）：δD、δP、δH 各一格（任務 P8-40）；總和 δ 與出處在說明裡 */
function solventHspItems(key: string, name: string, r: SolubilityReply): ResultItem[] {
  const sol = r.solvent.hsp ?? null;
  const c = r.solvent.components[0];
  return HSP_PARTS.map((part) => ({
    key: `${key}${part.suffix}`,
    label: `${part.row}— ${name}`,
    value: sol ? sol[part.k] : null,
    unit: HSP_UNIT,
    status: sol ? (c?.hsp?.method === 'sp2008' ? '估算值' : '文獻值') : 'missing',
    ...(sol ? {} : { reason: r.solvent.reason ?? '溶劑的溶解度參數算不出' }),
    ...(sol ? { methodId: c?.hsp?.methodId ?? idFor('hsp', c?.hsp?.method ?? 'literature', 'small') } : {}),
    details: [
      c?.hsp?.source ? `來源：${c.hsp.source}` : '出處：Hansen 溶解度參數手冊（2007），25 °C',
      c?.hsp?.method === 'sp2008' ? `${c.label}：不在溶劑資料表，HSP 用 Stefanis–Panayiotou（2008）基團貢獻估算` : null,
    ],
  }));
}

/**
 * 溶解性（任務 P8-16）：分析時把所有「聚合物 × 溶劑」組合都算好（配方溶劑區的每一種＋混合溶劑）。
 * 配方物性：配方本身的溶液（聚合物 × 混合溶劑）；成分明細：各成分的 HSP 與溶解性矩陣（列是聚合物，欄是各溶劑與混合溶劑）。
 */
export function SolubilityPublisher({ formulation, outcome }: Props) {
  const { bridge, status } = useEngineStatus();
  const polymers = useMemo(() => solubilityPolymers(formulation), [formulation]);
  const liquids = useMemo(() => formulation.liquid.components.filter((c) => c.canonicalSmiles.trim() !== ''), [formulation]);
  const choices = useMemo(() => {
    const single = liquids.map((c) => ({ key: c.id, label: c.name.trim() || '（未命名）', choice: { kind: 'component', id: c.id } as SolventChoice, order: 0 }));
    return liquids.length > 1 ? [...single, { key: LIQUID_KEY, label: '混合溶劑', choice: { kind: 'liquid' } as SolventChoice, order: 0 }] : single;
  }, [liquids]);
  const ready = status?.state === 'ready';
  const plans = useMemo(() => polymers.flatMap((p) => choices.map((c) => ({ p, c, key: `${p.id}|${c.key}`, planned: solubilityRequest(formulation, outcome, p.id, c.choice) }))), [polymers, choices, formulation, outcome]);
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
  // 任務 P8-17：聚合物 HSP 不論有沒有溶劑都算（/hsp），溶劑篩選用這份 HSP
  const [hspReplies, setHspReplies] = useState<Record<string, EngineReply> | null>(null);
  useEffect(() => {
    if (!ready || !bridge) return;
    let cancelled = false;
    setHspReplies(null);
    void Promise.all(polymers.map(async (p) => { const r = polymerHspRequest(p); return [p.id, await bridge.call(r.path, r.body)] as const; })).then((entries) => {
      if (!cancelled) setHspReplies(Object.fromEntries(entries));
    });
    return () => {
      cancelled = true;
    };
  }, [ready, bridge, polymers]);
  // 任務 P8-33：各聚合物的重複單元有沒有羧酸基（化學 Worker 的 RDKit 判斷結構；只用於加註文字）
  const [acidFlags, setAcidFlags] = useState<Record<string, boolean> | null>(null);
  useEffect(() => {
    let cancelled = false;
    setAcidFlags(null);
    void Promise.all(
      polymers.map(async (p) => [p.id, (await hasCarboxylicAcidInWorker([p.canonicalSmiles, ...(p.polymer?.units ?? []).map((u) => u.smiles)])) === true] as const),
    ).then((entries) => {
      if (!cancelled) setAcidFlags(Object.fromEntries(entries));
    });
    return () => {
      cancelled = true;
    };
  }, [polymers]);
  useReportProgress('solubility', engineBusy(bridge, status, (plans.some((x) => x.planned.request !== null) && replies === null) || (polymers.length > 0 && (hspReplies === null || acidFlags === null))));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (replies === null || hspReplies === null || acidFlags === null) return null;
    const cols = componentCols(formulation);
    const formula: FormulaEntry[] = [];
    const detail: DetailEntry[] = [];
    for (const p of polymers) {
      const name = p.name.trim() || '（未命名）';
      const { body, error } = replyBody(hspReplies[p.id] ?? null);
      const items: ResultItem[] = body
        ? polymerHspItems(`hsp-${p.id}`, name, { polymer: body as unknown as SolubilityReply['polymer'] }, acidFlags[p.id] === true)
        : HSP_PARTS.map((part) => ({ key: `hsp-${p.id}${part.suffix}`, label: `${part.row}— ${name}`, value: null, status: 'missing', reason: plainText(error ?? '算不出') }));
      HSP_PARTS.forEach((part, i) => {
        const e = mainCell('solvent', cols, p.id, part.row, part.order, items[i]);
        if (e) detail.push(e);
      });
    }
    const solventHspDone = new Set<string>();
    plans.forEach((x) => {
      const name = x.p.name.trim() || '（未命名）';
      const { body, error } = replyBody(replies[x.key] ?? null);
      const r = body as unknown as SolubilityReply | null;
      const mixture = x.c.key === LIQUID_KEY || liquids.length === 1;
      if (!r) {
        const item: ResultItem = { key: `sol-${x.key}`, label: `溶解性— ${name}／${x.c.label}`, value: null, status: 'missing', reason: plainText(error ?? x.planned.reason ?? '算不出') };
        detail.push({ group: 'solvent', table: 'solubility', tableTitle: '溶解性（列是聚合物、欄是溶劑）', tableOrder: 10, row: name, rowOrder: polymers.indexOf(x.p), col: x.c.key, colLabel: x.c.label, colOrder: choices.indexOf(x.c), item });
        if (mixture) formula.push({ place: 'solubility', sub: polymers.indexOf(x.p), item: { ...item, key: `sol-f-${x.p.id}`, label: polymers.length > 1 ? `溶解性— ${name}` : '溶解性' } });
        return;
      }
      const item = judgementItem(`sol-${x.key}`, `溶解性— ${name}／${x.c.label}`, r, x.p.id, acidFlags[x.p.id] === true);
      detail.push({ group: 'solvent', table: 'solubility', tableTitle: '溶解性（列是聚合物、欄是溶劑）', tableOrder: 10, row: name, rowOrder: polymers.indexOf(x.p), col: x.c.key, colLabel: x.c.label, colOrder: choices.indexOf(x.c), item });
      // 任務 P8-40：溶解性下方的小字（樹脂與溶劑的 δD／δP／δH；混合溶劑用混合後的值）
      const q = r.polymer.quantities;
      const sub = hspSubText({ deltaD: q.deltaD.value, deltaP: q.deltaP.value, deltaH: q.deltaH.value }, r.solvent.hsp ?? null);
      if (mixture) formula.push({ place: 'solubility', sub: polymers.indexOf(x.p), item: { ...item, key: `sol-f-${x.p.id}`, label: polymers.length > 1 ? `溶解性— ${name}` : '溶解性', subText: sub } });
      if (x.c.choice.kind === 'component' && !solventHspDone.has(x.c.key)) {
        solventHspDone.add(x.c.key);
        const sItems = solventHspItems(`hsp-${x.c.key}`, x.c.label, r);
        HSP_PARTS.forEach((part, i) => {
          const e = mainCell('solvent', cols, x.c.key, part.row, part.order, sItems[i]);
          if (e) detail.push(e);
        });
      }
    });
    return { formula, detail };
  }, [replies, hspReplies, acidFlags, plans, formulation, polymers, choices, liquids]);
  usePublishResults('solubility', bundle);
  return null;
}
