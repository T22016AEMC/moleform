// 物性面板的輸入轉換（任務 I01）：介面狀態（配方、成分、formulation/compute 的換算結果）→ 引擎請求本文。
// 只搬運資料，不計算任何物性。質量分率、Mn、每分子質量由介面端以現有 TypeScript 的 computeFormulation 換算後傳入（D04、039a）。
import { isValidDensity, isValidPackingK, type Component, type Formulation, type FormulationOutcome } from '../../core/formulation/types';

export interface EngineRequest {
  /** 引擎端點（桌面橋接的白名單內） */
  path: string;
  body: Record<string, unknown>;
}

const CATALYST = 'Catalyst/Initiator';

/** 使用者輸入的密度（P7-4a）：引擎只在預測密度取不到時使用，並標「使用者輸入」；無效值不送 */
export function userDensityFields(c: Pick<Component, 'density' | 'densitySource'>): Record<string, unknown> {
  if (!isValidDensity(c.density)) return {};
  return { userDensity: c.density, ...(c.densitySource && c.densitySource.trim() !== '' ? { userDensitySource: c.densitySource } : {}) };
}

/** 使用者輸入的堆積係數 k（任務 P8-3）：聚合物成分密度的第一順位；無效值不送 */
export function packingKFields(c: Pick<Component, 'packingK'>): Record<string, unknown> {
  return isValidPackingK(c.packingK) ? { packingK: c.packingK } : {};
}

/** 參考聚合物 A（任務 P8-3）：只送給 /tg/mixing，書的基團加成缺基團時才用於 Bondi FFV 相對 Tg */
export function referenceFields(c: Pick<Component, 'referencePolymer'>): Record<string, unknown> {
  return c.referencePolymer ? { referencePolymer: c.referencePolymer } : {};
}

/**
 * 成分 Tg 的算法（任務 P8-5）：/tg/mixing 的聚合物成分一律送 tgChoice（沒選＝simple 簡易）。參考材料 A 照舊附上，
 * 但引擎在簡易模式不使用 A，也不用 k／Tg 表的 Tg。小分子不送（D56：不計 Tg）。
 */
export function tgChoiceFields(c: Pick<Component, 'canonicalSmiles' | 'tgChoice' | 'referencePolymer'>): Record<string, unknown> {
  if (!isPolymerSmiles(c.canonicalSmiles)) return {};
  return { tgChoice: c.tgChoice === 'relative' ? 'relative' : 'simple', ...referenceFields(c) };
}

/** 固化預測的 Tg,0（任務 P8-5）：只有選「相對 Tg 法」的成分才送 tgChoice 與 A；簡易＝不送，引擎照既有做法（書的基團加成） */
export function cureTgChoiceFields(c: Pick<Component, 'canonicalSmiles' | 'tgChoice' | 'referencePolymer'>): Record<string, unknown> {
  return isPolymerSmiles(c.canonicalSmiles) && c.tgChoice === 'relative' ? { tgChoice: 'relative', ...referenceFields(c) } : {};
}

/**
 * 成分密度的結構欄位（任務 P8-3）：均聚物／小分子送 smiles；共聚物送 units 與 fractionBasis（不送 smiles，不用第一種單元代表），
 * 引擎按莫耳分率加權各單元的 Vm 與單元質量。
 */
function densityStructureFields(c: Pick<Component, 'canonicalSmiles' | 'polymer'>): Record<string, unknown> {
  if (!isCopolymer(c)) return { smiles: c.canonicalSmiles };
  const p = c.polymer!;
  return { units: p.units, ...(p.fractionBasis ? { fractionBasis: p.fractionBasis } : {}) };
}

/** 單一對象的「成分密度（採用值）」請求：與配方混合密度同一順序（k ＞ 書 Va ＞ 使用者密度 ＞ 類別預設） */
export function componentDensityRequest(c: Pick<Component, 'name' | 'canonicalSmiles' | 'polymer' | 'density' | 'densitySource' | 'packingK'>): EngineRequest {
  return { path: '/mixture-density', body: { components: [{ name: c.name, w: 1, ...densityStructureFields(c), ...userDensityFields(c), ...packingKFields(c) }] } };
}

export const isPolymerSmiles =(smiles: string) => smiles.includes('*');

/** 成分類型（任務 P8-17）：使用者指定的小分子／寡聚物；自動不送 */
export function componentKindFields(c: Pick<Component, 'canonicalSmiles' | 'componentKind'>): Record<string, unknown> {
  return !isPolymerSmiles(c.canonicalSmiles) && (c.componentKind === 'small' || c.componentKind === 'oligomer') ? { componentKind: c.componentKind } : {};
}

/** 共聚物（兩種以上單元）：單元性質不能用第一種單元代表 */
export function isCopolymer(c: Pick<Component, 'polymer'>): boolean {
  return (c.polymer?.units?.length ?? 0) > 1;
}

/**
 * 任務 P8-30：共聚物的介電常數與 HSP 是各單元分別算再依體積分率合併，體積分率用各單元「當均聚物、成分密度那條路徑」的莫耳體積；
 * 那條路徑會看成分名稱（k 表）與使用者輸入的堆積係數 k，所以共聚物的請求一併帶上（和 /mixture-density 同一組）。均聚物與小分子不帶。
 */
export function copolymerVolumeFields(c: Pick<Component, 'polymer'> & Partial<Pick<Component, 'name' | 'packingK'>>): Record<string, unknown> {
  if (!isCopolymer(c)) return {};
  return { ...(typeof c.name === 'string' && c.name.trim() !== '' ? { name: c.name } : {}), ...packingKFields({ packingK: c.packingK }) };
}

/** 共聚物組成（引擎的 units／fractionBasis／endGroups）；沒有就回傳空物件 */
function compositionSpec(c: Pick<Component, 'polymer'>): Record<string, unknown> {
  const p = c.polymer;
  if (!p) return {};
  return {
    ...(p.units ? { units: p.units } : {}),
    ...(p.fractionBasis ? { fractionBasis: p.fractionBasis } : {}),
    ...(p.endGroups ? { endGroups: p.endGroups } : {}),
  };
}

/** 成分明細顯示的成分 Tg（採用值，K）與它的來源說明（任務 P8-21） */
export interface AdoptedTg {
  tgK: number;
  label?: string;
}

/** 從 /tg/mixing 的回覆取出各成分採用的 Tg（只取算得出的；缺值的成分沒有）。回覆不是成功的就回傳空物件 */
export function adoptedTgFromReply(reply: { ok: boolean; body?: Record<string, unknown> } | undefined): Record<string, AdoptedTg> {
  const comps = reply && reply.ok && reply.body && Array.isArray(reply.body.components) ? reply.body.components : [];
  const out: Record<string, AdoptedTg> = {};
  for (const c of comps) {
    if (c === null || typeof c !== 'object') continue;
    const r = c as Record<string, unknown>;
    if (typeof r.id !== 'string' || r.status !== 'ok' || typeof r.tgK !== 'number' || !Number.isFinite(r.tgK) || !(r.tgK > 0)) continue;
    out[r.id] = { tgK: r.tgK, ...(typeof r.tgSourceLabel === 'string' && r.tgSourceLabel !== '' ? { label: r.tgSourceLabel } : {}) };
  }
  return out;
}

/**
 * 單一對象（聚合物單元或小分子）的引擎請求。
 * 小分子不呼叫 /tg（D56：小分子不計算 Tg，只給 Tm），面板會直接顯示 missing 與原因。
 */
export function unitRequests(c: Pick<Component, 'canonicalSmiles' | 'polymer' | 'componentKind'> & Partial<Pick<Component, 'name' | 'packingK'>>, adoptedTg: AdoptedTg | null = null): EngineRequest[] {
  const smiles = c.canonicalSmiles;
  const polymer = isPolymerSmiles(smiles);
  const list: EngineRequest[] = [{ path: '/vw', body: { smiles } }];
  if (polymer) list.push({ path: '/tg', body: { smiles } });
  list.push(
    { path: '/vm', body: { smiles } },
    // 任務 P8-10：共聚物送各單元（熱膨脹依單元加成）
    // 任務 P8-21：熱膨脹（Tg 以下，式 4.27）用成分明細採用的 Tg（/tg/mixing 的回覆）；沒有時引擎退回書的基團加成（算不出時用新方法）
    { path: '/cte', body: { smiles, ...compositionSpec(c), ...(adoptedTg ? { tgK: adoptedTg.tgK, ...(adoptedTg.label ? { tgSourceLabel: adoptedTg.label } : {}) } : {}) } },
    { path: '/free-volume', body: { smiles, ...compositionSpec(c) } },
    // 任務 P8-8：共聚物送各單元，介電常數與折射率依單元加權（不再只用第一種單元）
    { path: '/dielectric', body: { smiles, ...compositionSpec(c), ...copolymerVolumeFields(c) } },
    { path: '/joback', body: { smiles, ...componentKindFields(c) } },
    { path: '/tpsa-logp', body: { smiles } },
  );
  return list;
}

/** Table 18.14 的相對濕度（吸濕性只允許這五個值） */
export const MOISTURE_RH = [0.3, 0.5, 0.7, 0.9, 1.0] as const;
export const DEFAULT_RH = 0.7;

/** 任務 P8-40：分解溫度的定義 TdX（升溫到剩下 X % 重量時的溫度）；預設 Td95，舊專案檔沒有這欄用 Td95 */
export const TD_LEVELS = [99, 98, 95, 90, 50] as const;
export type TdLevel = (typeof TD_LEVELS)[number];
export const DEFAULT_TD_LEVEL: TdLevel = 95;
export const isTdLevel = (v: unknown): v is TdLevel => typeof v === 'number' && (TD_LEVELS as readonly number[]).includes(v);
/** 「Td95（失重 5 %）」 */
export const tdLevelText = (level: number): string => `Td${level}（失重 ${100 - level} %）`;

/**
 * Tm、Td、吸濕性、體積／彈性模數（任務 P6B）的引擎請求。Tm、Td、模數只針對聚合物重複單元，小分子不送出（面板顯示不適用與原因）；
 * 任務 P8-27：吸濕性小分子也算（Table 18.14 基團加成，以分子為單位），小分子只送 /moisture。
 * 吸濕性帶面板選的相對濕度。networkResin：成分在反應判定中屬於每分子官能度 ≥ 3 的交聯樹脂（任務 P8-11，Tm 的可結晶判斷用）。
 */
export function thermalRequests(c: Pick<Component, 'canonicalSmiles' | 'polymer' | 'crystallizable'>, rh: number = DEFAULT_RH, networkResin = false, tdLevel: number = DEFAULT_TD_LEVEL): EngineRequest[] {
  const smiles = c.canonicalSmiles;
  if (!isPolymerSmiles(smiles)) return [{ path: '/moisture', body: { smiles, rh } }];
  // 任務 P8-10：共聚物送各單元（Tm、Td、模數依單元加成，不以第一種單元代表）；任務 P8-26：吸濕量也依各單元質量分率加權；可結晶的使用者選擇送給 /tm（沒選＝自動判斷）
  const comp = compositionSpec(c);
  const crystallizable = c.crystallizable === 'yes' ? { crystallizable: true } : c.crystallizable === 'no' ? { crystallizable: false } : {};
  return [
    { path: '/tm', body: { smiles, ...comp, ...crystallizable, ...(networkResin ? { networkResin: true } : {}) } },
    { path: '/td', body: { smiles, ...comp, tdLevel } },
    { path: '/moisture', body: { smiles, ...comp, rh } },
    { path: '/modulus', body: { smiles, ...comp } },
  ];
}

/** 配方混合（Fox 混合 Tg、混合密度、混合介電）的輸入；Catalyst/Initiator 與標記揮發／分解的成分不混入（與 Tg 混合一致） */
export interface MixtureSolid {
  component: Component;
  /** 該成分在 Solid 區的 wt%（formulation/compute 的結果）；換算失敗為 null */
  wtPct: number | null;
}

export function isMixed(c: Component): boolean {
  return c.category !== CATALYST && c.volatileFlag !== true;
}

export function solidWtPct(outcome: FormulationOutcome | null, formulation: Formulation): MixtureSolid[] {
  const byId = new Map(outcome?.results.solid?.components.map((r) => [r.id, r.wtPct.value]) ?? []);
  return formulation.solid.components.map((component) => ({ component, wtPct: byId.get(component.id) ?? null }));
}

export interface FormulationRequests {
  /** 成分 Tg 與混合 Tg；Solid 區沒有成分時為 null */
  tgMixing: EngineRequest | null;
  /** 混合密度／混合介電；沒有可混合成分或質量分率不完整時為 null，reason 說明原因 */
  density: EngineRequest | null;
  dielectric: EngineRequest | null;
  /** 任務 P8-26：配方吸濕量（固體成分質量分率加權）；條件與混合密度相同 */
  moisture: EngineRequest | null;
  mixReason: string | null;
}

/** /tg/mixing 的一個成分（結果頁與優化頁的共聚物組成掃描共用，任務 P8-28：兩邊走同一條請求） */
export function tgMixingComponent(c: Component): Record<string, unknown> {
  return {
    id: c.id,
    name: c.name,
    category: c.category,
    canonicalSmiles: c.canonicalSmiles,
    ...(c.polymer ? { polymer: c.polymer } : {}),
    ...(c.volatileFlag ? { volatileFlag: true } : {}),
    ...packingKFields(c),
    ...tgChoiceFields(c),
    ...componentKindFields(c),
  };
}

/** 任務 P8-51：配方吸濕量用固化後的結構；硬化溫度（°C）與時間（分鐘）沒設定時為 null，引擎視為完全固化 */
export interface CureForMoisture {
  tempC: number | null;
  timeMin: number | null;
}

export function formulationRequests(
  formulation: Formulation,
  outcome: FormulationOutcome | null,
  mnById: Readonly<Record<string, number | undefined>>,
  rh: number = DEFAULT_RH,
  cure: CureForMoisture = { tempC: null, timeMin: null },
): FormulationRequests {
  const solid = solidWtPct(outcome, formulation);
  if (solid.length === 0) return { tgMixing: null, density: null, dielectric: null, moisture: null, mixReason: 'Solid 區沒有成分' };

  const wtPct: Record<string, number | null> | null = outcome?.results.solid ? Object.fromEntries(solid.map((s) => [s.component.id, s.wtPct])) : null;
  const mn = Object.fromEntries(solid.map((s) => [s.component.id, mnById[s.component.id] ?? null]));
  const errors = (outcome?.errors ?? []).filter((e) => e.area !== 'liquid').map((e) => e.message);
  const tgMixing: EngineRequest = {
    path: '/tg/mixing',
    body: {
      components: solid.map(({ component: c }) => tgMixingComponent(c)),
      wtPct,
      mn,
      ...(errors.length ? { errors } : {}),
    },
  };

  const mixed = solid.filter((s) => isMixed(s.component));
  if (mixed.length === 0) return { tgMixing, density: null, dielectric: null, moisture: null, mixReason: '沒有可混合的 Solid 成分（Catalyst/Initiator 與揮發／分解成分不混入）' };
  if (mixed.some((s) => s.wtPct === null || !(s.wtPct > 0))) {
    return { tgMixing, density: null, dielectric: null, moisture: null, mixReason: '配方換算沒有完整的質量分率（請先補齊用量或修正錯誤）' };
  }
  let total = 0;
  for (const s of mixed) total += s.wtPct as number;
  const components = mixed.map(({ component: c, wtPct: pct }) => ({
    name: c.name,
    w: (pct as number) / total,
    // 共聚物以第一種單元代表會失真：不給 smiles；改送 units（任務 P8-3 密度、任務 P8-8 介電都按單元加權）
    ...densityStructureFields(c),
    ...userDensityFields(c),
    ...packingKFields(c),
  }));
  return {
    tgMixing,
    density: { path: '/mixture-density', body: { components } },
    dielectric: { path: '/mixture-dielectric', body: { basis: 'mass', components } },
    // 任務 P8-26：吸濕量只送結構與質量分率（不送密度、k）；共聚物送各單元，由引擎依質量分率加權
    moisture: {
      path: '/mixture-moisture',
      body: {
        rh,
        components: mixed.map(({ component: c }, i) => ({ name: components[i].name, w: components[i].w, ...densityStructureFields(c) })),
        // 任務 P8-51：催化劑以外的 Solid 成分（與上面同順序）與硬化條件，引擎用反應配對算固化後的吸濕基團
        cure: {
          components: mixed.map(({ component: c }) => ({ id: c.id, name: c.name, category: c.category, canonicalSmiles: c.canonicalSmiles, ...(c.polymer ? { polymer: c.polymer } : {}) })),
          ...(cure.tempC !== null ? { cureTempC: cure.tempC } : {}),
          ...(cure.timeMin !== null ? { cureTimeMin: cure.timeMin } : {}),
        },
      },
    },
    mixReason: null,
  };
}
