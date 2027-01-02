// 「溶劑與溶解」的黏度與表面張力、潤濕（任務 P8-2；任務 P8-16 改為交給結果頁版面）：呼叫桌面版的計算引擎。
// 任務 P8-16：不再讓使用者選成分或溫度——分析時把所有「聚合物 × 液體」組合都算好，溶液物性一律 25 °C；
// 配方物性只顯示「配方本身的溶液」那一組，其餘放成分明細。配方沒有 Liquid 成分時，潤濕類結果不顯示（不再預設取書的液體表）。
// 數值由引擎計算，這裡只整理；濃度 c 由配方用量換算（solutionConcentration）。
import { useEffect, useMemo, useState } from 'react';
import type { Component, Formulation } from '../../core/formulation/types';
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import { componentCols, mainCell, type DetailEntry, type FormulaEntry, type ResultsBundle } from '../results/layout';
import { sig } from '../results/numberFormat';
import { useReportProgress } from '../results/progress';
import { plainText } from '../results/vocabulary';
import type { EngineQuantity, EngineReply } from './engineClient';
import { engineBusy, replyBody, useEngineStatus } from './SolventBlocks';
import { liquidComponents, polymerMolarMass, solutionConcentration, surfaceGradientRequest, surfacePolymers, surfaceTensionRequest, viscosityRequest, wettingRequest, SOLUTION_TEMPERATURE_C } from './viscositySurfaceRequests';
import type { EngineRequest } from './propertyRequests';

type Quantity = EngineQuantity & { reason?: string; note?: string; temperatureC?: number | null };

/** 引擎的量 → 一格（缺值寫原因；說明放來源、± 的來源與補充） */
function qItem(key: string, label: string, q: Quantity | null | undefined, details: (string | null | undefined)[] = [], optional = false, methodId?: string): ResultItem | null {
  if (!q) return null;
  const missing = q.value === null;
  return {
    key,
    label,
    value: missing ? null : (q.value as number),
    unit: q.unit,
    status: q.status,
    ...(missing && q.reason ? { reason: q.reason } : {}),
    ...(optional ? { optional: true } : {}),
    ...(!missing && (methodId ?? q.methodId) ? { methodId: methodId ?? q.methodId } : {}),
    ...(!missing && q.uncertainty ? { pm: String(Number(q.uncertainty.value.toPrecision(3))) } : {}),
    details: [q.source && q.source !== '—' ? `來源：${q.source}` : null, !missing ? q.note : null, !missing && q.uncertainty?.basis ? `預估誤差 ±${Number(q.uncertainty.value.toPrecision(3))}（${q.uncertainty.basis}）` : null, ...details],
  };
}

/** 一批請求（鍵 → 請求）一次送出；內容不變不重送 */
export function useEngineBatch(requests: Record<string, EngineRequest | null>, ready: boolean): Record<string, EngineReply> | null {
  const key = JSON.stringify(requests);
  const { bridge } = useEngineStatus();
  const [state, setState] = useState<{ key: string; replies: Record<string, EngineReply> } | null>(null);
  useEffect(() => {
    if (!ready || !bridge) return;
    let cancelled = false;
    const list = Object.entries(requests).filter((e): e is [string, EngineRequest] => e[1] !== null);
    void Promise.all(list.map(async ([k, r]) => [k, await bridge.call(r.path, r.body)] as const)).then((entries) => {
      if (!cancelled) setState({ key, replies: Object.fromEntries(entries) });
    });
    return () => {
      cancelled = true;
    };
    // key 代表 requests 的內容
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, bridge, key]);
  return state && state.key === key ? state.replies : null;
}

const nameOf = (c: { name: string }) => (c.name.trim() === '' ? '（未命名）' : c.name);

// ---------- 黏度 ----------

interface SolventReply {
  name: string;
  tableValue: Quantity;
  atTemperature: Quantity & { method?: string };
  andrade: { energyKjMol: Quantity; B: Quantity } | null;
  warnings: string[];
  /** 任務 P8-41：含（甲基）丙烯酸酯的液體成分不算「純溶劑」 */
  acrylate?: boolean;
}

interface ThetaReply {
  status: string;
  quantities: { kTheta: Quantity; etaTheta: Quantity };
  method?: string;
  bookMissing?: { description: string }[];
  reasons: Record<string, string>;
  missing: { description: string }[];
  notes?: string[];
}

interface PolymerViscosityReply {
  theta: ThetaReply;
  markHouwink: { quantity: Quantity; warnings: string[] };
  stockmayerFixman: { quantity: Quantity };
  concentrated: { quantity: Quantity; relation: string; warnings: string[] };
}

/** 任務 P8-36：溶液黏度（引擎的 solution）；缺值時 viscosity.value 為 null、reason 寫明原因 */
interface LiquidPartReply {
  name: string;
  zone: 'liquid' | 'solid';
  moleFraction: number;
  viscosityMPas: number;
  method?: string | null;
  source?: string | null;
  factor: number;
}

interface SolutionReply {
  /** ok／missing／none（Liquid 區只有溶劑、Solid 區沒有成分：不顯示溶液黏度） */
  status: string;
  reason: string | null;
  viscosity: Quantity & { low?: number; high?: number; factor?: number };
  x?: number | null;
  phi?: number | null;
  etaS?: number;
  etaSBasis?: string;
  /** 任務 P8-41：液體混合物的黏度與各成分（莫耳分率、黏度、來源、誤差倍數）；hasRemainingSolids＝有「其餘固體」 */
  etaLiquid?: number;
  liquidParts?: LiquidPartReply[];
  hasRemainingSolids?: boolean;
  warnings?: string[];
  components?: { name: string; kind: 'polymer' | 'solid'; concentration: number; density: number; molarMass?: number; kTheta?: number; kThetaMethod?: string; a?: number; intrinsic: number; basis: string; solubility?: string }[];
}

interface ViscosityReply {
  solution?: SolutionReply;
  solvents?: SolventReply[];
  /** 任務 P8-25：Grunberg–Nissan 混合黏度（兩種以上溶劑） */
  mixture?: { viscosity: Quantity; reason: string | null; fractions: { name: string; moleFraction: number; viscosityMPas: number }[] };
  polymer?: PolymerViscosityReply;
}

interface ViscosityProps {
  formulation: Formulation;
  mnById: Record<string, number | undefined>;
  /** 各成分的質量（g）：沒有完整質量時為 null（c 算不出）；密度（g/cm³）：物性還沒算完時為 null */
  masses: Record<string, number | null> | null;
  densities: Record<string, number | null> | null;
  /** 任務 P8-25：Liquid 各成分的質量（g）；缺用量的成分為 null（混合黏度缺值並寫明） */
  liquidMasses?: Record<string, number | null>;
}

const TEMP_NOTE = `溶液物性一律以 ${SOLUTION_TEMPERATURE_C} °C 計算`;

/** 兩位有效數字（任務 P8-36：溶液黏度的主值與範圍） */
const sig2 = (v: number) => Number(v.toPrecision(2));

const VISCOSITY_METHOD_WORDS: Readonly<Record<string, string>> = {
  literature: '溶劑資料表的文獻值',
  andrade: '使用者填的 Andrade 參數',
  monomer_table: '單體文獻表的文獻值',
  monomer_fit: '單體黏度校準式（估算）',
  joback: 'Joback 估算',
  joback_anchor: '文獻值換算（Joback 溫度係數）',
};

/**
 * 任務 P8-36、P8-41：溶液黏度一列（配方物性，最顯眼）。主值與範圍都取兩位有效數字；誤差是倍數（算值 ÷ F 到 × F），不是 ±。
 * 缺值（成分缺用量或密度、聚合物沒有分子量、液體成分缺黏度）寫明原因；說明列出液體混合物各成分的莫耳分率、黏度與來源，
 * 以及 x、φ 與每個「其餘固體」的 c、[η]。
 */
export function solutionItem(s: SolutionReply): ResultItem {
  const q = s.viscosity;
  const base = { key: 'fvisc-solution', label: `溶液黏度（${SOLUTION_TEMPERATURE_C} °C）`, headline: true as const };
  if (q.value === null || q.value === undefined) return { ...base, value: null, unit: q.unit, status: 'missing', reason: plainText(s.reason ?? q.reason ?? '算不出') };
  const liquid = (s.liquidParts ?? []).map(
    (p) => `${p.name}（${p.zone === 'solid' ? 'Solid 區' : 'Liquid 區'}）：莫耳分率 ${sig(p.moleFraction)}，黏度 ${sig(p.viscosityMPas)} mPa·s（${(p.method && VISCOSITY_METHOD_WORDS[p.method]) || '文獻值'}；誤差倍數 ${sig(p.factor)}）${p.source ? `；來源：${p.source}` : ''}`,
  );
  const comp = (s.components ?? []).map((c) =>
    c.kind === 'polymer'
      ? `${c.name}：c = ${sig(c.concentration)} g/cm³，[η] = ${sig(c.intrinsic)} cm³/g（${c.basis}${c.kTheta !== undefined ? `；KΘ = ${sig(c.kTheta)}` : ''}${c.molarMass !== undefined ? `；M = ${sig(c.molarMass)}` : ''}）${c.solubility ? `；溶解性：${plainText(c.solubility)}` : ''}`
      : `${c.name}：c = ${sig(c.concentration)} g/cm³，[η] = ${sig(c.intrinsic)} cm³/g（${c.basis}）`,
  );
  return {
    ...base,
    value: sig2(q.value),
    unit: q.unit,
    status: q.status,
    ...(q.low !== undefined && q.high !== undefined ? { approx: `${sig2(q.low)} – ${sig2(q.high)}` } : {}),
    ...(q.factor !== undefined ? { approxFactor: sig(q.factor, 3) } : {}),
    ...(q.methodId ? { methodId: q.methodId } : {}),
    details: [
      s.etaLiquid !== undefined ? `液體混合物黏度 η液 = ${sig(s.etaLiquid)} mPa·s（${s.etaSBasis ?? ''}；交互作用參數 Gij ＝ 0）${s.hasRemainingSolids ? '，作為其餘固體公式的 ηs' : '；沒有其餘固體，溶液黏度就是 η液'}` : s.etaS !== undefined ? `溶劑黏度 ηs = ${sig(s.etaS)} mPa·s（${s.etaSBasis ?? ''}）` : null,
      ...liquid,
      typeof s.x === 'number' && typeof s.phi === 'number' ? `其餘固體：x = Σ c·[η] = ${sig(s.x)}；固體體積分率 φ = ${sig(s.phi)}` : null,
      ...comp,
      ...(s.warnings ?? []).map((w) => plainText(w)),
      '只用結構、分子量、固含量與溶劑，不需要材料常數；分子量取成分的 Mw，沒有才用 Mn',
      '單體放 Solid 區或 Liquid 區，結果都一樣（液態單體當液體混合）',
      TEMP_NOTE,
    ],
  };
}

export function ViscosityPublisher({ formulation, mnById, masses, densities, liquidMasses }: ViscosityProps) {
  const { bridge, status } = useEngineStatus();
  const ready = status?.state === 'ready';
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const liquids = useMemo(() => liquidComponents(formulation), [formulation]);
  // 任務 P8-36：溶液黏度要每個成分的質量與密度（配方有完整質量時等密度算好再送）；沒有完整質量就直接送，引擎回缺用量的原因
  const waitC = masses !== null && densities === null;
  const conc = useMemo(() => Object.fromEntries(polymers.map((p) => [p.id, masses && densities ? solutionConcentration(p.id, masses, densities) : null])), [polymers, masses, densities]);
  const requests = useMemo(() => {
    if (waitC) return {};
    const out: Record<string, EngineRequest | null> = {};
    const ids = polymers.length > 0 ? polymers.map((p) => p.id) : [null];
    // 溶液黏度整個配方只有一個值：只在第一份請求帶全部固體成分
    ids.forEach((id, i) => {
      out[id ?? '__none__'] = viscosityRequest(formulation, { polymerId: id, mnById, concentration: id ? conc[id] ?? null : null, liquidMasses, ...(i === 0 ? { solution: { masses, densities } } : {}) }).request;
    });
    return out;
  }, [waitC, polymers, formulation, mnById, conc, liquidMasses, masses, densities]);
  const replies = useEngineBatch(requests, ready && !waitC);
  const any = Object.values(requests).some((r) => r !== null);
  useReportProgress('viscosity', engineBusy(bridge, status, waitC || (any && replies === null)));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (replies === null || !any) return null;
    const cols = componentCols(formulation);
    const detail: DetailEntry[] = [];
    const formula: FormulaEntry[] = [];
    const push = (e: DetailEntry | null) => e && detail.push(e);
    let solventsDone = false;
    for (const [key, reply] of Object.entries(replies)) {
      const { body, error } = replyBody(reply);
      const r = body as unknown as ViscosityReply | null;
      if (!r) {
        if (error) formula.push({ place: 'solution-viscosity', item: { key: `visc-err-${key}`, label: '溶液黏度（25 °C）', value: null, status: 'missing', reason: error } });
        continue;
      }
      if (r.solution && r.solution.status !== 'none') formula.push({ place: 'solution-viscosity', item: solutionItem(r.solution) });
      if (!solventsDone && r.solvents) {
        solventsDone = true;
        // 任務 P8-25：每種溶劑的黏度（25 °C）放成分明細；配方物性一列：只有一種溶劑顯示它的值，多種顯示混合黏度（Grunberg–Nissan）
        const itemAt: (ResultItem | null)[] = [];
        r.solvents.forEach((s, i) => {
          const c = liquids[i];
          if (!c) return;
          const q = s.atTemperature;
          const item = qItem(`visc-${c.id}`, `黏度（${SOLUTION_TEMPERATURE_C} °C）— ${nameOf(c)}`, q, [
            q.method === 'andrade' ? `方法：Andrade 式（成分設定的進階區填的參數），${SOLUTION_TEMPERATURE_C} °C` : null,
            ...s.warnings.map((w) => plainText(w)),
          ]);
          itemAt[i] = item ?? null;
          if (!item) return;
          push(mainCell('solvent', cols, c.id, `黏度（${SOLUTION_TEMPERATURE_C} °C）`, 20, item));
        });
        // 任務 P8-41：純溶劑黏度只算 Liquid 區中不含（甲基）丙烯酸酯的成分
        const pure = r.solvents.map((s, i) => i).filter((i) => !r.solvents![i].acrylate);
        const solventRow = `純溶劑黏度（${SOLUTION_TEMPERATURE_C} °C）`;
        if (pure.length === 1 && itemAt[pure[0]]) {
          formula.push({ place: 'solvent-viscosity', item: { ...(itemAt[pure[0]] as ResultItem), key: 'fvisc-solvent', label: solventRow } });
        } else if (pure.length > 1 && r.mixture) {
          const mix = r.mixture;
          const fr = mix.fractions.map((f) => `${f.name} ${sig(f.moleFraction)}`).join('、');
          const item = qItem('fvisc-solvent', solventRow, mix.viscosity, [fr !== '' ? `莫耳分率（由溶劑質量與分子量換算）：${fr}` : null]);
          if (item) formula.push({ place: 'solvent-viscosity', item });
        }
      }
      const p = polymers.find((x) => x.id === key);
      if (!p || !r.polymer) continue;
      const pv = r.polymer;
      const mass = polymerMolarMass(p, mnById);
      const massNote = mass ? `本質黏度用的分子量取成分的 ${mass.basis}（公式要的是黏度平均分子量，介於 Mn 與 Mw 之間）` : '沒有分子量：只給聚合物黏度常數（KΘ）';
      const th = pv.theta;
      const extra = [massNote, TEMP_NOTE, ...Array.from(new Set(Object.values(th.reasons))).map((w) => plainText(w)), ...(th.notes ?? []).map((w) => plainText(w))];
      push(mainCell('solvent', cols, p.id, '聚合物黏度常數（KΘ）', 30, qItem(`ktheta-${p.id}`, `聚合物黏度常數（KΘ）— ${nameOf(p)}`, th.quantities.kTheta, [
        th.method === 'newMethod' ? '方法：新方法（書式 9.42 的 J 以結構計數校準，書 Table 9.4）' : '方法：Θ 條件，基團貢獻（書式 9.42 與 Table 9.3）',
        th.missing.length > 0 ? `缺基團：${th.missing.map((m) => m.description).join('；')}` : null,
        ...extra,
      ], false, th.method === 'newMethod' ? 'viscosity.ktheta_descriptor' : 'viscosity.ktheta_book') as ResultItem));
      push(mainCell('solvent', cols, p.id, '本質黏度（Θ 條件）', 31, qItem(`etatheta-${p.id}`, `本質黏度（Θ 條件）— ${nameOf(p)}`, th.quantities.etaTheta, ['書式 9.34', ...extra], false, 'viscosity.eta_theta') as ResultItem));
      push(mainCell('solvent', cols, p.id, '本質黏度［η］', 32, qItem(`mh-${p.id}`, `本質黏度［η］— ${nameOf(p)}`, pv.markHouwink.quantity, ['方法：Mark–Houwink（書式 9.32）；K、a 取自成分設定的進階區', ...pv.markHouwink.warnings.map((w) => plainText(w))], true, 'viscosity.mark_houwink') as ResultItem));
      push(mainCell('solvent', cols, p.id, '本質黏度［η］（含溶劑效應）', 33, qItem(`sf-${p.id}`, `本質黏度（含溶劑效應）— ${nameOf(p)}`, pv.stockmayerFixman.quantity, ['方法：含 B 項（書式 9.38）；B 取自成分設定的進階區'], true, 'viscosity.stockmayer_fixman') as ResultItem));
      const c = conc[p.id];
      const concItem = qItem(`conc-${p.id}`, `溶液黏度（濃溶液）— ${nameOf(p)}`, pv.concentrated.quantity, [
        '書式 16.21；K 取自成分設定的進階區',
        `濃溶液：${pv.concentrated.relation}`,
        c !== null && c !== undefined ? `濃度 c = ${sig(c)} g/cm³（換算值：聚合物質量 ÷ 溶液體積，各成分的質量 ÷ 密度相加，理想混合）` : '濃度 c：缺成分的質量或密度，算不出',
        ...pv.concentrated.warnings.map((w) => plainText(w)),
        TEMP_NOTE,
      ], true, 'viscosity.concentrated') as ResultItem;
      push(mainCell('solvent', cols, p.id, '溶液黏度（濃溶液）', 34, concItem));
      if (liquids.length > 0) formula.push({ place: 'solution-viscosity-conc', sub: polymers.indexOf(p), item: { ...concItem, key: `fvisc-${p.id}`, label: polymers.length > 1 ? `溶液黏度（濃溶液）— ${nameOf(p)}` : '溶液黏度（濃溶液）' } });
    }
    return { formula, detail };
  }, [replies, any, formulation, liquids, polymers, mnById, conc]);
  usePublishResults('viscosity', bundle);
  return null;
}

// ---------- 表面張力與潤濕 ----------

interface ParachorSet {
  key: string;
  label: string;
  parachor: Quantity;
  gamma: Quantity;
}

interface SurfaceReply {
  status: string;
  /** gamma：任務 P8-52，聚合物（25 °C、沒有指定 volume 與 density）才有 */
  quantities: { gammaMin: Quantity; gammaMax: Quantity; gamma?: Quantity };
  sets: ParachorSet[];
  missing: { description: string; reason: string }[];
  reasons: Record<string, string>;
  notes?: string[];
  literature?: {
    table83?: { guggenheim?: Quantity };
    table87?: { gammaS?: Quantity; negDgammaDt?: Quantity };
    solventTable?: { gamma?: Quantity };
  };
}

interface WettingReply {
  status: string;
  method?: 'owensWendt' | 'girifalcoGood';
  quantities: Record<'gamma12' | 'cosTheta' | 'theta' | 'adhesionTension' | 'spreadingCoefficient' | 'gammaSV' | 'gammaLV', Quantity>;
  verdict: string | null;
  reasons: string[];
  notes: string[];
  solid: { label: string; gammaD?: Quantity; gammaP?: Quantity };
}

/** 任務 P8-52：聚合物的表面張力一格——只顯示 gamma（值與 ±）；說明只留數值、出處與單元組成 */
export function polymerSurfaceItem(key: string, label: string, g: Quantity, comp: Component | undefined): ResultItem {
  const missing = g.value === null;
  const units = comp?.polymer?.units ?? [];
  const basis = comp?.polymer?.fractionBasis === 'wt' ? '質量' : '莫耳';
  return {
    key,
    label,
    value: missing ? null : g.value,
    unit: g.unit,
    status: missing ? 'missing' : g.status,
    ...(missing ? { reason: g.reason ?? '算不出' } : { methodId: g.status === 'literature' ? 'surface.solid_table' : 'surface.solid_descriptor' }),
    ...(!missing && g.uncertainty ? { pm: String(Number(g.uncertainty.value.toPrecision(3))) } : {}),
    details: missing
      ? []
      : [
          `${sig(g.value as number)} ${g.unit}`,
          g.source && g.source !== '—' ? `來源：${g.source}` : null,
          g.uncertainty?.basis ? `預估誤差 ±${Number(g.uncertainty.value.toPrecision(3))}（${g.uncertainty.basis}）` : null,
          units.length > 1 ? `單元組成（${basis}比例）：${units.map((u) => `${u.smiles} ${u.fraction}`).join('；')}` : null,
        ],
  };
}

/** 表面張力一格：書的三組 Parachor 寫成範圍 */
function surfaceItem(key: string, label: string, reply: SurfaceReply): ResultItem {
  const lo = reply.quantities.gammaMin;
  const hi = reply.quantities.gammaMax;
  const both = lo.value !== null && hi.value !== null;
  const row: Quantity = lo.value !== null ? lo : hi;
  const lit = reply.literature;
  const litText = (title: string, q: Quantity | undefined) => (q ? `${title}：${q.value === null ? `缺值${q.reason ? `（${q.reason}）` : ''}` : `${sig(q.value)} ${q.unit}`}${q.source && q.source !== '—' ? `；來源：${q.source}` : ''}` : null);
  return {
    key,
    label,
    value: both ? (lo.value === hi.value ? (lo.value as number) : `${lo.value}～${hi.value}`) : row.value,
    unit: row.unit,
    status: row.status,
    ...(row.value === null ? {} : { methodId: 'surface.parachor' }),
    ...(row.value !== null && row.uncertainty ? { pm: String(Number(row.uncertainty.value.toPrecision(3))) } : {}),
    ...(row.value === null ? { reason: [row.reason, ...Object.values(reply.reasons)].filter((x): x is string => typeof x === 'string' && x !== '').join('；') || '算不出' } : {}),
    details: [
      '方法：Parachor 基團加成，書的三組 Parachor 各算一次，三組結果寫成範圍',
      TEMP_NOTE,
      ...reply.sets.map((x) => `${x.label}：${x.gamma.value === null ? `缺值${x.gamma.reason ? `（${x.gamma.reason}）` : ''}` : `${sig(x.gamma.value)} ${x.gamma.unit}`}（Parachor ${x.parachor.value === null ? '—' : sig(x.parachor.value)}）`),
      litText('文獻對照：Guggenheim（書 Table 8.3）', lit?.table83?.guggenheim),
      litText('文獻對照：固體表面張力 γs（書 Table 8.7）', lit?.table87?.gammaS),
      litText('文獻對照：−dγs/dT（書 Table 8.7）', lit?.table87?.negDgammaDt),
      litText('文獻對照：溶劑資料表的表面張力', lit?.solventTable?.gamma),
      reply.missing.length > 0 ? `缺基團：${reply.missing.map((m) => `${m.description}（${m.reason}）`).join('；')}` : null,
      ...(reply.notes ?? []),
    ],
  };
}

/** 潤濕一格：「完全潤濕（接觸角 0°）」；γ12、黏附張力、鋪展係數等放說明 */
function wettingItem(key: string, label: string, r: WettingReply): ResultItem {
  const q = r.quantities;
  const gg = r.method === 'girifalcoGood';
  const th = q.theta.value;
  const line = (name: string, x: Quantity | undefined, note?: string) => (x ? `${name}：${x.value === null ? `缺值${x.reason ? `（${plainText(x.reason)}）` : ''}` : `${sig(x.value)} ${x.unit}`}${note ? `（${note}）` : ''}` : null);
  return {
    key,
    label,
    value: th === null ? null : `${(r.verdict ?? '—').split('（')[0]}（接觸角 ${sig(th)}°）`,
    status: th === null ? 'missing' : q.theta.status,
    ...(th === null ? {} : { methodId: gg ? 'wetting.girifalco_good' : 'wetting.owens_wendt' }),
    ...(th === null ? { reason: r.reasons.map((w) => plainText(w)).join('；') || '算不出' } : {}),
    details: [
      r.verdict ? `判斷：${r.verdict}` : null,
      gg ? '方法：Girifalco–Good（書式 8.7、8.8，書頁 233）；忽略平衡展布壓；± 為與 Owens–Wendt 的平均差異' : '方法：Owens–Wendt（書式 8.22、8.23）',
      line('固體表面能（γSV）', q.gammaSV, q.gammaSV.status === 'literature' ? '書 Table 8.7' : gg ? undefined : '新方法（書 Table 8.7 校準）：γSV ＝ γd ＋ γp'),
      gg ? null : line('固體表面能的分散部分（γd）', r.solid.gammaD),
      gg ? null : line('固體表面能的極性部分（γp）', r.solid.gammaP),
      line('液體表面張力（γLV）', q.gammaLV),
      line('界面張力（γ12）', q.gamma12),
      q.cosTheta.value !== null ? `cosθ = ${sig(q.cosTheta.value)}` : null,
      line('黏附張力', q.adhesionTension, 'γLV·cosθ ≈ γS − γSL'),
      line('鋪展係數（S）', q.spreadingCoefficient, 'S = γLV + γSL − γSV；S 為負時完全潤濕，為正時不完全潤濕'),
      TEMP_NOTE,
      ...r.reasons.map((w) => `缺值：${plainText(w)}`),
      ...r.notes.map((w) => plainText(w)),
    ],
  };
}

export function SurfacePublisher({ formulation }: { formulation: Formulation }) {
  const { bridge, status } = useEngineStatus();
  const ready = status?.state === 'ready';
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const liquids = useMemo(() => liquidComponents(formulation), [formulation]);
  const requests = useMemo(() => {
    const out: Record<string, EngineRequest | null> = {};
    for (const c of [...polymers, ...liquids]) out[`st|${c.id}`] = surfaceTensionRequest(c.canonicalSmiles, c);
    for (const p of polymers) for (const l of liquids) out[`wet|${p.id}|${l.id}`] = wettingRequest(p, l, null).request;
    return out;
  }, [polymers, liquids]);
  const replies = useEngineBatch(requests, ready);
  const any = Object.values(requests).some((r) => r !== null);
  useReportProgress('surface-wetting', engineBusy(bridge, status, any && replies === null));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (replies === null || !any) return null;
    const cols = componentCols(formulation);
    const detail: DetailEntry[] = [];
    const formula: FormulaEntry[] = [];
    for (const c of [...polymers, ...liquids]) {
      const { body, error } = replyBody(replies[`st|${c.id}`] ?? null);
      const stReply = body as unknown as SurfaceReply | null;
      const stLabel = `表面張力— ${nameOf(c)}`;
      const item: ResultItem = stReply?.quantities?.gamma ? polymerSurfaceItem(`st-${c.id}`, stLabel, stReply.quantities.gamma, c) : stReply ? surfaceItem(`st-${c.id}`, stLabel, stReply) : { key: `st-${c.id}`, label: `表面張力— ${nameOf(c)}`, value: null, status: 'missing', reason: error ?? '算不出' };
      const e = mainCell('solvent', cols, c.id, `表面張力（${SOLUTION_TEMPERATURE_C} °C）`, 40, item);
      if (e) detail.push(e);
    }
    polymers.forEach((p, pi) =>
      liquids.forEach((l, li) => {
        const { body, error } = replyBody(replies[`wet|${p.id}|${l.id}`] ?? null);
        const r = body as unknown as WettingReply | null;
        const item: ResultItem = r ? wettingItem(`wet-${p.id}-${l.id}`, `潤濕— ${nameOf(p)}／${nameOf(l)}`, r) : { key: `wet-${p.id}-${l.id}`, label: `潤濕— ${nameOf(p)}／${nameOf(l)}`, value: null, status: 'missing', reason: error ?? '算不出' };
        detail.push({ group: 'solvent', table: 'wetting', tableTitle: '潤濕（列是聚合物、欄是溶劑；接觸角）', tableOrder: 20, row: nameOf(p), rowOrder: pi, col: l.id, colLabel: nameOf(l), colOrder: li, item });
        if (liquids.length === 1) formula.push({ place: 'wetting', sub: pi, item: { ...item, key: `fwet-${p.id}`, label: polymers.length > 1 ? `潤濕— ${nameOf(p)}` : '潤濕' } });
      }),
    );
    return { formula, detail };
  }, [replies, any, formulation, polymers, liquids]);
  usePublishResults('surface', bundle);
  return null;
}

// ---------- 任務 P8-41：表面張力梯度 ----------

interface GradientComponentReply {
  name: string;
  zone: 'liquid' | 'solid';
  solvent: boolean;
  volumeFraction: number;
  gamma: number;
  gammaSource: string;
  dgdt: number;
  dgdtBasis: string;
}

interface GradientReply {
  status: 'ok' | 'missing' | 'none';
  reason: string | null;
  temperatureGradient: Quantity & { uncertainty?: { value: number; basis?: string } };
  concentrationGradient: Quantity;
  gammaMix?: Quantity;
  nonSolventWtPct?: number;
  evaporation?: { nonSolventWtPct: number; gamma: number; current: boolean }[];
  verdict?: { direction: 'thicker' | 'thinner' | 'none'; text: string; D: number };
  surfactantNote?: string;
  components?: GradientComponentReply[];
  /** 任務 P8-42：沒有結構而略過的成分名稱（其餘照算） */
  skipped?: string[];
}

/** 正負號寫在前面的兩位有效數字（例如「＋0.079」「−0.12」） */
const signed2 = (v: number) => `${v < 0 ? '−' : '＋'}${sig(Math.abs(v), 2)}`;

/**
 * 任務 P11-2：「溶液表面張力」＝全部成分混合後的 γ混（25 °C），和塗佈預測、表面張力濃度梯度用的是同一個值。
 * 以前只查單一溶劑自己的表面張力，沒有計入樹脂，而且 PGMEA 這類溶劑會算不出。Liquid 區沒有成分時不顯示。
 */
export function solutionSurfaceItem(r: GradientReply): ResultItem {
  const base = { key: 'solution-surface', label: '溶液表面張力', unit: 'mN/m' };
  const g = r.gammaMix?.value;
  if (g === null || g === undefined) return { ...base, value: null, status: 'missing', reason: plainText(r.reason ?? '算不出') };
  return {
    ...base,
    value: g,
    status: 'predicted',
    methodId: 'surface.gradient_concentration',
    details: [
      '配方全部成分混合後的表面張力；沒有計入界面活性劑（流平劑）',
      ...(r.components ?? []).map((c) => `${c.name}${c.solvent ? '（溶劑）' : ''}：體積分率 ${sig(c.volumeFraction)}，表面張力 ${sig(c.gamma)} mN/m（${c.gammaSource}）`),
      r.skipped && r.skipped.length > 0 ? `未計入：${r.skipped.join('、')}（沒有結構）` : null,
      TEMP_NOTE,
    ],
  };
}

/**
 * 任務 P8-41：表面張力梯度兩列（配方物性「溶液與塗佈」）。
 * - 「表面張力溫度梯度（dγ/dT）」：值 ± 20 %，單位 mN/m·K；
 * - 「表面張力濃度梯度」：非溶劑每增加 1 wt% 的 γ混變化；下方一行「溶劑揮發後 現在 → 100 wt% 非溶劑」；判斷文字與界面活性劑提醒放說明。
 * 沒有溶劑或沒有非溶劑時不顯示；缺值寫明哪個成分缺什麼。
 */
export function gradientItems(r: GradientReply): { temperature: ResultItem | null; concentration: ResultItem | null } {
  const tLabel = '表面張力溫度梯度（dγ/dT）';
  const cLabel = '表面張力濃度梯度';
  if (r.status === 'none') return { temperature: null, concentration: null };
  if (r.status === 'missing') {
    const why = plainText(r.reason ?? '算不出') + (r.skipped && r.skipped.length > 0 ? `（未計入：${r.skipped.join('、')}）` : '');
    return {
      temperature: { key: 'fsurf-grad-temp', label: tLabel, value: null, unit: 'mN/m·K', status: 'missing', reason: why },
      concentration: { key: 'fsurf-grad-conc', label: cLabel, value: null, unit: 'mN/m', status: 'missing', reason: why },
    };
  }
  const comps = (r.components ?? []).map(
    (c) => `${c.name}（${c.zone === 'solid' ? 'Solid 區' : 'Liquid 區'}${c.solvent ? '，溶劑' : ''}）：體積分率 ${sig(c.volumeFraction)}，γ = ${sig(c.gamma)} mN/m（${c.gammaSource}），dγ/dT = ${sig(c.dgdt)} mN/m·K（${c.dgdtBasis}）`,
  );
  const evap = (r.evaporation ?? []).map((e) => `非溶劑 ${sig(e.nonSolventWtPct, 3)} wt%${e.current ? '（現在的配方）' : ''}：γ混 = ${sig(e.gamma, 4)} mN/m`);
  const skippedNote = r.skipped && r.skipped.length > 0 ? `未計入：${r.skipped.join('、')}（沒有結構，表面張力無法計算；其餘成分照算）` : null;
  const common = [skippedNote, r.surfactantNote ? `${plainText(r.surfactantNote)}` : null, TEMP_NOTE];
  const t = r.temperatureGradient;
  const temperature: ResultItem = {
    key: 'fsurf-grad-temp',
    label: tLabel,
    value: t.value,
    unit: 'mN/m·K',
    status: t.status,
    methodId: 'surface.gradient_temperature',
    ...(t.uncertainty ? { pm: String(Number(t.uncertainty.value.toPrecision(3))) } : {}),
    details: [
      r.gammaMix?.value != null ? `混合液 γ混 = ${sig(r.gammaMix.value, 4)} mN/m（25 °C）；dγ/dT混 = Σ φi·(dγi/dT)` : null,
      ...comps,
      t.uncertainty?.basis ? `預估誤差 ±${Number(t.uncertainty.value.toPrecision(3))}（${t.uncertainty.basis}）` : null,
      ...common,
    ],
  };
  const c = r.concentrationGradient;
  const fin = r.evaporation && r.evaporation.length > 1 ? r.evaporation[r.evaporation.length - 1] : null;
  const now = r.evaporation?.[0];
  const concentration: ResultItem =
    c.value === null || c.value === undefined
      ? { key: 'fsurf-grad-conc', label: cLabel, value: null, unit: 'mN/m', status: 'missing', reason: plainText(c.reason ?? r.reason ?? '算不出') }
      : {
          key: 'fsurf-grad-conc',
          label: cLabel,
          value: `${signed2(c.value)} mN/m（非溶劑每增加 1 wt%）`,
          status: c.status,
          methodId: 'surface.gradient_concentration',
          ...(now && fin ? { subText: `溶劑揮發後 ${sig(now.gamma, 2)} → ${sig(fin.gamma, 2)} mN/m` } : {}),
          details: [
            r.verdict ? `判斷：${plainText(r.verdict.text)}（D ＝ γ混（非溶劑 100 wt%）− γ混（現在）＝ ${signed2(r.verdict.D)} mN/m；門檻 4 mN/m）` : null,
            '溶劑揮發：保持非溶劑成分互相比例不變、只減少溶劑；溶劑 ＝ Liquid 區中不含（甲基）丙烯酸酯的成分',
            ...evap,
            ...comps,
            ...common,
          ],
        };
  return { temperature, concentration };
}

interface GradientProps {
  formulation: Formulation;
  masses: Record<string, number | null> | null;
  densities: Record<string, number | null> | null;
  /** 勾選「表面張力與潤濕」：發布「溶液表面張力」 */
  surface: boolean;
  /** 勾選「表面張力梯度」：發布兩列梯度 */
  gradient: boolean;
}

export function SurfaceGradientPublisher({ formulation, masses, densities, surface, gradient }: GradientProps) {
  const hasLiquid = formulation.liquid.components.length > 0;
  const { bridge, status } = useEngineStatus();
  const ready = status?.state === 'ready';
  const wait = masses !== null && densities === null; // 密度還沒算完
  const requests = useMemo<Record<string, EngineRequest | null>>(() => (wait ? ({} as Record<string, EngineRequest | null>) : { gradient: surfaceGradientRequest(formulation, masses, densities) }), [wait, formulation, masses, densities]);
  const replies = useEngineBatch(requests, ready && !wait);
  const any = Object.values(requests).some((r) => r !== null);
  useReportProgress('surface-gradient', engineBusy(bridge, status, wait || (any && replies === null)));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (replies === null || !any) return null;
    const { body, error } = replyBody(replies.gradient ?? null);
    const formula: FormulaEntry[] = [];
    if (!body) {
      const reason = error ?? '算不出';
      if (surface && hasLiquid) formula.push({ place: 'solution-surface', item: { key: 'solution-surface', label: '溶液表面張力', value: null, status: 'missing', reason } });
      if (!gradient) return { formula, detail: [] };
      formula.push({ place: 'surface-gradient-temp', item: { key: 'fsurf-grad-temp', label: '表面張力溫度梯度（dγ/dT）', value: null, status: 'missing', reason } });
      formula.push({ place: 'surface-gradient-conc', item: { key: 'fsurf-grad-conc', label: '表面張力濃度梯度', value: null, status: 'missing', reason } });
      return { formula, detail: [] };
    }
    if (surface && hasLiquid) formula.push({ place: 'solution-surface', item: solutionSurfaceItem(body as unknown as GradientReply) });
    if (!gradient) return { formula, detail: [] };
    const { temperature, concentration } = gradientItems(body as unknown as GradientReply);
    if (temperature) formula.push({ place: 'surface-gradient-temp', item: temperature });
    if (concentration) formula.push({ place: 'surface-gradient-conc', item: concentration });
    return { formula, detail: [] };
  }, [replies, any, surface, gradient, hasLiquid]);
  usePublishResults('surface-gradient', bundle);
  return null;
}
