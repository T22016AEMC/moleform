// 交聯第 0、1 層的引擎呼叫（任務 I05）：交聯頁與第 1 層卡片的計算一律由 Python 引擎完成（PLAN 6A.3 第二步）。
// 這裡只做三件事：把介面狀態整理成引擎請求本文、經桌面橋接呼叫引擎、把回應還原成介面用的型別。不計算任何化學量。
// 引擎不可用（純網頁、啟動失敗、逾時）時回傳原因，由畫面顯示；不退回 TypeScript 計算（沿用 I01）。
// 配方換算（computeFormulation）、官能基量換回使用者單位（describeAmounts）與輸入欄位的即時驗證仍在 TypeScript（B 類，見 docs/reports/I05-結果.md）。
import type { CrosslinkComponent, CrosslinkResult, PairResult } from '../../core/crosslink/types';
import type { Layer1Result, Layer1Setup } from '../../core/crosslink/layer1/layer1';
import type { PrepareOutcome } from '../../core/crosslink/layer1/prepare';
import type { ScanOption, ScanResult, ScanSettings } from '../../core/crosslink/layer1/stoich';
import { computeFormulation } from '../../core/formulation/compute';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import { averageWeightOf, drawCrosslinkInWorker } from '../../worker/client';
import type { DscCalibration } from '../crosslink/cureText';
import { getBridge } from './engineClient';
import { componentKindFields, cureTgChoiceFields, packingKFields, userDensityFields } from './propertyRequests';

export type EngineOutcome<T> = { ok: true; value: T } | { ok: false; error: string };

export const MESSAGE_NO_ENGINE = '需要桌面版的計算程式';
const STATUS_POLL_MS = 300;
const STATUS_POLL_MAX = 100; // 最多等約 30 秒（引擎啟動通常 1 秒左右）

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** 等引擎就緒；回傳 null 表示可用，否則回傳要顯示的原因 */
async function waitForEngine(): Promise<string | null> {
  const bridge = getBridge();
  if (!bridge) return MESSAGE_NO_ENGINE;
  for (let i = 0; i < STATUS_POLL_MAX; i++) {
    const s = await bridge.status();
    if (s.state === 'ready') return null;
    if (s.state === 'unavailable') return `計算程式無法使用：${s.error ?? '未啟動'}`;
    if (s.state === 'preparing') i = Math.max(0, i - 1); // 任務 P8-15：首次啟動解壓計算環境，不算逾時（畫面另有進度與停用的「分析」）
    await sleep(STATUS_POLL_MS);
  }
  return '計算程式無法使用：啟動逾時';
}

/** 一次 POST；引擎以 HTTP 400 拒絕時，error 是引擎回報的原因 */
async function post(path: string, body: Record<string, unknown>): Promise<{ ok: true; body: Record<string, unknown> } | { ok: false; error: string; rejected: boolean }> {
  const why = await waitForEngine();
  if (why !== null) return { ok: false, error: why, rejected: false };
  const reply = await getBridge()!.call(path, body);
  if (!reply.ok) return { ok: false, error: reply.error, rejected: false };
  // 任務 P8-6 修正：/crosslink/prepare 對不支援的體系回 HTTP 200、ok = false、supported = false 並附原因（不是呼叫錯誤）；
  // 之前這裡當成錯誤，畫面只顯示「回應 HTTP 200」而看不到原因
  if (reply.status === 200 && reply.body.supported === false) return { ok: true, body: reply.body };
  if (reply.status !== 200 || reply.body.ok !== true) {
    const errors = Array.isArray(reply.body.errors) ? reply.body.errors.filter((e): e is string => typeof e === 'string') : [];
    return { ok: false, error: errors.length > 0 ? errors.join('；') : `計算程式回應 HTTP ${reply.status}`, rejected: true };
  }
  return { ok: true, body: reply.body };
}

// ---------- 請求本文（純函式，可直接測試） ----------

/**
 * 第 0 層請求。小分子的每分子質量由呼叫端傳入（D04；來自 averageWeightOf，與配方換算同一來源）；
 * 引擎只接 SMILES（D03），所以不送 molfile。
 */
export function analyzeBody(
  components: readonly CrosslinkComponent[],
  molarMass: Readonly<Record<string, number | null | undefined>>,
  cureTempC: number | null = null,
  /** 任務 P8-39：硬化時間（分鐘）與各成分的相對質量（催化劑用量修正用；任務 P8-40 起含 Liquid 區；沒有的成分不送） */
  extra: { cureTimeMin?: number; massRel?: Readonly<Record<string, number | undefined>>; dscOnset?: DscCalibration | null } = {},
): Record<string, unknown> {
  return {
    components: components.map((c) => {
      const m = molarMass[c.id];
      const polymer = c.canonicalSmiles.includes('*');
      return {
        id: c.id,
        name: c.name,
        category: c.category,
        canonicalSmiles: c.canonicalSmiles,
        ...(c.polymer ? { polymer: c.polymer } : {}),
        ...(c.liquid ? { liquid: true } : {}),
        ...(!polymer && typeof m === 'number' && Number.isFinite(m) ? { molarMass: m } : {}),
        ...(typeof extra.massRel?.[c.id] === 'number' && Number.isFinite(extra.massRel[c.id]) ? { massRel: extra.massRel[c.id] } : {}),
      };
    }),
    // 任務 P8-21：硬化溫度（°C）；沒設定不送（引擎判定時不比較溫度）
    ...(cureTempC !== null && Number.isFinite(cureTempC) ? { cureTempC } : {}),
    // 任務 P8-39：沒給＝引擎用預設 60 分鐘（任務 P8-45 起介面以秒輸入，這裡換成分鐘〔可為小數〕送出）
    ...(typeof extra.cureTimeMin === 'number' && Number.isFinite(extra.cureTimeMin) && extra.cureTimeMin > 0 ? { cureTimeMin: extra.cureTimeMin } : {}),
    // 任務 P8-44 B5：使用者填的實測 DSC 起始溫度（選填）；沒填不送
    ...(extra.dscOnset ? { dscOnset: extra.dscOnset } : {}),
  };
}

/**
 * 各成分的相對質量（催化劑用量 ＝ 催化劑分子莫耳數 ÷ 環氧基莫耳數，兩者要在同一基準）。任務 P8-39 只用 Solid 區；任務 P8-40 起統計 Solid ＋ Liquid 全部成分。
 * 用配方換算（各相組成表）已算出的質量：用量是 mol%、phr 時也是由各相組成表換算出的質量，不另外猜。
 * 基準：Solid 質量已知（g，或有填 Solid 總重）→ 用質量（g）；未知 → 用質量百分比（每 100 份固體）。
 * Liquid 區的質量與 Solid 同一基準時才計入（Liquid 質量為 g 而 Solid 以每 100 份計、或反過來，兩區無法互相換算，Liquid 不計入）；
 * 算不出質量的區（例如用 mol% 但聚合物缺分子量）不計入，引擎就不依用量修正。
 */
export function compositionMassRel(formulation: Formulation | null, molarMass: Readonly<Record<string, number | null | undefined>>): Record<string, number> {
  if (!formulation) return {};
  const mw: Record<string, number | undefined> = {};
  for (const [id, m] of Object.entries(molarMass)) if (typeof m === 'number' && Number.isFinite(m) && m > 0) mw[id] = m;
  const { solid, liquid } = computeFormulation(formulation, mw).results;
  const finite = (v: number | null | undefined): v is number => typeof v === 'number' && Number.isFinite(v);
  const out: Record<string, number> = {};
  const solidComps = solid?.components ?? [];
  // Solid 的基準：所有成分都有質量（g）→ 'g'；否則用質量百分比（每 100 份固體）→ 'parts'
  const solidInGrams = solidComps.length > 0 && solidComps.every((c) => c.massG !== null && finite(c.massG.value) && c.massG.unit === 'g');
  for (const c of solidComps) {
    const v = solidInGrams ? c.massG?.value : c.wtPct.value;
    if (finite(v)) out[c.id] = v;
  }
  const liquidComps = liquid?.components ?? [];
  const liquidUnit = liquidComps.length > 0 && liquidComps.every((c) => c.massG !== null && finite(c.massG.value)) ? liquidComps[0].massG?.unit : undefined;
  const sameBasis = solidInGrams ? liquidUnit === 'g' : liquidUnit === '重量份';
  if (sameBasis || (solidComps.length === 0 && liquidUnit !== undefined)) {
    for (const c of liquidComps) if (finite(c.massG?.value)) out[c.id] = c.massG.value;
  }
  return out;
}

/** 第 1 層輸入整理的請求：第 0 層結果（去掉只供繪圖的原子位點）、Solid 區成分、配方換算出的質量百分比 */
export function prepareBody(result: CrosslinkResult, formulation: Formulation, outcome: FormulationOutcome | null): Record<string, unknown> {
  const solidResult = outcome?.results.solid;
  const wtPct = solidResult ? Object.fromEntries(solidResult.components.map((c) => [c.id, c.wtPct.value ?? null])) : null;
  return {
    result: {
      pairs: result.pairs,
      components: result.components.map((c) => ({
        id: c.id,
        name: c.name,
        isPolymer: c.isPolymer,
        dp: c.dp,
        molarMass: c.molarMass,
        distribution: c.distribution,
        problem: c.problem,
        units: c.units ? c.units.map((u) => ({ smiles: u.smiles, molFraction: u.molFraction })) : null,
      })),
    },
    solid: {
      unit: formulation.solid.unit,
      // 用量有錯誤（NaN）時 wtPct 為 null，引擎在讀用量前就回報原因；這裡只避免 JSON 把 NaN 變成 null
      components: formulation.solid.components.map((c) => ({
        id: c.id,
        name: c.name,
        canonicalSmiles: c.canonicalSmiles,
        amount: Number.isFinite(c.amount) ? c.amount : 0,
        ...(c.isResin ? { isResin: true } : {}),
      })),
    },
    wtPct,
  };
}

/**
 * 固化預測的請求（P7-3）：與第 1 層輸入整理同一份第 0 層結果與質量百分比，另帶 Solid 區成分的分類、聚合物設定與揮發標記（混合 Tg 與 Td 比較需要）、
 * 各成分的 Mn（聚合物）或每分子質量（小分子）與硬化溫度（°C，null 表示不算最大轉化率）。引擎自己判斷第 1 層是否支援。
 */
export function cureBody(
  result: CrosslinkResult,
  formulation: Formulation,
  outcome: FormulationOutcome | null,
  mnById: Readonly<Record<string, number | null | undefined>>,
  cureTempC: number | null,
  /** 任務 P8-40：分解溫度的定義（99、98、95、90、50）；Tg∞ 與成分 TdX 比較用。省略＝引擎預設 95 */
  tdLevel?: number,
): Record<string, unknown> {
  const base = prepareBody(result, formulation, outcome) as { result: { components: Record<string, unknown>[] }; solid: { unit: string }; wtPct: unknown };
  return {
    // 任務 P8-47：固化後 Td 要算環氧連接濃度（環氧基莫耳數 ÷ 固體質量），需要各成分的官能基位點與每單元、端基的官能基數；只供計算，不顯示（D09）
    result: {
      ...base.result,
      components: base.result.components.map((c, i) => {
        const src = result.components[i];
        return src
          ? { ...c, groups: (src.groups ?? []).map((g) => ({ groupId: g.groupId, sites: g.sites })), unitGroupCounts: src.unitGroupCounts ?? {}, endGroupCounts: src.endGroupCounts ?? {} }
          : c;
      }),
    },
    solid: {
      unit: base.solid.unit,
      components: formulation.solid.components.map((c) => ({
        id: c.id,
        name: c.name,
        canonicalSmiles: c.canonicalSmiles,
        amount: Number.isFinite(c.amount) ? c.amount : 0,
        category: c.category,
        ...(c.isResin ? { isResin: true } : {}),
        ...(c.polymer ? { polymer: c.polymer } : {}),
        ...(c.volatileFlag ? { volatileFlag: true } : {}),
        ...userDensityFields(c),
        ...packingKFields(c),
        ...cureTgChoiceFields(c),
        ...componentKindFields(c),
      })),
    },
    wtPct: base.wtPct,
    mn: Object.fromEntries(formulation.solid.components.map((c) => [c.id, mnById[c.id] ?? null])),
    ...(cureTempC !== null ? { cureTempC } : {}),
    ...(typeof tdLevel === 'number' ? { tdLevel } : {}),
  };
}

// ---------- 呼叫 ----------

export interface CrosslinkAnalysis {
  result: CrosslinkResult;
  svgs: Record<string, string>;
}

/** 交聯第 0 層：小分子每分子質量 → 引擎分析 → Worker 繪反應原子標記圖 */
export async function analyzeCrosslinkViaEngine(
  components: readonly CrosslinkComponent[],
  color: string,
  cureTempC: number | null = null,
  /** 任務 P8-39：硬化時間（分鐘）與配方（算催化劑用量；沒給就不依用量修正） */
  options: { cureTimeMin?: number; formulation?: Formulation | null; dscOnset?: DscCalibration | null } = {},
): Promise<EngineOutcome<CrosslinkAnalysis>> {
  const molarMass: Record<string, number | null> = {};
  await Promise.all(
    components
      .filter((c) => !c.canonicalSmiles.includes('*'))
      .map(async (c) => {
        molarMass[c.id] = await averageWeightOf(c.canonicalSmiles);
      }),
  );
  const reply = await post('/crosslink/analyze', analyzeBody(components, molarMass, cureTempC, { cureTimeMin: options.cureTimeMin, massRel: compositionMassRel(options.formulation ?? null, molarMass), dscOnset: options.dscOnset ?? null }));
  if (!reply.ok) return { ok: false, error: reply.error };
  const { ok: _ok, ...rest } = reply.body;
  const result = rest as unknown as CrosslinkResult;
  // 小分子有使用者畫的 Molfile 時，標記圖用 Molfile 畫、編號換成 Molfile 的編號（與分子工具 3D 一致，P7-1B 修正 2）
  const displaySources: Record<string, string> = {};
  for (const c of components) if (c.molfile && !c.canonicalSmiles.includes('*')) displaySources[c.id] = c.molfile;
  const drawn = await drawCrosslinkInWorker(result, color, displaySources);
  if (!drawn.ok) return { ok: false, error: drawn.error };
  return { ok: true, value: { result, svgs: drawn.svgs } };
}

type ResinPairEnd = { componentId?: string; f?: number | null } | null | undefined;
export interface ResinPairLike {
  kind?: string;
  /** 反應標籤：「<官能基名稱> <反應類型>」；反應類型寫「分子內…」的規則是分子內環化（reaction_rules.csv 的 polyamic.imidization、pbo.cyclization） */
  reactionLabel?: string;
  a?: ResinPairEnd;
  b?: ResinPairEnd;
}

/** 分子內環化（例如聚醯胺酸的亞胺化）：同一條鏈自己環化，不會把鏈連成網路（任務 P8-12 第 5 點，D77 補註）。 */
export function isIntramolecularPair(p: Pick<ResinPairLike, 'reactionLabel'>): boolean {
  return typeof p.reactionLabel === 'string' && p.reactionLabel.includes('分子內');
}

/**
 * 「每分子官能度 ≥ 3 的交聯樹脂」（任務 P8-11 第 5 點）的成分 id：成分在第 0 層配對中某一端的每分子官能度 f ≥ 3。
 * 催化劑類配對、分子內環化的配對（任務 P8-12 第 5 點）不算：只計算分子間的反應。反應判定本身的計算結果不變，只是這裡讀取時略過。
 */
export function networkResinIdsFromPairs(pairs: readonly ResinPairLike[]): Set<string> {
  const out = new Set<string>();
  for (const p of pairs) {
    if (p.kind === 'catalyst' || isIntramolecularPair(p)) continue;
    for (const end of [p.a, p.b]) if (end && typeof end.componentId === 'string' && typeof end.f === 'number' && end.f >= 3) out.add(end.componentId);
  }
  return out;
}

/** 配方中的網路形成樹脂成分 id（見 networkResinIdsFromPairs）。算不出時回傳空集合。 */
export async function networkResinIds(components: readonly CrosslinkComponent[]): Promise<Set<string>> {
  const molarMass: Record<string, number | null> = {};
  await Promise.all(
    components
      .filter((c) => !c.canonicalSmiles.includes('*'))
      .map(async (c) => {
        molarMass[c.id] = await averageWeightOf(c.canonicalSmiles);
      }),
  );
  const reply = await post('/crosslink/analyze', analyzeBody(components, molarMass));
  if (!reply.ok) return new Set<string>();
  const pairs = Array.isArray(reply.body.pairs) ? (reply.body.pairs as ResinPairLike[]) : [];
  return networkResinIdsFromPairs(pairs);
}

/** 配方的成分（Solid 與 Liquid），只取反應分析需要的欄位 */
export function crosslinkComponentsOf(f: Formulation | null): CrosslinkComponent[] {
  if (!f) return [];
  // 任務 P8-46：Liquid 區的成分標 liquid（引擎不檢查它有沒有「認得但尚未計入」的反應基團）
  const pick = (list: readonly (typeof f.solid.components)[number][] | readonly (typeof f.liquid.components)[number][], liquid: boolean): CrosslinkComponent[] =>
    (list as readonly { id: string; name: string; canonicalSmiles: string; molfile?: string; category: string; polymer?: CrosslinkComponent['polymer'] }[])
      .filter((c) => c.canonicalSmiles.trim() !== '')
      .map((c) => ({
        id: c.id,
        name: c.name.trim() || c.canonicalSmiles,
        canonicalSmiles: c.canonicalSmiles,
        ...(c.molfile ? { molfile: c.molfile } : {}),
        category: c.category,
        ...(c.polymer ? { polymer: c.polymer } : {}),
        ...(liquid ? { liquid: true } : {}),
      }));
  return [...pick(f.solid.components, false), ...pick(f.liquid.components, true)];
}

/** 任務 P8-44 B5：配方裡有起始溫度資料的反應（實測 DSC 校正的選單）：反應規則 id 與名稱，依配對出現的順序，不重複；需照光的不列 */
export function reactionChoicesFromPairs(pairs: readonly { judgement?: { ruleId?: string; reactionName: string; catalystClass: string } }[]): { ruleId: string; name: string }[] {
  const out: { ruleId: string; name: string }[] = [];
  for (const p of pairs) {
    const j = p.judgement;
    if (!j || typeof j.ruleId !== 'string' || j.catalystClass.includes('需照光') || out.some((x) => x.ruleId === j.ruleId)) continue;
    out.push({ ruleId: j.ruleId, name: j.reactionName });
  }
  return out;
}

/** 任務 P8-44 B5：配方裡的反應（不畫圖，只取配對）；算不出時回傳空陣列 */
export async function reactionChoicesViaEngine(components: readonly CrosslinkComponent[]): Promise<{ ruleId: string; name: string }[]> {
  const molarMass: Record<string, number | null> = {};
  await Promise.all(
    components
      .filter((c) => !c.canonicalSmiles.includes('*'))
      .map(async (c) => {
        molarMass[c.id] = await averageWeightOf(c.canonicalSmiles);
      }),
  );
  const reply = await post('/crosslink/analyze', analyzeBody(components, molarMass));
  if (!reply.ok) return [];
  return reactionChoicesFromPairs(Array.isArray(reply.body.pairs) ? (reply.body.pairs as PairResult[]) : []);
}

/** 第 1 層輸入整理（body 由 prepareBody 產生）：引擎判斷是否支援（不支援時 ok: false 並附原因，這不是呼叫錯誤） */
export async function prepareLayer1ViaEngine(body: Record<string, unknown>): Promise<EngineOutcome<PrepareOutcome>> {
  const reply = await post('/crosslink/prepare', body);
  if (!reply.ok) return { ok: false, error: reply.error };
  const b = reply.body;
  if (b.supported === false) return { ok: true, value: { ok: false, reason: String(b.reason ?? '') } };
  return {
    ok: true,
    value: {
      ok: true,
      setup: b.setup as Layer1Setup,
      ruleId: b.ruleId as string,
      solidUnit: b.solidUnit as string,
      items: b.items as Extract<PrepareOutcome, { ok: true }>['items'],
      masses: b.masses as Record<string, number>,
    },
  };
}

export interface Layer1Computed {
  /** 指定轉化率的結果；官能基或質量為 0 無法計算時為 null */
  result: Layer1Result | null;
  /** 化學計量配比後的配方與結果；任一側官能基為 0 時為 null */
  stoichiometric: { setup: Layer1Setup; result: Layer1Result | null } | null;
}

/** 第 1 層（含理論配比）。conversion 為 0–1 */
export async function computeLayer1ViaEngine(setup: Layer1Setup, conversion: number): Promise<EngineOutcome<Layer1Computed>> {
  const reply = await post('/crosslink/layer1', { setup, conversion, stoichiometric: true });
  if (!reply.ok) {
    // 引擎對「官能基總量或固體總質量不是正數」回 400；TypeScript 版此情況是 null，畫面顯示「兩類官能基必須都有」
    if (reply.rejected && reply.error.startsWith('官能基總量')) return { ok: true, value: { result: null, stoichiometric: null } };
    return { ok: false, error: reply.error };
  }
  return {
    ok: true,
    value: {
      result: reply.body.result as Layer1Result,
      stoichiometric: (reply.body.stoichiometric as Layer1Computed['stoichiometric']) ?? null,
    },
  };
}

// ---------- 固化預測（P7-3） ----------

/** 引擎 `/crosslink/cure` 各項的回應（只列介面用到的欄位）；缺值時 status 為 missing 並附 reason */
export interface CureTgPoint {
  tgK: number;
  tgC: number;
}
export interface CureTgInfEnd extends CureTgPoint {
  kCrl: number;
  source: string;
}
/** 任務 P8-5：有成分選了 Tg 算法時，引擎逐成分標出採用的 Tg 來源 */
export interface CureTgSource {
  id: string;
  name: string;
  label: string;
  status: string;
}
/** 任務 P8-18：完全固化 Tg 的網路基準（成分無限分子量 Tg 的 Fox 混合；寡聚物路徑的文獻 Tg 不計入，P8-19 起屬於寡聚物系列的用系列的無限分子量 Tg） */
export type CureNetworkBase =
  | {
      status: 'predicted';
      tgK: number;
      tgC: number;
      model: string;
      components: {
        id: string;
        name: string;
        tg0K: number;
        tgInfK: number;
        kUsed: number | null;
        mn: number | null;
        addedBackK: number;
        /** 任務 P8-19：依結構屬於 oligomer_series.csv 的系列（寡聚物） */
        series?: { seriesId: string; seriesName: string; n: number; source: string };
      }[];
      skipped: string[];
      skippedNote?: string;
      /** 任務 P8-53：環氧＋硬化劑接成反應後的重複單元時，每一組的鏈段 Tg 與占比 */
      segments?: { epoxy: string; hardener: string; tgK: number; tgC: number; share: number }[];
    }
  | { status: 'missing'; reason: string; model: string; skipped?: string[] };
export type CureTg0 = ({ status: 'predicted'; tgK: number; tgC: number; model: string; messages: string[]; uncertainty?: { value: number; basis?: string }; uncertaintyReason?: string; networkBase?: CureNetworkBase } | { status: 'missing'; reason: string; model: string; messages: string[] }) & { componentSources?: CureTgSource[] };
export type CureMCrl = { status: 'predicted'; value: number; unit: string } | { status: 'missing'; reason: string };
export type CureTgInf =
  | {
      status: 'predicted';
      low: CureTgInfEnd;
      high: CureTgInfEnd;
      /** 任務 P8-18：式 (6.13) 的基準（網路基準：成分無限分子量 Tg 的 Fox 混合，不套用 −K/Mn） */
      baseK?: number;
      baseC?: number;
      deltaLowK: number;
      deltaHighK: number;
      uncertainty?: { value: number; basis?: string };
      uncertaintyReason?: string;
    }
  | { status: 'missing'; reason: string };
export type CurePostCure =
  | {
      status: 'predicted';
      lambda: { low: number; high: number };
      table: { conversion: number; low: CureTgPoint; high: CureTgPoint }[];
      /** 任務 P8-16：說明裡的固化曲線（轉化率 0–100%，每 5% 一點） */
      curve?: { conversion: number; low: CureTgPoint; high: CureTgPoint }[];
      minFullCureTemp: { low: CureTgPoint; high: CureTgPoint };
      maxConversion: { cureTempC: number; cureTempK: number; low: number; high: number } | null;
    }
  | { status: 'missing'; reason: string };
export interface CureTdRow {
  name: string;
  status: 'ok' | 'missing' | 'not-applicable';
  tdK: number | null;
  tdC: number | null;
  reason: string | null;
  /** 任務 P8-10：book＝書的 Yd 基團加成；newMethod＝新方法；任務 P8-44：publicMeasured＝公開實測值、phenolicPublic＝酚醛公開值 */
  method?: string;
  uncertainty?: { value: number } | null;
}
/** 任務 P8-44 C3：固化後（環氧網路）的分解溫度；none＝配方不符合條件，沒有這一行 */
export type CureTdCured =
  | {
      status: 'ok';
      name: string;
      tdK: number;
      tdC: number;
      level: number;
      levelLabel: string;
      uncertainty: { value: number; basis?: string };
      note: string;
      levels: Record<string, { tdK: number; tdC: number }>;
      t0K: number;
      method: string;
      methodLabel: string;
      epoxyWtPct: number;
      epoxyNames: string[];
      minWtPct: number;
      /** 任務 P8-47：環氧連接濃度（mol/kg 固體）與 Td95 的修正量（°C）；算不出時為 null（維持 358 °C） */
      epoxyMolKg?: number | null;
      tdShiftC?: number | null;
    }
  | { status: 'none'; reason: string; epoxyWtPct?: number };
export interface CureTd {
  model: string;
  /** 任務 P8-44 C3：有「固化後（環氧網路）」值時，完全固化 Tg 與分解溫度的比較改拿它比較 */
  cured?: Extract<CureTdCured, { status: 'ok' }>;
  /** 任務 P8-40：比較用的 TdX（99、98、95、90、50）與名稱「Td95（失重 5 %）」 */
  level?: number;
  levelLabel?: string;
  components: CureTdRow[];
  lowest: { name: string; tdK: number; tdC: number } | null;
  notCompared: { name: string; reason: string }[];
  excluded: { name: string; reason: string }[];
  warning: { status: 'triggered' | 'near' | 'clear' | 'cannot-judge'; text: string };
}
/** 7.2 反應溫度範圍（P7-4）：只顯示規則表的文獻值；status 為 range（有範圍）、photo（光觸發，無溫度）、none（無文獻範圍） */
export interface CureTempRow {
  ruleId: string;
  label: string;
  status: 'range' | 'photo' | 'none';
  text: string;
  tempMinC: number | null;
  tempMaxC: number | null;
  conditions: string;
  source: string;
  reviewStatus: string;
  catalyst: string;
  notes: string;
}
export interface CureTemperatureRanges {
  rows: CureTempRow[];
  note: string;
}
/** 7.6 固化收縮（P7-4）：kind 為 direct（規則表的文獻值）、interpreted（環氧開環沿用，詮釋）、missing（沒有值，不計入） */
export interface CureShrinkReaction {
  ruleId: string;
  name: string;
  kind: 'direct' | 'interpreted' | 'missing';
  deltaV: number | null;
  unit: string | null;
  source: string | null;
  reason: string | null;
  note: string | null;
  interpretation: string | null;
  borrowedFrom: string | null;
}
export interface CureShrinkRow {
  conversion: number;
  totalPct: number;
  directPct: number;
  interpretedPct: number;
  byReaction: { ruleId: string; kind: 'direct' | 'interpreted'; pct: number; bondsMolPerKg: number }[];
}
export interface CureDensityComponent {
  name: string;
  w: number;
  density: number | null;
  /** given＝呼叫端給的值；predicted＝莫耳體積表預測；user＝使用者輸入（P7-4a）；userK／tableK＝堆積係數 k；class＝D57 類別預設（任務 P8-3） */
  densitySource?: 'given' | 'predicted' | 'user' | 'userK' | 'tableK' | 'class';
  densitySourceLabel?: string;
  /** 任務 P8-3：k 或類別預設的細節（k 值、k 表材料、D57 類別） */
  detail?: string;
  userDensitySource?: string;
}
export type CureShrinkage = {
  model: string;
  note: string;
  reactions: CureShrinkReaction[];
  excluded: { ruleId: string; name: string; reason: string }[];
} & (
  | { status: 'predicted'; density: { gPerCm3: number; model: string; note: string; components?: CureDensityComponent[] }; table: CureShrinkRow[] }
  | { status: 'missing'; reason: string }
);
/** 任務 P8-45：硬化動力學（引擎 cure_kinetics.compute_kinetics；status：ok＝完整、no-glass＝缺 Tg 只算速率、missing＝缺硬化溫度／活化能／催化劑、na＝第 1 層不支援） */
export interface KineticsRange {
  value: number | null;
  low: number | null;
  high: number | null;
}
export type CureKineticsGel =
  | { state: 'no-gel'; text: string }
  | { state: 'within' | 'after' | 'never'; sec: number | null; lowSec: number | null; highSec: number | null; conversion: number };
export interface CureKinetics {
  status: 'ok' | 'no-glass' | 'missing' | 'na';
  reason?: string | null;
  needs?: string;
  ruleId?: string;
  reactionName?: string;
  onlyMainNote?: string | null;
  otherReactions?: string[];
  cureTempC?: number;
  cureTimeSec?: number;
  isothermalC?: number;
  pmC?: number;
  eaKJMol?: number;
  rateConstantPerSec?: number;
  glass?: boolean;
  conversion?: KineticsRange;
  tgAfterC?: KineticsRange | null;
  tgInfUsedC?: number | null;
  gel?: CureKineticsGel;
  t95?: { state: 'ok' | 'unreachable'; sec: number | null; lowSec: number | null; highSec: number | null };
  kRatio?: number;
  vitrified?: boolean;
  curve?: { sec: number; x: number; low: number; high: number }[];
  startNote?: string;
  fullCureC?: [number, number] | null;
  userDsc?: boolean;
  kas?: { eKJMol: number | null; reason: string | null; onsetC2: number; rateKMin2: number } | null;
}
export interface CureData {
  supported: true;
  /** 任務 P8-45 */
  kinetics?: CureKinetics | null;
  ruleId: string;
  /** 任務 P8-53：完全固化 Tg 實際採用的網路基準（最外層；有 segments 時是環氧＋硬化劑的鏈段） */
  networkBase?: CureNetworkBase | null;
  tg0: CureTg0;
  mCrl: CureMCrl;
  tgInf: CureTgInf;
  eq614: { status: 'missing'; reason: string; model: string };
  postCure: CurePostCure;
  td: CureTd;
  /** 任務 P8-44 C3 */
  tdCured?: CureTdCured;
  temperatureRanges: CureTemperatureRanges;
  shrinkage: CureShrinkage;
  models: { tg0: string; tgInf: string; eq614: string; postCure: string };
  notes: { tgInf: string; kUnit: string; mCrl: string; lambda: string; fullCure: string; maxConversion: string; td: string; temperature: string; shrinkage: string };
}
export type CureOutcome = { supported: false; reason: string; temperatureRanges: CureTemperatureRanges | null; tdCured?: CureTdCured | null; kinetics?: CureKinetics | null } | CureData;

/** 固化預測（body 由 cureBody 產生）：第 1 層不支援的體系回 supported: false 並附同一個原因（不是呼叫錯誤） */
export async function computeCureViaEngine(body: Record<string, unknown>): Promise<EngineOutcome<CureOutcome>> {
  const reply = await post('/crosslink/cure', body);
  if (!reply.ok) return { ok: false, error: reply.error };
  if (reply.body.supported === false) {
    return {
      ok: true,
      value: {
        supported: false,
        reason: String(reply.body.reason ?? ''),
        temperatureRanges: (reply.body.temperatureRanges as CureTemperatureRanges | undefined) ?? null,
        tdCured: (reply.body.tdCured as CureTdCured | null | undefined) ?? null,
        kinetics: (reply.body.kinetics as CureKinetics | null | undefined) ?? null,
      },
    };
  }
  return { ok: true, value: reply.body as unknown as CureData };
}

/** 比例掃描（參考趨勢）。conversion 為 0–1；settings 已由呼叫端用 checkScanSettings 檢查過 */
export async function scanLayer1ViaEngine(setup: Layer1Setup, conversion: number, option: Pick<ScanOption, 'property' | 'direction'>, settings: ScanSettings): Promise<EngineOutcome<ScanResult | null>> {
  const reply = await post('/crosslink/layer1/scan', { setup, conversion, option: { property: option.property, direction: option.direction }, settings });
  if (!reply.ok) {
    if (reply.rejected && reply.error.startsWith('官能基總量')) return { ok: true, value: null };
    return { ok: false, error: reply.error };
  }
  const { ok: _ok, disclaimer: _d, model: _m, ...scan } = reply.body;
  return { ok: true, value: scan as unknown as ScanResult };
}

/** 指定當量比（N_B／N_A）的配方（任務 P8-31）：group_b 側所有成分的質量乘同一個係數，與「找最佳配比」每個點用的是同一個函式（引擎的 setup_at_ratio） */
export async function setupsAtRatiosViaEngine(setup: Layer1Setup, ratios: readonly number[]): Promise<EngineOutcome<{ currentRatio: number; setups: Layer1Setup[] }>> {
  const reply = await post('/crosslink/layer1/at-ratios', { setup, ratios });
  if (!reply.ok) return { ok: false, error: reply.error };
  return { ok: true, value: { currentRatio: reply.body.currentRatio as number, setups: reply.body.setups as Layer1Setup[] } };
}

// ---------- 反應位點相對活性（P7-5） ----------

/** 引擎 `/crosslink/site-activity` 的回應（只列介面用到的欄位）；缺值時 status 為 missing 並附 reason */
export interface SiteQuantity {
  value: number | null;
  unit: string;
  source: string;
  status: 'predicted' | 'missing';
}
export interface SiteSigmaDetail {
  substituent: string;
  name: string;
  /** Hammett 的位置（ortho、meta、para）；Taft 的 σ* 沒有位置 */
  position?: string;
  column: string;
  value: number;
  source: string;
  approx?: boolean;
  attenuationSteps?: number;
}
/** pKa 的 ±（Perrin 1981 實驗值檢驗的平均絕對誤差，P8-14） */
export interface SitePkaUncertainty {
  value: number;
  unit: string;
  n: number;
  nTotal: number;
  text: string;
}
export interface SitePka {
  /** false：這個官能基不是可解離基團 */
  applicable: boolean;
  quantity: SiteQuantity;
  classId: string | null;
  className: string | null;
  role: 'nucleophile' | 'acid' | null;
  /** 任務 P8-15：Hammett／Taft 優先，算不出的位點用 pkasolver */
  method?: 'pkasolver' | 'hammett_taft' | null;
  uncertainty?: SitePkaUncertainty | null;
  /** pkasolver 25 個模型輸出的標準差 */
  ensembleStd?: number;
  /** 沒有用 Hammett／Taft 的原因（改用 pkasolver，或兩者都算不出） */
  fallbackReason?: string;
  /** 任務 P8-15：對稱等價位點共用數值；symmetryOf ＝ 取值的位點（反應中心原子，0 起算） */
  symmetryOf?: number;
  symmetryNote?: string;
  /** 共用前這個位點自己的值（沒有值時為 null） */
  ownValue?: number | null;
  equivalentSites?: number;
  /** 同位點另一個方法的值（參考）：Hammett／Taft 位點附 pkasolver 的值，pkasolver 位點附 Hammett／Taft 的狀態 */
  alternative?: { method: string; value: number | null; status: string; reason: string | null; uncertainty?: SitePkaUncertainty | null; ensembleStd?: number } | null;
  equation?: { text: string; reference: string; table: string; positionRule: string };
  sigmaSum?: number | null;
  sigmaDetails: SiteSigmaDetail[];
  reason: string | null;
  note: string;
}
export interface SiteSasa {
  relative: number | null;
  absolute: number | null;
  unit: string;
  source: string;
  status: 'predicted' | 'missing';
  reason: string | null;
}
export interface SiteRank {
  rank: number | null;
  of: number;
  reason: string | null;
  direction?: string;
  trend: string;
}
/** 電子效應（任務 P8-14）：每個主要角色一項；親電用 f(+)、親核用 f(−)（xtb GFN2-xTB 的凝聚 Fukui 指數）。role 為 null＝規則表沒有給出角色 */
export interface SiteElectronic extends SiteRank {
  role: 'electrophile' | 'nucleophile' | null;
  index: 'f(+)' | 'f(−)' | null;
  /** 用到的反應原子（0 起算） */
  atoms: number[];
  /** 這些原子的 Fukui 指數 */
  atomValues: number[];
  /** 其中最大者（排序用；任務 P8-16：對稱等價位點共用最大值，不取平均） */
  value: number | null;
  rankValue?: number;
  equivalentSites?: number;
  /** 任務 P8-16：對稱等價時，這個位點自己的值 */
  ownValue?: number | null;
  /** 任務 P8-15：這個位點自己沒有值，用對稱等價位點的值 */
  symmetryShared?: boolean;
  status: 'predicted' | 'missing';
}
export interface SiteRow {
  groupId: string;
  groupName: string;
  /** 共聚物的單元編號（0 起算）；小分子與均聚物為 null */
  unitIndex: number | null;
  atoms: number[];
  pka: SitePka;
  sasa: SiteSasa;
  electronic: SiteElectronic[];
  steric: SiteRank;
}
export interface SiteComponent {
  id: string;
  name: string;
  isPolymer: boolean;
  status: 'ok' | 'missing';
  reason: string | null;
  sites: SiteRow[];
}
export interface SiteActivityData {
  model: string;
  electronicTrend: string;
  stericTrend: string;
  sasaParams: Record<string, unknown>;
  fukuiModel?: string;
  timings?: { totalSeconds: number; xtbSeconds: number; pkasolverSeconds: number; xtbVersion: string | null };
  pkaModel: string;
  pkaNote: string;
  polymerNote: string;
  disclaimer: string;
  components: SiteComponent[];
}

/**
 * 位點活性請求本文：只搬運第 0 層結果中該成分的結構與官能基位點（引擎自己找 pKa 類別、算 SASA）。找不到成分時回傳 null。
 * 不送其他成分、配方或用量。
 */
export function siteActivityBody(result: Pick<CrosslinkResult, 'components'> | null, componentId: string): Record<string, unknown> | null {
  const c = result?.components.find((x) => x.id === componentId);
  if (!c) return null;
  return {
    components: [
      {
        id: c.id,
        name: c.name,
        isPolymer: c.isPolymer,
        source: c.source,
        groups: c.groups,
        ...(c.units ? { units: c.units.map((u) => ({ smiles: u.smiles, groups: u.groups })) } : {}),
        ...(c.problem ? { problem: c.problem } : {}),
      },
    ],
  };
}

export async function computeSiteActivityViaEngine(body: Record<string, unknown>): Promise<EngineOutcome<SiteActivityData>> {
  const reply = await post('/crosslink/site-activity', body);
  if (!reply.ok) return { ok: false, error: reply.error };
  return { ok: true, value: reply.body as unknown as SiteActivityData };
}
